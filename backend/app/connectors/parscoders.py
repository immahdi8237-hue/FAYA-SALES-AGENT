"""ParsCoders (پارس‌کدرز) connector — public read-only project listing.

ParsCoders exposes a public project search at https://parscoders.com/?ProjectSearch=<query>.
No authentication is needed for discovery. Proposal submission requires an authenticated
account and is only exercised through an explicitly approved manual test (addendum §6).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote, urljoin

import httpx
from bs4 import BeautifulSoup

from app.connectors.base import BaseConnector, ConnectorError, RawOpportunity, SearchResult, SubmitResult
from app.services.http_client import async_client

SEARCH_URL = "https://parscoders.com/?ProjectSearch={q}"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; FayaSalesAgent/1.0; +https://fayatech.local)"}


def _parse_budget(text: str) -> tuple[float | None, float | None, str]:
    nums = [int(n.replace(",", "")) for n in re.findall(r"[\d,]{4,}", text or "")]
    if len(nums) >= 2:
        return float(min(nums[:2])), float(max(nums[:2])), "IRR"
    if nums:
        return float(nums[0]), None, "IRR"
    return None, None, "IRR"


class ParsCodersConnector(BaseConnector):
    key = "parscoders"
    name = "ParsCoders"
    name_fa = "پارس‌کدرز"
    integration_kind = "public_readonly"

    async def test_connection(self) -> dict[str, Any]:
        await self.limiter.acquire()
        async with async_client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
            r = await client.get("https://parscoders.com/")
        if r.status_code != 200:
            raise ConnectorError(f"پارس‌کدرز پاسخ غیرمنتظره داد: HTTP {r.status_code}")
        return {"ok": True, "http_status": r.status_code, "checked_at": datetime.now(timezone.utc).isoformat()}

    async def search(self, queries: list[str], max_items: int) -> SearchResult:
        result = SearchResult()
        seen: set[str] = set()
        async with async_client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
            for q in queries:
                if len(result.items) >= max_items:
                    break
                await self.limiter.acquire()
                try:
                    r = await client.get(SEARCH_URL.format(q=quote(q)))
                    if r.status_code != 200:
                        result.errors.append(f"{q}: HTTP {r.status_code}")
                        continue
                    result.fetched_pages += 1
                    items = self._parse_listing(r.text, q)
                    for item in items:
                        if item.external_ref in seen:
                            continue
                        seen.add(item.external_ref)
                        result.items.append(item)
                        if len(result.items) >= max_items:
                            break
                except httpx.HTTPError as exc:
                    result.errors.append(f"{q}: {exc}")
        return result

    def _parse_listing(self, html: str, query: str) -> list[RawOpportunity]:
        soup = BeautifulSoup(html, "html.parser")
        items: list[RawOpportunity] = []
        # ParsCoders listing rows link to project detail pages; extract generically to survive
        # markup changes, but require a real detail URL and title.
        anchors = [a for a in soup.find_all("a", href=True) if re.search(r"parscoders\.com/.*\d+", a["href"])]
        grouped: dict[str, dict] = {}
        for a in anchors:
            href = urljoin("https://parscoders.com/", a["href"])
            m = re.search(r"/(?:projects?/)?[^/]*?(\d{4,})", href)
            ref = m.group(1) if m else href
            title = a.get_text(strip=True)
            if len(title) < 8:
                continue
            row = a.find_parent(["tr", "div", "li", "article"])
            text = row.get_text(" ", strip=True) if row else title
            entry = grouped.setdefault(ref, {"url": href, "title": title, "text": text})
            if len(text) > len(entry["text"]):
                entry["text"] = text
        for ref, entry in grouped.items():
            bmin, bmax, currency = _parse_budget(entry["text"])
            items.append(RawOpportunity(
                source_key=self.key,
                external_ref=ref,
                title=entry["title"][:500],
                description=entry["text"][:6000],
                url=entry["url"],
                budget_min=bmin,
                budget_max=bmax,
                currency=currency,
                raw={"query": query, "row_text": entry["text"][:2000]},
            ))
        return items

    async def read_details(self, external_ref: str) -> RawOpportunity | None:
        await self.limiter.acquire()
        url = f"https://parscoders.com/projects/{external_ref}"
        async with async_client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
            r = await client.get(url)
        if r.status_code != 200:
            raise ConnectorError(f"جزئیات پروژه {external_ref}: HTTP {r.status_code}")
        soup = BeautifulSoup(r.text, "html.parser")
        title_el = soup.find(["h1", "h2"])
        title = title_el.get_text(strip=True) if title_el else ""
        body = soup.get_text(" ", strip=True)
        bmin, bmax, currency = _parse_budget(body)
        return RawOpportunity(
            source_key=self.key, external_ref=external_ref, title=title, description=body[:8000],
            url=url, budget_min=bmin, budget_max=bmax, currency=currency,
            raw={"detail_fetched": True},
        )

    async def submit_proposal(self, external_ref: str, proposal_text: str, budget: str = "", duration: str = "") -> SubmitResult:
        # Requires an authenticated browser session and explicit administrator approval.
        # Live automation intentionally not enabled until an authorized manual test passes
        # (addendum §6: never perform uncontrolled live submissions).
        raise ConnectorError(
            "ارسال پیشنهاد در پارس‌کدرز نیازمند نشست مرورگری احراز هویت‌شده و تأیید صریح مدیر است. "
            "ابتدا یک ارسال آزمایشی دستیِ تأییدشده انجام دهید."
        )
