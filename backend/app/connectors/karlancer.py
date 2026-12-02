"""Karlancer (کارلنسر) connector.

Karlancer's project search is server-rendered at https://www.karlancer.com/search?query=... so
discovery scrapes it directly over HTTP (fast, no browser). The public JSON endpoints are not
available; a browser render of the same search page is kept only as a last-resort fallback.
Account actions require a connected account and pass the same approval gates as other connectors.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote, unquote

import httpx
from bs4 import BeautifulSoup

from app.connectors.base import (
    AuthRequiredError,
    BaseConnector,
    ConnectorError,
    RawOpportunity,
    SearchResult,
    SubmitResult,
)
from app.services.http_client import async_client

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125 Safari/537.36"}
SEARCH_URL = "https://www.karlancer.com/search?query={q}"
# The public JSON API is not reachable (api.karlancer.com does not answer); kept only as a fast
# secondary attempt with the short client timeout in search().
API_CANDIDATES = [
    "https://karlancer.com/api/projects?search={q}&per_page={n}",
]
# Project detail links are slug-based with a unique id tail, e.g. /projects/طراحی-سایت-w963nmw598n3
PROJECT_HREF_RE = re.compile(r"/projects/([^/?#]+)")
# Recurring card chrome that must not be mistaken for a project title/description.
BOILERPLATE = {
    "مشاهده پروژه", "ثبت پیشنهاد روی پروژه", "ثبت پیشنهاد", "مشاهده جزئیات",
    "جزئیات پروژه", "پیشنهادهای این پروژه", "گزارش تخلف", "کپی لینک",
    "پروژه را با دوستان خود به اشتراک بگذارید", "برگشت به بالای صفحه",
}


class KarlancerConnector(BaseConnector):
    key = "karlancer"
    name = "Karlancer"
    name_fa = "کارلنسر"
    integration_kind = "authorized_browser"

    async def test_connection(self) -> dict[str, Any]:
        await self.limiter.acquire()
        async with async_client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
            r = await client.get("https://karlancer.com/")
        if r.status_code >= 400:
            raise ConnectorError(f"کارلنسر پاسخ غیرمنتظره داد: HTTP {r.status_code}")
        return {"ok": True, "http_status": r.status_code, "checked_at": datetime.now(timezone.utc).isoformat()}

    async def search(self, queries: list[str], max_items: int) -> SearchResult:
        result = SearchResult()
        seen: set[str] = set()
        async with async_client(headers=HEADERS, timeout=25, follow_redirects=True) as client:
            for q in queries:
                if len(result.items) >= max_items:
                    break
                items = await self._search_html(client, q)
                if not items:
                    items = await self._search_api(client, q) or []
                if not items:
                    items = await self._search_browser(q, result)
                if items:
                    result.fetched_pages += 1
                for item in items:
                    if item.external_ref in seen:
                        continue
                    seen.add(item.external_ref)
                    result.items.append(item)
        return result

    async def _search_html(self, client: httpx.AsyncClient, q: str) -> list[RawOpportunity]:
        """Scrape the server-rendered search page. Fast and reliable; the primary path."""
        await self.limiter.acquire()
        try:
            r = await client.get(SEARCH_URL.format(q=quote(q)))
        except httpx.HTTPError:
            return []
        if r.status_code != 200:
            return []
        return _parse_projects(r.text, q, self.key)

    async def _search_api(self, client: httpx.AsyncClient, q: str) -> list[RawOpportunity] | None:
        for tpl in API_CANDIDATES:
            await self.limiter.acquire()
            try:
                r = await client.get(tpl.format(q=q, n=25))
                if r.status_code != 200:
                    continue
                data = r.json()
            except (httpx.HTTPError, ValueError):
                continue
            records = self._find_records(data)
            if records is None:
                continue
            items = []
            for rec in records:
                ref = str(rec.get("id") or rec.get("slug") or "")
                if not ref:
                    continue
                title = str(rec.get("title") or rec.get("name") or "").strip()
                if not title:
                    continue
                budget = rec.get("budget") or {}
                items.append(RawOpportunity(
                    source_key=self.key, external_ref=ref, title=title[:500],
                    description=str(rec.get("description") or rec.get("body") or "")[:6000],
                    url=str(rec.get("url") or f"https://karlancer.com/projects/{ref}"),
                    budget_min=_num(budget.get("min")) if isinstance(budget, dict) else None,
                    budget_max=_num(budget.get("max")) if isinstance(budget, dict) else None,
                    currency="IRR",
                    category=str(rec.get("category") or ""),
                    skills=[str(s) for s in (rec.get("skills") or [])],
                    external_status=str(rec.get("status") or ""),
                    proposal_count=_num(rec.get("proposal_count") or rec.get("proposals_count")),
                    raw={"api_source": tpl, "record": rec},
                ))
            return items
        return None

    def _find_records(self, data: Any) -> list[dict] | None:
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        if isinstance(data, dict):
            for key in ("data", "projects", "items", "results"):
                v = data.get(key)
                if isinstance(v, list):
                    return [x for x in v if isinstance(x, dict)]
                if isinstance(v, dict):
                    inner = self._find_records(v)
                    if inner is not None:
                        return inner
        return None

    async def _search_browser(self, q: str, result: SearchResult) -> list[RawOpportunity]:
        from app.connectors.browser import BrowserSessionManager

        items: list[RawOpportunity] = []
        account_id = self.account.id if self.account else None
        try:
            async with BrowserSessionManager(self.key, account_id) as bm:
                if self.account and self.account.encrypted_session_state:
                    bm.import_state(self.account.encrypted_session_state)
                await self.limiter.acquire()
                page = await bm.new_page()
                try:
                    await page.goto(SEARCH_URL.format(q=quote(q)), wait_until="domcontentloaded", timeout=30000)
                    await bm.check_login_challenge(page)
                    try:
                        await page.wait_for_selector("a[href*='/projects/']", timeout=15000)
                    except Exception:
                        pass  # SPA may hydrate late; extract whatever is present
                    anchors = await page.eval_on_selector_all(
                        "a[href*='/projects/']",
                        "els => els.map(e => ({href: e.href, text: (e.innerText || '').trim()}))",
                    )
                    grouped: dict[str, dict] = {}
                    for a in anchors:
                        m = PROJECT_HREF_RE.search(a["href"])
                        if not m:
                            continue
                        text = a["text"]
                        if text in BOILERPLATE:
                            continue
                        entry = grouped.setdefault(m.group(1), {"text": ""})
                        if len(text) > len(entry["text"]):
                            entry["text"] = text
                    for slug, entry in grouped.items():
                        lines = [l.strip() for l in entry["text"].splitlines() if l.strip()]
                        title = lines[0] if lines else unquote(slug).replace("-", " ")
                        if len(title) < 5:
                            continue
                        items.append(RawOpportunity(
                            source_key=self.key, external_ref=unquote(slug), title=title[:500],
                            description="\n".join(lines[1:])[:6000],
                            url=f"https://www.karlancer.com/projects/{slug}",
                            raw={"query": q, "slug": slug, "card_text": entry["text"][:2000]},
                        ))
                finally:
                    await page.close()
                if self.account:
                    new_state = bm.export_state_encrypted()
                    if new_state:
                        self.account.encrypted_session_state = new_state
        except AuthRequiredError:
            raise
        except ConnectorError:
            raise
        except Exception as exc:
            result.errors.append(f"browser {q}: {type(exc).__name__}: {exc}")
        return items

    async def submit_proposal(self, external_ref: str, proposal_text: str, budget: str = "", duration: str = "") -> SubmitResult:
        if not self.account or self.account.status != "active":
            raise ConnectorError("حساب متصل و فعال کارلنسر یافت نشد.")
        raise ConnectorError(
            "مسیر ارسال خودکار پیشنهاد کارلنسر تا موفقیت تست پذیرش دستی (addendum §6) غیرفعال است."
        )


def _parse_projects(html: str, q: str, source_key: str = "karlancer") -> list[RawOpportunity]:
    """Extract project opportunities from karlancer's server-rendered search HTML.

    Project links are slug-based (/projects/<slug>-<uniqueId>); the surrounding card carries the
    title, budget, suggested duration and description as text, which normalization parses later.
    """
    soup = BeautifulSoup(html, "html.parser")
    grouped: dict[str, dict] = {}
    for a in soup.find_all("a", href=PROJECT_HREF_RE):
        m = PROJECT_HREF_RE.search(a.get("href") or "")
        if not m:
            continue
        slug = m.group(1)
        text = a.get_text(" ", strip=True)
        card = _card_text(a)
        entry = grouped.setdefault(slug, {"title": "", "desc": card})
        if text and text not in BOILERPLATE and len(text) > len(entry["title"]):
            entry["title"] = text
        if len(card) > len(entry["desc"]):
            entry["desc"] = card
    items: list[RawOpportunity] = []
    for slug, entry in grouped.items():
        title = entry["title"] or unquote(slug).replace("-", " ")
        if len(title) < 5:
            continue
        items.append(RawOpportunity(
            source_key=source_key, external_ref=unquote(slug), title=title[:500],
            description=_clean_card(entry["desc"])[:6000],
            url=f"https://www.karlancer.com/projects/{slug}",
            currency="IRR", category="", skills=[],
            raw={"query": q, "slug": slug, "card_text": entry["desc"][:2000]},
        ))
    return items


def _card_text(a) -> str:
    """Text of the nearest ancestor card container (holds title, budget, duration, description)."""
    node = a
    for _ in range(6):
        node = node.parent
        if node is None:
            break
        if "card" in " ".join(node.get("class") or []).lower():
            return node.get_text(" ", strip=True)
    node = a.parent
    return node.get_text(" ", strip=True) if node else a.get_text(" ", strip=True)


def _clean_card(text: str) -> str:
    for b in BOILERPLATE:
        text = text.replace(b, " ")
    text = re.sub(r"klnc\.ir/\S+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _num(v: Any) -> float | None:
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None
