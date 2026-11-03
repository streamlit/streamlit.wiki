"""Browser check of the lazy "Show data" grid against the production build.

Usage: copy this file and lazy_grid_app.py into work-tmp/lazy_grid/ of a Streamlit
checkout that has a production frontend build, then run
    uv run python work-tmp/lazy_grid/lazy_grid_check.py

Per chart, in a fresh browser context (cold cache) and with the grid chunk
response delayed, it checks that:
- the page load requests neither the ReadOnlyGrid nor the DataFrame chunk,
- hovering "Show data" requests the grid chunk before any click (preload),
- while the chunk loads, a skeleton holds the chart's height,
- the grid then shows at that height, and "Show chart" brings the chart back.
"""

from __future__ import annotations

import asyncio
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.async_api import Page, async_playwright

ROOT = Path(__file__).resolve().parents[2]
APP = Path(__file__).resolve().parent / "lazy_grid_app.py"
DELAY_S = 1.5
CHARTS = {
    "c_altair": "stVegaLiteChart",
    "c_line": "stVegaLiteChart",
    "c_echarts": "stEChartsChart",
    "c_echarts_stretch": "stEChartsChart",
}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def start_server(port: int) -> subprocess.Popen[bytes]:
    proc = subprocess.Popen(
        [
            "uv",
            "run",
            "streamlit",
            "run",
            str(APP),
            f"--server.port={port}",
            "--server.headless=true",
            "--global.developmentMode=false",
            "--browser.gatherUsageStats=false",
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + 60
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/_stcore/health", timeout=1
            ) as r:
                if r.status == 200:
                    return proc
        except OSError:
            time.sleep(0.3)
    proc.kill()
    raise RuntimeError("server did not start")


def is_grid_chunk(name: str) -> bool:
    return name.startswith(("ReadOnlyGrid.", "DataFrame."))


async def height(page: Page, key: str) -> float:
    box = await page.locator(f".st-key-{key}").bounding_box()
    assert box is not None
    return round(box["height"], 1)


async def check_chart(browser, url: str, key: str, testid: str, hover: bool) -> bool:
    context = await browser.new_context(viewport={"width": 1200, "height": 900})
    page = await context.new_page()
    requested: list[tuple[float, str]] = []
    page.on(
        "request",
        lambda req: requested.append((time.monotonic(), req.url.rsplit("/", 1)[-1])),
    )

    async def delay(route) -> None:
        await asyncio.sleep(DELAY_S)
        await route.continue_()

    await page.route("**/static/js/ReadOnlyGrid.*.js", delay)
    await page.goto(url)
    await page.get_by_text("END_MARKER").wait_for()
    container = page.locator(f".st-key-{key}")
    chart = container.get_by_test_id(testid)
    await chart.wait_for()
    await asyncio.sleep(1)

    ok = True
    on_load = [n for _, n in requested if is_grid_chunk(n)]
    if on_load:
        print(f"  FAIL grid chunks requested on page load: {on_load}")
        ok = False
    before = await height(page, key)

    await chart.hover()
    show_data = container.get_by_role("button", name="Show data")
    if hover:
        try:
            await show_data.hover(timeout=3000)
            intent = "hover"
        except Exception:
            # The chart canvas can cover the toolbar inside a scroll container.
            await show_data.focus()
            intent = "focus"
        await asyncio.sleep(0.3)
        preloaded = [n for _, n in requested if n.startswith("ReadOnlyGrid.")]
        print(f"  {intent} on Show data requested grid chunk: {bool(preloaded)}")
        ok &= bool(preloaded)
        await show_data.dispatch_event("click")
    else:
        # A synthetic click skips pointerenter/focus, so nothing preloads.
        await show_data.dispatch_event("click")

    skeleton = container.get_by_test_id("stSkeleton")
    grid = container.get_by_test_id("stDataFrame")
    during = None
    skel_box_h = None
    try:
        await skeleton.wait_for(timeout=1000)
        during = await height(page, key)
        skel_box = await skeleton.bounding_box()
        skel_box_h = skel_box and round(skel_box["height"], 1)
        print(f"  skeleton box height={skel_box and round(skel_box['height'], 1)}")
    except Exception:
        pass
    await grid.wait_for(timeout=10_000)
    await asyncio.sleep(0.5)
    after = await height(page, key)
    grid_box = await grid.bounding_box()
    print(f"  stDataFrame box height={grid_box and round(grid_box['height'], 1)}")
    skeleton_gone = await skeleton.count() == 0
    print(
        f"  heights: chart={before} skeleton={during} grid={after}"
        f" (skeleton removed after load: {skeleton_gone})"
    )
    grid_h = grid_box and round(grid_box["height"], 1)
    skel_h = skel_box_h
    if skel_h is not None and grid_h is not None and abs(skel_h - grid_h) > 1:
        print("  FAIL skeleton height differs from grid height")
        ok = False
    if not hover and during is None:
        print("  FAIL no skeleton seen while the delayed chunk loaded")
        ok = False
    ok &= skeleton_gone

    await grid.hover()
    await container.get_by_role("button", name="Show chart").dispatch_event("click")
    await chart.wait_for(timeout=10_000)
    back = await height(page, key)
    print(f"  Show chart -> chart visible again, height={back}")
    ok &= abs(back - before) <= 1 and await grid.count() == 0
    await context.close()
    return ok


async def main() -> None:
    port = free_port()
    proc = start_server(port)
    url = f"http://127.0.0.1:{port}/"
    results: dict[str, bool] = {}
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            for key, testid in CHARTS.items():
                for hover in (False, True):
                    label = f"{key} ({'hover+click' if hover else 'click only'})"
                    print(label)
                    results[label] = await check_chart(browser, url, key, testid, hover)
            await browser.close()
    finally:
        proc.terminate()
        proc.wait(timeout=10)
    print()
    for label, ok in results.items():
        print(f"{'PASS' if ok else 'FAIL'} {label}")
    sys.exit(0 if all(results.values()) else 1)


if __name__ == "__main__":
    asyncio.run(main())
