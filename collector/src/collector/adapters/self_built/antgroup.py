"""Ant Group careers adapter — plain httpx (no anti-bot).

API (verified July 2026):
  POST https://hrcareersweb.antgroup.com/api/social/position/search
  Body: {"key":"","regions":"110100","pageIndex":1,"pageSize":20,
         "channel":"group_official_site","language":"zh",...}
  Response: {"success":true,"content":[{id,name,publishTime,workLocations,...}],
             "totalCount":977}

Region codes (from /api/region/hot):
  110100 = Beijing, 310100 = Shanghai, 440300 = Shenzhen, etc.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from collector.adapters.base import RawJobPosting
from collector.http_client import HttpClient

SEARCH_URL = "https://hrcareersweb.antgroup.com/api/social/position/search"

CITY_CODE_MAP: dict[str, str] = {
    "北京": "110100",
    "上海": "310100",
    "深圳": "440300",
    "杭州": "330100",
    "广州": "440100",
    "成都": "510100",
    "南京": "320100",
    "武汉": "420100",
    "重庆": "500100",
}


class AntGroupAdapter:
    """Ant Group talent.antgroup.com — plain HTTP, verified working."""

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
        region_code = CITY_CODE_MAP.get(location_filter or "", "")

        page = 1
        seen: set[str] = set()
        while True:
            body: dict[str, Any] = {
                "key": "",
                "regions": region_code,
                "categories": "",
                "subCategories": "",
                "bgCode": "",
                "socialQrCode": "",
                "pageIndex": page,
                "pageSize": self.page_size,
                "channel": "group_official_site",
                "language": "zh",
            }

            resp = await self._http.post(SEARCH_URL, json=body)
            data = resp.json()

            if not data.get("success"):
                break

            items = data.get("content") or []
            total = int(data.get("totalCount") or 0)
            if not items:
                break

            for item in items:
                jid = str(item.get("id") or "")
                if not jid or jid in seen:
                    continue
                seen.add(jid)

                locations = item.get("workLocations") or []
                location = ", ".join(locations) if locations else None

                categories = item.get("categories") or []
                department = categories[0] if categories else None

                yield RawJobPosting(
                    job_id_on_site=jid,
                    title=item.get("name") or "",
                    department=department,
                    location=location,
                    description=item.get("requirement") or "",
                    url=f"https://talent.antgroup.com/off-campus/detail/{jid}",
                    raw_published_at=item.get("publishTime") or "",
                    employment_type="social",
                    raw=item,
                )

            page += 1
            if page * self.page_size >= total:
                break

    async def fetch_detail(self, job: RawJobPosting) -> RawJobPosting | None:
        return None
