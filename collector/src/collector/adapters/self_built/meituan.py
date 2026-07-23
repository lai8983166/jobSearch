"""Meituan careers adapter — plain httpx (no anti-bot).

API (verified July 2026):
  POST https://zhaopin.meituan.com/api/official/job/getJobList
  Body: {"page":{"pageNo":1,"pageSize":20},"jobShareType":"1",
         "cityList":[{"code":"001001"}],"jobType":[{"code":"3","subCode":[]}],...}
  Response: {"data":{"list":[{jobUnionId,name,jobFamily,cityList,firstPostTime,...}]}}

City codes (from /api/official/city/search):
  001001 = Beijing
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any
import uuid

from collector.adapters.base import RawJobPosting
from collector.http_client import HttpClient

SEARCH_URL = "https://zhaopin.meituan.com/api/official/job/getJobList"

CITY_CODE_MAP: dict[str, str] = {
    "北京": "001001",
    "上海": "001009",
    "深圳": "001003",
    "成都": "001022",
    "杭州": "001005",
    "广州": "001004",
    "南京": "001012",
    "武汉": "001013",
    "西安": "001010",
}


def _random_id() -> str:
    return uuid.uuid4().hex


class MeituanAdapter:
    """Meituan zhaopin.meituan.com — plain HTTP, verified working."""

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
        city_list: list[dict] = []
        if city_code:
            city_list = [{"code": city_code}]

        page_no = 1
        seen: set[str] = set()
        while True:
            body: dict[str, Any] = {
                "page": {"pageNo": page_no, "pageSize": self.page_size},
                "jobShareType": "1",
                "keywords": "",
                "cityList": city_list,
                "department": [],
                "jfJgList": [],
                "jobType": [{"code": "3", "subCode": []}],
                "typeCode": [],
                "specialCode": [],
                "u_query_id": _random_id(),
                "r_query_id": str(uuid.uuid4().int)[:30],
            }

            resp = await self._http.post(SEARCH_URL, json=body)
            data = resp.json()

            payload = data.get("data") or {}
            items = payload.get("list") or []
            if not items:
                break

            for item in items:
                jid = str(item.get("jobUnionId") or "")
                if not jid or jid in seen:
                    continue
                seen.add(jid)

                cities = item.get("cityList") or []
                location = ", ".join(
                    c.get("name", "") for c in cities if c.get("name")
                ) or None

                dept_list = item.get("department") or []
                department = dept_list[0].get("name") if dept_list else None

                yield RawJobPosting(
                    job_id_on_site=jid,
                    title=item.get("name") or "",
                    department=department,
                    location=location,
                    description=item.get("jobDuty") or item.get("desc"),
                    url=f"https://zhaopin.meituan.com/web/social/detail/{jid}",
                    raw_published_at=str(item.get("firstPostTime") or item.get("refreshTime") or ""),
                    employment_type="social",
                    raw=item,
                )

            page_no += 1
            if len(items) < self.page_size:
                break

    async def fetch_detail(self, job: RawJobPosting) -> RawJobPosting | None:
        return None
