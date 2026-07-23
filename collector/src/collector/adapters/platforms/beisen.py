"""Beisen (北森) adapter — STUB.

Beisen is a Chinese ATS used by traditional enterprises (banks, banks' tech
subsidiaries, state-owned enterprises). Its public-facing API varies significantly
per tenant and typically requires:

  1. A session cookie from the landing page (GET / sets ASP.NET_SessionId)
  2. An XSRF token from a subsequent /api/xsrf endpoint
  3. POST to tenant-specific API endpoint with both in headers/cookies

Common tenant domains:
  - https://{tenant}.zhaopin.com (legacy, Beisen-owned)
  - https://{tenant}.ixiaoyun.com (newer)
  - https://{tenant}.beisen.com (direct)
  - Custom domains: e.g. job.icbc.com.cn, zhaopin.citicbank.com

Because the API surface varies and requires state, this adapter is a STUB.
Implementing it properly requires per-tenant reverse engineering or Playwright
rendering. See TODOs below.

adapter_config:
    portal_url: str        e.g. "https://xyz.beisen.com"
    api_path: str          optional; if known, e.g. "/api/JobAdvertisementApi/GetList"
    requires_session: bool default True; if False, simple POST works

STATUS: not implemented. Either:
  (a) Hand-implement per-tenant adapter by inspecting actual API calls, OR
  (b) Build a Playwright-first adapter that renders the portal HTML and extracts
      job listings from the DOM.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from collector.adapters.base import RawJobPosting
from collector.http_client import HttpClient


class BeisenAdapter:
    """STUB — not yet functional. Raises NotImplementedError on fetch."""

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
        cfg = self.adapter_config
        self.portal_url = (cfg.get("portal_url") or "").rstrip("/")
        if not self.portal_url:
            raise ValueError("BeisenAdapter requires adapter_config: {portal_url}")
        self.api_path = cfg.get("api_path")
        self.requires_session = bool(cfg.get("requires_session", True))
        self._http = http_client or HttpClient()

    async def fetch_job_listings(
        self, location_filter: str | None = "北京"
    ) -> AsyncIterator[RawJobPosting]:
        raise NotImplementedError(
            "BeisenAdapter is a stub. See module docstring for implementation notes — "
            "Beisen's API varies per tenant and typically requires session tokens. "
            "Recommended path: per-tenant reverse-engineering or Playwright DOM extraction."
        )
        # Make this an async generator stub — the raise above prevents reaching yield.
        yield RawJobPosting(job_id_on_site="", title="", url="")  # pragma: no cover
