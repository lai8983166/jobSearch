"""Query helpers — build filtered queries, format output, parse relative dates."""

from __future__ import annotations

import csv
import io
import json
import re
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlmodel import Session, col, select

from collector.models import Company, JobPosting

RELATIVE_RE = re.compile(r"^(\d+)\s*(d|day|days|w|week|weeks|m|month|months)$", re.IGNORECASE)


def parse_since(value: str | None, *, now: datetime | None = None) -> datetime | None:
    """Parse `--since` value to a datetime boundary.

    Accepted forms:
        None / "all"  → no filter (returns None)
        "7d" / "7days" → now - 7 days
        "1w" / "2 weeks" → now - N*7 days
        "3m" / "1 month" → now - N*30 days
        "2024-01-01" → absolute date at 00:00 UTC
    """
    if not value or value.lower() == "all":
        return None
    now = now or datetime.now(UTC).replace(tzinfo=None)

    m = RELATIVE_RE.match(value.strip())
    if m:
        n = int(m.group(1))
        unit = m.group(2).lower()
        if unit.startswith("d"):
            return now - timedelta(days=n)
        if unit.startswith("w"):
            return now - timedelta(weeks=n)
        if unit.startswith("m"):
            return now - timedelta(days=30 * n)

    # Try ISO date
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        raise ValueError(f"Cannot parse --since value: {value!r}") from None


@dataclass
class QueryFilter:
    company: str | None = None
    search: str | None = None
    city: str | None = None
    category: str | None = None
    since: datetime | None = None
    include_removed: bool = False
    include_internship: bool = False
    include_campus: bool = False
    limit: int = 50


def build_query(f: QueryFilter):
    """Build a select() that joins Company, applies all filters."""
    stmt = (
        select(JobPosting, Company)
        .join(Company, JobPosting.company_id == Company.id)
    )
    if f.company:
        stmt = stmt.where(Company.name == f.company)
    if f.search:
        like = f"%{f.search}%"
        stmt = stmt.where(
            (col(JobPosting.title).like(like))
            | (col(JobPosting.department).like(like))
        )
    if f.city:
        stmt = stmt.where(col(JobPosting.location).contains(f.city))
    if f.category:
        stmt = stmt.where(JobPosting.job_category == f.category)
    if f.since:
        cutoff = f.since
        stmt = stmt.where(
            (JobPosting.published_at >= cutoff.date())
            | (JobPosting.first_seen_at >= cutoff)
        )
    if not f.include_removed:
        stmt = stmt.where(JobPosting.removed_at.is_(None))  # type: ignore[attr-defined]
    if not f.include_internship:
        stmt = stmt.where(
            (JobPosting.recruitment_type != "internship")
            | (JobPosting.recruitment_type.is_(None))  # type: ignore[attr-defined]
        )
    if not f.include_campus:
        stmt = stmt.where(
            (JobPosting.recruitment_type != "campus")
            | (JobPosting.recruitment_type.is_(None))  # type: ignore[attr-defined]
        )
    # Order: published desc, then first_seen desc, NULLs last
    stmt = stmt.order_by(
        JobPosting.published_at.desc().nullslast(),
        JobPosting.first_seen_at.desc(),
    )
    if f.limit > 0:
        stmt = stmt.limit(f.limit)
    return stmt


def fetch(session: Session, f: QueryFilter) -> list[tuple[JobPosting, Company]]:
    return list(session.exec(build_query(f)).all())


# --- output formatters ---


def _row_dict(job: JobPosting, company: Company) -> dict:
    return {
        "id": job.id,
        "company": company.name,
        "company_category": company.category,
        "title": job.title,
        "department": job.department,
        "location": job.location,
        "job_category": job.job_category,
        "recruitment_type": job.recruitment_type,
        "employment_type": job.employment_type,
        "experience": job.experience,
        "education": job.education,
        "published_at": job.published_at.isoformat() if job.published_at else None,
        "published_at_source": job.published_at_source,
        "first_seen_at": job.first_seen_at.isoformat() if job.first_seen_at else None,
        "last_seen_at": job.last_seen_at.isoformat() if job.last_seen_at else None,
        "removed_at": job.removed_at.isoformat() if job.removed_at else None,
        "url": job.url,
    }


def to_json(rows: Iterable[tuple[JobPosting, Company]]) -> str:
    return json.dumps([_row_dict(j, c) for j, c in rows], ensure_ascii=False, indent=2)


def to_csv(rows: Iterable[tuple[JobPosting, Company]]) -> str:
    buf = io.StringIO()
    items = list(rows)
    if not items:
        return ""
    fields = list(_row_dict(items[0][0], items[0][1]).keys())
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    for j, c in items:
        writer.writerow(_row_dict(j, c))
    return buf.getvalue()


def to_table(rows: Iterable[tuple[JobPosting, Company]]) -> str:
    items = list(rows)
    if not items:
        return "(no rows)"
    header = ["id", "company", "title", "location", "category", "published", "source", "url"]
    widths = {h: max(len(h), 8) for h in header}
    rows_out = []
    for j, c in items:
        url = j.url if len(j.url) <= 40 else j.url[:37] + "..."
        title = j.title if len(j.title) <= 30 else j.title[:27] + "..."
        company = c.name if len(c.name) <= 12 else c.name[:9] + "..."
        pub = j.published_at.isoformat() if j.published_at else "?"
        row = {
            "id": str(j.id),
            "company": company,
            "title": title,
            "location": (j.location or "?")[:10],
            "category": (j.job_category or "?")[:10],
            "published": pub,
            "source": j.published_at_source or "?",
            "url": url,
        }
        for h in header:
            widths[h] = max(widths[h], len(row[h]))
        rows_out.append(row)
    out = []
    out.append("  ".join(h.ljust(widths[h]) for h in header))
    out.append("  ".join("-" * widths[h] for h in header))
    for r in rows_out:
        out.append("  ".join(r[h].ljust(widths[h]) for h in header))
    return "\n".join(out)


def write_output(content: str, output: Path | None) -> None:
    if output is None:
        sys.stdout.buffer.write(content.encode("utf-8"))
        if not content.endswith("\n"):
            sys.stdout.buffer.write(b"\n")
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(content, encoding="utf-8")
