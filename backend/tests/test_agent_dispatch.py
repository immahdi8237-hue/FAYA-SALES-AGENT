"""Coding-agent dispatch layer: brief generation, human approval gate, adapter-guarded dispatch, RBAC."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app

client = TestClient(app)

ADMIN = {"username": "admin", "password": "FayaTest@123!"}


def _login(creds):
    r = client.post("/api/auth/login", json=creds)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _admin(db):
    return _login(ADMIN)


def _external_builder(H):
    """Pin new tasks onto the external coding-agent path, so these cases test the connector gate."""
    r = client.put("/api/admin/settings/engine", headers=H, json={"builder_engine": "external"})
    assert r.status_code == 200, r.text
    assert r.json()["engine"]["builder_engine"] == "external"


def _mk_user(db, username, role, password="Passw0rd!"):
    from app.db.models import User
    from app.core.security import hash_password
    db.add(User(username=username, email=f"{username}@f.local",
                password_hash=hash_password(password), role=role, signup_status="approved"))
    db.commit()
    return _login({"username": username, "password": password})


def _mk_project(db, H, **over):
    body = {"title": "سایت فروشگاهی", "price": 80000000,
            "summary": "فاز ۱: فروشگاه + پنل",
            "deliverables": [{"title": "طراحی UI", "note": "فیک‌فریم"}],
            "milestones": [{"title": "تحویل فاز ۱", "due": "2026-12-20", "status": "pending"}]}
    body.update(over)
    r = client.post("/api/projects", headers=H, json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_create_task_from_project_makes_draft_brief(db):
    H = _admin(db)
    pid = _mk_project(db, H)
    r = client.post(f"/api/agent-tasks/from-project/{pid}", headers=H)
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["code"] == "TSK-0001"
    assert t["status"] == "draft"
    assert t["project_id"] == pid
    # the in-house builder is the default target and it is always reachable, so a task is never
    # left without a builder just because no paid connector is configured
    assert t["agent_kind"] == "faya_local_agent"
    assert t["adapter_available"] is True
    assert t["payload"]["task_id"] == t["id"]
    assert t["builder"]["branch_label"] == "فروشگاه اینترنتی"
    assert isinstance(t["builder"]["pending_parameters"], list)
    # brief carries the real scope, deliverables and milestones
    assert "سایت فروشگاهی" in t["brief"]
    assert "فاز ۱: فروشگاه + پنل" in t["brief"]
    assert "طراحی UI" in t["brief"]
    assert "تحویل فاز ۱" in t["brief"]
    assert t["payload"]["price"] == 80000000


def test_brief_includes_proposal_content(db):
    from tests.conftest import make_opportunity
    from app.db.models import Source, Proposal
    src = db.scalar(select(Source).where(Source.key == "test_adapter"))
    opp = make_opportunity(db, src, title="اپلیکیشن سفارش")
    db.add(Proposal(opportunity_id=opp.id, style="concise",
                    content="تعهد: سه ماژول + پنل ادمین", status="approved"))
    db.commit()
    H = _admin(db)
    pid = client.post("/api/projects/from-opportunity", headers=H,
                      json={"opportunity_id": opp.id}).json()["id"]
    t = client.post(f"/api/agent-tasks/from-project/{pid}", headers=H).json()
    assert "تعهد: سه ماژول + پنل ادمین" in t["brief"]


def test_approve_requires_dispatch_perm(db):
    H = _admin(db)
    pid = _mk_project(db, H)
    tid = client.post(f"/api/agent-tasks/from-project/{pid}", headers=H).json()["id"]
    emp = _mk_user(db, "empA", "employee")
    ro = _mk_user(db, "roA", "readonly")
    assert client.post(f"/api/agent-tasks/{tid}/approve", headers=emp).status_code == 403
    assert client.post(f"/api/agent-tasks/{tid}/approve", headers=ro).status_code == 403
    mgr = _mk_user(db, "mgrA", "sales_manager")
    r = client.post(f"/api/agent-tasks/{tid}/approve", headers=mgr)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "ready"
    assert r.json()["approved_by"]["name"]


def test_only_draft_is_approvable(db):
    H = _admin(db)
    pid = _mk_project(db, H)
    tid = client.post(f"/api/agent-tasks/from-project/{pid}", headers=H).json()["id"]
    client.post(f"/api/agent-tasks/{tid}/approve", headers=H)
    # already ready -> cannot approve again
    assert client.post(f"/api/agent-tasks/{tid}/approve", headers=H).status_code == 409


def test_dispatch_refused_without_adapter(db):
    H = _admin(db)
    _external_builder(H)
    pid = _mk_project(db, H)
    tid = client.post(f"/api/agent-tasks/from-project/{pid}", headers=H).json()["id"]
    assert client.get(f"/api/agent-tasks/{tid}", headers=H).json()["agent_kind"] == "mcp_coding_agent"
    # not ready yet
    assert client.post(f"/api/agent-tasks/{tid}/dispatch", headers=H).status_code == 409
    client.post(f"/api/agent-tasks/{tid}/approve", headers=H)
    r = client.post(f"/api/agent-tasks/{tid}/dispatch", headers=H)
    assert r.status_code == 501, r.text
    # status stays ready — nothing was falsely marked dispatched
    assert client.get(f"/api/agent-tasks/{tid}", headers=H).json()["status"] == "ready"


def test_dispatch_with_registered_adapter(db):
    from app.services import agent_dispatch as ad
    H = _admin(db)
    _external_builder(H)
    pid = _mk_project(db, H)
    tid = client.post(f"/api/agent-tasks/from-project/{pid}", headers=H).json()["id"]
    client.post(f"/api/agent-tasks/{tid}/approve", headers=H)
    calls = []

    def fake_adapter(payload):
        calls.append(payload)
        return {"ref": "MR-42"}

    ad.register_adapter("mcp_coding_agent", fake_adapter)
    try:
        r = client.post(f"/api/agent-tasks/{tid}/dispatch", headers=H)
        assert r.status_code == 200, r.text
        t = r.json()
        assert t["status"] == "dispatched"
        assert t["result_ref"] == "MR-42"
        assert t["dispatched_at"]
    finally:
        ad._ADAPTERS.pop("mcp_coding_agent", None)
    assert calls and calls[0]["project_id"] == pid


def test_adapter_failure_marks_failed(db):
    from app.services import agent_dispatch as ad
    H = _admin(db)
    _external_builder(H)
    pid = _mk_project(db, H)
    tid = client.post(f"/api/agent-tasks/from-project/{pid}", headers=H).json()["id"]
    client.post(f"/api/agent-tasks/{tid}/approve", headers=H)

    def boom(payload):
        raise RuntimeError("agent offline")

    ad.register_adapter("mcp_coding_agent", boom)
    try:
        assert client.post(f"/api/agent-tasks/{tid}/dispatch", headers=H).status_code == 502
    finally:
        ad._ADAPTERS.pop("mcp_coding_agent", None)
    t = client.get(f"/api/agent-tasks/{tid}", headers=H).json()
    assert t["status"] == "failed"
    assert "agent offline" in t["error"]


def test_cancel_draft(db):
    H = _admin(db)
    pid = _mk_project(db, H)
    tid = client.post(f"/api/agent-tasks/from-project/{pid}", headers=H).json()["id"]
    r = client.post(f"/api/agent-tasks/{tid}/cancel", headers=H)
    assert r.status_code == 200 and r.json()["status"] == "cancelled"


def test_list_filter_by_project(db):
    H = _admin(db)
    p1 = _mk_project(db, H, title="پروژه یک")
    p2 = _mk_project(db, H, title="پروژه دو")
    client.post(f"/api/agent-tasks/from-project/{p1}", headers=H)
    client.post(f"/api/agent-tasks/from-project/{p2}", headers=H)
    only_p1 = client.get(f"/api/agent-tasks?project_id={p1}", headers=H).json()
    assert len(only_p1) == 1
    assert only_p1[0]["project_id"] == p1


def test_readonly_can_list_tasks(db):
    H = _admin(db)
    pid = _mk_project(db, H)
    client.post(f"/api/agent-tasks/from-project/{pid}", headers=H)
    ro = _mk_user(db, "roL", "readonly")
    assert client.get("/api/agent-tasks", headers=ro).status_code == 200


def test_task_404(db):
    H = _admin(db)
    assert client.get("/api/agent-tasks/999999", headers=H).status_code == 404
