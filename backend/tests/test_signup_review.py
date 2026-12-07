"""Admin approval/rejection of pending self-service signups.

Invariants: only an admin may review; approving activates the account and unblocks login;
rejecting keeps it inactive and records the reason; a non-pending account cannot be re-reviewed.
"""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app

client = TestClient(app)

ADMIN = {"username": "admin", "password": "FayaTest@123!"}


def _login(creds):
    return client.post("/api/auth/login", json=creds)


def _admin_headers():
    r = _login(ADMIN)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _signup(username, email=None, password="Passw0rd!"):
    r = client.post("/api/auth/register", json={
        "username": username, "email": email or f"{username}@example.com", "password": password,
        "full_name": f"User {username}",
    })
    assert r.status_code == 201, r.text


def _uid(db, username):
    from app.db.models import User
    return db.scalar(select(User).where(User.username == username)).id


def _notifications(db, ntype):
    from app.db.models import Notification
    return db.scalars(select(Notification).where(Notification.type == ntype)).all()


def test_pending_requires_admin(db):
    from app.db.models import User
    from app.core.security import hash_password
    db.add(User(username="emp1", email="emp1@f.local", password_hash=hash_password("Passw0rd!"),
                role="employee", signup_status="approved"))
    db.commit()
    token = _login({"username": "emp1", "password": "Passw0rd!"}).json()["access_token"]
    H = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/auth/users/pending", headers=H).status_code == 403
    assert client.post("/api/auth/users/1/approve", headers=H).status_code == 403


def test_list_pending_shows_only_pending(db):
    _signup("alice")
    _signup("bob")
    # an admin-created active user must not appear
    from app.db.models import User
    from app.core.security import hash_password
    db.add(User(username="carol", email="carol@f.local", password_hash=hash_password("Passw0rd!"),
                role="employee", is_active=True, signup_status="approved"))
    db.commit()
    rows = client.get("/api/auth/users/pending", headers=_admin_headers()).json()
    names = {r["username"] for r in rows}
    assert {"alice", "bob"} <= names and "carol" not in names


def test_approve_activates_and_unblocks_login(db):
    _signup("dave")
    uid = _uid(db, "dave")
    r = client.post(f"/api/auth/users/{uid}/approve", headers=_admin_headers())
    assert r.status_code == 200, r.text
    assert r.json()["is_active"] is True and r.json()["signup_status"] == "approved"

    # login now works
    assert _login({"username": "dave", "password": "Passw0rd!"}).status_code == 200
    # and it is gone from the pending list
    assert "dave" not in {x["username"] for x in client.get("/api/auth/users/pending", headers=_admin_headers()).json()}
    # the applicant is notified
    assert len(_notifications(db, "signup_approved")) >= 1


def test_login_on_pending_gives_pending_message(db):
    _signup("erin")
    r = _login({"username": "erin", "password": "Passw0rd!"})
    assert r.status_code == 403
    assert "انتظار تأیید" in r.json()["detail"]


def test_reject_keeps_inactive_records_reason_and_notifies(db):
    _signup("frank")
    uid = _uid(db, "frank")
    r = client.post(f"/api/auth/users/{uid}/reject", headers=_admin_headers(),
                    json={"reason": "موقعیت پر شده است"})
    assert r.status_code == 200, r.text
    assert r.json()["is_active"] is False and r.json()["signup_status"] == "rejected"
    assert r.json()["review_note"] == "موقعیت پر شده است"

    # login is blocked with the rejected message
    rl = _login({"username": "frank", "password": "Passw0rd!"})
    assert rl.status_code == 403 and "رد شده" in rl.json()["detail"]
    assert len(_notifications(db, "signup_rejected")) >= 1


def test_reviewing_non_pending_returns_conflict(db):
    _signup("grace")
    uid = _uid(db, "grace")
    H = _admin_headers()
    assert client.post(f"/api/auth/users/{uid}/approve", headers=H).status_code == 200
    # already approved — cannot re-approve or reject
    assert client.post(f"/api/auth/users/{uid}/approve", headers=H).status_code == 409
    assert client.post(f"/api/auth/users/{uid}/reject", headers=H, json={}).status_code == 409


def test_approve_unknown_user_404(db):
    assert client.post("/api/auth/users/999999/approve", headers=_admin_headers()).status_code == 404
