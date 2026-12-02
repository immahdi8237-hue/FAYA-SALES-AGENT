"""Generic website watcher — public tender/announcement/board pages.

Configure in the source:
{
  "pages": [
    {"url": "https://example.ir/tenders", "search_param": "q",
     "item_selector": ".project-card", "title_selector": "h3",
     "link_selector": "a", "desc_selector": ".description"}
  ]
}
Public pages only; respects robots.txt and the configured rate limit.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import httpx

from app.connectors.base import BaseConnector, ConnectorError, RawOpportunity, SearchResult
from app.services.http_client import async_client

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; FayaSalesAgent/1.0)"}
_robots_cache: dict[str, bool] = {}


async def _robots_allows(client: httpx.AsyncClient, url: str) -> bool:
    parsed = urlparse(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    if origin in _robots_cache:
        return _robots_cache[origin]
    allowed = True
    try:
        r = await client.get(origin + "/robots.txt", timeout=15)
        if r.status_code == 200:
            from urllib.robotparser import RobotFileParser

            rp = RobotFileParser()
            rp.parse(r.text.splitlines())
            allowed = rp.can_fetch("FayaSalesAgent", url)
    except httpx.HTTPError:
        allowed = True  # no robots.txt reachable -> default allow, keep volume low
    _robots_cache[origin] = allowed
    return allowed


class WebsiteGenericConnector(BaseConnector):
    key = "website_generic"
    name = "Generic website watcher"
    name_fa = "پایش وب‌سایت عمومی"
    integration_kind = "public_readonly"

    async def test_connection(self) -> dict[str, Any]:
        pages = (self.source.config or {}).get("pages", [])
        if not pages:
            raise ConnectorError("هیچ صفحه‌ای در تنظیمات منبع پیکربندی نشده است.")
        ok = 0
        errors = []
        async with async_client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
            for p in pages[:5]:
                await self.limiter.acquire()
                try:
                    if not await _robots_allows(client, p["url"]):
                        errors.append(f"{p['url']}: robots.txt اجازه نمی‌دهد")
                        continue
                    r = await client.get(p["url"])
                    if r.status_code == 200:
                        ok += 1
                    else:
                        errors.append(f"{p['url']}: HTTP {r.status_code}")
                except (httpx.HTTPError, KeyError) as exc:
                    errors.append(f"{p.get('url', '?')}: {exc}")
        if ok == 0:
            raise ConnectorError("هیچ صفحه‌ای در دسترس نیست: " + "; ".join(errors))
        return {"ok": True, "pages_ok": ok, "errors": errors, "checked_at": datetime.now(timezone.utc).isoformat()}

    async def search(self, queries: list[str], max_items: int) -> SearchResult:
        from bs4 import BeautifulSoup
        from urllib.parse import urljoin

        pages = (self.source.config or {}).get("pages", [])
        result = SearchResult()
        if not pages:
            raise ConnectorError("هیچ صفحه‌ای پیکربندی نشده است.")
        seen: set[str] = set()
        async with async_client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
            for p in pages:
                if len(result.items) >= max_items:
                    break
                base_url = p.get("url", "")
                if not await _robots_allows(client, base_url):
                    result.errors.append(f"{base_url}: robots.txt اجازه نمی‌دهد")
                    continue
                for q in queries:
                    if len(result.items) >= max_items:
                        break
                    await self.limiter.acquire()
                    url = base_url
                    if p.get("search_param") and q:
                        parsed = urlparse(base_url)
                        params = parse_qsl(parsed.query)
                        params = [(k, v) for k, v in params if k != p["search_param"]]
                        params.append((p["search_param"], q))
                        url = urlunparse(parsed._replace(query=urlencode(params)))
                    try:
                        r = await client.get(url)
                        if r.status_code != 200:
                            result.errors.append(f"{url}: HTTP {r.status_code}")
                            continue
                    except httpx.HTTPError as exc:
                        result.errors.append(f"{url}: {exc}")
                        continue
                    soup = BeautifulSoup(r.text, "html.parser")
                    result.fetched_pages += 1
                    for el in soup.select(p.get("item_selector", "article, .item, tr")):
                        title_el = el.select_one(p["title_selector"]) if p.get("title_selector") else el.find(["h1", "h2", "h3", "a"])
                        link_el = el.select_one(p["link_selector"]) if p.get("link_selector") else el.find("a", href=True)
                        desc_el = el.select_one(p["desc_selector"]) if p.get("desc_selector") else None
                        if not title_el:
                            continue
                        title = title_el.get_text(strip=True)
                        href = urljoin(base_url, link_el["href"]) if link_el and link_el.get("href") else url
                        if len(title) < 5:
                            continue
                        ref = hashlib.sha1(href.encode()).hexdigest()[:20]
                        if ref in seen:
                            continue
                        seen.add(ref)
                        desc = desc_el.get_text(" ", strip=True) if desc_el else el.get_text(" ", strip=True)
                        result.items.append(RawOpportunity(
                            source_key=self.key, external_ref=ref, title=title[:500],
                            description=desc[:6000], url=href,
                            raw={"page": base_url, "query": q},
                        ))
                        if len(result.items) >= max_items:
                            break
        return result
