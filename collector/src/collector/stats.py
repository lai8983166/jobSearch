"""Stats aggregation queries."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlmodel import Session, func, select

from collector.models import Company, JobPosting


@dataclass
class StatsSnapshot:
    total_active: int
    total_removed: int
    total_companies: int
    companies_with_data: int
    by_category: list[tuple[str | None, int]]
    by_source: list[tuple[str | None, int]]
    by_company: list[tuple[str, int]]
    new_last_7d: int
    new_last_30d: int
    removed_last_7d: int
    top_recent_companies: list[tuple[str, int]]


def gather(session: Session, *, now: datetime | None = None) -> StatsSnapshot:
    now = now or datetime.now(UTC).replace(tzinfo=None)
    seven_d_ago = now - timedelta(days=7)
    thirty_d_ago = now - timedelta(days=30)

    # Counts
    total_active = session.exec(
        select(func.count()).select_from(JobPosting).where(JobPosting.removed_at.is_(None))
    ).one()
    total_removed = session.exec(
        select(func.count()).select_from(JobPosting).where(JobPosting.removed_at.is_not(None))
    ).one()
    total_companies = session.exec(select(func.count()).select_from(Company)).one()
    companies_with_data = session.exec(
        select(func.count(func.distinct(JobPosting.company_id)))
    ).one()

    # Distributions — pull all rows and count in Python (small enough)
    all_active = session.exec(
        select(JobPosting).where(JobPosting.removed_at.is_(None))
    ).all()
    cat_counter: Counter = Counter(j.job_category for j in all_active)
    src_counter: Counter = Counter(j.published_at_source for j in all_active)
    company_counter: Counter = Counter()
    company_name: dict[int, str] = {}
    for c in session.exec(select(Company)).all():
        company_name[c.id] = c.name
    for j in all_active:
        company_counter[company_name.get(j.company_id, f"#{j.company_id}")] += 1

    # Recent trends
    new_last_7d = session.exec(
        select(func.count())
        .select_from(JobPosting)
        .where(JobPosting.first_seen_at >= seven_d_ago)
    ).one()
    new_last_30d = session.exec(
        select(func.count())
        .select_from(JobPosting)
        .where(JobPosting.first_seen_at >= thirty_d_ago)
    ).one()
    removed_last_7d = session.exec(
        select(func.count())
        .select_from(JobPosting)
        .where(JobPosting.removed_at.is_not(None))
        .where(JobPosting.removed_at >= seven_d_ago)
    ).one()

    # Top companies by recent new (last 7d)
    recent_rows = session.exec(
        select(JobPosting.company_id, func.count())
        .where(JobPosting.first_seen_at >= seven_d_ago)
        .group_by(JobPosting.company_id)
        .order_by(func.count().desc())
        .limit(10)
    ).all()
    top_recent = [
        (company_name.get(cid, f"#{cid}"), n) for cid, n in recent_rows if cid
    ]

    return StatsSnapshot(
        total_active=total_active,
        total_removed=total_removed,
        total_companies=total_companies,
        companies_with_data=companies_with_data,
        by_category=cat_counter.most_common(),
        by_source=src_counter.most_common(),
        by_company=company_counter.most_common(),
        new_last_7d=new_last_7d,
        new_last_30d=new_last_30d,
        removed_last_7d=removed_last_7d,
        top_recent_companies=top_recent,
    )


def format_text(s: StatsSnapshot) -> str:
    out: list[str] = []
    out.append("=" * 60)
    out.append("Collector Stats")
    out.append("=" * 60)
    out.append(f"Active jobs:     {s.total_active:>6d}")
    out.append(f"Removed jobs:    {s.total_removed:>6d}")
    out.append(f"Companies total: {s.total_companies:>6d}  (with data: {s.companies_with_data})")
    out.append("")

    out.append("By job_category:")
    for cat, n in s.by_category[:12]:
        out.append(f"  {(cat or '(none)'):20s} {n:>6d}")
    out.append("")

    out.append("By published_at_source:")
    for src, n in s.by_source:
        out.append(f"  {(src or '(none)'):20s} {n:>6d}")
    out.append("")

    out.append("Top 10 companies (active jobs):")
    for name, n in s.by_company[:10]:
        out.append(f"  {name[:30]:30s} {n:>6d}")
    out.append("")

    out.append("Trend (last 7d / 30d):")
    out.append(f"  New (7d):     {s.new_last_7d:>6d}")
    out.append(f"  New (30d):    {s.new_last_30d:>6d}")
    out.append(f"  Removed (7d): {s.removed_last_7d:>6d}")
    out.append("")

    if s.top_recent_companies:
        out.append("Companies with most new postings (7d):")
        for name, n in s.top_recent_companies[:10]:
            out.append(f"  {name[:30]:30s} +{n:>5d}")

    return "\n".join(out)
