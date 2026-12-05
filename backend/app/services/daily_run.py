"""Daily operation orchestrator (addendum §2): the same workflow runs for both the manual
"Start Daily Operation" button and the scheduled daily job.

Guarantees:
- Single-flight execution via a unique BackgroundJob.lock_key (no duplicate daily runs).
- Per-source isolation: one connector failure never stops the others.
- Evidence-based reporting: every report item links to real records; nothing simulated.
- Deterministic gates: AI decisions never bypass submission/approval policies.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import SessionLocal
from app.db.models import (
    BackgroundJob,
    ExecutionReport,
    Opportunity,
    OpportunityAnalysis,
    Proposal,
    Source,
)

log = logging.getLogger("faya.daily_run")

DAILY_LOCK_KEY = "daily_run_active"
ANALYZE_MIN_SCORE = 0  # analyze everything matched; scoring decides priority
PROPOSAL_MIN_SCORE_DEFAULT = 50  # generate proposals for moderate+ unless policy says otherwise


def _acquire_lock(db: Session, kind: str, lock_key: str, payload: dict) -> BackgroundJob | None:
    job = BackgroundJob(kind=kind, payload=payload, status="running", lock_key=lock_key,
                        started_at=datetime.now(timezone.utc), attempts=1)
    db.add(job)
    try:
        db.commit()
        return job
    except IntegrityError:
        db.rollback()
        return None


def _release_lock(db: Session, job: BackgroundJob, status: str, result: dict | None = None,
                  error: str = "") -> None:
    job.status = status
    job.finished_at = datetime.now(timezone.utc)
    job.result = result or {}
    job.last_error = error[:2000]
    job.lock_key = None  # free the slot for the next run
    db.commit()


async def execute_daily_run(run_kind: str = "manual", triggered_by: str = "system") -> dict:
    """Full daily workflow. Safe to call from the scheduler or an API request."""
    db = SessionLocal()
    try:
        job = _acquire_lock(db, "daily_run", DAILY_LOCK_KEY,
                            {"run_kind": run_kind, "triggered_by": triggered_by})
        if job is None:
            return {"started": False, "reason": "یک اجرای روزانه دیگر در جریان است"}
        report = ExecutionReport(run_kind=run_kind, background_job_id=job.id,
                                 started_at=datetime.now(timezone.utc), status="running")
        db.add(report)
        db.commit()
        db.refresh(report)
        try:
            stats = await _run_workflow(db, report)
            report.status = "partial" if stats.get("errors") else "success"
        except Exception as exc:
            log.exception("daily run failed")
            report.status = "failed"
            report.errors = list(report.errors or []) + [f"{type(exc).__name__}: {exc}"]
            _release_lock(db, job, "failed", error=str(exc))
            db.commit()
            return {"started": True, "job_id": job.id, "report_id": report.id, "status": "failed"}
        report.finished_at = datetime.now(timezone.utc)
        db.commit()
        _release_lock(db, job, "success", result={"report_id": report.id, "stats": report.stats})
        return {"started": True, "job_id": job.id, "report_id": report.id, "status": report.status}
    finally:
        db.close()


async def _run_workflow(db: Session, report: ExecutionReport) -> dict:
    from app.services.analytics import dashboard_stats
    from app.services.assignment import auto_assign
    from app.services.conversations import check_conversations
    from app.services.discovery import run_source_sync
    from app.services.followup import run_due_followups, schedule_followups
    from app.services.notifications import notify_role, notify_user
    from app.services.submission import can_auto_submit, resolve_policy, submit_proposal

    errors: list[str] = []
    per_source: list[dict] = []
    collected_ids: list[int] = []

    # 1-6. connector health + discovery + normalization + dedup per enabled source
    sources = db.scalars(select(Source).where(Source.is_enabled.is_(True))).all()
    if not sources:
        errors.append("هیچ منبع فعالی پیکربندی نشده است")
    for source in sources:
        try:
            summary = await run_source_sync(db, source)
        except Exception as exc:  # defensive: keep other connectors running
            log.exception("source sync crashed: %s", source.key)
            summary = {"source": source.key, "errors": [f"{type(exc).__name__}: {exc}"]}
        per_source.append(summary)
        errors.extend(f"[{source.key}] {e}" for e in summary.get("errors", []))

    # new matched opportunities from this run
    new_opps = db.scalars(
        select(Opportunity).where(Opportunity.collected_at >= report.started_at,
                                  Opportunity.is_duplicate.is_(False))
    ).all()
    matched = [o for o in new_opps if "unmatched" not in (o.tags or [])]
    collected_ids = [o.id for o in new_opps]

    # 7-8. analysis + scoring
    from app.ai.agents.analyst import analyze_opportunity
    from app.ai.agents.scorer import score_opportunity
    from app.ai.providers import AIError, AICostLimitError, AINotConfiguredError

    analyzed = scored = 0
    ai_unavailable = False
    for opp in matched:
        existing = db.scalar(select(OpportunityAnalysis)
                             .where(OpportunityAnalysis.opportunity_id == opp.id).limit(1))
        try:
            if not existing:
                await analyze_opportunity(db, opp)
                analyzed += 1
            await score_opportunity(db, opp)
            scored += 1
        except AICostLimitError as exc:
            ai_unavailable = True
            errors.append(f"cost_limit: {exc}")
            break
        except (AINotConfiguredError, AIError) as exc:
            ai_unavailable = True
            try:
                await score_opportunity(db, opp)  # heuristic fallback keeps scoring alive
                scored += 1
            except Exception:
                pass
            errors.append(f"ai {opp.id}: {exc}")
        except Exception as exc:
            log.exception("analysis/scoring failed for %s", opp.id)
            errors.append(f"analysis {opp.id}: {exc}")

    db.expire_all()
    matched = db.scalars(select(Opportunity).where(Opportunity.id.in_([o.id for o in matched]))).all() if matched else []

    # 9. proposal generation for qualified opportunities above threshold
    from app.ai.agents.proposal_writer import generate_proposal
    proposals_info = []
    generated = 0
    for opp in matched:
        if (opp.score or 0) < PROPOSAL_MIN_SCORE_DEFAULT:
            continue
        if opp.stage in ("lost", "archived", "won"):
            continue
        existing = db.scalar(select(Proposal).where(Proposal.opportunity_id == opp.id).limit(1))
        if existing:
            proposals_info.append({"id": existing.id, "opportunity_id": opp.id, "status": existing.status})
            continue
        try:
            p = await generate_proposal(db, opp)
            generated += 1
            proposals_info.append({"id": p.id, "opportunity_id": opp.id, "status": p.status})
            if p.status == "awaiting_approval":
                opp.stage = "awaiting_approval"
                db.commit()
        except AICostLimitError as exc:
            errors.append(f"cost_limit: {exc}")
            break
        except (AINotConfiguredError, AIError) as exc:
            errors.append(f"proposal {opp.id}: {exc}")
        except Exception as exc:
            log.exception("proposal generation failed for %s", opp.id)
            errors.append(f"proposal {opp.id}: {exc}")

    # 10. submission strictly per approval policy
    submissions_info = []
    submitted = 0
    awaiting = db.scalars(select(Proposal).where(Proposal.status == "awaiting_approval")).all()
    for proposal in awaiting:
        opp = db.get(Opportunity, proposal.opportunity_id)
        if not opp:
            continue
        source = db.get(Source, opp.source_id)
        policy = resolve_policy(db, source)
        ok, reason = can_auto_submit(db, opp, proposal, policy)
        if not ok:
            continue
        try:
            sub = await submit_proposal(db, proposal, None,
                                        mode="conditional_auto" if policy.approval_mode == "B_conditional_auto" else "autonomous")
            submissions_info.append({"id": sub.id, "opportunity_id": opp.id, "status": sub.status,
                                     "external_ref": sub.external_ref, "error": sub.error_detail})
            if sub.status == "confirmed":
                submitted += 1
        except Exception as exc:
            log.exception("submission failed")
            errors.append(f"submission {proposal.id}: {exc}")

    # 11. conversation checks on sources with verified read_replies
    new_responses = []
    for source in sources:
        if not (source.verified_capabilities or {}).get("read_replies"):
            continue
        try:
            conv_summary = await check_conversations(db, source)
            errors.extend(f"[{source.key}/conv] {e}" for e in conv_summary.get("errors", []))
            per_source.append(conv_summary)
        except Exception as exc:
            log.exception("conversation check failed %s", source.key)
            errors.append(f"[{source.key}/conv] {exc}")
    from app.db.models import Message
    recent_inbound = db.scalars(
        select(Message)
        .where(Message.created_at >= report.started_at, Message.direction == "inbound")
    ).all()
    for m in recent_inbound:
        new_responses.append({"message_id": m.id, "conversation_id": m.conversation_id, "intent": m.intent})

    # 12. follow-up tasks
    try:
        followups_created = schedule_followups(db)
        followup_run = await run_due_followups(db)
        errors.extend(f"[followup] {e}" for e in followup_run.get("errors", []))
    except Exception as exc:
        log.exception("followup engine failed")
        followups_created = 0
        followup_run = {"error": str(exc)}
        errors.append(f"[followup] {exc}")

    # 13. escalation of high-value opportunities without owner
    escalated = 0
    high_value = db.scalars(select(Opportunity).where(
        Opportunity.score >= 85, Opportunity.owner_id.is_(None),
        Opportunity.is_duplicate.is_(False),
        Opportunity.stage.not_in(["won", "lost", "archived"]))).all()
    for opp in high_value:
        user = auto_assign(db, opp)
        if user:
            escalated += 1
            notify_user(db, user, "high_value_opportunity",
                        f"فرصت با امتیاز {opp.score} به شما اختصاص یافت",
                        f"{opp.title}\nامتیاز: {opp.score}\nمنبع: {opp.source_id}",
                        link=f"/opportunities/{opp.id}", urgency="high")

    # 14. marketing line (autopilot): content, distribution, nurture, derived metrics
    marketing_summary = {}
    try:
        from app.services.marketing_autopilot import run_marketing_cycle

        marketing_summary = await run_marketing_cycle(db)
        errors.extend(f"[marketing] {e}" for e in marketing_summary.get("errors", []))
    except Exception as exc:
        log.exception("marketing cycle failed")
        marketing_summary = {"error": str(exc)}
        errors.append(f"[marketing] {exc}")

    # 15. execution report
    stats = dashboard_stats(db)
    recommendations = []
    if not sources:
        recommendations.append("حداقل یک منبع را از صفحه «منابع» فعال و تست اتصال کنید.")
    if ai_unavailable:
        recommendations.append("ارائه‌دهنده AI را از پنل مدیریت پیکربندی کنید تا تحلیل و پیشنهاد خودکار فعال شود.")
    if any("awaiting_credentials" in str(s) for s in per_source):
        recommendations.append("یک یا چند منبع نیازمند احراز هویت مجدد هستند — صفحه «اتصال حساب‌ها» را بررسی کنید.")
    if submissions_info and all(s["status"] == "failed" for s in submissions_info):
        recommendations.append("همه ارسال‌های خودکار ناموفق بودند — لاگ ارسال‌ها را بررسی کنید.")
    proposals_awaiting = stats.get("proposals_awaiting_approval", 0)
    if proposals_awaiting:
        recommendations.append(f"{proposals_awaiting} پیشنهاد در انتظار تأیید انسانی است.")
    if marketing_summary.get("campaigns", 0) == 0:
        recommendations.append("هیچ کمپین بازاریابی فعالی نیست — برای راه‌اندازی خط بازاریابی از بخش «بازاریابی» یک کمپین بسازید.")
    if marketing_summary.get("staged_for_approval", 0):
        recommendations.append(f"{marketing_summary['staged_for_approval']} قطعه محتوای بازاریابی در انتظار تأیید/انتشار است.")

    report.stats = {
        "sources_checked": [s.key for s in sources],
        "opportunities_collected": len(collected_ids),
        "matched_relevant": len(matched),
        "analyzed": analyzed,
        "scored": scored,
        "proposals_generated": generated,
        "proposals_awaiting_approval": proposals_awaiting,
        "submissions_attempted": len(submissions_info),
        "submissions_confirmed": submitted,
        "new_customer_responses": len(new_responses),
        "followups_created": followups_created,
        "followups_run": followup_run,
        "high_value_escalated": escalated,
        "marketing": marketing_summary,
        "dashboard": stats,
    }
    report.per_source = per_source
    report.opportunities = [
        {"id": o.id, "title": o.title, "score": o.score, "stage": o.stage, "url": o.url,
         "priority": o.priority, "is_duplicate": o.is_duplicate}
        for o in db.scalars(select(Opportunity).where(Opportunity.id.in_(collected_ids))).all()
    ] if collected_ids else []
    report.proposals = proposals_info
    report.submissions = submissions_info
    report.new_responses = new_responses
    report.escalations = [{"opportunity_id": o.id, "title": o.title, "score": o.score} for o in high_value]
    report.errors = errors[:100]
    report.recommendations_fa = recommendations
    from app.db.models import SearchProfile
    report.search_profiles_used = [
        {"id": p.id, "name": p.name} for p in db.scalars(select(SearchProfile).where(SearchProfile.is_active.is_(True))).all()
    ]
    db.commit()

    # notify admins that the run finished
    notify_role(db, "admin", "job_failed" if errors else "urgent_task",
                "گزارش اجرای عملیات روزانه آماده شد",
                f"جمع‌آوری: {len(collected_ids)} | تحلیل: {analyzed} | پیشنهاد: {generated} | "
                f"ارسال موفق: {submitted} | خطاها: {len(errors)}",
                link=f"/reports/{report.id}", urgency="high" if errors else "normal")
    return report.stats
