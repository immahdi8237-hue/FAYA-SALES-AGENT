"""Connector framework: every source integration implements BaseConnector.

Design rules (spec §5.1, §27, addendum §5-6):
- Each connector declares its own capability flags; capabilities are only *verified* after
  a successful acceptance test (ConnectorAcceptance records).
- Never bypass CAPTCHA/MFA/access controls. When manual verification is required the
  connector raises AuthRequiredError, and the orchestrator pauses it and notifies admins.
- Rate limits are enforced by the framework, not by each connector.
- Credentials are decrypted only inside the connector call, never logged, never sent to AI.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from app.db.models import ConnectedAccount, Source

CAPABILITY_KEYS = [
    "search_opportunities",
    "read_details",
    "read_public_customer",
    "authenticate_account",
    "submit_proposal",
    "read_proposal_status",
    "read_replies",
    "send_reply",
    "monitor_updates",
    "scheduled_execution",
]


class ConnectorError(Exception):
    """Generic connector failure; recorded and retried with backoff."""


class AuthRequiredError(ConnectorError):
    """Session expired or manual verification (MFA/CAPTCHA) needed.
    The orchestrator must pause the connector and notify the admin — never bypass."""


class CapabilityNotSupportedError(ConnectorError):
    """Requested action is not supported by this platform/connector."""


@dataclass
class RawOpportunity:
    """Standardized record produced by every connector (spec §8). Missing data stays None/empty."""

    source_key: str
    external_ref: str
    title: str
    description: str
    url: str
    published_at: Any | None = None
    updated_at: Any | None = None
    customer_name: str = ""
    customer_ref: str = ""
    customer_url: str = ""
    budget_min: float | None = None
    budget_max: float | None = None
    currency: str = "IRR"
    category: str = ""
    skills: list[str] = field(default_factory=list)
    external_status: str = ""
    proposal_count: int | None = None
    deadline: Any | None = None
    raw: dict = field(default_factory=dict)


@dataclass
class SearchResult:
    items: list[RawOpportunity] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    fetched_pages: int = 0


@dataclass
class SubmitResult:
    success: bool
    external_ref: str = ""
    result_url: str = ""
    error: str = ""
    confirmed_by_platform: bool = False  # True only when the platform acknowledged the submission


@dataclass
class ConversationSnapshot:
    external_ref: str
    customer_name: str = ""
    messages: list[dict] = field(default_factory=list)  # [{author, content, sent_at, external_ref, inbound}]


class RateLimiter:
    def __init__(self, per_minute: int):
        self.per_minute = max(1, per_minute)
        self._stamps: list[float] = []
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            self._stamps = [t for t in self._stamps if now - t < 60]
            if len(self._stamps) >= self.per_minute:
                await asyncio.sleep(60 - (now - self._stamps[0]) + 0.05)
                return await self.acquire()
            self._stamps.append(time.monotonic())


class BaseConnector:
    key: str = "base"
    name: str = "Base"
    name_fa: str = ""
    integration_kind: str = "unavailable"  # official_api|authorized_browser|public_readonly|partial|manual_only|unavailable|test_only
    requires_account: bool = False

    def __init__(self, source: Source, account: ConnectedAccount | None = None):
        self.source = source
        self.account = account
        self.limiter = RateLimiter(source.rate_limit_per_minute or 10)

    # --- capabilities -------------------------------------------------------
    @property
    def capabilities(self) -> dict[str, bool]:
        return dict(self.source.capabilities or {})

    def supports(self, capability: str) -> bool:
        return bool(self.capabilities.get(capability))

    def require_capability(self, capability: str) -> None:
        if not self.supports(capability):
            raise CapabilityNotSupportedError(f"قابلیت «{capability}» در این کانکتور پشتیبانی نمی‌شود")

    # --- lifecycle ----------------------------------------------------------
    async def test_connection(self) -> dict[str, Any]:
        """Cheap real check. Must not report success without actually reaching the source."""
        raise CapabilityNotSupportedError("تست اتصال برای این کانکتور پیاده‌سازی نشده است")

    async def search(self, queries: list[str], max_items: int) -> SearchResult:
        self.require_capability("search_opportunities")
        raise CapabilityNotSupportedError("جستجو برای این کانکتور پیاده‌سازی نشده است")

    async def read_details(self, external_ref: str) -> RawOpportunity | None:
        self.require_capability("read_details")
        return None

    async def submit_proposal(self, external_ref: str, proposal_text: str, budget: str = "", duration: str = "") -> SubmitResult:
        self.require_capability("submit_proposal")
        raise CapabilityNotSupportedError("ارسال پیشنهاد برای این کانکتور پیاده‌سازی نشده است")

    async def read_conversations(self) -> list[ConversationSnapshot]:
        self.require_capability("read_replies")
        raise CapabilityNotSupportedError("خواندن پاسخ‌ها برای این کانکتور پیاده‌سازی نشده است")

    async def send_reply(self, conversation_ref: str, text: str) -> SubmitResult:
        self.require_capability("send_reply")
        raise CapabilityNotSupportedError("ارسال پاسخ برای این کانکتور پیاده‌سازی نشده است")

    async def close(self) -> None:  # pragma: no cover
        pass
