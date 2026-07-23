"""HttpClient tests — uses httpx.MockTransport for deterministic I/O."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from collector.http_client import (
    HttpClient,
    RateLimitError,
)


def _client(transport: httpx.MockTransport, **kw) -> HttpClient:
    """Build an HttpClient backed by a mock transport.

    Default to zero per-domain interval for speed; tests can override.
    """
    async_client = httpx.AsyncClient(
        transport=transport,
        headers={"User-Agent": "test"},
        follow_redirects=True,
    )
    kw.setdefault("per_domain_interval", 0.0)
    return HttpClient(client=async_client, **kw)


@pytest.mark.asyncio
async def test_get_success():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": True})

    transport = httpx.MockTransport(handler)
    async with _client(transport) as c:
        r = await c.get("https://jobs.example.com/list")
        assert r.status_code == 200
        assert r.json() == {"ok": True}


@pytest.mark.asyncio
async def test_retry_on_5xx_then_succeed():
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(500, text="boom")
        return httpx.Response(200, json={"ok": True})

    transport = httpx.MockTransport(handler)
    async with _client(transport, max_retries=3) as c:
        r = await c.get("https://jobs.example.com/x")
        assert r.status_code == 200
    assert calls["n"] == 3


@pytest.mark.asyncio
async def test_429_raises_rate_limit():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(429)

    transport = httpx.MockTransport(handler)
    async with _client(transport, max_retries=2) as c:
        with pytest.raises(RateLimitError):
            await c.get("https://jobs.example.com/x")


@pytest.mark.asyncio
async def test_post_sends_body():
    captured = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured["body"] = req.content
        return httpx.Response(200, json={"echo": True})

    transport = httpx.MockTransport(handler)
    async with _client(transport) as c:
        r = await c.post("https://jobs.example.com/x", json={"q": "java"})
        assert r.status_code == 200
    assert b'"q"' in captured["body"]


@pytest.mark.asyncio
async def test_concurrent_requests_serialized_per_domain():
    """Two concurrent requests to same domain serialize via semaphore."""
    timestamps = []

    def handler(req: httpx.Request) -> httpx.Response:
        timestamps.append(asyncio.get_event_loop().time())
        return httpx.Response(200, json={})

    transport = httpx.MockTransport(handler)
    # Force per-domain interval > 0
    async with _client(transport, per_domain_interval=0.1) as c:
        await asyncio.gather(
            c.get("https://jobs.example.com/a"),
            c.get("https://jobs.example.com/b"),
        )
    # Two requests, second should be ≥ 0.1s after first.
    assert len(timestamps) == 2
    assert timestamps[1] - timestamps[0] >= 0.09
