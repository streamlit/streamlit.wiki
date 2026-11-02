"""Double-click a Plotly chart with no selection and log browser console output."""

import re

from playwright.sync_api import sync_playwright

URL = "http://localhost:3001"


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1000, "height": 2600})
    page.on(
        "console",
        lambda msg: print("console:", msg.text) if "noop-probe" in msg.text else None,
    )
    page.goto(URL)
    runs = page.get_by_text(re.compile(r"RUNS=\d+"))
    runs.wait_for()
    page.get_by_test_id("stPlotlyChart").wait_for()
    page.wait_for_timeout(2000)
    print("before:", runs.inner_text())
    print(
        "dragmode:",
        page.evaluate(
            "() => document.querySelector('.js-plotly-plot')._fullLayout.dragmode"
        ),
    )
    page.locator(".nsewdrag").first.dblclick()
    page.wait_for_timeout(1500)
    print("after:", runs.inner_text())
    browser.close()
