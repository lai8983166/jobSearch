"""Probe logic tests — scoring + ATS detection (no Playwright in unit tests)."""

from __future__ import annotations

import pytest

from collector.models import Company, ProbeResult
from collector.probe import (
    ProbeFindings,
    _check_api_accessible,
    _count_sde_keywords,
    _decide,
    _detect_ats,
    _score_cost,
    _score_value,
    probe_company,
)

# --- ATS detection ---

@pytest.mark.parametrize("url,html,expected", [
    ("https://nvidia.wd5.myworkdayjobs.com/zh-CN/NVIDIAExternalCareerSite", "", "workday"),
    ("https://example.com", '<script>window.__INITIAL_STATE__={...}</script>', "spa_unknown"),
    ("https://app.mokahr.com/portal/zhihu", "mokahr portal content", "moka"),
    ("https://career.sina.com.cn/", "uses static-ats.mokahr.com", "moka_custom"),
    ("https://careers.cisco.com/", "phenompeople.com api calls", "phenom"),
    ("https://example.com", "uses boards.greenhouse.io", "greenhouse"),
    ("https://example.com", "uses jobs.lever.co", "lever"),
    ("https://jobs.feishu.cn/bytedance", "", "feishu_recruit"),
    ("https://apply.careers.microsoft.com/careers", "", "microsoft_pcs"),
    ("https://example.com", "no markers at all", "unknown"),
])
def test_detect_ats(url, html, expected):
    assert _detect_ats(url, html) == expected


# --- SDE keyword counting ---

def test_count_sde_keywords_basic():
    text = "We are hiring Senior Software Engineer and Backend Engineer and Algorithm Engineer"
    assert _count_sde_keywords(text) >= 3  # at least 3 hits


def test_count_sde_keywords_chinese():
    text = "招聘 Java 工程师 Python 工程师 算法工程师 共 3 个岗位"
    assert _count_sde_keywords(text) >= 5  # 工程 ×3 + java + python + 算法


def test_count_sde_keywords_noise_dedup():
    text = "Sales Engineer position for marketing"
    # sales engineer is noise, should be deducted
    assert _count_sde_keywords(text) == 0


def test_count_sde_keywords_empty():
    assert _count_sde_keywords("") == 0


# --- API accessibility ---

def test_check_api_accessible_with_real_data():
    hits = [{"body": '{"jobPostings": [{"title": "Software Engineer"}], "total": 5}'}]
    assert _check_api_accessible(hits) is True


def test_check_api_accessible_error_response():
    hits = [{"body": '{"errorCode": "HTTP_422", "message": ""}'}]
    assert _check_api_accessible(hits) is False


def test_check_api_accessible_auth_required():
    hits = [{"body": '{"code":-3,"message":"用户未登录"}'}]
    assert _check_api_accessible(hits) is False


def test_check_api_accessible_empty():
    assert _check_api_accessible([]) is False


# --- scoring ---

@pytest.mark.parametrize("estimate,expected", [
    (0, 1), (2, 1), (3, 2), (7, 2), (8, 3),
    (19, 3), (20, 4), (49, 4), (50, 5), (1000, 5),
])
def test_score_value(estimate, expected):
    assert _score_value(estimate) == expected


@pytest.mark.parametrize("ats,api,expected", [
    ("workday", True, 1),
    ("workday", False, 2),
    ("moka", False, 2),
    ("moka_custom", False, 4),
    ("beisen", False, 4),
    ("spa_unknown", False, 3),
    ("unknown", False, 4),
    ("microsoft_pcs", False, 1),  # we have adapter
])
def test_score_cost(ats, api, expected):
    assert _score_cost(ats, api) == expected


# --- decision logic ---

def test_decide_high_value_low_cost_do():
    f = ProbeFindings("workday", True, 0, 0, 30, "https://x")
    rec, reason = _decide(4, 2, f)
    assert rec == "do"
    assert reason is None


def test_decide_low_value_high_cost_skip():
    f = ProbeFindings("moka_custom", False, 0, 0, 1, "https://x")
    rec, reason = _decide(1, 4, f)
    assert rec == "skip"
    assert reason is not None


def test_decide_no_content_skip():
    f = ProbeFindings("unknown", False, 0, 2, 0, "https://x")
    rec, reason = _decide(1, 4, f)
    assert rec == "skip"
    assert "no SDE" in reason or "low value" in reason


def test_decide_maybe_middle_ground():
    f = ProbeFindings("spa_unknown", False, 0, 30, 10, "https://x")
    rec, _ = _decide(3, 3, f)
    assert rec == "maybe"


def test_decide_error_force_skip():
    f = ProbeFindings("unknown", False, 0, 0, 0, "https://x", error="navigation timeout")
    rec, reason = _decide(3, 2, f)
    assert rec == "skip"
    assert "probe failed" in reason


# --- probe_company integration (no careers_url) ---

def test_probe_company_without_url():
    c = Company(name="X", cities=["北京"], enabled=True, careers_url=None)
    result = probe_company(c, headless=True, timeout_ms=100)
    assert isinstance(result, ProbeResult)
    assert result.recommendation == "skip"
    assert "careers_url" in (result.skip_reason or "")
