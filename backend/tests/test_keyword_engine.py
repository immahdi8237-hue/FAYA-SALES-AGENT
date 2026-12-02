"""Keyword include/exclude/synonym engine and relevance matching (spec §6)."""
from __future__ import annotations

from app.db.models import Keyword, SearchProfile
from app.services import keyword_engine as ke
from tests.conftest import arun


def _profile(db, includes, excludes=(), synonyms=(), name="test-profile", semantic=False):
    sp = SearchProfile(name=name, is_active=True, semantic_enabled=semantic)
    db.add(sp)
    db.commit()
    db.refresh(sp)
    for t in includes:
        db.add(Keyword(search_profile_id=sp.id, text=t, kind="include"))
    for t in excludes:
        db.add(Keyword(search_profile_id=sp.id, text=t, kind="exclude"))
    for t in synonyms:
        db.add(Keyword(search_profile_id=sp.id, text=t, kind="synonym"))
    db.commit()
    return sp


def test_load_active_profiles_returns_seeded(db):
    profiles = ke.load_active_profiles(db)
    assert len(profiles) >= 1


def test_keyword_match_include_hit(db):
    sp = _profile(db, ["طراحی سایت", "فروشگاه اینترنتی"])
    matched, excluded = ke.keyword_match(db, sp, "طراحی سایت فروشگاهی", "نیاز به فروشگاه داریم")
    assert "طراحی سایت" in matched
    assert excluded == []


def test_keyword_match_exclude_hit(db):
    sp = _profile(db, ["طراحی سایت"], excludes=["استخدام"])
    matched, excluded = ke.keyword_match(db, sp, "استخدام طراح سایت", "به یک طراح نیاز داریم")
    assert "استخدام" in excluded


def test_keyword_match_synonym_broadens(db):
    sp = _profile(db, ["طراحی وب‌سایت"], synonyms=["سایت"])
    # no exact include match, but a synonym appears
    matched, excluded = ke.keyword_match(db, sp, "راه‌اندازی سایت شرکتی", "توضیحات")
    assert matched  # synonym matched


def test_build_source_queries_caps_at_ten(db):
    sp = _profile(db, [f"کلیدواژه{i}" for i in range(15)])
    queries = ke.build_source_queries(db, sp)
    assert len(queries) == 10


def test_match_opportunity_relevant(db):
    result = arun(ke.match_opportunity(db, "طراحی سایت فروشگاهی لوازم جانبی",
                                       "نیاز به طراحی فروشگاه اینترنتی داریم", "طراحی سایت"))
    assert result.matched is True
    assert result.match_type == "keyword"


def test_match_opportunity_excluded_wins(db):
    result = arun(ke.match_opportunity(db, "استخدام منشی دفتری",
                                       "به یک منشی آشنا به ورد نیاز داریم", "طراحی سایت"))
    assert result.matched is False


def test_match_opportunity_irrelevant_no_ai(db):
    # nothing matches keywords and AI semantic screening is unconfigured -> not matched
    result = arun(ke.match_opportunity(db, "فروش زمین کشاورزی",
                                       "قطعه زمین در کرج", "طراحی سایت"))
    assert result.matched is False
