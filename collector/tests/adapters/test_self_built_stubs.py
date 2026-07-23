"""Meituan / Alibaba / JD stub adapter tests."""

from __future__ import annotations

import pytest

from collector.adapters.self_built.alibaba import AlibabaAdapter
from collector.adapters.self_built.jd import JDAdapter
from collector.adapters.self_built.meituan import MeituanAdapter


@pytest.mark.parametrize("cls", [MeituanAdapter, AlibabaAdapter, JDAdapter])
@pytest.mark.asyncio
async def test_stubs_raise(cls):
    adapter = cls(company_id=1, adapter_config={})
    with pytest.raises(NotImplementedError):
        async for _ in adapter.fetch_job_listings():
            pass
