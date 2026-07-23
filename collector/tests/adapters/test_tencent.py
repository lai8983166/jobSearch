"""Tencent adapter tests — synthetic fixture based on verified live response."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from collector.adapters.self_built.tencent import TencentAdapter
from collector.http_client import HttpClient

SAMPLE_RESPONSE: dict[str, Any] = {
    "Code": 200,
    "Data": {
        "Count": 2,
        "Posts": [
            {
                "PostId": "1001",
                "RecruitPostName": "Java 后端工程师",
                "LocationName": "北京",
                "BGName": "CSIG",
                "CategoryName": "技术",
                "Responsibility": "负责...",
                "LastUpdateTime": "2024年07月15日",
                "PostURL": "https://careers.tencent.com/jobdesc.html?postId=1001",
                "RequireWorkYearsName": "3年以上",
            },
            {
                "PostId": "1002",
                "RecruitPostName": "算法工程师",
                "LocationName": "北京",
                "BGName": "AI Lab",
                "LastUpdateTime": "2024-07-10",
            },
        ],
    },
}


def _client(response_body: dict, status: int = 200) -> HttpClient:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=response_body)
    return HttpClient(
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"UA": "x"}),
        per_domain_interval=0.0,
    )


@pytest.fixture
def adapter():
    return TencentAdapter(company_id=1, adapter_config={}, http_client=_client(SAMPLE_RESPONSE))


@pytest.mark.asyncio
async def test_fetch_listings(adapter):
    postings = [p async for p in adapter.fetch_job_listings(location_filter=None)]
    assert len(postings) == 2
    assert postings[0].title == "Java 后端工程师"
    assert postings[0].department == "CSIG"
    assert postings[0].location == "北京"
    assert postings[0].raw_published_at == "2024年07月15日"
    assert postings[0].job_id_on_site == "1001"
    assert "postId=1001" in postings[0].url


@pytest.mark.asyncio
async def test_location_filter_in_params():
    captured: dict = {}

    def handler(req: httpx.Request) -> httpx.Response:
        from urllib.parse import parse_qs, urlparse
        q = parse_qs(urlparse(str(req.url)).query)
        captured.update(q)
        return httpx.Response(200, json={"Code": 200, "Data": {"Count": 0, "Posts": []}})

    adapter = TencentAdapter(
        company_id=1,
        adapter_config={},
        http_client=HttpClient(
            client=httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"UA": "x"}),
            per_domain_interval=0.0,
        ),
    )
    _ = [p async for p in adapter.fetch_job_listings(location_filter="北京")]
    assert captured["location"] == ["北京"]


@pytest.mark.asyncio
async def test_pagination():
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        from urllib.parse import parse_qs, urlparse
        calls["n"] += 1
        page = int(parse_qs(urlparse(str(req.url)).query)["pageIndex"][0])
        if page == 1:
            return httpx.Response(200, json={"Code": 200, "Data": {"Count": 3, "Posts": [
                {"PostId": "1"}, {"PostId": "2"}
            ]}})
        return httpx.Response(200, json={"Code": 200, "Data": {"Count": 3, "Posts": [
            {"PostId": "3"}
        ]}})

    adapter = TencentAdapter(
        company_id=1,
        adapter_config={"page_size": 2},
        http_client=HttpClient(
            client=httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"UA": "x"}),
            per_domain_interval=0.0,
        ),
    )
    postings = [p async for p in adapter.fetch_job_listings(location_filter=None)]
    assert len(postings) == 3
    assert calls["n"] == 2


@pytest.mark.asyncio
async def test_error_code_breaks_loop():
    adapter = TencentAdapter(
        company_id=1,
        adapter_config={},
        http_client=_client({"Code": 500, "Data": {}}),
    )
    postings = [p async for p in adapter.fetch_job_listings()]
    assert len(postings) == 0
