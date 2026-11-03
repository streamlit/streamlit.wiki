"""Measure an unrelated rerun (same chart data) vs. a data-changing Update.

For each config: load, wait until quiet, click "Unrelated rerun" (the chart's
data stays the same), and record the long-task total and the time until the
page is quiet again. Then click "Update" (new data) and record the same.

Usage: uv run python work-tmp/chart-perf/unrelated_rerun.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness

CONFIGS = [
    ("altair", "line", 100_000, "default"),
    ("altair", "scatter", 100_000, "canvas"),
    ("altair", "bar", 100_000, "canvas"),
    ("echarts", "line", 100_000, "tuned"),
    ("plotly", "line", 100_000, "default"),
]
REPS = 3

QUIET_JS = """async ([since, quietMs, timeoutMs]) => {
  const P = window.__perf;
  const start = performance.now();
  const busyEnd = () => {
    let last = since;
    for (const [s, d] of P.lt) if (s + d > last) last = s + d;
    for (const [s, d] of P.loaf) if (s + d > last) last = s + d;
    return Math.max(last, P.lastDraw > since ? P.lastDraw : since);
  };
  while (performance.now() - start < timeoutMs) {
    await new Promise(r => setTimeout(r, 100));
    if (performance.now() - busyEnd() >= quietMs) break;
  }
  const lt = P.lt.filter(([s]) => s >= since).reduce((a, [, d]) => a + d, 0);
  return {settledMs: busyEnd() - since, ltMs: lt};
}"""


async def click_and_measure(page, button: str, wait_text: str) -> dict:
    t0 = await page.evaluate("() => performance.now()")
    await page.get_by_role("button", name=button).click()
    await page.get_by_text(wait_text).wait_for(timeout=60_000)
    return await page.evaluate(QUIET_JS, [t0, 1000, 60_000])


async def main() -> None:
    server = harness.Server(Path(harness.HERE / "results" / "server-logs"))
    server.start()
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(args=harness.GPU_ARGS)
            wctx = await browser.new_context()
            wpage = await wctx.new_page()
            await wpage.goto(f"{server.url}/?warm=1")
            await wpage.get_by_text("WARM_DONE").wait_for(timeout=180_000)
            await wctx.close()
            print(
                "| Config | unrelated rerun: settled / long tasks | data change (Update): settled / long tasks |"
            )
            print("|---|---:|---:|")
            for lib, chart_type, n, variant in CONFIGS:
                noop, upd = [], []
                for _ in range(REPS):
                    ctx = await browser.new_context(
                        viewport=harness.VIEWPORT, device_scale_factor=harness.DPR
                    )
                    await ctx.add_init_script(harness.INIT_JS)
                    page = await ctx.new_page()
                    await page.goto(
                        f"{server.url}/?lib={lib}&type={chart_type}&n={n}&variant={variant}&seed=0&noop=1"
                    )
                    await page.get_by_text("NOOP_COUNT 0").wait_for(timeout=120_000)
                    await page.evaluate(QUIET_JS, [0, 1000, 60_000])
                    noop.append(
                        await click_and_measure(page, "Unrelated rerun", "NOOP_COUNT 1")
                    )
                    upd.append(
                        await click_and_measure(page, "Update", "PERF_MARKER seed=1")
                    )
                    await ctx.close()

                def med(xs: list[dict], k: str) -> float:
                    return sorted(x[k] for x in xs)[len(xs) // 2]

                print(
                    f"| {lib} {chart_type} {n:,} {variant} | {med(noop, 'settledMs'):.0f} / {med(noop, 'ltMs'):.0f} ms | "
                    f"{med(upd, 'settledMs'):.0f} / {med(upd, 'ltMs'):.0f} ms |",
                    flush=True,
                )
            await browser.close()
    finally:
        server.stop()


asyncio.run(main())
