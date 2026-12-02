from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.core.deps import CurrentUser, DbSession, audit, require_admin
from app.db.models import Keyword, SearchProfile

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


def _profile_out(db, p: SearchProfile) -> dict:
    kws = db.scalars(select(Keyword).where(Keyword.search_profile_id == p.id)).all()
    return {
        "id": p.id, "name": p.name, "service_category": p.service_category,
        "is_active": p.is_active, "priority": p.priority,
        "semantic_enabled": p.semantic_enabled, "exact_match_only": p.exact_match_only,
        "languages": p.languages or [], "industries": p.industries or [],
        "source_keys": p.source_keys or [], "min_budget": p.min_budget,
        "project_types": p.project_types or [],
        "include_keywords": [k.text for k in kws if k.kind == "include"],
        "exclude_keywords": [k.text for k in kws if k.kind == "exclude"],
        "synonyms": [k.text for k in kws if k.kind == "synonym"],
    }


class ProfileIn(BaseModel):
    name: str
    service_category: str = ""
    is_active: bool = True
    priority: int = 5
    semantic_enabled: bool = True
    exact_match_only: bool = False
    languages: list[str] = ["fa"]
    industries: list[str] = []
    source_keys: list[str] = []
    min_budget: float | None = None
    project_types: list[str] = []
    include_keywords: list[str] = []
    exclude_keywords: list[str] = []
    synonyms: list[str] = []


@router.get("")
def list_profiles(db: DbSession, user: CurrentUser):
    return [_profile_out(db, p) for p in db.scalars(select(SearchProfile).order_by(SearchProfile.id)).all()]


def _apply(db, p: SearchProfile, body: ProfileIn) -> None:
    p.name = body.name
    p.service_category = body.service_category
    p.is_active = body.is_active
    p.priority = body.priority
    p.semantic_enabled = body.semantic_enabled
    p.exact_match_only = body.exact_match_only
    p.languages = body.languages
    p.industries = body.industries
    p.source_keys = body.source_keys
    p.min_budget = body.min_budget
    p.project_types = body.project_types
    # replace keywords
    for k in db.scalars(select(Keyword).where(Keyword.search_profile_id == p.id)).all():
        db.delete(k)
    db.flush()
    for text in body.include_keywords:
        if text.strip():
            db.add(Keyword(search_profile_id=p.id, text=text.strip(), kind="include"))
    for text in body.exclude_keywords:
        if text.strip():
            db.add(Keyword(search_profile_id=p.id, text=text.strip(), kind="exclude"))
    for text in body.synonyms:
        if text.strip():
            db.add(Keyword(search_profile_id=p.id, text=text.strip(), kind="synonym"))


@router.post("", status_code=201)
def create_profile(body: ProfileIn, db: DbSession, user: CurrentUser):
    if user.role not in ("admin", "sales_manager"):
        raise HTTPException(403, "دسترسی محدود")
    p = SearchProfile(name=body.name)
    _apply(db, p, body)
    db.add(p)
    db.commit()
    db.refresh(p)
    audit(db, user, "search_profile_created", "search_profile", p.id)
    return _profile_out(db, p)


@router.put("/{profile_id}")
def update_profile(profile_id: int, body: ProfileIn, db: DbSession, user: CurrentUser):
    if user.role not in ("admin", "sales_manager"):
        raise HTTPException(403, "دسترسی محدود")
    p = db.get(SearchProfile, profile_id)
    if not p:
        raise HTTPException(404, "پروفایل یافت نشد")
    _apply(db, p, body)
    db.commit()
    audit(db, user, "search_profile_updated", "search_profile", profile_id)
    return _profile_out(db, p)


@router.delete("/{profile_id}")
def delete_profile(profile_id: int, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    p = db.get(SearchProfile, profile_id)
    if not p:
        raise HTTPException(404, "پروفایل یافت نشد")
    db.delete(p)
    db.commit()
    audit(db, admin, "search_profile_deleted", "search_profile", profile_id)
    return {"ok": True}
