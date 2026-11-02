"""Record a Chrome performance trace for one config and summarize main-thread time.

Usage: uv run python work-tmp/chart-perf/trace_config.py <lib> <type> <n> <variant> [seconds]

Prints the renderer main thread's time per top-level trace event name (self
time of the longest events) so non-script costs such as Paint, Layerize, or
hit testing become visible. The raw trace is saved under results/traces/ and
can be opened in Chrome DevTools' Performance panel.
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness

CATEGORIES = [
    "devtools.timeline",
    "disabled-by-default-devtools.timeline",
    "disabled-by-default-devtools.timeline.frame",
    "blink",
    "cc",
    "gpu",
    "v8.execute",
    "toplevel",
]


def summarize(trace: dict) -> None:
    events = trace["traceEvents"]
    threads = {}
    for e in events:
        if e.get("ph") == "M" and e.get("name") == "thread_name":
            threads[e["pid"], e["tid"]] = e["args"]["name"]
    main = [k for k, v in threads.items() if v == "CrRendererMain"]
    # Pick the renderer main thread with the most complete-event time.
    busy: Counter = Counter()
    for e in events:
        if (e.get("pid"), e.get("tid")) in main and e.get("ph") == "X":
            busy[e["pid"], e["tid"]] += e.get("dur", 0)
    if not busy:
        print("no main thread events")
        return
    tid = busy.most_common(1)[0][0]
    xs = sorted(
        (
            e
            for e in events
            if (e.get("pid"), e.get("tid")) == tid and e.get("ph") == "X"
        ),
        key=lambda e: (e["ts"], -e.get("dur", 0)),
    )
    # Self time per event name using a simple stack walk.
    self_time: Counter = Counter()
    stack: list[dict] = []
    child_time: dict[int, float] = defaultdict(float)
    for e in xs:
        end = e["ts"] + e.get("dur", 0)
        while stack and stack[-1]["ts"] + stack[-1].get("dur", 0) <= e["ts"]:
            top = stack.pop()
            self_time[top["name"]] += top.get("dur", 0) - child_time.pop(id(top), 0)
        if stack:
            child_time[id(stack[-1])] += e.get("dur", 0)
        stack.append(e)
        _ = end
    while stack:
        top = stack.pop()
        self_time[top["name"]] += top.get("dur", 0) - child_time.pop(id(top), 0)
    print("-- renderer main thread self time by event (ms) --")
    for name, us in self_time.most_common(20):
        print(f"{us / 1000:9.1f}  {name}")
    print("-- longest top-level events --")
    top_level = [
        e for e in xs if e["name"] in ("RunTask", "ThreadControllerImpl::RunTask")
    ]
    for e in sorted(top_level, key=lambda e: -e.get("dur", 0))[:6]:
        inner = [
            c
            for c in xs
            if c["ts"] >= e["ts"]
            and c["ts"] + c.get("dur", 0) <= e["ts"] + e["dur"]
            and c is not e
        ]
        names: Counter = Counter()
        for c in inner:
            names[c["name"]] += c.get("dur", 0)
        print(
            f"{e['dur'] / 1000:9.1f} ms task; biggest inner: "
            + ", ".join(f"{n}={us / 1000:.0f}" for n, us in names.most_common(6))
        )


async def main() -> None:
    lib, chart_type, n, variant = sys.argv[1:5]
    seconds = float(sys.argv[5]) if len(sys.argv) > 5 else 60
    server = harness.Server(Path(harness.HERE / "results" / "server-logs"))
    server.start()
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                args=harness.GPU_ARGS
            )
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
            await browser.start_tracing(page=page, categories=CATEGORIES)
            await page.goto(
                f"{server.url}/?lib={lib}&type={chart_type}&n={n}&variant={variant}&seed=0",
                wait_until="commit",
            )
            res = await harness.wait_settled(page, crashed, seconds)
            raw = await browser.stop_tracing()
            print(f"status={res.status} last={json.dumps(res.last)}")
            out = harness.HERE / "results" / "traces"
            out.mkdir(exist_ok=True)
            path = out / f"{lib}-{chart_type}-{n}-{variant}.json"
            path.write_bytes(raw)
            summarize(json.loads(raw))
            await browser.close()
    finally:
        server.stop()


asyncio.run(main())
