"""Keyword & semantic search intelligence (spec §6).

Two layers:
1. Deterministic keyword filtering: include/exclude/synonym matching on normalized Persian text.
2. Semantic relevance screening for profiles with semantic_enabled: a cheap AI classification
   call decides relevance when keywords do not match (catches rephrased needs like
   «پلتفرم مدیریت سفارشات، مشتریان و انبار» without CRM/ERP keywords).
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Keyword, SearchProfile
from app.services.normalization import normalize_text


@dataclass
class MatchResult:
    matched: bool
    profile_id: int | None
    profile_name: str
    matched_keywords: list[str]
    excluded_by: list[str]
    match_type: str  # keyword|semantic|none
    semantic_relevance: float = 0.0


def load_active_profiles(db: Session) -> list[SearchProfile]:
    return list(db.scalars(select(SearchProfile).where(SearchProfile.is_active.is_(True))
                           .order_by(SearchProfile.priority.desc())).all())


def profile_terms(db: Session, profile: SearchProfile) -> tuple[list[Keyword], list[Keyword], list[Keyword]]:
    kws = list(db.scalars(select(Keyword).where(Keyword.search_profile_id == profile.id)).all())
    includes = [k for k in kws if k.kind == "include"]
    excludes = [k for k in kws if k.kind == "exclude"]
    synonyms = [k for k in kws if k.kind == "synonym"]
    return includes, excludes, synonyms


def keyword_match(db: Session, profile: SearchProfile, title: str, description: str) -> tuple[list[str], list[str]]:
    """Returns (matched_include_terms, matched_exclude_terms)."""
    includes, excludes, synonyms = profile_terms(db, profile)
    text = normalize_text(title + " \n " + description)
    matched, excluded = [], []
    for k in includes:
        needle = normalize_text(k.text)
        if not needle:
            continue
        if k.exact_match or profile.exact_match_only:
            hit = needle in text.split(" ") or f" {needle} " in f" {text} "
        else:
            hit = needle in text
        if hit:
            matched.append(k.text)
    # synonyms broaden the include set
    if not matched:
        for k in synonyms:
            if normalize_text(k.text) in text:
                matched.append(k.text)
    for k in excludes:
        if normalize_text(k.text) in text:
            excluded.append(k.text)
    return matched, excluded


def build_source_queries(db: Session, profile: SearchProfile) -> list[str]:
    """Search strings to send to a source connector for this profile."""
    includes, _, _ = profile_terms(db, profile)
    return [k.text for k in includes][:10]  # cap queries per cycle


async def semantic_relevance(db, profile: SearchProfile, title: str, description: str,
                             services_text: str) -> tuple[bool, float, str]:
    """AI-based relevance screening (spec §6 semantic matching). Returns (relevant, score, reason)."""
    from app.ai.providers import AIHub, AIError, AINotConfiguredError

    hub = AIHub(db)
    system = (
        "تو relevance screener فایاتک هستی. تصمیم بگیر آیا نیاز described در آگهی با خدمات شرکت مرتبط است، "
        "حتی اگر کلمات کلیدی عیناً نیامده باشد. فقط JSON برگردان: "
        '{"relevant": true/false, "score": 0.0-1.0, "reason_fa": "..."}'
    )
    user = f"خدمات شرکت:\n{services_text}\n\nعنوان آگهی: {title}\nتوضیحات: {description[:3000]}"
    try:
        resp = await hub.complete("classify", system, user, agent="semantic_screener", expect_json=True)
        data = resp.json()
        return bool(data.get("relevant")), float(data.get("score", 0.0)), str(data.get("reason_fa", ""))
    except (AINotConfiguredError, AIError, ValueError, KeyError):
        return False, 0.0, "AI برای تطبیق معنایی پیکربندی نشده است"


async def match_opportunity(db: Session, title: str, description: str, services_text: str,
                            source_key: str | None = None) -> MatchResult:
    profiles = load_active_profiles(db)
    for profile in profiles:
        if source_key and profile.source_keys and source_key not in profile.source_keys:
            continue
        matched, excluded = keyword_match(db, profile, title, description)
        if excluded:
            continue  # exclusion rules win
        if matched:
            return MatchResult(True, profile.id, profile.name, matched, excluded, "keyword")
    # semantic pass for profiles that allow it
    for profile in profiles:
        if not profile.semantic_enabled:
            continue
        if source_key and profile.source_keys and source_key not in profile.source_keys:
            continue
        relevant, score, reason = await semantic_relevance(db, profile, title, description, services_text)
        if relevant and score >= 0.5:
            return MatchResult(True, profile.id, profile.name, [], [], "semantic", score)
    return MatchResult(False, None, "", [], [], "none")
