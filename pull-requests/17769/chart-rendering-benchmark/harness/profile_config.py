"""CPU-profile one benchmark config (load phase) and print the top self-time functions.

Usage: uv run python work-tmp/chart-perf/profile_config.py <lib> <type> <n> <variant> [seconds]

Starts its own server, loads the config once in a fresh context with the
same instrumentation as the harness, records a V8 CPU profile from navigation
until the page settles (or ``seconds`` pass), and aggregates self time by
function and by script file.
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness

BUCKETS = (
    ("PlotlyChart.", "plotly.js"),
    ("EChartsChart.", "echarts/zrender"),
    ("styled-components.BAVNnJMq", "vega/vega-lite/vega-embed"),
    ("arrowFormatUtils.", "apache-arrow + Streamlit Arrow utils"),
    ("serialization.", "apache-arrow + Streamlit Arrow utils"),
    ("recordbatch.", "apache-arrow + Streamlit Arrow utils"),
    ("protobuf.", "protobuf decode"),
)


def bucket(file: str) -> str:
    if file == "(native)":
        return "(native)"
    for prefix, name in BUCKETS:
        if file.startswith(prefix):
            return name
    return "Streamlit app/React/other JS"


def aggregate(profile: dict) -> tuple[Counter, Counter, float]:
    nodes = {n["id"]: n for n in profile["nodes"]}
    self_us: Counter = Counter()
    deltas = profile["timeDeltas"]
    for sample, dt in zip(profile["samples"], deltas[1:] + [0]):
        self_us[sample] += dt
    by_fn: Counter = Counter()
    by_file: Counter = Counter()
    for node_id, us in self_us.items():
        cf = nodes[node_id]["callFrame"]
        name = cf["functionName"] or "(anonymous)"
        url = cf["url"].split("/")[-1] or cf["url"] or "(native)"
        by_fn[f"{name} [{url}:{cf['lineNumber']}]"] += us
        by_file[url] += us
    total = sum(self_us.values())
    return by_fn, by_file, total


async def main() -> None:
    lib, chart_type, n, variant = sys.argv[1:5]
    seconds = float(sys.argv[5]) if len(sys.argv) > 5 else 60
    server = harness.Server(Path(harness.HERE / "results" / "server-logs"))
    server.start()
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(args=harness.GPU_ARGS)
            # Warm the server-side caches and first-call costs.
            wctx = await browser.new_context()
            wpage = await wctx.new_page()
            await wpage.goto(f"{server.url}/?warm=1")
            await wpage.get_by_text("WARM_DONE").wait_for(timeout=180_000)
            await wctx.close()

            ctx = await browser.new_context(
                viewport=harness.VIEWPORT,
                device_scale_factor=harness.DPR,
                color_scheme="light",
            )
            await ctx.add_init_script(harness.INIT_JS)
            page = await ctx.new_page()
            crashed = asyncio.Event()
            page.on("crash", lambda _: crashed.set())
            cdp = await ctx.new_cdp_session(page)
            await cdp.send("Profiler.enable")
            await cdp.send("Profiler.setSamplingInterval", {"interval": 200})
            await cdp.send("Profiler.start")
            await page.goto(
                f"{server.url}/?lib={lib}&type={chart_type}&n={n}&variant={variant}&seed=0",
                wait_until="commit",
            )
            res = await harness.wait_settled(page, crashed, seconds)
            prof = (await cdp.send("Profiler.stop"))["profile"]
            d = await page.evaluate("() => window.__perf.dump()")
            lts = sorted(d["lt"], key=lambda x: -x[1])[:5]
            print(f"status={res.status} last={json.dumps(res.last)}")
            print(
                "top long tasks [start, duration]:",
                [[round(a), round(b)] for a, b in lts],
            )
            by_fn, by_file, total = aggregate(prof)
            print(f"profile total {total / 1000:.0f} ms")
            print("-- self time by library bucket (excluding idle) --")
            buckets: Counter = Counter()
            for f, us in by_file.items():
                buckets[bucket(f)] += us
            idle = sum(us for fn, us in by_fn.items() if fn.startswith("(idle)"))
            buckets["(native)"] -= idle
            for name, us in buckets.most_common():
                print(f"{us / 1000:8.0f} ms  {name}")
            summary_dir = harness.HERE / "results" / "profiles"
            summary_dir.mkdir(exist_ok=True)
            (summary_dir / f"{lib}-{chart_type}-{n}-{variant}.summary.json").write_text(
                json.dumps(
                    {
                        "config": [lib, chart_type, int(n), variant],
                        "status": res.status,
                        "t_settled": max(res.last["tPresent"], res.last["lastBusy"])
                        if res.last
                        else None,
                        "buckets_ms": {
                            k: round(v / 1000, 1) for k, v in buckets.items()
                        },
                        "top_functions_ms": [
                            [f, round(us / 1000, 1)]
                            for f, us in by_fn.most_common(15)
                            if not f.startswith("(idle)")
                        ],
                    },
                    indent=1,
                )
            )
            print("-- self time by file --")
            for f, us in by_file.most_common(12):
                print(f"{us / 1000:8.0f} ms  {f}")
            print("-- self time by function --")
            for f, us in by_fn.most_common(25):
                print(f"{us / 1000:8.0f} ms  {f}")
            out = harness.HERE / "results" / "profiles"
            out.mkdir(exist_ok=True)
            (out / f"{lib}-{chart_type}-{n}-{variant}.cpuprofile").write_text(
                json.dumps(prof)
            )
            await browser.close()
    finally:
        server.stop()


asyncio.run(main())
