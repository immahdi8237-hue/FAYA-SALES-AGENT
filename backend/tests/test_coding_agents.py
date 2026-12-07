"""Coding-agent connectors: admin CRUD, encrypted token, health probe, adapter-guarded dispatch.

The wire is faked by replacing `coding_agent._request`, so these tests prove the real behaviour
(refusal on a bad answer, no dispatched status without an acknowledgement) without needing an agent.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.security import decrypt_secret, encrypt_secret
from app.main import app
from app.services import coding_agent
from app.services.coding_agent import ConnectorError

client = TestClient(app)

ADMIN = {"username": "admin", "password": "FayaTest@123!"}


def _login(creds):
    r = client.post("/api/auth/login", json=creds)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _admin(db):
    return _login(ADMIN)


def _mk_user(db, username, role, password="Passw0rd!"):
    from app.db.models import User
    from app.core.security import hash_password
    db.add(User(username=username, email=f"{username}@f.local",
                password_hash=hash_password(password), role=role, signup_status="approved"))
    db.commit()
    return _login({"username": username, "password": password})


def _mk_connector(db, H, **over):
    body = {"agent_key": "mcp_coding_agent", "display_name": "ایجنت ساخت کد",
            "base_url": "https://agent.internal:8443", "token": "sekret-token-123",
            "is_enabled": True}
    body.update(over)
    r = client.post("/api/admin/coding-agents", headers=H, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _row(db, agent_key="mcp_coding_agent"):
    from sqlalchemy import select

    from app.db.models import CodingAgent
    return db.scalar(select(CodingAgent).where(CodingAgent.agent_key == agent_key))


class FakeResp:
    def __init__(self, status_code=200, payload=None, broken_json=False):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self._broken = broken_json

    def json(self):
        import json
        if self._broken:
            raise ValueError("no json")
        return json.loads(json.dumps(self._payload))


# --------------------------------------------------------------------------- url / token hygiene
def test_endpoint_requires_absolute_http_url(db):
    H = _admin(db)
    cfg = _mk_connector(db, H, base_url="agent.internal:8443")["id"]
    res = coding_agent.check(_row(db))
    assert res["ok"] is False and "http" in res["detail"]
    cfg_row = _row(db)
    assert cfg  # id returned


def test_query_string_in_base_url_is_not_carried_into_endpoints(db):
    H = _admin(db)
    _mk_connector(db, H, base_url="https://agent.internal:8443/?next=/evil")
    url = coding_agent.endpoint(_row(db), "/health")
    assert url == "https://agent.internal:8443/health"


def test_token_is_encrypted_at_rest_and_never_returned(db):
    H = _admin(db)
    out = _mk_connector(db, H)
    assert out["has_token"] is True and out["is_usable"] is True
    assert "token" not in out and "encrypted_token" not in out
    assert "sekret-token-123" not in str(out)
    assert decrypt_secret(_row(db).encrypted_token) == "sekret-token-123"
    listed = client.get("/api/admin/coding-agents", headers=H).json()
    assert all("token" not in item for item in listed)


def test_missing_token_makes_headers_fail_loudly(db):
    H = _admin(db)
    _mk_connector(db, H, token="")
    with pytest.raises(ConnectorError):
        coding_agent.auth_headers(_row(db))


def test_duplicate_agent_key_is_rejected(db):
    H = _admin(db)
    _mk_connector(db, H)
    r = client.post("/api/admin/coding-agents", headers=H,
                    json={"agent_key": "mcp_coding_agent", "base_url": "https://x.dev", "token": "t"})
    assert r.status_code == 409


def test_blank_agent_key_is_rejected(db):
    H = _admin(db)
    assert client.post("/api/admin/coding-agents", headers=H,
                       json={"agent_key": "  ", "base_url": "https://x.dev", "token": "t"}).status_code == 422


# --------------------------------------------------------------------------- health probe
def test_health_probe_records_healthy(monkeypatch, db):
    H = _admin(db)
    out = _mk_connector(db, H)
    calls = []

    def fake(method, url, *, headers, json, timeout):
        calls.append((method, url, headers, timeout))
        return FakeResp(200)

    monkeypatch.setattr(coding_agent, "_request", fake)
    r = client.post(f"/api/admin/coding-agents/{out['id']}/check", headers=H)
    assert r.status_code == 200 and r.json()["ok"] is True
    assert r.json()["connector"]["health_status"] == "healthy"
    assert calls[0][0] == "GET" and calls[0][1].endswith("/health")
    assert calls[0][2]["Authorization"].startswith("Bearer ")


def test_health_probe_records_down_from_real_status(monkeypatch, db):
    H = _admin(db)
    out = _mk_connector(db, H)
    monkeypatch.setattr(coding_agent, "_request", lambda *a, **k: FakeResp(503))
    r = client.post(f"/api/admin/coding-agents/{out['id']}/check", headers=H)
    assert r.json()["ok"] is False and "503" in r.json()["detail"]
    assert _row(db).health_status == "down"
    assert "503" in _row(db).last_error


def test_health_probe_records_connection_failure(monkeypatch, db):
    H = _admin(db)
    out = _mk_connector(db, H)

    def boom(*a, **k):
        raise OSError("connection refused")

    monkeypatch.setattr(coding_agent, "_request", boom)
    r = client.post(f"/api/admin/coding-agents/{out['id']}/check", headers=H)
    assert r.json()["ok"] is False and "OSError" in r.json()["detail"]
    assert _row(db).health_status == "down"


def test_unreachable_url_reports_down_without_token_leak(monkeypatch, db):
    H = _admin(db)
    out = _mk_connector(db, H, base_url="not-a-url")
    monkeypatch.setattr(coding_agent, "_request", lambda *a, **k: FakeResp(200))
    r = client.post(f"/api/admin/coding-agents/{out['id']}/check", headers=H)
    assert r.json()["ok"] is False
    assert "sekret-token-123" not in r.text


# --------------------------------------------------------------------------- registry
def test_enabled_connector_registers_adapter(db):
    from app.services import agent_dispatch as ad
    H = _admin(db)
    _mk_connector(db, H)
    ad.unregister_adapter("mcp_coding_agent")
    assert coding_agent.sync_registry(db) == ["mcp_coding_agent"]
    assert ad.adapter_available("mcp_coding_agent") is True


def test_disabled_or_malformed_connector_registers_nothing(db):
    from app.services import agent_dispatch as ad
    H = _admin(db)
    ad.unregister_adapter("mcp_coding_agent")
    _mk_connector(db, H, is_enabled=False)
    assert coding_agent.sync_registry(db) == []
    assert ad.adapter_available("mcp_coding_agent") is False

    db.delete(_row(db))
    db.commit()
    _mk_connector(db, H, base_url="ftp://agent.internal", display_name="x", agent_key="other_agent")
    assert coding_agent.sync_registry(db) == []
    assert ad.adapter_available("other_agent") is False


def test_disabling_connector_removes_adapter(db):
    H = _admin(db)
    out = _mk_connector(db, H)
    from app.services import agent_dispatch as ad
    assert coding_agent.sync_registry(db) == ["mcp_coding_agent"]
    client.patch(f"/api/admin/coding-agents/{out['id']}", headers=H, json={"is_enabled": False})
    assert ad.adapter_available("mcp_coding_agent") is False


def test_deleting_connector_removes_adapter(db):
    from app.services import agent_dispatch as ad
    H = _admin(db)
    out = _mk_connector(db, H)
    coding_agent.sync_registry(db)
    client.delete(f"/api/admin/coding-agents/{out['id']}", headers=H)
    assert coding_agent.sync_registry(db) == []
    assert ad.adapter_available("mcp_coding_agent") is False


def test_row_removed_bypassing_api_still_drops_its_adapter(db):
    """A connector can vanish without an admin call (row deleted, DB rebuilt) — the next sync must
    not leave an adapter installed that points at a row that no longer exists."""
    from app.services import agent_dispatch as ad
    H = _admin(db)
    _mk_connector(db, H)
    assert coding_agent.sync_registry(db) == ["mcp_coding_agent"]

    row = _row(db)
    db.delete(row)
    db.commit()

    assert coding_agent.sync_registry(db) == []
    assert ad.adapter_available("mcp_coding_agent") is False


# --------------------------------------------------------------------------- dispatch semantics
def test_dispatch_ack_needs_an_id(monkeypatch, db):
    H = _admin(db)
    _mk_connector(db, H)
    cfg = _row(db)
    monkeypatch.setattr(coding_agent, "_request", lambda *a, **k: FakeResp(200, {"status": "queued"}))
    with pytest.raises(ConnectorError):
        coding_agent.dispatch(cfg, {"project_id": 5})

    monkeypatch.setattr(coding_agent, "_request", lambda *a, **k: FakeResp(200, {"task_id": 771}, broken_json=False))
    assert coding_agent.dispatch(cfg, {"project_id": 5}) == {"ref": "771"}


def test_dispatch_rejection_is_not_swallowed(monkeypatch, db):
    H = _admin(db)
    _mk_connector(db, H)
    monkeypatch.setattr(coding_agent, "_request", lambda *a, **k: FakeResp(401))
    with pytest.raises(ConnectorError) as exc:
        coding_agent.dispatch(_row(db), {"project_id": 5})
    assert "401" in str(exc.value)


def test_dispatch_body_carries_the_brief_and_scope(monkeypatch, db):
    H = _admin(db)
    _mk_connector(db, H)
    seen = {}

    def fake(method, url, *, headers, json, timeout):
        seen.update({"method": method, "url": url, "json": json, "timeout": timeout})
        return FakeResp(200, {"ref": "BUILD-9"})

    monkeypatch.setattr(coding_agent, "_request", fake)
    out = coding_agent.dispatch(_row(db), {"project_id": 5, "code": "PRJ-1", "title": "سایت",
                                           "brief": "# بریف\n- فاز ۱", "price": 80000000})
    assert out == {"ref": "BUILD-9"}
    assert seen["method"] == "POST" and seen["url"].endswith("/v1/tasks")
    assert seen["json"]["code"] == "PRJ-1"
    assert "فاز ۱" in seen["json"]["brief"]
    assert seen["json"]["payload"]["price"] == 80000000
    assert "brief" not in seen["json"]["payload"]


# --------------------------------------------------------------------------- end to end via API
def _approved_task(db, H):
    """A task on the external coding-agent path: these cases are about the connector, not the builder."""
    from tests.test_agent_dispatch import _mk_project
    assert client.put("/api/admin/settings/engine", headers=H,
                      json={"builder_engine": "external"}).status_code == 200
    pid = _mk_project(db, H)
    tid = client.post(f"/api/agent-tasks/from-project/{pid}", headers=H).json()["id"]
    client.post(f"/api/agent-tasks/{tid}/approve", headers=H)
    return tid


def test_task_sees_adapter_once_connector_is_enabled(monkeypatch, db):
    H = _admin(db)
    tid = _approved_task(db, H)
    assert client.get(f"/api/agent-tasks/{tid}", headers=H).json()["adapter_available"] is False
    monkeypatch.setattr(coding_agent, "_request", lambda *a, **k: FakeResp(200, {"ref": "BUILD-1"}))
    _mk_connector(db, H)
    assert client.get(f"/api/agent-tasks/{tid}", headers=H).json()["adapter_available"] is True


def test_dispatch_over_api_stores_real_ref(monkeypatch, db):
    H = _admin(db)
    tid = _approved_task(db, H)
    calls = []

    def fake(method, url, *, headers, json, timeout):
        calls.append((method, url, json))
        return FakeResp(200, {"ref": "BUILD-77"})

    monkeypatch.setattr(coding_agent, "_request", fake)
    _mk_connector(db, H)
    r = client.post(f"/api/agent-tasks/{tid}/dispatch", headers=H)
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["status"] == "dispatched" and t["result_ref"] == "BUILD-77" and t["dispatched_at"]
    assert calls and calls[0][2]["brief"].startswith("# بریف ساخت پروژه")
    assert _row(db).last_dispatch_ref == "BUILD-77"


def test_dispatch_over_api_stays_ready_when_agent_refuses(monkeypatch, db):
    H = _admin(db)
    tid = _approved_task(db, H)
    monkeypatch.setattr(coding_agent, "_request", lambda *a, **k: FakeResp(500))
    _mk_connector(db, H)
    r = client.post(f"/api/agent-tasks/{tid}/dispatch", headers=H)
    assert r.status_code == 502
    t = client.get(f"/api/agent-tasks/{tid}", headers=H).json()
    assert t["status"] == "failed" and "500" in t["error"]
    assert t["dispatched_at"] is None


def test_dispatch_refused_when_connector_disabled(monkeypatch, db):
    H = _admin(db)
    tid = _approved_task(db, H)
    monkeypatch.setattr(coding_agent, "_request", lambda *a, **k: FakeResp(200, {"ref": "X"}))
    _mk_connector(db, H, is_enabled=False)
    r = client.post(f"/api/agent-tasks/{tid}/dispatch", headers=H)
    assert r.status_code == 501
    assert client.get(f"/api/agent-tasks/{tid}", headers=H).json()["status"] == "ready"


def test_disabled_user_cannot_manage_connectors(db):
    U = _mk_user(db, "viewer1", "viewer")
    assert client.get("/api/admin/coding-agents", headers=U).status_code == 200  # read is allowed
    assert client.post("/api/admin/coding-agents", headers=U,
                       json={"agent_key": "k", "base_url": "https://x.dev", "token": "t"}).status_code == 403
    H = _admin(db)
    out = _mk_connector(db, H)
    assert client.post(f"/api/admin/coding-agents/{out['id']}/check", headers=U).status_code == 403


def test_timeout_is_clamped_to_sane_bounds(db):
    H = _admin(db)
    out = _mk_connector(db, H, timeout_seconds=1)
    assert out["timeout_seconds"] == 3
    assert client.patch(f"/api/admin/coding-agents/{out['id']}", headers=H,
                        json={"timeout_seconds": 9999}).json()["timeout_seconds"] == 300


def test_token_rotation_resets_health_state(monkeypatch, db):
    H = _admin(db)
    out = _mk_connector(db, H)
    monkeypatch.setattr(coding_agent, "_request", lambda *a, **k: FakeResp(200))
    client.post(f"/api/admin/coding-agents/{out['id']}/check", headers=H)
    assert _row(db).health_status == "healthy"
    client.patch(f"/api/admin/coding-agents/{out['id']}", headers=H, json={"token": "new-token-456"})
    assert _row(db).health_status == "unknown"
    assert decrypt_secret(_row(db).encrypted_token) == "new-token-456"
    assert client.patch(f"/api/admin/coding-agents/{out['id']}", headers=H, json={"token": ""}).json()["has_token"] is False
