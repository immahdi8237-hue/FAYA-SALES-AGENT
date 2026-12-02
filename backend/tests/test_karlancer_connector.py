"""Regression tests for the Karlancer server-rendered search scraper.

Karlancer's project search is SSR at /search?query=... and project links are slug-based
(/projects/<slug>-<uniqueId>). These tests lock in the parsing that replaced the old broken
/projects?q= path (HTTP 404) and numeric-only regex (which never matched).
"""
from urllib.parse import quote

from app.connectors.karlancer import (
    BOILERPLATE,
    PROJECT_HREF_RE,
    SEARCH_URL,
    _clean_card,
    _parse_projects,
)
from app.services.normalization import normalize_budget

SLUG_ENC = quote("طراحی-سایت-اختصاصی-w963nmw598n3")

CARD_HTML = f"""
<html><body>
  <a href="/post-job">ثبت پروژه رایگان</a>
  <div class="bg-white br-9 card-hover p-30-20">
    <a href="/projects/{SLUG_ENC}">طراحی و راه اندازی وب سایت اختصاصی</a>
    <span>۱۰ دقیقه پیش</span>
    <span>بودجه ۲۰,۰۰۰,۰۰۰ تومان</span>
    <span>زمان پیشنهادی ۶۰ روز</span>
    <span>تهران</span>
    <a href="/projects/{SLUG_ENC}">مشاهده پروژه</a>
    <a href="/projects/{SLUG_ENC}">ثبت پیشنهاد روی پروژه</a>
    <p>یک سایت نوشته شده از پایه مناسب کسب و کار من است</p>
    <span>کپی لینک klnc.ir/l/j71zydgj</span>
  </div>
</body></html>
"""


def test_search_url_targets_real_endpoint():
    # The old /projects?q= path 404s; search must hit the working SSR endpoint with ?query=.
    assert SEARCH_URL == "https://www.karlancer.com/search?query={q}"
    assert "karlancer.com/search?query=" in SEARCH_URL.format(q=quote("طراحی سایت"))


def test_project_href_regex_matches_slug_not_only_numeric():
    assert PROJECT_HREF_RE.search("/projects/طراحی-سایت-w963nmw598n3")
    assert PROJECT_HREF_RE.search(f"/projects/{SLUG_ENC}")
    # nav/non-project links must not match
    assert not PROJECT_HREF_RE.search("/post-job")
    assert not PROJECT_HREF_RE.search("/jobs/web-design")
    assert not PROJECT_HREF_RE.search("/projects/")


def test_parse_projects_extracts_one_real_lead():
    items = _parse_projects(CARD_HTML, "طراحی سایت")
    assert len(items) == 1, "duplicate anchors for one slug must collapse to a single opportunity"
    it = items[0]
    # title is the real project title, never a boilerplate button label
    assert it.title == "طراحی و راه اندازی وب سایت اختصاصی"
    assert it.title not in BOILERPLATE
    assert "مشاهده پروژه" not in it.title
    # external_ref is the decoded slug; url keeps the encoded slug and is canonical
    assert it.external_ref == "طراحی-سایت-اختصاصی-w963nmw598n3"
    assert it.url == f"https://www.karlancer.com/projects/{SLUG_ENC}"
    assert it.source_key == "karlancer"
    assert it.currency == "IRR"


def test_parse_projects_description_carries_real_budget_for_normalizer():
    it = _parse_projects(CARD_HTML, "طراحی سایت")[0]
    bmin, bmax, cur = normalize_budget(None, None, it.description)
    assert bmin == 20_000_000 and bmax == 20_000_000 and cur == "IRR"
    # real project body text is retained
    assert "یک سایت نوشته شده از پایه" in it.description


def test_clean_card_strips_boilerplate_and_shortlink():
    cleaned = _clean_card("ثبت پیشنهاد روی پروژه بودجه ۵,۰۰۰,۰۰۰ تومان کپی لینک klnc.ir/l/abc123 مشاهده پروژه")
    assert "klnc.ir" not in cleaned
    assert "مشاهده پروژه" not in cleaned
    assert "ثبت پیشنهاد روی پروژه" not in cleaned
    assert "بودجه" in cleaned


def test_parse_projects_on_non_result_html_is_empty():
    # A 404 / challenge / empty page yields no opportunities rather than fabricated ones.
    assert _parse_projects("<html><body><a href='/login'>ورود</a></body></html>", "x") == []
    assert _parse_projects("", "x") == []
