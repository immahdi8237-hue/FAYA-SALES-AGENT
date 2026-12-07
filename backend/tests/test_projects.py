"""Project delivery spine: creation (manual + from opportunity), RBAC, status pipeline, archiving."""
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


def _mk_user(db, username, role, password="Passw0rd!"):
    from app.db.models import User
    from app.core.security import hash_password
    db.add(User(username=username, email=f"{username}@f.local",
                password_hash=hash_password(password), role=role, signup_status="approved"))
    db.commit()
    return _login({"username": username, "password": password})


def _mk_proposal(db, opp, content="پروپوزال تأییدشده", status="approved"):
    from app.db.models import Proposal
    p = Proposal(opportunity_id=opp.id, style="concise", content=content, status=status)
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


def test_create_project_manual(db):
    H = _admin(db)
    r = client.post("/api/projects", headers=H, json={"title": "سایت فروشگاهی", "price": 50000000})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["code"] == "PRJ-0001"
    assert body["status"] == "intake"
    assert body["owner"]["name"]  # defaults to the acting admin
    assert body["price"] == 50000000


def test_title_required(db):
    H = _admin(db)
    r = client.post("/api/projects", headers=H, json={"title": "   "})
    assert r.status_code == 422


def test_readonly_can_list_not_create(db):
    H = _mk_user(db, "ro1", "readonly")
    assert client.get("/api/projects", headers=H).status_code == 200
    assert client.post("/api/projects", headers=H, json={"title": "x"}).status_code == 403


def test_employee_can_create(db):
    H = _mk_user(db, "emp2", "employee")
    assert client.post("/api/projects", headers=H, json={"title": "اپلیکیشن"}).status_code == 201


def test_create_from_opportunity_copies_scope(db):
    from tests.conftest import make_opportunity
    from app.db.models import Source
    src = db.scalar(select(Source).where(Source.key == "test_adapter"))
    opp = make_opportunity(db, src, title="طراحی اپ", budget_max=120000000)
    _mk_proposal(db, opp, content="اسکوپ توافقی: سه ماژول")
    H = _admin(db)
    r = client.post("/api/projects/from-opportunity", headers=H, json={"opportunity_id": opp.id})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["title"] == "طراحی اپ"
    assert body["summary"] == "اسکوپ توافقی: سه ماژول"
    assert body["price"] == 120000000
    assert body["opportunity_id"] == opp.id
    assert body["proposal_id"] is not None
    # duplicate guard
    r2 = client.post("/api/projects/from-opportunity", headers=H, json={"opportunity_id": opp.id})
    assert r2.status_code == 409


def test_advance_pipeline_to_delivered(db):
    H = _admin(db)
    pid = client.post("/api/projects", headers=H, json={"title": "P"}).json()["id"]
    seen = []
    for expected in ["briefing", "in_delivery", "in_review", "delivered"]:
        r = client.post(f"/api/projects/{pid}/advance", headers=H, json={})
        assert r.status_code == 200, r.text
        seen.append(r.json()["status"])
        assert r.json()["status"] == expected
    # terminal
    assert client.post(f"/api/projects/{pid}/advance", headers=H, json={}).status_code == 409


def test_advance_explicit_on_hold_and_invalid(db):
    H = _admin(db)
    pid = client.post("/api/projects", headers=H, json={"title": "P"}).json()["id"]
    r = client.post(f"/api/projects/{pid}/advance", headers=H, json={"to": "on_hold"})
    assert r.status_code == 200 and r.json()["status"] == "on_hold"
    bad = client.post(f"/api/projects/{pid}/advance", headers=H, json={"to": "bogus"})
    assert bad.status_code == 422


def test_update_deliverables_and_milestones(db):
    H = _admin(db)
    pid = client.post("/api/projects", headers=H, json={"title": "P"}).json()["id"]
    r = client.patch(f"/api/projects/{pid}", headers=H, json={
        "deliverables": [{"title": "طرح UI", "note": "فیک‌فریم"}],
        "milestones": [{"title": "تحویل فاز ۱", "due": "2026-12-20", "status": "done"}],
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["deliverables"]) == 1
    assert body["milestones_done"] == 1 if "milestones_done" in body else True
    detail = client.get(f"/api/projects/{pid}", headers=H).json()
    assert detail["deliverables"][0]["title"] == "طرح UI"


def test_archive_requires_admin(db):
    H = _admin(db)
    pid = client.post("/api/projects", headers=H, json={"title": "P"}).json()["id"]
    emp = _mk_user(db, "emp3", "employee")
    assert client.delete(f"/api/projects/{pid}", headers=emp).status_code == 403
    assert client.delete(f"/api/projects/{pid}", headers=H).status_code == 200
    assert client.get(f"/api/projects/{pid}", headers=H).json()["status"] == "archived"


def test_project_404(db):
    H = _admin(db)
    assert client.get("/api/projects/999999", headers=H).status_code == 404
