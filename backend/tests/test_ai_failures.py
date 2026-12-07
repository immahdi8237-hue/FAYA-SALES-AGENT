"""AI provider failure handling: honest classification, no pointless retries, one billing alert.

Found while running the system as the operator: the only funded key returned HTTP 402, and the agent
treated it like a transient outage — retrying with backoff and reporting "down". An exhausted key
needs a human decision, so it must be named, reported once, and never retried.
"""
from __future__ import annotations

import pytest

from app.ai.providers import AIError, AIHub, classify_failure, is_retryable
from app.core.security import encrypt_secret
from tests.conftest import arun


def _provider(db, name="billprov"):
    from app.db.models import AIModel, AIProvider

    p = AIProvider(name=name, kind="openai_compatible", base_url="https://api.example.test/v1",
                   encrypted_api_key=encrypt_secret("sk-test"), is_enabled=True)
    db.add(p)
    db.commit()
    db.add(AIModel(provider_id=p.id, model_name="model-one", task="analyze", priority=1, is_enabled=True))
    db.commit()
    return p


# --------------------------------------------------------------------------- classification
def test_billing_error_is_named_as_billing():
    text = 'OpenAI-compatible HTTP 402: {"error":{"message":"Insufficient Balance"}}'
    assert classify_failure(text).startswith("اعتبار")
    assert is_retryable(text) is False


def test_auth_error_is_named_as_key_problem():
    text = "OpenAI-compatible HTTP 401: invalid api key"
    assert "کلید API" in classify_failure(text)
    assert is_retryable(text) is False


def test_rate_limit_and_server_errors_stay_retryable():
    assert is_retryable("OpenAI-compatible HTTP 429: Too Many Requests") is True
    assert is_retryable("OpenAI-compatible HTTP 503: upstream busy") is True
    assert "۴۲۹" in classify_failure("HTTP 429 rate limit exceeded")
    assert "در دسترس نبود" in classify_failure("connection timeout")


def test_status_like_numbers_inside_payloads_are_not_misread():
    """A model id or token count of 402/500 must not be reported as a provider outage."""
    text = "model gpt-4-0402 returned 5000 tokens"
    assert classify_failure(text) == text
    assert is_retryable(text) is True


def test_unknown_error_keeps_the_raw_text():
    assert classify_failure("weird upstream reply") == "weird upstream reply"


# --------------------------------------------------------------------------- retry behaviour
def test_exhausted_key_is_not_retried(monkeypatch, db):
    from app.db.models import Notification

    p = _provider(db)
    hub = AIHub(db)
    calls = {"n": 0}

    def boom(provider, model, system, user, api_key, expect_json):
        calls["n"] += 1
        raise AIError('OpenAI-compatible HTTP 402: {"error":{"message":"Insufficient Balance"}}')

    monkeypatch.setattr(hub, "_call_openai_compatible", boom)
    with pytest.raises(AIError):
        arun(hub.complete("analyze", "sys", "user"))

    assert calls["n"] == 1  # one shot, not three with backoff
    db.refresh(p)
    assert p.health_status == "down"
    assert p.last_error.startswith("اعتبار")
    alerts = db.query(Notification).filter(Notification.body.like("%[billing-alert:billprov]%")).count()
    assert alerts == 1


def test_billing_alert_is_not_spammed(monkeypatch, db):
    from app.db.models import Notification

    p = _provider(db)
    hub = AIHub(db)

    def boom(provider, model, system, user, api_key, expect_json):
        raise AIError("OpenAI-compatible HTTP 402: Insufficient Balance")

    monkeypatch.setattr(hub, "_call_openai_compatible", boom)
    for _ in range(3):
        with pytest.raises(AIError):
            arun(hub.complete("analyze", "sys", "user"))

    alerts = db.query(Notification).filter(Notification.body.like("%[billing-alert:billprov]%")).count()
    assert alerts == 1
    db.refresh(p)
    assert p.health_status == "down"


def test_rate_limit_is_retried_then_reported(monkeypatch, db):
    p = _provider(db)
    hub = AIHub(db)
    calls = {"n": 0}
    slept = []

    async def fake_sleep(_):
        slept.append(1)

    def boom(provider, model, system, user, api_key, expect_json):
        calls["n"] += 1
        raise AIError("OpenAI-compatible HTTP 429: Too Many Requests")

    monkeypatch.setattr(hub, "_call_openai_compatible", boom)
    import app.ai.providers as prov

    monkeypatch.setattr(prov.asyncio, "sleep", fake_sleep)
    with pytest.raises(AIError):
        arun(hub.complete("analyze", "sys", "user"))

    assert calls["n"] == 3  # default max_retries=2
    assert slept
    db.refresh(p)
    assert "۴۲۹" in p.last_error


def test_recovered_key_clears_the_error(monkeypatch, db):
    from app.ai.providers import AIResponse

    p = _provider(db)
    hub = AIHub(db)

    def boom(provider, model, system, user, api_key, expect_json):
        raise AIError("OpenAI-compatible HTTP 402: Insufficient Balance")

    monkeypatch.setattr(hub, "_call_openai_compatible", boom)
    with pytest.raises(AIError):
        arun(hub.complete("analyze", "sys", "user"))

    async def ok(provider, model, system, user, api_key, expect_json):
        return AIResponse("خروجی", model.model_name, provider.name, 10, 5)

    monkeypatch.setattr(hub, "_call_openai_compatible", ok)
    resp = arun(hub.complete("analyze", "sys", "user"))
    assert resp.text == "خروجی"
    db.refresh(p)
    assert p.health_status == "healthy"
