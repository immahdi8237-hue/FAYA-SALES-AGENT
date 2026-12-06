"""Marketing API — owned channels, campaigns, content studio (with human-approval gate),
distribution, nurture sequences, metrics and analytics.

Security discipline mirrors the sources API: channel credentials are Fernet-encrypted at rest and
NEVER returned in any response (only a masked hint + has_credentials flag). Publishing is gated by
content approval + channel verification, so the agent cannot broadcast unreviewed material.
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select

from app.core.deps import CurrentUser, DbSession, audit, has_permission, require_admin
from app.core.security import decrypt_json, encrypt_json
from app.db.models import (
    CalendarSlot,
    Campaign,
    ContentIdea,
    ContentPiece,
    MarketingChannel,
    MarketingMetric,
    NurtureEnrollment,
    NurtureSequence,
)

router = APIRouter(prefix="/marketing", tags=["marketing"])


def _can_write(user) -> None:
    if not has_permission(user, "marketing:write"):
        raise HTTPException(403, "دسترسی به بازاریابی ندارید")


def _can_approve(user) -> None:
    if not (has_permission(user, "content:approve") or user.role == "admin"):
        raise HTTPException(403, "فقط مدیر/مدیر فروش/بازبین می‌تواند محتوا را تأیید کند")


# --------------------------------------------------------------------------- channels
def _channel_out(c: MarketingChannel) -> dict:
    hint = ""
    if c.encrypted_credentials:
        try:
            creds = decrypt_json(c.encrypted_credentials)
            if isinstance(creds, dict):
                hint = str(creds.get("chat_id") or creds.get("account") or "stored")[:40]
        except Exception:
            hint = "(stored)"
    return {
        "id": c.id, "key": c.key, "name": c.name, "name_fa": c.name_fa,
        "integration_kind": c.integration_kind, "is_enabled": c.is_enabled, "status": c.status,
        "config": c.config or {}, "verified_capabilities": c.verified_capabilities or {},
        "max_items_per_day": c.max_items_per_day, "has_credentials": bool(c.encrypted_credentials),
        "credential_hint": hint,
        "last_publish_at": c.last_publish_at.isoformat() if c.last_publish_at else None,
        "last_error": c.last_error,
    }


class ChannelIn(BaseModel):
    key: str
    name: str
    name_fa: str = ""
    integration_kind: str = "manual"
    is_enabled: bool = False
    config: dict = {}
    max_items_per_day: int = 5


class ChannelCreds(BaseModel):
    credentials: dict  # e.g. {"bot_token": "..."} — encrypted, never returned


class ChannelUpdate(BaseModel):
    name: str | None = None
    name_fa: str | None = None
    is_enabled: bool | None = None
    config: dict | None = None
    max_items_per_day: int | None = None
    credentials: dict | None = None


@router.get("/channels")
def list_channels(db: DbSession, user: CurrentUser):
    rows = db.scalars(select(MarketingChannel).order_by(MarketingChannel.id)).all()
    return [_channel_out(c) for c in rows]


@router.post("/channels", status_code=201)
def create_channel(body: ChannelIn, db: DbSession, user: CurrentUser):
    _can_write(user)
    if db.scalar(select(MarketingChannel).where(MarketingChannel.key == body.key)):
        raise HTTPException(409, "کانالی با این کلید قبلاً وجود دارد")
    c = MarketingChannel(key=body.key, name=body.name, name_fa=body.name_fa,
                         integration_kind=body.integration_kind, is_enabled=body.is_enabled,
                         config=body.config, max_items_per_day=body.max_items_per_day)
    db.add(c)
    db.commit()
    db.refresh(c)
    audit(db, user, "marketing_channel_created", "marketing_channel", c.id, {"key": c.key})
    return _channel_out(c)


@router.patch("/channels/{channel_id}")
def update_channel(channel_id: int, body: ChannelUpdate, db: DbSession, user: CurrentUser):
    _can_write(user)
    c = db.get(MarketingChannel, channel_id)
    if not c:
        raise HTTPException(404, "کانال یافت نشد")
    if body.name is not None:
        c.name = body.name
    if body.name_fa is not None:
        c.name_fa = body.name_fa
    if body.is_enabled is not None:
        c.is_enabled = body.is_enabled
    if body.config is not None:
        c.config = body.config
    if body.max_items_per_day is not None:
        c.max_items_per_day = body.max_items_per_day
    if body.credentials:
        c.encrypted_credentials = encrypt_json(body.credentials)
        c.status = "configured"
    db.commit()
    audit(db, user, "marketing_channel_updated", "marketing_channel", c.id,
          {"credential_keys": list(body.credentials.keys()) if body.credentials else []})
    return _channel_out(c)


@router.post("/channels/{channel_id}/credentials", status_code=201)
def set_channel_credentials(channel_id: int, body: ChannelCreds, db: DbSession, user: CurrentUser):
    _can_write(user)
    c = db.get(MarketingChannel, channel_id)
    if not c:
        raise HTTPException(404, "کانال یافت نشد")
    c.encrypted_credentials = encrypt_json(body.credentials)
    c.status = "configured"
    db.commit()
    audit(db, user, "marketing_channel_credentials", "marketing_channel", c.id,
          {"credential_keys": list(body.credentials.keys())})
    return _channel_out(c)


@router.post("/channels/{channel_id}/verify")
async def verify_channel(channel_id: int, db: DbSession, user: CurrentUser):
    """Verify the publish capability with a real (or synthetic) check. Never marks passed falsely."""
    _can_write(user)
    c = db.get(MarketingChannel, channel_id)
    if not c:
        raise HTTPException(404, "کانال یافت نشد")
    if c.key == "test":
        verified = dict(c.verified_capabilities or {})
        verified["publish"] = {"tested_at": datetime.utcnow().isoformat(), "evidence": {"synthetic": True}}
        c.verified_capabilities = verified
        c.status = "operational"
        db.commit()
        return {"ok": True, "channel": c.key, "verified": True, "detail": "کانال تستی خودتأییدشدنی"}
    if c.key == "telegram_channel":
        ok, detail = await _verify_telegram(c)
        if ok:
            verified = dict(c.verified_capabilities or {})
            verified["publish"] = {"tested_at": datetime.utcnow().isoformat(), "evidence": detail}
            c.verified_capabilities = verified
            c.status = "operational"
        else:
            c.status = "awaiting_credentials" if "token" in detail or "401" in detail else "error"
            c.last_error = detail[:500]
        db.commit()
        return {"ok": ok, "channel": c.key, "verified": ok, "detail": detail}
    return {"ok": False, "channel": c.key, "verified": False,
            "detail": "انتشار خودکار برای این کانال پیاده‌سازی نشده؛ انتشار دستی لازم است"}


async def _verify_telegram(c: MarketingChannel) -> tuple[bool, dict]:
    from app.services.http_client import async_client

    if not c.encrypted_credentials:
        return False, "bot_token تنظیم نشده است"
    creds = decrypt_json(c.encrypted_credentials)
    token = creds.get("bot_token") or ""
    if not token:
        return False, "bot_token خالی است"
    try:
        async with async_client(timeout=20) as client:
            r = await client.get(f"https://api.telegram.org/bot{token}/getMe")
        data = r.json() if r.status_code == 200 else {}
        if r.status_code == 200 and data.get("ok"):
            return True, {"bot": data["result"].get("username"), "http": 200}
        return False, f"Telegram HTTP {r.status_code}"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


@router.delete("/channels/{channel_id}")
def delete_channel(channel_id: int, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    c = db.get(MarketingChannel, channel_id)
    if not c:
        raise HTTPException(404, "کانال یافت نشد")
    db.delete(c)
    db.commit()
    audit(db, admin, "marketing_channel_deleted", "marketing_channel", channel_id)
    return {"ok": True}


# --------------------------------------------------------------------------- campaigns
def _campaign_out(db, c: Campaign) -> dict:
    from app.services.marketing import produced_count
    return {
        "id": c.id, "name": c.name, "objective": c.objective, "status": c.status,
        "theme": c.theme, "services": c.services or [], "channels": c.channels or [],
        "audience": c.audience or {}, "cadence_days": c.cadence_days, "goal_pieces": c.goal_pieces,
        "goal_leads": c.goal_leads, "budget": c.budget, "currency": c.currency,
        "auto_publish": c.auto_publish, "created_from": c.created_from, "tags": c.tags or [],
        "start_at": c.start_at.isoformat() if c.start_at else None,
        "end_at": c.end_at.isoformat() if c.end_at else None,
        "pieces_produced": produced_count(db, c.id),
    }


class CampaignIn(BaseModel):
    name: str
    objective: str = "lead_gen"
    status: str = "draft"
    theme: str = ""
    services: list[str] = []
    channels: list[str] = []
    audience: dict = {}
    cadence_days: int = 7
    goal_pieces: int = 8
    goal_leads: int = 0
    budget: float | None = None
    currency: str = "IRR"
    auto_publish: bool = False
    start_at: str | None = None
    end_at: str | None = None
    tags: list[str] = []


@router.get("/campaigns")
def list_campaigns(db: DbSession, user: CurrentUser):
    rows = db.scalars(select(Campaign).order_by(Campaign.id.desc())).all()
    return [_campaign_out(db, c) for c in rows]


@router.post("/campaigns", status_code=201)
def create_campaign(body: CampaignIn, db: DbSession, user: CurrentUser):
    _can_write(user)
    from app.services.normalization import parse_any_date
    c = Campaign(
        name=body.name, objective=body.objective, status=body.status, theme=body.theme,
        services=body.services, channels=body.channels, audience=body.audience,
        cadence_days=body.cadence_days, goal_pieces=body.goal_pieces, goal_leads=body.goal_leads,
        budget=body.budget, currency=body.currency, auto_publish=body.auto_publish,
        start_at=parse_any_date(body.start_at), end_at=parse_any_date(body.end_at),
        tags=body.tags, owner_id=user.id,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    audit(db, user, "campaign_created", "campaign", c.id)
    return _campaign_out(db, c)


@router.patch("/campaigns/{campaign_id}")
def update_campaign(campaign_id: int, body: CampaignIn, db: DbSession, user: CurrentUser):
    _can_write(user)
    c = db.get(Campaign, campaign_id)
    if not c:
        raise HTTPException(404, "کمپین یافت نشد")
    from app.services.normalization import parse_any_date
    c.name = body.name or c.name
    c.objective = body.objective or c.objective
    c.status = body.status or c.status
    c.theme = body.theme
    c.services = body.services
    c.channels = body.channels
    c.audience = body.audience
    c.cadence_days = body.cadence_days
    c.goal_pieces = body.goal_pieces
    c.goal_leads = body.goal_leads
    c.budget = body.budget
    c.auto_publish = body.auto_publish
    c.start_at = parse_any_date(body.start_at)
    c.end_at = parse_any_date(body.end_at)
    c.tags = body.tags
    db.commit()
    audit(db, user, "campaign_updated", "campaign", c.id)
    return _campaign_out(db, c)


class GenerateIn(BaseModel):
    channel_keys: list[str] = []
    count: int = 1


@router.post("/campaigns/{campaign_id}/generate")
async def generate_content(campaign_id: int, body: GenerateIn, db: DbSession, user: CurrentUser):
    """Produce marketing pieces for a campaign. Output goes to the approval gate, never auto-published."""
    _can_write(user)
    c = db.get(Campaign, campaign_id)
    if not c:
        raise HTTPException(404, "کمپین یافت نشد")
    from app.services.marketing import generate_for_campaign_ai

    pieces = await generate_for_campaign_ai(
        db, c, channel_keys=body.channel_keys or None, count=max(1, min(body.count, 6)))
    audit(db, user, "content_generated_manual", "campaign", c.id, {"pieces": [p.id for p in pieces]})
    return [_content_out(p) for p in pieces]


# --------------------------------------------------------------------------- content
def _content_out(p: ContentPiece) -> dict:
    return {
        "id": p.id, "campaign_id": p.campaign_id, "channel_key": p.channel_key, "kind": p.kind,
        "title": p.title, "body": p.body, "hashtags": p.hashtags or [], "cta": p.cta,
        "angle": p.angle, "status": p.status, "engine": p.engine, "model": p.model,
        "validation": p.validation or {}, "scheduled_at": p.scheduled_at.isoformat() if p.scheduled_at else None,
        "published_at": p.published_at.isoformat() if p.published_at else None,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


@router.get("/content")
def list_content(db: DbSession, user: CurrentUser, campaign_id: int | None = None,
                 status: str = "", channel: str = "", page: int = 1, page_size: int = 30):
    stmt = select(ContentPiece)
    if campaign_id:
        stmt = stmt.where(ContentPiece.campaign_id == campaign_id)
    if status:
        stmt = stmt.where(ContentPiece.status == status)
    if channel:
        stmt = stmt.where(ContentPiece.channel_key == channel)
    rows = db.scalars(stmt.order_by(ContentPiece.id.desc())
                      .offset((page - 1) * page_size).limit(min(page_size, 100))).all()
    return [_content_out(p) for p in rows]


class ContentCreate(BaseModel):
    title: str
    body: str
    channel_key: str = ""
    kind: str = "social_post"
    campaign_id: int | None = None
    hashtags: list[str] = []
    cta: str = ""


@router.post("/content", status_code=201)
def create_content(body: ContentCreate, db: DbSession, user: CurrentUser):
    _can_write(user)
    from app.ai import marketing_engine as me
    from app.db.models import ActivityLog

    validation = me.validate_content_local(body.title, body.body, body.hashtags, body.channel_key)
    p = ContentPiece(campaign_id=body.campaign_id, channel_key=body.channel_key, kind=body.kind,
                     title=body.title, body=body.body, hashtags=body.hashtags, cta=body.cta,
                     angle="manual", engine="manual", model="human-authored", validation=validation,
                     status="awaiting_approval" if validation["passed"] else "draft")
    db.add(p)
    db.flush()
    db.add(ActivityLog(entity_type="content", entity_id=p.id, action="content_created_manual",
                       detail={"channel": body.channel_key, "passed": validation["passed"]}))
    db.commit()
    db.refresh(p)
    return _content_out(p)


class ApproveIn(BaseModel):
    reason: str = ""
    edited_content: str | None = None


@router.post("/content/{piece_id}/approve")
def approve(piece_id: int, body: ApproveIn, db: DbSession, user: CurrentUser):
    _can_approve(user)
    p = db.get(ContentPiece, piece_id)
    if not p:
        raise HTTPException(404, "محتوا یافت نشد")
    from app.services.marketing import approve_content
    if body.edited_content is not None:
        p.body = body.edited_content
    p = approve_content(db, p, user)
    audit(db, user, "content_approved" if p.status == "approved" else "content_gate_failed",
          "content", p.id, {"status": p.status})
    return _content_out(p)


@router.post("/content/{piece_id}/reject")
def reject(piece_id: int, body: ApproveIn, db: DbSession, user: CurrentUser):
    _can_approve(user)
    p = db.get(ContentPiece, piece_id)
    if not p:
        raise HTTPException(404, "محتوا یافت نشد")
    from app.services.marketing import reject_content
    p = reject_content(db, p, user, body.reason)
    audit(db, user, "content_rejected", "content", p.id)
    return _content_out(p)


class ScheduleIn(BaseModel):
    scheduled_at: str
    channel_key: str | None = None


@router.post("/content/{piece_id}/schedule")
def schedule(piece_id: int, body: ScheduleIn, db: DbSession, user: CurrentUser):
    _can_write(user)
    p = db.get(ContentPiece, piece_id)
    if not p:
        raise HTTPException(404, "محتوا یافت نشد")
    from app.services.marketing import schedule_content
    from app.services.normalization import parse_any_date
    when = parse_any_date(body.scheduled_at)
    if not when:
        raise HTTPException(400, "زمان‌بندی نامعتبر است")
    try:
        p = schedule_content(db, p, when, body.channel_key)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    audit(db, user, "content_scheduled", "content", p.id, {"when": body.scheduled_at})
    return _content_out(p)


@router.post("/content/{piece_id}/publish")
async def publish(piece_id: int, db: DbSession, user: CurrentUser):
    _can_write(user)
    p = db.get(ContentPiece, piece_id)
    if not p:
        raise HTTPException(404, "محتوا یافت نشد")
    from app.services.distribution import publish_piece
    dist = await publish_piece(db, p, user, mode="manual")
    audit(db, user, "content_publish_attempt", "content", p.id,
          {"distribution_id": dist.id, "status": dist.status})
    return {"distribution_id": dist.id, "status": dist.status, "external_url": dist.external_url,
            "error_detail": dist.error_detail, "content_status": p.status}


@router.get("/content/{piece_id}/publish-pack")
def content_publish_pack(piece_id: int, db: DbSession, user: CurrentUser, target: str = ""):
    """Channel mechanics for posting one piece: copy-ready caption, limits, media specs, alt text,
    tracked link, best measured slot and a readiness checklist. Read-only derivation."""
    p = db.get(ContentPiece, piece_id)
    if not p:
        raise HTTPException(404, "محتوا یافت نشد")
    from app.services.marketing_publish_pack import build_pack
    return build_pack(db, p, target=target)


# --------------------------------------------------------------------------- nurture
def _seq_out(db, s: NurtureSequence) -> dict:
    enrolling = db.scalar(select(func.count()).select_from(NurtureEnrollment)
                          .where(NurtureEnrollment.sequence_id == s.id)) or 0
    return {"id": s.id, "name": s.name, "goal": s.goal, "channel_key": s.channel_key,
            "steps": s.steps or [], "is_active": s.is_active, "stop_on_reply": s.stop_on_reply,
            "enrollments": int(enrolling)}


class SequenceIn(BaseModel):
    name: str
    goal: str = "engagement"
    channel_key: str = ""
    steps: list[dict] = []
    is_active: bool = True
    stop_on_reply: bool = True


@router.get("/nurtures")
def list_sequences(db: DbSession, user: CurrentUser):
    rows = db.scalars(select(NurtureSequence).order_by(NurtureSequence.id)).all()
    return [_seq_out(db, s) for s in rows]


@router.post("/nurtures", status_code=201)
def create_sequence(body: SequenceIn, db: DbSession, user: CurrentUser):
    _can_write(user)
    from app.services.nurture import default_steps
    s = NurtureSequence(name=body.name, goal=body.goal, channel_key=body.channel_key,
                        steps=body.steps or default_steps(body.goal), is_active=body.is_active,
                        stop_on_reply=body.stop_on_reply)
    db.add(s)
    db.commit()
    db.refresh(s)
    audit(db, user, "nurture_sequence_created", "nurture_sequence", s.id)
    return _seq_out(db, s)


class EnrollIn(BaseModel):
    sequence_id: int
    customer_id: int | None = None
    opportunity_id: int | None = None


@router.post("/nurtures/enroll", status_code=201)
def enroll(body: EnrollIn, db: DbSession, user: CurrentUser):
    _can_write(user)
    s = db.get(NurtureSequence, body.sequence_id)
    if not s:
        raise HTTPException(404, "سکوئنس یافت نشد")
    from app.services.nurture import enroll as do_enroll
    en = do_enroll(db, s, customer_id=body.customer_id, opportunity_id=body.opportunity_id)
    audit(db, user, "nurture_enroll", "nurture_enrollment", en.id)
    return {"id": en.id, "status": en.status, "current_step": en.current_step,
            "next_due_at": en.next_due_at.isoformat() if en.next_due_at else None}


# --------------------------------------------------------------------------- metrics + analytics
class MetricIn(BaseModel):
    campaign_id: int | None = None
    content_piece_id: int | None = None
    channel_key: str = ""
    impressions: int = 0
    clicks: int = 0
    engagements: int = 0
    leads: int = 0
    mqls: int = 0
    source: str = "manual"


@router.post("/metrics", status_code=201)
def record_metric(body: MetricIn, db: DbSession, user: CurrentUser):
    _can_write(user)
    m = MarketingMetric(**body.model_dump())
    db.add(m)
    db.commit()
    db.refresh(m)
    return {"id": m.id}


@router.get("/analytics")
def analytics(db: DbSession, user: CurrentUser):
    from app.services.marketing_analytics import marketing_overview
    return marketing_overview(db)


@router.get("/analytics/campaigns")
def analytics_campaigns(db: DbSession, user: CurrentUser):
    from app.services.marketing_analytics import campaign_leaderboard
    return campaign_leaderboard(db)


# --------------------------------------------------------------------------- angle learning
@router.get("/analytics/angles")
def analytics_angles(db: DbSession, user: CurrentUser, campaign_id: int | None = None):
    """Per-angle performance from real per-piece metrics only (empty until metrics are imported)."""
    from app.services.marketing_learning import angle_ranking
    return angle_ranking(db, campaign_id)


# --------------------------------------------------------------------------- content repurposing
class RepurposeIn(BaseModel):
    channels: list[str] = []


@router.post("/content/{piece_id}/repurpose")
def repurpose(piece_id: int, body: RepurposeIn, db: DbSession, user: CurrentUser):
    """Adapt an existing piece into channel variants. Variants enter the approval gate; never published here."""
    _can_write(user)
    p = db.get(ContentPiece, piece_id)
    if not p:
        raise HTTPException(404, "محتوا یافت نشد")
    from app.services.marketing_repurpose import repurpose_piece
    created = repurpose_piece(db, p, body.channels)
    audit(db, user, "content_repurposed", "content", p.id, {"targets": body.channels, "created": [c.id for c in created]})
    return [_content_out(c) for c in created]


# --------------------------------------------------------------------------- reports
@router.get("/reports/campaign/{campaign_id}")
def campaign_report(campaign_id: int, db: DbSession, user: CurrentUser):
    from app.services.marketing_reports import campaign_report as build
    report = build(db, campaign_id)
    if report is None:
        raise HTTPException(404, "کمپین یافت نشد")
    return report


@router.get("/reports/summary")
def reports_summary(db: DbSession, user: CurrentUser):
    from app.services.marketing_reports import reports_summary as build
    return build(db)


# --------------------------------------------------------------------------- metrics import
class MetricImportIn(BaseModel):
    csv: str
    source: str = "import"
    dry_run: bool = False


@router.post("/metrics/import")
def metrics_import(body: MetricImportIn, db: DbSession, user: CurrentUser):
    """Ingest real metrics from a CSV export. Only stores what the file says; bad rows are rejected."""
    _can_write(user)
    from app.services.marketing_import import import_metrics_csv
    source = body.source if body.source in ("import", "manual") else "import"
    summary = import_metrics_csv(db, body.csv, source=source, user=user, dry_run=body.dry_run)
    if not body.dry_run:
        audit(db, user, "metrics_imported", "marketing", None,
              {"accepted": summary["accepted"], "rejected": summary["rejected"]})
    return summary


# --------------------------------------------------------------------------- best-time-to-post (real publish history)
@router.get("/analytics/timing")
def analytics_timing(db: DbSession, user: CurrentUser, campaign_id: int | None = None,
                     min_pieces: int = 1):
    """Ranked posting windows backed only by real, measured publishes (empty until data exists)."""
    from app.services.marketing_timing import timing_insights
    return timing_insights(db, campaign_id=campaign_id, min_pieces=max(1, min(min_pieces, 20)))


# --------------------------------------------------------------------------- content idea backlog
def _idea_out(i: ContentIdea) -> dict:
    return {
        "id": i.id, "title": i.title, "summary": i.summary, "source": i.source,
        "source_ref": i.source_ref, "category": i.category, "channel_key": i.channel_key,
        "campaign_id": i.campaign_id, "status": i.status, "priority": i.priority,
        "tags": i.tags or [], "created_at": i.created_at.isoformat() if i.created_at else None,
    }


@router.get("/ideas")
def list_ideas(db: DbSession, user: CurrentUser, status: str = "", source: str = "",
               campaign_id: int | None = None, limit: int = 100):
    from app.services.marketing_ideas import idea_counts, list_ideas as _list
    rows = _list(db, status=status, source=source, campaign_id=campaign_id, limit=limit)
    return {"counts": idea_counts(db), "ideas": [_idea_out(i) for i in rows]}


class IdeaScanIn(BaseModel):
    campaign_id: int | None = None
    max_opportunities: int = 15
    max_keywords: int = 12


@router.post("/ideas/scan")
def scan_ideas(body: IdeaScanIn, db: DbSession, user: CurrentUser):
    """Harvest new ideas from fresh opportunities + active keywords (idempotent dedup)."""
    _can_write(user)
    from app.services.marketing_ideas import generate_from_sources
    result = generate_from_sources(
        db, campaign_id=body.campaign_id,
        max_opportunities=max(1, min(body.max_opportunities, 50)),
        max_keywords=max(1, min(body.max_keywords, 40)))
    audit(db, user, "content_ideas_scanned", "marketing", None, {"created": result["created"]})
    return result


class IdeaCreate(BaseModel):
    title: str
    summary: str = ""
    channel_key: str = ""
    category: str = ""
    campaign_id: int | None = None
    priority: int = 0


@router.post("/ideas", status_code=201)
def create_idea(body: IdeaCreate, db: DbSession, user: CurrentUser):
    _can_write(user)
    from app.services.marketing_ideas import add_manual
    idea = add_manual(db, body.title, summary=body.summary, channel_key=body.channel_key,
                      category=body.category, campaign_id=body.campaign_id, priority=body.priority)
    audit(db, user, "content_idea_added", "content_idea", idea.id)
    return _idea_out(idea)


class IdeaStatusIn(BaseModel):
    status: str


@router.post("/ideas/{idea_id}/status")
def update_idea_status(idea_id: int, body: IdeaStatusIn, db: DbSession, user: CurrentUser):
    _can_write(user)
    from app.services.marketing_ideas import set_status
    idea = db.get(ContentIdea, idea_id)
    if not idea:
        raise HTTPException(404, "ایده یافت نشد")
    if body.status not in ("new", "queued", "dismissed"):
        raise HTTPException(400, "وضعیت نامعتبر است")
    try:
        idea = set_status(db, idea, body.status, user=user)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    audit(db, user, f"content_idea_{body.status}", "content_idea", idea.id)
    return _idea_out(idea)


class IdeaProduceIn(BaseModel):
    campaign_id: int
    channel_key: str


@router.post("/ideas/{idea_id}/produce")
def produce_from_idea(idea_id: int, body: IdeaProduceIn, db: DbSession, user: CurrentUser):
    """Draft a gate-compliant piece from an idea (enters the approval queue; never auto-published)."""
    _can_write(user)
    from app.services.marketing_ideas import produce_from_idea as _produce
    idea = db.get(ContentIdea, idea_id)
    if not idea:
        raise HTTPException(404, "ایده یافت نشد")
    if idea.status == "used":
        raise HTTPException(409, "این ایده قبلاً به محتوا تبدیل شده است")
    campaign = db.get(Campaign, body.campaign_id)
    if not campaign:
        raise HTTPException(404, "کمپین یافت نشد")
    try:
        piece = _produce(db, idea, campaign, body.channel_key, user=user)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    audit(db, user, "content_idea_produced", "content", piece.id, {"idea_id": idea.id})
    return _content_out(piece)


# --------------------------------------------------------------------------- weekly digest
@router.get("/digest/preview")
def digest_preview(db: DbSession, user: CurrentUser, days: int = 7):
    from app.services.marketing_digest import compose_weekly_digest
    return compose_weekly_digest(db, days=max(1, min(days, 30)))


@router.post("/digest/send")
def digest_send(db: DbSession, user: CurrentUser, days: int = 7):
    _can_write(user)
    from app.services.marketing_digest import send_weekly_digest
    result = send_weekly_digest(db, days=max(1, min(days, 30)))
    audit(db, user, "weekly_digest_sent", "marketing", None, {"sent": result["sent"]})
    return result


# --------------------------------------------------------------------------- editorial calendar
class CalendarPlanIn(BaseModel):
    campaign_id: int
    start: str | None = None
    days: int = 21
    channels: list[str] = []


class CalendarFillIn(BaseModel):
    through: str | None = None
    limit: int = 10
    campaign_id: int | None = None


@router.get("/calendar")
def get_calendar(db: DbSession, user: CurrentUser, start: str | None = None, end: str | None = None,
                 campaign_id: int | None = None):
    from app.services.marketing_calendar import calendar_view
    from app.services.normalization import parse_any_date
    return calendar_view(db, start=parse_any_date(start), end=parse_any_date(end), campaign_id=campaign_id)


@router.post("/calendar/plan", status_code=201)
def plan_calendar(body: CalendarPlanIn, db: DbSession, user: CurrentUser):
    """Lay out upcoming (channel, date) slots for a campaign. Plans only — produces no content."""
    _can_write(user)
    from app.services.marketing_calendar import plan_campaign
    from app.services.normalization import parse_any_date
    c = db.get(Campaign, body.campaign_id)
    if not c:
        raise HTTPException(404, "کمپین یافت نشد")
    slots = plan_campaign(db, c, start=parse_any_date(body.start),
                          days=max(1, min(body.days, 120)), channels=body.channels or None)
    audit(db, user, "calendar_planned", "campaign", c.id, {"slots": len(slots)})
    return {"planned": len(slots), "slot_ids": [s.id for s in slots]}


@router.post("/calendar/{slot_id}/fill")
def fill_calendar_slot(slot_id: int, db: DbSession, user: CurrentUser):
    """Generate a gate-compliant draft for one slot (goes to the approval queue, never auto-published)."""
    _can_write(user)
    from app.services.marketing_calendar import fill_slot
    s = db.get(CalendarSlot, slot_id)
    if not s:
        raise HTTPException(404, "اسلات یافت نشد")
    piece = fill_slot(db, s)
    if not piece:
        raise HTTPException(400, "پرکردن اسلات ناموفق بود (کمپین/کانال در دسترس نیست)")
    audit(db, user, "calendar_slot_filled", "content", piece.id, {"slot_id": s.id})
    return _content_out(piece)


@router.post("/calendar/fill-due")
def fill_due_calendar_slots(body: CalendarFillIn, db: DbSession, user: CurrentUser):
    _can_write(user)
    from app.services.marketing_calendar import fill_empty_slots
    from app.services.normalization import parse_any_date
    summary = fill_empty_slots(db, through=parse_any_date(body.through),
                               limit=max(1, min(body.limit, 30)), campaign_id=body.campaign_id)
    audit(db, user, "calendar_fill_due", "campaign", body.campaign_id, {"filled": summary["filled"]})
    return summary


@router.post("/calendar/sync")
def sync_calendar(db: DbSession, user: CurrentUser):
    """Reflect approved→scheduled→published onto slots (no auto-publish — gates unchanged)."""
    _can_write(user)
    from app.services.marketing_calendar import sync_slot_statuses
    return sync_slot_statuses(db)


@router.delete("/calendar/{slot_id}")
def cancel_calendar_slot(slot_id: int, db: DbSession, user: CurrentUser):
    _can_write(user)
    s = db.get(CalendarSlot, slot_id)
    if not s:
        raise HTTPException(404, "اسلات یافت نشد")
    s.status = "cancelled"
    db.commit()
    audit(db, user, "calendar_slot_cancelled", "campaign", s.campaign_id, {"slot_id": s.id})
    return {"ok": True}


# --------------------------------------------------------------------------- timing-aware scheduler
class SchedulerPlanIn(BaseModel):
    campaign_id: int | None = None
    channel_key: str = ""
    from_dt: str | None = None
    horizon_days: int = 21
    min_pieces: int = 1
    limit: int = 20


@router.get("/scheduler/status")
def scheduler_status(db: DbSession, user: CurrentUser):
    from app.services.marketing_scheduler import scheduler_status as _status
    return _status(db)


@router.get("/scheduler/preview")
def scheduler_preview(db: DbSession, user: CurrentUser, campaign_id: int | None = None,
                      channel_key: str = "", horizon_days: int = 21, min_pieces: int = 1, limit: int = 20):
    """Dry run: optimal slots approved-but-unscheduled content *would* get. Changes nothing."""
    from app.services.marketing_scheduler import preview_schedule
    return preview_schedule(db, campaign_id=campaign_id, channel_key=channel_key or None,
                            horizon_days=max(1, min(horizon_days, 120)),
                            min_pieces=max(1, min(min_pieces, 20)), limit=max(1, min(limit, 50)))


@router.post("/scheduler/plan")
def scheduler_plan(body: SchedulerPlanIn, db: DbSession, user: CurrentUser):
    """Schedule approved content at measured best-time windows. Never approves or publishes —
    the human-approval gate and the channel-verification gate remain authoritative."""
    _can_write(user)
    from app.services.marketing_scheduler import schedule_approved_queue
    from app.services.normalization import parse_any_date
    result = schedule_approved_queue(
        db, campaign_id=body.campaign_id, channel_key=body.channel_key or None,
        from_dt=parse_any_date(body.from_dt), horizon_days=max(1, min(body.horizon_days, 120)),
        min_pieces=max(1, min(body.min_pieces, 20)), limit=max(1, min(body.limit, 50)),
        actor_id=getattr(user, "id", None))
    audit(db, user, "scheduler_planned", "marketing", body.campaign_id,
          {"scheduled": result["scheduled"], "basis": result["basis_counts"]})
    return result


# --------------------------------------------------------------------------- line health / blockers
@router.get("/health")
def line_health(db: DbSession, user: CurrentUser, review_sla_days: int = 2, measure_window_days: int = 30):
    """Ranked, real blockers stalling the marketing line + a 0-100 health score. Derived from rows only."""
    from app.services.marketing_health import health_summary
    return health_summary(db, review_sla_days=max(0, min(review_sla_days, 60)),
                          measure_window_days=max(1, min(measure_window_days, 180)))


class HealthNudgeIn(BaseModel):
    min_severity: str = "medium"
    max_items: int = 6


@router.post("/health/nudge")
def line_health_nudge(body: HealthNudgeIn, db: DbSession, user: CurrentUser):
    """Ask the relevant roles to clear the top blockers. Never approves, publishes or bypasses a gate."""
    _can_write(user)
    from app.services.marketing_health import nudge_blockers
    if body.min_severity not in ("critical", "high", "medium", "low"):
        raise HTTPException(400, "سطح شدت نامعتبر است")
    result = nudge_blockers(db, min_severity=body.min_severity, max_items=max(1, min(body.max_items, 12)))
    audit(db, user, "marketing_health_nudged", "marketing", None,
          {"notified": result["notified"], "blockers": result["blockers"]})
    return result


# --------------------------------------------------------------------------- performance scoreboard
@router.get("/performance/content")
def performance_content(db: DbSession, user: CurrentUser, campaign_id: int | None = None,
                        channel_key: str = "", status: str = "", limit: int = 50):
    from app.services.marketing_performance import content_scoreboard
    return content_scoreboard(db, campaign_id=campaign_id, channel_key=channel_key or None,
                              status=status or None, limit=max(1, min(limit, 200)))


@router.get("/performance/channels")
def performance_channels(db: DbSession, user: CurrentUser, campaign_id: int | None = None):
    from app.services.marketing_performance import channel_roi
    return channel_roi(db, campaign_id=campaign_id)


@router.get("/performance/insights")
def performance_insights(db: DbSession, user: CurrentUser, campaign_id: int | None = None):
    from app.services.marketing_performance import performance_insights as _ins
    return _ins(db, campaign_id=campaign_id)


# --------------------------------------------------------------------------- tracked (UTM) links
@router.get("/links")
def content_links(db: DbSession, user: CurrentUser, campaign_id: int, target: str = "",
                  base_url: str = "", limit: int = 50):
    """Deterministic UTM-tracked links for a campaign's publishable content. No data is fabricated."""
    from app.services.marketing_links import piece_links
    result = piece_links(db, campaign_id=campaign_id, target=target, base_url=base_url,
                         limit=max(1, min(limit, 200)))
    if result.get("error") == "campaign_not_found":
        raise HTTPException(404, "کمپین یافت نشد")
    return result


