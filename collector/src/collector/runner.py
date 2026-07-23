"""CollectionRunner — orchestrates the per-company collection flow.

Flow:
    registry.build(company, http_client=..., playwright_pool=...)
      → adapter.fetch_job_listings()
        → city post-filter
        → SdeFilter.decide()
        → Normalizer.normalize()
        → DateExtractor.extract()
        → Storage.upsert()
    → Storage.mark_removed()
    → write CollectionRun summary

Per-company transaction: single Session, committed at end. Partial failures
preserve the rows already added and mark status='partial'.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

import structlog
from sqlmodel import Session, select

from collector.adapters.registry import AdapterRegistry
from collector.config import Settings
from collector.date_extractor import DateExtractor
from collector.filters import SdeFilter
from collector.models import CollectionRun, Company
from collector.normalizer import Normalizer
from collector.storage.repository import Storage


@dataclass
class CollectionRunResult:
    company_id: int
    company_name: str
    status: str
    jobs_added: int = 0
    jobs_updated: int = 0
    jobs_unchanged: int = 0
    jobs_filtered_out: int = 0
    jobs_removed: int = 0
    error: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


@dataclass
class CollectionRunner:
    engine: object  # SQLAlchemy engine
    registry: AdapterRegistry
    settings: Settings
    sde_filter: SdeFilter = field(default_factory=SdeFilter)
    normalizer: Normalizer = field(default_factory=Normalizer)
    date_extractor: DateExtractor = field(default_factory=DateExtractor)
    city_filter: str = "北京"
    http_client: object | None = None
    playwright_pool: object | None = None
    _log: structlog.stdlib.BoundLogger = field(default_factory=lambda: structlog.get_logger("runner"))

    def run_company(self, company: Company) -> CollectionRunResult:
        """Synchronous wrapper for a single company. Used by scheduler / CLI."""
        return asyncio.run(self.run_company_async(company))

    async def run_company_async(self, company: Company) -> CollectionRunResult:
        started = _now()
        result = CollectionRunResult(
            company_id=company.id,
            company_name=company.name,
            status="running",
            started_at=started,
        )

        company_name = company.name  # capture before any session interaction

        with Session(self.engine) as session:
            # Re-fetch to avoid DetachedInstanceError if the caller passes a stale object.
            fresh = session.get(Company, company.id)
            if fresh is None:
                result.status = "failed"
                result.error = f"Company id={company.id} not found"
                result.finished_at = _now()
                return result

            run = CollectionRun(
                company_id=fresh.id,
                started_at=started,
                status="running",
                adapter_version=_adapter_version(),
            )
            session.add(run)
            session.commit()
            session.refresh(run)

            storage = Storage(session)
            try:
                deps = {}
                if self.http_client is not None:
                    deps["http_client"] = self.http_client
                if self.playwright_pool is not None:
                    deps["playwright_pool"] = self.playwright_pool

                adapter = self.registry.build(fresh, **deps)
                active_ids: set[str] = set()

                async for raw in adapter.fetch_job_listings(location_filter=self.city_filter):
                    if not _passes_city_filter(raw.location, self.city_filter):
                        result.jobs_filtered_out += 1
                        continue

                    decision = self.sde_filter.decide(raw)
                    if not decision.passed:
                        result.jobs_filtered_out += 1
                        continue

                    normalized = self.normalizer.normalize(raw)
                    extracted = self.date_extractor.extract(raw)
                    now = _now()

                    upsert = storage.upsert(
                        company_id=fresh.id,
                        job=normalized,
                        extracted=extracted,
                        now=now,
                    )
                    if upsert.action == "added":
                        result.jobs_added += 1
                    elif upsert.action == "updated":
                        result.jobs_updated += 1
                    else:
                        result.jobs_unchanged += 1
                    active_ids.add(normalized.job_id_on_site)

                result.jobs_removed = storage.mark_removed(
                    company_id=fresh.id, active_ids=active_ids, now=_now()
                )
                session.commit()
                result.status = "success"

            except Exception as exc:
                self._log.exception("collection_failed", company=company_name)
                result.status = (
                    "partial"
                    if (result.jobs_added or result.jobs_updated)
                    else "failed"
                )
                result.error = f"{type(exc).__name__}: {exc}"[:500]
                session.rollback()  # discard pending uncommitted writes
                # Re-record the run row so we can see the failure
                run.status = result.status
                run.error = result.error
                run.jobs_added = result.jobs_added
                run.jobs_updated = result.jobs_updated
                run.jobs_removed = result.jobs_removed
                run.finished_at = _now()
                session.add(run)
                session.commit()

            else:
                run.status = "success"
                run.jobs_added = result.jobs_added
                run.jobs_updated = result.jobs_updated
                run.jobs_removed = result.jobs_removed
                run.finished_at = _now()
                session.add(run)
                session.commit()

            # Auto-disable after consecutive failures (per spec: 7 → disable).
            self._check_consecutive_failures(session, fresh.id, company_name)

            result.finished_at = run.finished_at

        self._log.info(
            "collection_done",
            company=company_name,
            status=result.status,
            added=result.jobs_added,
            updated=result.jobs_updated,
            unchanged=result.jobs_unchanged,
            removed=result.jobs_removed,
            filtered=result.jobs_filtered_out,
        )
        return result

    def _check_consecutive_failures(
        self, session: Session, company_id: int, company_name: str
    ) -> None:
        """Disable a company after N consecutive failed collection_runs.

        'partial' counts as success (some data was saved). Only 'failed' counts.
        """
        threshold = self.settings.consecutive_failure_threshold
        recent = session.exec(
            select(CollectionRun)
            .where(CollectionRun.company_id == company_id)
            .order_by(CollectionRun.id.desc())
            .limit(threshold)
        ).all()
        if len(recent) < threshold:
            return
        if all(r.status == "failed" for r in recent):
            company = session.get(Company, company_id)
            if company and company.enabled:
                company.enabled = False
                session.add(company)
                session.commit()
                self._log.warning(
                    "company_auto_disabled",
                    company=company_name,
                    company_id=company_id,
                    consecutive_failures=threshold,
                )

    async def run_many_async(self, companies: Iterable[Company]) -> list[CollectionRunResult]:
        sem = asyncio.Semaphore(self.settings.runner_concurrency)
        results: list[CollectionRunResult] = []

        async def _bound(c: Company) -> CollectionRunResult:
            async with sem:
                return await self.run_company_async(c)

        tasks = [_bound(c) for c in companies]
        for r in await asyncio.gather(*tasks):
            results.append(r)
        return results


def _passes_city_filter(location: str | None, city_filter: str | None) -> bool:
    if not city_filter:
        return True
    if not location:
        return True  # unknown location: let downstream decide
    lower = location.lower()
    return city_filter in location or "remote" in lower or "远程" in location


def _now() -> datetime:
    from datetime import UTC

    return datetime.now(UTC).replace(tzinfo=None)


def _adapter_version() -> str:
    from collector import __version__

    return __version__
