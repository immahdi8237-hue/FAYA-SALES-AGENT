"""The in-house builder agent: branch knowledge, honest parameters, validated artifacts.

These tests are the permanent version of the eval loop: one sample brief per service branch must be
classified correctly, produce every file the plan promised, and contain no mechanical defect. The rest
covers the honesty rules — a value the client never gave stays a marked placeholder and a pending
question — and the API path plan → build → review, including the artifact download guard.
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.db.models import AgentTask, AppSetting, AuditLog
from app.faya_agent import engine as fb
from app.faya_agent.blueprints import build_files
from app.faya_agent.catalog import BRANCHES
from app.faya_agent.requirements import classify, extract, params_for_docs
from app.faya_agent.validator import check_file, validate
from app.main import app

client = TestClient(app)

ADMIN = {"username": "admin", "password": "FayaTest@123!"}

# The file type each branch must produce — proves the branch really switches the stack, not just the text.
SIGNATURE = {
    "teaser": (".html", ".srt"),
    "wordpress": (".php",),
    "custom_site": (".py", ".sql"),
    "ecommerce": (".py", ".sql"),
    "crm": (".py", ".sql"),
    "erp": (".py", ".sql"),
    "mobile_app": (".dart",),
    "automation": (".py", ".yml"),
    "custom_app": (".py", ".sql"),
}

SAMPLES = {
    "teaser": ("تیزر تبلیغاتی فروشگاه لوکس", "برند: آریا استودیو\nتیزر ۱۵ ثانیه برای اینستاگرام، مخاطب: صاحبان کسب‌وکار کوچک"),
    "wordpress": ("طراحی سایت وردپرسی شرکت", "برند: پارس انرژی\nصفحات: خانه، خدمات، پروژه‌ها، وبلاگ، تماس با ما"),
    "custom_site": ("وب‌سایت اختصاصی بیمارستان", "برند: سلامت نو\nصفحات: خانه، پزشکان، نوبت‌دهی، مقالات\nپنل مدیریت لازم است"),
    "ecommerce": ("فروشگاه اینترنتی قطعات", "برند: تکنیک بازار\nدسته‌ها: کارت گرافیک، پردازنده، حافظه\nبودجه: ۴۵۰ میلیون تومان"),
    "crm": ("سامانه CRM تیم فروش", "برند: رهنما\nقیف: سرنخ، تماس اول، جلسه، پیشنهاد، عقد\nنقش‌ها: مدیر، کارشناس"),
    "erp": ("ERP کارخانه بسته‌بندی", "برند: صنایع مبنا\nماژول‌ها: انبار، تولید، مالی، خرید\nساختار واحدها: دو خط تولید"),
    "mobile_app": ("اپلیکیشن اندروید باشگاه", "برند: پرسپولیس فیت\nصفحات: خانه، رزرو، کلاس‌ها، پروفایل\nپلتفرم: اندروید"),
    "automation": ("ربات تلگرام پشتیبانی", "برند: حامی سرویس\nسناریو: خوش‌آمد، ثبت تیکت، گزارش وضعیت\nارجاع: شکایت، قیمت"),
    "custom_app": ("سامانه مدیریت کتابخانه", "برند: کتابخانه مرکزی\nماژول‌ها: کتاب‌ها، اعضا، امانت\nنقش‌ها: مسئول، عضو"),
}


def _admin(db):
    r = client.post("/api/auth/login", json=ADMIN)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _task(branch: str, title: str, brief: str) -> AgentTask:
    """An unsaved task standing in for a real one, so generation is tested without the API."""
    return AgentTask(id=1, code=f"EVAL-{branch.upper()}", title=title, brief=brief, status="ready",
                     agent_kind=fb.AGENT_KIND,
                     payload={"title": title, "summary": brief, "customer_name": "",
                              "deliverables": [], "milestones": []})


@pytest.fixture
def builder_dir(tmp_path, monkeypatch):
    """Keep generated projects out of the repository working tree."""
    monkeypatch.setattr(settings, "deliverables_dir", str(tmp_path / "deliverables"))
    return tmp_path / "deliverables"


# --------------------------------------------------------------------------- knowledge: branches
def test_every_service_branch_is_declared():
    assert len(BRANCHES) == 9
    for key, branch in BRANCHES.items():
        assert branch.label_fa and branch.builder and branch.triggers
        assert branch.artifacts, f"{key} promises no files"
        assert branch.gates, f"{key} has no human review gate"
        assert {p.key for p in branch.params} >= {"brand_name", "project_name", "contact_channel"}


def test_builder_mode_defaults_to_local_and_is_seeded(db):
    def row():
        return db.scalar(select(AppSetting).where(AppSetting.key == "builder_engine"))

    assert fb.builder_mode(db) == "local"
    assert row().value == "local", "seed must declare the default builder, not leave it implicit"

    row().value = "external"
    db.commit()
    assert fb.builder_mode(db) == "external"

    row().value = "paid-model"  # a nonsense stored value must not silently pick a builder
    db.commit()
    assert fb.builder_mode(db) == "local"


@pytest.mark.parametrize("expected,title,brief", [(k, v[0], v[1]) for k, v in SAMPLES.items()])
def test_classification_picks_the_right_branch(expected, title, brief):
    branch, scores = classify(f"{title}\n{brief}")
    assert branch == expected, scores


def test_service_names_from_the_sales_catalog_steer_classification():
    branch, _ = classify("همکاری در زمینه بازاریابی", services=["سیستم ERP"])
    assert branch == "erp"


def test_marketing_wording_beats_generic_web_wording():
    branch, _ = classify("ساخت تیزر تبلیغاتی برای سایت جدید ما")
    assert branch == "teaser"


# --------------------------------------------------------------------------- honesty of parameters
def test_missing_business_facts_stay_pending_instead_of_invented():
    ctx = extract("ecommerce", task_code="EVAL-ECOM", project_title="فروشگاه قطعات",
                  brief="برند: تکنیک بازار", payload={})
    assert ctx.params.get("brand_name") == "تکنیک بازار"
    # a payment gateway was never named, so it cannot be chosen for the client
    assert "payment_gateway" not in ctx.params
    pending = {p["key"] for p in ctx.pending}
    assert {"payment_gateway", "shipping"} <= pending
    assert ctx.value("payment_gateway").startswith("⟪مقدار لازم:")
    rows = {r["key"]: r for r in params_for_docs(ctx)}
    assert rows["payment_gateway"]["pending"] is True and rows["payment_gateway"]["question_fa"]
    assert rows["brand_name"]["pending"] is False


def test_technical_defaults_are_labelled_as_defaults():
    ctx = extract("teaser", task_code="EVAL-TEAS", project_title="تیزر معرفی برند",
                  brief="برند: آریا", payload={})
    sources = ctx.sources
    assert ctx.params["duration_seconds"] == "20"
    assert sources["duration_seconds"] == "پیش‌فرض فنی"


def test_contact_and_colour_are_read_from_the_brief():
    ctx = extract("custom_site", task_code="EVAL-CS", project_title="سایت کلینیک",
                  brief="برند: سلامت نو\nتماس: info@nooclub.ir, 09123456789\nرنگ: #1b8a7a\nصفحات: خانه، پزشکان، نوبت‌دهی",
                  payload={})
    assert ctx.params["contact_email"] == "info@nooclub.ir"
    assert "09123456789" in ctx.params["contact_phone"]
    assert ctx.params["primary_color"] == "#1b8a7a"
    assert "پزشکان" in ctx.params["pages"]


# --------------------------------------------------------------------------- validator
def test_validator_reports_real_defects():
    assert check_file("app/main.py", "def broken(:\n  pass")["status"] == "issue"
    assert check_file("data.json", "{not json}")["status"] == "issue"
    assert check_file("index.html", "<html><body>سلام")["status"] == "issue"  # no doctype, no rtl, unclosed
    assert check_file("empty.py", "")["status"] == "issue"
    assert check_file("tpl.html", '<!DOCTYPE html><html lang="fa" dir="rtl"><body><p>x</p></body></html>')["status"] == "ok"


def test_validator_executes_generated_sql():
    bad = "CREATE TABLE انبار-کالا (id INTEGER);"
    assert validate({"sql/schema.sql": bad})["counts"]["issue"] == 1
    good = "CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT);"
    assert validate({"sql/schema.sql": good})["clean"] is True


def test_marker_only_file_is_needs_input_not_issue():
    out = check_file("copy/script.md", "راوی: ⟪مقدار لازم: پیام اصلی⟫")
    assert out["status"] == "needs_input" and out["markers"] == 1 and out["issues"] == []


def test_unsafe_paths_are_rejected():
    report = validate({"../escape.txt": "x", "/abs/path.txt": "y", "ok.txt": "z"})
    unsafe = {r["path"] for r in report["files"] if "امن نیست" in " ".join(r["issues"])}
    assert unsafe == {"../escape.txt", "/abs/path.txt"}
    assert report["clean"] is False


# --------------------------------------------------------------------------- per-branch build
@pytest.mark.parametrize("expected,title,brief", [(k, v[0], v[1]) for k, v in SAMPLES.items()])
def test_branch_build_is_complete_and_defect_free(builder_dir, expected, title, brief):
    task = _task(expected, title, brief)
    out = fb.build(task)
    counts = out["report"]["counts"]
    assert out["report"]["planned_missing"] == []
    assert counts["issue"] == 0, [f for f in out["report"]["files"] if f["issues"]]
    assert counts["total"] >= len(BRANCHES[expected].artifacts)
    # everything is written to disk under the task folder only
    written = sorted(p.relative_to(builder_dir / task.code).as_posix() for p in (builder_dir / task.code).rglob("*") if p.is_file())
    assert set(written) == {r["path"] for r in out["report"]["files"]} | {"manifest.json"}
    assert any(w.endswith(SIGNATURE[expected]) for w in written), written
    assert "manifest.json" in written
    assert "PARAMS.md" in written and "DELIVERY.md" in written
    # the manifest records what is still owed by the client
    manifest = json.loads((builder_dir / task.code / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["branch"] == expected and manifest["validation"]["clean"] is True
    assert out["summary"].count("بازبینی انسانی لازم است") == 1


def test_generated_webapp_actually_runs(builder_dir):
    """The delivered code is executed, not just linted: the app boots and its own smoke test passes."""
    import os
    import subprocess
    import sys

    task = _task("custom_site", *SAMPLES["custom_site"])
    out = fb.build(task)
    root = builder_dir / task.code
    for rel in ("app/config.py", "app/db.py", "app/api.py", "app/main.py", "seed.py"):
        compile((root / rel).read_text(encoding="utf-8"), rel, "exec")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_smoke.py"],
                          cwd=str(root), capture_output=True, text=True, env=env, timeout=300)
    assert proc.returncode == 0, proc.stdout[-1500:] + proc.stderr[-1500:]
    assert out["clean"] is True


def test_generated_erp_modules_import(builder_dir):
    """Import in a fresh interpreter: the builder's own `app` package must not shadow the platform's."""
    import os
    import subprocess
    import sys

    task = _task("erp", *SAMPLES["erp"])
    fb.build(task)
    root = builder_dir / task.code
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONPATH": str(root)}
    proc = subprocess.run([sys.executable, "-c", "import app.modules, app.approvals; "
                                                 "print(len(app.modules.MODULES) if hasattr(app.modules, 'MODULES') else 'ok')"],
                          cwd=str(root), capture_output=True, text=True, env=env, timeout=120)
    assert proc.returncode == 0, proc.stdout[-1200:] + proc.stderr[-1200:]


# --------------------------------------------------------------------------- API: plan → build → review
def _project_task(db, H, title="فروشگاه اینترنتی قطعات"):
    pid = client.post("/api/projects", headers=H, json={
        "title": title, "price": 450000000, "summary": "دسته‌ها: کارت گرافیک، پردازنده",
        "deliverables": [{"title": "سبد خرید", "note": "با درگاه"}],
        "milestones": [{"title": "نسخه اول", "due": "2026-12-30", "status": "pending"}]}).json()["id"]
    return client.post(f"/api/agent-tasks/from-project/{pid}", headers=H).json()


def test_local_task_plan_and_build_flow(db, builder_dir):
    H = _admin(db)
    t = _project_task(db, H)
    assert t["agent_kind"] == fb.AGENT_KIND
    tid = t["id"]
    client.post(f"/api/agent-tasks/{tid}/approve", headers=H)

    r = client.post(f"/api/agent-tasks/{tid}/dispatch", headers=H)
    assert r.status_code == 200, r.text
    dispatched = r.json()
    assert dispatched["status"] == "dispatched" and dispatched["result_ref"].startswith("FAYA-PLAN-")
    assert (builder_dir / dispatched["code"] / "PLAN.md").exists()
    # dispatch of a local task is an acceptance, not a claim that work left the building
    assert any("بریف پذیرفته شد" in e["note"] for e in dispatched["progress_log"])

    r = client.post(f"/api/agent-tasks/{tid}/build", headers=H)
    assert r.status_code == 200, r.text
    built = r.json()
    assert built["status"] == "review", "the builder must never deliver without a human"
    assert built["outputs"] and built["result_ref"].startswith("FAYA-BUILD-")
    assert built["builder"]["artifact_count"] >= len(built["outputs"])  # plan + manifest ride along
    assert built["builder"]["validation"]["counts"]["issue"] == 0
    assert not built["error"]
    assert db.scalar(select(AuditLog).where(AuditLog.action == "agent_task_built"))

    files = client.get(f"/api/agent-tasks/{tid}/artifacts", headers=H).json()["files"]
    assert {f["path"] for f in files} >= {"app/main.py", "static/index.html", "manifest.json", "PLAN.md"}
    assert len(files) == built["builder"]["artifact_count"]

    dl = client.get(f"/api/agent-tasks/{tid}/artifacts/download", headers=H, params={"path": "README.md"})
    assert dl.status_code == 200 and "برند" in dl.text


def test_artifact_download_refuses_traversal(db, builder_dir):
    H = _admin(db)
    tid = _project_task(db, H)["id"]
    client.post(f"/api/agent-tasks/{tid}/approve", headers=H)
    client.post(f"/api/agent-tasks/{tid}/dispatch", headers=H)
    client.post(f"/api/agent-tasks/{tid}/build", headers=H)
    for attack in ("../../etc/passwd", "/etc/passwd", "app/../../../windows/win.ini"):
        r = client.get(f"/api/agent-tasks/{tid}/artifacts/download", headers=H, params={"path": attack})
        assert r.status_code == 404, attack
    assert client.get(f"/api/agent-tasks/{tid}/artifacts/download", headers=H,
                      params={"path": "app/nope.py"}).status_code == 404


def test_build_is_refused_for_an_external_task(db, builder_dir):
    H = _admin(db)
    client.put("/api/admin/settings/engine", headers=H, json={"builder_engine": "external"})
    tid = _project_task(db, H)["id"]
    assert client.get(f"/api/agent-tasks/{tid}", headers=H).json()["agent_kind"] == "mcp_coding_agent"
    client.post(f"/api/agent-tasks/{tid}/approve", headers=H)
    assert client.post(f"/api/agent-tasks/{tid}/build", headers=H).status_code == 409


def test_build_requires_dispatch_perm_and_a_built_status(db, builder_dir):
    from app.core.security import hash_password
    from app.db.models import User
    H = _admin(db)
    tid = _project_task(db, H)["id"]
    db.add(User(username="roB", email="rb@f.local", password_hash=hash_password("Passw0rd!"),
                role="readonly", signup_status="approved"))
    db.commit()
    tok = client.post("/api/auth/login", json={"username": "roB", "password": "Passw0rd!"}).json()["access_token"]
    U = {"Authorization": f"Bearer {tok}"}
    assert client.get(f"/api/agent-tasks/{tid}/artifacts", headers=U).status_code == 200  # reading is fine
    assert client.post(f"/api/agent-tasks/{tid}/build", headers=U).status_code == 403
    assert client.post(f"/api/agent-tasks/{tid}/build", headers=H).status_code == 409  # still a draft


def test_pending_parameters_are_reported_to_the_reviewer(db, builder_dir):
    H = _admin(db)
    t = _project_task(db, H)
    client.post(f"/api/agent-tasks/{t['id']}/approve", headers=H)
    client.post(f"/api/agent-tasks/{t['id']}/dispatch", headers=H)
    built = client.post(f"/api/agent-tasks/{t['id']}/build", headers=H).json()
    pending = built["builder"]["pending_parameters"]
    assert pending and all(p["question_fa"] for p in pending)
    assert "درگاه" in " ".join(p["question_fa"] for p in pending)
    # the placeholders are in the files themselves, so nobody ships a blank by accident
    script = (builder_dir / t["code"] / "PARAMS.md").read_text(encoding="utf-8")
    assert "⟪" in script or "منتظر" in script


def test_admin_engine_toggle_is_validated_and_audited(db):
    H = _admin(db)
    assert client.get("/api/admin/settings", headers=H).json()["engine"]["builder_engine"] == "local"
    assert client.put("/api/admin/settings/engine", headers=H, json={"builder_engine": "cloud"}).status_code == 400
    assert client.put("/api/admin/settings/engine", headers=H, json={}).status_code == 422
    r = client.put("/api/admin/settings/engine", headers=H, json={"ai_engine": "local", "builder_engine": "auto"})
    assert r.status_code == 200 and r.json()["engine"] == {"ai_engine": "local", "builder_engine": "auto"}
    assert db.scalar(select(AuditLog).where(AuditLog.action == "engine_updated"))


def test_review_acceptance_is_still_a_human_gate(db, builder_dir):
    H = _admin(db)
    tid = _project_task(db, H)["id"]
    client.post(f"/api/agent-tasks/{tid}/approve", headers=H)
    client.post(f"/api/agent-tasks/{tid}/dispatch", headers=H)
    client.post(f"/api/agent-tasks/{tid}/build", headers=H)
    assert client.post(f"/api/agent-tasks/{tid}/accept", headers=H, json={"note": ""}).status_code == 200
    assert client.get(f"/api/agent-tasks/{tid}", headers=H).json()["status"] == "completed"
