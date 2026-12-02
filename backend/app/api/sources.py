from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.core.deps import CurrentUser, DbSession, audit, require_admin
from app.core.security import decrypt_json, encrypt_json
from app.db.models import ConnectedAccount, ConnectorAcceptance, Source
from app.services import acceptance as acceptance_svc

router = APIRouter(prefix="/sources", tags=["sources"])


def _source_out(db, s: Source) -> dict:
    accounts = db.scalars(select(ConnectedAccount).where(ConnectedAccount.source_id == s.id)).all()
    return {
        "id": s.id, "key": s.key, "name": s.name, "name_fa": s.name_fa,
        "integration_kind": s.integration_kind, "base_url": s.base_url,
        "is_enabled": s.is_enabled, "status": s.status,
        "config": s.config or {},
        "capabilities": s.capabilities or {},
        "verified_capabilities": s.verified_capabilities or {},
        "schedule_minutes": s.schedule_minutes,
        "max_items_per_cycle": s.max_items_per_cycle,
        "rate_limit_per_minute": s.rate_limit_per_minute,
        "last_sync_at": s.last_sync_at.isoformat() if s.last_sync_at else None,
        "last_error": s.last_error,
        "compliance_notes": s.compliance_notes,
        "accounts": [_account_out(a) for a in accounts],
    }


def _account_out(a: ConnectedAccount) -> dict:
    """Credentials are NEVER returned — only masked display hints and status."""
    hint = ""
    if a.encrypted_credentials:
        try:
            creds = decrypt_json(a.encrypted_credentials)
            if isinstance(creds, dict):
                for k in ("username", "account", "api_id", "phone", "label"):
                    if creds.get(k):
                        hint = str(creds[k])[:40]
                        break
        except Exception:
            hint = "(stored)"
    return {
        "id": a.id, "label": a.label, "account_ref": a.account_ref or hint,
        "auth_method": a.auth_method, "status": a.status,
        "expires_at": a.expires_at.isoformat() if a.expires_at else None,
        "last_checked_at": a.last_checked_at.isoformat() if a.last_checked_at else None,
        "last_error": a.last_error,
    }


@router.get("")
def list_sources(db: DbSession, user: CurrentUser):
    return [_source_out(db, s) for s in db.scalars(select(Source).order_by(Source.id)).all()]


class SourceUpdate(BaseModel):
    is_enabled: bool | None = None
    config: dict | None = None
    schedule_minutes: int | None = None
    max_items_per_cycle: int | None = None
    rate_limit_per_minute: int | None = None
    capabilities: dict | None = None
    compliance_notes: str | None = None


