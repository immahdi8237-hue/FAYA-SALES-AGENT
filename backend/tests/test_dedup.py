"""Duplicate detection & grouping (spec §9): URL/ref/content similarity, grouping preserves links."""
from __future__ import annotations

from app.db.models import Opportunity, OpportunitySource
from app.services import dedup as d
from tests.conftest import make_opportunity


def _stored(db, source, **kw):
    """Create an opportunity the way ingest_raw stores it (with dedup hashes populated)."""
    opp = make_opportunity(db, source, **kw)
    opp.url_hash = d.url_hash(opp.url)
    opp.dedup_hash = d.dedup_hash(opp.title, opp.description_raw)
    from app.services.normalization import normalize_text
    opp.title_normalized = normalize_text(opp.title)[:500]
    db.commit()
    db.refresh(opp)
    return opp


def test_url_hash_is_normalized_and_stable():
    assert d.url_hash("HTTPS://Example.com/P/1") == d.url_hash("https://example.com/p/1")
    assert d.url_hash("https://a.com") != d.url_hash("https://b.com")


def test_jaccard_identical_and_disjoint():
    assert d.jaccard("طراحی سایت", "طراحی سایت") == 1.0
    assert d.jaccard("طراحی سایت", "برنامه نویسی موبایل") == 0.0


def test_combined_similarity_identical_is_high():
    sim = d.combined_similarity("طراحی سایت فروشگاهی", "نیاز به فروشگاه آنلاین داریم",
                                "طراحی سایت فروشگاهی", "نیاز به فروشگاه آنلاین داریم")
    assert sim >= d.AUTO_MERGE_SIMILARITY


def test_find_duplicates_exact_url(db, test_source):
    existing = _stored(db, test_source, url="https://example.com/p/100", external_ref="r100",
                       title="پروژه الف", description="توضیح الف")
    canonical, candidates, reason = d.find_duplicates(
        db, "پروژه الف", "توضیح الف", "https://example.com/p/100", "test_adapter", "r999")
    assert reason == "exact_url"
    assert canonical is not None and canonical.id == existing.id


def test_find_duplicates_no_match_returns_none(db, test_source):
    _stored(db, test_source, url="https://example.com/p/1", external_ref="r1",
            title="طراحی اپلیکیشن موبایل", description="یک توضیح کاملاً متفاوت درباره اپلیکیشن")
    canonical, candidates, reason = d.find_duplicates(
        db, "ساخت ربات تلگرام", "نیاز به ربات داریم", "https://other.com/x", "test_adapter", "zz")
    assert canonical is None
    assert reason == ""


def test_find_duplicates_content_similarity_groups(db, test_source):
    title = "طراحی سایت فروشگاهی لوازم جانبی موبایل"
    desc = "برای فروشگاه لوازم جانبی موبایل نیاز به طراحی سایت فروشگاهی با درگاه پرداخت داریم"
    existing = _stored(db, test_source, url="https://a.com/1", external_ref="a1",
                       title=title, description=desc)
    # near-identical content from a different source/url
    canonical, candidates, reason = d.find_duplicates(
        db, title, desc, "https://b.com/2", "test_adapter", "b2")
    assert canonical is not None and canonical.id == existing.id
    assert reason in ("semantic_similarity", "exact_url", "source_ref") or candidates


def test_link_duplicate_preserves_source_link(db, test_source):
    canonical = _stored(db, test_source, url="https://a.com/1", external_ref="a1",
                        title="پروژه یکسان", description="توضیح یکسان")
    dup = _stored(db, test_source, url="https://b.com/2", external_ref="b2",
                  title="پروژه یکسان کپی", description="توضیح یکسان کپی")
    d.link_duplicate(db, canonical, dup, "content_similarity")
    db.commit()
    db.refresh(dup)
    assert dup.is_duplicate is True
    assert dup.duplicate_of_id == canonical.id
    extra = db.query(OpportunitySource).filter_by(opportunity_id=canonical.id).all()
    assert any(e.url == "https://b.com/2" for e in extra)
