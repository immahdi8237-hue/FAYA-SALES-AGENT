"""Auth self-service endpoints: pending-approval registration and non-enumerating password reset.

The security invariant under test: a freshly registered account is inactive and cannot log in until
an admin approves it, and forgot-password never reveals whether an identifier maps to a real account.
"""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app

# No context manager → lifespan (init_db/seed) is skipped; the `db` fixture owns schema + seed.
client = TestClient(app)

ADMIN = {"username": "admin", "password": "FayaTest@123!"}


def _login(creds):
    return client.post("/api/auth/login", json=creds)


def _admin_headers(db):
    r = _login(ADMIN)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _notifications(db, ntype):
    from app.db.models import Notification
    return db.scalars(select(Notification).where(Notification.type == ntype)).all()


def test_register_creates_inactive_pending_account(db):
    r = client.post("/api/auth/register", json={
        "username": "newuser", "email": "New@Example.com", "password": "Passw0rd!", "full_name": "New User",
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["ok"] is True and "تأیید" in body["message"]

    from app.db.models import User
    u = db.scalar(select(User).where(User.username == "newuser"))
    assert u is not None and u.is_active is False and u.role == "employee"
    assert u.email == "new@example.com"  # normalized to lowercase

    # admin is notified that an approval is pending
    assert len(_notifications(db, "signup_request")) >= 1


def test_register_cannot_log_in_until_approved(db):
    client.post("/api/auth/register", json={
        "username": "pending1", "email": "pending1@example.com", "password": "Passw0rd!",
    })
    r = _login({"username": "pending1", "password": "Passw0rd!"})
    assert r.status_code == 403  # inactive account

    # admin activates it
    from app.db.models import User
    u = db.scalar(select(User).where(User.username == "pending1"))
    u.is_active = True
    db.commit()

    r2 = _login({"username": "pending1", "password": "Passw0rd!"})
    assert r2.status_code == 200
    assert r2.json()["user"]["role"] == "employee"


def test_register_rejects_duplicate_username_and_email(db):
    r1 = client.post("/api/auth/register", json={
        "username": "dup", "email": "dup@example.com", "password": "Passw0rd!",
    })
    assert r1.status_code == 201
    r2 = client.post("/api/auth/register", json={
        "username": "dup", "email": "other@example.com", "password": "Passw0rd!",
    })
    assert r2.status_code == 409
    r3 = client.post("/api/auth/register", json={
        "username": "other", "email": "dup@example.com", "password": "Passw0rd!",
    })
    assert r3.status_code == 409


def test_register_validates_short_password_and_username(db):
    r = client.post("/api/auth/register", json={
        "username": "okname", "email": "ok@example.com", "password": "short",
    })
    assert r.status_code == 422
    r2 = client.post("/api/auth/register", json={
        "username": "ab", "email": "ab@example.com", "password": "Passw0rd!",
    })
    assert r2.status_code == 422


def test_forgot_password_existing_account_notifies_admin_without_leaking(db):
    r = client.post("/api/auth/forgot-password", json={"identifier": "admin"})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    # generic message — does not confirm the account exists
    assert "اگر حسابی" in body["message"]
    assert len(_notifications(db, "password_reset_request")) >= 1


def test_forgot_password_unknown_identifier_is_identical_and_silent(db):
    r = client.post("/api/auth/forgot-password", json={"identifier": "ghost@nowhere.com"})
    assert r.status_code == 200
    assert "اگر حسابی" in r.json()["message"]
    assert len(_notifications(db, "password_reset_request")) == 0


def test_forgot_password_matches_email_case_insensitively(db):
    # seeded admin email is admin@fayatech.local
    r = client.post("/api/auth/forgot-password", json={"identifier": "ADMIN@FAYATECH.LOCAL"})
    assert r.status_code == 200
    assert len(_notifications(db, "password_reset_request")) >= 1
