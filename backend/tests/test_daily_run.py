"""Daily-run orchestrator: single-flight lock and end-to-end workflow on the TEST-ONLY adapter."""
from __future__ import annotations

from sqlalchemy import select

from app.db.models import BackgroundJob, ExecutionReport, LeadScore, Opportunity, Source
from app.services.daily_run import DAILY_LOCK_KEY, _acquire_lock, _release_lock, execute_daily_run
from tests.conftest import arun


def test_lock_single_flight(db):
    job1 = _acquire_lock(db, "daily_run", DAILY_LOCK_KEY, {"run_kind": "manual"})
    assert job1 is not None
    # a concurrent run must NOT acquire the same lock
    job2 = _acquire_lock(db, "daily_run", DAILY_LOCK_KEY, {"run_kind": "manual"})
    assert job2 is None


def test_lock_release_allows_next(db):
    job = _acquire_lock(db, "daily_run", DAILY_LOCK_KEY, {})
    assert job is not None
    _release_lock(db, job, "success", result={"ok": True})
    # lock_key freed -> a new run can acquire it
    job2 = _acquire_lock(db, "daily_run", DAILY_LOCK_KEY, {})
    assert job2 is not None
    _release_lock(db, job2, "success")


def test_execute_daily_run_end_to_end(db, test_source):
    result = arun(execute_daily_run(run_kind="manual", triggered_by="pytest"))
    assert result["started"] is True
    assert result["report_id"]

    report = db.get(ExecutionReport, result["report_id"])
    assert report is not None
    assert report.status in ("success", "partial")  # partial: AI unconfigured errors are recorded
    stats = report.stats or {}
    assert stats.get("opportunities_collected", 0) >= 1

    opps = db.scalars(select(Opportunity)).all()
    assert len(opps) >= 1
    # scoring happened via heuristic fallback (never fabricated AI output)
    scores = db.scalars(select(LeadScore)).all()
    assert len(scores) >= 1
    assert all(s.scored_by in ("heuristic", "ai") for s in scores)


def test_second_daily_run_dedups(db, test_source):
    first = arun(execute_daily_run(run_kind="manual", triggered_by="pytest"))
    before = db.scalars(select(Opportunity)).all()
    second = arun(execute_daily_run(run_kind="manual", triggered_by="pytest"))
    after = db.scalars(select(Opportunity)).all()
    # no new opportunities created on the second run (all detected as duplicates)
    assert len(after) == len(before)
    report2 = db.get(ExecutionReport, second["report_id"])
    assert (report2.stats or {}).get("opportunities_collected", 0) == 0


def test_daily_run_with_no_enabled_sources_records_error(db):
    # disable every source
    for s in db.scalars(select(Source)).all():
        s.is_enabled = False
    db.commit()
    result = arun(execute_daily_run(run_kind="manual", triggered_by="pytest"))
    report = db.get(ExecutionReport, result["report_id"])
    assert report is not None
    # the report must honestly note that nothing was configured, and recommend action
    assert report.recommendations_fa
