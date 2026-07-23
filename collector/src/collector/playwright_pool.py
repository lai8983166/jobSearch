"""Playwright pool — lazy-init single browser, page concurrency, SPA detection.

Adapters that flag `requires_js=True` in adapter_config (or whose response matches
SPA heuristics) route through here instead of the plain HttpClient.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog

DEFAULT_MAX_PAGES = 4
DEFAULT_NAV_TIMEOUT_MS = 30_000


class PlaywrightPool:
    def __init__(self, max_pages: int = DEFAULT_MAX_PAGES) -> None:
        self._max_pages = max_pages
        self._browser = None
        self._playwright = None
        self._page_sem = asyncio.Semaphore(max_pages)
        self._log = structlog.get_logger("playwright_pool")
        self._started = False

    async def start(self) -> None:
        if self._started:
            return
        from playwright.async_api import async_playwright

        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(headless=True)
        self._started = True
        self._log.info("playwright_started", max_pages=self._max_pages)

    async def stop(self) -> None:
        if self._browser is not None:
            await self._browser.close()
            self._browser = None
        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None
        self._started = False

    async def __aenter__(self) -> PlaywrightPool:
        await self.start()
        return self

    async def __aexit__(self, *_exc) -> None:
        await self.stop()

    @asynccontextmanager
    async def page(self) -> AsyncIterator:
        async with self._page_sem:
            await self.start()
            page = await self._browser.new_page()
            try:
                yield page
            finally:
                await page.close()

    async def render(
        self,
        url: str,
        *,
        wait_until: str = "networkidle",
        timeout_ms: int = DEFAULT_NAV_TIMEOUT_MS,
    ) -> str:
        async with self.page() as page:
            await page.goto(url, wait_until=wait_until, timeout=timeout_ms)
            return await page.content()


def is_spa_response(content: str, headers: dict | None = None) -> bool:
    """Detect whether a fetched HTML response is a JS-rendered SPA shell.

    Triggers:
    - Presence of `__NEXT_DATA__` / `window.__INITIAL_STATE__` (Next.js, Vue)
    - Body is just `<div id="app"></div>` / `<div id="root"></div>`
    - Very small HTML with one or more `<script>` tags but no real content
    """
    if not content:
        return False
    markers = (
        "__NEXT_DATA__",
        "window.__INITIAL_STATE__",
        "window.__NUXT__",
        "<div id=\"app\"></div>",
        "<div id=\"root\"></div>",
        "<div id=app></div>",
    )
    if any(m in content for m in markers):
        return True
    # Suspicious: small HTML with script tags but no main content.
    return (
        len(content) < 2000
        and "<script" in content
        and "<main" not in content
        and "<article" not in content
    )
