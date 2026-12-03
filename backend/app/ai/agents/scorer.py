"""Lead Scoring Agent (spec §11): weighted 0-100 score with mandatory explanations.

Primary path: AI evaluates each dimension 0-10 with Persian explanations; weights come from
config (AppSetting 'scoring_weights'). Fallback path (no AI configured): deterministic
heuristic scoring — clearly marked scored_by='heuristic'. Missing budget never auto-lowers
the score (neutral treatment per spec).
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.prompts import SCORER_SYSTEM, SCORER_USER
from app.ai.providers import AIError, AIHub, AINotConfiguredError
from app.db.models import (
    DEFAULT_SCORING_WEIGHTS,
    SCORE_CLASSIFICATIONS,
    AppSetting,
    LeadScore,
    Opportunity,
    OpportunityAnalysis,
)

DIMENSION_LABELS_FA = {
    "service_compatibility": "تطابق خدمات",
    "technical_feasibility": "شدنی‌بودن فنی",
    "business_potential": "پتانسیل تجاری",
    "requirement_clarity": "شفافیت نیاز",
    "budget_attractiveness": "جذابیت بودجه",
    "competition_timing": "رقابت و زمان‌بندی",
    "credibility": "اعتبار کارفرما",
}

CAPABILITY_MATCH_SCORES = {"high": 9, "medium": 6, "low": 3, "none": 1}


def get_weights(db: Session) -> dict[str, int]:
    setting = db.scalar(select(AppSetting).where(AppSetting.key == "scoring_weights"))
    if setting and isinstance(setting.value, dict) and setting.value:
        merged = dict(DEFAULT_SCORING_WEIGHTS)
        merged.update({k: int(v) for k, v in setting.value.items() if k in merged})
        return merged
    return dict(DEFAULT_SCORING_WEIGHTS)


def classify(total: float) -> tuple[str, str]:
    for lo, hi, key, label in SCORE_CLASSIFICATIONS:
        if lo <= total <= hi:
            return key, label
    return "unsuitable", "نامناسب"


def _weighted_total(dim_scores: dict[str, float], weights: dict[str, int]) -> float:
    total_weight = sum(weights.values()) or 1
    earned = sum(dim_scores.get(k, 5.0) * w for k, w in weights.items())
    return round(earned / total_weight * 10, 1)  # dims are 0-10 -> scale to 0-100


def heuristic_scores(opp: Opportunity, analysis: OpportunityAnalysis | None) -> dict[str, dict]:
    dims: dict[str, dict] = {}
    if analysis:
        s = CAPABILITY_MATCH_SCORES.get(analysis.capability_match, 5)
        dims["service_compatibility"] = {"score": s, "explanation_fa": f"تطابق توانمندی: {analysis.capability_match or 'نامشخص'}"}
        dims["requirement_clarity"] = {"score": 8 if not analysis.ambiguities else max(2, 8 - len(analysis.ambiguities)),
                                       "explanation_fa": f"{len(analysis.ambiguities)} ابهام شناسایی شد"}
        dims["technical_feasibility"] = {"score": 7 if analysis.capability_match in ("high", "medium") else 4,
                                         "explanation_fa": "بر اساس تحلیل توانمندی (هیوریستیک)"}
        dims["business_potential"] = {"score": 7 if analysis.worth_pursuing else 4,
                                      "explanation_fa": "بر اساس ارزش دنبال‌کردن از تحلیل (هیوریستیک)"}
    else:
        dims["service_compatibility"] = {"score": 5, "explanation_fa": "تحلیل AI موجود نیست (هیوریستیک خنثی)"}
        dims["technical_feasibility"] = {"score": 5, "explanation_fa": "هیوریستیک خنثی"}
        dims["business_potential"] = {"score": 5, "explanation_fa": "هیوریستیک خنثی"}
        dims["requirement_clarity"] = {"score": 5, "explanation_fa": "هیوریستیک خنثی"}
    # budget: neutral 5 when unknown — spec forbids penalizing missing budget
    if opp.budget_min is None and opp.budget_max is None:
        dims["budget_attractiveness"] = {"score": 5, "explanation_fa": "بودجه اعلام نشده — خنثی در نظر گرفته شد"}
    else:
        bmax = opp.budget_max or opp.budget_min or 0
        s = 9 if bmax >= 200_000_000 else 7 if bmax >= 80_000_000 else 5 if bmax >= 20_000_000 else 3
        dims["budget_attractiveness"] = {"score": s, "explanation_fa": f"سقف بودجه: {bmax:,.0f} ریال"}
    # competition: fewer existing proposals = better timing
    pc = opp.proposal_count
    if pc is None:
        dims["competition_timing"] = {"score": 5, "explanation_fa": "تعداد رقبا نامشخص"}
    else:
        s = 9 if pc <= 3 else 7 if pc <= 8 else 5 if pc <= 15 else 3
        dims["competition_timing"] = {"score": s, "explanation_fa": f"{pc} پیشنهاد ثبت‌شده تاکنون"}
    dims["credibility"] = {"score": 5, "explanation_fa": "بدون داده اعتبارسنجی — خنثی"}
    return dims


async def score_opportunity(db: Session, opp: Opportunity) -> LeadScore:
    weights = get_weights(db)
    analysis = db.scalar(select(OpportunityAnalysis)
                         .where(OpportunityAnalysis.opportunity_id == opp.id)
                         .order_by(OpportunityAnalysis.id.desc()).limit(1))
    scored_by = "ai"
    dims: dict[str, dict] = {}
    overall = ""
    from app.ai.engine_mode import should_use_local
    if should_use_local(db):
        scored_by = "heuristic"
        dims = heuristic_scores(opp, analysis)
        overall = "امتیازدهی موتور قواعد محلی — ابعاد بر اساس داده‌های قطعی و تحلیل محلی محاسبه شد."
        return _finalize_score(db, opp, weights, dims, overall, scored_by)
    try:
        hub = AIHub(db)
        from app.ai.agents.analyst import analysis_text_for_prompt
        user = SCORER_USER.format(
            weights=weights, title=opp.title, description=opp.description_raw[:2500],
            budget=_budget_str(opp), proposal_count=opp.proposal_count if opp.proposal_count is not None else "نامشخص",
            source=opp.source_id, analysis=analysis_text_for_prompt(analysis),
        )
        resp = await hub.complete("score", SCORER_SYSTEM, user, agent="lead_scorer",
                                  opportunity_id=opp.id, expect_json=True)
        data = resp.json()
        raw_dims = data.get("dimensions", {})
        for key in weights:
            d = raw_dims.get(key, {})
            score = float(d.get("score", 5))
            score = max(0.0, min(10.0, score))
            # spec guard: missing budget must not lower score
            if key == "budget_attractiveness" and opp.budget_min is None and opp.budget_max is None:
                score = max(score, 5.0)
            dims[key] = {"score": score, "explanation_fa": str(d.get("explanation_fa", ""))}
        overall = str(data.get("overall_explanation_fa", ""))
    except (AINotConfiguredError, AIError, ValueError, KeyError, TypeError):
        scored_by = "heuristic"
        dims = heuristic_scores(opp, analysis)
        overall = "امتیازدهی هیوریستیک (AI پیکربندی نشده) — ابعاد بر اساس داده‌های قطعی محاسبه شد."

    return _finalize_score(db, opp, weights, dims, overall, scored_by)


def _finalize_score(db: Session, opp: Opportunity, weights: dict[str, int],
                    dims: dict[str, dict], overall: str, scored_by: str) -> LeadScore:
    total = _weighted_total({k: float(v["score"]) for k, v in dims.items()}, weights)
    total = max(0.0, min(100.0, total))
    classification, label_fa = classify(total)

    dimensions_out = [
        {"key": k, "label_fa": DIMENSION_LABELS_FA.get(k, k), "weight": weights[k],
         "score": float(v["score"]), "earned": round(float(v["score"]) * weights[k] / 10, 2),
         "explanation_fa": v.get("explanation_fa", "")}
        for k, v in dims.items()
    ]
    lead_score = LeadScore(
        opportunity_id=opp.id, total_score=total, classification=classification,
        dimensions=dimensions_out,
        explanation_fa=(overall or "") + f"\nامتیاز نهایی: {total} از ۱۰۰ — دسته: {label_fa}",
        scored_by=scored_by,
    )
    db.add(lead_score)
    opp.score = total
    opp.priority = classification
    if opp.stage == "newly_discovered":
        opp.stage = "under_analysis"
    db.commit()
    db.refresh(lead_score)
    return lead_score


def _budget_str(opp: Opportunity) -> str:
    if opp.budget_min is None and opp.budget_max is None:
        return "اعلام نشده"
    return f"{opp.budget_min or '?'} تا {opp.budget_max or '?'} {opp.currency}"
