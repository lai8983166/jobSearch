"""Ctrip (Trip.com) careers adapter — plain httpx.

API (verified July 2026):
  POST https://job.ctrip.com/api/hrrecruit/getJobAd
  Body: {"condition":{"city":["CO0001"],"category":1,...},"pager":{"index":"1","size":"20"},...}
  Response: {"retCode":"201","retValue":{"total":532,"recruitJobAdList":[...]}}

City codes: CO0001=Beijing, CO0009=Shanghai, CO0010=Shenzhen, etc.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from collector.adapters.base import RawJobPosting
from collector.http_client import HttpClient

SEARCH_URL = "https://job.ctrip.com/api/hrrecruit/getJobAd"

CITY_CODE_MAP: dict[str, str] = {
    "北京": "CO0001",
    "上海": "CO0009",
    "深圳": "CO0010",
    "广州": "CO0003",
    "成都": "CO0002",
    "杭州": "CO0004",
    "南京": "CO0005",
    "武汉": "CO0012",
    "重庆": "CO0015",
}


class CtripAdapter:
    """Ctrip job.ctrip.com — plain HTTP, verified working."""

    _STATUS = "verified"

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
        self.page_size = int(cfg.get("page_size", 20))
        self._http = http_client or HttpClient()

    async def fetch_job_listings(
        self, location_filter: str | None = "北京"
    ) -> AsyncIterator[RawJobPosting]:
        city_code = CITY_CODE_MAP.get(location_filter or "", "")
        city_list: list[str] = [city_code] if city_code else []

        page = 1
        seen: set[str] = set()
        while True:
            body: dict[str, Any] = {
                "condition": {
                    "fromId": [],
                    "keyword": "",
                    "kind": [],
                    "country": [],
                    "city": city_list,
                    "bucode": [],
                    "jobFamilyCode": [],
                    "jobFamilyGroupCode": [],
                    "category": 1,  # 1 = social recruitment
                },
                "pager": {"index": str(page), "size": str(self.page_size)},
                "head": {"language": "zh_CN", "version": "1"},
            }

            resp = await self._http.post(SEARCH_URL, json=body)
            data = resp.json()

            ret_val = data.get("retValue") or {}
            items = ret_val.get("recruitJobAdList") or []
            total = int(ret_val.get("total") or 0)
            if not items:
                break

            for item in items:
                jid = str(item.get("id") or item.get("jobId") or "")
                if not jid or jid in seen:
                    continue
                seen.add(jid)

                yield RawJobPosting(
                    job_id_on_site=jid,
                    title=item.get("jobTitle") or "",
                    department=item.get("buName"),
                    location=item.get("cityName"),
                    description=item.get("requirements") or item.get("duty") or "",
                    url=f"https://job.ctrip.com/#/experienced/detail/{jid}",
                    raw_published_at=item.get("publishDate") or "",
                    employment_type="social",
                    raw=item,
                )

            page += 1
            if (page - 1) * self.page_size >= total:
                break

    async def fetch_detail(self, job: RawJobPosting) -> RawJobPosting | None:
        return None
