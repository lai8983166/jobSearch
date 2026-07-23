"""Storage — upsert job postings, snapshot field changes, mark removed.

Public surface:
    Storage(session).upsert(company_id, job, extracted, now) -> UpsertResult
    Storage(session).mark_removed(company_id, active_ids, now) -> int
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlmodel import Session, select

from collector.date_extractor import ExtractedDate
from collector.models import JobPosting, JobSnapshot
from collector.normalizer import NormalizedJob

# Fields that, when changed, produce a snapshot entry.
TRACKED_FIELDS: tuple[str, ...] = (
    "title",
    "department",
    "location",
    "job_category",
    "recruitment_type",
    "employment_type",
    "experience",
    "education",
    "description",
    "url",
)


@dataclass(frozen=True)
class UpsertResult:
    action: str  # "added" | "updated" | "unchanged"
    job_posting_id: int


def _to_iso(value) -> str | None:
    """JSON-safe string for snapshot storage (date / datetime → ISO)."""
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


class Storage:
    def __init__(self, session: Session) -> None:
        self.session = session

    def upsert(
        self,
        *,
        company_id: int,
        job: NormalizedJob,
        extracted: ExtractedDate,
        now: datetime,
    ) -> UpsertResult:
        existing = self.session.exec(
            select(JobPosting).where(
                JobPosting.company_id == company_id,
                JobPosting.job_id_on_site == job.job_id_on_site,
            )
        ).first()

        if existing is None:
            posting = JobPosting(
                company_id=company_id,
                job_id_on_site=job.job_id_on_site,
                title=job.title,
                department=job.department,
                location=job.location,
                job_category=job.job_category,
                recruitment_type=job.recruitment_type,
                employment_type=job.employment_type,
                experience=job.experience,
                education=job.education,
                description=job.description,
                url=job.url,
                published_at=extracted.value,
                published_at_source=extracted.source if extracted.value else "first_seen",
                first_seen_at=now,
                last_seen_at=now,
                raw=job.raw or None,
            )
            self.session.add(posting)
            self.session.flush()  # populate posting.id
            return UpsertResult(action="added", job_posting_id=posting.id)

        changes: dict[str, dict] = {}

        for field_name in TRACKED_FIELDS:
            old = getattr(existing, field_name)
            new = getattr(job, field_name)
            if (old or None) != (new or None):
                changes[field_name] = {"old": old, "new": new}
                setattr(existing, field_name, new)

        # published_at: only overwrite if we have a real value AND it differs
        if (
            extracted.value is not None
            and (
                existing.published_at != extracted.value
                or existing.published_at_source != extracted.source
            )
        ):
            changes["published_at"] = {
                "old": _to_iso(existing.published_at),
                "new": _to_iso(extracted.value),
            }
            changes["published_at_source"] = {
                "old": existing.published_at_source,
                "new": extracted.source,
            }
            existing.published_at = extracted.value
            existing.published_at_source = extracted.source

        # Refresh raw if newer
        if job.raw and existing.raw != job.raw:
            changes["raw"] = {"old": existing.raw, "new": job.raw}
            existing.raw = job.raw

        # Reactivate if previously removed
        if existing.removed_at is not None:
            changes["removed_at"] = {"old": _to_iso(existing.removed_at), "new": None}
            existing.removed_at = None

        existing.last_seen_at = now

        if changes:
            self.session.add(JobSnapshot(
                job_posting_id=existing.id,
                captured_at=now,
                field_changes=changes,
            ))

        self.session.add(existing)
        return UpsertResult(
            action="updated" if changes else "unchanged",
            job_posting_id=existing.id,
        )

    def mark_removed(
        self,
        *,
        company_id: int,
        active_ids: set[str],
        now: datetime,
    ) -> int:
        """Mark postings as removed when they disappear from the latest fetch."""
        rows = self.session.exec(
            select(JobPosting).where(
                JobPosting.company_id == company_id,
                JobPosting.removed_at.is_(None),  # type: ignore[attr-defined]
            )
        ).all()
        removed = 0
        for p in rows:
            if p.job_id_on_site not in active_ids:
                p.removed_at = now
                self.session.add(p)
                removed += 1
        return removed
