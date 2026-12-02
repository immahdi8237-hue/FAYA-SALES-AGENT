"""Regression tests for the generic website crawler (website_generic connector).

These lock in the politeness + robustness guarantees that let the bot crawl honest
public boards without getting rejected, and prove it never fabricates items:

- robots.txt Disallow is honored (surfaced as an error, zero items).
- 429/5xx are retried with backoff honoring Retry-After; exhaustion yields an error.
- Conditional GET (ETag -> If-None-Match -> 304) reuses the cached body.
- Same-origin depth-limited discovery; off-origin links are never followed.
- Duplicate anchors collapse to a single opportunity.

All HTTP is served by httpx.MockTransport — no network access in tests.
"""
from __future__ import annotations

import httpx
import pytest

import app.connectors.website_generic as wg
from app.connectors.website_generic import (
    WebsiteGenericConnector,
    _normalize,
    _origin,
    _same_origin,
)
from app.db.models import Source

ITEM = '<div class="project-list-item"><h6><a href="/project/{n}">پروژه شماره {n}</a></h6>' \
       '<div class="project-info">توضیح پروژه {n}</div></div>'


def board(*nums, extra_links=""):
    body = "".join(ITEM.format(n=n) for n in nums)
    return f"<html><body>{body}{extra_links}</body></html>"


def make_source(config):
    return Source(
        key="website_generic", name="x", name_fa="x", base_url="",
        rate_limit_per_minute=6000, max_items_per_cycle=50, config=config,
    )


def page(url, **over):
    cfg = {
        "url": url, "item_selector": ".project-list-item",
        "title_selector": "h6 a", "link_selector": "h6 a",
        "desc_selector": ".project-info", "max_depth": 0, "max_links": 0,
    }
    cfg.update(over)
    return cfg


def patch_client(monkeypatch, handler):
    transport = httpx.MockTransport(handler)

    def factory(**kwargs):
        kwargs["transport"] = transport
        kwargs.setdefault("trust_env", False)
        return httpx.AsyncClient(**kwargs)

    monkeypatch.setattr(wg, "async_client", factory)


def robots_ok(request):
    return request.url.path == "/robots.txt"


# --- pure helpers -----------------------------------------------------------
def test_normalize_strips_trailing_slash_and_fragment():
    assert _normalize("https://s.test/a/b/") == "https://s.test/a/b"
    assert _normalize("https://s.test/a#frag") == "https://s.test/a"
    assert _normalize("HTTPS://S.TEST/a") == "https://s.test/a"


def test_origin_and_same_origin():
    assert _origin("https://s.test/x/y") == "https://s.test"
    assert _same_origin("https://s.test", "https://s.test/other")
    assert not _same_origin("https://s.test", "https://evil.test/other")


# --- robots -----------------------------------------------------------------
def test_robots_disallow_is_honored_and_surfaced(monkeypatch):
    def handler(request):
        if robots_ok(request):
            return httpx.Response(200, text="User-agent: *\nDisallow: /private\n",
                                  headers={"content-type": "text/plain"})
        return httpx.Response(200, text=board(1))

    patch_client(monkeypatch, handler)
    src = make_source({"crawl": {"max_depth": 0, "max_pages": 5},
                       "pages": [page("https://s.test/private/board")]})
    res = _run(WebsiteGenericConnector(src, None))
    assert res.items == []
    assert any("robots" in e for e in res.errors)


def _run(connector, queries=None, max_items=50):
    import asyncio
    return asyncio.run(connector.search(queries or [""], max_items))


# --- retries ----------------------------------------------------------------
def test_retry_on_429_honoring_retry_after_then_success(monkeypatch):
    calls = {"board": 0}

    def handler(request):
        if robots_ok(request):
            return httpx.Response(404)
        calls["board"] += 1
        if calls["board"] == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(200, text=board(7))

    patch_client(monkeypatch, handler)
    src = make_source({"crawl": {"max_depth": 0, "max_pages": 5},
                       "pages": [page("https://s.test/board")]})
    res = _run(WebsiteGenericConnector(src, None))
    assert calls["board"] >= 2, "must retry after 429"
    assert len(res.items) == 1 and res.items[0].title.startswith("پروژه شماره 7")


def test_retry_exhaustion_records_error_no_fabrication(monkeypatch):
    def handler(request):
        if robots_ok(request):
            return httpx.Response(404)
        return httpx.Response(503)

    patch_client(monkeypatch, handler)
    src = make_source({"crawl": {"max_depth": 0, "max_pages": 5},
                       "pages": [page("https://s.test/board")]})
    res = _run(WebsiteGenericConnector(src, None))
    assert res.items == []
    assert any("503" in e for e in res.errors)


