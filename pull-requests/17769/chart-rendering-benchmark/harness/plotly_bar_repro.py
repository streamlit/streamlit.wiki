"""Standalone plotly.js reproduction of the O(n²) bar draw (no Streamlit).

Times `Plotly.newPlot` for a single bar trace with N bars in headless
Chromium, for several plotly.js versions, with all-positive and mixed-sign y.

Usage: uv run python work-tmp/chart-perf/plotly_bar_repro.py
"""

from __future__ import annotations

import asyncio

from playwright.async_api import async_playwright

VERSIONS = ["3.7.0", "4.0.0", "4.2.0"]
SIZES = [10_000, 30_000, 60_000]

PAGE = """<!doctype html><html><head><meta charset="utf-8">
<script src="https://cdn.jsdelivr.net/npm/plotly.js-dist-min@{version}/plotly.min.js"></script>
</head><body><div id="plot" style="width:900px;height:450px"></div></body></html>"""

TIME_JS = """async ([n, mixed, noText]) => {
  const x = new Array(n), y = new Array(n);
  for (let i = 0; i < n; i++) { x[i] = i; y[i] = (mixed && i % 2 ? -1 : 1) * (1 + (i * 7919) % 100); }
  const t0 = performance.now();
  await Plotly.newPlot('plot', [noText ? {type: 'bar', x, y, textposition: 'none'} : {type: 'bar', x, y}]);
  return performance.now() - t0;
}"""


async def main() -> None:
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            args=["--use-angle=metal", "--no-proxy-server"]
        )
        print(f"Chromium {browser.version}")
        print(
            "| plotly.js | bars | all positive (ms) | mixed sign (ms) | all positive, textposition none (ms) |"
        )
        print("|---|---:|---:|---:|---:|")
        for version in VERSIONS:
            for n in SIZES:
                times = []
                for mixed, no_text in ((False, False), (True, False), (False, True)):
                    page = await browser.new_page()
                    await page.set_content(
                        PAGE.format(version=version), wait_until="load"
                    )
                    times.append(await page.evaluate(TIME_JS, [n, mixed, no_text]))
                    await page.close()
                print(
                    f"| {version} | {n:,} | {times[0]:,.0f} | {times[1]:,.0f} | {times[2]:,.0f} |",
                    flush=True,
                )
        await browser.close()


asyncio.run(main())
