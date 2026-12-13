"""Shared HTTP helpers: async httpx client, timeouts, and tenacity retries with backoff."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import httpx
from tenacity import (
    AsyncRetrying,
    before_sleep_log,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

logger = logging.getLogger(__name__)

RETRYABLE_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504})
USER_AGENT = "saans-aq-forecaster/0.1"

Params = Mapping[str, str | int | float]


class RetryableHTTPError(Exception):
    """A transient HTTP status (timeouts, rate limits, 5xx) that is worth retrying."""

    def __init__(self, response: httpx.Response) -> None:
        super().__init__(f"HTTP {response.status_code} from {response.request.url.host}")
        self.response = response


@dataclass(frozen=True)
class RetryPolicy:
    attempts: int = 6
    initial_wait_s: float = 2.0
    max_wait_s: float = 60.0


def make_http_client(timeout_s: float = 60.0) -> httpx.AsyncClient:
    """One AsyncClient per job; reuse it across requests for connection pooling."""
    timeout = httpx.Timeout(timeout_s, connect=15.0)
    return httpx.AsyncClient(
        timeout=timeout, headers={"User-Agent": USER_AGENT}, follow_redirects=True
    )


def _check(response: httpx.Response) -> httpx.Response:
    if response.status_code in RETRYABLE_STATUS:
        raise RetryableHTTPError(response)
    response.raise_for_status()
    return response


async def get_with_retry(
    http: httpx.AsyncClient,
    url: str,
    *,
    params: Params | None = None,
    headers: Mapping[str, str] | None = None,
    retry: RetryPolicy = RetryPolicy(),
) -> httpx.Response:
    """GET with exponential backoff on network errors and transient HTTP statuses."""
    retrying = AsyncRetrying(
        stop=stop_after_attempt(retry.attempts),
        wait=wait_exponential_jitter(
            multiplier=retry.initial_wait_s,
            max=retry.max_wait_s,
            jitter=min(1.0, retry.initial_wait_s),
        ),
        retry=retry_if_exception_type((httpx.TransportError, RetryableHTTPError)),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    async for attempt in retrying:
        with attempt:
            response = await http.get(url, params=params, headers=headers)
            return _check(response)
    raise AssertionError("unreachable")  # pragma: no cover


async def get_json(
    http: httpx.AsyncClient,
    url: str,
    *,
    params: Params | None = None,
    headers: Mapping[str, str] | None = None,
    retry: RetryPolicy = RetryPolicy(),
) -> Any:
    response = await get_with_retry(http, url, params=params, headers=headers, retry=retry)
    return response.json()
