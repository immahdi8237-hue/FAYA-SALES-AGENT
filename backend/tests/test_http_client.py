"""Regression tests for the outbound HTTP client factory.

httpx 0.29 parses NO_PROXY into URL patterns at client-construction time and raises
``InvalidURL: Invalid port`` on bracketed IPv6 entries such as ``[::1]``. The factory pins
``trust_env=False`` so ambient proxy env can never crash connector/AI/notification calls.
"""
from __future__ import annotations

import httpx
import pytest

from app.services.http_client import async_client, sync_client

BAD_NO_PROXY = "localhost,.localhost,127.0.0.1,127.0.0.0/8,[::1],::1"


def test_raw_httpx_crashes_on_bracketed_ipv6_no_proxy(monkeypatch):
    """Baseline: prove the environment we defend against really does break plain httpx."""
    monkeypatch.setenv("NO_PROXY", BAD_NO_PROXY)
    with pytest.raises(httpx.InvalidURL):
        httpx.Client(trust_env=True)


def test_sync_client_immune_to_bad_no_proxy(monkeypatch):
    monkeypatch.setenv("NO_PROXY", BAD_NO_PROXY)
    c = sync_client(timeout=5)
    try:
        assert c.trust_env is False
    finally:
        c.close()


def test_async_client_immune_to_bad_no_proxy(monkeypatch):
    monkeypatch.setenv("NO_PROXY", BAD_NO_PROXY)
    c = async_client(timeout=5)
    assert c.trust_env is False


def test_factory_respects_explicit_override(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "localhost,127.0.0.1")
    c = sync_client(trust_env=True, timeout=5)
    try:
        assert c.trust_env is True
    finally:
        c.close()
