"""Provider-independent AI integration layer (spec §21, §28).

- Supports openai_compatible (OpenAI, DeepSeek, Qwen, MiniMax, local servers), Anthropic, Gemini.
- Task → model mapping with priority + fallback models.
- Retry with exponential backoff, usage/cost tracking, daily & monthly spend limits.
- API keys are decrypted only here; never logged, never sent to any other provider.
- No offline fabrication: if no provider is configured, raises AINotConfiguredError so the
  caller marks work as pending instead of inventing results.
"""
from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decrypt_secret
from app.db.models import AIModel, AIProvider, Notification, UsageRecord
from app.services.http_client import async_client

_BILLING_RE = re.compile(r"(?<!\d)402(?!\d)|insufficient.?balance|quota|exceeded your current", re.I)
_AUTH_RE = re.compile(r"(?<!\d)40[13](?!\d)|invalid (api )?key|incorrect api key|unauthorized|authentication", re.I)
_RATE_RE = re.compile(r"(?<!\d)429(?!\d)|rate.?limit|too many requests", re.I)
_UNAVAILABLE_RE = re.compile(r"(?<!\d)5\d\d(?!\d)|timed? out|timeout|connection|unreachable|name resolution", re.I)


class AIError(Exception):
    pass


class AINotConfiguredError(AIError):
    """No enabled provider/model for the task — caller must not fabricate output."""


class AICostLimitError(AIError):
    pass


# Provider failures have different remedies: an exhausted key must not be retried or reported as a
# network outage; a rate limit must be retried. Classified from the raw error text, since the
# providers answer with status codes rather than typed exceptions.
def classify_failure(text: str) -> str:
    """Turn a raw provider error into the reason an operator can act on."""
    if _BILLING_RE.search(text):
        return "اعتبار یا سهمیه کلید این ارائه‌دهنده تمام شده است (۴۰۲) — کلید را شارژ یا جایگزین کنید."
    if _AUTH_RE.search(text):
        return "کلید API این ارائه‌دهنده پذیرفته نشد (۴۰۱/۴۰۳) — کلید را بررسی کنید."
    if _RATE_RE.search(text):
        return "محدودیت نرخ ارائه‌دهنده فعال است (۴۲۹) — باید بعداً دوباره تلاش شود."
    if _UNAVAILABLE_RE.search(text):
        return "ارائه‌دهنده در دسترس نبود (خطای شبکه یا پاسخ ۵xx)."
    return (text or "").strip()[:280] or "خطای نامشخص"


def is_retryable(text: str) -> bool:
    """Billing/auth failures never succeed on retry; rate limits and 5xx may."""
    if _BILLING_RE.search(text) or _AUTH_RE.search(text):
        return False
    return True

class AIResponse:
    def __init__(self, text: str, model: str, provider: str, prompt_tokens: int, completion_tokens: int):
        self.text = text
        self.model = model
        self.provider = provider
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens

    def json(self) -> Any:
        """Extract JSON from a response that may wrap it in markdown fences or prose."""
        text = self.text.strip()
        fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
        if fenced:
            text = fenced.group(1).strip()
        start = min((i for i in (text.find("{"), text.find("[")) if i >= 0), default=-1)
        if start > 0:
            text = text[start:]
        return json.loads(text)


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 3)


