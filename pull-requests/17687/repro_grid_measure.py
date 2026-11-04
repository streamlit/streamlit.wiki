"""Measure the grid exploration app: keyed containers and their key children."""

import json
import sys

from playwright.sync_api import sync_playwright

URL = sys.argv[1]
WIDTH = int(sys.argv[2])
SHOTS = sys.argv[3:]

JS = """
() => {
  const box = el => {
    const r = el.getBoundingClientRect()
    return [Math.round(r.top + window.scrollY), Math.round(r.height), Math.round(r.width), Math.round(r.left)]
  }
  const out = {}
  const sel = {
    metrics: '[data-testid="stMetric"]',
    charts: '[data-testid="stVegaLiteChart"], [data-testid="stPlotlyChart"], [data-testid="stEChartsChart"], [data-testid="stDataFrame"]',
    imgs: 'img',
    drawn: 'canvas, svg.marks',
  }
  for (const el of document.querySelectorAll('[class*="st-key-"]')) {
    const key = [...el.classList].find(c => c.startsWith('st-key-')).slice(7)
    const entry = { box: box(el) }
    for (const [name, s] of Object.entries(sel)) {
      const found = [...el.querySelectorAll(s)].map(box)
      if (found.length && (key.startsWith('g1') || key.startsWith('g5') || key.startsWith('g6') || key.startsWith('g7') || key.startsWith('g8') || key.startsWith('g9') || key.startsWith('g10'))) entry[name] = found
    }
    out[key] = entry
  }
  out.exceptions = [...document.querySelectorAll('[data-testid="stException"]')].map(e => e.innerText.slice(0, 200))
  return out
}
"""

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": WIDTH, "height": 1000})
    page.goto(URL)
    page.wait_for_selector('[data-testid="stAppViewContainer"]')
    page.wait_for_timeout(8000)
    result = page.evaluate(JS)
    for key in SHOTS:
        loc = page.locator(f".st-key-{key}").first
        loc.scroll_into_view_if_needed()
        page.wait_for_timeout(400)
        loc.screenshot(path=f"work-tmp/grid-{WIDTH}-{key}.png")
    browser.close()

for key, value in result.items():
    print(key, json.dumps(value))
