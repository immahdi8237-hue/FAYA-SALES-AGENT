"""Branding settings — company name, tagline, login copy and logo.

The public ``GET /api/branding`` is unauthenticated so the login page can render the
brand before any session exists. Writes go through ``PUT /api/admin/settings/branding``
(see ``app.api.admin``) which reuses the validators defined here.

Logo handling: the logo is referenced by URL, never stored as a binary blob. Allowed
forms are the bundled static asset (``/brand/logo.png``), an admin-uploaded inline
``data:image/(png|jpeg|jpg|webp|gif);base64,…`` URL, or an external ``http(s)`` URL.
SVG and script-bearing schemes (``javascript:``, ``data:text/html``, ``data:image/svg+xml``)
are rejected to prevent stored XSS via the ``<img src>``.
"""
from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.core.deps import DbSession
from app.db.models import AppSetting

router = APIRouter(tags=["branding"])

DEFAULT_BRANDING: dict[str, str] = {
    "company_name": "فایاتک",
    "tagline": "عامل فروش هوشمند",
    "login_title": "فایاتک — عامل فروش هوشمند",
    "login_tagline": "کشف، تحلیل و پیگیری خودکار فرصت‌های فروش",
    "logo_url": "/brand/logo.png",
}

_TEXT_LIMITS: dict[str, int] = {
    "company_name": 60,
    "tagline": 80,
    "login_title": 120,
    "login_tagline": 160,
}

# ~750 KiB decoded — generous for a logo, small enough to keep the DB row sane.
_MAX_LOGO_LEN = 1_000_000
_DATA_URL_RE = re.compile(r"^data:image/(?:png|jpeg|jpg|webp|gif);base64,[A-Za-z0-9+/=]+$")


class BrandingIn(BaseModel):
    company_name: str | None = None
    tagline: str | None = None
    login_title: str | None = None
    login_tagline: str | None = None
    logo_url: str | None = None


def read_branding(db) -> dict:
    """Return stored branding merged over the defaults (empty values fall back)."""
    row = db.scalar(select(AppSetting).where(AppSetting.key == "branding"))
    stored = row.value if row and isinstance(row.value, dict) else {}
    out = dict(DEFAULT_BRANDING)
    for key in DEFAULT_BRANDING:
        val = stored.get(key)
        if isinstance(val, str) and val.strip():
            out[key] = val
    return out


def sanitize_logo_url(value: str) -> str:
    v = (value or "").strip()
    if not v:
        return DEFAULT_BRANDING["logo_url"]
    if len(v) > _MAX_LOGO_LEN:
        raise HTTPException(400, "حجم لوگو بیش از حد مجاز است (حداکثر حدود ۷۵۰ کیلوبایت)")
    low = v.lower()
    # bundled/relative asset path (single leading slash; reject protocol-relative '//')
    if v.startswith("/") and not v.startswith("//"):
        return v
    # inline raster data URL only — SVG can carry <script> so it is blocked
    if low.startswith("data:"):
        if _DATA_URL_RE.match(v):
            return v
        raise HTTPException(400, "فرمت لوگو نامعتبر است؛ فقط PNG/JPEG/WebP/GIF مجاز است")
    if low.startswith("https://") or low.startswith("http://"):
        return v
    raise HTTPException(400, "آدرس لوگو نامعتبر است")


def build_branding_value(body: BrandingIn) -> dict:
    """Validate/clean a partial update into the fields that should be written."""
    cleaned: dict[str, str] = {}
    for key, limit in _TEXT_LIMITS.items():
        raw = getattr(body, key)
        if raw is None:
            continue
        text = raw.strip()
        if len(text) > limit:
            raise HTTPException(400, f"متن «{key}» بیش از {limit} نویسه است")
        cleaned[key] = text
    if body.logo_url is not None:
        cleaned["logo_url"] = sanitize_logo_url(body.logo_url)
    return cleaned


def logo_kind(logo_url: str) -> str:
    """Classify a logo URL for audit logging without persisting the value itself."""
    if not logo_url or logo_url == DEFAULT_BRANDING["logo_url"]:
        return "default"
    if logo_url.startswith("data:"):
        return "data"
    return "external"


@router.get("/branding")
def get_branding(db: DbSession):
    """Public, unauthenticated branding for the login screen and app shell."""
    return read_branding(db)
