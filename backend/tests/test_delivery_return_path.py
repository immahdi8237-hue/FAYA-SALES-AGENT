"""Delivery return path: task lifecycle (start -> submit -> review -> accept/rework) and client hand-off."""
from __future__ import annotations

from fastapi.testclient import TestClient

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


def _ready_task(db, H, title="پروژه نمونه"):
    """Project -> brief task -> approved (ready)."""
    pid = client.post("/api/projects", headers=H,
                      json={"title": title, "summary": "اسکوپ", "price": 10000000}).json()["id"]
    tid = client.post(f"/api/agent-tasks/from-project/{pid}", headers=H).json()["id"]
    client.post(f"/api/agent-tasks/{tid}/approve", headers=H)
    return pid, tid


def test_start_from_ready_and_log_progress(db):
    H = _admin(db)
    _, tid = _ready_task(db, H)
    r = client.post(f"/api/agent-tasks/{tid}/start", headers=H, json={"note": "شروع فاز ۱"})
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["status"] == "in_progress"
    assert t["progress_log"][-1]["note"] == "شروع فاز ۱"


def test_start_rejects_draft(db):
    H = _admin(db)
    pid = client.post("/api/projects", headers=H, json={"title": "P"}).json()["id"]
    tid = client.post(f"/api/agent-tasks/from-project/{pid}", headers=H).json()["id"]
    assert client.post(f"/api/agent-tasks/{tid}/start", headers=H, json={}).status_code == 409


def test_submit_requires_outputs_then_moves_to_review(db):
    H = _admin(db)
    _, tid = _ready_task(db, H)
    client.post(f"/api/agent-tasks/{tid}/start", headers=H, json={})
    assert client.post(f"/api/agent-tasks/{tid}/submit", headers=H,
                       json={"result_summary": "انجام شد", "outputs": []}).status_code == 422
    r = client.post(f"/api/agent-tasks/{tid}/submit", headers=H, json={
        "result_summary": "فاز ۱ آماده است",
        "outputs": [{"title": "ریپو کد", "url": "https://example.com/repo", "note": "برنچ main"}],
    })
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["status"] == "review"
    assert t["result_summary"] == "فاز ۱ آماده است"
    assert t["outputs"][0]["url"] == "https://example.com/repo"


def test_accept_is_a_human_gate(db):
    H = _admin(db)
    _, tid = _ready_task(db, H)
    client.post(f"/api/agent-tasks/{tid}/start", headers=H, json={})
    client.post(f"/api/agent-tasks/{tid}/submit", headers=H,
                json={"outputs": [{"title": "خروجی"}]})
    emp = _mk_user(db, "empR", "employee")
    assert client.post(f"/api/agent-tasks/{tid}/accept", headers=emp, json={}).status_code == 403
    r = client.post(f"/api/agent-tasks/{tid}/accept", headers=H, json={"note": "تأیید شد"})
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["status"] == "completed"
    assert t["completed_at"]


def test_rework_needs_reason_and_returns_to_progress(db):
    H = _admin(db)
    _, tid = _ready_task(db, H)
    client.post(f"/api/agent-tasks/{tid}/start", headers=H, json={})
    client.post(f"/api/agent-tasks/{tid}/submit", headers=H, json={"outputs": [{"title": "خروجی"}]})
    assert client.post(f"/api/agent-tasks/{tid}/rework", headers=H, json={"reason": ""}).status_code == 422
    r = client.post(f"/api/agent-tasks/{tid}/rework", headers=H, json={"reason": "تست‌ها سبز نیستند"})
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["status"] == "in_progress"
    assert "تست‌ها سبز نیستند" in t["progress_log"][-1]["note"]


def test_deliver_requires_review_stage(db):
    H = _admin(db)
    pid, _ = _ready_task(db, H)
    r = client.post(f"/api/projects/{pid}/deliver", headers=H, json={"message": "تحویل شد"})
    assert r.status_code == 409  # still at intake


def test_deliver_completes_project_with_finished_task(db):
    H = _admin(db)
    pid, tid = _ready_task(db, H, title="داشبورد مدیریتی")
    client.post(f"/api/agent-tasks/{tid}/start", headers=H, json={})
    client.post(f"/api/agent-tasks/{tid}/submit", headers=H,
                json={"outputs": [{"title": "لینک تحویل", "url": "https://example.com/deliverable"}]})
    client.post(f"/api/agent-tasks/{tid}/accept", headers=H, json={})
    # walk the project to the review stage
    for _ in range(3):
        client.post(f"/api/projects/{pid}/advance", headers=H, json={})
    detail = client.get(f"/api/projects/{pid}", headers=H).json()
    assert detail["status"] == "in_review"
    assert detail["completed_task_count"] == 1

    r = client.post(f"/api/projects/{pid}/deliver", headers=H,
                    json={"message": "نسخه ۱ تحویل شد", "agent_task_id": tid})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "delivered"
    assert body["delivered_at"]
    assert body["delivery_task_id"] == tid
    assert body["delivery_note"] == "نسخه ۱ تحویل شد"
    # cannot deliver twice
    assert client.post(f"/api/projects/{pid}/deliver", headers=H, json={}).status_code == 409


def test_deliver_refuses_unreviewed_task(db):
    H = _admin(db)
    pid, tid = _ready_task(db, H)
    for _ in range(3):
        client.post(f"/api/projects/{pid}/advance", headers=H, json={})
    r = client.post(f"/api/projects/{pid}/deliver", headers=H, json={"agent_task_id": tid})
    assert r.status_code == 409  # task still ready, not completed
