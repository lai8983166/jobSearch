"""Smoke tests — verify Phase 0 wiring works end-to-end."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from collector.models import Company, JobPosting


def test_company_roundtrip(tmp_db):
    c = Company(
        name="测试公司",
        category="大厂",
        hq_city="北京",
        cities=["北京", "上海"],
        careers_url="https://example.com/jobs",
        adapter_type="self_built",
        enabled=True,
    )
    tmp_db.add(c)
    tmp_db.commit()
    tmp_db.refresh(c)

    fetched = tmp_db.exec(select(Company).where(Company.name == "测试公司")).one()
    assert fetched.id == c.id
    assert fetched.cities == ["北京", "上海"]
    assert fetched.enabled is True


def test_company_name_unique(tmp_db):
    tmp_db.add(Company(name="重复公司", cities=["北京"], enabled=True))
    tmp_db.commit()
    tmp_db.add(Company(name="重复公司", cities=["上海"], enabled=True))
    with pytest.raises(IntegrityError):
        tmp_db.commit()


def test_job_posting_unique_constraint(tmp_db):
    c = Company(name="字节跳动", cities=["北京"], enabled=True)
    tmp_db.add(c)
    tmp_db.commit()
    tmp_db.refresh(c)

    now = datetime.now(UTC)
    j1 = JobPosting(
        company_id=c.id,
        job_id_on_site="abc-123",
        title="Java 后端工程师",
        url="https://jobs.example.com/abc-123",
        first_seen_at=now,
        last_seen_at=now,
    )
    tmp_db.add(j1)
    tmp_db.commit()

    j2 = JobPosting(
        company_id=c.id,
        job_id_on_site="abc-123",
        title="Java 后端工程师 v2",
        url="https://jobs.example.com/abc-123",
        first_seen_at=now,
        last_seen_at=now,
    )
    tmp_db.add(j2)
    with pytest.raises(IntegrityError):
        tmp_db.commit()


def test_md_to_yaml_parses_known_companies():
    """Smoke-test the parser against a tiny synthetic md snippet."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from md_to_yaml import parse_md

    snippet = """# Test

## 一、互联网大厂

| 公司 | HQ | 主要分部 |
|------|-----|---------|
| 测试公司 TestCo | 北京 | 上海、深圳 |
| 上海公司 SH | 上海 | 杭州 |

## 二、中型互联网

| 公司 | HQ | 主要分部 | 领域 |
|------|-----|---------|------|
| 拼多多 Pdd | 上海 | （研发集中上海） | 电商 |
"""
    result = parse_md(snippet)
    assert len(result) == 3
    assert result[0]["name"] == "测试公司"
    assert result[0]["cities"] == ["北京", "上海", "深圳"]
    assert result[0]["enabled"] is True  # 北京 in cities
    assert result[1]["name"] == "上海公司"
    assert result[1]["enabled"] is False  # no 北京
    assert result[2]["name"] == "拼多多"
    assert result[2]["cities"] == ["上海"]  # branch note stripped
