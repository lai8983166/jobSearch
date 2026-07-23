"""ByteDance careers adapter — Playwright-based (WAF bypass).

ByteDance's jobs.bytedance.com uses anti-bot protection that blocks plain HTTP
clients. The API works fine within a real browser context. This adapter uses
PlaywrightPool to establish a browser session, then calls the search API via
page.evaluate() (fetch from within the browser's network stack).

Endpoint:
  POST https://jobs.bytedance.com/api/v1/search/job/posts
  Body: {"keyword":"","limit":20,"offset":0,"location_code_list":["CT_11"],...}

Verified via Playwright interception at jobs.bytedance.com/experienced/position.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from collector.adapters.base import RawJobPosting

LANDING_URL = "https://jobs.bytedance.com/experienced/position"
BEIJING_CODE = "CT_11"

CITY_CODE_MAP: dict[str, str] = {
    "北京": "CT_11",
    "上海": "CT_125",
    "深圳": "CT_128",
    "杭州": "CT_52",
    "广州": "CT_88",
    "成都": "CT_43",
    "南京": "CT_114",
    "武汉": "CT_50",
    "西安": "CT_77",
}


class BytedanceAdapter:
    """ByteDance jobs.bytedance.com — Playwright-based, verified working."""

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
        self._locations = cfg.get("location_codes", [])
        self._pool = playwright_pool  # may be None; created lazily
        self._own_pool = False

    async def _ensure_pool(self):
        """Lazily create a PlaywrightPool if one wasn't injected."""
        if self._pool is not None:
            return
        from collector.playwright_pool import PlaywrightPool

        self._pool = PlaywrightPool(max_pages=2)
        self._own_pool = True

    async def fetch_job_listings(
        self, location_filter: str | None = "北京"
    ) -> AsyncIterator[RawJobPosting]:
        await self._ensure_pool()

        # Resolve location codes
        location_codes: list[str] = []
        if self._locations:
            location_codes = list(self._locations)
        elif location_filter and location_filter in CITY_CODE_MAP:
            location_codes = [CITY_CODE_MAP[location_filter]]
        elif location_filter:
            location_codes = [location_filter]

        async with self._pool.page() as page:
            # Step 1: Navigate to landing page to get anti-bot cookies
            await page.goto(LANDING_URL, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(5000)

            # Step 2: Read CSRF cookie + exchange for JWT via csrf/token endpoint
            fresh_token = await page.evaluate(
                """
                async () => {
                    // Read the atsx-csrf-token cookie
                    const cookies = document.cookie.split('; ');
                    let csrfCookie = '';
                    for (const c of cookies) {
                        if (c.startsWith('atsx-csrf-token=')) {
                            csrfCookie = decodeURIComponent(c.split('=')[1]);
                            break;
                        }
                    }
                    if (!csrfCookie) return '';
                    // Exchange cookie for JWT token
                    const resp = await fetch('/api/v1/csrf/token', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'x-csrf-token': csrfCookie,
                        },
                        body: JSON.stringify({portal_entrance: 1}),
                    });
                    const data = await resp.json();
                    return (data.code === 0 && data.data && data.data.token) ? data.data.token : '';
                }
                """
            )

            if not fresh_token:
                return  # session setup failed

            offset = 0
            seen: set[str] = set()
            while True:
                body = {
                    "keyword": "",
                    "limit": self.page_size,
                    "offset": offset,
                    "job_category_id_list": [],
                    "tag_id_list": [],
                    "location_code_list": location_codes,
                    "subject_id_list": [],
                    "recruitment_id_list": [],
                    "portal_type": 2,
                    "job_function_id_list": [],
                    "storefront_id_list": [],
                    "portal_entrance": 1,
                }

                # Step 3: Call search API with fresh JWT token
                result = await page.evaluate(
                    """
                    async (params) => {
                        const body = JSON.parse(params.body);
                        const resp = await fetch('/api/v1/search/job/posts', {
                            method: 'POST',
                            headers: {
                                'Content-Type': 'application/json',
                                'x-csrf-token': params.token,
                            },
                            body: JSON.stringify(body),
                        });
                        if (!resp.ok) return {_error: resp.status};
                        return await resp.json();
                    }
                    """,
                    {"body": _json_dumps(body), "token": fresh_token},
                )

                if isinstance(result, dict) and "_error" in result:
                    break

                data = result
                if data.get("code") != 0:
                    break

                payload = data.get("data") or {}
                items = payload.get("job_post_list") or []
                total = int(payload.get("count") or payload.get("total") or 0)
                if not items:
                    break

                for item in items:
                    jid = str(item.get("id") or "")
                    if not jid or jid in seen:
                        continue
                    seen.add(jid)
                    yield RawJobPosting(
                        job_id_on_site=jid,
                        title=item.get("title") or "",
                        department=item.get("recruit_channel_name"),
                        location=item.get("city_name") or item.get("city"),
                        description=item.get("description")
                        or item.get("job_description"),
                        url=f"https://jobs.bytedance.com/experienced/position/{jid}/detail",
                        raw_published_at=str(item.get("create_time", "")),
                        employment_type=item.get("recruitment_type"),
                        experience=item.get("job_experience"),
                        education=item.get("job_degree"),
                        raw=item,
                    )

                offset += self.page_size
                if offset >= total:
                    break

    async def fetch_detail(self, job: RawJobPosting) -> RawJobPosting | None:
        return None


def _json_dumps(obj: Any) -> str:
    import json

    return json.dumps(obj, ensure_ascii=False)
