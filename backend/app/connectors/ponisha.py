"""Ponisha (پونیشا) connector — authorized browser integration.

Ponisha is a JS-rendered SPA; discovery uses an isolated Playwright browser context.
Account actions (proposal submission, replies) require a connected, authenticated account
created through the one-time manual login flow in the admin panel. CAPTCHA/MFA are never
bypassed — detection pauses the connector (AuthRequiredError).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urljoin

import httpx

from app.connectors.base import (
    AuthRequiredError,
    BaseConnector,
    ConnectorError,
    ConversationSnapshot,
    RawOpportunity,
    SearchResult,
    SubmitResult,
)
from app.services.http_client import async_client

PROJECT_URL_RE = re.compile(r"ponisha\.ir/projects/([\w\-]+)")


class PonishaConnector(BaseConnector):
    key = "ponisha"
    name = "Ponisha"
    name_fa = "پونیشا"
    integration_kind = "authorized_browser"
    requires_account = False  # discovery is public; account needed only for submissions

    async def test_connection(self) -> dict[str, Any]:
        await self.limiter.acquire()
        async with async_client(timeout=30, follow_redirects=True,
                                headers={"User-Agent": "Mozilla/5.0"}) as client:
            r = await client.get("https://ponisha.ir/")
        if r.status_code >= 400:
            raise ConnectorError(f"پونیشا پاسخ غیرمنتظره داد: HTTP {r.status_code}")
        return {"ok": True, "http_status": r.status_code, "checked_at": datetime.now(timezone.utc).isoformat(),
                "note": "رندر SPA نیازمند Playwright است؛ تست کامل جستجو در acceptance gate انجام می‌شود."}

    async def search(self, queries: list[str], max_items: int) -> SearchResult:
        from app.connectors.browser import BrowserSessionManager

        result = SearchResult()
        seen: set[str] = set()
        account_id = self.account.id if self.account else None
        async with BrowserSessionManager(self.key, account_id) as bm:
            if self.account and self.account.encrypted_session_state:
                bm.import_state(self.account.encrypted_session_state)
            for q in queries:
                if len(result.items) >= max_items:
                    break
                await self.limiter.acquire()
                page = await bm.new_page()
                try:
                    url = f"https://ponisha.ir/projects?search={q}"
                    await page.goto(url, wait_until="networkidle", timeout=45000)
                    await bm.check_login_challenge(page)
                    await page.wait_for_timeout(1500)
                    items = await self._extract_projects(page, q)
                    for item in items:
                        if item.external_ref in seen:
                            continue
                        seen.add(item.external_ref)
                        result.items.append(item)
                        if len(result.items) >= max_items:
                            break
                    result.fetched_pages += 1
                except AuthRequiredError:
                    raise
                except Exception as exc:  # page/selector level failure — record, continue other queries
                    result.errors.append(f"{q}: {type(exc).__name__}: {exc}")
                finally:
                    await page.close()
            if self.account:
                new_state = bm.export_state_encrypted()
                if new_state:
                    self.account.encrypted_session_state = new_state
        return result

    async def _extract_projects(self, page, query: str) -> list[RawOpportunity]:
        items: list[RawOpportunity] = []
        anchors = await page.eval_on_selector_all(
            "a[href*='/projects/']",
            """els => els.map(e => ({href: e.href, text: (e.innerText || '').trim()}))""",
        )
        grouped: dict[str, dict] = {}
        for a in anchors:
            m = PROJECT_URL_RE.search(a["href"])
            if not m:
                continue
            ref = m.group(1)
            text = a["text"]
            entry = grouped.setdefault(ref, {"url": urljoin("https://ponisha.ir/", a["href"]), "text": ""})
            if len(text) > len(entry["text"]):
                entry["text"] = text
        for ref, entry in grouped.items():
            lines = [l.strip() for l in entry["text"].splitlines() if l.strip()]
            title = lines[0] if lines else ref
            if len(title) < 5:
                continue
            desc = "\n".join(lines[1:]) if len(lines) > 1 else title
            items.append(RawOpportunity(
                source_key=self.key, external_ref=ref, title=title[:500], description=desc[:6000],
                url=entry["url"], raw={"query": query, "card_text": entry["text"][:2000]},
            ))
        return items

    async def read_details(self, external_ref: str) -> RawOpportunity | None:
        from app.connectors.browser import BrowserSessionManager, html_to_text

        account_id = self.account.id if self.account else None
        url = f"https://ponisha.ir/projects/{external_ref}"
        async with BrowserSessionManager(self.key, account_id) as bm:
            if self.account and self.account.encrypted_session_state:
                bm.import_state(self.account.encrypted_session_state)
            await self.limiter.acquire()
            page = await bm.new_page()
            try:
                await page.goto(url, wait_until="networkidle", timeout=45000)
                await bm.check_login_challenge(page)
                h1 = await page.text_content("h1") or ""
                body = await html_to_text(await page.content())
            finally:
                await page.close()
        return RawOpportunity(source_key=self.key, external_ref=external_ref, title=h1.strip(),
                              description=body[:8000], url=url, raw={"detail_fetched": True})

    async def submit_proposal(self, external_ref: str, proposal_text: str, budget: str = "", duration: str = "") -> SubmitResult:
        if not self.account or self.account.status != "active":
            raise ConnectorError("حساب متصل و فعال پونیشا یافت نشد. ابتدا حساب را از پنل «اتصال حساب‌ها» متصل کنید.")
        # Submission automation is gated: only executed inside the submission service after
        # approval-policy checks and an explicit admin-approved first test. Implemented via the
        # authenticated browser context; exact form flow must be validated in the acceptance test
        # before this path is enabled in production (status stays 'implemented' until then).
        raise ConnectorError(
            "مسیر ارسال خودکار پیشنهاد پونیشا تا موفقیت تست پذیرش دستی (addendum §6) غیرفعال است."
        )

    async def read_conversations(self) -> list[ConversationSnapshot]:
        raise ConnectorError("خواندن پیام‌های پونیشا تا احراز هویت حساب و تست پذیرش غیرفعال است.")
