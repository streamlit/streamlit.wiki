"""Check whether renderer accessibility explains slow SVG chart loads.

Loads one config three ways: plain, with CDP ``Accessibility.enable`` (what an
assistive-technology client or DevTools turns on), and in a browser launched
with ``--disable-renderer-accessibility``. Prints settle time, long tasks, and
CDP task/script durations for each.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness


async def load_once(browser, server, cfg: str, enable_ax: bool) -> str:
    ctx = await browser.new_context(
        viewport=harness.VIEWPORT, device_scale_factor=harness.DPR, color_scheme="light"
    )
    await ctx.add_init_script(harness.INIT_JS)
    page = await ctx.new_page()
    cdp = await ctx.new_cdp_session(page)
    await cdp.send("Performance.enable")
    if enable_ax:
        await cdp.send("Accessibility.enable")
    crashed = asyncio.Event()
    await page.goto(f"{server.url}/?{cfg}&seed=0", wait_until="commit")
    res = await harness.wait_settled(page, crashed, 120)
    m = await harness.cdp_metrics(cdp)
    d = await page.evaluate("() => window.__perf.dump()")
    lt = sum(x[1] for x in d["lt"])
    loaf = sum(x[1] for x in d["loaf"])
    await ctx.close()
    s = res.last or {}
    return (
        f"status={res.status} present={s.get('tPresent', 0):.0f} lastBusy={s.get('lastBusy', 0):.0f} lt={lt:.0f} loaf={loaf:.0f} "
        f"task={m['TaskDuration'] * 1000:.0f} script={m['ScriptDuration'] * 1000:.0f}"
    )


async def main() -> None:
    lib, chart_type, n, variant = sys.argv[1:5]
    reps = int(sys.argv[5]) if len(sys.argv) > 5 else 2
    cfg = f"lib={lib}&type={chart_type}&n={n}&variant={variant}"
    server = harness.Server(Path(harness.HERE / "results" / "server-logs"))
    server.start()
    try:
        async with async_playwright() as pw:
            for label, extra_args, enable_ax in (
                ("plain", [], False),
                ("cdp-ax-enabled", [], True),
                ("disable-renderer-ax", ["--disable-renderer-accessibility"], False),
                (
                    "disable-renderer-ax+cdp-ax",
                    ["--disable-renderer-accessibility"],
                    True,
                ),
            ):
                browser = await pw.chromium.launch(
                    channel="chromium", args=[*harness.GPU_ARGS, *extra_args]
                )
                wctx = await browser.new_context()
                wpage = await wctx.new_page()
                await wpage.goto(f"{server.url}/?warm=1")
                await wpage.get_by_text("WARM_DONE").wait_for(timeout=180_000)
                await wctx.close()
                for i in range(reps):
                    print(
                        label,
                        i,
                        await load_once(browser, server, cfg, enable_ax),
                        flush=True,
                    )
                await browser.close()
    finally:
        server.stop()


asyncio.run(main())
