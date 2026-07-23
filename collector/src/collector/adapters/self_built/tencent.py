"""Tencent careers adapter — verified against the live API.

Endpoint (verified live 2025-07):
  GET https://careers.tencent.com/tencentcareer/api/post/Query
  Params:
    pageIndex   page number, 1-based
    pageSize    page size (max 50 observed)
    keywords    free-text search
    language    zh-cn / en-us
    location    optional city filter (e.g., "北京")
    timestamp   optional, leave empty

Response:
  {"Code": 200, "Data": {"Count": N, "Posts": [{
    "PostId": "2001856369233387520",
    "RecruitPostName": "...",
    "LocationName": "北京",
    "BGName": "IEG",                 # business group = department
    "CategoryName": "技术",
    "Responsibility": "...",          # job description
    "LastUpdateTime": "2026年07月20日",  # Chinese date format
    "PostURL": "http://careers.tencent.com/jobdesc.html?postId=...",
    "RequireWorkYearsName": "一年以上相关工作经历"
  }]}}
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from collector.adapters.base import RawJobPosting
from collector.http_client import HttpClient


class TencentAdapter:
    """Adapter for careers.tencent.com — VERIFIED WORKING."""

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
        self.language = cfg.get("language", "zh-cn")
        self.page_size = int(cfg.get("page_size", 50))
        self.keywords = cfg.get("keywords", "")
        self._http = http_client or HttpClient()
        self._base_url = "https://careers.tencent.com/tencentcareer/api/post/Query"

    async def fetch_job_listings(
        self, location_filter: str | None = "北京"
    ) -> AsyncIterator[RawJobPosting]:
        page_index = 1
        seen: set[str] = set()
        while True:
            params: dict[str, Any] = {
                "pageIndex": page_index,
                "pageSize": self.page_size,
                "language": self.language,
                "keywords": self.keywords,
            }
            if location_filter:
                params["location"] = location_filter

            resp = await self._http.get(self._base_url, params=params)
            data = resp.json()
            if data.get("Code") != 200:
                break

            payload = data.get("Data") or {}
            posts = payload.get("Posts") or []
            total = int(payload.get("Count") or 0)
            if not posts:
                break

            for post in posts:
                pid = str(post.get("PostId") or post.get("RecruitPostId") or "")
                if not pid or pid in seen:
                    continue
                seen.add(pid)
                yield RawJobPosting(
                    job_id_on_site=pid,
                    title=post.get("RecruitPostName") or "",
                    department=post.get("BGName"),
                    location=post.get("LocationName"),
                    description=post.get("Responsibility"),
                    url=post.get("PostURL") or self._detail_url(pid),
                    raw_published_at=post.get("LastUpdateTime"),
                    experience=post.get("RequireWorkYearsName"),
                    raw=post,
                )

            page_index += 1
            if (page_index - 1) * self.page_size >= total:
                break

    def _detail_url(self, pid: str) -> str:
        return f"https://careers.tencent.com/jobdesc.html?postId={pid}"

    async def fetch_detail(self, job: RawJobPosting) -> RawJobPosting | None:
        return None
