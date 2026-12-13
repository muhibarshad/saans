"""Signed tokens for confirm / unsubscribe links (itsdangerous, keyed by APP_SECRET_KEY)."""

from __future__ import annotations

from itsdangerous import BadSignature, URLSafeTimedSerializer

from saans_core.settings import Settings

CONFIRM_MAX_AGE_S = 7 * 24 * 3600


class InvalidTokenError(ValueError):
    pass


def _serializer(settings: Settings, purpose: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(
        settings.app_secret_key.get_secret_value(), salt=f"saans-{purpose}"
    )


def make_token(settings: Settings, purpose: str, subscription_id: int) -> str:
    return str(_serializer(settings, purpose).dumps({"id": subscription_id}))


def read_token(settings: Settings, purpose: str, token: str, max_age: int | None = None) -> int:
    try:
        data = _serializer(settings, purpose).loads(token, max_age=max_age)
    except BadSignature as exc:
        raise InvalidTokenError("invalid or expired link") from exc
    if not isinstance(data, dict) or not isinstance(data.get("id"), int):
        raise InvalidTokenError("malformed token")
    return int(data["id"])
