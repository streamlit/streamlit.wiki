"""Playwright verification for GitHub Issue #17074.

Assertions FAIL when the reported Safari first-paint selected-style bug exists.
The reporter says Chromium and Playwright WebKit do not show the bug; this
script still checks those engines and records DOM/style evidence.
"""

from __future__ import annotations

import os
import sys

from playwright.sync_api import Locator, Page, sync_playwright

from e2e_playwright.conftest import wait_for_app_loaded
from e2e_playwright.shared.app_utils import expect_prefixed_markdown, get_button_group


def _pill_buttons(page: Page) -> Locator:
    pills = get_button_group(page, "filter_pills")
    return pills.locator("button[data-variant='pills']")


def _collect_button_state(page: Page) -> list[dict[str, str | None]]:
    buttons = _pill_buttons(page)
    states: list[dict[str, str | None]] = []
    for i in range(buttons.count()):
        button = buttons.nth(i)
        states.append(
            {
                "text": button.inner_text().strip(),
                "data-selected": button.get_attribute("data-selected"),
                "aria-pressed": button.get_attribute("aria-pressed"),
                "border-color": button.evaluate(
                    "el => getComputedStyle(el).borderColor"
                ),
                "background-color": button.evaluate(
                    "el => getComputedStyle(el).backgroundColor"
                ),
                "color": button.evaluate("el => getComputedStyle(el).color"),
            }
        )
    return states


def _looks_selected(state: dict[str, str | None]) -> bool:
    """Treat a pill as visually selected if data-selected is present or
    computed colors match the primary selected chrome (rgb(79, 70, 229)).
    """
    if state["data-selected"] is not None:
        return True
    border = state["border-color"] or ""
    return "79, 70, 229" in border or "79,70,229" in border.replace(" ", "")


def _verify_engine(page: Page, out_dir: str, engine: str) -> bool:
    """Return True when the bug is present (all pills look selected, value empty)."""
    wait_for_app_loaded(page)
    expect_prefixed_markdown(page, "Selected value:", "[]")

    screenshot_path = f"{out_dir}/gh-17074/repro_gh_17074_{engine}.png"
    page.screenshot(path=screenshot_path, full_page=True)
    print(f"Screenshot saved: {screenshot_path}")

    states = _collect_button_state(page)
    print(f"{engine} button state: {states}")
    if len(states) != 3:
        raise RuntimeError(f"{engine}: expected 3 pills, got {len(states)}")

    selected_looking = [s for s in states if _looks_selected(s)]
    bug_present = len(selected_looking) == len(states)
    if bug_present:
        print(
            f"BUG CONFIRMED in {engine}: all {len(states)} pills look selected "
            "while the widget value is []"
        )
    else:
        print(
            f"No bug in {engine}: "
            f"{len(selected_looking)}/{len(states)} pills look selected"
        )
    return bug_present


def main() -> int:
    app_url = os.environ.get("STREAMLIT_APP_URL", "http://localhost:8600")
    out_dir = os.environ.get("OUT_DIR", "work-tmp/debug")
    os.makedirs(f"{out_dir}/gh-17074", exist_ok=True)

    engines = os.environ.get("PLAYWRIGHT_ENGINES", "chromium,webkit").split(",")
    bug_in_any = False

    with sync_playwright() as p:
        for engine in engines:
            engine = engine.strip()
            browser_type = getattr(p, engine)
            browser = browser_type.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            # Fresh navigation, matching the reporter's "new tab" step.
            page.goto(app_url)
            try:
                if _verify_engine(page, out_dir, engine):
                    bug_in_any = True
            finally:
                browser.close()

    if bug_in_any:
        return 1
    print("Verification complete — no bug detected in Playwright engines")
    return 0


if __name__ == "__main__":
    sys.exit(main())
