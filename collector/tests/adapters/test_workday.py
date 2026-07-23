"""Workday adapter tests — synthetic fixture based on documented API response."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from collector.adapters.platforms.workday import WorkdayAdapter
from collector.http_client import HttpClient

SAMPLE_LIST_RESPONSE: dict[str, Any] = {
    "total": 2,
    "jobPostings": [
        {
            "title": "Senior Software Engineer",
            "externalPath": "/Senior-Software-Engineer_R12345",
            "postedOn": "2024-07-15",
            "locationsText": "Beijing, China",
            "jobType": "Full-time",
            "bulletField": [{"name": "Experience", "value": "5+ years"}],
        },
        {
            "title": "Frontend Engineer",
            "externalPath": "/Frontend-Engineer_R67890",
            "postedOn": "2024-07-10",
            "postedOnLabel": "Posted On:",
            "locationsText": "Shanghai, China",
            "jobType": "Full-time",
        },
    ],
}


def _client_with_response(response_body: dict, status: int = 200) -> HttpClient:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=response_body)
    return HttpClient(
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"UA": "x"}),
        per_domain_interval=0.0,
    )


@pytest.fixture
def adapter():
    return WorkdayAdapter(
        company_id=1,
        adapter_config={
            "tenant": "test",
            "app": "TestCareers",
            "base_domain": "careers.example.com",
        },
        http_client=_client_with_response(SAMPLE_LIST_RESPONSE),
    )


@pytest.mark.asyncio
async def test_fetch_listings_yields_postings(adapter):
    postings = [p async for p in adapter.fetch_job_listings(location_filter=None)]
    assert len(postings) == 2
    assert postings[0].title == "Senior Software Engineer"
    assert postings[0].location == "Beijing, China"
    assert postings[0].raw_published_at == "2024-07-15"
    assert postings[0].job_id_on_site == "/Senior-Software-Engineer_R12345"
    assert postings[0].url == (
        "https://careers.example.com/test/TestCareers/Senior-Software-Engineer_R12345"
    )


@pytest.mark.asyncio
async def test_fetch_listings_uses_search_text_for_city():
    """Workday locations facet requires tenant-specific IDs; we use searchText instead."""
    captured: dict = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(req.content)
        return httpx.Response(200, json={"total": 0, "jobPostings": []})

    adapter = WorkdayAdapter(
        company_id=1,
        adapter_config={"tenant": "t", "app": "a", "base_domain": "x.com"},
        http_client=HttpClient(
            client=httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"UA": "x"}),
            per_domain_interval=0.0,
        ),
    )
    _ = [p async for p in adapter.fetch_job_listings(location_filter="北京")]
    assert captured["body"]["searchText"] == "Beijing"
    assert captured["body"]["appliedFacets"] == {}


@pytest.mark.asyncio
async def test_pagination_stops_at_total():
    # total=5 with page_size=2 → 3 requests: offset 0, 2, 4
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        body = json.loads(req.content)
        offset = body["offset"]
        if offset == 0:
            return httpx.Response(200, json={"total": 5, "jobPostings": [
                {"title": f"j{offset+1}", "externalPath": f"/p{offset+1}"},
                {"title": f"j{offset+2}", "externalPath": f"/p{offset+2}"},
            ]})
        if offset == 2:
            return httpx.Response(200, json={"total": 5, "jobPostings": [
                {"title": f"j{offset+1}", "externalPath": f"/p{offset+1}"},
                {"title": f"j{offset+2}", "externalPath": f"/p{offset+2}"},
            ]})
        return httpx.Response(200, json={"total": 5, "jobPostings": [
            {"title": f"j{offset+1}", "externalPath": f"/p{offset+1}"},
        ]})

    adapter = WorkdayAdapter(
        company_id=1,
        adapter_config={"tenant": "t", "app": "a", "base_domain": "x.com", "page_size": 2},
        http_client=HttpClient(
            client=httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"UA": "x"}),
            per_domain_interval=0.0,
        ),
    )
    postings = [p async for p in adapter.fetch_job_listings(location_filter=None)]
    assert len(postings) == 5
    assert calls["n"] == 3


def test_missing_config_raises():
    with pytest.raises(ValueError, match="tenant"):
        WorkdayAdapter(company_id=1, adapter_config={})


@pytest.mark.asyncio
async def test_empty_response_breaks_loop():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"total": 0, "jobPostings": []})

    adapter = WorkdayAdapter(
        company_id=1,
        adapter_config={"tenant": "t", "app": "a", "base_domain": "x.com"},
        http_client=HttpClient(
            client=httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"UA": "x"}),
            per_domain_interval=0.0,
        ),
    )
    postings = [p async for p in adapter.fetch_job_listings()]
    assert len(postings) == 0
