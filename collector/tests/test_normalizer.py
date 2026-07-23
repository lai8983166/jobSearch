"""Normalizer tests."""

from __future__ import annotations

import pytest

from collector.adapters.base import RawJobPosting
from collector.normalizer import Normalizer, classify_category


def _raw(**kw) -> RawJobPosting:
    base = {"job_id_on_site": "x", "title": "x", "url": "https://x"}
    base.update(kw)
    return RawJobPosting(**base)


def test_clean_title_whitespace():
    r = _raw(title="   Java   后端  工程师   ")
    n = Normalizer.normalize(r)
    assert n.title == "Java 后端 工程师"


def test_clean_department():
    r = _raw(department="  技术部 / 中间件  ")
    n = Normalizer.normalize(r)
    assert n.department == "技术部 / 中间件"


def test_clean_location():
    r = _raw(location="北京市海淀区")
    n = Normalizer.normalize(r)
    assert n.location == "北京市海淀区"


# --- job_category inference ---

@pytest.mark.parametrize("title,expected", [
    ("Java 后端工程师", "backend"),
    ("前端开发", "frontend"),
    ("iOS 客户端", "mobile"),
    ("算法工程师 - 推荐系统", "algorithm"),
    ("DevOps 工程师", "devops"),
    ("SRE", "devops"),
    ("测试开发", "qa"),
    ("安全工程师", "security"),
    ("大数据开发", "data"),
    ("嵌入式开发", "embedded"),
    ("架构师", "architect"),
    ("全栈工程师", "fullstack"),
    ("AI 产品经理", "pm_tech"),
])
def test_classify_by_title(title, expected):
    n = Normalizer.normalize(_raw(title=title))
    assert n.job_category == expected


def test_classify_by_department_when_title_neutral():
    n = Normalizer.normalize(_raw(title="资深专家", department="运维部"))
    assert n.job_category == "devops"


def test_classify_returns_none_when_no_match():
    n = Normalizer.normalize(_raw(title="商务经理"))
    assert n.job_category is None


def test_classify_priority_architect_over_backend():
    # "架构师" matches both architect and (potentially) backend rule keywords
    n = Normalizer.normalize(_raw(title="Java 架构师"))
    assert n.job_category == "architect"


# --- recruitment_type inference ---

@pytest.mark.parametrize("title,expected", [
    ("Java 实习生", "internship"),
    ("前端 Intern", "internship"),
    ("Java 校园招聘", "campus"),
    ("应届算法工程师", "campus"),
    ("Java 工程师", None),  # social, no marker
])
def test_infer_recruitment_type(title, expected):
    n = Normalizer.normalize(_raw(title=title))
    assert n.recruitment_type == expected


def test_adapter_supplied_recruitment_type_preserved():
    r = _raw(title="Java 工程师", recruitment_type="campus")
    n = Normalizer.normalize(r)
    assert n.recruitment_type == "campus"


def test_raw_passthrough():
    raw_dict = {"id": 123, "extra": "info"}
    r = _raw(title="x", raw=raw_dict)
    n = Normalizer.normalize(r)
    assert n.raw == raw_dict


def test_classify_category_function_directly():
    assert classify_category(title="Java", department=None) == "backend"
    assert classify_category(title=None, department="前端组") == "frontend"
    assert classify_category(title=None, department=None) is None
