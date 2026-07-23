"""SPA stub adapter tests."""

from __future__ import annotations

import pytest

from collector.adapters.self_built.spa import SpaAdapter


def test_missing_url_raises():
    with pytest.raises(ValueError, match="careers_url"):
        SpaAdapter(company_id=1, adapter_config={})


@pytest.mark.asyncio
async def test_fetch_raises_not_implemented():
    adapter = SpaAdapter(
        company_id=1,
        adapter_config={"careers_url": "https://hr.example.com/"},
    )
    with pytest.raises(NotImplementedError):
        async for _ in adapter.fetch_job_listings():
            pass
