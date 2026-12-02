"""Approval-mode gates, compliance fail-safes, and idempotent submission (spec §13, addendum §2/§6).

These are the safety-critical tests: automation must NEVER submit unless every deterministic gate
passes, must never report success without platform confirmation, and must be idempotent.
"""
from __future__ import annotations

from app.db.models import AutomationPolicy, Proposal, Submission
from app.services.automation import resolve_policy
from app.services.submission import can_auto_submit, idempotency_key, submit_proposal
from tests.conftest import arun, make_opportunity


def _policy(mode="B_conditional_auto", auto=True, min_score=85, per_day=5):
    return AutomationPolicy(approval_mode=mode, auto_submit_enabled=auto,
                            min_score_auto_submit=min_score, max_auto_submits_per_day=per_day)


def _proposal(db, opp, status="approved", passed=True):
    p = Proposal(opportunity_id=opp.id, status=status, content="پیشنهاد نمونه" * 20,
                 validation={"passed": passed})
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


def _verify_submit(source, db):
    source.verified_capabilities = {"submit_proposal": {"tested_at": "2026-01-01T00:00:00"}}
    db.commit()


# ------------------------------------------------------------------ can_auto_submit gates
def test_mode_a_manual_never_auto_submits(db, test_source):
    opp = make_opportunity(db, test_source, score=99)
    _verify_submit(test_source, db)
    p = _proposal(db, opp)
    ok, reason = can_auto_submit(db, opp, p, _policy(mode="A_manual"))
    assert ok is False
    assert "دستی" in reason


def test_auto_submit_disabled_blocks(db, test_source):
    opp = make_opportunity(db, test_source, score=99)
    _verify_submit(test_source, db)
    p = _proposal(db, opp)
    ok, reason = can_auto_submit(db, opp, p, _policy(auto=False))
    assert ok is False


def test_unverified_submit_capability_blocks(db, test_source):
    """Compliance: a source whose submit capability was never verified by an approved test
    must never auto-submit, even with a perfect score."""
    opp = make_opportunity(db, test_source, score=99)
    p = _proposal(db, opp)
    ok, reason = can_auto_submit(db, opp, p, _policy())
    assert ok is False
    assert "تأیید" in reason


def test_disabled_source_blocks(db, test_source):
    test_source.is_enabled = False
    db.commit()
    opp = make_opportunity(db, test_source, score=99)
    _verify_submit(test_source, db)
    p = _proposal(db, opp)
    ok, reason = can_auto_submit(db, opp, p, _policy())
    assert ok is False


def test_score_below_threshold_blocks(db, test_source):
    opp = make_opportunity(db, test_source, score=50)
    _verify_submit(test_source, db)
    p = _proposal(db, opp)
    ok, reason = can_auto_submit(db, opp, p, _policy(min_score=85))
    assert ok is False


def test_failed_validation_blocks(db, test_source):
    opp = make_opportunity(db, test_source, score=99)
    _verify_submit(test_source, db)
    p = _proposal(db, opp, passed=False)
    ok, reason = can_auto_submit(db, opp, p, _policy())
    assert ok is False


def test_all_conditions_met_allows(db, test_source):
    opp = make_opportunity(db, test_source, score=90)
    _verify_submit(test_source, db)
    p = _proposal(db, opp)
    ok, reason = can_auto_submit(db, opp, p, _policy(min_score=85))
    assert ok is True


def test_existing_confirmed_submission_blocks_resubmit(db, test_source):
    opp = make_opportunity(db, test_source, score=90, external_ref="dup-1")
    _verify_submit(test_source, db)
    p = _proposal(db, opp)
    db.add(Submission(proposal_id=p.id, opportunity_id=opp.id, source_id=test_source.id,
                      idempotency_key=idempotency_key(opp, test_source), status="confirmed"))
    db.commit()
    ok, reason = can_auto_submit(db, opp, p, _policy(min_score=85))
    assert ok is False


# ------------------------------------------------------------------ policy resolution
def test_resolve_policy_defaults_to_manual(db):
    # seeded global policy is Mode A manual
    policy = resolve_policy(db, None)
    assert policy.approval_mode == "A_manual"


def test_resolve_policy_source_overrides_global(db, test_source):
    db.add(AutomationPolicy(scope="source", scope_ref=test_source.key,
                            approval_mode="B_conditional_auto", is_active=True))
    db.commit()
    policy = resolve_policy(db, test_source)
    assert policy.approval_mode == "B_conditional_auto"


def test_resolve_policy_service_category_highest_precedence(db, test_source):
    db.add(AutomationPolicy(scope="source", scope_ref=test_source.key,
                            approval_mode="B_conditional_auto", is_active=True))
    db.add(AutomationPolicy(scope="service_category", scope_ref="ai",
                            approval_mode="C_autonomous", is_active=True))
    db.commit()
    policy = resolve_policy(db, test_source, service_category="ai")
    assert policy.approval_mode == "C_autonomous"


# ------------------------------------------------------------------ submit_proposal behaviour
def test_idempotency_key_format(db, test_source):
    opp = make_opportunity(db, test_source, external_ref="abc123")
    assert idempotency_key(opp, test_source) == f"{test_source.key}:abc123"


def test_unapproved_proposal_is_skipped_not_submitted(db, test_source):
    opp = make_opportunity(db, test_source, external_ref="s1")
    p = _proposal(db, opp, status="draft")
    sub = arun(submit_proposal(db, p, None, mode="manual"))
    assert sub.status == "skipped"
    db.refresh(opp)
    assert opp.stage != "proposal_submitted"


def test_approved_proposal_confirmed_only_with_platform_ack(db, test_source):
    opp = make_opportunity(db, test_source, external_ref="s2")
    p = _proposal(db, opp, status="approved")
    sub = arun(submit_proposal(db, p, None, mode="manual"))
    # test_adapter returns confirmed_by_platform=True (clearly TEST-ONLY)
    assert sub.status == "confirmed"
    assert sub.external_ref  # platform-provided reference recorded
    db.refresh(opp)
    db.refresh(p)
    assert opp.stage == "proposal_submitted"
    assert p.status == "submitted"


def test_submission_is_idempotent(db, test_source):
    opp = make_opportunity(db, test_source, external_ref="s3")
    p = _proposal(db, opp, status="approved")
    first = arun(submit_proposal(db, p, None, mode="manual"))
    second = arun(submit_proposal(db, p, None, mode="manual"))
    assert first.status == "confirmed"
    assert second.id == first.id  # no duplicate submission created
    count = db.query(Submission).filter_by(opportunity_id=opp.id, status="confirmed").count()
    assert count == 1
