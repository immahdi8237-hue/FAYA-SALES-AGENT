"""LinkedIn connector — manual-only workflow.

LinkedIn's terms restrict scraping and account automation. This connector therefore declares
no automated capabilities and instead supports a *human-assisted* ingestion flow: an employee
pastes a public job/post URL (or text) through the dashboard, and the record enters the same
normalization → analysis → scoring pipeline as every other source.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from app.connectors.base import BaseConnector, CapabilityNotSupportedError, ConnectorError, RawOpportunity, SearchResult
from app.services.http_client import async_client


class LinkedInConnector(BaseConnector):
    key = "linkedin"
    name = "LinkedIn"
    name_fa = "لینکدین"
    integration_kind = "manual_only"

    async def test_connection(self) -> dict[str, Any]:
        # We only verify that linkedin.com is reachable; no authenticated probing (ToS).
        await self.limiter.acquire()
        try:
            async with async_client(timeout=20, follow_redirects=True,
                                    headers={"User-Agent": "Mozilla/5.0"}) as client:
                r = await client.get("https://www.linkedin.com/")
            return {"ok": r.status_code < 500, "http_status": r.status_code,
                    "checked_at": datetime.now(timezone.utc).isoformat(),
                    "note": "گردش کار دستی — اتوماسیون حساب طبق شرایط لینکدین مجاز نیست."}
        except httpx.HTTPError as exc:
            raise ConnectorError(f"عدم دسترسی به لینکدین: {exc}")

    async def search(self, queries: list[str], max_items: int) -> SearchResult:
        raise CapabilityNotSupportedError(
            "جستجوی خودکار لینکدین پشتیبانی نمی‌شود (محدودیت شرایط استفاده). از گردش کار دستی «افزودن سرنخ» استفاده کنید."
        )

    def ingest_manual_lead(self, url: str, title: str, description: str, customer_name: str = "") -> RawOpportunity:
        """Human-assisted ingestion: employee provides the public post content."""
        import hashlib

        ref = "li-" + hashlib.sha1(f"{url}|{title}".encode()).hexdigest()[:16]
        return RawOpportunity(
            source_key=self.key,
            external_ref=ref,
            title=title.strip()[:500],
            description=description.strip()[:8000],
            url=url.strip(),
            customer_name=customer_name.strip(),
            raw={"ingestion": "manual", "ingested_at": datetime.now(timezone.utc).isoformat()},
        )
