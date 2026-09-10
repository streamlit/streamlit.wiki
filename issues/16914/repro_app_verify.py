"""Verify the reproduction for GitHub issue #16914."""

import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from e2e_playwright.conftest import wait_for_app_loaded, wait_for_app_run


def main() -> None:
    app_url = os.environ.get("STREAMLIT_APP_URL", "http://localhost:8600")
    test_label = os.environ.get("TEST_LABEL", "reported_version")
    evidence_dir = Path(os.environ.get("OUT_DIR", "work-tmp/debug")) / "gh-16914"
    evidence_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})

        try:
            page.goto(app_url)
            wait_for_app_loaded(page)

            success = page.get_by_text(
                "Execution continued after rendering the Unicode data."
            )
            expect(success).to_be_visible(timeout=10_000)
            session_id = page.get_by_text("Session ID:", exact=False).text_content()
            page.screenshot(
                path=evidence_dir / f"st_dataframe_{test_label}.png",
                full_page=True,
            )

            page.get_by_text("st.table", exact=True).click()
            wait_for_app_run(page)

            expect(success).to_be_visible(timeout=10_000)
            expect(page.get_by_text("Manutenção Website")).to_be_visible()
            assert (
                page.get_by_text("Session ID:", exact=False).text_content()
                == session_id
            ), "The WebSocket reconnect created a new session"
            page.screenshot(
                path=evidence_dir / f"st_table_{test_label}.png",
                full_page=True,
            )
        except Exception:
            page.screenshot(
                path=evidence_dir / "verification_failure.png",
                full_page=True,
            )
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    main()
