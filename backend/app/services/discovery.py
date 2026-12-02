"""Discovery service (spec §8-9): runs connector searches, normalizes, dedups, keyword/semantic
matches, and persists opportunities. Raw source data is kept separate from AI output."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.base import (
    AuthRequiredError,
    CapabilityNotSupportedError,
    ConnectorError,
    RawOpportunity,
)
from app.connectors.registry import get_connector
from app.db.models import (
    ActivityLog,
    ConnectedAccount,
    ConnectorAcceptance,
    Customer,
    Opportunity,
    Source,
)
from app.services import dedup as dedup_svc
from app.services.keyword_engine import build_source_queries, load_active_profiles, match_opportunity
from app.services.normalization import normalize_budget, normalize_text, parse_any_date

log = logging.getLogger("faya.discovery")


def _active_account(db: Session, source: Source) -> ConnectedAccount | None:
    return db.scalar(select(ConnectedAccount)
                     .where(ConnectedAccount.source_id == source.id,
                            ConnectedAccount.status == "active")
                     .order_by(ConnectedAccount.id.desc()).limit(1))


def services_text(db: Session) -> str:
    from app.db.models import Service
    rows = db.scalars(select(Service).where(Service.is_active.is_(True))).all()
    return "، ".join(s.name_fa for s in rows)


async def ingest_raw(db: Session, source: Source, raw: RawOpportunity,
                     svc_text: str, record_activity: bool = True) -> tuple[Opportunity | None, str]:
    """Normalize + dedup + match one raw record. Returns (opportunity_or_None, outcome)."""
    outcome_notes = []
    # normalize
    title = normalize_text(raw.title)[:500] or raw.title[:500]
    desc_norm = normalize_text(raw.description)
    bmin, bmax, currency = normalize_budget(raw.budget_min, raw.budget_max, raw.description)
    uhash = dedup_svc.url_hash(raw.url)
    dhash = dedup_svc.dedup_hash(raw.title, raw.description)

    # exact duplicate already stored?
    existing = db.scalar(select(Opportunity).where(Opportunity.url_hash == uhash).limit(1)) \
        if uhash else None
    if not existing:
        existing = db.scalar(select(Opportunity)
                             .where(Opportunity.source_id == source.id,
                                    Opportunity.external_ref == raw.external_ref)
                             .limit(1)) if raw.external_ref else None
    if existing:
        return None, "already_collected"

    canonical, candidates, reason = dedup_svc.find_duplicates(
        db, raw.title, raw.description, raw.url, source.key, raw.external_ref)

    customer = None
    if raw.customer_name or raw.customer_ref:
        customer = db.scalar(select(Customer)
                             .where(Customer.platform_ref == (raw.customer_ref or raw.customer_name))
                             .limit(1))
        if not customer:
            customer = Customer(name=raw.customer_name or raw.customer_ref,
                                platform_ref=raw.customer_ref or raw.customer_name,
                                source_id=source.id, url=raw.customer_url)
            db.add(customer)
            db.flush()

    # relevance match (keyword first, semantic if enabled)
    match = await match_opportunity(db, raw.title, raw.description, svc_text, source_key=source.key)

    opp = Opportunity(
        source_id=source.id,
        external_ref=raw.external_ref,
        title=raw.title[:500],
        title_normalized=title,
        description_raw=raw.description,
        description_normalized=desc_norm[:8000],
        url=raw.url,
        url_hash=uhash,
        dedup_hash=dhash,
        published_at=parse_any_date(raw.published_at),
        source_updated_at=parse_any_date(raw.updated_at),
        deadline=parse_any_date(raw.deadline),
        budget_min=bmin, budget_max=bmax, currency=currency or "IRR",
        category=raw.category,
        skills=raw.skills or [],
        external_status=raw.external_status,
        proposal_count=raw.proposal_count,
        raw_data=raw.raw or {},
        customer_id=customer.id if customer else None,
        matched_search_profile_id=match.profile_id,
        match_reason=match.match_type + (f": {'، '.join(match.matched_keywords[:5])}" if match.matched_keywords else ""),
        stage="newly_discovered",
        duplicate_candidates=candidates,
        tags=["test_only"] if source.key == "test_adapter" else [],
    )
    if canonical:
        opp.is_duplicate = True
        opp.duplicate_of_id = canonical.id
        db.add(opp)
        db.flush()
        dedup_svc.link_duplicate(db, canonical, opp, reason)
        db.add(ActivityLog(entity_type="opportunity", entity_id=opp.id, action="duplicate_detected",
                           detail={"canonical_id": canonical.id, "reason": reason}))
        db.commit()
        return opp, f"duplicate_of_{canonical.id}"

    db.add(opp)
    db.flush()
    dedup_svc.attach_candidates(db, opp, candidates)
    if not match.matched:
        # kept but flagged irrelevant — never silently discarded (spec §26)
        opp.tags = list(opp.tags or []) + ["unmatched"]
        outcome = "collected_unmatched"
    else:
        outcome = "collected_matched"
    if record_activity:
        db.add(ActivityLog(entity_type="opportunity", entity_id=opp.id, action="discovered",
                           detail={"source": source.key, "match": match.match_type,
                                   "keywords": match.matched_keywords, "semantic_score": match.semantic_relevance,
                                   "candidates": len(candidates)}))
    db.commit()
    db.refresh(opp)
    return opp, outcome


async def run_source_sync(db: Session, source: Source, max_items: int | None = None) -> dict:
    """One discovery cycle for a source. Failures are recorded; other sources continue."""
    from app.db.models import BackgroundJob

    summary = {"source": source.key, "started_at": datetime.now(timezone.utc).isoformat(),
               "collected": 0, "duplicates": 0, "unmatched": 0, "errors": []}
    account = _active_account(db, source)
    if source.key != "test_adapter" and not source.is_enabled:
        summary["errors"].append("منبع غیرفعال است")
        return summary
    try:
        connector = get_connector(source, account)
    except KeyError as exc:
        summary["errors"].append(str(exc))
        return summary

    profiles = load_active_profiles(db)
    queries: list[str] = []
    for p in profiles:
        if p.source_keys and source.key not in p.source_keys:
            continue
        queries.extend(build_source_queries(db, p))
    queries = list(dict.fromkeys(queries))[:10] or ["طراحی سایت"]
    limit = max_items or source.max_items_per_cycle or 25
    svc_text = services_text(db)
    try:
        result = await connector.search(queries, limit)
        summary["errors"].extend(result.errors)
        for raw in result.items:
            try:
                opp, outcome = await ingest_raw(db, source, raw, svc_text)
                if outcome.startswith("duplicate") or outcome == "already_collected":
                    summary["duplicates"] += 1
                elif outcome == "collected_matched":
                    summary["collected"] += 1
                elif outcome == "collected_unmatched":
                    summary["unmatched"] += 1
            except Exception as exc:  # single-record failure must not kill the cycle
                log.exception("ingest failure on %s", source.key)
                summary["errors"].append(f"ingest {raw.external_ref}: {exc}")
        source.last_sync_at = datetime.now(timezone.utc)
        if summary["errors"]:
            source.last_error = "; ".join(summary["errors"][:3])[:2000]
        else:
            source.last_error = ""
        db.commit()
    except AuthRequiredError as exc:
        source.status = "awaiting_credentials" if source.status not in ("awaiting_credentials",) else source.status
        source.last_error = str(exc)[:2000]
        if account:
            account.status = "expired"
        db.commit()
        summary["errors"].append(f"auth_required: {exc}")
        _notify_admins(db, "reauth_required", f"منبع «{source.name_fa or source.name}» نیازمند احراز هویت مجدد است", str(exc))
    except (CapabilityNotSupportedError, ConnectorError) as exc:
        source.last_error = str(exc)[:2000]
        db.commit()
        summary["errors"].append(str(exc))
        _notify_admins(db, "connector_down", f"خطا در کانکتور «{source.name_fa or source.name}»", str(exc))
    except Exception as exc:  # unexpected — log, keep other connectors running
        log.exception("unexpected sync failure %s", source.key)
        source.last_error = f"{type(exc).__name__}: {exc}"[:2000]
        db.commit()
        summary["errors"].append(f"{type(exc).__name__}: {exc}")
    finally:
        try:
            await connector.close()
        except Exception:
            pass
    summary["finished_at"] = datetime.now(timezone.utc).isoformat()
    return summary


def _notify_admins(db: Session, ntype: str, title: str, body: str) -> None:
    from app.services.notifications import notify_role

    notify_role(db, "admin", ntype, title, body, link="/sources", urgency="high")


def record_acceptance(db: Session, source: Source, capability: str, status: str,
                      evidence: dict, notes: str = "") -> ConnectorAcceptance:
    rec = ConnectorAcceptance(source_id=source.id, capability=capability, status=status,
                              tested_at=datetime.now(timezone.utc), evidence=evidence, notes=notes)
    db.add(rec)
    if status == "passed":
        verified = dict(source.verified_capabilities or {})
        verified[capability] = {"tested_at": datetime.now(timezone.utc).isoformat()}
        source.verified_capabilities = verified
    db.commit()
    return rec