@router.get("/links/campaign")
def campaign_link(db: DbSession, user: CurrentUser, campaign_id: int, target: str = "", base_url: str = ""):
    from app.services.marketing_links import campaign_link as _cl
    result = _cl(db, campaign_id=campaign_id, target=target, base_url=base_url)
    if result.get("error") == "campaign_not_found":
        raise HTTPException(404, "کمپین یافت نشد")
    return result


# --------------------------------------------------------------------------- idea scoring / auto-queue
@router.post("/ideas/score")
def score_ideas(db: DbSession, user: CurrentUser, campaign_id: int | None = None):
    """Re-order the idea backlog by real demand signals (priority only — no content, no publish)."""
    _can_write(user)
    from app.services.marketing_ideas import score_backlog
    result = score_backlog(db, campaign_id=campaign_id)
    audit(db, user, "content_ideas_scored", "marketing", campaign_id, result)
    return result


class IdeaAutoQueueIn(BaseModel):
    n: int = 5
    campaign_id: int | None = None


@router.post("/ideas/auto-queue")
def auto_queue_ideas(body: IdeaAutoQueueIn, db: DbSession, user: CurrentUser):
    _can_write(user)
    from app.services.marketing_ideas import auto_queue_top
    result = auto_queue_top(db, n=max(1, min(body.n, 50)), campaign_id=body.campaign_id)
    audit(db, user, "content_ideas_auto_queued", "marketing", body.campaign_id, {"queued": result["count"]})
    return result


