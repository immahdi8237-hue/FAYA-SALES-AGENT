"""Connector registry: maps source keys to connector classes. New sources are added here
(or via entry-point style registration) without touching the central AI engine (spec §5)."""
from __future__ import annotations

from app.connectors.base import BaseConnector
from app.connectors.karlancer import KarlancerConnector
from app.connectors.linkedin import LinkedInConnector
from app.connectors.parscoders import ParsCodersConnector
from app.connectors.ponisha import PonishaConnector
from app.connectors.rss_generic import RSSGenericConnector
from app.connectors.telegram import TelegramConnector
from app.connectors.test_adapter import TestAdapterConnector
from app.connectors.website_generic import WebsiteGenericConnector
from app.db.models import ConnectedAccount, Source

_REGISTRY: dict[str, type[BaseConnector]] = {}


def register(cls: type[BaseConnector]) -> type[BaseConnector]:
    _REGISTRY[cls.key] = cls
    return cls


for _cls in (PonishaConnector, KarlancerConnector, ParsCodersConnector, LinkedInConnector,
             TelegramConnector, RSSGenericConnector, WebsiteGenericConnector, TestAdapterConnector):
    register(_cls)


def get_connector(source: Source, account: ConnectedAccount | None = None) -> BaseConnector:
    cls = _REGISTRY.get(source.key)
    if cls is None:
        raise KeyError(f"کانکتوری برای منبع «{source.key}» ثبت نشده است")
    return cls(source, account)


def available_keys() -> list[str]:
    return sorted(_REGISTRY.keys())
