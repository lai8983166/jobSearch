"""Baidu talent adapter — pattern based on observed httservice endpoint.

Endpoint (verified 200 JSON; params need final tuning):
  POST https://talent.baidu.com/httservice/getPostList
  Content-Type: application/x-www-form-urlencoded
  Body: recruitType=1&pageSize=20&pageNo=1&keyWord=...

LIVE STATUS: endpoint responds but param names need verification (live probing
returned "Illegal argument : recruitType" — the actual key is likely different).
Inspect the SPA's network calls in DevTools to find the exact field names.

adapter_config: none required for now (params hardcoded based on observed shape).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from collector.adapters.base import RawJobPosting
from collector.http_client import HttpClient


class BaiduAdapter:
    """Baidu talent.baidu.com — NEEDS LIVE PARAM VERIFICATION."""

    _STATUS = "needs_verification"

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
        self._url = "https://talent.baidu.com/httservice/getPostList"

    async def fetch_job_listings(
        self, location_filter: str | None = "北京"
    ) -> AsyncIterator[RawJobPosting]:
        page_no = 1
        seen: set[str] = set()
        while True:
            form_data = {
                "recruitType": "1",          # 1 = social; user verify
                "pageSize": str(self.page_size),
                "pageNo": str(page_no),
                "keyWord": "",
            }
            if location_filter:
                form_data["city"] = location_filter

            resp = await self._http.post(self._url, data=form_data)
            data = resp.json()

            # Observed: status field at top level; actual jobs under different keys
            if data.get("status") != "success":
                break
            posts = data.get("data", {}).get("list") or data.get("postList") or []
            total = int(data.get("data", {}).get("total") or data.get("totalCount") or 0)
            if not posts:
                break

            for post in posts:
                pid = str(post.get("postId") or post.get("id") or "")
                if not pid or pid in seen:
                    continue
                seen.add(pid)
                yield RawJobPosting(
                    job_id_on_site=pid,
                    title=post.get("name") or post.get("postName") or "",
                    department=post.get("serviceCondition") or post.get("depart"),
                    location=post.get("workPlace") or post.get("city"),
                    description=post.get("serviceCondition") or post.get("description"),
                    url=f"https://talent.baidu.com/jobs/social-list?postId={pid}",
                    raw_published_at=str(post.get("publishDate") or post.get("updateTime") or ""),
                    raw=post,
                )

            page_no += 1
            if (page_no - 1) * self.page_size >= total:
                break

    async def fetch_detail(self, job: RawJobPosting) -> RawJobPosting | None:
        return None
