"""Shared Playwright browser session management for authorized browser connectors.

- Isolated persistent browser context per (source, account).
- Storage state encrypted at rest with Fernet when handed back to the DB.
- Never bypasses CAPTCHA/MFA: if a login challenge is detected, raises AuthRequiredError.
- Playwright is imported lazily so the backend runs without it installed.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.connectors.base import AuthRequiredError, ConnectorError
from app.core.config import settings
from app.core.security import decrypt_json, encrypt_json

LOGIN_CHALLENGE_MARKERS = ["captcha", "recaptcha", "hcaptcha", "two-step", "verify your identity", "unusual activity"]


class BrowserSessionManager:
    def __init__(self, source_key: str, account_id: int | None):
        suffix = f"{source_key}_{account_id}" if account_id else source_key
        self.profile_dir = Path(settings.browser_profiles_dir) / suffix
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self._playwright = None
        self._browser = None
        self._context = None

    async def __aenter__(self):
        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:  # pragma: no cover
            raise ConnectorError(
                "Playwright نصب نیست. برای کانکتورهای مرورگری: pip install playwright && playwright install chromium"
            ) from exc
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(headless=settings.playwright_headless)
        self._context = await self._browser.new_context(
            storage_state=str(self.profile_dir / "state.json") if (self.profile_dir / "state.json").exists() else None,
            locale="fa-IR",
            viewport={"width": 1366, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
            ),
        )
        return self

    async def __aexit__(self, *exc):
        if self._context:
            await self._context.storage_state(path=str(self.profile_dir / "state.json"))
            await self._context.close()
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()

    @property
    def context(self):
        if self._context is None:
            raise ConnectorError("مرورگر راه‌اندازی نشده است")
        return self._context

    async def new_page(self):
        return await self.context.new_page()

    async def check_login_challenge(self, page) -> None:
        content = (await page.content()).lower()
        for marker in LOGIN_CHALLENGE_MARKERS:
            if marker in content:
                raise AuthRequiredError(
                    f"چالش امنیتی ({marker}) تشخیص داده شد. کانکتور متوقف می‌شود تا ورود دستی توسط مدیر انجام شود. "
                    "عبور خودکار از کپچا/2FA ممنوع است."
                )

    def export_state_encrypted(self) -> str:
        state_path = self.profile_dir / "state.json"
        if not state_path.exists():
            return ""
        return encrypt_json(json.loads(state_path.read_text(encoding="utf-8")))

    def import_state(self, encrypted_state: str) -> None:
        if not encrypted_state:
            return
        state = decrypt_json(encrypted_state)
        (self.profile_dir / "state.json").write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")


async def html_to_text(html: str) -> str:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return "\n".join(line.strip() for line in soup.get_text("\n").splitlines() if line.strip())


def safe_json_loads(text: str) -> Any:
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None
