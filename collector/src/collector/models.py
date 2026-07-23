"""SQLModel table definitions for job_posting_collector.

Schema is compatible with both SQLite (v1) and PostgreSQL (future).
See openspec/changes/add-job-posting-collector/design.md for full data model.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import UniqueConstraint
from sqlmodel import JSON, Column, Field, SQLModel


def _now() -> datetime:
    """Naive UTC now. SQLite doesn't preserve tz; we keep it simple and consistent."""
    return datetime.now(UTC).replace(tzinfo=None)


class Company(SQLModel, table=True):
    __tablename__ = "company"

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)
    category: str | None = Field(default=None, description="大厂/中型/外企/游戏/AI/金融/硬件/电商")
    hq_city: str | None = Field(default=None)
    cities: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    careers_url: str | None = Field(default=None, description="社会招聘官网 URL")
    adapter_type: str = Field(default="self_built")
    adapter_config: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    enabled: bool = Field(default=True)
    created_at: datetime = Field(default_factory=_now)


class JobPosting(SQLModel, table=True):
    __tablename__ = "job_posting"

    id: int | None = Field(default=None, primary_key=True)
    company_id: int = Field(foreign_key="company.id", index=True)
    job_id_on_site: str
    title: str
    department: str | None = None
    location: str | None = None
    job_category: str | None = Field(default=None, description="backend/frontend/algorithm/...")
    recruitment_type: str | None = Field(
        default=None, description="social/campus/internship"
    )
    employment_type: str | None = Field(default=None, description="全职/兼职")
    experience: str | None = None
    education: str | None = None
    description: str | None = None
    url: str
    published_at: date | None = None
    published_at_source: str | None = Field(
        default=None,
        description="listed/inferred_relative/api_metadata/url_pattern/first_seen",
    )
    first_seen_at: datetime
    last_seen_at: datetime
    removed_at: datetime | None = None
    raw: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))

    __table_args__ = (
        UniqueConstraint("company_id", "job_id_on_site", name="uq_job_company_site_id"),
        {"sqlite_autoincrement": True},
    )


class JobSnapshot(SQLModel, table=True):
    __tablename__ = "job_snapshot"

    id: int | None = Field(default=None, primary_key=True)
    job_posting_id: int = Field(foreign_key="job_posting.id", index=True)
    captured_at: datetime = Field(default_factory=_now)
    field_changes: dict[str, dict[str, Any]] = Field(default_factory=dict, sa_column=Column(JSON))


class CollectionRun(SQLModel, table=True):
    __tablename__ = "collection_run"

    id: int | None = Field(default=None, primary_key=True)
    company_id: int = Field(foreign_key="company.id", index=True)
    started_at: datetime
    finished_at: datetime | None = None
    status: str = Field(description="success/partial/failed")
    jobs_added: int = 0
    jobs_updated: int = 0
    jobs_removed: int = 0
    error: str | None = None
    adapter_version: str | None = None


class ProbeResult(SQLModel, table=True):
    """Snapshot from a probe-company evaluation.

    One row per probe; multiple rows per company = history.
    `run --all` skips companies whose LATEST probe has recommendation='skip'.
    """

    __tablename__ = "probe_result"

    id: int | None = Field(default=None, primary_key=True)
    company_id: int = Field(foreign_key="company.id", index=True)
    probed_at: datetime = Field(default_factory=_now, index=True)

    # What we probed
    careers_url_checked: str | None = None

    # Findings
    ats_detected: str | None = Field(default=None, description="workday/moka/moka_custom/phenom/greenhouse/lever/unknown")
    api_accessible: bool | None = Field(default=None, description="True if JSON API returns jobs without auth")
    job_count_estimate: int = Field(default=0, description="rough count of job cards on page")
    beijing_sde_estimate: int = Field(default=0, description="rough estimate of Beijing SDE-relevant jobs")

    # Scoring (1-5 each)
    value_score: int = Field(default=0, description="1-5; based on beijing_sde_estimate")
    cost_score: int = Field(default=0, description="1-5; based on ATS + api_accessible")

    # Decision
    recommendation: str = Field(default="maybe", description="do / maybe / skip")
    skip_reason: str | None = None
    notes: str | None = None
