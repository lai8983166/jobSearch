"""Company probe — quick 30-second evaluation before committing to scrape.

Strategy:
1. Open careers_url in Playwright (15s timeout)
2. Detect ATS from URL + HTML markers
3. Count SDE-relevant keywords on page (rough proxy for job volume)
4. Check if any JSON API was hit during page load
5. Score value (1-5) and cost (1-5), output recommendation (do/maybe/skip)

Recommendation feeds `run --all` (skips 'skip') and the dashboard.

This is intentionally rough — the goal is a fast triage, not perfect counting.
False positives are fine; false negatives (skipping a good source) are not.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import structlog

from collector.models import Company, ProbeResult

_log = structlog.get_logger("probe")


# Keywords whose presence in body text suggests an SDE-relevant posting.
_SDE_KEYWORDS: tuple[str, ...] = (
    "工程师", "开发", "研发",
    "developer", "engineer", "architect", "programmer",
    "backend", "frontend", "fullstack", "full stack",
    "algorithm", "ml engineer", "data scientist", "devops", "sre",
    "java", "python", "golang", "rust", "c++", "javascript", "typescript",
    "ios", "android", "客户端", "服务端", "算法",
)

# Non-SDE keywords that inflate the count falsely (dedupe).
_NON_SDE_NOISE: tuple[str, ...] = (
    "sales engineer", "field engineer", "solutions engineer",
    "marketing", "operation",
)


@dataclass
class ProbeFindings:
    ats_detected: str
    api_accessible: bool
    job_count_estimate: int
    sde_keyword_hits: int
    beijing_sde_estimate: int
    final_url: str
    error: str | None = None


def probe_company(company: Company, headless: bool = True, timeout_ms: int = 20000) -> ProbeResult:
    """Probe a single company. Returns a ProbeResult (not yet persisted)."""
    if not company.careers_url:
        return ProbeResult(
            company_id=company.id,
            careers_url_checked=None,
            ats_detected="unknown",
            api_accessible=False,
            job_count_estimate=0,
            beijing_sde_estimate=0,
            value_score=1,
            cost_score=5,
            recommendation="skip",
            skip_reason="no careers_url configured",
        )

    findings = _playwright_probe(company.careers_url, headless=headless, timeout_ms=timeout_ms)
    value = _score_value(findings.beijing_sde_estimate)
    cost = _score_cost(findings.ats_detected, findings.api_accessible)
    recommendation, skip_reason = _decide(value, cost, findings)

    notes_parts: list[str] = []
    if findings.error:
        notes_parts.append(f"error={findings.error}")
    notes_parts.append(f"final_url={findings.final_url}")
    if findings.sde_keyword_hits > 0:
        notes_parts.append(f"sde_hits={findings.sde_keyword_hits}")

    return ProbeResult(
        company_id=company.id,
        careers_url_checked=company.careers_url,
        ats_detected=findings.ats_detected,
        api_accessible=findings.api_accessible,
        job_count_estimate=findings.job_count_estimate,
        beijing_sde_estimate=findings.beijing_sde_estimate,
        value_score=value,
        cost_score=cost,
        recommendation=recommendation,
        skip_reason=skip_reason,
        notes=" | ".join(notes_parts),
    )


def _playwright_probe(url: str, headless: bool, timeout_ms: int) -> ProbeFindings:
    """Run Playwright, return findings. Imports are lazy so module loads without playwright."""
    from playwright.sync_api import sync_playwright

    api_hits: list[dict[str, Any]] = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=headless)
            ctx = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0",
                locale="zh-CN",
                viewport={"width": 1280, "height": 800},
            )
            page = ctx.new_page()

            def on_response(r):
                ct = r.headers.get("content-type", "")
                if "json" in ct and any(k in r.url.lower() for k in ("/api/", "wday/cxs", "search", "/jobs", "list")):
                    try:
                        body = r.text()[:1500]  # bigger window to capture jobPostings
                        api_hits.append({"url": r.url[:200], "body": body})
                    except Exception:
                        pass

            page.on("response", on_response)
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                # SPAs need time to fetch + render; 7s is a reasonable trade-off.
                page.wait_for_timeout(7000)
            except Exception as e:
                browser.close()
                return ProbeFindings(
                    ats_detected="unknown",
                    api_accessible=False,
                    job_count_estimate=0,
                    sde_keyword_hits=0,
                    beijing_sde_estimate=0,
                    final_url=url,
                    error=f"navigation: {type(e).__name__}: {str(e)[:100]}",
                )

            final_url = page.url
            html = page.content()
            try:
                body_text = page.inner_text("body")
            except Exception:
                body_text = ""
            browser.close()
    except Exception as e:
        return ProbeFindings(
            ats_detected="unknown",
            api_accessible=False,
            job_count_estimate=0,
            sde_keyword_hits=0,
            beijing_sde_estimate=0,
            final_url=url,
            error=f"playwright: {type(e).__name__}: {str(e)[:100]}",
        )

    ats = _detect_ats(final_url, html)
    sde_hits = _count_sde_keywords(body_text)
    job_count = _count_job_cards(html, body_text)
    # If API was hit, use it for more accurate count
    api_job_count = _extract_job_count_from_api(api_hits)
    if api_job_count and api_job_count > job_count:
        job_count = api_job_count
    # Rough estimate: 1/4 of SDE keyword hits OR API job count / 4 are Beijing-relevant
    beijing_sde_estimate = max(sde_hits // 4, api_job_count // 4, 0)
    api_accessible = _check_api_accessible(api_hits)

    return ProbeFindings(
        ats_detected=ats,
        api_accessible=api_accessible,
        job_count_estimate=job_count,
        sde_keyword_hits=sde_hits,
        beijing_sde_estimate=beijing_sde_estimate,
        final_url=final_url,
    )


def _detect_ats(url: str, html: str) -> str:
    url_lower = url.lower()
    html_lower = html.lower()
    combined = url_lower + " " + html_lower
    if "myworkdayjobs.com" in combined or "wday/cxs" in combined:
        return "workday"
    if "app.mokahr.com/portal" in combined or re.search(r"mokahr\.com/portal/[a-z0-9_-]+", combined):
        return "moka"
    if "mokahr.com" in combined or "static-ats.mokahr.com" in combined:
        return "moka_custom"
    if "phenompeople.com" in combined:
        return "phenom"
    if "greenhouse.io" in combined or "boards.greenhouse.io" in combined:
        return "greenhouse"
    if "lever.co" in combined:
        return "lever"
    if "beisen" in combined or "ixiaoyun" in combined:
        return "beisen"
    if "jobs.feishu.cn" in combined:
        return "feishu_recruit"
    if "apply.careers.microsoft.com" in url_lower or "careers.microsoft.com" in url_lower:
        return "microsoft_pcs"
    if any(m in html for m in ["__NEXT_DATA__", '<div id="app"></div>', "window.__INITIAL_STATE__"]):
        return "spa_unknown"
    return "unknown"


def _count_sde_keywords(body_text: str) -> int:
    if not body_text:
        return 0
    lower = body_text.lower()
    # Subtract obvious noise (each occurrence counts as -1, but floor at 0).
    noise = sum(lower.count(n) for n in _NON_SDE_NOISE)
    hits = sum(lower.count(kw.lower()) for kw in _SDE_KEYWORDS)
    return max(hits - noise * 2, 0)


def _count_job_cards(html: str, body_text: str) -> int:
    """Count elements that look like job cards."""
    # Try common class patterns
    patterns = [
        r'class="[^"]*\bjob[^"]*-card\b[^"]*"',
        r'class="[^"]*\bposition[^"]*-card\b[^"]*"',
        r'data-testid="[^"]*job[^"]*"',
        r'<li[^>]*class="[^"]*job[^"]*"',
        r'<article[^>]*>',
    ]
    max_count = 0
    for pat in patterns:
        n = len(re.findall(pat, html, re.IGNORECASE))
        max_count = max(max_count, n)
    return max_count


def _check_api_accessible(api_hits: list[dict]) -> bool:
    """Heuristic: any API response that looks like real job data (not error)."""
    for hit in api_hits:
        body = hit.get("body", "")
        # Look for job-list-shape JSON markers
        has_data = any(m in body for m in [
            '"jobPostings"', '"positions"', '"job_post_list"',
            '"list":[', '"Posts"', '"result"',
        ])
        is_error = any(err in body for err in [
            '"errorCode"', '"status": 4', '"status":"fail"',
            '"code":-3', '"message":"未',
        ])
        if has_data and not is_error:
            return True
    return False


def _extract_job_count_from_api(api_hits: list[dict]) -> int:
    """Best-effort: pull a `total`/`count`/`Count` number from any successful API hit."""
    import json as _json
    import re as _re

    for hit in api_hits:
        body = hit.get("body", "")
        if not body:
            continue
        # Skip obvious errors
        if any(err in body for err in ['"errorCode"', '"code":-3', '"status": 4']):
            continue
        # Try parse + walk common count keys
        try:
            data = _json.loads(body)
        except Exception:
            # Try regex as fallback
            m = _re.search(r'"(?:total|count|Count|totalCount)"\s*:\s*(\d+)', body)
            if m:
                return int(m.group(1))
            continue
        # Walk known shapes
        for path in (
            ["total"], ["count"], ["totalCount"], ["Count"],
            ["data", "total"], ["data", "count"], ["data", "totalCount"],
            ["data", "Count"], ["Data", "Count"],
        ):
            node = data
            ok = True
            for k in path:
                if isinstance(node, dict) and k in node:
                    node = node[k]
                else:
                    ok = False
                    break
            if ok and isinstance(node, int) and node > 0:
                return node
    return 0


def _score_value(beijing_sde_estimate: int) -> int:
    if beijing_sde_estimate >= 50:
        return 5
    if beijing_sde_estimate >= 20:
        return 4
    if beijing_sde_estimate >= 8:
        return 3
    if beijing_sde_estimate >= 3:
        return 2
    return 1


def _score_cost(ats: str, api_accessible: bool) -> int:
    if api_accessible:
        return 1
    scores = {
        "workday": 2,
        "moka": 2,
        "feishu_recruit": 2,
        "microsoft_pcs": 1,  # we have a verified adapter
        "moka_custom": 4,  # encrypted API
        "beisen": 4,  # needs session
        "spa_unknown": 3,
        "phenom": 3,
        "greenhouse": 3,
        "lever": 3,
        "unknown": 4,
    }
    return scores.get(ats, 4)


def _decide(value: int, cost: int, findings: ProbeFindings) -> tuple[str, str | None]:
    """Return (recommendation, skip_reason_if_skip)."""
    if findings.error:
        return "skip", f"probe failed: {findings.error[:80]}"
    if findings.beijing_sde_estimate == 0 and findings.sde_keyword_hits < 5:
        return "skip", "no SDE-relevant content detected on landing page"
    if value <= 1 and cost >= 4:
        return "skip", f"low value (v={value}) + high cost (c={cost})"
    if value <= 2 and cost >= 4:
        return "skip", f"low value (v={value}) + high cost (c={cost})"

    # Clear "do": high value OR (decent value + low cost)
    if value >= 4 and cost <= 3:
        return "do", None
    if value >= 3 and cost <= 2:
        return "do", None
    if value >= 2 and cost <= 2:
        return "do", None
    # Middle: maybe
    if value >= 3 and cost <= 3:
        return "maybe", None
    if value >= 2 and cost <= 3:
        return "maybe", None
    # Anything else with high cost → skip
    return "skip", f"weak signal (v={value}, c={cost})"
