"""Telegram connector — public channels/groups monitoring via authorized account (MTProto).

Requires the optional `telethon` package and an api_id/api_hash obtained from
https://my.telegram.org (stored encrypted as a ConnectedAccount). Only public channels/groups
configured by the administrator are monitored. No bulk messaging, no scraping of private data.
If the account hits a login challenge (2FA/code), AuthRequiredError pauses the connector.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.connectors.base import (
    AuthRequiredError,
    BaseConnector,
    ConnectorError,
    RawOpportunity,
    SearchResult,
)


class TelegramConnector(BaseConnector):
    key = "telegram"
    name = "Telegram"
    name_fa = "تلگرام"
    integration_kind = "official_api"
    requires_account = True

    def _client_config(self) -> dict:
        from app.core.security import decrypt_json

        if not self.account or not self.account.encrypted_credentials:
            raise ConnectorError(
                "اتصال تلگرام پیکربندی نشده است. api_id/api_hash (از my.telegram.org) و شماره حساب را "
                "در پنل «اتصال حساب‌ها» وارد کنید."
            )
        creds = decrypt_json(self.account.encrypted_credentials)
        if not creds.get("api_id") or not creds.get("api_hash"):
            raise ConnectorError("اعتبارنامه تلگرام ناقص است (api_id/api_hash).")
        return creds

    async def _get_client(self):
        try:
            from telethon import TelegramClient
            from telethon.errors import SessionPasswordNeededError
        except ImportError as exc:  # pragma: no cover
            raise ConnectorError("کتابخانه telethon نصب نیست: pip install telethon") from exc
        from app.core.config import BASE_DIR

        creds = self._client_config()
        session_path = str(BASE_DIR / "data" / f"tg_{self.account.id}")
        client = TelegramClient(session_path, int(creds["api_id"]), creds["api_hash"])
        await client.connect()
        if not await client.is_user_authorized():
            if creds.get("session_string"):
                from telethon.sessions import StringSession

                client = TelegramClient(StringSession(creds["session_string"]), int(creds["api_id"]), creds["api_hash"])
                await client.connect()
            if not await client.is_user_authorized():
                await client.disconnect()
                raise AuthRequiredError(
                    "حساب تلگرام احراز هویت نشده است. ورود دستی (کد پیامک/2FA) از طریق پنل اتصال حساب‌ها لازم است."
                )
        return client

    async def test_connection(self) -> dict[str, Any]:
        client = await self._get_client()
        try:
            me = await client.get_me()
            return {"ok": True, "account": str(me.id), "username": me.username or "",
                    "checked_at": datetime.now(timezone.utc).isoformat()}
        finally:
            await client.disconnect()

    async def search(self, queries: list[str], max_items: int) -> SearchResult:
        result = SearchResult()
        channels = (self.source.config or {}).get("channels", [])
        if not channels:
            raise ConnectorError("هیچ کانال/گروه عمومی برای پایش در تنظیمات منبع تلگرام پیکربندی نشده است.")
        client = await self._get_client()
        try:
            seen: set[str] = set()
            for channel in channels:
                try:
                    entity = await client.get_entity(channel)
                    limit = min(50, max_items * 2)
                    async for msg in client.iter_messages(entity, limit=limit):
                        if not msg.message or msg.out:
                            continue
                        text = msg.message
                        ql = [q.lower() for q in queries]
                        if ql and not any(q in text.lower() for q in ql):
                            continue
                        ref = f"{channel}:{msg.id}"
                        if ref in seen:
                            continue
                        seen.add(ref)
                        result.items.append(RawOpportunity(
                            source_key=self.key,
                            external_ref=ref,
                            title=text.splitlines()[0][:200],
                            description=text[:6000],
                            url=msg.message_link or f"https://t.me/{channel.lstrip('@')}/{msg.id}",
                            published_at=msg.date,
                            raw={"channel": channel, "message_id": msg.id},
                        ))
                        if len(result.items) >= max_items:
                            break
                except Exception as exc:
                    result.errors.append(f"{channel}: {type(exc).__name__}: {exc}")
                if len(result.items) >= max_items:
                    break
        finally:
            await client.disconnect()
        return result
