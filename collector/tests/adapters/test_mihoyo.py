"""miHoYo adapter tests — based on verified live response shape."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from collector.adapters.self_built.mihoyo import MihoyoAdapter
from collector.http_client import HttpClient

SAMPLE_RESPONSE: dict[str, Any] = {
    "code": 0,
    "message": "",
    "data": {
        "total": 2,
        "pageNo": 1,
        "pageSize": 20,
        "list": [
            {
                "id": 9033,
                "title": "图形渲染-资深图形",
                "addressDetailList": [{"addressId": "13", "addressDetail": "北京"}],
                "competencyType": "程序&技术类",
                "jobNature": "全职",
                "projectName": "日常招聘",
                "tagList": [],
                "jobSummary": "负责渲染管线优化",
            },
            {
                "id": 9034,
                "title": "前端工程师",
                "addressDetailList": [{"addressId": "8", "addressDetail": "上海"}],
                "competencyType": "程序&技术类",
                "jobNature": "全职",
                "projectName": "日常招聘",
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


@pytest.fixture
def adapter():
    return MihoyoAdapter(company_id=1, adapter_config={}, http_client=_client(SAMPLE_RESPONSE))


@pytest.mark.asyncio
async def test_fetch_listings_without_city_filter(adapter):
    postings = [p async for p in adapter.fetch_job_listings(location_filter=None)]
    assert len(postings) == 2
    assert postings[0].title == "图形渲染-资深图形"
    assert postings[0].location == "北京"
    assert postings[0].department == "程序&技术类"
    assert postings[0].recruitment_type == "social"
    assert postings[0].job_id_on_site == "9033"
    assert "position/9033" in postings[0].url


@pytest.mark.asyncio
async def test_city_filter_at_fetch_layer():
    adapter = MihoyoAdapter(company_id=1, adapter_config={}, http_client=_client(SAMPLE_RESPONSE))
    postings = [p async for p in adapter.fetch_job_listings(location_filter="北京")]
    assert len(postings) == 1
    assert postings[0].location == "北京"


@pytest.mark.asyncio
async def test_request_body_shape():
    captured: dict = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(req.content)
        return httpx.Response(200, json={"code": 0, "data": {"total": 0, "list": []}})

    adapter = MihoyoAdapter(
        company_id=1,
        adapter_config={},
        http_client=HttpClient(
            client=httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"UA": "x"}),
            per_domain_interval=0.0,
        ),
    )
    _ = [p async for p in adapter.fetch_job_listings()]
    assert captured["body"] == {
        "pageNo": 1, "pageSize": 20, "channelDetailIds": [1], "hireType": 0
    }


@pytest.mark.asyncio
async def test_pagination():
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        body = json.loads(req.content)
        page = body["pageNo"]
        if page == 1:
            return httpx.Response(200, json={"code": 0, "data": {
                "total": 3, "list": [
                    {"id": "1", "title": "a", "addressDetailList": [{"addressDetail": "北京"}]},
                    {"id": "2", "title": "b", "addressDetailList": [{"addressDetail": "北京"}]},
                ]
            }})
        return httpx.Response(200, json={"code": 0, "data": {"total": 3, "list": [
            {"id": "3", "title": "c", "addressDetailList": [{"addressDetail": "北京"}]},
        ]}})

    adapter = MihoyoAdapter(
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
    adapter = MihoyoAdapter(
        company_id=1,
        adapter_config={},
        http_client=_client({"code": -3, "message": "未登录"}),
    )
    postings = [p async for p in adapter.fetch_job_listings()]
    assert len(postings) == 0
