"""JobAdapter protocol and RawJobPosting schema.

Every concrete adapter (self_built or platform) yields RawJobPosting instances.
The Normalizer + SdeFilter + DateExtractor downstream handle the rest.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field


class RawJobPosting(BaseModel):
    """Adapter output — pre-normalization."""

    job_id_on_site: str
    title: str
    department: str | None = None
    location: str | None = None
    description: str | None = None
    url: str
    raw_published_at: str | None = Field(
        default=None, description="原始日期字符串；DateExtractor 解析"
    )
    employment_type: str | None = None
    experience: str | None = None
    education: str | None = None
    recruitment_type: str | None = Field(
        default=None, description="social/campus/internship；NULL 视为 social"
    )
    raw: dict[str, Any] = Field(default_factory=dict)


@runtime_checkable
class JobAdapter(Protocol):
    """Unified adapter interface. Implementations may be async."""

    company_id: int
    adapter_config: dict[str, Any]

    async def fetch_job_listings(
        self, location_filter: str | None = "北京"
    ) -> AsyncIterator[RawJobPosting]: ...

    async def fetch_detail(self, job: RawJobPosting) -> RawJobPosting | None:
        """Optional. Return updated job with description/published_at filled."""
        return None
