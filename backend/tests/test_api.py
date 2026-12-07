"""HTTP API tests: auth, RBAC, and the security invariant that credentials are never exposed."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app

# Used without a context manager on purpose: that skips the lifespan (init_db/seed/scheduler),
# so the `db` fixture fully controls schema + seed for isolation.
client = TestClient(app)

ADMIN = {"username": "admin", "password": "FayaTest@123!"}


def _login(creds=ADMIN):
    r = client.post("/api/auth/login", json=creds)
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _H(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def authed(db):
    """Reset+seed schema (via db fixture) then return an admin auth header."""
    return _H(_login())


def test_health_public(db):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_login_success(db):
    r = client.post("/api/auth/login", json=ADMIN)
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["role"] == "admin"
    assert "password" not in body["user"]
    assert "password_hash" not in body["user"]


def test_login_wrong_password(db):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "nope"})
    assert r.status_code == 401


def test_protected_route_requires_token(db):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/dashboard/stats").status_code == 401


def test_me_returns_current_user(authed):
    r = client.get("/api/auth/me", headers=authed)
    assert r.status_code == 200
    assert r.json()["username"] == "admin"


def test_dashboard_stats_shape(authed):
    r = client.get("/api/dashboard/stats", headers=authed)
    assert r.status_code == 200
    body = r.json()
    assert "total_opportunities" in body
    assert "connector_health" in body


def test_dashboard_analytics_endpoints_no_join_error(authed):
    # regression: an ambiguous outerjoin in team_performance_report raised
    # sqlalchemy InvalidRequestError -> HTTP 500 on the dashboard.
    for path in ("/api/dashboard/team-performance", "/api/dashboard/funnel",
                 "/api/dashboard/lost-reasons", "/api/dashboard/source-conversion"):
        r = client.get(path, headers=authed)
        assert r.status_code == 200, f"{path} -> {r.status_code}: {r.text[:200]}"
    tp = client.get("/api/dashboard/team-performance", headers=authed).json()
    assert isinstance(tp, list)
    assert all({"user_id", "owned", "won", "escalations_resolved"} <= set(row) for row in tp)


def test_sources_lists_seeded_connectors(authed):
    r = client.get("/api/sources", headers=authed)
    assert r.status_code == 200
    keys = {s["key"] for s in r.json()}
    assert {"ponisha", "karlancer", "parscoders", "linkedin", "telegram", "test_adapter"} <= keys


def test_admin_endpoint_forbidden_for_employee(db):
    from app.db.models import User
    from app.core.security import hash_password
    db.add(User(username="emp1", email="emp1@fayatech.local",
                password_hash=hash_password("Passw0rd!"), role="employee"))
    db.commit()
    token = _login({"username": "emp1", "password": "Passw0rd!"})
    r = client.get("/api/admin/audit-logs", headers=_H(token))
    assert r.status_code == 403


def test_credentials_never_exposed_in_responses(db):
    token = _login()
    H = _H(token)
    sources = client.get("/api/sources", headers=H).json()
    src = next(s for s in sources if s["key"] == "ponisha")
    secret_password = "Sup3rS3cretPass!"
    secret_key = "sk-ant-LEAKED-VALUE-123"
    r = client.post(f"/api/sources/{src['id']}/accounts", headers=H, json={
        "label": "حساب اصلی", "auth_method": "username_password",
        "credentials": {"username": "faya_user", "password": secret_password,
                        "api_key": secret_key},
    })
    assert r.status_code == 201, r.text
    # the create response must not echo the secrets
    assert secret_password not in r.text
    assert secret_key not in r.text

    # nor may the sources listing
    listing = client.get("/api/sources", headers=H)
    assert secret_password not in listing.text
    assert secret_key not in listing.text

    # the stored value must be ciphertext, not plaintext
    from sqlalchemy import select
    from app.db.models import ConnectedAccount
    from app.core.security import decrypt_json
    acct = db.scalar(select(ConnectedAccount).order_by(ConnectedAccount.id.desc()).limit(1))
    assert secret_password not in acct.encrypted_credentials
    assert decrypt_json(acct.encrypted_credentials)["password"] == secret_password


def test_audit_log_records_credential_keys_not_values(db):
    token = _login()
    H = _H(token)
    sources = client.get("/api/sources", headers=H).json()
    src = next(s for s in sources if s["key"] == "karlancer")
    client.post(f"/api/sources/{src['id']}/accounts", headers=H, json={
        "label": "x", "auth_method": "api_key",
        "credentials": {"api_key": "SECRET-VALUE-XYZ"},
    })
    logs = client.get("/api/admin/audit-logs", headers=H).json()
    acct_logs = [l for l in logs if l["action"] == "account_created"]
    assert acct_logs
    detail = acct_logs[0]["detail"]
    assert "credential_keys" in detail
    assert "api_key" in detail["credential_keys"]
    assert "SECRET-VALUE-XYZ" not in str(detail)


def test_revoke_wipes_credentials(db):
    token = _login()
    H = _H(token)
    sources = client.get("/api/sources", headers=H).json()
    src = next(s for s in sources if s["key"] == "parscoders")
    created = client.post(f"/api/sources/{src['id']}/accounts", headers=H, json={
        "label": "temp", "auth_method": "api_key", "credentials": {"api_key": "K"},
    }).json()
    r = client.post(f"/api/sources/accounts/{created['id']}/revoke", headers=H)
    assert r.status_code == 200
    from app.db.models import ConnectedAccount
    acct = db.get(ConnectedAccount, created["id"])
    assert acct.encrypted_credentials == ""
    assert acct.status == "revoked"


def test_default_cors_covers_both_dev_origin_spellings():
    """A browser on http://127.0.0.1:3000 is a different origin than http://localhost:3000; if only one
    is allowed the preflight fails and the UI looks like a dead backend rather than a CORS mistake."""
    from app.core.config import Settings

    default = Settings.model_fields["cors_origins"].default
    origins = {o.strip() for o in default.split(",")}
    assert {"http://localhost:3000", "http://127.0.0.1:3000"} <= origins
