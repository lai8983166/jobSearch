"""Microsoft careers adapter — VERIFIED against live API.

Microsoft uses an in-house PCS system (NOT Workday) at apply.careers.microsoft.com.

Endpoint (verified live):
  GET https://apply.careers.microsoft.com/api/pcsx/search
  Params:
    domain      = "microsoft.com"
    query       free-text search (use "" for all)
    location    city filter, e.g. "Beijing" / "上海"
    start       pagination offset (0, 10, 20, ...)
  Page size is 10 (fixed by API).

Response:
  {"status": 200, "data": {
    "positions": [{
      "id": 1970393556939072,
      "displayJobId": "200044119",
      "name": "Software Engineer II - Voice Agent",
      "locations": ["China, Beijing, Beijing"],
      "standardizedLocations": ["Beijing, Beijing, CN"],
      "postedTs": 1784298852,                # Unix seconds
      "department": "Software Engineering",
      "positionUrl": "/careers/job/1970393556939072"
    }],
    "count": 16,
    "filterDef": {...}
  }}

Detail (optional, for description):
  GET /api/pcsx/position_details?position_id=X&domain=microsoft.com&hl=en

adapter_config (all optional):
    base_url: str    default https://apply.careers.microsoft.com
    query: str       default "" (all jobs)
    page_size: int   default 10 (fixed by API; do not change)
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from collector.adapters.base import RawJobPosting
from collector.http_client import HttpClient


class MicrosoftAdapter:
    """Microsoft PCS — VERIFIED WORKING."""

    _STATUS = "ready"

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
        self.base_url = cfg.get("base_url", "https://apply.careers.microsoft.com")
        self.query = cfg.get("query", "")
        self.page_size = int(cfg.get("page_size", 10))
        self._http = http_client or HttpClient()

    async def fetch_job_listings(
        self, location_filter: str | None = "北京"
    ) -> AsyncIterator[RawJobPosting]:
        # Microsoft uses English city names; map common Chinese forms.
        msft_location = _map_location(location_filter)

        start = 0
        seen: set[str] = set()
        while True:
            params = {
                "domain": "microsoft.com",
                "query": self.query,
                "location": msft_location,
                "start": start,
            }
            resp = await self._http.get(
                f"{self.base_url}/api/pcsx/search", params=params
            )
            data = resp.json()
            if data.get("status") != 200:
                break

            payload = data.get("data") or {}
            positions = payload.get("positions") or []
            total = int(payload.get("count") or 0)
            if not positions:
                break

            for pos in positions:
                pid = str(pos.get("id") or "")
                if not pid or pid in seen:
                    continue
                seen.add(pid)

                # locations is an array; pick first and translate city name to 中文
                # so the runner's city post-filter (北京/上海/...) matches.
                loc_list = pos.get("locations") or []
                location = _translate_location(loc_list[0]) if loc_list else None

                # postedTs is Unix seconds
                posted_ts = pos.get("postedTs")
                raw_published = str(posted_ts) if posted_ts else None

                rel_url = pos.get("positionUrl") or f"/careers/job/{pid}"
                yield RawJobPosting(
                    job_id_on_site=pid,
                    title=pos.get("name") or "",
                    department=pos.get("department"),
                    location=location,
                    description=None,  # require detail call; skip for v1
                    url=f"https://apply.careers.microsoft.com{rel_url}",
                    raw_published_at=raw_published,
                    raw=pos,
                )

            start += self.page_size
            if start >= total:
                break

    async def fetch_detail(self, job: RawJobPosting) -> RawJobPosting | None:
        url = f"{self.base_url}/api/pcsx/position_details"
        try:
            resp = await self._http.get(url, params={
                "position_id": job.job_id_on_site,
                "domain": "microsoft.com",
                "hl": "en",
            })
            data = resp.json()
            payload = data.get("data") or {}
            job.description = payload.get("jobDescription") or payload.get("description")
            return job
        except Exception:
            return None


def _map_location(filter_str: str | None) -> str:
    """Microsoft PCS uses English city names. Map our 中文 filter to English."""
    if not filter_str:
        return ""
    mapping = {
        "北京": "Beijing",
        "上海": "Shanghai",
        "深圳": "Shenzhen",
        "广州": "Guangzhou",
        "杭州": "Hangzhou",
        "成都": "Chengdu",
        "南京": "Nanjing",
        "武汉": "Wuhan",
        "西安": "Xi'an",
        "苏州": "Suzhou",
    }
    return mapping.get(filter_str, filter_str)


# Reverse mapping for response → 中文 normalization (so post-filter works).
_EN_TO_CN_CITY = {
    "Beijing": "北京", "Shanghai": "上海", "Shenzhen": "深圳",
    "Guangzhou": "广州", "Hangzhou": "杭州", "Chengdu": "成都",
    "Nanjing": "南京", "Wuhan": "武汉", "Xi'an": "西安", "Suzhou": "苏州",
}


def _translate_location(english_location: str) -> str:
    """Translate any English city in the location string to 中文.

    'China, Beijing, Beijing' → 'Beijing 北京'
    'United States, Washington, Redmond' → unchanged
    """
    if not english_location:
        return english_location
    result = english_location
    for en, cn in _EN_TO_CN_CITY.items():
        if en in result:
            result = f"{result} ({cn})"
            break  # one city per posting
    return result
