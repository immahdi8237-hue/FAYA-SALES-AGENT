"""CRM pipeline stage transitions, lost-reason handling, and activity audit trail (spec §14)."""
from __future__ import annotations

import pytest

from app.db.models import ActivityLog
from app.services import pipeline as pl
from tests.conftest import make_opportunity


def test_seed_creates_twelve_stages(db):
    stages = pl.valid_stages(db)
    assert len(stages) >= 12
    keys = {s.key for s in stages}
    assert "newly_discovered" in keys and "won" in keys and "lost" in keys


def test_move_stage_valid_updates_and_logs(db, test_source, admin_user):
    opp = make_opportunity(db, test_source, stage="newly_discovered")
    pl.move_stage(db, opp, "under_analysis", admin_user, note="بررسی اولیه")
    db.refresh(opp)
    assert opp.stage == "under_analysis"
    logs = pl.activity_history(db, "opportunity", opp.id)
    assert any(l.action == "stage_changed" for l in logs)


def test_move_stage_invalid_raises(db, test_source, admin_user):
    opp = make_opportunity(db, test_source)
    with pytest.raises(ValueError):
        pl.move_stage(db, opp, "not_a_real_stage", admin_user)


def test_move_to_lost_records_reason(db, test_source, admin_user):
    opp = make_opportunity(db, test_source, stage="under_negotiation")
    pl.move_stage(db, opp, "lost", admin_user, lost_reason="بودجه کافی نبود")
    db.refresh(opp)
    assert opp.stage == "lost"
    assert opp.lost_reason == "بودجه کافی نبود"


def test_move_to_lost_defaults_reason(db, test_source, admin_user):
    opp = make_opportunity(db, test_source, stage="under_negotiation")
    pl.move_stage(db, opp, "lost", admin_user)
    db.refresh(opp)
    assert opp.lost_reason  # non-empty default


def test_move_to_won_clears_lost_reason(db, test_source, admin_user):
    opp = make_opportunity(db, test_source, stage="under_negotiation")
    opp.lost_reason = "قبلی"
    db.commit()
    pl.move_stage(db, opp, "won", admin_user)
    db.refresh(opp)
    assert opp.stage == "won"
    assert opp.lost_reason == ""


def test_merge_duplicates_archives_merged(db, test_source, admin_user):
    keep = make_opportunity(db, test_source, external_ref="k1", url="https://a.com/1",
                            title="پروژه اصلی", description="توضیح اصلی")
    other = make_opportunity(db, test_source, external_ref="o1", url="https://b.com/2",
                             title="پروژه تکراری", description="توضیح تکراری")
    pl.merge_duplicates(db, keep.id, [other.id])
    db.refresh(other)
    assert other.is_duplicate is True
    assert other.duplicate_of_id == keep.id
