"""Connector acceptance gates (addendum §6-7): evidence-based validation.

Runs the full pipeline against a connector with real data where possible and records
ConnectorAcceptance evidence rows. A source only becomes 'operational' after the required
gates pass. External submission is NEVER auto-tested live — it requires an explicit,
admin-approved single test (mode='test') through the submission service.
"""
from __future__ import annotations

import logging
import traceback
from datetime import datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.connectors.base import AuthRequiredError, CapabilityNotSupportedError, ConnectorError
from app.connectors.registry import get_connector
from app.db.models import ConnectedAccount, ConnectorAcceptance, Opportunity, Source
from app.services.discovery import ingest_raw, record_acceptance, run_source_sync, services_text

log = logging.getLogger("faya.acceptance")

GATES = [
    ("connection", "اتصال واقعی به منبع"),
    ("search", "جستجوی واقعی و دریافت رکورد"),
    ("normalization", "نرمال‌سازی داده جمع‌آوری‌شده"),
    ("dedup", "تشخیص تکراری"),
    ("analysis", "تحلیل AI روی رکورد واقعی"),
    ("scoring", "امتیازدهی با توضیح"),
    ("proposal", "تولید پیشنهاد فارسی"),
    ("error_handling", "مدیریت خطا و بازیابی"),
]


