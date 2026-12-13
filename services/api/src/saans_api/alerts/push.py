"""Web Push (VAPID) via pywebpush. Expired subscriptions (404/410) are deleted."""

from __future__ import annotations

import base64
import json
import logging
from dataclasses import dataclass
from typing import Any, Literal

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pywebpush import WebPushException, webpush

from saans_core.settings import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PushResult:
    status: Literal["sent", "gone", "failed", "dry-run"]
    error: str | None = None


def generate_vapid_keys() -> tuple[str, str]:
    """(public key, private key) as URL-safe base64, the format browsers and pywebpush use."""
    key = ec.generate_private_key(ec.SECP256R1())
    priv = key.private_numbers().private_value.to_bytes(32, "big")
    pub = key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )

    def b64(b: bytes) -> str:
        return base64.urlsafe_b64encode(b).rstrip(b"=").decode()

    return b64(pub), b64(priv)


def send_push(
    settings: Settings, endpoint: str, p256dh: str, auth: str, payload: dict[str, Any]
) -> PushResult:
    if not settings.vapid_private_key or not settings.vapid_public_key:
        logger.info("VAPID keys not configured; push to %s skipped", endpoint[:40])
        return PushResult("dry-run")
    try:
        webpush(
            subscription_info={"endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth}},
            data=json.dumps(payload, ensure_ascii=False),
            vapid_private_key=settings.vapid_private_key.get_secret_value(),
            vapid_claims={"sub": settings.vapid_subject},
            ttl=3600,
        )
    except WebPushException as exc:
        code = getattr(exc.response, "status_code", None)
        if code in (404, 410):
            return PushResult("gone", f"HTTP {code}")
        logger.warning("push failed: %s", exc)
        return PushResult("failed", str(exc)[:500])
    return PushResult("sent")
