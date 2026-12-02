"""Branding settings: public read, admin-only write, and logo-URL hardening.

The logo is stored as a URL/inline data URL and rendered in an <img src>, so script-bearing
schemes (javascript:, data:text/html, data:image/svg+xml) and protocol-relative URLs must be
rejected to prevent stored XSS. These tests lock that behaviour plus the admin authorization
and the empty-value → default resolution.
"""
from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.api.admin import set_branding
from app.api.branding import (
    DEFAULT_BRANDING,
    BrandingIn,
    get_branding,
    read_branding,
    sanitize_logo_url,
)
from app.db.models import User


def test_read_branding_returns_defaults_when_unset(db):
    assert read_branding(db) == DEFAULT_BRANDING
    # the public route returns the same resolved dict
    assert get_branding(db) == DEFAULT_BRANDING


@pytest.mark.parametrize(
    "bad",
    [
        "javascript:alert(1)",
        "data:text/html;base64,PHNjcmlwdD4=",
        "data:image/svg+xml;base64,PHN2Zz4=",
        "//evil.example.com/logo.png",
        "ftp://evil.example.com/logo.png",
    ],
)
def test_sanitize_logo_url_blocks_script_vectors(bad):
    with pytest.raises(HTTPException) as exc:
        sanitize_logo_url(bad)
    assert exc.value.status_code == 400


@pytest.mark.parametrize(
    "good",
    [
        "/brand/logo.png",
        "data:image/png;base64,iVBORw0KGgo=",
        "data:image/webp;base64,UklGRg==",
        "https://cdn.example.com/logo.png",
    ],
)
def test_sanitize_logo_url_allows_safe_forms(good):
    assert sanitize_logo_url(good) == good


def test_sanitize_logo_url_empty_falls_back_to_default():
    assert sanitize_logo_url("") == DEFAULT_BRANDING["logo_url"]


def test_set_branding_persists_and_resets(db, admin_user):
    set_branding(
        BrandingIn(company_name="شرکت آزمایشی", logo_url="data:image/png;base64,iVBORw0KGgo="),
        db,
        admin_user,
    )
    got = read_branding(db)
    assert got["company_name"] == "شرکت آزمایشی"
    assert got["logo_url"] == "data:image/png;base64,iVBORw0KGgo="
    # untouched fields keep their defaults
    assert got["tagline"] == DEFAULT_BRANDING["tagline"]

    # clearing every field resolves back to the defaults on read
    set_branding(
        BrandingIn(company_name="", tagline="", login_title="", login_tagline="", logo_url=""),
        db,
        admin_user,
    )
    assert read_branding(db) == DEFAULT_BRANDING


def test_set_branding_rejects_invalid_logo_without_persisting(db, admin_user):
    with pytest.raises(HTTPException) as exc:
        set_branding(BrandingIn(company_name="X", logo_url="javascript:alert(1)"), db, admin_user)
    assert exc.value.status_code == 400
    # the rejected write must not have changed the stored branding
    assert read_branding(db) == DEFAULT_BRANDING


def test_set_branding_requires_admin(db):
    employee = User(username="emp", email="emp@example.local", password_hash="x", role="employee")
    db.add(employee)
    db.commit()
    with pytest.raises(HTTPException) as exc:
        set_branding(BrandingIn(company_name="X"), db, employee)
    assert exc.value.status_code == 403