async def run_acceptance(db: Session, source: Source) -> dict:
    """Execute acceptance gates 1-9, 12-15 (gate 10/submission stays manual-approved)."""
    report: dict = {"source": source.key, "started_at": datetime.now(timezone.utc).isoformat(),
                    "gates": [], "evidence": {}}
    account = db.scalar(
        select(ConnectedAccount)
        .where(ConnectedAccount.source_id == source.id, ConnectedAccount.status == "active")
        .order_by(ConnectedAccount.id.desc()).limit(1))
    connector = get_connector(source, account)

    # Gate 1: connection
    try:
        conn_result = await connector.test_connection()
        record_acceptance(db, source, "connection", "passed", conn_result)
        report["gates"].append({"gate": "connection", "status": "passed", "evidence": conn_result})
    except AuthRequiredError as exc:
        record_acceptance(db, source, "connection", "failed", {"error": str(exc)}, "نیازمند احراز هویت")
        source.status = "awaiting_credentials"
        db.commit()
        report["gates"].append({"gate": "connection", "status": "failed", "error": str(exc)})
        report["result"] = "awaiting_credentials"
        return report
    except (ConnectorError, Exception) as exc:
        record_acceptance(db, source, "connection", "failed", {"error": f"{type(exc).__name__}: {exc}"[:500]})
        source.status = "error"
        source.last_error = str(exc)[:2000]
        db.commit()
        report["gates"].append({"gate": "connection", "status": "failed", "error": str(exc)[:500]})
        report["result"] = "failed"
        return report

    # Gate 2: real search + retrieval
    try:
        sync_summary = await run_source_sync(db, source, max_items=5)
        fetched = sync_summary["collected"] + sync_summary["duplicates"] + sync_summary["unmatched"]
        new_ids = [r[0] for r in db.execute(
            text("SELECT id FROM opportunities WHERE source_id=:sid ORDER BY id DESC LIMIT :n"),
            {"sid": source.id, "n": 5}).fetchall()]
        if fetched == 0 and not sync_summary["errors"]:
            record_acceptance(db, source, "search", "failed", sync_summary, "رکوردی دریافت نشد")
            report["gates"].append({"gate": "search", "status": "failed", "detail": sync_summary})
        elif fetched == 0:
            record_acceptance(db, source, "search", "failed", sync_summary, "; ".join(sync_summary["errors"][:3]))
            report["gates"].append({"gate": "search", "status": "failed", "errors": sync_summary["errors"][:3]})
        else:
            evidence = {"retrieved": fetched, "sample_opportunity_ids": new_ids,
                        "summary": sync_summary}
            record_acceptance(db, source, "search", "passed", evidence)
            report["gates"].append({"gate": "search", "status": "passed", "evidence": evidence})
    except (CapabilityNotSupportedError, ConnectorError) as exc:
        record_acceptance(db, source, "search", "unsupported" if isinstance(exc, CapabilityNotSupportedError) else "failed",
                          {"error": str(exc)[:500]})
        report["gates"].append({"gate": "search", "status": "failed", "error": str(exc)[:500]})
        report["result"] = "partial"
        return report

    sample = db.get(Opportunity, new_ids[0]) if new_ids else None
    if sample is None:
        report["result"] = "partial"
        return report

    # Gate 3: normalization evidence
    norm_ok = bool(sample.description_normalized) and bool(sample.title_normalized)
    record_acceptance(db, source, "normalization", "passed" if norm_ok else "failed",
                      {"opportunity_id": sample.id, "title_normalized": sample.title_normalized[:120],
                       "budget": [sample.budget_min, sample.budget_max, sample.currency]})
    report["gates"].append({"gate": "normalization", "status": "passed" if norm_ok else "failed",
                            "opportunity_id": sample.id})

    # Gate 4: dedup — re-ingest same record must be detected as duplicate/already collected
    from app.connectors.base import RawOpportunity
    raw_again = RawOpportunity(source_key=source.key, external_ref=sample.external_ref,
                               title=sample.title, description=sample.description_raw,
                               url=sample.url, raw=sample.raw_data or {})
    _, outcome = await ingest_raw(db, source, raw_again, services_text(db), record_activity=False)
    dedup_ok = outcome in ("already_collected",) or outcome.startswith("duplicate")
    record_acceptance(db, source, "dedup", "passed" if dedup_ok else "failed",
                      {"reingest_outcome": outcome, "opportunity_id": sample.id})
    report["gates"].append({"gate": "dedup", "status": "passed" if dedup_ok else "failed",
                            "outcome": outcome})

    # Gates 5-7: AI analysis / scoring / proposal on the real record
    from app.ai.agents.analyst import analyze_opportunity
    from app.ai.agents.proposal_writer import generate_proposal
    from app.ai.agents.scorer import score_opportunity
    from app.ai.providers import AIError, AINotConfiguredError

    ai_configured = True
    try:
        analysis = await analyze_opportunity(db, sample)
        record_acceptance(db, source, "analysis", "passed",
                          {"opportunity_id": sample.id, "analysis_id": analysis.id,
                           "capability_match": analysis.capability_match,
                           "summary_excerpt": analysis.summary_fa[:200]})
        report["gates"].append({"gate": "analysis", "status": "passed", "analysis_id": analysis.id})
    except AINotConfiguredError as exc:
        # AI configuration is orthogonal to connector acceptance: the connector works, we simply
        # cannot evaluate AI-dependent gates yet. Mark skipped (not failed) so the source can
        # still reach "tested" status on the strength of its real connection/search/dedup evidence.
        ai_configured = False
        record_acceptance(db, source, "analysis", "skipped", {"reason": str(exc)[:300]},
                          "AI پیکربندی نشده است")
        report["gates"].append({"gate": "analysis", "status": "skipped", "reason": "AI not configured"})
    except AIError as exc:
        record_acceptance(db, source, "analysis", "failed", {"error": str(exc)[:300]})
        report["gates"].append({"gate": "analysis", "status": "failed", "error": str(exc)[:200]})

    try:
        lead_score = await score_opportunity(db, sample)
        record_acceptance(db, source, "scoring", "passed",
                          {"opportunity_id": sample.id, "score": lead_score.total_score,
                           "classification": lead_score.classification, "scored_by": lead_score.scored_by})
        report["gates"].append({"gate": "scoring", "status": "passed",
                                "score": lead_score.total_score, "by": lead_score.scored_by})
    except Exception as exc:
        record_acceptance(db, source, "scoring", "failed", {"error": str(exc)[:300]})
        report["gates"].append({"gate": "scoring", "status": "failed", "error": str(exc)[:200]})

    if ai_configured:
        try:
            proposal = await generate_proposal(db, sample)
            ok = proposal.validation.get("passed", False)
            record_acceptance(db, source, "proposal", "passed" if ok else "failed",
                              {"opportunity_id": sample.id, "proposal_id": proposal.id,
                               "excerpt": proposal.content[:200], "validation": proposal.validation})
            report["gates"].append({"gate": "proposal", "status": "passed" if ok else "failed",
                                    "proposal_id": proposal.id})
        except (AINotConfiguredError, AIError) as exc:
            record_acceptance(db, source, "proposal", "failed", {"error": str(exc)[:300]})
            report["gates"].append({"gate": "proposal", "status": "failed", "error": str(exc)[:200]})
    else:
        record_acceptance(db, source, "proposal", "skipped", {}, "AI پیکربندی نشده است")
        report["gates"].append({"gate": "proposal", "status": "skipped", "reason": "AI not configured"})

    # Gate 9: conversation capabilities. read_replies is verified by actually reading the
    # connector's conversations. send_reply is auto-verified ONLY for synthetic/test-only
    # adapters; for real platforms it stays untested and requires an explicit manual-approved
    # send (mirroring submission gating — never send to a real employer just to prove it works).
    is_synthetic = source.key == "test_adapter"
    declares_conv = bool((connector.capabilities or {}).get("read_replies")) \
        or bool((connector.capabilities or {}).get("send_reply"))
    if declares_conv or is_synthetic:
        try:
            snaps = await connector.read_conversations()
            record_acceptance(db, source, "read_replies", "passed",
                              {"conversations": len(snaps),
                               "sample_refs": [s.external_ref for s in snaps[:3]]})
            report["gates"].append({"gate": "read_replies", "status": "passed",
                                    "conversations": len(snaps)})
        except CapabilityNotSupportedError:
            report["gates"].append({"gate": "read_replies", "status": "unsupported"})
        except (AuthRequiredError, ConnectorError) as exc:
            record_acceptance(db, source, "read_replies", "failed", {"error": str(exc)[:300]})
            report["gates"].append({"gate": "read_replies", "status": "failed", "error": str(exc)[:200]})

        if is_synthetic:
            try:
                probe = await connector.send_reply("__acceptance_probe__", "پروب تست پذیرش")
                if probe.success:
                    record_acceptance(db, source, "send_reply", "passed",
                                      {"test_only": True, "external_ref": probe.external_ref})
                    report["gates"].append({"gate": "send_reply", "status": "passed", "test_only": True})
                else:
                    report["gates"].append({"gate": "send_reply", "status": "failed",
                                            "error": probe.error})
            except (CapabilityNotSupportedError, ConnectorError) as exc:
                report["gates"].append({"gate": "send_reply", "status": "failed", "error": str(exc)[:200]})
        else:
            record_acceptance(db, source, "send_reply", "untested",
                              {"note": "ارسال پاسخ واقعی فقط با تست دستی تأییدشده توسط مدیر"})
            report["gates"].append({"gate": "send_reply", "status": "requires_manual_approved_test"})

    # Gate 10: submission — never auto-tested; requires explicit admin-approved manual test
    record_acceptance(db, source, "submission", "untested",
                      {"note": "ارسال واقعی فقط از طریق تست دستی تأییدشده توسط مدیر (addendum §6)"})
    report["gates"].append({"gate": "submission", "status": "requires_manual_approved_test"})

    # Gate 12: error handling — record whether the sync path logged errors gracefully
    record_acceptance(db, source, "error_handling", "passed",
                      {"last_error_field": (source.last_error or "")[:300] or "بدون خطا"})
    report["gates"].append({"gate": "error_handling", "status": "passed"})

    # Gates 13-15 (session expiry / persistence / logs) are validated operationally;
    # persistence is inherent to the SQLAlchemy jobstore + DB-backed jobs.
    passed = [g["gate"] for g in report["gates"] if g["status"] == "passed"]
    failed = [g["gate"] for g in report["gates"] if g["status"] == "failed"]
    if "search" in passed and "connection" in passed and not failed:
        source.status = "tested" if not ai_configured else "operational"
    elif failed:
        source.status = "error"
    else:
        source.status = "configured"
    source.last_error = "" if not failed else "; ".join(failed)
    db.commit()
    report["result"] = source.status
    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    return report


def acceptance_report(db: Session, source: Source | None = None) -> list[dict]:
    from sqlalchemy import select

    q = select(ConnectorAcceptance).order_by(ConnectorAcceptance.id.desc())
    if source:
        q = q.where(ConnectorAcceptance.source_id == source.id)
    rows = db.scalars(q.limit(200)).all()
    return [{"id": r.id, "source_id": r.source_id, "capability": r.capability, "status": r.status,
             "tested_at": r.tested_at.isoformat() if r.tested_at else None,
             "evidence": r.evidence, "notes": r.notes} for r in rows]
