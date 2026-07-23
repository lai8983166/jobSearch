"""Alibaba talent adapter — observed API requires auth (403).

Endpoint (live probe):
  POST https://talent.alibaba.com/off-campus/api/job-list → 403
  POST https://talent.alibaba.com/api/v2/job/list → 403

LIVE STATUS: requires authenticated session or specific anti-bot tokens.
Same approach as Meituan:
  (a) DevTools → copy session cookies / tokens → adapter_config
  (b) Playwright fallback

STUB for now.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from collector.adapters.base import RawJobPosting
from collector.http_client import HttpClient


class AlibabaAdapter:
    """Alibaba talent.alibaba.com — STUB (requires auth)."""

    _STATUS = "stub"

    def __init__(
        self,
        company_id: int,
        adapter_config: dict | None = None,
        http_client: HttpClient | None = None,
        **_deps: Any,
    ) -> None:
        self.company_id = company_id
        self.adapter_config = adapter_config or {}
        self._http = http_client or HttpClient()

    async def fetch_job_listings(
        self, location_filter: str | None = "北京"
    ) -> AsyncIterator[RawJobPosting]:
        raise NotImplementedError(
            "AlibabaAdapter is a stub. talent.alibaba.com requires auth tokens. "
            "Use DevTools to capture session and inject via adapter_config."
        )
        yield RawJobPosting(job_id_on_site="", title="", url="")  # pragma: no cover

    async def fetch_detail(self, job: RawJobPosting) -> RawJobPosting | None:
        return None
