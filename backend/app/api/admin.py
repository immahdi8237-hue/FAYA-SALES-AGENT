"""Admin panel: company profile, services, portfolio, AI providers/models, automation policies,
app settings (scoring weights, daily-run schedule, Telegram bot), audit logs, acceptance overview.

Security: API keys and credentials are stored encrypted and NEVER returned to the client in
plaintext — only a masked indicator and a `has_key` boolean are exposed.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from datetime import datetime, timezone

from app.core.deps import CurrentUser, DbSession, audit, require_admin
from app.core.security import encrypt_secret
from app.services import coding_agent
from app.api.branding import BrandingIn, build_branding_value, logo_kind, read_branding
from app.db.models import (
    DEFAULT_SCORING_WEIGHTS,
    AIModel,
    AIProvider,
    AppSetting,
    AuditLog,
    AutomationPolicy,
    CompanyProfile,
    CodingAgent,
    PortfolioItem,
    Service,
    User,
)

router = APIRouter(prefix="/admin", tags=["admin"])


# ------------------------------------------------------------------ helpers
def _get_setting(db, key: str, default=None):
    row = db.scalar(select(AppSetting).where(AppSetting.key == key))
    if row and isinstance(row.value, dict):
        return row.value
    return default if default is not None else {}


def _set_setting(db, key: str, value: dict) -> None:
    row = db.scalar(select(AppSetting).where(AppSetting.key == key))
    if row:
        row.value = value
    else:
        db.add(AppSetting(key=key, value=value))
    db.commit()


# ------------------------------------------------------------------ company profile
class CompanyProfileIn(BaseModel):
    legal_name: str | None = None
    brand_name: str | None = None
    brand_name_fa: str | None = None
    description: str | None = None
    communication_identity: str | None = None
    approved_statements: list | None = None
    contact_info: dict | None = None
    pricing_policy: dict | None = None
    team_info: list | None = None


@router.get("/company-profile")
def get_company_profile(db: DbSession, user: CurrentUser):
    profile = db.scalar(select(CompanyProfile).order_by(CompanyProfile.id).limit(1))
    if not profile:
        raise HTTPException(404, "پروفایل شرکت یافت نشد")
    return {
        "id": profile.id, "legal_name": profile.legal_name, "brand_name": profile.brand_name,
        "brand_name_fa": profile.brand_name_fa, "description": profile.description,
        "communication_identity": profile.communication_identity,
        "approved_statements": profile.approved_statements, "contact_info": profile.contact_info,
        "pricing_policy": profile.pricing_policy, "team_info": profile.team_info,
        "services": [{"id": s.id, "category": s.category, "name_fa": s.name_fa, "name_en": s.name_en,
                      "description": s.description, "related_services": s.related_services,
                      "is_active": s.is_active} for s in profile.services],
        "portfolio": [{"id": p.id, "title": p.title, "description": p.description, "url": p.url,
                       "verified": p.verified} for p in profile.portfolio],
    }


@router.patch("/company-profile")
def update_company_profile(body: CompanyProfileIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    profile = db.scalar(select(CompanyProfile).order_by(CompanyProfile.id).limit(1))
    if not profile:
        raise HTTPException(404, "پروفایل شرکت یافت نشد")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(profile, field, value)
    db.commit()
    audit(db, admin, "company_profile_updated", "company_profile", profile.id)
    return {"ok": True, "id": profile.id}


# ------------------------------------------------------------------ services
class ServiceIn(BaseModel):
    category: str
    name_fa: str
    name_en: str = ""
    description: str = ""
    related_services: list = []
    is_active: bool = True


@router.get("/services")
def list_services(db: DbSession, user: CurrentUser):
    rows = db.scalars(select(Service).order_by(Service.category, Service.id)).all()
    return [{"id": s.id, "category": s.category, "name_fa": s.name_fa, "name_en": s.name_en,
             "description": s.description, "related_services": s.related_services,
             "is_active": s.is_active} for s in rows]


@router.post("/services", status_code=201)
def create_service(body: ServiceIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    profile = db.scalar(select(CompanyProfile).order_by(CompanyProfile.id).limit(1))
    if not profile:
        raise HTTPException(400, "ابتدا پروفایل شرکت را ایجاد کنید")
    s = Service(company_profile_id=profile.id, **body.model_dump())
    db.add(s)
    db.commit()
    db.refresh(s)
    audit(db, admin, "service_created", "service", s.id)
    return {"id": s.id}


@router.patch("/services/{service_id}")
def update_service(service_id: int, body: ServiceIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    s = db.get(Service, service_id)
    if not s:
        raise HTTPException(404, "خدمت یافت نشد")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(s, field, value)
    db.commit()
    audit(db, admin, "service_updated", "service", s.id)
    return {"ok": True}


@router.delete("/services/{service_id}")
def delete_service(service_id: int, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    s = db.get(Service, service_id)
    if not s:
        raise HTTPException(404, "خدمت یافت نشد")
    db.delete(s)
    db.commit()
    audit(db, admin, "service_deleted", "service", service_id)
    return {"ok": True}


# ------------------------------------------------------------------ portfolio
class PortfolioIn(BaseModel):
    title: str
    description: str = ""
    url: str = ""
    verified: bool = False


@router.get("/portfolio")
def list_portfolio(db: DbSession, user: CurrentUser):
    rows = db.scalars(select(PortfolioItem).order_by(PortfolioItem.id)).all()
    return [{"id": p.id, "title": p.title, "description": p.description, "url": p.url,
             "verified": p.verified} for p in rows]


@router.post("/portfolio", status_code=201)
def create_portfolio(body: PortfolioIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    profile = db.scalar(select(CompanyProfile).order_by(CompanyProfile.id).limit(1))
    if not profile:
        raise HTTPException(400, "ابتدا پروفایل شرکت را ایجاد کنید")
    p = PortfolioItem(company_profile_id=profile.id, **body.model_dump())
    db.add(p)
    db.commit()
    db.refresh(p)
    audit(db, admin, "portfolio_created", "portfolio_item", p.id, {"verified": p.verified})
    return {"id": p.id}


@router.patch("/portfolio/{item_id}")
def update_portfolio(item_id: int, body: PortfolioIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    p = db.get(PortfolioItem, item_id)
    if not p:
        raise HTTPException(404, "نمونه‌کار یافت نشد")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(p, field, value)
    db.commit()
    audit(db, admin, "portfolio_updated", "portfolio_item", p.id, {"verified": p.verified})
    return {"ok": True}


@router.delete("/portfolio/{item_id}")
def delete_portfolio(item_id: int, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    p = db.get(PortfolioItem, item_id)
    if not p:
        raise HTTPException(404, "نمونه‌کار یافت نشد")
    db.delete(p)
    db.commit()
    audit(db, admin, "portfolio_deleted", "portfolio_item", item_id)
    return {"ok": True}


# ------------------------------------------------------------------ AI providers
def _provider_out(p: AIProvider) -> dict:
    return {
        "id": p.id, "name": p.name, "kind": p.kind, "base_url": p.base_url,
        "is_enabled": p.is_enabled, "has_key": bool(p.encrypted_api_key),
        "health_status": p.health_status,
        "last_checked_at": p.last_checked_at.isoformat() if p.last_checked_at else None,
        "last_error": p.last_error,
    }


class ProviderIn(BaseModel):
    name: str
    kind: str = "openai_compatible"  # openai_compatible|anthropic|gemini
    base_url: str = ""
    api_key: str | None = None  # plaintext on input only; stored encrypted; never returned
    is_enabled: bool = False


@router.get("/ai/providers")
def list_providers(db: DbSession, user: CurrentUser):
    return [_provider_out(p) for p in db.scalars(select(AIProvider).order_by(AIProvider.id)).all()]


@router.post("/ai/providers", status_code=201)
def create_provider(body: ProviderIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    if db.scalar(select(AIProvider).where(AIProvider.name == body.name)):
        raise HTTPException(409, "ارائه‌دهنده‌ای با این نام وجود دارد")
    p = AIProvider(name=body.name, kind=body.kind, base_url=body.base_url, is_enabled=body.is_enabled)
    if body.api_key:
        p.encrypted_api_key = encrypt_secret(body.api_key)
    db.add(p)
    db.commit()
    db.refresh(p)
    audit(db, admin, "ai_provider_created", "ai_provider", p.id, {"name": p.name, "has_key": bool(body.api_key)})
    return {"id": p.id}


@router.patch("/ai/providers/{provider_id}")
def update_provider(provider_id: int, body: ProviderIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    p = db.get(AIProvider, provider_id)
    if not p:
        raise HTTPException(404, "ارائه‌دهنده یافت نشد")
    data = body.model_dump(exclude_unset=True)
    api_key = data.pop("api_key", None)
    for field, value in data.items():
        setattr(p, field, value)
    if api_key is not None:
        p.encrypted_api_key = encrypt_secret(api_key) if api_key else ""
        p.health_status = "unknown"
    db.commit()
    audit(db, admin, "ai_provider_updated", "ai_provider", p.id, {"name": p.name, "key_changed": api_key is not None})
    return {"ok": True}


@router.delete("/ai/providers/{provider_id}")
def delete_provider(provider_id: int, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    p = db.get(AIProvider, provider_id)
    if not p:
        raise HTTPException(404, "ارائه‌دهنده یافت نشد")
    db.delete(p)
    db.commit()
    audit(db, admin, "ai_provider_deleted", "ai_provider", provider_id)
    return {"ok": True}


@router.post("/ai/providers/health-check")
async def providers_health_check(db: DbSession, admin: CurrentUser):
    require_admin(admin)
    from app.ai.providers import AIHub
    results = await AIHub(db).health_check_all()
    audit(db, admin, "ai_health_check", "ai_provider", None, {"count": len(results)})
    return {"results": results}


@router.get("/ai/usage")
def ai_usage(db: DbSession, user: CurrentUser, days: int = 30):
    from app.ai.providers import AIHub
    return AIHub(db).usage_summary(days)


# ------------------------------------------------------------------ coding-agent connectors
def _connector_out(c: CodingAgent) -> dict:
    """No token material is ever returned — only whether one is stored."""
    return {
        "id": c.id, "agent_key": c.agent_key, "display_name": c.display_name,
        "base_url": c.base_url, "dispatch_path": c.dispatch_path, "health_path": c.health_path,
        "timeout_seconds": c.timeout_seconds, "is_enabled": c.is_enabled,
        "has_token": bool(c.encrypted_token), "is_usable": coding_agent.is_usable(c),
        "health_status": c.health_status,
        "last_checked_at": c.last_checked_at.isoformat() if c.last_checked_at else None,
        "last_error": c.last_error, "last_dispatch_ref": c.last_dispatch_ref,
    }


class ConnectorIn(BaseModel):
    agent_key: str = "mcp_coding_agent"
    display_name: str = ""
    base_url: str = ""
    dispatch_path: str = "/v1/tasks"
    health_path: str = "/health"
    token: str | None = None  # plaintext on input only; stored encrypted; never returned
    timeout_seconds: int = 20
    is_enabled: bool = False


@router.get("/coding-agents")
def list_coding_agents(db: DbSession, user: CurrentUser):
    return [_connector_out(c) for c in db.scalars(select(CodingAgent).order_by(CodingAgent.id)).all()]


@router.post("/coding-agents", status_code=201)
def create_coding_agent(body: ConnectorIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    key = (body.agent_key or "").strip()
    if not key:
        raise HTTPException(422, "کلید ایجنت نمی‌تواند خالی باشد")
    if db.scalar(select(CodingAgent).where(CodingAgent.agent_key == key)):
        raise HTTPException(409, "ایجنتی با این کلید ثبت شده است")
    c = CodingAgent(
        agent_key=key, display_name=body.display_name.strip(), base_url=body.base_url.strip(),
        dispatch_path=body.dispatch_path or "/v1/tasks", health_path=body.health_path or "/health",
        timeout_seconds=max(3, min(300, body.timeout_seconds)), is_enabled=body.is_enabled,
    )
    if body.token:
        c.encrypted_token = encrypt_secret(body.token)
    db.add(c)
    db.commit()
    db.refresh(c)
    coding_agent.sync_registry(db)
    audit(db, admin, "coding_agent_created", "coding_agent", c.id,
          {"agent_key": c.agent_key, "has_token": bool(body.token), "is_enabled": c.is_enabled})
    return _connector_out(c)


@router.patch("/coding-agents/{connector_id}")
def update_coding_agent(connector_id: int, body: ConnectorIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    c = db.get(CodingAgent, connector_id)
    if not c:
        raise HTTPException(404, "ایجنت یافت نشد")
    data = body.model_dump(exclude_unset=True)
    token = data.pop("token", None)
    key = (data.get("agent_key") or "").strip()
    if key != c.agent_key and db.scalar(select(CodingAgent).where(CodingAgent.agent_key == key)):
        raise HTTPException(409, "کلید دیگری با این نام وجود دارد")
    if "timeout_seconds" in data:
        data["timeout_seconds"] = max(3, min(300, int(data["timeout_seconds"] or 20)))
    for field, value in data.items():
        setattr(c, field, value)
    if token is not None:
        c.encrypted_token = encrypt_secret(token) if token else ""
        c.health_status = "unknown"
        c.last_error = ""
    db.commit()
    db.refresh(c)
    coding_agent.sync_registry(db)
    audit(db, admin, "coding_agent_updated", "coding_agent", c.id,
          {"agent_key": c.agent_key, "key_changed": bool(token), "is_enabled": c.is_enabled})
    return _connector_out(c)


@router.delete("/coding-agents/{connector_id}")
def delete_coding_agent(connector_id: int, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    c = db.get(CodingAgent, connector_id)
    if not c:
        raise HTTPException(404, "ایجنت یافت نشد")
    key = c.agent_key
    db.delete(c)
    db.commit()
    coding_agent.sync_registry(db)
    audit(db, admin, "coding_agent_deleted", "coding_agent", connector_id, {"agent_key": key})
    return {"ok": True}


@router.post("/coding-agents/{connector_id}/check")
def check_coding_agent(connector_id: int, db: DbSession, admin: CurrentUser):
    """Ping the connector's own health endpoint and store exactly what it answered."""
    require_admin(admin)
    c = db.get(CodingAgent, connector_id)
    if not c:
        raise HTTPException(404, "ایجنت یافت نشد")
    res = coding_agent.check(c)
    c.health_status = "healthy" if res["ok"] else "down"
    c.last_checked_at = datetime.now(timezone.utc)
    c.last_error = "" if res["ok"] else res["detail"][:2000]
    db.commit()
    db.refresh(c)
    coding_agent.sync_registry(db)
    audit(db, admin, "coding_agent_checked", "coding_agent", c.id,
          {"agent_key": c.agent_key, "ok": res["ok"], "detail": res["detail"][:200]})
    return {"ok": res["ok"], "detail": res["detail"], "connector": _connector_out(c)}