# --- conditional GET --------------------------------------------------------
def test_conditional_get_reuses_cached_body_on_304(monkeypatch):
    seen = {"if_none_match": None, "n": 0}

    def handler(request):
        if robots_ok(request):
            return httpx.Response(404)
        seen["n"] += 1
        if seen["n"] == 1:
            return httpx.Response(200, text=board(3), headers={"ETag": '"abc"'})
        seen["if_none_match"] = request.headers.get("If-None-Match")
        return httpx.Response(304)

    patch_client(monkeypatch, handler)
    src = make_source({"crawl": {"max_depth": 0, "max_pages": 5},
                       "pages": [page("https://s.test/board")]})
    connector = WebsiteGenericConnector(src, None)
    first = _run(connector)
    second = _run(connector)  # same instance -> ETag cache persists
    assert len(first.items) == 1
    assert seen["if_none_match"] == '"abc"', "second fetch must send If-None-Match"
    assert len(second.items) == 1, "304 must still yield items from cache"


# --- depth-limited discovery ------------------------------------------------
def test_depth_limited_same_origin_discovery(monkeypatch):
    fetched = []

    def handler(request):
        if robots_ok(request):
            return httpx.Response(404)
        fetched.append(request.url.path)
        if request.url.path == "/board":
            return httpx.Response(200, text=board(1, extra_links='<a href="/board/2">بعدی</a>'))
        if request.url.path == "/board/2":
            return httpx.Response(200, text=board(2))
        return httpx.Response(404)

    patch_client(monkeypatch, handler)
    # depth 0 -> only the seed page
    src0 = make_source({"crawl": {"max_depth": 0, "max_pages": 10},
                        "pages": [page("https://s.test/board", max_depth=0,
                                       follow_selector="a", link_pattern="/board/", max_links=10)]})
    res0 = _run(WebsiteGenericConnector(src0, None))
    assert len(res0.items) == 1
    assert "/board/2" not in fetched

    # depth 1 -> discovers and fetches the same-origin link
    fetched.clear()
    src1 = make_source({"crawl": {"max_depth": 1, "max_pages": 10},
                        "pages": [page("https://s.test/board", max_depth=1,
                                       follow_selector="a", link_pattern="/board/", max_links=10)]})
    res1 = _run(WebsiteGenericConnector(src1, None))
    assert len(res1.items) == 2
    assert "/board/2" in fetched


def test_off_origin_links_never_followed(monkeypatch):
    fetched = []

    def handler(request):
        if robots_ok(request):
            return httpx.Response(404)
        fetched.append(str(request.url))
        return httpx.Response(200, text=board(1, extra_links='<a href="https://evil.test/x">x</a>'))

    patch_client(monkeypatch, handler)
    src = make_source({"crawl": {"max_depth": 2, "max_pages": 10},
                       "pages": [page("https://s.test/board", max_depth=2,
                                      follow_selector="a", max_links=10)]})
    _run(WebsiteGenericConnector(src, None))
    assert not any("evil.test" in u for u in fetched)


# --- dedup ------------------------------------------------------------------
def test_duplicate_anchors_collapse_to_one_item(monkeypatch):
    dup = ('<div class="project-list-item"><h6><a href="/project/9">پروژه تکراری</a></h6></div>'
           '<div class="project-list-item"><h6><a href="/project/9">پروژه تکراری</a></h6></div>')

    def handler(request):
        if robots_ok(request):
            return httpx.Response(404)
        return httpx.Response(200, text=f"<html><body>{dup}</body></html>")

    patch_client(monkeypatch, handler)
    src = make_source({"crawl": {"max_depth": 0, "max_pages": 5},
                       "pages": [page("https://s.test/board")]})
    res = _run(WebsiteGenericConnector(src, None))
    assert len(res.items) == 1


def test_empty_page_yields_no_items(monkeypatch):
    def handler(request):
        if robots_ok(request):
            return httpx.Response(404)
        return httpx.Response(200, text="<html><body><a href='/login'>ورود</a></body></html>")

    patch_client(monkeypatch, handler)
    src = make_source({"crawl": {"max_depth": 0, "max_pages": 5},
                       "pages": [page("https://s.test/board")]})
    res = _run(WebsiteGenericConnector(src, None))
    assert res.items == []
