"""Date extractor tests — covers each layer + edge cases."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from collector.adapters.base import RawJobPosting
from collector.date_extractor import DateExtractor

NOW = datetime(2024, 7, 20, 12, 0, tzinfo=UTC)


def _raw(**kw) -> RawJobPosting:
    base = {"job_id_on_site": "abc", "title": "x", "url": "https://x"}
    base.update(kw)
    return RawJobPosting(**base)


@pytest.fixture
def ex() -> DateExtractor:
    return DateExtractor(now=NOW)


# --- layer 1: listed ---

@pytest.mark.parametrize("text,expected", [
    ("2024-03-15", date(2024, 3, 15)),
    ("2024/3/15", date(2024, 3, 15)),
    ("2024.03.15", date(2024, 3, 15)),
    ("2024年3月15日", date(2024, 3, 15)),
    ("2024-03-15T10:30:00Z", date(2024, 3, 15)),
    ("发布于 2024-03-15", date(2024, 3, 15)),
])
def test_listed_layer(ex, text, expected):
    r = _raw(raw_published_at=text)
    out = ex.extract(r)
    assert out.value == expected
    assert out.source == "listed"


def test_listed_ignores_implausible(ex):
    # 1999 is before MIN_PLAUSIBLE_YEAR
    r = _raw(raw_published_at="1999-03-15")
    out = ex.extract(r)
    assert out.source != "listed"


def test_listed_ignores_future(ex):
    r = _raw(raw_published_at="2099-03-15")
    out = ex.extract(r)
    assert out.source != "listed"


# --- layer 2: inferred_relative ---

@pytest.mark.parametrize("text,expected_days_ago", [
    ("刚刚", 0),
    ("5 分钟前", 0),
    ("2 小时前", 0),
    ("3天前", 3),
    ("1周前", 7),
    ("2 月前", 60),
    ("昨天", 1),
    ("前天", 2),
])
def test_relative_layer(ex, text, expected_days_ago):
    r = _raw(raw_published_at=text)
    out = ex.extract(r)
    assert out.source == "inferred_relative"
    assert (NOW.date() - out.value).days == expected_days_ago


# --- layer 3: api_metadata ---

def test_api_metadata_iso(ex):
    r = _raw(raw={"createTime": "2024-03-15T08:00:00"})
    out = ex.extract(r)
    assert out.value == date(2024, 3, 15)
    assert out.source == "api_metadata"


def test_api_metadata_timestamp_ms(ex):
    # 2024-03-15 08:00 UTC = 1710489600 s = 1710489600000 ms
    r = _raw(raw={"publishDate": 1710489600000})
    out = ex.extract(r)
    assert out.value == date(2024, 3, 15)
    assert out.source == "api_metadata"


def test_api_metadata_various_keys(ex):
    for key in ("publish_time", "created_at", "gmt_create", "jobPublishTime"):
        r = _raw(raw={key: "2024-03-15"})
        out = ex.extract(r)
        assert out.source == "api_metadata", key
        assert out.value == date(2024, 3, 15)


# --- layer 4: url_pattern ---

def test_url_pattern_iso(ex):
    r = _raw(url="https://jobs.example.com/job/2024-03-15-12345")
    out = ex.extract(r)
    assert out.value == date(2024, 3, 15)
    assert out.source == "url_pattern"


def test_url_pattern_compact(ex):
    r = _raw(url="https://jobs.example.com/20240315/12345")
    out = ex.extract(r)
    assert out.value == date(2024, 3, 15)
    assert out.source == "url_pattern"


def test_url_pattern_yymmdd_in_jobid(ex):
    r = _raw(job_id_on_site="240315-abc", url="https://x")
    out = ex.extract(r)
    assert out.value == date(2024, 3, 15)
    assert out.source == "url_pattern"


# --- layer 5: first_seen fallback ---

def test_first_seen_fallback(ex):
    r = _raw()
    out = ex.extract(r)
    assert out.value is None
    assert out.source == "first_seen"


def test_all_layers_fail(ex):
    r = _raw(
        raw_published_at="garbage text",
        url="https://jobs.example.com/no-date-here",
        raw={"noDate": "xxx"},
    )
    out = ex.extract(r)
    assert out.value is None
    assert out.source == "first_seen"


# --- layer precedence ---

def test_listed_beats_relative(ex):
    # raw_published_at looks like ISO; should pick listed, not relative.
    r = _raw(raw_published_at="2024-03-15")
    out = ex.extract(r)
    assert out.source == "listed"


def test_listed_in_raw_published_at_beats_api(ex):
    r = _raw(raw_published_at="2024-03-15", raw={"createTime": "2024-04-20"})
    out = ex.extract(r)
    assert out.source == "listed"
    assert out.value == date(2024, 3, 15)


def test_relative_beats_api(ex):
    # raw_published_at is "3天前"; should prefer relative over API.
    r = _raw(raw_published_at="3天前", raw={"createTime": "2024-04-20"})
    out = ex.extract(r)
    assert out.source == "inferred_relative"


def test_api_beats_url(ex):
    r = _raw(
        url="https://x/2024-01-01/job",
        raw={"createTime": "2024-03-15"},
    )
    out = ex.extract(r)
    assert out.source == "api_metadata"
