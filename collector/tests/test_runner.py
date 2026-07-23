"""End-to-end smoke test — CollectionRunner + EchoAdapter exercises the whole pipeline.

Verifies:
- SdeFilter rejects non-tech roles (销售) and recruitment types (实习)
- City post-filter drops non-北京 jobs (Python 上海)
- Normalizer classifies job_category
- DateExtractor picks correct source per posting (listed / api_metadata / inferred_relative / first_seen)
- Storage inserts + dedupes on rerun
- mark_removed clears jobs no longer in fetch
- CollectionRun row recorded with correct counts
"""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlmodel import Session, SQLModel, select

from collector.adapters.registry import default_registry
from collector.config import Settings
from collector.models import CollectionRun, Company, JobPosting, JobSnapshot
from collector.runner import CollectionRunner


@pytest.fixture
def engine(tmp_path):
    e = create_engine(
        f"sqlite:///{tmp_path}/test.db",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(e)
    return e


@pytest.fixture
def company(engine):
    with Session(engine, expire_on_commit=False) as s:
        c = Company(
            name="测试公司",
            cities=["北京"],
            enabled=True,
            adapter_type="echo",
            adapter_config={},
        )
        s.add(c)
        s.commit()
        s.refresh(c)
        return c


@pytest.fixture
def runner(engine):
    return CollectionRunner(
        engine=engine,
        registry=default_registry(),
        settings=Settings(),
    )


def test_end_to_end_smoke(runner, company, engine):
    result = runner.run_company(company)

    # DEFAULT_POSTINGS has 7 entries:
    #   echo-1 Java 后端 (北京, listed)        → added
    #   echo-2 前端 (北京, api_metadata)        → added
    #   echo-3 销售经理 (北京)                  → filtered (blacklist)
    #   echo-4 Java 实习 (北京)                 → filtered (internship)
    #   echo-5 AI 产品经理 (北京)               → added (PM exception)
    #   echo-6 算法 (北京, inferred_relative)   → added
    #   echo-7 Python (上海)                    → filtered at adapter layer (北京 city filter)
    assert result.status == "success"
    assert result.jobs_added == 4
    # echo-7 dropped at adapter layer (not counted), echo-3/echo-4 filtered at runner
    assert result.jobs_filtered_out == 2
    assert result.jobs_removed == 0

    with Session(engine) as s:
        jobs = s.exec(select(JobPosting).where(JobPosting.company_id == company.id)).all()
        assert len(jobs) == 4
        ids = {j.job_id_on_site for j in jobs}
        assert ids == {"echo-1", "echo-2", "echo-5", "echo-6"}

        by_id = {j.job_id_on_site: j for j in jobs}
        # Date extraction sources
        assert by_id["echo-1"].published_at == date(2024, 7, 1)
        assert by_id["echo-1"].published_at_source == "listed"
        assert by_id["echo-2"].published_at == date(2024, 7, 10)
        assert by_id["echo-2"].published_at_source == "api_metadata"
        # echo-6 raw_published_at is "3天前" → inferred_relative, value depends on now
        assert by_id["echo-6"].published_at_source == "inferred_relative"
        # echo-5 AI 产品经理 → pm_tech category, no date → first_seen
        assert by_id["echo-5"].job_category == "pm_tech"
        assert by_id["echo-5"].published_at is None
        assert by_id["echo-5"].published_at_source == "first_seen"

        # CollectionRun row
        runs = s.exec(select(CollectionRun)).all()
        assert len(runs) == 1
        assert runs[0].status == "success"
        assert runs[0].jobs_added == 4


def test_rerun_idempotent(runner, company, engine):
    runner.run_company(company)
    result2 = runner.run_company(company)

    # All 4 jobs unchanged on second run
    assert result2.status == "success"
    assert result2.jobs_added == 0
    assert result2.jobs_updated == 0
    assert result2.jobs_unchanged == 4

    with Session(engine) as s:
        snaps = s.exec(select(JobSnapshot)).all()
        assert len(snaps) == 0  # no changes → no snapshots


def test_mark_removed_on_shrink(runner, company, engine):
    runner.run_company(company)
    # Reconfigure to drop two postings
    with Session(engine, expire_on_commit=False) as s:
        company.adapter_config = {"postings": [
            {"job_id_on_site": "echo-1", "title": "Java 后端", "location": "北京", "url": "u1"},
            {"job_id_on_site": "echo-2", "title": "前端", "location": "北京", "url": "u2"},
        ]}
        s.add(company)
        s.commit()

    result = runner.run_company(company)
    assert result.jobs_removed == 2  # echo-5 and echo-6 disappeared

    with Session(engine) as s:
        removed = s.exec(
            select(JobPosting).where(
                JobPosting.company_id == company.id,
                JobPosting.removed_at.is_(None),  # type: ignore[attr-defined]
            )
        ).all()
        assert len(removed) == 2


def test_unknown_adapter_type(engine):
    with Session(engine, expire_on_commit=False) as s:
        c = Company(name="X", cities=["北京"], enabled=True, adapter_type="nonexistent")
        s.add(c)
        s.commit()
        s.refresh(c)
        runner = CollectionRunner(engine=engine, registry=default_registry(), settings=Settings())
        result = runner.run_company(c)
    assert result.status == "failed"
    assert result.error and "nonexistent" in result.error
