"""Tests for SdeFilter — covers all spec.md scenarios."""

from __future__ import annotations

import pytest

from collector.adapters.base import RawJobPosting
from collector.filters import SdeFilter


@pytest.fixture
def flt() -> SdeFilter:
    return SdeFilter()  # default: social-only


def _raw(title: str, **kw) -> RawJobPosting:
    base = {"job_id_on_site": "x", "title": title, "url": "https://x"}
    base.update(kw)
    return RawJobPosting(**base)


# --- whitelist ---

@pytest.mark.parametrize("title", [
    "Java 后端工程师",
    "JAVA BACKEND ENGINEER",
    "Java 后端",  # case + language mixing
    "高级 Python 开发",
    "前端工程师",
    "算法专家 - 推荐系统",
    "iOS 客户端开发",
    "DevOps 工程师",
    "SRE / 运维",
    "全栈工程师",
    "架构师",
    "React 高级工程师",
    "测试开发工程师 (QA)",
])
def test_whitelist_hits(flt, title):
    assert flt(_raw(title)) is True


def test_whitelist_via_department(flt):
    # title 不命中、department 命中
    r = _raw("资深专家", department="基础架构 - 中间件团队")
    assert flt(r) is True


# --- blacklist overrides whitelist ---

@pytest.mark.parametrize("title", [
    "技术销售经理",  # 销售
    "技术运营专员",  # 运营
    "Java 财务分析师",  # 财务
    "前端行政助理",  # 行政
])
def test_blacklist_overrides(flt, title):
    assert flt(_raw(title)) is False


def test_pm_default_blacklisted(flt):
    assert flt(_raw("产品经理")) is False


@pytest.mark.parametrize("title", [
    "技术产品经理",
    "AI 产品经理",
    "AI产品经理",
])
def test_pm_exception_passes(flt, title):
    assert flt(_raw(title)) is True


# --- recruitment-type filter (social only) ---

@pytest.mark.parametrize("title", [
    "Java 后端实习",
    "后端开发 Intern",
    "前端校园招聘",
    "算法工程师（校招）",
    "应届生 Java 培训生",
    "Graduate Software Engineer",
])
def test_recruitment_excluded_by_default(flt, title):
    assert flt(_raw(title)) is False


def test_recruitment_type_field_campus(flt):
    r = _raw("Java 工程师", recruitment_type="campus")
    assert flt(r) is False


def test_recruitment_type_field_internship(flt):
    r = _raw("Java 工程师", recruitment_type="internship")
    assert flt(r) is False


def test_employment_type_intern(flt):
    r = _raw("Java 工程师", employment_type="实习")
    assert flt(r) is False


def test_include_internship_flag():
    f = SdeFilter(include_internship=True)
    assert f(_raw("Java 后端实习")) is True
    # 校招仍然排除
    assert f(_raw("Java 校园招聘")) is False


def test_include_campus_flag():
    f = SdeFilter(include_campus=True)
    assert f(_raw("Java 校园招聘")) is True
    # 实习仍然排除
    assert f(_raw("Java 实习生")) is False


def test_social_recruitment_passes(flt):
    assert flt(_raw("Java 后端", recruitment_type="social")) is True


def test_unknown_recruitment_type_passes(flt):
    # recruitment_type=NULL: pass through (fetch layer already locks to social site)
    assert flt(_raw("Java 工程师")) is True


# --- no match ---

def test_no_keyword_match(flt):
    assert flt(_raw("运营总监")) is False


# --- decision reason introspection ---

def test_decision_reason_blacklist():
    d = SdeFilter().decide(_raw("销售经理"))
    assert d.passed is False
    assert d.reason.startswith("blacklist:")


def test_decision_reason_whitelist():
    d = SdeFilter().decide(_raw("Java 工程师"))
    assert d.passed is True
    assert d.reason.startswith("whitelist:")


def test_decision_reason_recruitment():
    d = SdeFilter().decide(_raw("Java 实习生"))
    assert d.passed is False
    assert d.reason.startswith("excluded:")
