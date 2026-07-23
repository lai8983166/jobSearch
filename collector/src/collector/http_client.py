"""Async HTTP client — httpx + tenacity + per-domain rate limiting.

Design (see design.md §Polite Crawling):
- Per-domain concurrency ≤ N (default 2)
- Per-domain request interval ≥ X seconds (default 1s)
- Retry on 5xx + network errors with exponential backoff
- On HTTP 429, back off ≥ 60s
- User-Agent header identifies the collector (not impersonating browsers)
"""

from __future__ import annotations

import asyncio
import os
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

import httpx
import structlog
from tenacity import (
    AsyncRetrying,
    RetryError,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

DEFAULT_USER_AGENT = "JobPostingCollector/0.1 (personal; +contact@example.com)"
DEFAULT_TIMEOUT = 30.0
DEFAULT_PER_DOMAIN_CONCURRENCY = 2
DEFAULT_PER_DOMAIN_INTERVAL = 1.0
DEFAULT_MAX_RETRIES = 3
RATE_LIMIT_BACKOFF_SECONDS = 60.0


def _coerce_backoff(env_var: str | None, default: float) -> float:
    """Allow tests / local dev to shrink the 429 backoff via COLLECTOR_RATE_LIMIT_BACKOFF."""
    if not env_var:
        return default
    try:
        return float(env_var)
    except (TypeError, ValueError):
        return default


RATE_LIMIT_BACKOFF_SECONDS = _coerce_backoff(
    os.environ.get("COLLECTOR_RATE_LIMIT_BACKOFF"), 60.0
)


@dataclass
class _DomainState:
    semaphore: asyncio.Semaphore
    last_request_at: float = 0.0
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


@dataclass
class HttpResponse:
    status_code: int
    headers: Mapping[str, str]
    content: bytes
    url: str

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    def json(self) -> Any:
        import json

        return json.loads(self.text)


class HttpClient:
    """Async HTTP client with rate limiting + retry."""

    def __init__(
        self,
        *,
        user_agent: str = DEFAULT_USER_AGENT,
        timeout: float = DEFAULT_TIMEOUT,
        per_domain_concurrency: int = DEFAULT_PER_DOMAIN_CONCURRENCY,
        per_domain_interval: float = DEFAULT_PER_DOMAIN_INTERVAL,
        max_retries: int = DEFAULT_MAX_RETRIES,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.user_agent = user_agent
        self.timeout = timeout
        self.per_domain_concurrency = per_domain_concurrency
        self.per_domain_interval = per_domain_interval
        self.max_retries = max_retries
        self._client = client or httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": user_agent},
            http2=True,
        )
        self._domains: dict[str, _DomainState] = defaultdict(
            lambda: _DomainState(semaphore=asyncio.Semaphore(self.per_domain_concurrency))
        )
        self._log = structlog.get_logger("http_client")

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> HttpClient:
        return self

    async def __aexit__(self, *_exc) -> None:
        await self.aclose()

    async def get(self, url: str, **kw) -> HttpResponse:
        return await self._request_with_retry("GET", url, **kw)

    async def post(self, url: str, **kw) -> HttpResponse:
        return await self._request_with_retry("POST", url, **kw)

    async def _request_with_retry(self, method: str, url: str, **kw) -> HttpResponse:
        domain = _domain_of(url)
        state = self._domains[domain]

        async def _do_request() -> HttpResponse:
            async with state.semaphore:
                await self._respect_interval(state)
                resp = await self._client.request(method, url, **kw)
                if resp.status_code == 429:
                    await self._log_retry_after(domain)
                    raise RateLimitError(domain=domain)
                if resp.status_code >= 500:
                    raise TransientHttpError(f"{resp.status_code} for {url}")
                return _to_response(resp)

        try:
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(self.max_retries),
                wait=wait_exponential_jitter(initial=1, max=30),
                retry=retry_if_exception_type(
                    (TransientHttpError, RateLimitError, httpx.TransportError)
                ),
                reraise=True,
            ):
                with attempt:
                    return await _do_request()
        except RetryError as e:  # pragma: no cover — reraise=True above means we don't reach here
            raise e
        return _to_response_dummy()  # pragma: no cover — unreachable

    async def _respect_interval(self, state: _DomainState) -> None:
        async with state.lock:
            now = asyncio.get_event_loop().time()
            wait = self.per_domain_interval - (now - state.last_request_at)
            if wait > 0:
                await asyncio.sleep(wait)
            state.last_request_at = asyncio.get_event_loop().time()

    async def _log_retry_after(self, domain: str) -> None:
        self._log.warning("rate_limited", domain=domain, backoff=RATE_LIMIT_BACKOFF_SECONDS)
        await asyncio.sleep(RATE_LIMIT_BACKOFF_SECONDS)


class TransientHttpError(Exception):
    """Retryable HTTP error (5xx / network)."""


class RateLimitError(Exception):
    """HTTP 429 — back off significantly."""

    def __init__(self, domain: str) -> None:
        super().__init__(f"rate limited on {domain}")
        self.domain = domain


def _domain_of(url: str) -> str:
    from urllib.parse import urlparse

    p = urlparse(url)
    return p.netloc.lower()


def _to_response(resp: httpx.Response) -> HttpResponse:
    return HttpResponse(
        status_code=resp.status_code,
        headers=dict(resp.headers),
        content=resp.content,
        url=str(resp.url),
    )


def _to_response_dummy() -> HttpResponse:  # pragma: no cover
    raise RuntimeError("retry exhausted without raising")
