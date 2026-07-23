"""JD (Jingdong) careers adapter — observed endpoints redirect.

Live probes:
  GET https://zhaopin.jd.com/web/position/position_list → 302 redirect
  GET https://zhaopin.jd.com/web/position/list → 302 redirect

Likely requires a session cookie or specific Referer chain. STUB.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from collector.adapters.base import RawJobPosting
from collector.http_client import HttpClient


class JDAdapter:
    """JD zhaopin.jd.com — STUB (session/redirect chain not yet mapped)."""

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
            "JDAdapter is a stub. zhaopin.jd.com redirects unauthenticated API calls. "
            "Trace the redirect chain in DevTools and replicate the session."
        )
        yield RawJobPosting(job_id_on_site="", title="", url="")  # pragma: no cover

    async def fetch_detail(self, job: RawJobPosting) -> RawJobPosting | None:
        return None
