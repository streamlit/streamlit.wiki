"""Measure stretch dataframe heights in the P0.1 repro app.

Usage: uv run python work-tmp/layout-P0.1-measure.py <app_url> [browser]
"""

import sys

from playwright.sync_api import sync_playwright

URL = sys.argv[1]
BROWSER = sys.argv[2] if len(sys.argv) > 2 else "chromium"
KEYS = [
    "df_root",
    "plain",
    "plain_small",
    "plain_editor",
    "card_df",
    "card_chart",
    "tall_df",
    "tall_sibling",
    "fixed",
    "fixed_row_df",
    "fixed_row_chart",
]

JS = """
(keys) => keys.map((key) => {
  const el = key === "df_root"
    ? document.querySelector('[data-testid="stDataFrame"]')
    : document.querySelector(`.st-key-${key}`)
  if (!el) return [key, null, null]
  const df = el.matches('[data-testid="stDataFrame"]')
    ? el
    : el.querySelector('[data-testid="stDataFrame"]')
  const h = (n) => n ? Math.round(n.getBoundingClientRect().height) : null
  return [key, h(el), h(df)]
})
"""

with sync_playwright() as p:
    browser = getattr(p, BROWSER).launch()
    for width in (1440, 390):
        page = browser.new_page(viewport={"width": width, "height": 900})
        page.goto(URL)
        page.wait_for_selector(".st-key-fixed_row_chart [data-testid=stVegaLiteChart]", state="attached", timeout=30000)
        page.wait_for_timeout(2500)
        print(f"--- {BROWSER} {width}px (key: container / dataframe)")
        for key, h, df_h in page.evaluate(JS, KEYS):
            print(f"{key:16} {h!s:>6} {df_h!s:>6}")
        page.close()
    browser.close()
