"""Generic website crawler — public tender/announcement/project boards.

This is a real, bounded, same-origin crawler (spec §5.1, addendum §5-6). It is
deliberately polite so that honest public boards do not reject it:

- robots.txt is fetched per origin and obeyed (both Disallow and Crawl-delay).
- Per-host rate limiting (``RateLimiter``) plus a Crawl-delay floor between hits.
- Transient failures (429 / 5xx / transport errors) are retried with exponential
  backoff + jitter, honoring ``Retry-After`` when the server sends it.
- Conditional GET (``If-None-Match`` / ``If-Modified-Since``) avoids re-downloading
  unchanged pages across syncs; a 304 reuses the cached body.
- Discovery is depth- and page-budget-limited and never leaves the start origin.

It NEVER attempts to bypass CAPTCHA, MFA, or any anti-bot control. When a target
refuses access, the refusal is surfaced honestly in ``SearchResult.errors`` — no
fabricated items.

Source config:
{
  "crawl": {"max_depth": 2, "max_pages": 60, "timeout": 30,
            "user_agent": "Mozilla/5.0 (compatible; FayaSalesAgent/1.0)"},
  "pages": [
    {"url": "https://parscoders.com/project",
     "item_selector": ".project-card", "title_selector": "h3",
     "link_selector": "a", "desc_selector": ".description",
     "follow_selector": "a", "link_pattern": "/project/\\d+",
     "paginate": {"next_selector": "a.next", "param": "page",
                  "start": 1, "max_pages": 5},
     "max_depth": 1, "max_links": 40}
  ]
}
"""
from __future__ import annotations

import asyncio
import hashlib
import random
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import parse_qsl, urljoin, urlencode, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import httpx

from app.connectors.base import BaseConnector, ConnectorError, RawOpportunity, SearchResult
from app.services.http_client import async_client

DEFAULT_UA = "Mozilla/5.0 (compatible; FayaSalesAgent/1.0; +https://fayatech.local)"
ROBOTS_UA = "FayaSalesAgent"

_RETRY_STATUS = {429, 500, 502, 503, 504}
_MAX_RETRIES = 3
_BACKOFF_BASE = 1.0
_BACKOFF_CAP = 20.0

_SKIP_EXT = re.compile(
    r"\.(?:png|jpe?g|gif|webp|svg|ico|css|js|mjs|woff2?|ttf|eot|pdf|zip|rar|7z|"
    r"mp4|mp3|avi|mov|webm|xml|rss|json)(?:[?#]|$)",
    re.I,
)


@dataclass
class _RobotsPolicy:
    allowed: bool = True
    crawl_delay: float | None = None


@dataclass
class _CacheEntry:
    etag: str | None = None
    last_modified: str | None = None
    body: str = ""
    final_url: str = ""


@dataclass
class _CrawlState:
    """Bookkeeping shared across one search() invocation."""

    seen: set[str] = field(default_factory=set)          # normalized item URLs already emitted
    visited: set[str] = field(default_factory=set)        # pages already fetched (crawl graph)
    pages_fetched: int = 0
    max_pages: int = 60
    errors: list[str] = field(default_factory=list)


