"""Count reruns caused by no-op multiselect/slider interactions."""

import re
import sys

from playwright.sync_api import Page, sync_playwright

SLIDERS = {"Slide": 0, "SlideMin": 1, "Range — start": 2}
URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3001"


def runs(page: Page) -> int:
    page.wait_for_timeout(1200)
    text = page.get_by_text(re.compile(r"RUNS=\d+")).inner_text()
    return int(text.split("=")[1])


def thumb_center(page: Page, name: str) -> tuple[float, float]:
    box = page.get_by_role("slider").nth(SLIDERS[name]).locator("xpath=../..").bounding_box()
    assert box is not None
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def check(page: Page, label: str, action) -> None:
    before = runs(page)
    action()
    after = runs(page)
    status = "RERUN" if after > before else "no rerun"
    print(f"{label:<55} {status} ({before} -> {after})")


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1000, "height": 900})
    page.goto(URL)
    page.get_by_text(re.compile(r"RUNS=\d+")).wait_for()
    combo = page.get_by_role("combobox", name="Multi")

    def ms_escape() -> None:
        combo.click()
        page.get_by_role("listbox").wait_for()
        page.keyboard.press("Escape")

    def ms_outside() -> None:
        combo.click()
        page.get_by_role("listbox").wait_for()
        page.mouse.click(900, 850)

    def ms_tab() -> None:
        combo.click()
        page.get_by_role("listbox").wait_for()
        page.keyboard.press("Tab")

    def ms_focus_blur() -> None:
        combo.focus()
        page.keyboard.press("Escape")
        page.mouse.click(900, 850)

    def click_thumb(name: str):
        def _run() -> None:
            x, y = thumb_center(page, name)
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.up()

        return _run

    def key_on(name: str, key: str):
        def _run() -> None:
            page.get_by_role("slider").nth(SLIDERS[name]).focus()
            page.keyboard.press(key)

        return _run

    check(page, "multiselect: open -> Escape", ms_escape)
    check(page, "multiselect: open -> click outside", ms_outside)
    check(page, "multiselect: open -> Tab", ms_tab)
    check(page, "slider: click thumb (no move)", click_thumb("Slide"))
    check(page, "slider: ArrowLeft at min", key_on("SlideMin", "ArrowLeft"))
    check(page, "slider: Home at min", key_on("SlideMin", "Home"))
    check(
        page, "range slider: click start thumb (no move)", click_thumb("Range — start")
    )
    # Positive control: a real change must rerun.
    check(
        page, "CONTROL slider: ArrowRight (real change)", key_on("Slide", "ArrowRight")
    )
    print("values:", page.get_by_role("slider").nth(0).input_value())

    browser.close()
