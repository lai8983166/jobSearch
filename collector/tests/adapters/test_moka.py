"""Moka adapter tests — synthetic fixtures for both observed response shapes."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from collector.adapters.platforms.moka import MokaAdapter
from collector.http_client import HttpClient

PATTERN_A_RESPONSE: dict[str, Any] = {
    "totalCount": 2,
    "data": [
        {
            "id": "moka-1",
            "title": "Java 后端工程师",
            "department": "技术部",
            "city": "北京",
            "publishDate": "2024-07-15T08:00:00",
            "jobType": "全职",
            "workExperience": "3-5年",
            "educationLevel": "本科",
        },
        {
            "id": "moka-2",
            "title": "前端工程师",
            "department": "前端组",
            "city": "北京",
            "createTime": "2024-07-10",
        },
    ],
}


def _client(response_body: dict[str, Any], status: int = 200) -> HttpClient:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=response_body)
    return HttpClient(
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"UA": "x"}),
        per_domain_interval=0.0,
    )


@pytest.fixture
def adapter():
    return MokaAdapter(
        company_id=1,
        adapter_config={"slug": "testcompany"},
        http_client=_client(PATTERN_A_RESPONSE),
    )


@pytest.mark.asyncio
async def test_fetch_listings_pattern_a(adapter):
    postings = [p async for p in adapter.fetch_job_listings(location_filter=None)]
    assert len(postings) == 2
    assert postings[0].title == "Java 后端工程师"
    assert postings[0].department == "技术部"
    assert postings[0].location == "北京"
    assert postings[0].raw_published_at == "2024-07-15T08:00:00"
    assert postings[0].job_id_on_site == "moka-1"


@pytest.mark.asyncio
async def test_city_filter_in_body():
    captured: dict = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(req.content)
        return httpx.Response(200, json={"totalCount": 0, "data": []})

    adapter = MokaAdapter(
        company_id=1,
        adapter_config={"slug": "x"},
        http_client=HttpClient(
            client=httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"UA": "x"}),
            per_domain_interval=0.0,
        ),
    )
    _ = [p async for p in adapter.fetch_job_listings(location_filter="北京")]
    assert captured["body"]["city"] == "北京"


@pytest.mark.asyncio
async def test_pattern_b_response_shape():
    """Pattern B response may use 'list' instead of 'data'."""
    body = {"totalCount": 1, "list": [{"id": 99, "title": "Go 工程师", "city": "北京"}]}

    adapter = MokaAdapter(
        company_id=1,
        adapter_config={"slug": "x", "api_pattern": "B"},
        http_client=_client(body),
    )
    postings = [p async for p in adapter.fetch_job_listings()]
    assert len(postings) == 1
    assert postings[0].title == "Go 工程师"


@pytest.mark.asyncio
async def test_pagination():
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        body = json.loads(req.content)
        page = body["page"]
        # total 3, page_size 2 → 2 requests
        if page == 1:
            return httpx.Response(200, json={"totalCount": 3, "data": [
                {"id": "1", "title": "j1"}, {"id": "2", "title": "j2"}
            ]})
        return httpx.Response(200, json={"totalCount": 3, "data": [
            {"id": "3", "title": "j3"}
        ]})

    adapter = MokaAdapter(
        company_id=1,
        adapter_config={"slug": "x", "page_size": 2},
        http_client=HttpClient(
            client=httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"UA": "x"}),
            per_domain_interval=0.0,
        ),
    )
    postings = [p async for p in adapter.fetch_job_listings(location_filter=None)]
    assert len(postings) == 3
    assert calls["n"] == 2


def test_missing_slug_raises():
    with pytest.raises(ValueError, match="slug"):
        MokaAdapter(company_id=1, adapter_config={})


@pytest.mark.asyncio
async def test_empty_response_breaks_loop():
    adapter = MokaAdapter(
        company_id=1,
        adapter_config={"slug": "x"},
        http_client=_client({"totalCount": 0, "data": []}),
    )
    postings = [p async for p in adapter.fetch_job_listings()]
    assert len(postings) == 0
