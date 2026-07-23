"""Feishu Recruit adapter tests."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from collector.adapters.platforms.feishu_recruit import FeishuRecruitAdapter
from collector.http_client import HttpClient

SAMPLE_RESPONSE: dict[str, Any] = {
    "code": 0,
    "data": {
        "total": 2,
        "job_list": [
            {
                "id": "fs-1",
                "title": "Java 后端工程师",
                "department": "服务端",
                "city": "北京",
                "publish_time": "2024-07-15",
                "job_type": "全职",
                "experience": "3-5年",
            },
            {
                "id": "fs-2",
                "title": "算法工程师",
                "department": "推荐算法",
                "city": "北京",
                "update_time": "2024-07-10T12:00:00Z",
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
    return FeishuRecruitAdapter(
        company_id=1,
        adapter_config={"slug": "testco"},
        http_client=_client(SAMPLE_RESPONSE),
    )


@pytest.mark.asyncio
async def test_fetch_listings(adapter):
    postings = [p async for p in adapter.fetch_job_listings(location_filter=None)]
    assert len(postings) == 2
    assert postings[0].title == "Java 后端工程师"
    assert postings[0].department == "服务端"
    assert postings[0].raw_published_at == "2024-07-15"
    assert postings[0].job_id_on_site == "fs-1"
    assert postings[0].url == "https://jobs.feishu.cn/testco/job/fs-1"


@pytest.mark.asyncio
async def test_city_filter_in_body():
    captured: dict = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(req.content)
        return httpx.Response(200, json={"code": 0, "data": {"total": 0, "job_list": []}})

    adapter = FeishuRecruitAdapter(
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
async def test_token_in_url():
    adapter = FeishuRecruitAdapter(
        company_id=1,
        adapter_config={"slug": "x", "token": "abc123"},
        http_client=_client({"code": 0, "data": {"total": 0, "job_list": []}}),
    )
    captured: dict = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured["url"] = str(req.url)
        return httpx.Response(200, json={"code": 0, "data": {"total": 0, "job_list": []}})

    adapter._http = HttpClient(
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"UA": "x"}),
        per_domain_interval=0.0,
    )
    _ = [p async for p in adapter.fetch_job_listings()]
    assert "token=abc123" in captured["url"]


@pytest.mark.asyncio
async def test_pagination():
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        body = json.loads(req.content)
        page = body["page_no"]
        if page == 1:
            return httpx.Response(200, json={"code": 0, "data": {"total": 3, "job_list": [
                {"id": "1", "title": "a"}, {"id": "2", "title": "b"}
            ]}})
        return httpx.Response(200, json={"code": 0, "data": {"total": 3, "job_list": [
            {"id": "3", "title": "c"}
        ]}})

    adapter = FeishuRecruitAdapter(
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
        FeishuRecruitAdapter(company_id=1, adapter_config={})
