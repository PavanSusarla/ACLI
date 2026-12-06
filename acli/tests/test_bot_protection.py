"""Server-side bot challenge validation tests."""

import asyncio
from types import SimpleNamespace

import httpx
import pytest

import acli.security.bot_protection as bot_protection
from acli.core.errors import AuthorizationError, ExternalServiceError


class FakeResponse:
    def __init__(self, result):
        self._result = result

    def raise_for_status(self):
        return None

    def json(self):
        return self._result


class FakeClient:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.request = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def post(self, url, **kwargs):
        self.request = (url, kwargs)
        if self.error:
            raise self.error
        return self.response


def _enabled_settings():
    return SimpleNamespace(
        bot_protection_enabled=True,
        turnstile_secret_key="test-secret-value",
        turnstile_expected_hostnames="forms.example, www.forms.example",
        turnstile_expected_action="website_form",
    )


def test_turnstile_success_checks_hostname_and_action(monkeypatch):
    client = FakeClient(
        response=FakeResponse(
            {"success": True, "hostname": "forms.example", "action": "website_form"}
        )
    )
    monkeypatch.setattr(bot_protection, "get_settings", _enabled_settings)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **_kwargs: client)

    asyncio.run(bot_protection.verify_website_form_bot_challenge("one-time-token"))

    url, request = client.request
    assert url == "https://challenges.cloudflare.com/turnstile/v0/siteverify"
    assert request["json"] == {
        "secret": "test-secret-value",
        "response": "one-time-token",
    }


@pytest.mark.parametrize(
    "result",
    [
        {"success": False, "error-codes": ["invalid-input-response"]},
        {"success": True, "hostname": "attacker.example", "action": "website_form"},
        {"success": True, "hostname": "forms.example", "action": "login"},
    ],
)
def test_turnstile_rejects_failed_or_mismatched_result(monkeypatch, result):
    monkeypatch.setattr(bot_protection, "get_settings", _enabled_settings)
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **_kwargs: FakeClient(response=FakeResponse(result)),
    )

    with pytest.raises(AuthorizationError):
        asyncio.run(bot_protection.verify_website_form_bot_challenge("one-time-token"))


def test_turnstile_service_failure_fails_closed(monkeypatch):
    monkeypatch.setattr(bot_protection, "get_settings", _enabled_settings)
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **_kwargs: FakeClient(error=httpx.ConnectError("offline")),
    )

    with pytest.raises(ExternalServiceError) as exc_info:
        asyncio.run(bot_protection.verify_website_form_bot_challenge("one-time-token"))
    assert exc_info.value.status_code == 503


def test_turnstile_requires_token_when_enabled(monkeypatch):
    monkeypatch.setattr(bot_protection, "get_settings", _enabled_settings)

    with pytest.raises(AuthorizationError):
        asyncio.run(bot_protection.verify_website_form_bot_challenge(None))
