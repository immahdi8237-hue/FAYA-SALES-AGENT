"""Automation policy resolution (spec §13) + gated proposal submission (addendum §2).

Policy precedence: service_category scope > source scope > global. All auto-submission
conditions must hold simultaneously; anything else falls back to human approval.
Submission is idempotent via a unique key per (opportunity, source).
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    ActivityLog,
    ConnectedAccount,
    Opportunity,
    Proposal,
    Source,
    Submission,
    User,
)
from app.services.automation import resolve_policy


def can_auto_submit(db: Session, opp: Opportunity, proposal: Proposal, policy) -> tuple[bool, str]:
    """All spec §13 Mode-B conditions, checked deterministically."""
    if policy.approval_mode not in ("B_conditional_auto", "C_autonomous"):
        return False, "حالت تأیید دستی (Mode A) فعال است"
    if not policy.auto_submit_enabled:
        return False, "ارسال خودکار توسط مدیر فعال نشده است"
    source = db.get(Source, opp.source_id)
    if not source or not source.is_enabled:
        return False, "منبع غیرفعال است"
    verified = (source.verified_capabilities or {}).get("submit_proposal")
    if not verified:
        return False, "قابلیت ارسال پیشنهاد این منبع هنوز با تست موفق تأیید نشده است"
    if opp.score is None or opp.score < policy.min_score_auto_submit:
        return False, f"امتیاز ({opp.score}) زیر آستانه ({policy.min_score_auto_submit}) است"
    if not proposal.validation.get("passed"):
        return False, "پیشنهاد اعتبارسنجی کیفیت را نگذرانده است"
    # daily limit
    day_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    today_count = db.scalar(select(func.count(Submission.id))
                            .where(Submission.created_at >= day_start,
                                   Submission.status.in_(["pending", "confirmed"]))) or 0
    if today_count >= policy.max_auto_submits_per_day:
        return False, f"سقف ارسال روزانه ({policy.max_auto_submits_per_day}) پر شده است"
    # existing submission?
    existing = db.scalar(select(Submission).where(Submission.opportunity_id == opp.id,
                                                  Submission.status == "confirmed").limit(1))
    if existing:
        return False, "پیشنهاد قبلاً برای این فرصت ارسال شده است"
    return True, "شرایط ارسال خودکار برقرار است"


def idempotency_key(opp: Opportunity, source: Source) -> str:
    return f"{source.key}:{opp.external_ref or opp.id}"


async def submit_proposal(db: Session, proposal: Proposal, user: User | None,
                          mode: str, force_approved: bool = False) -> Submission:
    """Submit an approved proposal through the connector. Never reports success without
    platform confirmation. Idempotent per (opportunity, source)."""
    from app.connectors.base import ConnectorError
    from app.connectors.registry import get_connector

    opp = db.get(Opportunity, proposal.opportunity_id)
    source = db.get(Source, opp.source_id)
    key = idempotency_key(opp, source)

    existing = db.scalar(select(Submission).where(Submission.idempotency_key == key,
                                                  Submission.status == "confirmed").limit(1))
    if existing:
        return existing

    # Gate: proposal must be approved unless this is an explicitly authorized auto mode
    if proposal.status not in ("approved", "awaiting_approval") or (
            proposal.status == "awaiting_approval" and not (mode in ("conditional_auto", "autonomous") or force_approved)):
        sub = Submission(proposal_id=proposal.id, opportunity_id=opp.id, source_id=source.id,
                         idempotency_key=key, status="skipped", mode=mode,
                         error_detail="پیشنهاد تأیید نشده است — در حالت تأیید دستی ابتدا کارمند باید تأیید کند")
        db.add(sub)
        db.commit()
        return sub

    account = db.scalar(select(ConnectedAccount)
                        .where(ConnectedAccount.source_id == source.id,
                               ConnectedAccount.status == "active")
                        .order_by(ConnectedAccount.id.desc()).limit(1))
    connector = get_connector(source, account)
    sub = Submission(proposal_id=proposal.id, opportunity_id=opp.id, source_id=source.id,
                     account_id=account.id if account else None,
                     idempotency_key=key, status="pending", mode=mode)
    db.add(sub)
    db.commit()
    try:
        result = await connector.submit_proposal(
            opp.external_ref, proposal.content, proposal.budget_field, proposal.duration_field)
        if result.success and result.confirmed_by_platform:
            sub.status = "confirmed"
            sub.submitted_at = datetime.now(timezone.utc)
            sub.external_ref = result.external_ref
            sub.result_url = result.result_url
            proposal.status = "submitted"
            opp.stage = "proposal_submitted"
            db.add(ActivityLog(entity_type="opportunity", entity_id=opp.id, action="proposal_submitted",
                               detail={"submission_id": sub.id, "mode": mode,
                                       "user": user.username if user else "system",
                                       "external_ref": result.external_ref}))
        else:
            sub.status = "failed"
            sub.error_detail = result.error or "پلتفرم ارسال را تأیید نکرد"
    except ConnectorError as exc:
        sub.status = "failed"
        sub.error_detail = str(exc)[:2000]
    except Exception as exc:
        sub.status = "failed"
        sub.error_detail = f"{type(exc).__name__}: {exc}"[:2000]
    finally:
        try:
            await connector.close()
        except Exception:
            pass
    db.commit()
    db.refresh(sub)
    # notifications
    from app.services.notifications import notify_role, notify_user
    if sub.status == "confirmed":
        title = f"پیشنهاد ارسال شد — {opp.title[:60]}"
        body = f"منبع: {source.name_fa or source.name}\nنتیجه: تأییدشده توسط پلتفرم"
        if user:
            notify_user(db, user, "proposal_submitted", title, body, link=f"/opportunities/{opp.id}")
        else:
            notify_role(db, "sales_manager", "proposal_submitted", title, body, link=f"/opportunities/{opp.id}")
    elif sub.status == "failed":
        notify_role(db, "admin", "job_failed", f"ارسال پیشنهاد ناموفق — {opp.title[:50]}",
                    sub.error_detail[:500], link=f"/opportunities/{opp.id}", urgency="high")
    return sub
