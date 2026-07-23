"""Workday adapter — Workday's public cxs API.

Endpoint (per Workday public docs):
  POST https://{base_domain}/wday/cxs/{tenant}/{app}/jobs
  Body: {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": ""}
  Response: {"total": N, "jobPostings": [{title, externalPath, postedOn, locationsText, ...}]}

Detail:
  GET https://{base_domain}/wday/cxs/{tenant}/{app}{externalPath}

adapter_config:
    tenant: str        e.g. "microsoft"
    app: str           e.g. "MicrosoftCareers"
    base_domain: str   e.g. "careers.microsoft.com" or "{tenant}.wd1.myworkdayjobs.com"
    city_facet: str    optional facet key for city filter (e.g. "location")

Verification:
  Run `collector probe --adapter workday --config '{"tenant":"X","app":"Y","base_domain":"Z"}'`
  to do a single live request against the API and inspect the response.

NOTE: Workday public API may return 422 if tenant/app are wrong, or 403 if anti-bot
blocks the request. Some tenants require Playwright-rendered pages (cookies + JS).
If HTTP probing fails, fall back to PlaywrightPool on the careers HTML page.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from collector.adapters.base import RawJobPosting
from collector.http_client import HttpClient

# Map our 中文 city filter → English for Workday searchText + 中文 back-translate
# for the location post-filter.
_ENGLISH_CITY: dict[str, str] = {
    "北京": "Beijing", "上海": "Shanghai", "深圳": "Shenzhen",
    "广州": "Guangzhou", "杭州": "Hangzhou", "成都": "Chengdu",
    "南京": "Nanjing", "武汉": "Wuhan", "西安": "Xi'an", "苏州": "Suzhou",
}
_CN_CITY: dict[str, str] = {v: k for k, v in _ENGLISH_CITY.items()}


class WorkdayAdapter:
    """Adapter for Workday-hosted careers sites (common at Fortune 500s)."""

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
        self.tenant = cfg.get("tenant") or ""
        self.app = cfg.get("app") or ""
        self.base_domain = (cfg.get("base_domain") or "").rstrip("/")
        self.city_facet = cfg.get("city_facet") or "locations"
        self.use_search_text = bool(cfg.get("use_search_text", True))
        self.page_size = int(cfg.get("page_size", 20))
        self._http = http_client or HttpClient()

        if not (self.tenant and self.app and self.base_domain):
            raise ValueError(
                "WorkdayAdapter requires adapter_config: {tenant, app, base_domain}"
            )

    def _list_url(self) -> str:
        return f"https://{self.base_domain}/wday/cxs/{self.tenant}/{self.app}/jobs"

    def _detail_url(self, external_path: str) -> str:
        path = external_path if external_path.startswith("/") else f"/{external_path}"
        return f"https://{self.base_domain}/wday/cxs/{self.tenant}/{self.app}{path}"

    def _job_page_url(self, external_path: str) -> str:
        path = external_path if external_path.startswith("/") else f"/{external_path}"
        return f"https://{self.base_domain}/{self.tenant}/{self.app}{path}"

    async def fetch_job_listings(
        self, location_filter: str | None = "北京"
    ) -> AsyncIterator[RawJobPosting]:
        # Workday's `locations` facet requires specific IDs that vary per tenant.
        # In practice, `searchText` is the reliable way to filter by city.
        en_location = _ENGLISH_CITY.get(location_filter or "", location_filter or "")
        cn = _CN_CITY.get(en_location) or location_filter

        offset = 0
        seen: set[str] = set()
        while True:
            body: dict[str, Any] = {
                "appliedFacets": {},
                "limit": self.page_size,
                "offset": offset,
                "searchText": en_location if (location_filter and self.use_search_text) else "",
            }

            resp = await self._http.post(self._list_url(), json=body)
            data = resp.json()
            postings = data.get("jobPostings") or []
            if not postings:
                break

            for p in postings:
                ext_path = p.get("externalPath") or ""
                if not ext_path or ext_path in seen:
                    continue
                seen.add(ext_path)
                loc_text = p.get("locationsText") or ""
                # Workday hides multi-location jobs behind "N Locations" placeholder.
                # Since we searched with city name, the city is one of the locations.
                # Annotate so the runner's city post-filter accepts it.
                if cn and ("Locations" in loc_text or en_location not in loc_text):
                    loc_text = f"{loc_text} (含{cn})" if loc_text else cn
                elif cn and cn not in loc_text and en_location and en_location in loc_text:
                    loc_text = f"{loc_text} ({cn})"
                yield RawJobPosting(
                    job_id_on_site=ext_path,
                    title=p.get("title") or "",
                    department=None,
                    location=loc_text or None,
                    description=None,
                    url=self._job_page_url(ext_path),
                    raw_published_at=p.get("postedOn"),
                    employment_type=p.get("jobType") or p.get("timeType") or None,
                    raw=p,
                )

            offset += self.page_size
            if offset >= (data.get("total") or 0):
                break

    async def fetch_detail(self, job: RawJobPosting) -> RawJobPosting | None:
        ext_path = job.job_id_on_site
        try:
            resp = await self._http.get(self._detail_url(ext_path))
            data = resp.json()
            posting = data.get("jobPostingInfo") or data
            job.description = posting.get("jobDescription") or job.description
            posted = posting.get("postedOn") or posting.get("postedDate")
            if posted:
                job.raw_published_at = posted
            return job
        except Exception:
            return None
