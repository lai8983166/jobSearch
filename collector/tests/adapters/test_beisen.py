"""Beisen adapter tests — stub raises on use."""

from __future__ import annotations

import pytest

from collector.adapters.platforms.beisen import BeisenAdapter


def test_missing_portal_url_raises():
    with pytest.raises(ValueError, match="portal_url"):
        BeisenAdapter(company_id=1, adapter_config={})


@pytest.mark.asyncio
async def test_fetch_raises_not_implemented():
    adapter = BeisenAdapter(
        company_id=1,
        adapter_config={"portal_url": "https://xyz.beisen.com"},
    )
    with pytest.raises(NotImplementedError):
        async for _ in adapter.fetch_job_listings():
            pass


def test_adapter_accepts_optional_api_path():
    a = BeisenAdapter(
        company_id=1,
        adapter_config={
            "portal_url": "https://xyz.beisen.com",
            "api_path": "/api/JobAdvertisementApi/GetList",
            "requires_session": False,
        },
    )
    assert a.api_path == "/api/JobAdvertisementApi/GetList"
    assert a.requires_session is False
