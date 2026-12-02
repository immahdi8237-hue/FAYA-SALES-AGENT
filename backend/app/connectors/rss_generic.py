"""Generic RSS/Atom connector — public structured feeds (integration priority #3).

Configure in the source: {"feeds": ["https://example.com/feed", ...]}. Entries are filtered
by the keyword engine downstream; the connector collects and normalizes entries only.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any

import httpx

from app.connectors.base import BaseConnector, ConnectorError, RawOpportunity, SearchResult
from app.services.http_client import async_client

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; FayaSalesAgent/1.0)"}


class RSSGenericConnector(BaseConnector):
    key = "rss_generic"
    name = "Generic RSS/Atom"
    name_fa = "فیدهای RSS عمومی"
    integration_kind = "public_readonly"

    async def test_connection(self) -> dict[str, Any]:
        feeds = (self.source.config or {}).get("feeds", [])
        if not feeds:
            raise ConnectorError("هیچ آدرس فیدی در تنظیمات منبع پیکربندی نشده است.")
        ok, errors = 0, []
        async with async_client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
            for feed in feeds[:5]:
                await self.limiter.acquire()
                try:
                    r = await client.get(feed)
                    if r.status_code == 200:
                        ok += 1
                    else:
                        errors.append(f"{feed}: HTTP {r.status_code}")
                except httpx.HTTPError as exc:
                    errors.append(f"{feed}: {exc}")
        if ok == 0:
            raise ConnectorError("هیچ فیدی در دسترس نیست: " + "; ".join(errors))
        return {"ok": True, "feeds_ok": ok, "feeds_total": len(feeds), "errors": errors,
                "checked_at": datetime.now(timezone.utc).isoformat()}

    async def search(self, queries: list[str], max_items: int) -> SearchResult:
        import feedparser

        feeds = (self.source.config or {}).get("feeds", [])
        result = SearchResult()
        if not feeds:
            raise ConnectorError("هیچ آدرس فیدی پیکربندی نشده است.")
        ql = [q.lower() for q in queries]
        async with async_client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
            for feed_url in feeds:
                if len(result.items) >= max_items:
                    break
                await self.limiter.acquire()
                try:
                    r = await client.get(feed_url)
                    if r.status_code != 200:
                        result.errors.append(f"{feed_url}: HTTP {r.status_code}")
                        continue
                except httpx.HTTPError as exc:
                    result.errors.append(f"{feed_url}: {exc}")
                    continue
                parsed = feedparser.parse(r.text)
                result.fetched_pages += 1
                for entry in parsed.entries:
                    title = str(entry.get("title", "")).strip()
                    summary = str(entry.get("summary", "") or entry.get("description", "")).strip()
                    link = str(entry.get("link", "")).strip()
                    if not title or not link:
                        continue
                    if ql and not any(q in (title + " " + summary).lower() for q in ql):
                        continue
                    published = entry.get("published_parsed") or entry.get("updated_parsed")
                    pub_dt = datetime(*published[:6], tzinfo=timezone.utc) if published else None
                    ref = hashlib.sha1(link.encode()).hexdigest()[:20]
                    result.items.append(RawOpportunity(
                        source_key=self.key, external_ref=ref, title=title[:500],
                        description=summary[:6000], url=link, published_at=pub_dt,
                        raw={"feed": feed_url, "entry_id": str(entry.get("id", ""))},
                    ))
                    if len(result.items) >= max_items:
                        break
        return result
