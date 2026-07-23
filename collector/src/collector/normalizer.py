"""Normalizer — RawJobPosting → NormalizedJob.

Responsibilities:
- Clean title (strip + collapse whitespace)
- Normalize location
- Infer `job_category` from title + department keywords
- Infer `recruitment_type` if the adapter didn't supply it
- Preserve all other fields verbatim
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from collector.adapters.base import RawJobPosting

# --- job_category inference rules ---
# Ordered: more specific categories checked first.
CATEGORY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("architect", ("架构师", "principal engineer", "staff engineer")),
    ("pm_tech", ("技术产品", "AI产品", "AI 产品")),
    ("devops", ("DevOps", "SRE", "运维", "基础设施", "K8s", "Kubernetes", "site reliability", "infrastructure")),
    ("security", ("安全", "Security", "渗透", "红队", "蓝队")),
    ("qa", ("测试", "QA", "Test", "自动化测试", "sdet")),
    ("data", ("大数据", "数据仓库", "数仓", "DBA", "数据工程", "Data Engineer", "ETL", "data scientist", "data science")),
    ("algorithm", ("算法", "机器学习", "深度学习", "NLP", "CV", "推荐", "搜索算法", "AI", "大模型", "LLM", "applied scientist", "research scientist", "ml engineer", "machine learning")),
    ("mobile", ("iOS", "Android", "客户端", "移动端", "移动开发", "Kotlin", "Swift", "RN", "Flutter")),
    ("frontend", ("前端", "React", "Vue", "Angular", "JavaScript", "TypeScript", "Web前端", "H5", "frontend")),
    ("backend", ("后端", "服务端", "Java", "Python", "Golang", "Go语言", "C++", "C#", "Rust", "Node.js", "Nodejs", "PHP", "Spring", "Django", "Flask", "微服务", "中间件", "software engineer", "software engineering", "backend")),
    ("embedded", ("嵌入式", "固件", "驱动", "单片机", "MCU", "Firmware", "embedded", "firmware")),
    ("fullstack", ("全栈", "full stack", "fullstack")),
)


# --- recruitment_type inference from title (used when adapter didn't set it) ---
def _infer_recruitment_type(title: str) -> str | None:
    lower = title.lower()
    if any(kw in title or kw.lower() in lower for kw in ("校招", "校园", "应届", "毕业生", "campus", "fresh", "graduate")):
        return "campus"
    if any(kw in title or kw.lower() in lower for kw in ("实习", "intern", "trainee", "培训生", "管培生")):
        return "internship"
    return None


_WHITESPACE_RE = re.compile(r"\s+")


@dataclass
class NormalizedJob:
    job_id_on_site: str
    title: str
    url: str
    department: str | None = None
    location: str | None = None
    job_category: str | None = None
    recruitment_type: str | None = None
    employment_type: str | None = None
    experience: str | None = None
    education: str | None = None
    description: str | None = None
    raw: dict = field(default_factory=dict)


class Normalizer:
    @staticmethod
    def normalize(raw: RawJobPosting) -> NormalizedJob:
        title = _clean(raw.title)
        department = _clean(raw.department) if raw.department else None
        location = _clean(raw.location) if raw.location else None
        return NormalizedJob(
            job_id_on_site=raw.job_id_on_site,
            title=title,
            department=department,
            location=location,
            job_category=classify_category(title=title, department=department),
            recruitment_type=raw.recruitment_type or _infer_recruitment_type(title),
            employment_type=_clean(raw.employment_type) if raw.employment_type else None,
            experience=_clean(raw.experience) if raw.experience else None,
            education=_clean(raw.education) if raw.education else None,
            description=raw.description,
            url=raw.url,
            raw=dict(raw.raw or {}),
        )


def classify_category(*, title: str | None, department: str | None) -> str | None:
    """Return inferred category. Earlier rules win on overlap."""
    haystack = " ".join(filter(None, [title or "", department or ""])).lower()
    if not haystack.strip():
        return None
    for cat, keywords in CATEGORY_RULES:
        for kw in keywords:
            if kw.lower() in haystack:
                return cat
    return None


def _clean(s: str | None) -> str | None:
    if s is None:
        return None
    cleaned = _WHITESPACE_RE.sub(" ", s).strip()
    return cleaned or None