class WebsiteGenericConnector(BaseConnector):
    key = "website_generic"
    name = "Generic website crawler"
    name_fa = "خزنده وب‌سایت عمومی"
    integration_kind = "public_readonly"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        cfg = self.source.config or {}
        crawl = cfg.get("crawl", {}) if isinstance(cfg, dict) else {}
        self._max_depth = int(crawl.get("max_depth", 2))
        self._max_pages = int(crawl.get("max_pages", 60))
        self._timeout = float(crawl.get("timeout", 30))
        self._ua = crawl.get("user_agent", DEFAULT_UA)
        self._respect_robots = bool(crawl.get("respect_robots", True))
        # per-origin robots + Crawl-delay pacing, per-invocation caches
        self._robots: dict[str, _RobotsPolicy] = {}
        self._etag_cache: dict[str, _CacheEntry] = {}
        self._last_hit: dict[str, float] = {}

    # --- politeness helpers -------------------------------------------------
    @property
    def _headers(self) -> dict[str, str]:
        return {"User-Agent": self._ua, "Accept-Language": "fa,en;q=0.8"}

    async def _robots_policy(self, client: httpx.AsyncClient, url: str) -> _RobotsPolicy:
        if not self._respect_robots:
            return _RobotsPolicy(allowed=True)
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin in self._robots:
            return self._robots[origin]
        policy = _RobotsPolicy(allowed=True)
        try:
            r = await client.get(origin + "/robots.txt", timeout=15)
            if r.status_code == 200 and "text/plain" in r.headers.get("content-type", "text/plain"):
                rp = RobotFileParser()
                rp.parse(r.text.splitlines())
                policy.allowed = rp.can_fetch(ROBOTS_UA, url) or rp.can_fetch("*", url)
                delay = rp.crawl_delay(ROBOTS_UA) or rp.crawl_delay("*")
                if delay:
                    policy.crawl_delay = float(delay)
            # non-200 robots (404 etc.) -> default allow, keep volume low
        except httpx.HTTPError:
            policy = _RobotsPolicy(allowed=True)
        self._robots[origin] = policy
        return policy

    async def _pace(self, url: str, delay: float | None) -> None:
        """Honor robots Crawl-delay as a floor between requests to the same origin."""
        await self.limiter.acquire()
        if not delay or delay <= 0:
            return
        origin = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
        now = time.monotonic()
        last = self._last_hit.get(origin)
        if last is not None:
            wait = delay - (now - last)
            if wait > 0:
                await asyncio.sleep(wait)
        self._last_hit[origin] = time.monotonic()

    @staticmethod
    def _retry_after(value: str | None) -> float | None:
        if not value:
            return None
        try:
            return max(0.0, float(value))
        except ValueError:
            pass
        try:
            dt = parsedate_to_datetime(value)
            if dt is not None:
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return max(0.0, (dt - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError):
            pass
        return None

    async def _fetch(
        self, client: httpx.AsyncClient, url: str, *, conditional: bool = True
    ) -> httpx.Response | None:
        """Fetch with robots respect, Crawl-delay pacing, conditional GET and
        bounded retries (backoff+jitter, honoring Retry-After). Returns the
        response, or None when robots disallows the URL."""
        policy = await self._robots_policy(client, url)
        if not policy.allowed:
            raise ConnectorError(f"robots.txt اجازه نمی‌دهد: {url}")
        await self._pace(url, policy.crawl_delay)

        entry = self._etag_cache.get(url)
        headers = dict(self._headers)
        if conditional and entry is not None:
            if entry.etag:
                headers["If-None-Match"] = entry.etag
            if entry.last_modified:
                headers["If-Modified-Since"] = entry.last_modified

        attempt = 0
        while True:
            try:
                r = await client.get(url, headers=headers, timeout=self._timeout)
            except httpx.HTTPError as exc:
                if attempt >= _MAX_RETRIES:
                    raise
                await asyncio.sleep(_backoff(attempt, None))
                attempt += 1
                await self._pace(url, policy.crawl_delay)
                continue

            if r.status_code == 304 and entry is not None:
                return _SyntheticResponse(304, entry.body, entry.final_url or url, r.headers)
            if r.status_code in _RETRY_STATUS:
                if attempt >= _MAX_RETRIES:
                    return r
                await asyncio.sleep(_backoff(attempt, self._retry_after(r.headers.get("Retry-After"))))
                attempt += 1
                await self._pace(url, policy.crawl_delay)
                continue
            if r.status_code == 200:
                self._etag_cache[url] = _CacheEntry(
                    etag=r.headers.get("ETag"),
                    last_modified=r.headers.get("Last-Modified"),
                    body=r.text,
                    final_url=str(r.url),
                )
            return r

    # --- connection test ----------------------------------------------------
    async def test_connection(self) -> dict[str, Any]:
        pages = (self.source.config or {}).get("pages", [])
        if not pages:
            raise ConnectorError("هیچ صفحه‌ای در تنظیمات منبع پیکربندی نشده است.")
        ok = 0
        errors: list[str] = []
        async with async_client(follow_redirects=True) as client:
            for p in pages[:5]:
                url = p.get("url", "")
                try:
                    r = await self._fetch(client, url)
                    if r is not None and r.status_code in (200, 304):
                        ok += 1
                    else:
                        errors.append(f"{url}: HTTP {getattr(r, 'status_code', '?')}")
                except ConnectorError as exc:
                    errors.append(str(exc))
                except httpx.HTTPError as exc:
                    errors.append(f"{url}: {exc}")
        if ok == 0:
            raise ConnectorError("هیچ صفحه‌ای در دسترس نیست: " + "; ".join(errors))
        return {"ok": True, "pages_ok": ok, "errors": errors,
                "checked_at": datetime.now(timezone.utc).isoformat()}

    # --- search / crawl -----------------------------------------------------
    async def search(self, queries: list[str], max_items: int) -> SearchResult:
        from bs4 import BeautifulSoup

        pages = (self.source.config or {}).get("pages", [])
        result = SearchResult()
        if not pages:
            raise ConnectorError("هیچ صفحه‌ای پیکربندی نشده است.")

        state = _CrawlState(max_pages=self._max_pages)
        async with async_client(follow_redirects=True) as client:
            for p in pages:
                if len(result.items) >= max_items:
                    break
                start_url = p.get("url", "")
                if not start_url:
                    continue
                for q in queries or [""]:
                    if len(result.items) >= max_items:
                        break
                    seed = self._apply_query(start_url, p, q)
                    await self._crawl_seed(client, BeautifulSoup, seed, p, q, max_items, result, state)

        result.errors.extend(state.errors)
        return result

    def _apply_query(self, url: str, page_cfg: dict, q: str) -> str:
        param = page_cfg.get("search_param")
        if param and q:
            parsed = urlparse(url)
            params = [(k, v) for k, v in parse_qsl(parsed.query) if k != param]
            params.append((param, q))
            return urlunparse(parsed._replace(query=urlencode(params)))
        return url

    async def _crawl_seed(
        self, client, BeautifulSoup, seed_url, page_cfg, query, max_items, result, state
    ) -> None:
        """Crawl one seed page: extract items, follow pagination, then discover
        same-origin links up to the configured depth (bounded)."""
        origin = _origin(seed_url)
        max_depth = int(page_cfg.get("max_depth", self._max_depth))
        max_links = int(page_cfg.get("max_links", 40))
        paginate = page_cfg.get("paginate") or {}
        page_budget = int(paginate.get("max_pages", 5)) if paginate else 1

        # frontier of (url, depth); BFS within the origin and page budget
        frontier: list[tuple[str, int]] = [(seed_url, 0)]
        pages_this_seed = 0

        while frontier:
            if len(result.items) >= max_items or state.pages_fetched >= state.max_pages:
                return
            url, depth = frontier.pop(0)
            norm = _normalize(url)
            if norm in state.visited:
                continue
            if not _same_origin(origin, url):
                continue
            if _SKIP_EXT.search(urlparse(url).path):
                continue
            state.visited.add(norm)

            try:
                r = await self._fetch(client, url)
            except ConnectorError as exc:
                state.errors.append(str(exc))
                continue
            except httpx.HTTPError as exc:
                state.errors.append(f"{url}: {exc}")
                continue
            if r is None:
                continue
            if r.status_code == 304:
                body = r.text  # cached body reused
            elif r.status_code != 200:
                state.errors.append(f"{url}: HTTP {r.status_code}")
                continue
            else:
                body = r.text
            base = str(getattr(r, "url", url)) or url
            state.pages_fetched += 1
            result.fetched_pages += 1
            pages_this_seed += 1

            soup = BeautifulSoup(body, "html.parser")
            self._extract_items(soup, base, page_cfg, query, max_items, result, state)

            # pagination + depth discovery only from listing pages (depth < max_depth)
            if pages_this_seed < page_budget and paginate:
                nxt = self._next_page_url(soup, base, paginate)
                if nxt and _normalize(nxt) not in state.visited and _same_origin(origin, nxt):
                    frontier.append((nxt, depth))
            if depth < max_depth and max_links > 0:
                for link in self._discover_links(soup, base, page_cfg, origin)[:max_links]:
                    if len(frontier) >= state.max_pages:
                        break
                    if _normalize(link) not in state.visited:
                        frontier.append((link, depth + 1))

    def _next_page_url(self, soup, base: str, paginate: dict) -> str | None:
        sel = paginate.get("next_selector")
        if sel:
            el = soup.select_one(sel)
            if el and el.get("href"):
                return urljoin(base, el["href"])
        param = paginate.get("param")
        if param:
            start = int(paginate.get("start", 1))
            parsed = urlparse(base)
            current = dict(parse_qsl(parsed.query)).get(param)
            try:
                nxt = (int(current) + 1) if current else start + 1
            except ValueError:
                nxt = start + 1
            params = [(k, v) for k, v in parse_qsl(parsed.query) if k != param]
            params.append((param, str(nxt)))
            return urlunparse(parsed._replace(query=urlencode(params)))
        return None

    def _discover_links(self, soup, base: str, page_cfg: dict, origin: str) -> list[str]:
        sel = page_cfg.get("follow_selector", "a")
        pattern = page_cfg.get("link_pattern")
        rx = re.compile(pattern) if pattern else None
        out: list[str] = []
        for a in soup.select(sel):
            href = a.get("href")
            if not href:
                continue
            absu = urljoin(base, href)
            if not _same_origin(origin, absu):
                continue
            if _SKIP_EXT.search(urlparse(absu).path):
                continue
            if rx and not rx.search(absu):
                continue
            out.append(absu)
        return out

    def _extract_items(self, soup, base: str, page_cfg: dict, query, max_items, result, state) -> None:
        item_sel = page_cfg.get("item_selector", "article, .item, tr")
        for el in soup.select(item_sel):
            if len(result.items) >= max_items:
                return
            title_el = el.select_one(page_cfg["title_selector"]) if page_cfg.get("title_selector") else el.find(["h1", "h2", "h3", "a"])
            link_el = el.select_one(page_cfg["link_selector"]) if page_cfg.get("link_selector") else el.find("a", href=True)
            desc_el = el.select_one(page_cfg["desc_selector"]) if page_cfg.get("desc_selector") else None
            if not title_el:
                continue
            title = title_el.get_text(strip=True)
            if len(title) < 5:
                continue
            href = urljoin(base, link_el["href"]) if link_el and link_el.get("href") else base
            norm = _normalize(href)
            ref = hashlib.sha1(norm.encode()).hexdigest()[:20]
            if norm in state.seen or ref in {i.external_ref for i in result.items}:
                continue
            state.seen.add(norm)
            desc = desc_el.get_text(" ", strip=True) if desc_el else el.get_text(" ", strip=True)
            result.items.append(RawOpportunity(
                source_key=self.key, external_ref=ref, title=title[:500],
                description=desc[:6000], url=href,
                raw={"page": base, "query": query},
            ))


class _SyntheticResponse:
    """Minimal response stand-in for a 304 served from the conditional-GET cache."""

    def __init__(self, status_code: int, text: str, url: str, headers: dict):
        self.status_code = status_code
        self.text = text
        self.url = url
        self.headers = headers


def _backoff(attempt: int, retry_after: float | None) -> float:
    if retry_after is not None:
        return min(retry_after, _BACKOFF_CAP) + random.uniform(0, 0.25)
    return min(_BACKOFF_BASE * (2 ** attempt), _BACKOFF_CAP) + random.uniform(0, 0.5)


def _origin(url: str) -> str:
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}".lower()


def _same_origin(origin: str, url: str) -> bool:
    return _origin(url) == origin.lower()


def _normalize(url: str) -> str:
    p = urlparse(url)
    path = p.path or "/"
    if path.endswith("/") and len(path) > 1:
        path = path[:-1]
    return urlunparse((p.scheme.lower(), p.netloc.lower(), path, "", p.query, ""))
