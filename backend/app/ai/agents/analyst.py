"""Opportunity Analyst Agent (spec §10): structured Persian analysis via AIHub."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import local_engine
from app.ai.engine_mode import should_use_local
from app.ai.prompts import ANALYST_SYSTEM, ANALYST_USER
from app.ai.providers import AIError, AIHub, AINotConfiguredError
from app.db.models import CompanyProfile, Opportunity, OpportunityAnalysis, Service


def build_company_context(db: Session) -> tuple[str, str, str]:
    """Returns (profile_text, services_text, portfolio_text) from *verified* company data only."""
    profile = db.scalar(select(CompanyProfile).limit(1))
    if not profile:
        return "", "", ""
    profile_text = f"{profile.legal_name} ({profile.brand_name_fa})\n{profile.description}\nهویت ارتباطی: {profile.communication_identity}"
    if profile.approved_statements:
        profile_text += "\nجملات تأییدشده: " + " | ".join(profile.approved_statements)
    services = db.scalars(select(Service).where(Service.is_active.is_(True))).all()
    services_text = "\n".join(f"- [{s.category}] {s.name_fa}" + (f" ({s.name_en})" if s.name_en else "")
                              for s in services)
    from app.db.models import PortfolioItem
    portfolio = db.scalars(select(PortfolioItem).where(PortfolioItem.verified.is_(True))).all()
    portfolio_text = "\n".join(f"- {p.title}: {p.description} {p.url}".strip() for p in portfolio) or "(هیچ نمونه‌کار تأییدشده‌ای ثبت نشده است)"
    return profile_text, services_text, portfolio_text


async def analyze_opportunity(db: Session, opportunity: Opportunity) -> OpportunityAnalysis:
    from app.db.models import Source

    profile_text, services_text, _ = build_company_context(db)
    source = db.get(Source, opportunity.source_id)

    if should_use_local(db):
        data = local_engine.analyze(
            title=opportunity.title,
            description=opportunity.description_raw,
            skills=opportunity.skills,
            budget_min=opportunity.budget_min,
            budget_max=opportunity.budget_max,
            currency=opportunity.currency or "",
            deadline_present=opportunity.deadline is not None,
        )
        provider_name, model_name = "local-rules", "rules-v1"
    else:
        hub = AIHub(db)
        user = ANALYST_USER.format(
            company_profile=profile_text,
            services=services_text,
            source=source.name_fa if source else "",
            title=opportunity.title,
            description=opportunity.description_raw[:6000],
            budget=_budget_str(opportunity),
            skills="، ".join(opportunity.skills or []) or "ذکر نشده",
        )
        resp = await hub.complete("analyze", ANALYST_SYSTEM, user, agent="opportunity_analyst",
                                  opportunity_id=opportunity.id, expect_json=True)
        data = resp.json()
        provider_name, model_name = resp.provider, resp.model

    analysis = OpportunityAnalysis(
        opportunity_id=opportunity.id,
        model=f"{provider_name}/{model_name}",
        summary_fa=str(data.get("summary_fa", "")),
        real_need_fa=str(data.get("real_need_fa", "")),
        business_problem_fa=str(data.get("business_problem_fa", "")),
        proposed_solution_fa=str(data.get("proposed_solution_fa", "")),
        matched_services=list(data.get("matched_services", [])),
        technologies=list(data.get("technologies", [])),
        capability_match=str(data.get("capability_match", "")),
        ambiguities=list(data.get("ambiguities", [])),
        risks=list(data.get("risks", [])),
        upsell_opportunities=list(data.get("upsell_opportunities", [])),
        entry_strategy_fa=str(data.get("entry_strategy_fa", "")),
        worth_pursuing=bool(data.get("worth_pursuing", False)),
        confidence=float(data.get("confidence", 0.0)),
        assumptions=list(data.get("assumptions", [])),
        raw_response=data,
    )
    db.add(analysis)
    db.commit()
    db.refresh(analysis)
    return analysis


def _budget_str(opp: Opportunity) -> str:
    if opp.budget_min is None and opp.budget_max is None:
        return "اعلام نشده"
    def fmt(v):
        return f"{v:,.0f}" if v is not None else "?"
    return f"{fmt(opp.budget_min)} تا {fmt(opp.budget_max)} {opp.currency}"


def analysis_text_for_prompt(analysis: OpportunityAnalysis | None) -> str:
    if not analysis:
        return "(تحلیلی موجود نیست)"
    return (
        f"خلاصه: {analysis.summary_fa}\nنیاز واقعی: {analysis.real_need_fa}\n"
        f"مسئله: {analysis.business_problem_fa}\nخدمات مرتبط: {', '.join(analysis.matched_services)}\n"
        f"تطابق توانمندی: {analysis.capability_match}\nریسک‌ها: {', '.join(analysis.risks)}\n"
        f"ابهامات: {', '.join(analysis.ambiguities)}"
    )
