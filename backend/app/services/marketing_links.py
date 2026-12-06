"""Deterministic UTM / tracked-link builder for owned marketing channels.

To attribute a *real* lead back to the content that produced it, links need consistent campaign/source
tags. This module builds those links from persisted campaign + content rows and a destination URL — it
is a naming/tracking convention, not a performance claim, so it introduces no fabricated numbers.

Rules are deterministic: utm_source is the channel, utm_medium the channel class, utm_campaign a safe
slug + the campaign id, utm_content the angle slug + the piece id. Persian text is not URL-safe, so the
slug keeps only ASCII/digits and always falls back to the numeric id — the link stays valid and stable
without inventing latin transliterations. Nothing is stored and nothing is published here.
"""
from __future__ import annotations

import re
from urllib.parse import urlencode

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Campaign, ContentPiece

# channel key -> (utm_source, utm_medium)
CHANNEL_UTM: dict[str, tuple[str, str]] = {
    "telegram_channel": ("telegram", "social"),
    "instagram": ("instagram", "social"),
    "linkedin_page": ("linkedin", "social"),
    "email_list": ("newsletter", "email"),
    "website_blog": ("website", "web"),
    "test": ("test", "test"),
}
_SAFE = re.compile(r"[^a-z0-9]+")


def _slug(text: str, *, fallback: str, max_len: int = 32) -> str:
    asciiish = _SAFE.sub("-", (text or "").lower()).strip("-")
    return (asciiish[:max_len].rstrip("-")) or fallback


def build_url(*, base: str, campaign: Campaign, piece: ContentPiece | None = None,
              channel_key: str = "", target: str = "", term: str = "") -> dict:
    """Compose one tracked URL. ``target`` is the landing page (defaults to ``base``)."""
    source, medium = CHANNEL_UTM.get(channel_key, (channel_key or "other", "other"))
    utm = {
        "utm_source": source,
        "utm_medium": medium,
        "utm_campaign": f"{_slug(campaign.name, fallback='campaign')}-{campaign.id}",
    }
    if piece is not None:
        utm["utm_content"] = f"{_slug(piece.angle, fallback='post')}-{piece.id}"
    if term:
        utm["utm_term"] = _slug(term, fallback="term")
    landing = (target or base).strip()
    joiner = "&" if "?" in landing else "?"
    url = f"{landing}{joiner}{urlencode(utm)}"
    return {"url": url, "utm": utm}


def piece_links(db: Session, *, campaign_id: int, target: str = "", base_url: str = "",
                statuses: tuple[str, ...] = ("published", "approved", "scheduled"), limit: int = 50) -> dict:
    """Tracked links for a campaign's publishable content (most-relevant first). Pure derivation."""
    campaign = db.get(Campaign, campaign_id)
    if not campaign:
        return {"campaign_id": campaign_id, "campaign_name": "", "links": [], "error": "campaign_not_found"}
    base = (base_url or settings.public_base_url or "").rstrip("/")
    stmt = select(ContentPiece).where(ContentPiece.campaign_id == campaign_id)
    if statuses:
        stmt = stmt.where(ContentPiece.status.in_(list(statuses)))
    pieces = db.scalars(stmt.order_by(ContentPiece.published_at.desc(), ContentPiece.id.desc())
                        .limit(max(1, min(limit, 200)))).all()
    links = []
    for p in pieces:
        built = build_url(base=base, campaign=campaign, piece=p, channel_key=p.channel_key, target=target)
        links.append({"piece_id": p.id, "title": p.title, "channel_key": p.channel_key,
                      "status": p.status, "angle": p.angle or "", "url": built["url"], "utm": built["utm"]})
    return {"campaign_id": campaign.id, "campaign_name": campaign.name, "base": base,
            "target": (target or base), "links": links}


def campaign_link(db: Session, *, campaign_id: int, target: str = "", base_url: str = "", term: str = "") -> dict:
    """A single campaign-level tracked link (no per-piece content id)."""
    campaign = db.get(Campaign, campaign_id)
    if not campaign:
        return {"error": "campaign_not_found"}
    base = (base_url or settings.public_base_url or "").rstrip("/")
    built = build_url(base=base, campaign=campaign, channel_key="", target=target, term=term)
    return {"campaign_id": campaign.id, "campaign_name": campaign.name, **built}
