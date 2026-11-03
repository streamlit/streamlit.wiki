"""Check that a chart's "Show data" toolbar action still opens the grid (and back).

Usage: uv run python work-tmp/chart-perf/show_data_check.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness


async def main() -> None:
    server = harness.Server(Path(harness.HERE / "results" / "server-logs"))
    server.start()
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(args=harness.GPU_ARGS)
            for lib in ("echarts", "altair"):
                page = await browser.new_page(viewport=harness.VIEWPORT)
                requested: list[str] = []
                page.on(
                    "request", lambda req: requested.append(req.url.rsplit("/", 1)[-1])
                )
                await page.goto(
                    f"{server.url}/?lib={lib}&type=line&n=1000&variant=default&seed=0"
                )
                await page.get_by_text("PERF_MARKER").wait_for(timeout=60_000)
                await asyncio.sleep(1)
                grid_before = any(
                    name.startswith(("ReadOnlyGrid", "DataFrame."))
                    for name in requested
                )
                chart = page.locator(f'[data-testid="{harness.TESTIDS[lib]}"]').first
                await chart.hover()
                await page.get_by_role("button", name="Show data").first.click()
                await page.locator('[data-testid="stDataFrame"]').first.wait_for(
                    timeout=30_000
                )
                grid_after = any(
                    name.startswith(("ReadOnlyGrid", "DataFrame."))
                    for name in requested
                )
                await page.locator('[data-testid="stDataFrame"]').first.hover()
                await page.get_by_role("button", name="Show chart").first.click()
                await chart.wait_for(timeout=30_000)
                print(
                    f"{lib}: grid chunk before click={grid_before}, after click={grid_after}; "
                    "Show data → grid → Show chart works",
                    flush=True,
                )
                await page.close()
            await browser.close()
    finally:
        server.stop()


asyncio.run(main())