# ------------------------------------------------------------------ AI models
def _model_out(m: AIModel) -> dict:
    return {
        "id": m.id, "provider_id": m.provider_id, "model_name": m.model_name, "task": m.task,
        "priority": m.priority, "is_fallback": m.is_fallback, "max_tokens": m.max_tokens,
        "temperature": m.temperature, "cost_per_1k_input": m.cost_per_1k_input,
        "cost_per_1k_output": m.cost_per_1k_output, "is_enabled": m.is_enabled,
    }


class ModelIn(BaseModel):
    provider_id: int
    model_name: str
    task: str  # analyze|score|propose|classify|converse|followup|quality
    priority: int = 1
    is_fallback: bool = False
    max_tokens: int = 2048
    temperature: float = 0.3
    cost_per_1k_input: float = 0.0
    cost_per_1k_output: float = 0.0
    is_enabled: bool = True


@router.get("/ai/models")
def list_models(db: DbSession, user: CurrentUser):
    return [_model_out(m) for m in db.scalars(select(AIModel).order_by(AIModel.task, AIModel.priority)).all()]


@router.post("/ai/models", status_code=201)
def create_model(body: ModelIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    if not db.get(AIProvider, body.provider_id):
        raise HTTPException(400, "ارائه‌دهنده یافت نشد")
    m = AIModel(**body.model_dump())
    db.add(m)
    db.commit()
    db.refresh(m)
    audit(db, admin, "ai_model_created", "ai_model", m.id, {"task": m.task, "model": m.model_name})
    return {"id": m.id}


@router.patch("/ai/models/{model_id}")
def update_model(model_id: int, body: ModelIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    m = db.get(AIModel, model_id)
    if not m:
        raise HTTPException(404, "مدل یافت نشد")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(m, field, value)
    db.commit()
    audit(db, admin, "ai_model_updated", "ai_model", m.id)
    return {"ok": True}


@router.delete("/ai/models/{model_id}")
def delete_model(model_id: int, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    m = db.get(AIModel, model_id)
    if not m:
        raise HTTPException(404, "مدل یافت نشد")
    db.delete(m)
    db.commit()
    audit(db, admin, "ai_model_deleted", "ai_model", model_id)
    return {"ok": True}


# ------------------------------------------------------------------ automation policies
def _policy_out(p: AutomationPolicy) -> dict:
    return {
        "id": p.id, "scope": p.scope, "scope_ref": p.scope_ref, "approval_mode": p.approval_mode,
        "auto_submit_enabled": p.auto_submit_enabled, "min_score_auto_submit": p.min_score_auto_submit,
        "max_auto_submits_per_day": p.max_auto_submits_per_day, "auto_reply_intents": p.auto_reply_intents,
        "conversation_auto_enabled": p.conversation_auto_enabled, "followup_enabled": p.followup_enabled,
        "followup_intervals_hours": p.followup_intervals_hours, "max_followups": p.max_followups,
        "daily_action_limits": p.daily_action_limits, "is_active": p.is_active,
    }


class PolicyIn(BaseModel):
    scope: str = "global"  # global|source|service_category
    scope_ref: str = ""
    approval_mode: str = "A_manual"
    auto_submit_enabled: bool = False
    min_score_auto_submit: int = 85
    max_auto_submits_per_day: int = 5
    auto_reply_intents: list = []
    conversation_auto_enabled: bool = False
    followup_enabled: bool = False
    followup_intervals_hours: list = [48, 96]
    max_followups: int = 2
    daily_action_limits: dict = {}
    is_active: bool = True


@router.get("/automation-policies")
def list_policies(db: DbSession, user: CurrentUser):
    return [_policy_out(p) for p in db.scalars(select(AutomationPolicy).order_by(AutomationPolicy.id)).all()]


@router.post("/automation-policies", status_code=201)
def create_policy(body: PolicyIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    if body.approval_mode not in ("A_manual", "B_conditional_auto", "C_autonomous"):
        raise HTTPException(400, "حالت تأیید نامعتبر است")
    p = AutomationPolicy(**body.model_dump())
    db.add(p)
    db.commit()
    db.refresh(p)
    audit(db, admin, "automation_policy_created", "automation_policy", p.id,
          {"scope": p.scope, "mode": p.approval_mode})
    return {"id": p.id}


@router.patch("/automation-policies/{policy_id}")
def update_policy(policy_id: int, body: PolicyIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    p = db.get(AutomationPolicy, policy_id)
    if not p:
        raise HTTPException(404, "سیاست یافت نشد")
    data = body.model_dump(exclude_unset=True)
    if "approval_mode" in data and data["approval_mode"] not in ("A_manual", "B_conditional_auto", "C_autonomous"):
        raise HTTPException(400, "حالت تأیید نامعتبر است")
    for field, value in data.items():
        setattr(p, field, value)
    db.commit()
    audit(db, admin, "automation_policy_updated", "automation_policy", p.id, {"mode": p.approval_mode})
    return {"ok": True}


@router.delete("/automation-policies/{policy_id}")
def delete_policy(policy_id: int, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    p = db.get(AutomationPolicy, policy_id)
    if not p:
        raise HTTPException(404, "سیاست یافت نشد")
    if p.scope == "global":
        raise HTTPException(400, "سیاست سراسری قابل حذف نیست؛ آن را غیرفعال کنید")
    db.delete(p)
    db.commit()
    audit(db, admin, "automation_policy_deleted", "automation_policy", policy_id)
    return {"ok": True}


# ------------------------------------------------------------------ app settings
class ScoringWeightsIn(BaseModel):
    weights: dict


class DailyRunIn(BaseModel):
    hour: int = 8
    minute: int = 0
    enabled: bool = True


class TelegramBotIn(BaseModel):
    bot_token: str | None = None
    chat_id: str | None = None
    enabled: bool = False


@router.get("/settings")
def get_settings(db: DbSession, user: CurrentUser):
    weights = _get_setting(db, "scoring_weights", DEFAULT_SCORING_WEIGHTS)
    daily = _get_setting(db, "daily_run", {"hour": 8, "minute": 0, "enabled": True})
    tg = _get_setting(db, "telegram_bot", {})
    return {
        "scoring_weights": weights,
        "daily_run": daily,
        "engine": engine_state(db),
        "telegram_bot": {"enabled": tg.get("enabled", False), "chat_id": tg.get("chat_id", ""),
                         "has_token": bool(tg.get("bot_token"))},
    }


@router.put("/settings/scoring-weights")
def set_scoring_weights(body: ScoringWeightsIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    merged = {**DEFAULT_SCORING_WEIGHTS, **body.weights}
    if set(merged.keys()) != set(DEFAULT_SCORING_WEIGHTS.keys()):
        raise HTTPException(400, "ابعاد وزن‌دهی نامعتبر است")
    _set_setting(db, "scoring_weights", merged)
    audit(db, admin, "scoring_weights_updated", "app_setting", None, {"weights": merged})
    return {"ok": True, "scoring_weights": merged}


@router.put("/settings/daily-run")
def set_daily_run(body: DailyRunIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    if not (0 <= body.hour <= 23 and 0 <= body.minute <= 59):
        raise HTTPException(400, "زمان نامعتبر است")
    value = {"hour": body.hour, "minute": body.minute, "enabled": body.enabled}
    _set_setting(db, "daily_run", value)
    from app.scheduler.scheduler import reschedule_sources
    try:
        reschedule_sources()
    except Exception:
        pass
    audit(db, admin, "daily_run_updated", "app_setting", None, value)
    return {"ok": True, "daily_run": value}


@router.put("/settings/telegram-bot")
def set_telegram_bot(body: TelegramBotIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    current = _get_setting(db, "telegram_bot", {})
    value = {"enabled": body.enabled, "chat_id": body.chat_id if body.chat_id is not None else current.get("chat_id", "")}
    # token stored encrypted; only keep ciphertext, never plaintext
    if body.bot_token:
        value["bot_token_enc"] = encrypt_secret(body.bot_token)
    elif "bot_token_enc" in current:
        value["bot_token_enc"] = current["bot_token_enc"]
    _set_setting(db, "telegram_bot", value)
    audit(db, admin, "telegram_bot_updated", "app_setting", None,
          {"enabled": value["enabled"], "token_changed": body.bot_token is not None})
    return {"ok": True, "telegram_bot": {"enabled": value["enabled"], "chat_id": value["chat_id"],
                                         "has_token": bool(value.get("bot_token_enc"))}}


class EngineIn(BaseModel):
    ai_engine: str | None = None
    builder_engine: str | None = None


def engine_state(db) -> dict:
    """Which engines the platform uses today: the in-house builder is the default, external AI stays opt-in."""
    from app.ai.engine_mode import get_engine_mode
    from app.faya_agent.engine import builder_mode

    return {"ai_engine": get_engine_mode(db), "builder_engine": builder_mode(db)}


@router.put("/settings/engine")
def set_engine(body: EngineIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    from app.ai.engine_mode import VALID as AI_MODES
    from app.faya_agent.engine import VALID_BUILDER_MODES

    changes = {}
    for key, value, allowed in (("ai_engine", body.ai_engine, AI_MODES),
                                ("builder_engine", body.builder_engine, VALID_BUILDER_MODES)):
        if value is None:
            continue
        mode = value.strip().lower()
        if mode not in allowed:
            raise HTTPException(400, f"مقدار «{mode}» برای {key} مجاز نیست")
        row = db.scalar(select(AppSetting).where(AppSetting.key == key))
        if row:
            row.value = mode
        else:
            db.add(AppSetting(key=key, value=mode))
        changes[key] = mode
    if not changes:
        raise HTTPException(422, "هیچ حالتی ارسال نشده است")
    db.commit()
    audit(db, admin, "engine_updated", "app_setting", None, changes)
    return {"ok": True, "engine": engine_state(db)}


# ------------------------------------------------------------------ branding
@router.put("/settings/branding")
def set_branding(body: BrandingIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    cleaned = build_branding_value(body)
    merged = {**read_branding(db), **cleaned}
    _set_setting(db, "branding", merged)
    # never write the raw logo value (it may be a large data URL) into the audit log
    audit(db, admin, "branding_updated", "app_setting", None, {
        "company_name": merged.get("company_name"),
        "tagline": merged.get("tagline"),
        "logo_kind": logo_kind(merged.get("logo_url", "")),
    })
    return {"ok": True, "branding": merged}


# ------------------------------------------------------------------ audit logs
@router.get("/audit-logs")
def list_audit_logs(db: DbSession, admin: CurrentUser, limit: int = 200, action: str | None = None):
    require_admin(admin)
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(min(limit, 1000))
    if action:
        q = q.where(AuditLog.action == action)
    rows = db.scalars(q).all()
    users = {u.id: (u.full_name or u.username) for u in db.scalars(select(User)).all()}
    return [{"id": a.id, "action": a.action, "entity_type": a.entity_type, "entity_id": a.entity_id,
             "user": users.get(a.user_id) if a.user_id else None,
             "created_at": a.created_at.isoformat() if a.created_at else None,
             "detail": a.detail} for a in rows]


# ------------------------------------------------------------------ acceptance overview
@router.get("/acceptance")
def acceptance_overview(db: DbSession, user: CurrentUser):
    from app.services.acceptance import acceptance_report
    return {"sources": acceptance_report(db)}
