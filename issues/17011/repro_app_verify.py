"""Playwright verification for GitHub issue #17011."""

from __future__ import annotations

import os
import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from e2e_playwright.conftest import wait_for_app_loaded


def main() -> None:
    app_url = os.environ.get("STREAMLIT_APP_URL", "http://localhost:8600")
    tested_version = os.environ.get("TESTED_VERSION", "unknown").replace(".", "_")
    output_dir = Path(os.environ.get("OUT_DIR", "work-tmp/debug")) / "gh-17011"
    output_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.goto(app_url)
        wait_for_app_loaded(page)

        page.get_by_role("button", name="Open dialog").click()
        dialog = page.get_by_role("dialog")
        expect(dialog).to_be_visible()

        increment_button = dialog.get_by_role("button", name="Increment")
        increment_button.click()
        expect(dialog.get_by_text(re.compile(r"Clicks:\s*1"))).to_be_visible()

        parent_runs = page.get_by_text(re.compile(r"Parent runs:\s*\d+"))
        parent_runs_text = parent_runs.text_content()
        if parent_runs_text is None:
            raise RuntimeError("Could not read the parent fragment run count.")
        parent_runs_match = re.search(r"\d+", parent_runs_text)
        if parent_runs_match is None:
            raise RuntimeError(
                f"Could not parse the parent fragment run count: {parent_runs_text!r}"
            )
        current_parent_runs = int(parent_runs_match.group())
        page.get_by_text(
            re.compile(rf"Parent runs:\s*{current_parent_runs + 1}")
        ).wait_for(
            state="visible", timeout=10_000
        )
        expect(dialog).to_be_visible()

        increment_button.click()
        page.wait_for_timeout(2_000)
        page.screenshot(
            path=output_dir
            / f"dialog_after_parent_fragment_rerun_{tested_version}.png",
            full_page=True,
        )

        expect(dialog.get_by_text(re.compile(r"Clicks:\s*2"))).to_be_visible(
            timeout=3_000
        )
        browser.close()


if __name__ == "__main__":
    main()
