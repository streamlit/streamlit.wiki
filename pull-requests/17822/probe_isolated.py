"""Re-check color_picker outside click and date_input re-pick, each on a fresh page."""

import re

from playwright.sync_api import Browser, Page, sync_playwright

URL = "http://localhost:3001"


def runs(page: Page) -> int:
    page.wait_for_timeout(1200)
    return int(page.get_by_text(re.compile(r"RUNS=\d+")).inner_text().split("=")[1])


def fresh(browser: Browser) -> Page:
    page = browser.new_page(viewport={"width": 1000, "height": 2600})
    page.goto(URL)
    page.get_by_text(re.compile(r"RUNS=\d+")).wait_for()
    page.get_by_test_id("stPlotlyChart").wait_for()
    page.wait_for_timeout(1500)
    return page


with sync_playwright() as p:
    browser = p.chromium.launch()

    page = fresh(browser)
    before = runs(page)
    page.get_by_test_id("stColorPickerBlock").click()
    pop = page.get_by_test_id("stColorPickerPopover")
    pop.wait_for()
    page.get_by_text(re.compile(r"RUNS=\d+")).click()
    page.wait_for_timeout(300)
    print(
        f"color_picker: open -> click outside  popover open={pop.is_visible()} "
        f"runs {before} -> {runs(page)}"
    )
    page.close()

    page = fresh(browser)
    before = runs(page)
    page.get_by_test_id("stDateInput").locator("input, [role=group]").first.click()
    day = page.get_by_role("button", name=re.compile(r"June 15, 2024"))
    labels = [day.nth(i).get_attribute("aria-label") for i in range(day.count())]
    print("date buttons matched:", labels)
    day.first.click()
    print(f"date_input: re-pick selected date  runs {before} -> {runs(page)}")
    print(
        "date value:",
        page.get_by_test_id("stDateInput").inner_text().replace("\n", " | "),
    )
    page.close()

    browser.close()
