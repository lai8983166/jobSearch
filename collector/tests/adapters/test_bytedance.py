"""ByteDance adapter tests — synthetic fixture (live API needs msToken)."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from collector.adapters.self_built.bytedance import BytedanceAdapter
from collector.http_client import HttpClient

SAMPLE_RESPONSE: dict[str, Any] = {
    "code": 0,
    "data": {
        "count": 2,
        "job_post_list": [
            {
                "id": "bd-1",
                "title": "Java 后端工程师",
                "city_name": "北京",
                "recruit_channel_name": "社会招聘",
                "create_time": 1710489600,
                "description": "负责服务端开发",
            },
            {
                "id": "bd-2",
                "title": "算法工程师",
                "city_name": "北京",
                "create_time": 1710489600,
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
    adapter = BytedanceAdapter(company_id=1, adapter_config={}, http_client=_client(SAMPLE_RESPONSE))
    postings = [p async for p in adapter.fetch_job_listings(location_filter=None)]
    assert len(postings) == 2
    assert postings[0].title == "Java 后端工程师"
    assert postings[0].location == "北京"
    assert postings[0].job_id_on_site == "bd-1"
    assert "experienced/position/bd-1" in postings[0].url


@pytest.mark.asyncio
async def test_post_body_includes_recruit_type():
    captured: dict = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(req.content)
        return httpx.Response(200, json={"code": 0, "data": {"count": 0, "job_post_list": []}})

    adapter = BytedanceAdapter(
        company_id=1,
        adapter_config={},
        http_client=HttpClient(
            client=httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"UA": "x"}),
            per_domain_interval=0.0,
        ),
    )
    _ = [p async for p in adapter.fetch_job_listings()]
    assert captured["body"]["recruitment_type"] == "social"
    assert captured["body"]["page_no"] == 1
