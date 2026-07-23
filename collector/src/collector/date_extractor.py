"""Date extraction — 5-layer fallback strategy.

Layers (see design.md §5):
1. listed           — explicit ISO date in raw_published_at or raw dict
2. inferred_relative — "3天前", "1周前", "2小时前", "刚刚"
3. api_metadata     — createTime / publishDate / create_time / etc in raw dict
4. url_pattern      — date encoded in URL path / job id
5. first_seen       — fallback: published_at stays NULL, source marks provenance
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from collector.adapters.base import RawJobPosting

# --- common API field names that carry publish dates ---
API_DATE_FIELDS: tuple[str, ...] = (
    "createTime", "create_time", "created_at", "createdAt",
    "publishTime", "publish_time", "published_at", "publishedAt",
    "publishDate", "publish_date", "postDate", "post_date",
    "gmt_create", "gmtCreate", "gmtModified", "updateTime", "update_time",
    "job_publish_time", "jobPublishTime",
    # Microsoft PCS uses Unix timestamps in these fields
    "postedTs", "creationTs", "postingDate", "lastModifiedTs",
)

# Patterns to try, in order.
ISO_PATTERNS: tuple[str, ...] = (
    r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})",  # 2024-03-15 / 2024/3/15 / 2024.03.15
    r"(\d{4})年(\d{1,2})月(\d{1,2})日",       # 2024年3月15日
)

RELATIVE_PATTERNS: tuple[tuple[re.Pattern[str], str, int], ...] = (
    (re.compile(r"刚刚|just now|秒前|^\d+\s*s"), "second", 0),
    (re.compile(r"(\d+)\s*分钟前|(\d+)\s*min"), "minute", 1),
    (re.compile(r"(\d+)\s*小时前|(\d+)\s*h(our)?\b"), "hour", 1),
    (re.compile(r"(\d+)\s*天前|(\d+)\s*d(ay)?"), "day", 1),
    (re.compile(r"(\d+)\s*周前|(\d+)\s*w(eek)?"), "week", 1),
    (re.compile(r"(\d+)\s*月前|(\d+)\s*month"), "month", 1),
    (re.compile(r"昨天|yesterday"), "day", 1),
    (re.compile(r"前天"), "day", 2),
)

URL_DATE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"/(?:job|jobs|position|posting)?/(\d{4})[-/_](\d{1,2})[-/_](\d{1,2})\b"),
    re.compile(r"\b(\d{4})(\d{2})(\d{2})\b"),  # 20240315
    re.compile(r"\b(\d{2})(\d{2})(\d{2})\b"),  # 240315 (YYMMDD)
)


@dataclass(frozen=True)
class ExtractedDate:
    value: date | None
    source: str  # listed / inferred_relative / api_metadata / url_pattern / first_seen


class DateExtractor:
    """Try layers in order; return first hit, else first_seen fallback."""

    MIN_PLAUSIBLE_YEAR = 2000

    def __init__(self, now: datetime | None = None) -> None:
        self._now = now

    @property
    def now(self) -> datetime:
        return self._now or datetime.now(UTC)

    def extract(self, raw: RawJobPosting) -> ExtractedDate:
        for source, fn in (
            ("listed", self._try_listed),
            ("inferred_relative", self._try_relative),
            ("api_metadata", self._try_api_metadata),
            ("url_pattern", self._try_url_pattern),
        ):
            d = fn(raw)
            if d is not None and self._plausible(d):
                return ExtractedDate(d, source)
        return ExtractedDate(None, "first_seen")

    # --- layer 1 ---
    def _try_listed(self, raw: RawJobPosting) -> date | None:
        """Only the explicit raw_published_at field. raw dict is layer 3."""
        candidate = raw.raw_published_at
        if candidate:
            return _parse_iso(candidate)
        return None

    # --- layer 2 ---
    def _try_relative(self, raw: RawJobPosting) -> date | None:
        text = raw.raw_published_at or ""
        if not text:
            return None
        for pat, unit, default_qty in RELATIVE_PATTERNS:
            m = pat.search(text)
            if not m:
                continue
            qty = default_qty
            if m.groups():
                # Pick first non-None captured group.
                for g in m.groups():
                    if g and g.isdigit():
                        qty = int(g)
                        break
            return self._shift(unit, qty)
        return None

    # --- layer 3 ---
    def _try_api_metadata(self, raw: RawJobPosting) -> date | None:
        if not raw.raw:
            return None
        for k in API_DATE_FIELDS:
            v = raw.raw.get(k)
            if v is None:
                continue
            d = _parse_iso(str(v)) or _parse_timestamp(str(v))
            if d:
                return d
        return None

    # --- layer 4 ---
    def _try_url_pattern(self, raw: RawJobPosting) -> date | None:
        url = raw.url or ""
        for pat in URL_DATE_PATTERNS:
            m = pat.search(url)
            if not m:
                continue
            yr, mo, day = (int(x) for x in m.groups())
            if yr < 100:
                yr += 2000
            try:
                return date(yr, mo, day)
            except ValueError:
                continue
        # job_id_on_site may also encode date
        for pat in URL_DATE_PATTERNS:
            m = pat.search(raw.job_id_on_site or "")
            if not m:
                continue
            yr, mo, day = (int(x) for x in m.groups())
            if yr < 100:
                yr += 2000
            try:
                return date(yr, mo, day)
            except ValueError:
                continue
        return None

    # --- helpers ---
    def _shift(self, unit: str, qty: int) -> date:
        now = self.now
        if unit == "second":
            return now.date()
        if unit == "minute":
            return (now - timedelta(minutes=qty)).date()
        if unit == "hour":
            return (now - timedelta(hours=qty)).date()
        if unit == "day":
            return (now - timedelta(days=qty)).date()
        if unit == "week":
            return (now - timedelta(weeks=qty)).date()
        if unit == "month":
            # Approximate month as 30 days.
            return (now - timedelta(days=30 * qty)).date()
        return now.date()

    def _plausible(self, d: date) -> bool:
        if d.year < self.MIN_PLAUSIBLE_YEAR:
            return False
        return d <= (self.now.date() + timedelta(days=1))


def _parse_iso(text: str) -> date | None:
    """Parse common ISO / CN date strings."""
    text = text.strip()
    for pat in ISO_PATTERNS:
        m = re.search(pat, text)
        if m:
            yr, mo, day = (int(x) for x in m.groups())
            try:
                return date(yr, mo, day)
            except ValueError:
                continue
    # Try datetime.fromisoformat (handles '2024-03-15T10:30:00' and similar).
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    return None


def _parse_timestamp(text: str) -> date | None:
    """Parse unix seconds or ms."""
    digits = re.sub(r"[^\d]", "", text)
    if len(digits) < 10:
        return None
    n = int(digits[:13]) if len(digits) >= 13 else int(digits[:10])
    # If ms form
    if len(digits) >= 13:
        return datetime.fromtimestamp(n / 1000, tz=UTC).date()
    return datetime.fromtimestamp(n, tz=UTC).date()
