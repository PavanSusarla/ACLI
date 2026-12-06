"""Server-side Cloudflare Turnstile verification for public form submissions."""

from typing import Any

import httpx

from acli.core.config import get_settings
from acli.core.errors import AuthorizationError, ExternalServiceError

_SITEVERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
_MAX_TOKEN_LENGTH = 2048


async def verify_website_form_bot_challenge(token: str | None) -> None:
    """Validate a challenge token and enforce configured hostname/action policy."""
    settings = get_settings()
    if not settings.bot_protection_enabled:
        return
    if not token or len(token) > _MAX_TOKEN_LENGTH:
        raise AuthorizationError(message="A valid bot challenge is required")

    timeout = httpx.Timeout(5.0, connect=2.0)
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
            response = await client.post(
                _SITEVERIFY_URL,
                json={"secret": settings.turnstile_secret_key, "response": token},
            )
            response.raise_for_status()
            result: Any = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ExternalServiceError(
            message="Bot verification service is unavailable", status_code=503
        ) from exc

    if not isinstance(result, dict) or result.get("success") is not True:
        raise AuthorizationError(message="Bot challenge verification failed")

    hostnames = {
        hostname.strip().lower().rstrip(".")
        for hostname in settings.turnstile_expected_hostnames.split(",")
        if hostname.strip()
    }
    returned_hostname = result.get("hostname")
    if (
        not isinstance(returned_hostname, str)
        or returned_hostname.lower().rstrip(".") not in hostnames
    ):
        raise AuthorizationError(message="Bot challenge verification failed")
    if result.get("action") != settings.turnstile_expected_action:
        raise AuthorizationError(message="Bot challenge verification failed")
