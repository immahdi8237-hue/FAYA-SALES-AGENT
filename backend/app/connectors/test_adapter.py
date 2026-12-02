"""TEST-ONLY adapter — validates the connector framework end-to-end without touching real
platforms. Produces clearly-labeled synthetic records for internal acceptance tests
(normalization, dedup, analysis, scoring, proposal pipeline). NEVER enabled for production
discovery; the source is registered with integration_kind='unavailable' by default and its
records are tagged test_only so they can be filtered from real analytics.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from typing import Any

from app.connectors.base import BaseConnector, ConversationSnapshot, RawOpportunity, SearchResult, SubmitResult

FIXTURES = [
    dict(
        title="طراحی سایت فروشگاهی لوازم جانبی موبایل",
        description=(
            "برای فروشگاه لوازم جانبی موبایل نیاز به طراحی سایت فروشگاهی داریم. امکانات موردنیاز: "
            "درگاه پرداخت آنلاین، مدیریت موجودی انبار، پنل مدیریت محصولات، ثبت سفارش مهمان و عضویت کاربران. "
            "طراحی رابط کاربری مدرن و واکنش‌گرا اهمیت دارد. بودجه تقریبی ۸۰ تا ۱۵۰ میلیون تومان."
        ),
        budget_min=80_000_000, budget_max=150_000_000, category="فروشگاه اینترنتی",
        skills=["طراحی سایت", "فروشگاه اینترنتی", "UI/UX"], proposal_count=7,
    ),
    dict(
        title="نیازمند پلتفرم مدیریت سفارشات، مشتریان و انبار",
        description=(
            "ما یک شرکت پخش مواد غذایی هستیم و به یک پلتفرم برای مدیریت سفارشات، مشتریان و انبار نیاز داریم. "
            "هم اکنون با اکسل کار می‌کنیم و خطاهای زیادی داریم. نیاز به گزارش‌گیری، سطح دسترسی کاربران "
            "و اتصال به نرم‌افزار حسابداری فعلی داریم."
        ),
        budget_min=None, budget_max=None, category="سامانه سازمانی",
        skills=["نرم‌افزار اختصاصی"], proposal_count=3,
    ),
    dict(
        title="ساخت ایجنت هوش مصنوعی پاسخگویی به مشتریان",
        description=(
            "می‌خواهیم یک ایجنت هوش مصنوعی بسازیم که به سوالات مشتریان در وب‌سایت و تلگرام پاسخ دهد، "
            "از روی مستندات داخلی آموزش دیده باشد و در موارد پیچیده درخواست را به کارشناس ارجاع دهد."
        ),
        budget_min=200_000_000, budget_max=400_000_000, category="هوش مصنوعی",
        skills=["هوش مصنوعی", "چت‌بات"], proposal_count=2,
    ),
    dict(
        title="استخدام منشی دفتری (نامرتبط)",
        description="به یک منشی دفتری آشنا به Word و Excel برای دفتر تهران نیاز داریم. حقوق توافقی.",
        budget_min=None, budget_max=None, category="استخدام", skills=["منشی"], proposal_count=20,
    ),
]


class TestAdapterConnector(BaseConnector):
    key = "test_adapter"
    name = "Test adapter (TEST ONLY)"
    name_fa = "آداپتر تست (فقط تست)"
    integration_kind = "test_only"

    async def test_connection(self) -> dict[str, Any]:
        return {"ok": True, "test_only": True, "checked_at": datetime.now(timezone.utc).isoformat(),
                "note": "آداپتر تست — داده مصنوعی تولید می‌کند."}

    async def search(self, queries: list[str], max_items: int) -> SearchResult:
        result = SearchResult()
        ql = [q.lower() for q in queries]
        now = datetime.now(timezone.utc)
        for i, fx in enumerate(FIXTURES):
            if ql and not any(q in (fx["title"] + " " + fx["description"]).lower() for q in ql):
                continue
            text = fx["title"] + fx["description"]
            ref = "test-" + hashlib.sha1(text.encode()).hexdigest()[:12]
            result.items.append(RawOpportunity(
                source_key=self.key,
                external_ref=ref,
                title=fx["title"],
                description=fx["description"],
                url=f"https://test.invalid/projects/{ref}",
                published_at=now - timedelta(hours=i + 1),
                budget_min=fx["budget_min"], budget_max=fx["budget_max"], currency="IRR",
                category=fx["category"], skills=fx["skills"], proposal_count=fx["proposal_count"],
                raw={"test_only": True, "fixture_index": i},
            ))
            if len(result.items) >= max_items:
                break
        result.fetched_pages = 1
        return result

    async def submit_proposal(self, external_ref: str, proposal_text: str, budget: str = "", duration: str = "") -> SubmitResult:
        # Simulated confirmation for pipeline testing only — clearly flagged.
        return SubmitResult(success=True, external_ref=f"sub-{external_ref}",
                            result_url=f"https://test.invalid/submissions/{external_ref}",
                            confirmed_by_platform=True, error="")

    async def read_conversations(self) -> list[ConversationSnapshot]:
        now = datetime.now(timezone.utc).isoformat()
        return [ConversationSnapshot(
            external_ref="test-conv-1",
            customer_name="کارفرمای آزمایشی",
            messages=[
                {"author": "customer", "content": "سلام، لطفا هزینه و زمان تقریبی پروژه را بفرمایید.",
                 "sent_at": now, "external_ref": "m1", "inbound": True},
            ],
        )]

    async def send_reply(self, conversation_ref: str, text: str) -> SubmitResult:
        return SubmitResult(success=True, external_ref=conversation_ref, confirmed_by_platform=True)
