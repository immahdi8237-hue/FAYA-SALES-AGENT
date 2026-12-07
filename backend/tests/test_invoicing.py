"""Invoicing and revenue: human-recorded payments drive derived statuses, overdue flags and rollups."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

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
    from app.core.security import hash_password
    from app.db.models import User
    db.add(User(username=username, email=f"{username}@f.local",
                password_hash=hash_password(password), role=role, signup_status="approved"))
    db.commit()
    return _login({"username": username, "password": password})


def _project(db, H, price=80000000, title="اپلیکیشن"):
    r = client.post("/api/projects", headers=H, json={"title": title, "price": price})
    assert r.status_code == 201, r.text
    return r.json()


def _invoice(db, H, price=80000000, **kw):
    p = _project(db, H, price=price)
    r = client.post("/api/invoices", headers=H, json={"project_id": p["id"], **kw})
    assert r.status_code == 201, r.text
    return p, r.json()


def test_create_invoice_defaults_to_project_price(db):
    H = _admin(db)
    p, inv = _invoice(db, H, price=80000000)
    assert inv["code"] == "INV-0001"
    assert inv["amount"] == 80000000
    assert inv["status"] == "draft"
    assert inv["project_title"] == p["title"]
    assert inv["outstanding"] == 80000000


def test_invoice_needs_a_positive_amount(db):
    H = _admin(db)
    p = _project(db, H, price=None)
    assert client.post("/api/invoices", headers=H, json={"project_id": p["id"]}).status_code == 422
    p2 = _project(db, H, price=10)
    assert client.post("/api/invoices", headers=H,
                       json={"project_id": p2["id"], "amount": 0}).status_code == 422


def test_readonly_can_list_not_create(db):
    H = _admin(db)
    p = _project(db, H)
    ro = _mk_user(db, "ro_inv", "readonly")
    assert client.get("/api/invoices", headers=ro).status_code == 200
    assert client.post("/api/invoices", headers=ro, json={"project_id": p["id"]}).status_code == 403


def test_send_transitions_and_locks(db):
    H = _admin(db)
    _, inv = _invoice(db, H)
    r = client.post(f"/api/invoices/{inv['id']}/send", headers=H)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "sent" and r.json()["issued_at"]
    assert client.post(f"/api/invoices/{inv['id']}/send", headers=H).status_code == 409


def test_payment_drives_status_to_paid(db):
    H = _admin(db)
    p, inv = _invoice(db, H, price=100000)
    client.post(f"/api/invoices/{inv['id']}/send", headers=H)
    part = client.post(f"/api/invoices/{inv['id']}/payments", headers=H,
                       json={"amount": 40000, "method": "transfer", "reference": "REF-1"})
    assert part.status_code == 201, part.text
    body = part.json()
    assert body["status"] == "partially_paid" and body["paid_amount"] == 40000
    assert body["outstanding"] == 60000 and body["paid_at"] is None
    rest = client.post(f"/api/invoices/{inv['id']}/payments", headers=H, json={"amount": 60000})
    assert rest.json()["status"] == "paid" and rest.json()["paid_at"]
    assert rest.json()["outstanding"] == 0
    detail = client.get(f"/api/invoices/{inv['id']}", headers=H).json()
    assert len(detail["payments"]) == 2
    money = client.get(f"/api/projects/{p['id']}", headers=H).json()
    assert money["invoiced_total"] == 100000 and money["paid_total"] == 100000
    assert money["outstanding_total"] == 0 and money["invoice_count"] == 1


def test_payment_without_invoice_payment_stays_unpaid(db):
    H = _admin(db)
    _, inv = _invoice(db, H)
    assert client.post(f"/api/invoices/{inv['id']}/payments", headers=H,
                       json={"amount": 0}).status_code == 422
    assert client.post("/api/invoices/999999/payments", headers=H,
                       json={"amount": 5}).status_code == 404


def test_removing_payment_recomputes(db):
    H = _admin(db)
    _, inv = _invoice(db, H, price=50000)
    client.post(f"/api/invoices/{inv['id']}/send", headers=H)
    r = client.post(f"/api/invoices/{inv['id']}/payments", headers=H, json={"amount": 50000})
    assert r.json()["status"] == "paid"
    pay_id = client.get(f"/api/invoices/{inv['id']}", headers=H).json()["payments"][0]["id"]
    after = client.delete(f"/api/invoices/{inv['id']}/payments/{pay_id}", headers=H)
    assert after.status_code == 200, after.text
    assert after.json()["status"] == "sent" and after.json()["paid_amount"] == 0


def test_overdue_is_derived_from_due_date(db):
    H = _admin(db)
    past = (datetime.now(timezone.utc) - timedelta(days=3)).date().isoformat()
    future = (datetime.now(timezone.utc) + timedelta(days=30)).date().isoformat()
    _, late = _invoice(db, H, due=past)
    _, ok = _invoice(db, H, due=future)
    client.post(f"/api/invoices/{late['id']}/send", headers=H)
    client.post(f"/api/invoices/{ok['id']}/send", headers=H)
    assert late["is_overdue"] is False  # draft: not yet issued
    l2 = client.get(f"/api/invoices/{late['id']}", headers=H).json()
    o2 = client.get(f"/api/invoices/{ok['id']}", headers=H).json()
    assert l2["is_overdue"] is True and o2["is_overdue"] is False
    only = client.get("/api/invoices?overdue=true", headers=H).json()
    assert [i["id"] for i in only] == [late["id"]]
    assert client.get("/api/invoices/summary", headers=H).json()["overdue_count"] == 1


def test_cancel_requires_admin_and_unpaid(db):
    H = _admin(db)
    _, inv = _invoice(db, H, price=70000)
    emp = _mk_user(db, "emp_inv", "employee")
    assert client.post(f"/api/invoices/{inv['id']}/cancel", headers=emp).status_code == 403
    client.post(f"/api/invoices/{inv['id']}/send", headers=H)
    client.post(f"/api/invoices/{inv['id']}/payments", headers=H, json={"amount": 10000})
    assert client.post(f"/api/invoices/{inv['id']}/cancel", headers=H).status_code == 409
    _, other = _invoice(db, H, price=20000)
    r = client.post(f"/api/invoices/{other['id']}/cancel", headers=H)
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert client.post(f"/api/invoices/{other['id']}/cancel", headers=H).status_code == 409


def test_summary_excludes_cancelled(db):
    H = _admin(db)
    _, a = _invoice(db, H, price=100000)
    _, b = _invoice(db, H, price=30000)
    client.post(f"/api/invoices/{a['id']}/send", headers=H)
    client.post(f"/api/invoices/{a['id']}/payments", headers=H, json={"amount": 25000})
    client.post(f"/api/invoices/{b['id']}/cancel", headers=H)
    s = client.get("/api/invoices/summary", headers=H).json()
    assert s["invoiced_total"] == 100000
    assert s["paid_total"] == 25000
    assert s["outstanding_total"] == 75000
    assert s["invoice_count"] == 2 and s["open_count"] == 1
    assert s["by_status"] == {"partially_paid": 1, "cancelled": 1}
    assert s["paid_by_month"] and s["paid_by_month"][-1]["amount"] == 25000


def test_paid_invoice_is_locked(db):
    H = _admin(db)
    _, inv = _invoice(db, H, price=10000)
    client.post(f"/api/invoices/{inv['id']}/send", headers=H)
    client.post(f"/api/invoices/{inv['id']}/payments", headers=H, json={"amount": 10000})
    assert client.patch(f"/api/invoices/{inv['id']}", headers=H,
                        json={"amount": 999}).status_code == 409
    assert client.post(f"/api/invoices/{inv['id']}/payments", headers=H,
                       json={"amount": 1}).status_code == 201  # extra receipt still allowed


def test_update_and_filters(db):
    H = _admin(db)
    p, inv = _invoice(db, H, price=1000)
    r = client.patch(f"/api/invoices/{inv['id']}", headers=H,
                     json={"amount": 2500, "title": "فاز ۱", "note": "۱۰٪ تخفیف"})
    assert r.status_code == 200, r.text
    assert r.json()["amount"] == 2500 and r.json()["title"] == "فاز ۱"
    assert client.get(f"/api/invoices?project_id={p['id']}", headers=H).json()[0]["id"] == inv["id"]
    assert client.get("/api/invoices?project_id=999999", headers=H).json() == []
    assert client.get("/api/invoices?status=sent", headers=H).json() == []
    assert client.get("/api/invoices/999999", headers=H).status_code == 404


def test_payment_on_draft_auto_issues(db):
    H = _admin(db)
    _, inv = _invoice(db, H, price=4000)
    r = client.post(f"/api/invoices/{inv['id']}/payments", headers=H, json={"amount": 4000})
    body = r.json()
    assert body["status"] == "paid" and body["issued_at"]
