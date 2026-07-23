"""Bilibili careers adapter — Playwright-based.

API (observed July 2026):
  POST https://jobs.bilibili.com/api/srs/position/positionList
  Headers: x-csrf (UUID), x-appkey, x-channel, x-usertype, lunar-id — all
    client-generated, no server validation.
  Body: {"pageSize":20,"pageNum":1,"workTypeList":["3"],"positionTypeList":["3"],
         "recruitType":0,"workLocationList":["北京"],"onlyHotRecruit":0,...}
  Response: {"code":0,"data":{"list":[{id,positionName,workLocation,...}],"total":N}}
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from collector.adapters.base import RawJobPosting

LANDING_URL = "https://jobs.bilibili.com/social/positions"


class BilibiliAdapter:
    """Bilibili jobs.bilibili.com — Playwright-based, social recruitment."""

    _STATUS = "verified"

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
        self.page_size = int(cfg.get("page_size", 20))
        self._pool = playwright_pool
        self._own_pool = False

    async def _ensure_pool(self):
        if self._pool is not None:
            return
        from collector.playwright_pool import PlaywrightPool

        self._pool = PlaywrightPool(max_pages=2)
        self._own_pool = True

    async def fetch_job_listings(
        self, location_filter: str | None = "北京"
    ) -> AsyncIterator[RawJobPosting]:
        await self._ensure_pool()

        location_list: list[str] = []
        if location_filter:
            location_list = [location_filter]

        async with self._pool.page() as page:
            # Navigate to landing page to establish session
            await page.goto(LANDING_URL, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(5000)

            page_num = 1
            seen: set[str] = set()
            while True:
                body = {
                    "pageSize": self.page_size,
                    "pageNum": page_num,
                    "positionName": "",
                    "postCode": [],
                    "postCodeList": [],
                    "workLocationList": location_list,
                    "workTypeList": ["3"],
                    "positionTypeList": ["3"],
                    "deptCodeList": [],
                    "recruitType": 0,
                    "practiceTypes": [],
                    "onlyHotRecruit": 0,
                }

                result = await page.evaluate(
                    """
                    async (params) => {
                        const body = JSON.parse(params.body);
                        // Generate client-side headers (UUID + timestamp)
                        const uuid = 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(
                            /[xy]/g, c => {
                                const r = Math.random() * 16 | 0;
                                return (c === 'x' ? r : (r & 0x3 | 0x8)).toString(16);
                            });
                        const lunarId = 'lunar-' + Date.now() + '-' +
                            Math.floor(Math.random() * 10000000000000);

                        const resp = await fetch('/api/srs/position/positionList', {
                            method: 'POST',
                            headers: {
                                'Content-Type': 'application/json',
                                'x-appkey': 'ops.ehr-api.auth',
                                'x-channel': 'social',
                                'x-usertype': '2',
                                'x-csrf': uuid,
                                'lunar-id': lunarId,
                            },
                            body: JSON.stringify(body),
                        });
                        if (!resp.ok) return {_error: resp.status};
                        return await resp.json();
                    }
                    """,
                    {"body": _json_dumps(body)},
                )

                if isinstance(result, dict) and "_error" in result:
                    break

                data = result
                if data.get("code") != 0:
                    break

                payload = data.get("data") or {}
                items = payload.get("list") or []
                total = int(payload.get("total") or 0)
                if not items:
                    break

                for item in items:
                    jid = str(item.get("id") or "")
                    if not jid or jid in seen:
                        continue
                    seen.add(jid)
                    yield RawJobPosting(
                        job_id_on_site=jid,
                        title=item.get("positionName") or item.get("name") or "",
                        department=item.get("deptName") or item.get("department"),
                        location=item.get("workLocation") or item.get("location"),
                        description=item.get("positionDescription") or "",
                        url=f"https://jobs.bilibili.com/social/positions/{jid}",
                        raw_published_at=str(item.get("publishTime") or ""),
                        employment_type="social",
                        raw=item,
                    )

                page_num += 1
                if (page_num - 1) * self.page_size >= total:
                    break

    async def fetch_detail(self, job: RawJobPosting) -> RawJobPosting | None:
        return None


def _json_dumps(obj: Any) -> str:
    import json

    return json.dumps(obj, ensure_ascii=False)
