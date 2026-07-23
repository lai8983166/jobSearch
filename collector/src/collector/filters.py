"""Software-dev filter — whitelist + blacklist + social-only recruitment gate.

Design (see openspec/changes/add-job-posting-collector/design.md §6/§7):
- A posting passes only if it matches a whitelist keyword AND does not match
  the blacklist.
- Recruitment-type filter: titles flagged as 实习/校招/应届 are rejected
  unconditionally (social-only by default).
- Product Manager is blacklisted by default but "AI 产品经理" / "技术产品经理"
  are explicit exceptions.

All matching is case-insensitive. Both Chinese and English forms are accepted.
"""

from __future__ import annotations

from dataclasses import dataclass

from collector.adapters.base import RawJobPosting

# --- Whitelist: roles ---
ROLE_KEYWORDS: tuple[str, ...] = (
    # Chinese role terms
    "后端", "前端", "全栈", "算法", "机器学习", "深度学习",
    "NLP", "CV", "推荐", "数据", "搜索",
    "iOS", "Android", "客户端", "移动端", "移动",
    "测试", "QA",
    "运维", "DevOps", "SRE",
    "安全", "DBA", "大数据",
    "嵌入式", "固件", "驱动", "中间件",
    "架构师", "技术经理", "技术研发", "技术专家",
    "CTO", "技术总监", "工程经理",
    "研发工程师", "开发工程师", "研发", "开发",
    # English forms — match across word boundaries (lowercased search)
    "software engineer", "software engineering",
    "backend engineer", "frontend engineer", "fullstack engineer", "full stack",
    "data engineer", "data scientist", "research scientist", "applied scientist",
    "algorithm engineer", "ml engineer", "machine learning engineer",
    "devops engineer", "site reliability", "infrastructure engineer",
    "qa engineer", "test engineer", "sdet",
    "security engineer",
    "mobile engineer", "ios engineer", "android engineer",
    "embedded engineer", "firmware engineer",
    "principal engineer", "senior engineer", "staff engineer",
    "engineering manager", "tech lead",
    # Generic software/dev terms (catch "Software Solutions Engineer" etc.)
    "software developer", "software development",
    "solutions engineer", "solutions architect",
    "gen ai", "ai engineer", "silicon engineer",
    "platform engineer",
)

# --- Whitelist: tech stacks ---
STACK_KEYWORDS: tuple[str, ...] = (
    "Java", "Python", "Golang", "Go语言", "C++", "C#",
    "Rust", "JavaScript", "TypeScript",
    "Kotlin", "Swift", "Scala", "Ruby", "PHP",
    "Node.js", "Nodejs",
    "React", "Vue", "Angular",
    "Spring", "Django", "Flask",
)

# --- Blacklist: non-tech roles (override whitelist) ---
# Note: keep entries >= 3 chars to avoid false-positive substrings
# (e.g. "GR" matches "PRC", "PR" matches "Pricing"). Government / PR work
# is covered by "政府关系" / "公关" / "品牌" which are unambiguous.
BLACKLIST_KEYWORDS: tuple[str, ...] = (
    "销售", "市场", "商务", "BD",
    "运营", "产品经理",  # see PM_EXCEPTIONS for overrides
    "UI", "UX", "交互", "视觉", "设计师",
    "HR", "招聘专员", "招聘经理", "HRBP", "人才发展",
    "行政", "助理",
    "财务", "审计", "税务", "法务", "合规",
    "客服", "咨询", "讲师", "教授", "医生", "医药",
    "内容审核", "品牌", "公关", "政府关系",
)

# --- Recruitment-type blacklist (social-only by default) ---
RECRUITMENT_EXCLUDE_KEYWORDS: tuple[str, ...] = (
    "实习", "Intern", "校招", "校园招聘", "校园", "Campus",
    "应届", "Fresh", "Graduate", "校招生", "毕业生",
    "Trainee", "培训生", "管培生",
)

# --- Product Manager exceptions (allow even though 产品经理 is blacklisted) ---
PM_EXCEPTIONS: tuple[str, ...] = (
    "技术产品经理", "AI产品经理", "AI 产品经理", "技术 产品经理",
    "技术中台产品经理", "研发产品经理",
)

# Recruitment_type values that mean "social recruitment" (allowed).
ALLOWED_RECRUITMENT_TYPES: frozenset[str] = frozenset({"social", None, ""})


@dataclass(frozen=True)
class FilterDecision:
    passed: bool
    reason: str  # "whitelist:Java" / "blacklist:销售" / "excluded:internship"


class SdeFilter:
    """Decide whether a RawJobPosting is a software-dev social-recruitment role."""

    def __init__(
        self,
        *,
        include_internship: bool = False,
        include_campus: bool = False,
    ) -> None:
        self.include_internship = include_internship
        self.include_campus = include_campus

    def decide(self, raw: RawJobPosting) -> FilterDecision:
        text = _search_text(raw)

        # 1. Recruitment-type gate (highest priority).
        rec_decision = self._check_recruitment(raw, text)
        if rec_decision is not None:
            return rec_decision

        # 2. PM exception before blacklist (allow 技术产品经理).
        if any(kw.lower() in text for kw in PM_EXCEPTIONS):
            return FilterDecision(passed=True, reason="whitelist:pm_exception")

        # 3. Blacklist (non-tech roles).
        for kw in BLACKLIST_KEYWORDS:
            if kw.lower() in text:
                return FilterDecision(passed=False, reason=f"blacklist:{kw}")

        # 4. Whitelist (roles + stacks).
        for kw in ROLE_KEYWORDS + STACK_KEYWORDS:
            if kw.lower() in text:
                return FilterDecision(passed=True, reason=f"whitelist:{kw}")

        return FilterDecision(passed=False, reason="no_match")

    def __call__(self, raw: RawJobPosting) -> bool:
        return self.decide(raw).passed

    def _check_recruitment(self, raw: RawJobPosting, text: str) -> FilterDecision | None:
        # Field-level: recruitment_type / employment_type declared by adapter.
        rt = (raw.recruitment_type or "").lower()
        if rt in {"campus"} and not self.include_campus:
            return FilterDecision(passed=False, reason="excluded:recruitment_type=campus")
        if rt in {"internship"} and not self.include_internship:
            return FilterDecision(passed=False, reason="excluded:recruitment_type=internship")

        et = (raw.employment_type or "").lower()
        if (
            ("实习" in (raw.employment_type or "") or "intern" in et)
            and not self.include_internship
        ):
            return FilterDecision(passed=False, reason="excluded:employment_type=intern")

        # Title-level: keywords indicating campus / intern / fresh grad.
        if not self.include_internship and not self.include_campus:
            for kw in RECRUITMENT_EXCLUDE_KEYWORDS:
                if kw.lower() in text:
                    return FilterDecision(passed=False, reason=f"excluded:{kw}")
        elif not self.include_internship:
            # Campus allowed but not internship — split keywords.
            intern_only = ("实习", "intern", "trainee", "培训生", "管培生")
            for kw in intern_only:
                if kw.lower() in text:
                    return FilterDecision(passed=False, reason=f"excluded:{kw}")
        elif not self.include_campus:
            campus_only = ("校招", "校园", "campus", "应届", "fresh", "graduate", "校招生", "毕业生")
            for kw in campus_only:
                if kw.lower() in text:
                    return FilterDecision(passed=False, reason=f"excluded:{kw}")

        return None


def _search_text(raw: RawJobPosting) -> str:
    parts = [raw.title or ""]
    if raw.department:
        parts.append(raw.department)
    return " ".join(parts).lower()
