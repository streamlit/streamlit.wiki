"""Verify the reproduction for GitHub issue #16977."""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

from e2e_playwright.conftest import wait_for_app_loaded


app_url = os.environ.get("STREAMLIT_APP_URL", "http://localhost:8600")
out_dir = Path(os.environ.get("OUT_DIR", "work-tmp/debug")) / "gh-16977"
test_label = os.environ.get("TEST_LABEL", "unknown").replace(".", "_")
out_dir.mkdir(parents=True, exist_ok=True)

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    page.goto(app_url)
    wait_for_app_loaded(page)
    page.wait_for_timeout(1000)

    main = page.locator("section.stMain")
    metrics = main.evaluate(
        """element => ({
            scrollTop: element.scrollTop,
            scrollHeight: element.scrollHeight,
            clientHeight: element.clientHeight,
        })"""
    )
    heading_in_viewport = page.get_by_text("Dashboard heading").evaluate(
        """element => {
            const rect = element.getBoundingClientRect()
            return rect.bottom > 0 && rect.top < window.innerHeight
        }"""
    )
    screenshot = out_dir / f"repro_gh_16977_{test_label}.png"
    page.screenshot(path=str(screenshot))
    browser.close()

print(
    f"scrollTop={metrics['scrollTop']}, scrollHeight={metrics['scrollHeight']}, "
    f"clientHeight={metrics['clientHeight']}, "
    f"headingInViewport={heading_in_viewport}"
)
assert metrics["scrollTop"] == 0, "The main area scrolled on initial load"
assert heading_in_viewport, "The dashboard heading is outside the initial viewport"
