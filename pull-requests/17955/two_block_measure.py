"""Sample the card's skeleton state over the first load and two refreshes."""

import sys
import time

from playwright.sync_api import sync_playwright

URL = sys.argv[1]
DURATION_S = float(sys.argv[2]) if len(sys.argv) > 2 else 13

STATE_JS = """() => {
  const card = document.querySelector('.st-key-card')
  const footer = [...document.querySelectorAll('[data-testid="stCaptionContainer"]')]
    .find(el => el.textContent.includes('Footer'))
  const inline = [...document.querySelectorAll('[data-testid="stLoadingBlockSkeleton"]')]
    .map(el => Math.round(el.getBoundingClientRect().height))
  const overlays = [...document.querySelectorAll('[data-testid="stPendingSkeleton"]')]
    .map(el => Number(getComputedStyle(el).opacity) > 0.5 ? 'visible' : 'hidden')
  const charts = document.querySelectorAll('[data-testid="stVegaLiteChart"]').length
  const chartIds = [...document.querySelectorAll('[data-testid="stVegaLiteChart"]')]
    .map(el => el.dataset.mountId || (el.dataset.mountId = Math.random().toString(36).slice(2, 6)))
  return {
    card: card ? Math.round(card.getBoundingClientRect().height) : null,
    footerY: footer ? Math.round(footer.getBoundingClientRect().top) : null,
    inline, overlays, charts, chartIds,
  }
}"""

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 900, "height": 900})
    start = time.monotonic()
    page.goto(URL)
    last = None
    next_heartbeat = 1.0
    while (elapsed := time.monotonic() - start) < DURATION_S:
        state = page.evaluate(STATE_JS)
        if state != last or elapsed >= next_heartbeat:
            print(f"{elapsed:6.2f}s {state}", flush=True)
            last = state
            next_heartbeat = elapsed + 1.0
        page.wait_for_timeout(50)
    browser.close()
