"""Check that an Update rerun actually redraws the chart (screenshot before/after).

Usage: uv run python work-tmp/chart-perf/update_visual_check.py <lib> <type> <n> <variant>...
"""

from __future__ import annotations

import asyncio
import hashlib
import sys
from pathlib import Path

from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness

OUT = harness.HERE / "results" / "update-check"


async def main() -> None:
    lib, chart_type, n = sys.argv[1:4]
    variants = sys.argv[4:]
    OUT.mkdir(parents=True, exist_ok=True)
    server = harness.Server(Path(harness.HERE / "results" / "server-logs"))
    server.start()
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(args=harness.GPU_ARGS)
            for variant in variants:
                ctx = await browser.new_context(
                    viewport=harness.VIEWPORT, device_scale_factor=1
                )
                page = await ctx.new_page()
                await page.goto(
                    f"{server.url}/?lib={lib}&type={chart_type}&n={n}&variant={variant}&seed=0"
                )
                await page.get_by_text("PERF_MARKER seed=0").wait_for(timeout=120_000)
                await asyncio.sleep(4)
                chart = page.locator(f'[data-testid="{harness.TESTIDS[lib]}"]').first
                before = await chart.screenshot(
                    path=str(OUT / f"{variant}-{chart_type}-{n}-before.png")
                )
                await page.click('[data-testid="stButton"] button')
                await page.get_by_text("PERF_MARKER seed=1").wait_for(timeout=120_000)
                await asyncio.sleep(6)
                after = await chart.screenshot(
                    path=str(OUT / f"{variant}-{chart_type}-{n}-after.png")
                )
                same = (
                    hashlib.sha1(before).hexdigest() == hashlib.sha1(after).hexdigest()
                )
                print(
                    f"{variant}: chart pixels {'UNCHANGED' if same else 'changed'} after Update",
                    flush=True,
                )
                await ctx.close()
            await browser.close()
    finally:
        server.stop()


asyncio.run(main())
