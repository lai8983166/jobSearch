"""Storage upsert / snapshot / mark_removed tests."""

from __future__ import annotations

from datetime import date, datetime

import pytest

from collector.date_extractor import ExtractedDate
from collector.models import JobPosting, JobSnapshot
from collector.normalizer import NormalizedJob
from collector.storage.repository import Storage

NOW = datetime(2024, 7, 20, 12, 0)  # naive UTC, matches SQLite storage


def _job(**kw) -> NormalizedJob:
    base = {
        "job_id_on_site": "abc-1",
        "title": "Java 后端",
        "url": "https://x/abc-1",
        "department": "技术部",
        "location": "北京",
        "job_category": "backend",
        "recruitment_type": "social",
    }
    base.update(kw)
    return NormalizedJob(**base)


def _extracted(d: date | None = None, source: str = "first_seen") -> ExtractedDate:
    return ExtractedDate(value=d, source=source)


@pytest.fixture
def company_id(tmp_db):
    from collector.models import Company

    c = Company(name="字节跳动", cities=["北京"], enabled=True)
    tmp_db.add(c)
    tmp_db.commit()
    tmp_db.refresh(c)
    return c.id


def test_upsert_new(tmp_db, company_id):
    s = Storage(tmp_db)
    res = s.upsert(
        company_id=company_id,
        job=_job(),
        extracted=_extracted(date(2024, 7, 1), "listed"),
        now=NOW,
    )
    tmp_db.commit()
    assert res.action == "added"
    p = tmp_db.get(JobPosting, res.job_posting_id)
    assert p.title == "Java 后端"
    assert p.published_at == date(2024, 7, 1)
    assert p.published_at_source == "listed"
    assert p.first_seen_at == NOW
    assert p.last_seen_at == NOW
    assert p.removed_at is None


def test_upsert_unchanged(tmp_db, company_id):
    s = Storage(tmp_db)
    s.upsert(company_id=company_id, job=_job(), extracted=_extracted(date(2024, 7, 1), "listed"), now=NOW)
    tmp_db.commit()
    res2 = s.upsert(company_id=company_id, job=_job(), extracted=_extracted(date(2024, 7, 1), "listed"), now=NOW)
    tmp_db.commit()
    assert res2.action == "unchanged"
    # No snapshot should have been written for unchanged.
    snaps = tmp_db.exec(JobSnapshot.__table__.select()).all()
    # SQLModel select returns Row objects; check count via query.
    from sqlmodel import select
    snaps = tmp_db.exec(select(JobSnapshot)).all()
    assert len(snaps) == 0


def test_upsert_title_change_creates_snapshot(tmp_db, company_id):
    s = Storage(tmp_db)
    s.upsert(company_id=company_id, job=_job(), extracted=_extracted(date(2024, 7, 1), "listed"), now=NOW)
    tmp_db.commit()

    updated = _job(title="高级 Java 后端")
    res = s.upsert(company_id=company_id, job=updated, extracted=_extracted(date(2024, 7, 1), "listed"), now=NOW)
    tmp_db.commit()
    assert res.action == "updated"

    from sqlmodel import select

    snaps = tmp_db.exec(select(JobSnapshot).order_by(JobSnapshot.id)).all()
    assert len(snaps) == 1
    assert "title" in snaps[0].field_changes
    assert snaps[0].field_changes["title"]["old"] == "Java 后端"
    assert snaps[0].field_changes["title"]["new"] == "高级 Java 后端"


def test_upsert_publish_date_backfill(tmp_db, company_id):
    """first_seen → listed upgrade path."""
    s = Storage(tmp_db)
    # First fetch: no date available.
    r1 = s.upsert(company_id=company_id, job=_job(), extracted=_extracted(None, "first_seen"), now=NOW)
    tmp_db.commit()
    p = tmp_db.get(JobPosting, r1.job_posting_id)
    assert p.published_at is None
    assert p.published_at_source == "first_seen"

    # Second fetch: detail page now reveals a real date.
    r2 = s.upsert(company_id=company_id, job=_job(), extracted=_extracted(date(2024, 6, 15), "listed"), now=NOW)
    tmp_db.commit()
    assert r2.action == "updated"

    p = tmp_db.get(JobPosting, r2.job_posting_id)
    assert p.published_at == date(2024, 6, 15)
    assert p.published_at_source == "listed"


def test_upsert_reactivates_removed(tmp_db, company_id):
    s = Storage(tmp_db)
    r1 = s.upsert(company_id=company_id, job=_job(), extracted=_extracted(None, "first_seen"), now=NOW)
    tmp_db.commit()
    removed = s.mark_removed(company_id=company_id, active_ids=set(), now=NOW)
    tmp_db.commit()
    assert removed == 1
    p = tmp_db.get(JobPosting, r1.job_posting_id)
    assert p.removed_at == NOW

    # Reappears
    r2 = s.upsert(company_id=company_id, job=_job(), extracted=_extracted(None, "first_seen"), now=NOW)
    tmp_db.commit()
    assert r2.action == "updated"
    p = tmp_db.get(JobPosting, r2.job_posting_id)
    assert p.removed_at is None


def test_mark_removed_only_touches_company(tmp_db, company_id):
    from collector.models import Company

    other = Company(name="腾讯", cities=["北京"], enabled=True)
    tmp_db.add(other)
    tmp_db.commit()
    tmp_db.refresh(other)

    s = Storage(tmp_db)
    s.upsert(company_id=company_id, job=_job(job_id_on_site="a"), extracted=_extracted(), now=NOW)
    s.upsert(company_id=other.id, job=_job(job_id_on_site="b"), extracted=_extracted(), now=NOW)
    tmp_db.commit()

    removed = s.mark_removed(company_id=company_id, active_ids=set(), now=NOW)
    assert removed == 1  # only company A's job


def test_mark_removed_skips_already_removed(tmp_db, company_id):
    s = Storage(tmp_db)
    s.upsert(company_id=company_id, job=_job(), extracted=_extracted(), now=NOW)
    tmp_db.commit()
    s.mark_removed(company_id=company_id, active_ids=set(), now=NOW)
    tmp_db.commit()
    # Run again — should not double-count
    removed = s.mark_removed(company_id=company_id, active_ids=set(), now=NOW)
    tmp_db.commit()
    assert removed == 0
