"""Baidu adapter tests — synthetic fixture."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from collector.adapters.self_built.baidu import BaiduAdapter
from collector.http_client import HttpClient

SAMPLE_RESPONSE: dict[str, Any] = {
    "status": "success",
    "data": {
        "total": 2,
        "list": [
            {
                "postId": "bd-1",
                "name": "Java 工程师",
                "workPlace": "北京",
                "publishDate": "2024-07-15",
                "serviceCondition": "负责...",
            },
            {
                "postId": "bd-2",
                "name": "Python 工程师",
                "workPlace": "北京",
            },
        ],
    },
}


def _client(body: dict) -> HttpClient:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=body)
    return HttpClient(
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"UA": "x"}),
        per_domain_interval=0.0,
    )


@pytest.mark.asyncio
async def test_fetch_listings():
    adapter = BaiduAdapter(company_id=1, adapter_config={}, http_client=_client(SAMPLE_RESPONSE))
    postings = [p async for p in adapter.fetch_job_listings(location_filter=None)]
    assert len(postings) == 2
    assert postings[0].title == "Java 工程师"
    assert postings[0].location == "北京"
    assert postings[0].raw_published_at == "2024-07-15"


@pytest.mark.asyncio
async def test_status_fail_breaks():
    adapter = BaiduAdapter(
        company_id=1,
        adapter_config={},
        http_client=_client({"status": "fail", "message": "error"}),
    )
    postings = [p async for p in adapter.fetch_job_listings()]
    assert len(postings) == 0
