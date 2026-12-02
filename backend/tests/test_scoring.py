"""Lead scoring (spec §11): weighted total, classification, heuristic fallback, and the mandatory
rule that a missing budget is treated neutrally (never penalized)."""
from __future__ import annotations

from app.ai.agents import scorer
from app.db.models import DEFAULT_SCORING_WEIGHTS, LeadScore
from tests.conftest import arun, make_opportunity


def test_weighted_total_scales_to_100():
    dims = {k: 10.0 for k in DEFAULT_SCORING_WEIGHTS}
    assert scorer._weighted_total(dims, DEFAULT_SCORING_WEIGHTS) == 100.0


def test_weighted_total_zero():
    dims = {k: 0.0 for k in DEFAULT_SCORING_WEIGHTS}
    assert scorer._weighted_total(dims, DEFAULT_SCORING_WEIGHTS) == 0.0


def test_classify_boundaries():
    assert scorer.classify(90)[0] == "excellent"
    assert scorer.classify(75)[0] == "high"
    assert scorer.classify(60)[0] == "moderate"
    assert scorer.classify(40)[0] == "low"
    assert scorer.classify(10)[0] == "unsuitable"


def test_heuristic_missing_budget_is_neutral(db, test_source):
    opp = make_opportunity(db, test_source, budget_min=None, budget_max=None)
    dims = scorer.heuristic_scores(opp, None)
    # spec: unknown budget must be neutral (5), never lowered
    assert dims["budget_attractiveness"]["score"] == 5


def test_heuristic_high_budget_scores_well(db, test_source):
    opp = make_opportunity(db, test_source, budget_min=200_000_000, budget_max=400_000_000)
    dims = scorer.heuristic_scores(opp, None)
    assert dims["budget_attractiveness"]["score"] >= 7


def test_score_opportunity_falls_back_to_heuristic_without_ai(db, test_source):
    opp = make_opportunity(db, test_source, budget_min=None, budget_max=None,
                           proposal_count=2, stage="newly_discovered")
    lead = arun(scorer.score_opportunity(db, opp))
    assert isinstance(lead, LeadScore)
    assert lead.scored_by == "heuristic"  # AI unconfigured -> clearly marked, never fabricated
    assert 0 <= lead.total_score <= 100
    # missing budget must not have been penalized
    budget_dim = next(x for x in lead.dimensions if x["key"] == "budget_attractiveness")
    assert budget_dim["score"] >= 5
    db.refresh(opp)
    assert opp.score == lead.total_score
    assert opp.priority == lead.classification
    assert opp.stage == "under_analysis"  # advanced from newly_discovered


def test_score_opportunity_ai_missing_budget_guard(db, test_source, monkeypatch):
    """Even if an AI returns a low budget score, the guard raises it to neutral 5 when budget unknown."""
    opp = make_opportunity(db, test_source, budget_min=None, budget_max=None)

    class FakeResp:
        def json(self):
            return {
                "dimensions": {k: {"score": 1, "explanation_fa": "x"} for k in DEFAULT_SCORING_WEIGHTS},
                "overall_explanation_fa": "test",
            }

    async def fake_complete(*a, **k):
        return FakeResp()

    from app.ai import providers
    monkeypatch.setattr(providers.AIHub, "complete", fake_complete)
    lead = arun(scorer.score_opportunity(db, opp))
    budget_dim = next(x for x in lead.dimensions if x["key"] == "budget_attractiveness")
    assert budget_dim["score"] >= 5  # guard applied over the AI's low value
