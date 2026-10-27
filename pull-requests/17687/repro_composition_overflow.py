"""Compare composition chart boxes with their drawn canvas and the next element."""

import json

from playwright.sync_api import sync_playwright

JS = """
() => {
  const box = el => {
    if (!el) return null
    const r = el.getBoundingClientRect()
    return [Math.round(r.top), Math.round(r.bottom), Math.round(r.width)]
  }
  const out = {}
  for (const el of document.querySelectorAll('[class*="st-key-s7b_"]')) {
    const key = [...el.classList].find(c => c.startsWith('st-key-')).slice(7)
    const chart = el.querySelector('[data-testid="stVegaLiteChart"]')
    const drawn = el.querySelector('canvas, svg.marks')
    const texts = el.querySelectorAll('[data-testid="stMarkdownContainer"]')
    out[key] = {
      card: box(el),
      chart: box(chart),
      drawn: box(drawn),
      next: box(texts[texts.length - 1]),
    }
  }
  return out
}
"""

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    page.goto("http://localhost:3001")
    page.wait_for_selector('[data-testid="stAppViewContainer"]')
    page.wait_for_timeout(6000)
    page.locator(".st-key-s7b_facet_250").scroll_into_view_if_needed()
    page.wait_for_timeout(1000)
    for key, value in page.evaluate(JS).items():
        print(key, json.dumps(value))
    page.locator(".st-key-s7b_vconcat_250").scroll_into_view_if_needed()
    page.wait_for_timeout(500)
    page.locator(".st-key-s7b_vconcat_250").screenshot(
        path="work-tmp/shot-s7b-vconcat-250.png"
    )
    browser.close()
