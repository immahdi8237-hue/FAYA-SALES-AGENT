"""Proposal Writer Agent (spec §12) + Quality/Compliance gate (spec §20 item 10).

Proposals are generated only from verified company profile data. Pricing/duration fields stay
empty for human review unless an approved pricing policy exists. Every generated proposal
passes the Quality & Compliance agent before it can enter the approval/submission flow.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import local_engine
from app.ai.agents.analyst import analysis_text_for_prompt, build_company_context
from app.ai.engine_mode import should_use_local
from app.ai.prompts import PROPOSAL_SYSTEM, PROPOSAL_USER, QUALITY_SYSTEM, QUALITY_USER
from app.ai.providers import AIError, AIHub
from app.db.models import CompanyProfile, Opportunity, OpportunityAnalysis, Proposal

PLATFORM_CHAR_LIMITS = {
    "ponisha": 2000,
    "karlancer": 3000,
    "parscoders": 2000,
    "default": 2000,
}

STYLE_REASONS_FA = {
    "concise": "پلتفرم‌های فریلنسری با پیشنهادهای کوتاه و کوبنده نرخ پاسخ بالاتری دارند.",
    "technical": "پروژه با جزئیات فنی زیاد — رویکرد فنی اعتماد کارفرما را جلب می‌کند.",
    "business": "کارفرما روی نتیجه تجاری تمرکز دارد.",
    "consultation": "نیاز هنوز شفاف نیست — سبک مشاوره‌ای با پرسش‌های هدفمند مناسب‌تر است.",
}


def pick_style(opp: Opportunity, analysis: OpportunityAnalysis | None) -> str:
    if analysis is None:
        return "concise"
    if analysis.capability_match == "high" and len(analysis.technologies) >= 4:
        return "technical"
    if len(analysis.ambiguities) >= 3:
        return "consultation"
    if analysis.business_problem_fa and any(w in analysis.business_problem_fa for w in ("فروش", "درآمد", "هزینه", "بازار")):
        return "business"
    return "concise"


async def quality_check(db: Session, content: str, char_limit: int | None) -> dict:
    if should_use_local(db):
        return local_engine.quality_check_local(content, char_limit)
    profile_text, _, _ = build_company_context(db)
    profile = db.scalar(select(CompanyProfile).limit(1))
    pricing = (profile.pricing_policy if profile else {}) or {}
    hub = AIHub(db)
    user = QUALITY_USER.format(
        company_profile=profile_text, pricing_policy=pricing or "خالی — ذکر قیمت/زمان قطعی مجاز نیست",
        content=content, char_limit=char_limit or "بدون محدودیت",
    )
    try:
        resp = await hub.complete("quality", QUALITY_SYSTEM, user, agent="quality_compliance", expect_json=True)
        return resp.json()
    except (AIError, ValueError):
        # fail-closed: without a quality verdict the proposal cannot auto-proceed
        return {"passed": False, "issues": ["ایجنت کیفیت در دسترس نیست — نیازمند بازبینی انسانی"],
                "severity": "major", "corrected_text": content}


def deterministic_validation(content: str, char_limit: int | None) -> list[str]:
    """Hard validation rules enforced regardless of AI (spec §13 validation)."""
    issues = []
    if not content or len(content.strip()) < 80:
        issues.append("متن پیشنهاد بسیار کوتاه است")
    if char_limit and len(content) > char_limit:
        issues.append(f"متن از محدودیت {char_limit} نویسه بیشتر است ({len(content)})")
    banned = ["تضمین ۱۰۰", "تضمین صددرصد", "ارزان‌ترین در ایران", "بهترین در ایران", "کپی‌رایت رایگان"]
    for b in banned:
        if b in content:
            issues.append(f"عبارت غیرمجاز: «{b}»")
    return issues


async def generate_proposal(db: Session, opp: Opportunity) -> Proposal:
    profile = db.scalar(select(CompanyProfile).limit(1))
    if profile is None:
        raise AIError("پروفایل شرکت یافت نشد")
    profile_text, _, portfolio_text = build_company_context(db)
    analysis = db.scalar(select(OpportunityAnalysis)
                         .where(OpportunityAnalysis.opportunity_id == opp.id)
                         .order_by(OpportunityAnalysis.id.desc()).limit(1))
    from app.db.models import Source
    source = db.get(Source, opp.source_id)
    char_limit = PLATFORM_CHAR_LIMITS.get(source.key if source else "default", 2000)
    style = pick_style(opp, analysis)
    pricing_policy = profile.pricing_policy or {}

    style = pick_style(opp, analysis)
    pricing_policy = profile.pricing_policy or {}

    if should_use_local(db):
        analysis_data = {
            "matched_services": list(analysis.matched_services) if analysis else [],
            "technologies": list(analysis.technologies) if analysis else [],
        }
        data = local_engine.draft_proposal(
            title=opp.title, description=opp.description_raw, analysis=analysis_data,
            style=style, char_limit=char_limit,
            identity=profile.communication_identity or "تیم فروش فایاتک",
            services_text="",
        )
        provider_name, model_name = "local-rules", "rules-v1"
    else:
        hub = AIHub(db)
        system = PROPOSAL_SYSTEM.format(identity=profile.communication_identity or "تیم فروش فایاتک")
        user = PROPOSAL_USER.format(
            company_profile=profile_text, portfolio=portfolio_text,
            pricing_policy=pricing_policy or "خالی — قیمت/زمان تحویل نده؛ برای بازبینی انسانی بگذار",
            title=opp.title, description=opp.description_raw[:4000],
            budget=_budget_str(opp), analysis=analysis_text_for_prompt(analysis),
            style=style, char_limit=char_limit,
        )
        resp = await hub.complete("propose", system, user, agent="proposal_writer",
                                  opportunity_id=opp.id, expect_json=True)
        data = resp.json()
        provider_name, model_name = resp.provider, resp.model

    content = str(data.get("proposal_text", "")).strip()
    if len(content) > char_limit:
        content = content[:char_limit].rsplit(" ", 1)[0] + "…"

    hard_issues = deterministic_validation(content, char_limit)
    verdict = await quality_check(db, content, char_limit)
    if verdict.get("passed") and verdict.get("corrected_text") and not hard_issues:
        content = str(verdict["corrected_text"])[:char_limit]
    all_issues = hard_issues + [str(i) for i in verdict.get("issues", []) if verdict.get("passed") is not True]
    passed = verdict.get("passed", False) and not hard_issues

    proposal = Proposal(
        opportunity_id=opp.id, style=style, content=content, char_limit=char_limit,
        # Manual approval is the default gate; submission service re-checks policy anyway.
        status="awaiting_approval" if passed else "draft",
        budget_field="" if not pricing_policy else str(pricing_policy.get("budget_field", "")),
        duration_field="" if not pricing_policy else str(pricing_policy.get("duration_field", "")),
        validation={"passed": passed, "quality_verdict": verdict, "hard_issues": hard_issues,
                    "style_reason_fa": STYLE_REASONS_FA.get(style, "")},
        model=f"{provider_name}/{model_name}",
    )
    db.add(proposal)
    if passed and opp.stage in ("qualified", "under_analysis"):
        opp.stage = "proposal_preparing"
    db.commit()
    db.refresh(proposal)
    return proposal


def _budget_str(opp: Opportunity) -> str:
    if opp.budget_min is None and opp.budget_max is None:
        return "اعلام نشده"
    return f"{opp.budget_min or '?'} تا {opp.budget_max or '?'} {opp.currency}"


# --------------------------------------------------------------------------- TEST-ONLY path
# The test_adapter source exists solely to exercise the connector + proposal pipeline without
# touching real platforms (see app/connectors/test_adapter.py). When no AI provider is
# configured, real sources MUST NOT fabricate a proposal — they return an honest error. Only the
# test_adapter may produce the clearly-labeled artifact below, so the mechanical cycle
# lead -> proposal -> approve -> submit can be validated end-to-end. It is never an AI output and
# never represents a real submission.
TEST_PROPOSAL_TEMPLATE_FA = (
    "【سند آزمایشی — TEST ARTIFACT】\n"
    "این متن یک پیشنهاد آزمایشی است که توسط «آداپتر تست» تولید شده و خروجی واقعی هیچ مدل هوش "
    "مصنوعی نیست. هدف آن صرفاً اعتبارسنجی مکانیکی چرخه «سرنخ ← پیشنهاد ← تأیید ← ارسال» در محیط "
    "تست است، بدون تماس با هیچ پلتفرم واقعی.\n\n"
    "عنوان فرصت: {title}\n"
    "شناسه منبع: test_adapter (فقط تست)\n\n"
    "برای اجرای این چرخه با پیشنهاد واقعیِ هوش مصنوعی، یک ارائه‌دهنده AI (کلید API) را در بخش "
    "تنظیمات پیکربندی کنید."
)


def generate_test_proposal(db: Session, opp: Opportunity) -> Proposal:
    """Create a clearly-labeled TEST-ONLY proposal. Guarded to the test_adapter source; raises for
    any real source so fabricated proposals can never enter a production workflow."""
    from app.db.models import Source

    source = db.get(Source, opp.source_id)
    if not source or source.key != "test_adapter":
        raise AIError("پیشنهاد آزمایشی فقط برای منبع «آداپتر تست» مجاز است؛ برای منابع واقعی پیشنهاد ساختگی تولید نمی‌شود.")
    char_limit = PLATFORM_CHAR_LIMITS["default"]
    content = TEST_PROPOSAL_TEMPLATE_FA.format(title=opp.title)[:char_limit]
    hard_issues = deterministic_validation(content, char_limit)
    proposal = Proposal(
        opportunity_id=opp.id, style="concise", content=content, char_limit=char_limit,
        status="awaiting_approval",
        budget_field="", duration_field="",
        validation={"passed": not hard_issues, "test_only": True, "hard_issues": hard_issues,
                    "note": "پیشنهاد آزمایشی آداپتر تست — خروجی AI واقعی نیست و ارسال آن تنها یک تست مکانیکی است."},
        model="test-template",
    )
    db.add(proposal)
    if opp.stage in ("new", "matched", "unmatched", "qualified", "under_analysis"):
        opp.stage = "proposal_preparing"
    db.commit()
    db.refresh(proposal)
    return proposal
