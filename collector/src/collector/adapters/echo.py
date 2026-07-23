"""EchoAdapter — mock adapter yielding a configurable list of postings.

Used for end-to-end pipeline tests without touching the network. Real adapters
follow the same JobAdapter shape.

adapter_config:
    postings: list[dict]   # RawJobPosting dicts; if absent, a default sample is used
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from collector.adapters.base import RawJobPosting

DEFAULT_POSTINGS: list[dict[str, Any]] = [
    {
        "job_id_on_site": "echo-1",
        "title": "Java 后端工程师",
        "department": "技术部 - 服务端",
        "location": "北京",
        "url": "https://example.com/jobs/echo-1",
        "raw_published_at": "2024-07-01",
        "employment_type": "全职",
        "recruitment_type": "social",
        "raw": {"id": "echo-1", "source": "echo"},
    },
    {
        "job_id_on_site": "echo-2",
        "title": "前端开发工程师",
        "department": "技术部 - Web",
        "location": "北京",
        "url": "https://example.com/jobs/echo-2",
        "raw": {"publishDate": "2024-07-10T08:00:00"},
    },
    {
        "job_id_on_site": "echo-3",
        "title": "销售经理",
        "location": "北京",
        "url": "https://example.com/jobs/echo-3",
    },
    {
        "job_id_on_site": "echo-4",
        "title": "Java 后端实习生",
        "location": "北京",
        "url": "https://example.com/jobs/echo-4",
    },
    {
        "job_id_on_site": "echo-5",
        "title": "AI 产品经理",
        "location": "北京",
        "url": "https://example.com/jobs/echo-5",
    },
    {
        "job_id_on_site": "echo-6",
        "title": "算法工程师",
        "department": "推荐算法",
        "location": "北京",
        "url": "https://example.com/jobs/echo-6",
        "raw_published_at": "3天前",
    },
    {
        "job_id_on_site": "echo-7",
        "title": "Python 工程师",
        "location": "上海",
        "url": "https://example.com/jobs/echo-7",
    },
]


class EchoAdapter:
    """Mock adapter — yields fixed postings, no network."""

    def __init__(
        self,
        company_id: int,
        adapter_config: dict | None = None,
        **_deps: Any,
    ) -> None:
        self.company_id = company_id
        self.adapter_config = adapter_config or {}
        self._postings = list(self.adapter_config.get("postings") or DEFAULT_POSTINGS)

    async def fetch_job_listings(
        self, location_filter: str | None = "北京"
    ) -> AsyncIterator[RawJobPosting]:
        for p in self._postings:
            # Optional fetch-layer city filter (post-filter is a safety net in the runner).
            loc = p.get("location") or ""
            if (
                location_filter
                and loc
                and location_filter not in loc
                and "远程" not in loc
                and "remote" not in loc.lower()
            ):
                continue
            yield RawJobPosting(**p)

    async def fetch_detail(self, job: RawJobPosting) -> RawJobPosting | None:
        return None
