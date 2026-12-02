"""Duplicate detection (spec §9): URL, external ref, normalized title, and content similarity.

Duplicates are *grouped*, never silently discarded: the first record stays canonical, later
matches link via duplicate_of_id + an OpportunitySource row preserving the original URL.
Near-matches (below the auto-merge threshold) are recorded as candidates for manual review.
"""
from __future__ import annotations

import hashlib
from collections import Counter
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import Opportunity, OpportunitySource
from app.services.normalization import normalize_text, title_signature

AUTO_MERGE_SIMILARITY = 0.92  # >= this: group automatically as duplicate
CANDIDATE_SIMILARITY = 0.75   # >= this: record as candidate for manual review
LOOKBACK_DAYS = 60


def url_hash(url: str) -> str:
    return hashlib.sha256(normalize_text(url or "").encode()).hexdigest()[:32]


def dedup_hash(title: str, description: str) -> str:
    sig = title_signature(title) + "|" + normalize_text(description)[:2000]
    return hashlib.sha256(sig.encode()).hexdigest()[:32]


def jaccard(a: str, b: str) -> float:
    ta, tb = set(normalize_text(a).split()), set(normalize_text(b).split())
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def combined_similarity(title_a: str, desc_a: str, title_b: str, desc_b: str) -> float:
    ts = 1.0 if title_signature(title_a) == title_signature(title_b) else jaccard(title_a, title_b)
    ds = jaccard(desc_a[:2000], desc_b[:2000])
    return round(0.6 * ts + 0.4 * ds, 4)


def find_duplicates(db: Session, title: str, description: str, url: str,
                    source_key: str, external_ref: str) -> tuple[Opportunity | None, list[dict], str]:
    """Returns (auto_duplicate_of, candidates, match_reason).

    Exact URL or same-source external_ref match -> automatic duplicate.
    High content similarity across any source -> automatic duplicate (grouped, links preserved).
    Moderate similarity -> candidate list for manual review.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(days=LOOKBACK_DAYS)
    uhash = url_hash(url)
    query = select(Opportunity).where(
        Opportunity.collected_at >= cutoff,
        Opportunity.is_duplicate.is_(False),
        or_(Opportunity.url_hash == uhash,
            Opportunity.dedup_hash == dedup_hash(title, description),
            Opportunity.title_normalized == normalize_text(title)[:500]),
    ).limit(50)
    rows = db.scalars(query).all()

    candidates: list[dict] = []
    for opp in rows:
        reason = ""
        if url and opp.url_hash == uhash:
            reason = "exact_url"
        elif opp.source_id and source_key and opp.external_ref == external_ref:
            reason = "source_ref"
        if reason:
            return opp, candidates, reason
        sim = combined_similarity(title, description, opp.title, opp.description_raw)
        if sim >= CANDIDATE_SIMILARITY:
            candidates.append({"opportunity_id": opp.id, "similarity": sim,
                               "reason": "content_similarity", "title": opp.title[:120]})
    if candidates:
        candidates.sort(key=lambda c: -c["similarity"])
        top = candidates[0]
        if top["similarity"] >= AUTO_MERGE_SIMILARITY:
            opp = db.get(Opportunity, top["opportunity_id"])
            if opp:
                return opp, candidates[1:], "semantic_similarity"
    return None, candidates, ""


def link_duplicate(db: Session, canonical: Opportunity, dup: Opportunity, reason: str) -> None:
    dup.is_duplicate = True
    dup.duplicate_of_id = canonical.id
    dup.stage = "archived" if dup.stage == "newly_discovered" else dup.stage
    extra = OpportunitySource(
        opportunity_id=canonical.id, source_id=dup.source_id,
        external_ref=dup.external_ref, url=dup.url, url_hash=dup.url_hash,
    )
    db.add(extra)
    db.flush()


def attach_candidates(db: Session, opp: Opportunity, candidates: list[dict]) -> None:
    if candidates:
        existing = {c.get("opportunity_id") for c in (opp.duplicate_candidates or [])}
        merged = list(opp.duplicate_candidates or [])
        for c in candidates:
            if c["opportunity_id"] not in existing:
                merged.append(c)
        opp.duplicate_candidates = merged[:20]
        db.flush()
