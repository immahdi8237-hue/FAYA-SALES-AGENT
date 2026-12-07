"""Regression tests for the guarded TEST-ONLY proposal path.

Without an AI provider, real sources MUST NOT fabricate a proposal — the route returns an honest
503. Only the sanctioned test_adapter may emit a clearly-labeled test artifact, so the mechanical
cycle lead -> proposal -> approve -> submit can be exercised end-to-end without touching a real
platform or inventing an AI result.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.ai.agents.proposal_writer import generate_test_proposal
from app.ai.providers import AIError
from app.db.models import Source
from app.main import app
from tests.conftest import make_opportunity

client = TestClient(app)
ADMIN = {"username": "admin", "password": "FayaTest@123!"}


def _authed():
    r = client.post("/api/auth/login", json=ADMIN)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_generate_test_proposal_is_clearly_labeled(db, test_source):
    opp = make_opportunity(db, test_source, title="ساخت فروشگاه اینترنتی", external_ref="t-label")
    p = generate_test_proposal(db, opp)
    assert p.model == "test-template"
    assert p.status == "awaiting_approval"
    assert p.validation.get("test_only") is True
    assert p.validation.get("passed") is True
    assert "TEST ARTIFACT" in p.content
    assert "test_adapter" in p.content


def test_generate_test_proposal_refuses_real_source(db):
    real = db.scalar(select(Source).where(Source.key == "karlancer"))
    assert real is not None, "expected karlancer to be seeded"
    opp = make_opportunity(db, real, title="پروژه واقعی کارلنسر", external_ref="r-guard")
    with pytest.raises(AIError):
        generate_test_proposal(db, opp)


def test_route_test_adapter_yields_test_template_without_ai(db, test_source):
    headers = _authed()
    opp = make_opportunity(db, test_source, title="ساخت ایجنت هوش مصنوعی", external_ref="t-route")
    r = client.post(f"/api/opportunities/{opp.id}/generate-proposal", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["model"] == "test-template"
    assert body["status"] == "awaiting_approval"
    assert body["validation_passed"] is True


def test_route_real_source_uses_local_engine_without_ai(db):
    """With the local rules engine as the default, a real source gets a transparent,
    honestly-labeled local-rules proposal (never an AI-fabricated one) that awaits human approval."""
    headers = _authed()
    real = db.scalar(select(Source).where(Source.key == "karlancer"))
    opp = make_opportunity(db, real, title="پروژه واقعی کارلنسر", external_ref="r-route")
    r = client.post(f"/api/opportunities/{opp.id}/generate-proposal", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    # honest labeling: local engine, not pretending to be an AI model
    assert body["model"].startswith("local-rules")
    assert body["model"] != "test-template"
    assert body["status"] == "awaiting_approval"
    from app.db.models import Proposal
    p = db.scalar(select(Proposal).where(Proposal.opportunity_id == opp.id))
    assert p is not None
    assert p.validation.get("test_only") is not True
