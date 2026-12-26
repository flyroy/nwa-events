"""Fetch pages that only show events after JavaScript runs, using headless Chromium."""
from __future__ import annotations

from .readers import USER_AGENT

_state: dict = {}


def render_fetch(url: str) -> str:
    if "page" not in _state:
        from playwright.sync_api import sync_playwright

        pw = sync_playwright().start()
        browser = pw.chromium.launch()
        _state.update(pw=pw, browser=browser, page=browser.new_page(user_agent=f"Mozilla/5.0 {USER_AGENT}"))
    page = _state["page"]
    page.goto(url, wait_until="networkidle", timeout=45_000)
    page.wait_for_timeout(2_000)
    return page.content()


def close() -> None:
    if "browser" in _state:
        _state["browser"].close()
        _state["pw"].stop()
        _state.clear()