class AIHub:
    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------------------------------ limits
    def _check_cost_limits(self) -> None:
        now = datetime.now(timezone.utc)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = day_start.replace(day=1)
        daily = self.db.scalar(select(func.coalesce(func.sum(UsageRecord.estimated_cost), 0.0))
                               .where(UsageRecord.created_at >= day_start)) or 0.0
        monthly = self.db.scalar(select(func.coalesce(func.sum(UsageRecord.estimated_cost), 0.0))
                                 .where(UsageRecord.created_at >= month_start)) or 0.0
        if daily >= settings.daily_ai_cost_limit:
            raise AICostLimitError(f"سقف هزینه روزانه AI ({settings.daily_ai_cost_limit}$) پر شده است.")
        if monthly >= settings.monthly_ai_cost_limit:
            raise AICostLimitError(f"سقف هزینه ماهانه AI ({settings.monthly_ai_cost_limit}$) پر شده است.")

    # ------------------------------------------------------------------ model selection
    def _models_for_task(self, task: str) -> list[tuple[AIModel, AIProvider]]:
        rows = self.db.execute(
            select(AIModel, AIProvider)
            .join(AIProvider, AIModel.provider_id == AIProvider.id)
            .where(AIModel.task == task, AIModel.is_enabled.is_(True), AIProvider.is_enabled.is_(True))
            .order_by(AIModel.is_fallback.asc(), AIModel.priority.asc())
        ).all()
        return [(m, p) for m, p in rows]

    # ------------------------------------------------------------------ completion
    async def complete(
        self,
        task: str,
        system: str,
        user: str,
        *,
        agent: str = "",
        opportunity_id: int | None = None,
        expect_json: bool = False,
        max_retries: int = 2,
    ) -> AIResponse:
        self._check_cost_limits()
        candidates = self._models_for_task(task)
        if not candidates:
            raise AINotConfiguredError(f"هیچ مدل فعالی برای وظیفه «{task}» پیکربندی نشده است.")
        last_error: Exception | None = None
        for model, provider in candidates:
            for attempt in range(max_retries + 1):
                try:
                    resp = await self._call_provider(provider, model, system, user, expect_json)
                    self._record_usage(model, provider, task, agent, opportunity_id, resp, success=True)
                    return resp
                except (httpx.HTTPError, AIError) as exc:
                    last_error = exc
                    self._record_usage(model, provider, task, agent, opportunity_id, None, success=False, error=str(exc)[:500])
                    if not is_retryable(str(exc)):
                        break  # a dead balance or a bad key will not fix itself by retrying
                    if attempt < max_retries:
                        await asyncio.sleep(min(2 ** attempt * 1.5, 10))
            self._mark_provider_health(provider, healthy=False, error=str(last_error)[:500])
        raise AIError(f"همه مدل‌های وظیفه «{task}» ناموفق بودند: {last_error}")

    def _record_usage(self, model: AIModel, provider: AIProvider, task: str, agent: str,
                      opportunity_id: int | None, resp: AIResponse | None, success: bool, error: str = "") -> None:
        pt = resp.prompt_tokens if resp else 0
        ct = resp.completion_tokens if resp else 0
        cost = (pt / 1000 * model.cost_per_1k_input) + (ct / 1000 * model.cost_per_1k_output)
        self.db.add(UsageRecord(
            model_id=model.id, provider_name=provider.name,
            model_name=resp.model if resp else model.model_name,
            task=task, agent=agent, opportunity_id=opportunity_id,
            prompt_tokens=pt, completion_tokens=ct, estimated_cost=round(cost, 6),
            success=success, error=error,
        ))
        self.db.commit()

    def _mark_provider_health(self, provider: AIProvider, healthy: bool, error: str = "") -> None:
        reason = classify_failure(error) if error else ""
        provider.health_status = "healthy" if healthy else "down"
        provider.last_checked_at = datetime.now(timezone.utc)
        if reason:
            provider.last_error = f"{reason} | {error[:180]}"
        elif error:
            provider.last_error = error
        self.db.commit()
        if not healthy and reason.startswith("اعتبار"):
            self._alert_billing(provider, reason)

    def _alert_billing(self, provider: AIProvider, reason: str) -> None:
        """Tell the admins once per flip — an exhausted key silently stops the whole AI line."""
        from app.services.notifications import notify_role

        marker = f"[billing-alert:{provider.name}]"
        already = self.db.scalar(
            select(Notification).where(Notification.body.like(f"%{marker}%")).limit(1)
        )
        if already:
            return
        notify_role(
            self.db, "admin", "system_alert",
            f"کلید هوش مصنوعی «{provider.name}» اعتبار ندارد",
            f"{reason} تا کلید شارژ یا جایگزین نشود، تحلیل/امتیازدهی و پیش‌نویس پروپوزال متوقف می‌ماند. {marker}",
            link="/admin", urgency="high",
        )

    # ------------------------------------------------------------------ providers
    async def _call_provider(self, provider: AIProvider, model: AIModel, system: str, user: str, expect_json: bool) -> AIResponse:
        if not provider.encrypted_api_key:
            raise AIError(f"کلید API ارائه‌دهنده «{provider.name}» تنظیم نشده است.")
        api_key = decrypt_secret(provider.encrypted_api_key)
        try:
            if provider.kind == "openai_compatible":
                resp = await self._call_openai_compatible(provider, model, system, user, api_key, expect_json)
            elif provider.kind == "anthropic":
                resp = await self._call_anthropic(provider, model, system, user, api_key, expect_json)
            elif provider.kind == "gemini":
                resp = await self._call_gemini(provider, model, system, user, api_key, expect_json)
            else:
                raise AIError(f"نوع ارائه‌دهنده پشتیبانی‌نشده: {provider.kind}")
            self._mark_provider_health(provider, healthy=True)
            return resp
        except Exception as exc:
            self._mark_provider_health(provider, healthy=False, error=str(exc)[:500])
            raise

    async def _call_openai_compatible(self, provider, model, system, user, api_key, expect_json) -> AIResponse:
        base = (provider.base_url or "https://api.openai.com/v1").rstrip("/")
        payload: dict[str, Any] = {
            "model": model.model_name,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": model.max_tokens,
            "temperature": model.temperature,
        }
        if expect_json:
            payload["response_format"] = {"type": "json_object"}
        async with async_client(timeout=120) as client:
            r = await client.post(f"{base}/chat/completions", json=payload,
                                  headers={"Authorization": f"Bearer {api_key}"})
        if r.status_code != 200:
            raise AIError(f"OpenAI-compatible HTTP {r.status_code}: {r.text[:300]}")
        data = r.json()
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return AIResponse(text, model.model_name, provider.name,
                          usage.get("prompt_tokens", estimate_tokens(system + user)),
                          usage.get("completion_tokens", estimate_tokens(text)))

    async def _call_anthropic(self, provider, model, system, user, api_key, expect_json) -> AIResponse:
        base = (provider.base_url or "https://api.anthropic.com").rstrip("/")
        payload = {
            "model": model.model_name,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "max_tokens": model.max_tokens,
            "temperature": model.temperature,
        }
        async with async_client(timeout=120) as client:
            r = await client.post(f"{base}/v1/messages", json=payload, headers={
                "x-api-key": api_key, "anthropic-version": "2023-06-01",
            })
        if r.status_code != 200:
            raise AIError(f"Anthropic HTTP {r.status_code}: {r.text[:300]}")
        data = r.json()
        text = "".join(b.get("text", "") for b in data.get("content", []))
        if expect_json:
            text = text.strip()
        usage = data.get("usage", {})
        return AIResponse(text, model.model_name, provider.name,
                          usage.get("input_tokens", estimate_tokens(system + user)),
                          usage.get("output_tokens", estimate_tokens(text)))

    async def _call_gemini(self, provider, model, system, user, api_key, expect_json) -> AIResponse:
        base = (provider.base_url or "https://generativelanguage.googleapis.com").rstrip("/")
        payload = {
            "system_instruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": model.temperature, "maxOutputTokens": model.max_tokens},
        }
        if expect_json:
            payload["generationConfig"]["responseMimeType"] = "application/json"
        url = f"{base}/v1beta/models/{model.model_name}:generateContent?key={api_key}"
        async with async_client(timeout=120) as client:
            r = await client.post(url, json=payload)
        if r.status_code != 200:
            raise AIError(f"Gemini HTTP {r.status_code}: {r.text[:300]}")
        data = r.json()
        cand = data["candidates"][0]
        text = "".join(p.get("text", "") for p in cand["content"]["parts"])
        usage = data.get("usageMetadata", {})
        return AIResponse(text, model.model_name, provider.name,
                          usage.get("promptTokenCount", estimate_tokens(system + user)),
                          usage.get("candidatesTokenCount", estimate_tokens(text)))

    # ------------------------------------------------------------------ health checks
    async def health_check_all(self) -> list[dict]:
        results = []
        providers = self.db.scalars(select(AIProvider)).all()
        for provider in providers:
            entry = {"provider": provider.name, "enabled": provider.is_enabled}
            if not provider.is_enabled or not provider.encrypted_api_key:
                entry.update(status="not_configured")
                results.append(entry)
                continue
            try:
                models = self.db.scalars(select(AIModel).where(AIModel.provider_id == provider.id)).all()
                if not models:
                    entry.update(status="no_models")
                    results.append(entry)
                    continue
                resp = await self._call_provider(provider, models[0], "You are a health check.", "Reply with OK.", False)
                entry.update(status="healthy", probe_model=models[0].model_name, reply=resp.text[:50])
                self._mark_provider_health(provider, True)
            except Exception as exc:
                entry.update(status="down", error=classify_failure(str(exc))[:200], raw_error=str(exc)[:200])
                self._mark_provider_health(provider, False, str(exc)[:500])
            results.append(entry)
        return results

    # ------------------------------------------------------------------ usage reports
    def usage_summary(self, days: int = 30) -> dict:
        since = datetime.now(timezone.utc) - timedelta(days=days)
        rows = self.db.execute(
            select(UsageRecord.task, UsageRecord.agent,
                   func.sum(UsageRecord.prompt_tokens), func.sum(UsageRecord.completion_tokens),
                   func.sum(UsageRecord.estimated_cost), func.count(UsageRecord.id))
            .where(UsageRecord.created_at >= since)
            .group_by(UsageRecord.task, UsageRecord.agent)
        ).all()
        return {
            "days": days,
            "by_task": [
                {"task": t, "agent": a, "prompt_tokens": int(pt or 0), "completion_tokens": int(ct or 0),
                 "estimated_cost": round(float(c or 0), 4), "calls": int(n)}
                for t, a, pt, ct, c, n in rows
            ],
            "total_cost": round(sum(float(r[4] or 0) for r in rows), 4),
            "total_calls": sum(int(r[5]) for r in rows),
        }
