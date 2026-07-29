# ruff: noqa: INP001, T201
"""Standalone Playwright verification for GitHub issue #12065.

Start ``repro_app.py`` with ``make debug`` first, then run this script from the
Streamlit repository root:

    STREAMLIT_APP_URL=http://localhost:3001 \
      PYTHONPATH=. uv run python agent-wiki/issues/12065/repro_app_verify.py

By default, the script passes when it reproduces the bug. Add ``--expect-fixed``
to turn it into a regression check for the intended behavior.
"""

from __future__ import annotations

import argparse
import os

from playwright.sync_api import Locator, Page, expect, sync_playwright

from e2e_playwright.conftest import wait_for_app_loaded, wait_for_app_run

SIDEBAR_STATE_KEY = "stSidebarCollapsed-"


def top_nav_link(page: Page, name: str) -> Locator:
    return page.get_by_test_id("stTopNavLink").filter(has_text=name)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--expect-fixed",
        action="store_true",
        help="Expect the destination page to start with a collapsed sidebar.",
    )
    args = parser.parse_args()

    app_url = os.environ.get("STREAMLIT_APP_URL", "http://localhost:3001")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 800})

        try:
            page.goto(app_url)
            wait_for_app_loaded(page)

            # Make the run deterministic and model the user-owned expanded
            # preference persisted by the sidebar toggle.
            page.evaluate("window.localStorage.clear()")
            page.evaluate(
                "key => window.localStorage.setItem(key, 'false')",
                SIDEBAR_STATE_KEY,
            )
            page.reload()
            wait_for_app_loaded(page)

            sidebar = page.get_by_test_id("stSidebar")
            expect(sidebar).to_have_attribute("aria-expanded", "true")

            # Exercise the edge case called out in the issue: the intermediate
            # page contributes no sidebar content, but the expanded preference
            # remains stored. The empty sidebar shell may stay mounted during
            # the transition, so assert the content boundary rather than the
            # shell's presence.
            top_nav_link(page, "No sidebar").click()
            wait_for_app_run(page)
            expect(page.get_by_role("heading", name="No sidebar page")).to_be_visible()
            expect(
                page.get_by_text("The sidebar is intentionally expanded on this page.")
            ).to_have_count(0)

            top_nav_link(page, "Collapsed").click()
            wait_for_app_run(page)
            expect(page.get_by_role("heading", name="Collapsed page")).to_be_visible()

            expected_aria_expanded = "false" if args.expect_fixed else "true"
            sidebar = page.get_by_test_id("stSidebar")
            expect(sidebar).to_have_attribute(
                "aria-expanded",
                expected_aria_expanded,
            )

            saved_state = page.evaluate(
                "key => window.localStorage.getItem(key)",
                SIDEBAR_STATE_KEY,
            )
            if saved_state != "false":
                raise RuntimeError(
                    f"Expected persisted expanded state 'false', got {saved_state!r}"
                )

            outcome = (
                "FIXED behavior verified" if args.expect_fixed else "BUG reproduced"
            )
            print(f"{outcome}: destination aria-expanded={expected_aria_expanded}")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
