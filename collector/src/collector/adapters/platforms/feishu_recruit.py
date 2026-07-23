"""Feishu Recruit adapter — jobs.feishu.cn public career portals.

Feishu Recruit (used by some ByteDance-affiliated and modern startups) hosts public
career pages at `https://jobs.feishu.cn/{slug}`. The backing JSON API is observed at:

  POST https://jobs.feishu.cn/api/v1/{slug}/search/job/posts
  Body: {"keyword": "", "page_no": 1, "page_size": 20, "city": "北京"}
  Response: {"code": 0, "data": {"total": N, "job_list": [...]}}

adapter_config:
    slug: str            e.g. "bytedance" → portal at https://jobs.feishu.cn/bytedance
    token: str           optional; some tenants require a portal token in query
    page_size: int       default 20

Verification:
  Run `collector probe --adapter feishu_recruit --config '{"slug":"X"}'` to verify.

NOTE: Some Feishu Recruit deployments return HTML-only (SPA) without a JSON API.
For those, fall back to Playwright (TODO in Phase 3).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from collector.adapters.base import RawJobPosting
from collector.http_client import HttpClient


class FeishuRecruitAdapter:
    """Adapter for jobs.feishu.cn career portals."""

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
            raise ValueError("FeishuRecruitAdapter requires adapter_config: {slug}")
        self.token = cfg.get("token") or ""
        self.page_size = int(cfg.get("page_size", 20))
        self._http = http_client or HttpClient()

    def _list_url(self) -> str:
        url = f"https://jobs.feishu.cn/api/v1/{self.slug}/search/job/posts"
        if self.token:
            url += f"?token={self.token}"
        return url

    def _detail_url(self, job_id: str) -> str:
        return f"https://jobs.feishu.cn/{self.slug}/job/{job_id}"

    async def fetch_job_listings(
        self, location_filter: str | None = "北京"
    ) -> AsyncIterator[RawJobPosting]:
        page_no = 1
        seen: set[str] = set()
        while True:
            body: dict[str, Any] = {
                "keyword": "",
                "page_no": page_no,
                "page_size": self.page_size,
            }
            if location_filter:
                body["city"] = location_filter

            resp = await self._http.post(self._list_url(), json=body)
            data = resp.json()

            # Feishu usually wraps under data; handle both.
            payload = data.get("data") if isinstance(data.get("data"), dict) else data
            items = payload.get("job_list") or payload.get("jobList") or payload.get("list") or []
            total = int(payload.get("total") or payload.get("totalCount") or 0)

            if not items:
                break

            for item in items:
                jid = str(item.get("id") or item.get("job_id") or "")
                if not jid or jid in seen:
                    continue
                seen.add(jid)
                raw_published = (
                    item.get("publish_time")
                    or item.get("update_time")
                    or item.get("create_time")
                )
                yield RawJobPosting(
                    job_id_on_site=jid,
                    title=item.get("title") or item.get("name") or "",
                    department=item.get("department") or item.get("organization"),
                    location=item.get("city") or item.get("city_list") or item.get("location"),
                    description=item.get("description") or item.get("job_description"),
                    url=self._detail_url(jid),
                    raw_published_at=str(raw_published) if raw_published else None,
                    employment_type=item.get("job_type") or item.get("employment_type"),
                    experience=item.get("experience") or item.get("work_experience"),
                    education=item.get("education") or item.get("degree"),
                    raw=item,
                )

            page_no += 1
            if (page_no - 1) * self.page_size >= total:
                break

    async def fetch_detail(self, job: RawJobPosting) -> RawJobPosting | None:
        return None
