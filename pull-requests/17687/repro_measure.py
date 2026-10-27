"""Measure the P0.2 verification app with Playwright bounding boxes."""

import json
import sys

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3001"
WIDTH = int(sys.argv[2]) if len(sys.argv) > 2 else 1440
CLICK = len(sys.argv) > 3 and sys.argv[3] == "click"

JS = """
() => {
  const box = el => {
    const r = el.getBoundingClientRect()
    return [Math.round(r.top + window.scrollY), Math.round(r.height), Math.round(r.width)]
  }
  const out = {}
  for (const el of document.querySelectorAll('[class*="st-key-"]')) {
    const key = [...el.classList].find(c => c.startsWith('st-key-')).slice(7)
    if (key.endsWith('_btn')) continue
    out[key] = box(el)
  }
  const sub = (key, sel) => {
    const root = document.querySelector('.st-key-' + key)
    return root ? [...root.querySelectorAll(sel)].map(box) : null
  }
  for (const key of Object.keys(out)) {
    if (key.startsWith('s7_')) out[key + ' chart'] = sub(key, '[data-testid="stVegaLiteChart"]')
    if (key.startsWith('s1_')) out[key + ' metrics'] = sub(key, '[data-testid="stMetric"]')
    if (key.startsWith('s8_') && !key.match(/_\\d$/)) out[key + ' imgs'] = sub(key, 'img')
    if (key === 's5_metrics_row') out[key + ' metrics'] = sub(key, '[data-testid="stMetric"]')
    if (key.startsWith('s4_')) {
      out[key + ' chart'] = sub(key, '[data-testid="stVegaLiteChart"], [data-testid="stPlotlyChart"], [data-testid="stEChartsChart"], .stECharts, iframe')
    }
  }
  out['exceptions'] = document.querySelectorAll('[data-testid="stException"]').length
  return out
}
"""

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": WIDTH, "height": 1000})
    page.goto(URL)
    page.wait_for_selector('[data-testid="stAppViewContainer"]')
    page.wait_for_function(
        "() => !document.querySelector('[data-testid=\"stStatusWidget\"]')"
        " && document.querySelectorAll('[data-testid=\"stSkeleton\"]').length === 0",
        timeout=30000,
    )
    page.wait_for_timeout(3000)
    if CLICK:
        page.locator(".st-key-s2_par_a_btn button").click()
        page.locator(".st-key-s2_reg_a_btn button").click()
        page.wait_for_timeout(3000)
    result = page.evaluate(JS)
    page.screenshot(path=f"work-tmp/layout-P0.2-{WIDTH}.png", full_page=True)
    browser.close()

for key, value in result.items():
    print(key, json.dumps(value))
