"""Outbound HTTP client factory.

Every outbound call the app makes goes through here so behaviour is identical
regardless of the host environment. ``trust_env=False`` is important: httpx
0.29 parses ``NO_PROXY`` into URL patterns at client-construction time and
raises ``InvalidURL: Invalid port`` on bracketed IPv6 entries such as
``[::1]``. Connectors, AI providers and notifications all connect directly to
their endpoints, so ambient proxy/netrc settings must not be consulted.
"""
from __future__ import annotations

import httpx


def async_client(**kwargs) -> httpx.AsyncClient:
    kwargs.setdefault("trust_env", False)
    return httpx.AsyncClient(**kwargs)


def sync_client(**kwargs) -> httpx.Client:
    kwargs.setdefault("trust_env", False)
    return httpx.Client(**kwargs)


def post(url: str, **kwargs) -> httpx.Response:
    kwargs.setdefault("trust_env", False)
    return httpx.post(url, **kwargs)


def get(url: str, **kwargs) -> httpx.Response:
    kwargs.setdefault("trust_env", False)
    return httpx.get(url, **kwargs)
