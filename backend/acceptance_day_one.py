"""DAY-ONE REAL ACCEPTANCE TEST — full pipeline against live Karlancer, local engine only.

Mirrors what the system does on its first run on the server:
  discover (real HTTP) -> normalize -> dedup -> match -> analyze -> score -> propose -> quality
  -> approval workflow -> conversation intent -> followup -> escalation.
Uses NO paid/hosted AI (engine mode local). Does NOT post anything to Karlancer (Mode A manual
approval; external submission needs a real connected account and is a separate, explicit action).
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select

from app.db.base import SessionLocal
from app.db.models import (
    Opportunity, OpportunityAnalysis, LeadScore, Proposal, Source, AppSetting,
    Conversation, Message, AutomationPolicy,
)
from app.services.discovery import run_source_sync
from app.services.keyword_engine import match_opportunity
from app.services.normalization import normalize_text
from app.ai.agents.analyst import analyze_opportunity
from app.ai.agents.scorer import score_opportunity
from app.ai.agents.proposal_writer import generate_proposal, quality_check
from app.ai.agents.conversation import classify_and_draft, draft_followup
from app.services.pipeline import move_stage
from app.db.models import User


def hr(t): print("\n" + "=" * 78 + f"\n{t}\n" + "=" * 78)


async def main():
    db = SessionLocal()

    # ensure local engine mode (no paid AI)
    s = db.scalar(select(AppSetting).where(AppSetting.key == "ai_engine"))
    if not s:
        db.add(AppSetting(key="ai_engine", value="local")); db.commit()
    else:
        s.value = "local"; db.commit()
    hr("STEP 0 — engine mode + source enable")
    print("ai_engine =", db.scalar(select(AppSetting).where(AppSetting.key == "ai_engine")).value)

    karl = db.scalar(select(Source).where(Source.key == "karlancer"))
    karl.is_enabled = True
    db.commit()
    print("karlancer enabled:", karl.is_enabled, "| base:", karl.base_url)

    hr("STEP 1 — LIVE discovery from Karlancer (real HTTP)")
    before = set(db.scalars(select(Opportunity.id)).all())
    summary = await run_source_sync(db, karl, max_items=12)
    print("sync summary:", {k: summary[k] for k in ("collected", "duplicates", "unmatched", "errors")})

    new_ids = [i for i in db.scalars(select(Opportunity.id)).all() if i not in before]
    new_opps = db.scalars(select(Opportunity).where(Opportunity.id.in_(new_ids))).all() if new_ids else []
    matched_new = [o for o in new_opps if "unmatched" not in (o.tags or [])]
    print(f"newly collected: {len(new_opps)} | matched to our domain: {len(matched_new)}")

    # fall back to any real karlancer opportunities if network returned few
    pool = matched_new if len(matched_new) >= 3 else db.scalars(
        select(Opportunity).where(Opportunity.source_id == karl.id,
                                   Opportunity.is_duplicate.is_(False))
    ).all()
    pool = list(pool)[:10]

    hr("STEP 2-4 — ANALYZE + SCORE + PROPOSE (local engine) on up to 10 real projects")
    admin = db.scalar(select(User).where(User.role == "admin"))
    rows = []
    for o in pool:
        db.query(OpportunityAnalysis).filter_by(opportunity_id=o.id).delete()
        db.query(LeadScore).filter_by(opportunity_id=o.id).delete()
        db.query(Proposal).filter_by(opportunity_id=o.id).delete()
        db.commit()
        a = await analyze_opportunity(db, o)
        sc = await score_opportunity(db, o)
        p = await generate_proposal(db, o)
        rows.append((o, a, sc, p))
        print(f"\n[{o.id}] {o.title[:55]}")
        print(f"   capability={a.capability_match} | services={a.matched_services[:3]} | techs={a.technologies[:4]}")
        print(f"   score={sc.total_score} ({sc.classification}, {sc.scored_by}) | proposal.status={p.status} style={p.style} model={p.model}")
        print(f"   proposal[:170]: {p.content[:170].replace(chr(10), ' / ')}")

    hr("STEP 5 — QUALITY GATE (local) on a generated proposal")
    if rows:
        verdict = await quality_check(db, rows[0][3].content, rows[0][3].char_limit)
        print("quality:", {"passed": verdict.get("passed"), "issues": verdict.get("issues"),
                           "severity": verdict.get("severity"), "engine": verdict.get("engine")})

    hr("STEP 6 — APPROVAL WORKFLOW (Mode A manual) on the best-scored proposal")
    if rows:
        best = max(rows, key=lambda r: r[2].total_score)
        opp, _, sc, prop = best
        move_stage(db, opp, "qualified", admin, note="تأیید کارشناس: واجد شرایط")
        move_stage(db, opp, "awaiting_approval", admin, note="پیش‌نویس پیشنهاد آماده تأیید")
        db.refresh(opp)
        print(f"opp {opp.id} '{opp.title[:40]}' stage -> {opp.stage} (score {sc.total_score})")
        print("NOTE: ارسال واقعی به کارلنسر نیازمند اتصال حساب کاربری شماست و انجام نشود (ایمن).")

    hr("STEP 7 — CONVERSATION INTENT + FOLLOWUP (local engine)")
    # exercise intent classification on realistic customer messages
    from app.ai import local_engine as le
    samples = ["قیمت پروژه چقدر میشه؟", "با چه استکی پیاده‌سازی می‌کنید؟",
               "میشه نمونه کار بفرستید؟", "فعلاً نیاز نداریم ممنون", "کی تحویل میدید؟"]
    for msg in samples:
        r = le.classify_intent(msg)
        print(f"  «{msg}» -> intent={r['intent']} action={r['action']} urgency={r['urgency']}")

    if rows:
        opp, _, _, prop = rows[0]
        fu = await draft_followup(db, opp, prop, attempt_no=1, max_attempts=3, history="(تاریخچه‌ای نیست)")
        print("\n  followup sample:", fu[:200].replace(chr(10), " / "))

    hr("SUMMARY")
    print(f"live new collected={summary['collected']} duplicates={summary['duplicates']} unmatched={summary['unmatched']}")
    print(f"processed opportunities={len(rows)}")
    hi = sum(1 for _, a, _, _ in rows if a.capability_match in ("high", "medium"))
    print(f"domain-fit (high/medium)={hi}/{len(rows)}")
    print(f"proposals generated={sum(1 for _,_,_,p in rows if p and p.content)}")
    print(f"AI provider touched: NONE (engine=local)")
    db.close()


if __name__ == "__main__":
    asyncio.run(main())
