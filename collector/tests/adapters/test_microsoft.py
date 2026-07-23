"""Microsoft PCS adapter tests — synthetic fixture based on verified response."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from collector.adapters.self_built.microsoft import MicrosoftAdapter
from collector.http_client import HttpClient

SAMPLE_RESPONSE: dict[str, Any] = {
    "status": 200,
    "data": {
        "count": 2,
        "positions": [
            {
                "id": 1970393556939072,
                "displayJobId": "200044119",
                "name": "Software Engineer II - Voice Agent",
                "locations": ["China, Beijing, Beijing"],
                "standardizedLocations": ["Beijing, Beijing, CN"],
                "postedTs": 1784298852,
                "department": "Software Engineering",
                "positionUrl": "/careers/job/1970393556939072",
            },
            {
                "id": 1970393556939073,
                "name": "Senior Software Engineer",
                "locations": ["China, Shanghai, Shanghai"],
                "postedTs": 1784201929,
                "department": "Software Engineering",
                "positionUrl": "/careers/job/1970393556939073",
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
    return MicrosoftAdapter(company_id=1, adapter_config={}, http_client=_client(SAMPLE_RESPONSE))


@pytest.mark.asyncio
async def test_fetch_listings(adapter):
    postings = [p async for p in adapter.fetch_job_listings(location_filter=None)]
    assert len(postings) == 2
    assert postings[0].title == "Software Engineer II - Voice Agent"
    # Location is translated: "China, Beijing, Beijing (北京)" for post-filter compat
    assert "北京" in postings[0].location
    assert postings[0].department == "Software Engineering"
    assert postings[0].raw_published_at == "1784298852"
    assert postings[0].job_id_on_site == "1970393556939072"
    assert "careers/job/1970393556939072" in postings[0].url


@pytest.mark.asyncio
async def test_beijing_filter_maps_to_english():
    captured: dict = {}

    def handler(req: httpx.Request) -> httpx.Response:
        from urllib.parse import parse_qs, urlparse
        q = parse_qs(urlparse(str(req.url)).query)
        captured.update(q)
        return httpx.Response(200, json={"status": 200, "data": {"count": 0, "positions": []}})

    adapter = MicrosoftAdapter(
        company_id=1,
        adapter_config={},
        http_client=HttpClient(
            client=httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"UA": "x"}),
            per_domain_interval=0.0,
        ),
    )
    _ = [p async for p in adapter.fetch_job_listings(location_filter="北京")]
    assert captured["location"] == ["Beijing"]


@pytest.mark.asyncio
async def test_pagination():
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        from urllib.parse import parse_qs, urlparse
        calls["n"] += 1
        start = int(parse_qs(urlparse(str(req.url)).query)["start"][0])
        if start == 0:
            return httpx.Response(200, json={"status": 200, "data": {
                "count": 3, "positions": [
                    {"id": 1, "name": "a", "postedTs": 1700000000},
                    {"id": 2, "name": "b", "postedTs": 1700000000},
                ]
            }})
        return httpx.Response(200, json={"status": 200, "data": {
            "count": 3, "positions": [
                {"id": 3, "name": "c", "postedTs": 1700000000},
            ]
        }})

    adapter = MicrosoftAdapter(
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
async def test_error_status_breaks():
    adapter = MicrosoftAdapter(
        company_id=1,
        adapter_config={},
        http_client=_client({"status": 500, "error": {"message": "x"}}),
    )
    postings = [p async for p in adapter.fetch_job_listings()]
    assert len(postings) == 0


def test_location_mapping():
    from collector.adapters.self_built.microsoft import _map_location
    assert _map_location("北京") == "Beijing"
    assert _map_location("上海") == "Shanghai"
    assert _map_location("Shenzhen") == "Shenzhen"  # already English
    assert _map_location(None) == ""
