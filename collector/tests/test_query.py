"""Tests for query helpers — parse_since, build_query, formatters."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine
from sqlmodel import Session, SQLModel

from collector.models import Company, JobPosting
from collector.query import (
    QueryFilter,
    fetch,
    parse_since,
    to_csv,
    to_json,
    to_table,
)

NOW = datetime(2024, 7, 20, 12, 0)


@pytest.fixture
def engine_with_data(tmp_path):
    e = create_engine(
        f"sqlite:///{tmp_path}/q.db", connect_args={"check_same_thread": False}
    )
    SQLModel.metadata.create_all(e)
    with Session(e, expire_on_commit=False) as s:
        c1 = Company(name="腾讯", category="大厂", cities=["北京"], enabled=True)
        c2 = Company(name="字节", category="大厂", cities=["北京"], enabled=True)
        s.add_all([c1, c2])
        s.commit()
        s.refresh(c1)
        s.refresh(c2)
        from datetime import date

        jobs = [
            JobPosting(
                company_id=c1.id, job_id_on_site="t1", title="Java 后端",
                location="北京", job_category="backend", recruitment_type="social",
                published_at=date(2024, 7, 15), published_at_source="listed",
                first_seen_at=NOW, last_seen_at=NOW,
                url="https://tencent.com/1",
            ),
            JobPosting(
                company_id=c1.id, job_id_on_site="t2", title="算法工程师 推荐",
                location="北京", job_category="algorithm", recruitment_type="social",
                published_at=date(2024, 7, 10), published_at_source="api_metadata",
                first_seen_at=NOW, last_seen_at=NOW,
                url="https://tencent.com/2",
            ),
            JobPosting(
                company_id=c1.id, job_id_on_site="t3", title="Java 实习",
                location="北京", job_category="backend", recruitment_type="internship",
                first_seen_at=NOW, last_seen_at=NOW,
                url="https://tencent.com/3",
            ),
            JobPosting(
                company_id=c2.id, job_id_on_site="b1", title="Python 工程师",
                location="上海", job_category="backend", recruitment_type="social",
                published_at=date(2024, 7, 18), published_at_source="listed",
                first_seen_at=NOW, last_seen_at=NOW,
                url="https://bytedance.com/1",
            ),
        ]
        s.add_all(jobs)
        s.commit()
    return e


# --- parse_since ---

def test_parse_since_none():
    assert parse_since(None) is None
    assert parse_since("all") is None


def test_parse_since_relative():
    now = datetime(2024, 7, 20, tzinfo=UTC)
    assert parse_since("7d", now=now) == now - __import__("datetime").timedelta(days=7)
    assert parse_since("1w", now=now) == now - __import__("datetime").timedelta(days=7)
    assert parse_since("1m", now=now) == now - __import__("datetime").timedelta(days=30)


def test_parse_since_absolute():
    result = parse_since("2024-01-15")
    assert result.year == 2024
    assert result.month == 1
    assert result.day == 15


def test_parse_since_invalid():
    with pytest.raises(ValueError):
        parse_since("garbage")


# --- build_query / fetch ---

def test_fetch_no_filter(engine_with_data):
    with Session(engine_with_data) as s:
        rows = fetch(s, QueryFilter(limit=0))
    # 3 active social jobs (internship filtered out)
    assert len(rows) == 3


def test_fetch_by_company(engine_with_data):
    with Session(engine_with_data) as s:
        rows = fetch(s, QueryFilter(company="腾讯", limit=0))
    assert len(rows) == 2  # t1 + t2 (t3 is internship, filtered)


def test_fetch_search(engine_with_data):
    with Session(engine_with_data) as s:
        rows = fetch(s, QueryFilter(search="Java", limit=0))
    assert len(rows) == 1
    assert rows[0][0].title == "Java 后端"


def test_fetch_by_category(engine_with_data):
    with Session(engine_with_data) as s:
        rows = fetch(s, QueryFilter(category="algorithm", limit=0))
    assert len(rows) == 1
    assert rows[0][0].job_category == "algorithm"


def test_fetch_by_city(engine_with_data):
    with Session(engine_with_data) as s:
        rows = fetch(s, QueryFilter(city="上海", limit=0))
    assert len(rows) == 1
    assert rows[0][0].location == "上海"


def test_fetch_since_uses_or_semantics(engine_with_data):
    """--since filter uses OR: published_at OR first_seen_at >= cutoff."""
    # All 3 active jobs have first_seen_at=2024-07-20 (>= 2024-07-17) → all match
    with Session(engine_with_data) as s:
        rows = fetch(s, QueryFilter(since=datetime(2024, 7, 17), limit=0))
    assert len(rows) == 3


def test_fetch_since_published_at_only(engine_with_data):
    """Direct check: filter on published_at alone yields only recent-published jobs."""
    from datetime import date as date_cls

    from sqlmodel import select as sm_select

    with Session(engine_with_data) as s:
        stmt = (
            sm_select(JobPosting, Company)
            .join(Company, JobPosting.company_id == Company.id)
            .where(JobPosting.published_at >= date_cls(2024, 7, 17))
        )
        rows = list(s.exec(stmt).all())
    # Only b1 (2024-07-18) qualifies
    assert len(rows) == 1
    assert rows[0][1].name == "字节"


def test_fetch_include_internship(engine_with_data):
    with Session(engine_with_data) as s:
        rows = fetch(s, QueryFilter(include_internship=True, limit=0))
    assert len(rows) == 4  # now includes t3


def test_fetch_include_removed(engine_with_data):
    # Mark one as removed
    with Session(engine_with_data) as s:
        from sqlmodel import select
        target = s.exec(select(JobPosting).where(JobPosting.job_id_on_site == "t1")).one()
        target.removed_at = NOW
        s.add(target)
        s.commit()

    with Session(engine_with_data) as s:
        default_rows = fetch(s, QueryFilter(limit=0))
        all_rows = fetch(s, QueryFilter(include_removed=True, limit=0))
    # t1 now removed: default excludes it
    assert any(r[0].job_id_on_site == "t1" for r in all_rows)
    assert not any(r[0].job_id_on_site == "t1" for r in default_rows)


def test_fetch_limit(engine_with_data):
    with Session(engine_with_data) as s:
        rows = fetch(s, QueryFilter(limit=2))
    assert len(rows) == 2


# --- formatters ---

def test_to_json(engine_with_data):
    with Session(engine_with_data) as s:
        rows = fetch(s, QueryFilter(limit=2))
    j = to_json(rows)
    import json
    parsed = json.loads(j)
    assert isinstance(parsed, list)
    assert len(parsed) == 2
    assert "title" in parsed[0]
    assert "company" in parsed[0]


def test_to_csv(engine_with_data):
    with Session(engine_with_data) as s:
        rows = fetch(s, QueryFilter(limit=2))
    csv_out = to_csv(rows)
    lines = csv_out.strip().split("\n")
    assert len(lines) == 3  # header + 2 rows
    assert "company" in lines[0]


def test_to_table_empty():
    assert to_table([]) == "(no rows)"


def test_to_table(engine_with_data):
    with Session(engine_with_data) as s:
        rows = fetch(s, QueryFilter(limit=2))
    table = to_table(rows)
    lines = table.split("\n")
    assert len(lines) >= 3  # header + separator + rows
    assert "title" in lines[0]
