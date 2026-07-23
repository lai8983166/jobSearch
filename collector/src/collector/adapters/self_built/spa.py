"""Generic SPA adapter — for sites that require Playwright rendering.

Many Chinese career sites serve an empty HTML shell + JS bundle. The actual job
data only appears after JavaScript executes. Such sites cannot be scraped with
plain HTTP; they need Playwright (or another headless browser).

This adapter is a STUB that documents the pattern. Concrete implementations
should be written per-tenant when a Playwright-based extraction is needed.

Known SPA-only sites (as of 2025-07 probe):
  - 360 https://hr.360.cn/                    (2KB shell)
  - 快手 https://zhaopin.kuaishou.cn/         (2KB shell)
  - BOSS 直聘 careers sub-site                 (varies)

Known sites that turned out to be Moka tenants (no adapter needed, just slug):
  - 微博 career.sina.com.cn                   (use adapter_type=moka)
  - 58 同城 campus.58.com / tech.58.com        (use adapter_type=moka)
  - 知乎 (per public reports, slug TBD)

adapter_config:
    careers_url: str    full URL of the SPA landing page
    list_selector: str  CSS selector for job cards (after JS render)
    title_selector: str CSS selector for title within a card
    location_selector: str
    date_selector: str
    next_button_selector: str  optional; for paginated SPAs

Implementing this generically is Phase 6+ work.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from collector.adapters.base import RawJobPosting


class SpaAdapter:
    """Generic SPA stub — raises NotImplementedError."""

    _STATUS = "stub"

    def __init__(
        self,
        company_id: int,
        adapter_config: dict | None = None,
        playwright_pool: Any | None = None,
        **_deps: Any,
    ) -> None:
        self.company_id = company_id
        self.adapter_config = adapter_config or {}
        cfg = self.adapter_config
        self.url = cfg.get("careers_url") or ""
        if not self.url:
            raise ValueError("SpaAdapter requires adapter_config: {careers_url}")

    async def fetch_job_listings(
        self, location_filter: str | None = "北京"
    ) -> AsyncIterator[RawJobPosting]:
        raise NotImplementedError(
            f"SpaAdapter stub for {self.url}. "
            "Concrete implementation needs PlaywrightPool + selectors. See module docstring."
        )
        yield RawJobPosting(job_id_on_site="", title="", url="")  # pragma: no cover

    async def fetch_detail(self, job: RawJobPosting) -> RawJobPosting | None:
        return None
