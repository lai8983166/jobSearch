"""Moka adapter — app.mokahr.com portals.

Moka is a popular Chinese ATS used by mid-size tech companies (e.g., 知乎, 米哈游,
理想汽车, 旷视). The exact API endpoint varies per tenant; common patterns observed
across multiple open-source scrapers:

  Pattern A (most common, public social-recruitment portal):
    POST https://app.mokahr.com/api/portal/{slug}/social/jobs
    Body: {"page": 1, "size": 20, "city": "北京", "recruitType": "social"}
    Response: {"totalCount": N, "data": [{id, title, department, city, ...}]}

  Pattern B (alternate):
    POST https://app.mokahr.com/api/recruitment/v1/jobs/list?subdomain={slug}
    Body: {"page": 1, "limit": 20, "recruitType": "social"}

adapter_config:
    slug: str              e.g. "zhihu" → portal at https://app.mokahr.com/portal/zhihu
    api_pattern: str       default "A"; switch between documented patterns
    city_param_name: str   default "city"; field name used by tenant's deployment
    page_size: int         default 20

Verification:
    Run `collector probe --adapter moka --config '{"slug":"zhihu"}'` against a real
    tenant. If 404/422, try api_pattern="B" or override city_param_name.

NOTE: Moka deployments occasionally require cookies set by the portal landing page.
If HTTP probing fails, the adapter falls through to Playwright rendering of the
portal HTML (TODO: implement in Phase 3+).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from collector.adapters.base import RawJobPosting
from collector.http_client import HttpClient

PATTERN_A_URL = "https://app.mokahr.com/api/portal/{slug}/social/jobs"
PATTERN_B_URL = "https://app.mokahr.com/api/recruitment/v1/jobs/list"


class MokaAdapter:
    """Adapter for Moka-hosted career portals."""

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
        self.slug = cfg.get("slug") or ""
        if not self.slug:
            raise ValueError("MokaAdapter requires adapter_config: {slug: 'company-slug'}")
        self.pattern = cfg.get("api_pattern", "A")
        self.city_param = cfg.get("city_param_name", "city")
        self.page_size = int(cfg.get("page_size", 20))
        self._http = http_client or HttpClient()

    def _list_url(self) -> str:
        if self.pattern == "B":
            return f"{PATTERN_B_URL}?subdomain={self.slug}"
        return PATTERN_A_URL.format(slug=self.slug)

    def _detail_url(self, job_id: str) -> str:
        return f"https://app.mokahr.com/portal/{self.slug}/social/{job_id}"

    async def fetch_job_listings(
        self, location_filter: str | None = "北京"
    ) -> AsyncIterator[RawJobPosting]:
        page = 1
        seen: set[str] = set()
        while True:
            body: dict[str, Any] = {
                "page": page,
                "size": self.page_size,
                "recruitType": "social",
            }
            if self.pattern == "B":
                body["page"] = page
                body["limit"] = self.page_size
                del body["size"]
            if location_filter:
                body[self.city_param] = location_filter

            resp = await self._http.post(self._list_url(), json=body)
            data = resp.json()

            items, total = self._parse_response(data)
            if not items:
                break

            for item in items:
                jid = str(item.get("id") or item.get("jobId") or "")
                if not jid or jid in seen:
                    continue
                seen.add(jid)
                raw_published = (
                    item.get("publishDate")
                    or item.get("createTime")
                    or item.get("publishedAt")
                    or item.get("updateTime")
                )
                yield RawJobPosting(
                    job_id_on_site=jid,
                    title=item.get("title") or item.get("name") or "",
                    department=item.get("department") or item.get("departmentName"),
                    location=item.get("city") or item.get("cityName") or item.get("location"),
                    description=item.get("jobDescription") or item.get("description"),
                    url=self._detail_url(jid),
                    raw_published_at=str(raw_published) if raw_published else None,
                    employment_type=item.get("jobType") or item.get("employmentType"),
                    experience=item.get("workExperience") or item.get("experience"),
                    education=item.get("educationLevel") or item.get("education"),
                    raw=item,
                )

            page += 1
            if (page - 1) * self.page_size >= total:
                break

    def _parse_response(self, data: dict) -> tuple[list[dict], int]:
        """Handle both observed response shapes."""
        if isinstance(data, dict):
            if "data" in data and isinstance(data["data"], list):
                return data["data"], int(data.get("totalCount") or data.get("total") or 0)
            if "jobList" in data and isinstance(data["jobList"], list):
                return data["jobList"], int(data.get("totalCount") or 0)
            if "list" in data and isinstance(data["list"], list):
                return data["list"], int(data.get("totalCount") or 0)
        return [], 0

    async def fetch_detail(self, job: RawJobPosting) -> RawJobPosting | None:
        # Moka detail page is HTML-only; skip for now (Phase 1 lazy-refresh will pick it up).
        return None
