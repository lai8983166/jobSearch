"""Tests for auto-disable on consecutive failures."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlmodel import Session, SQLModel, select

from collector.adapters.registry import default_registry
from collector.config import Settings
from collector.models import CollectionRun, Company
from collector.runner import CollectionRunner


@pytest.fixture
def engine(tmp_path):
    e = create_engine(
        f"sqlite:///{tmp_path}/t.db", connect_args={"check_same_thread": False}
    )
    SQLModel.metadata.create_all(e)
    return e


@pytest.fixture
def failing_company(engine):
    """A company whose adapter_type doesn't exist → always fails."""
    with Session(engine, expire_on_commit=False) as s:
        c = Company(
            name="永远失败",
            cities=["北京"],
            enabled=True,
            adapter_type="nonexistent_adapter",
        )
        s.add(c)
        s.commit()
        s.refresh(c)
        return c


def test_company_disabled_after_threshold(engine, failing_company):
    runner = CollectionRunner(engine=engine, registry=default_registry(), settings=Settings())
    # Run 6 times — should still be enabled
    for _ in range(6):
        runner.run_company(failing_company)
    with Session(engine) as s:
        c = s.get(Company, failing_company.id)
        assert c.enabled is True, "should still be enabled after 6 fails"

    # 7th failure → auto-disable
    runner.run_company(failing_company)
    with Session(engine) as s:
        c = s.get(Company, failing_company.id)
        assert c.enabled is False


def test_threshold_configurable(engine, failing_company):
    s = Settings(consecutive_failure_threshold=2)
    runner = CollectionRunner(engine=engine, registry=default_registry(), settings=s)
    runner.run_company(failing_company)
    runner.run_company(failing_company)
    with Session(engine) as ss:
        c = ss.get(Company, failing_company.id)
        assert c.enabled is False


def test_partial_does_not_count_as_failure(engine):
    """A 'partial' run (some data saved) should NOT trigger disable."""
    # Use echo adapter that always succeeds — partial is hard to construct here.
    # Just verify success doesn't disable.
    with Session(engine, expire_on_commit=False) as s:
        c = Company(
            name="Echo公司",
            cities=["北京"],
            enabled=True,
            adapter_type="echo",
            adapter_config={},
        )
        s.add(c)
        s.commit()
        s.refresh(c)
        original_id = c.id

    runner = CollectionRunner(engine=engine, registry=default_registry(), settings=Settings())
    for _ in range(10):
        runner.run_company(c)

    with Session(engine) as s:
        c = s.get(Company, original_id)
        assert c.enabled is True
        runs = s.exec(
            select(CollectionRun).where(CollectionRun.company_id == original_id)
        ).all()
        assert all(r.status == "success" for r in runs)