@router.patch("/{source_id}")
def update_source(source_id: int, body: SourceUpdate, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    s = db.get(Source, source_id)
    if not s:
        raise HTTPException(404, "منبع یافت نشد")
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(s, k, v)
    db.commit()
    from app.scheduler.scheduler import reschedule_sources
    reschedule_sources()
    audit(db, admin, "source_updated", "source", source_id, {"fields": list(data.keys())})
    return _source_out(db, s)


@router.post("/{source_id}/test")
async def test_source(source_id: int, db: DbSession, user: CurrentUser):
    """Real connection test — status is only updated based on the actual result."""
    if user.role not in ("admin", "sales_manager"):
        raise HTTPException(403, "دسترسی محدود")
    from app.connectors.registry import get_connector

    s = db.get(Source, source_id)
    if not s:
        raise HTTPException(404, "منبع یافت نشد")
    account = db.scalar(select(ConnectedAccount)
                        .where(ConnectedAccount.source_id == s.id, ConnectedAccount.status == "active")
                        .order_by(ConnectedAccount.id.desc()).limit(1))
    try:
        connector = get_connector(s, account)
        result = await connector.test_connection()
        s.status = "configured" if s.status in ("implemented", "error") else s.status
        s.last_error = ""
        db.commit()
        acceptance_svc.record_acceptance(db, s, "connection", "passed", result)
        return {"ok": True, "result": result}
    except Exception as exc:
        s.last_error = f"{type(exc).__name__}: {exc}"[:2000]
        if s.status not in ("awaiting_credentials",):
            s.status = "error"
        db.commit()
        acceptance_svc.record_acceptance(db, s, "connection", "failed", {"error": str(exc)[:500]})
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


@router.post("/{source_id}/acceptance")
async def run_acceptance(source_id: int, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    s = db.get(Source, source_id)
    if not s:
        raise HTTPException(404, "منبع یافت نشد")
    report = await acceptance_svc.run_acceptance(db, s)
    audit(db, admin, "acceptance_run", "source", source_id, {"result": report.get("result")})
    return report


@router.get("/{source_id}/acceptance")
def acceptance_records(source_id: int, db: DbSession, user: CurrentUser):
    s = db.get(Source, source_id)
    if not s:
        raise HTTPException(404, "منبع یافت نشد")
    return acceptance_svc.acceptance_report(db, s)


@router.post("/{source_id}/sync")
async def manual_sync(source_id: int, db: DbSession, user: CurrentUser):
    if user.role not in ("admin", "sales_manager", "employee"):
        raise HTTPException(403, "دسترسی محدود")
    from app.services.discovery import run_source_sync

    s = db.get(Source, source_id)
    if not s:
        raise HTTPException(404, "منبع یافت نشد")
    summary = await run_source_sync(db, s)
    return summary


class AccountCreate(BaseModel):
    label: str = ""
    auth_method: str = "api_key"  # api_key|access_token|browser_session|username_password|oauth
    credentials: dict  # encrypted at rest; never returned or logged
    expires_at: str | None = None


@router.post("/{source_id}/accounts", status_code=201)
def create_account(source_id: int, body: AccountCreate, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    s = db.get(Source, source_id)
    if not s:
        raise HTTPException(404, "منبع یافت نشد")
    from app.services.normalization import parse_any_date
    account = ConnectedAccount(
        source_id=source_id, label=body.label, auth_method=body.auth_method,
        encrypted_credentials=encrypt_json(body.credentials),
        account_ref=str(body.credentials.get("account_ref") or body.credentials.get("username") or "")[:250],
        status="pending", expires_at=parse_any_date(body.expires_at),
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    audit(db, admin, "account_created", "connected_account", account.id,
          {"source": s.key, "auth_method": body.auth_method,
           "credential_keys": list(body.credentials.keys())})  # keys only — never values
    return _account_out(account)


@router.post("/accounts/{account_id}/verify")
async def verify_account(account_id: int, db: DbSession, admin: CurrentUser):
    """Verify the stored credentials really work against the platform, then mark active."""
    require_admin(admin)
    from app.connectors.registry import get_connector

    a = db.get(ConnectedAccount, account_id)
    if not a:
        raise HTTPException(404, "حساب یافت نشد")
    s = db.get(Source, a.source_id)
    try:
        connector = get_connector(s, a)
        result = await connector.test_connection()
        a.status = "active"
        a.last_checked_at = datetime.now(timezone.utc)
        a.last_error = ""
        if s.status in ("implemented", "configured", "error"):
            s.status = "authenticated"
        db.commit()
        acceptance_svc.record_acceptance(db, s, "authenticate_account", "passed",
                                         {"account_id": a.id, "result": result})
        return {"ok": True, "result": result}
    except Exception as exc:
        a.status = "error"
        a.last_error = f"{type(exc).__name__}: {exc}"[:2000]
        a.last_checked_at = datetime.now(timezone.utc)
        db.commit()
        return {"ok": False, "error": a.last_error}


@router.post("/accounts/{account_id}/revoke")
def revoke_account(account_id: int, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    a = db.get(ConnectedAccount, account_id)
    if not a:
        raise HTTPException(404, "حساب یافت نشد")
    a.status = "revoked"
    a.encrypted_credentials = ""
    a.encrypted_session_state = ""
    db.commit()
    audit(db, admin, "account_revoked", "connected_account", account_id)
    return {"ok": True}


class ManualLead(BaseModel):
    url: str
    title: str
    description: str
    customer_name: str = ""
    source_key: str = "linkedin"


@router.post("/manual-lead")
async def manual_lead(body: ManualLead, db: DbSession, user: CurrentUser):
    """Human-assisted ingestion for manual-only sources (e.g. LinkedIn)."""
    from app.connectors.linkedin import LinkedInConnector
    from app.services.discovery import ingest_raw, services_text

    s = db.scalar(select(Source).where(Source.key == body.source_key).limit(1))
    if not s:
        raise HTTPException(404, "منبع یافت نشد")
    connector = LinkedInConnector(s, None)
    raw = connector.ingest_manual_lead(body.url, body.title, body.description, body.customer_name)
    opp, outcome = await ingest_raw(db, s, raw, services_text(db))
    audit(db, user, "manual_lead", "source", s.id, {"outcome": outcome, "url": body.url})
    return {"outcome": outcome, "opportunity_id": opp.id if opp else None}
