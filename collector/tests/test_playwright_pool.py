"""Playwright SPA detection tests (don't actually launch chromium)."""

from __future__ import annotations

from collector.playwright_pool import is_spa_response


def test_nextjs_marker_detected():
    html = '<html><body><div id="app"></div><script>window.__NEXT_DATA__ = {}</script></body></html>'
    assert is_spa_response(html) is True


def test_vue_empty_app_div_detected():
    html = '<html><body><div id="app"></div></body></html>'
    assert is_spa_response(html) is True


def test_react_root_div_detected():
    html = '<html><body><div id="root"></div></body></html>'
    assert is_spa_response(html) is True


def test_initial_state_marker_detected():
    html = '<html><body><script>window.__INITIAL_STATE__ = {"jobs":[]}</script></body></html>'
    assert is_spa_response(html) is True


def test_static_html_not_spa():
    html = """<html><body>
        <h1>Jobs</h1>
        <ul>
            <li>Java Engineer - Beijing</li>
            <li>Python Engineer - Shanghai</li>
        </ul>
    </body></html>"""
    assert is_spa_response(html) is False


def test_small_html_with_only_scripts_detected():
    html = '<html><body><script src="bundle.js"></script></body></html>'
    assert is_spa_response(html) is True


def test_empty_content():
    assert is_spa_response("") is False