# --------------------------------------------------------------------------- review SLA escalation
@router.post("/health/escalate")
def escalate_review(db: DbSession, user: CurrentUser, first_days: int = 1, admin_days: int = 3):
    """Tiered reminder for the approval queue (approvers → admins). Nudges only; never approves."""
    _can_write(user)
    from app.services.marketing_health import escalate_review_sla
    result = escalate_review_sla(db, first_days=max(0, min(first_days, 90)),
                                 admin_days=max(0, min(admin_days, 180)))
    audit(db, user, "review_sla_escalated", "marketing", None,
          {"reminded": result["reminded"], "escalated": result["escalated"]})
    return result


# --------------------------------------------------------------------------- autopilot
@router.post("/run")
async def run_marketing(db: DbSession, user: CurrentUser):
    _can_write(user)
    import asyncio

    from app.services.marketing_autopilot import execute_marketing_run

    async def _runner():
        try:
            await execute_marketing_run(triggered_by=user.username)
        except Exception:  # noqa: BLE001 - detached task; surfaced via job records
            pass

    asyncio.create_task(_runner())
    audit(db, user, "marketing_run_triggered", "background_job", None)
    return {"started": True, "message": "چرخهٔ بازاریابی آغاز شد؛ وضعیت را از «عملیات» ببینید."}
