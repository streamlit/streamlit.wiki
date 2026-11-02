"""Count reruns caused by no-op interactions on other widgets."""

import re
import sys

from playwright.sync_api import Page, sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3001"
OUT = "work-tmp/noop_rerun_probe"


def runs(page: Page) -> int:
    page.wait_for_timeout(1200)
    text = page.get_by_text(re.compile(r"RUNS=\d+")).inner_text()
    return int(text.split("=")[1])


def check(page: Page, label: str, action) -> None:
    before = runs(page)
    note = action() or ""
    after = runs(page)
    status = "RERUN" if after > before else "no rerun"
    print(f"{label:<52} {status} ({before} -> {after}) {note}")


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1000, "height": 2600})
    page.goto(URL)
    page.get_by_text(re.compile(r"RUNS=\d+")).wait_for()
    page.get_by_test_id("stPlotlyChart").wait_for()
    page.wait_for_timeout(1500)

    def radio_same() -> None:
        page.get_by_test_id("stRadio").get_by_text("r1").click()

    def select_same() -> None:
        page.get_by_test_id("stSelectbox").get_by_role("combobox").click()
        page.get_by_role("option", name="s1").click()

    def tab_active() -> None:
        page.get_by_role("tab", name="Tab1").click()

    def textarea_revert() -> None:
        ta = page.get_by_test_id("stTextArea").locator("textarea")
        ta.click()
        page.keyboard.type("x")
        page.keyboard.press("Backspace")
        ta.blur()
        return f"value={ta.input_value()!r}"

    def color_escape() -> str:
        page.get_by_test_id("stColorPickerBlock").click()
        page.get_by_test_id("stColorPickerPopover").wait_for()
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)
        return (
            f"popover open={page.get_by_test_id('stColorPickerPopover').is_visible()}"
        )

    def color_outside() -> str:
        page.get_by_test_id("stColorPickerBlock").click()
        page.get_by_test_id("stColorPickerPopover").wait_for()
        page.mouse.click(980, 300)
        page.wait_for_timeout(300)
        return (
            f"popover open={page.get_by_test_id('stColorPickerPopover').is_visible()}"
        )

    def date_same() -> str:
        page.get_by_test_id("stDateInput").locator("input, [role=group]").first.click()
        day = page.get_by_role("button", name=re.compile(r"June 15, 2024"))
        day.first.click()
        page.wait_for_timeout(300)
        return ""

    def number_same() -> str:
        ni = page.get_by_test_id("stNumberInput").nth(0).locator("input")
        ni.click()
        page.keyboard.press("ControlOrMeta+A")
        page.keyboard.type("5")
        page.keyboard.press("Tab")
        return f"value={ni.input_value()!r}"

    def number_empty_escape() -> None:
        nie = page.get_by_test_id("stNumberInput").nth(1).locator("input")
        nie.click()
        page.keyboard.press("Escape")

    def df_sort() -> str:
        grid = page.get_by_test_id("stDataFrame")
        box = grid.bounding_box()
        assert box is not None
        # Header of the first visible column ("alpha").
        page.mouse.click(box["x"] + 40, box["y"] + 17)
        page.wait_for_timeout(500)
        grid.screenshot(path=f"{OUT}/df_after_sort.png")
        return "(see df_after_sort.png)"

    def plotly_dblclick() -> None:
        page.locator(".nsewdrag").first.dblclick()

    def radio_change() -> None:
        page.get_by_test_id("stRadio").get_by_text("r2").click()

    check(page, "CONTROL radio: click selected option", radio_same)
    check(page, "CONTROL selectbox: pick selected option", select_same)
    check(page, "tabs(on_change=rerun): click active tab", tab_active)
    check(page, "text_area: type x, Backspace, blur", textarea_revert)
    check(page, "color_picker: open -> Escape", color_escape)
    check(page, "color_picker: open -> click outside", color_outside)
    check(page, "date_input: re-pick selected date", date_same)
    check(page, "number_input: retype same number, Tab", number_same)
    check(page, "number_input(None): Escape while empty", number_empty_escape)
    check(page, "dataframe(on_select): sort column", df_sort)
    check(page, "plotly(on_select): double-click, no selection", plotly_dblclick)
    check(page, "CONTROL radio: pick other option (real change)", radio_change)

    browser.close()
