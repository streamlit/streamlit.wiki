# PR #17793 verification: Vega same-shape redraw and Altair data swap

Browser checks behind the claims in [#17793](https://github.com/streamlit/streamlit/pull/17793). Every check ran against a production frontend build (`make frontend-fast`) in headless Chromium. The timing and repro scripts come from the [chart rendering benchmark harness](https://issues.streamlit.app/agent_wiki_explorer?file=references/2026-10-30-chart-rendering-performance-harness.md). The extra scripts are below. Save them to `work-tmp/chart-perf/` next to the harness and run them from the repo root with `uv run python`.

## Results

| Check | Before | After |
|---|---|---|
| `stale_vega_repro_verify.py` (same-shape `st.vega_lite_chart` data) | chart pixels unchanged (stale) | chart redraws |
| `compare_update_paths.py`, Altair line 100k, SVG / canvas | 1.34 s / 1.23 s (rebuild) | 0.93 s / 0.93 s (swap) |
| Altair scatter / bar 100k, canvas | 1.05 s / 1.23 s (from the benchmark) | 0.66 s / 0.85 s |
| `update_pixel_identity.py`: updated chart vs. fresh load | | line and bar identical; dense 100k scatter differs in faint anti-aliased pixels, same as the existing `st.vega_lite_chart` swap |
| `rebuild_probe.py`: same-container rebuild vs. swap | | a rebuild replaces every Vega DOM node (including `svg.marks`); a swap keeps them, so tagging `svg.marks` tells the two apart |
| `zoom_probe.py`: zoomed `st.line_chart`, then new data | rebuilt, zoom reset | swapped, zoom kept |
| `native_spec_diff.py`: native chart specs for two data seeds | `st.line_chart` also differed in `view_<hash>_<i>` names | all four differ only in dataset names |

Timings are click → settled, median of 3 on a shared Apple M4.

The scatter difference: 873 of the 934 differing pixels are off by less than 10/255, and two fresh loads are pixel-identical. So it comes from Vega's incremental canvas redraw after `view.data()`, not from missing or extra points.

## Scripts

### `update_pixel_identity.py`

```python
"""Check that an Update rerun swaps data into the view and draws what a fresh load draws.

For each config: load seed=0, tag the chart's marks element, click Update, and
screenshot. Then load seed=1 in a fresh page and screenshot. The update is a
swap if the tagged element is still in the page, and correct if both
screenshots match.

Usage: uv run python work-tmp/chart-perf/update_pixel_identity.py <lib> <n> <type:variant>...
"""

from __future__ import annotations

import asyncio
import hashlib
import sys
from pathlib import Path

from playwright.async_api import Page, async_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness

OUT = harness.HERE / "results" / "pixel-identity"
MARKS = "svg.marks, canvas.marks"


async def screenshot_chart(page: Page, lib: str, path: Path) -> bytes:
    chart = page.locator(f'[data-testid="{harness.TESTIDS[lib]}"]').first
    return await chart.screenshot(path=str(path), animations="disabled")


async def main() -> None:
    lib, n = sys.argv[1], sys.argv[2]
    configs = [arg.split(":") for arg in sys.argv[3:]]
    OUT.mkdir(parents=True, exist_ok=True)
    server = harness.Server(Path(harness.HERE / "results" / "server-logs"))
    server.start()
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(args=harness.GPU_ARGS)
            for chart_type, variant in configs:
                url = (
                    f"{server.url}/?lib={lib}&type={chart_type}&n={n}&variant={variant}"
                )
                stem = f"{chart_type}-{variant}-{n}"

                ctx = await browser.new_context(
                    viewport=harness.VIEWPORT, device_scale_factor=1
                )
                page = await ctx.new_page()
                await page.goto(f"{url}&seed=0")
                await page.get_by_text("PERF_MARKER seed=0").wait_for(timeout=120_000)
                await asyncio.sleep(4)
                marks = await page.locator(MARKS).first.element_handle()
                assert marks is not None
                await page.click('[data-testid="stButton"] button')
                await page.get_by_text("PERF_MARKER seed=1").wait_for(timeout=120_000)
                await asyncio.sleep(6)
                swapped = await marks.evaluate("el => el.isConnected")
                updated = await screenshot_chart(page, lib, OUT / f"{stem}-updated.png")
                await ctx.close()

                ctx = await browser.new_context(
                    viewport=harness.VIEWPORT, device_scale_factor=1
                )
                page = await ctx.new_page()
                await page.goto(f"{url}&seed=1")
                await page.get_by_text("PERF_MARKER seed=1").wait_for(timeout=120_000)
                await asyncio.sleep(4)
                fresh = await screenshot_chart(page, lib, OUT / f"{stem}-fresh.png")
                await ctx.close()

                same = hashlib.sha1(updated).digest() == hashlib.sha1(fresh).digest()
                print(
                    f"{stem}: update {'swapped data into the view' if swapped else 'rebuilt the view'}; "
                    f"pixels {'IDENTICAL' if same else 'DIFFERENT'} to a fresh load",
                    flush=True,
                )
            await browser.close()
    finally:
        server.stop()


asyncio.run(main())
```

### `rebuild_probe_app.py`

```python
"""Probe: which DOM nodes survive a Vega rebuild vs. a data swap in the same container."""

import altair as alt
import pandas as pd

import streamlit as st

st.session_state.setdefault("n", 0)
st.session_state.setdefault("mark", "bar")
if st.button("New data"):
    st.session_state.n += 1
if st.button("New spec"):
    st.session_state.mark = "point" if st.session_state.mark == "bar" else "bar"

n = st.session_state.n
df = pd.DataFrame({"c": list("ABCDE"), "v": [10 + n, 25 + n, 15 + n, 30 + n, 20 + n]})
base = alt.Chart(df).encode(x="c:N", y="v:Q")
chart = base.mark_bar() if st.session_state.mark == "bar" else base.mark_point()
st.altair_chart(chart, key="probe", width="content")
st.text(f"state n={n} mark={st.session_state.mark}")
```

### `rebuild_probe.py`

```python
"""Tag Vega DOM nodes, trigger a data swap and then a rebuild, and report which tags survive."""

from __future__ import annotations

import asyncio
import os
import signal
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

from playwright.async_api import Page, async_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NODES = {
    "svg.marks": "svg.marks",
    "root group": "svg.marks > g",
    "mark group": "g.role-mark",
    "axis group": "g.role-axis",
}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def tag(page: Page) -> None:
    for name, selector in NODES.items():
        await page.locator(
            f'[data-testid="stVegaLiteChart"] {selector}'
        ).first.evaluate("(el, name) => el.setAttribute('data-probe', name)", name)


async def surviving(page: Page) -> list[str]:
    return await page.locator("[data-probe]").evaluate_all(
        "els => els.map(el => el.getAttribute('data-probe'))"
    )


async def click_and_wait(page: Page, label: str, expected: str) -> None:
    await page.get_by_role("button", name=label).click()
    await page.get_by_text(expected).wait_for(timeout=30_000)
    await asyncio.sleep(2)


async def main() -> None:
    port = free_port()
    proc = subprocess.Popen(
        [
            "uv",
            "run",
            "streamlit",
            "run",
            str(HERE / "rebuild_probe_app.py"),
            "--server.headless=true",
            f"--server.port={port}",
            "--global.developmentMode=false",
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    try:
        for _ in range(120):
            try:
                with urllib.request.urlopen(
                    f"http://localhost:{port}/_stcore/health", timeout=1
                ):
                    break
            except OSError:
                time.sleep(0.5)
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            page = await browser.new_page()
            await page.goto(f"http://localhost:{port}")
            await page.get_by_text("state n=0 mark=bar").wait_for()
            await asyncio.sleep(2)

            await tag(page)
            await click_and_wait(page, "New data", "state n=1 mark=bar")
            print("after data swap, surviving tags:", await surviving(page))

            await tag(page)
            await click_and_wait(page, "New spec", "state n=1 mark=point")
            print("after spec change (rebuild), surviving tags:", await surviving(page))
            await browser.close()
    finally:
        os.killpg(proc.pid, signal.SIGTERM)


asyncio.run(main())
```

### `zoom_probe_app.py`

```python
"""Probe: does a zoomed st.line_chart keep its zoom when only its data changes?"""

import numpy as np
import pandas as pd

import streamlit as st

st.session_state.setdefault("seed", 0)
if st.button("New data"):
    st.session_state.seed += 1

rng = np.random.default_rng(st.session_state.seed)
st.line_chart(pd.DataFrame({"x": np.arange(100), "y": rng.random(100)}), x="x", y="y")
st.text(f"seed={st.session_state.seed}")
```

### `zoom_probe.py`

```python
"""Zoom an st.line_chart, change its data, and compare the x-axis tick labels."""

from __future__ import annotations

import asyncio
import os
import signal
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

from playwright.async_api import Page, async_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def x_ticks(page: Page) -> list[str]:
    return await page.locator(
        '[data-testid="stVegaLiteChart"] g.role-axis[aria-label^="X-axis"] g.role-axis-label text'
    ).evaluate_all("els => els.map(el => el.textContent)")


async def main() -> None:
    port = free_port()
    proc = subprocess.Popen(
        [
            "uv",
            "run",
            "streamlit",
            "run",
            str(HERE / "zoom_probe_app.py"),
            "--server.headless=true",
            f"--server.port={port}",
            "--global.developmentMode=false",
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    try:
        for _ in range(120):
            try:
                with urllib.request.urlopen(
                    f"http://localhost:{port}/_stcore/health", timeout=1
                ):
                    break
            except OSError:
                time.sleep(0.5)
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            page = await browser.new_page(viewport={"width": 1000, "height": 800})
            await page.goto(f"http://localhost:{port}")
            await page.get_by_text("seed=0").wait_for()
            await asyncio.sleep(2)
            print("initial x ticks:", await x_ticks(page))

            box = await page.locator('[data-testid="stVegaLiteChart"]').bounding_box()
            assert box is not None
            await page.mouse.move(
                box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            )
            for _ in range(5):
                await page.mouse.wheel(0, -200)
                await asyncio.sleep(0.2)
            await asyncio.sleep(1)
            zoomed = await x_ticks(page)
            print("zoomed x ticks: ", zoomed)

            await page.locator("svg.marks").first.evaluate(
                "el => el.setAttribute('data-probe', '')"
            )
            await page.get_by_role("button", name="New data").click()
            await page.get_by_text("seed=1").wait_for()
            await asyncio.sleep(2)
            after = await x_ticks(page)
            print("after new data: ", after)
            print("zoom kept" if after == zoomed else "zoom reset")
            kept_view = await page.locator("svg.marks[data-probe]").count()
            print("view kept (swap)" if kept_view else "view rebuilt")
            await browser.close()
    finally:
        os.killpg(proc.pid, signal.SIGTERM)


asyncio.run(main())
```

### `native_spec_diff.py`

```python
"""Diff the Vega-Lite specs that native charts send for two different data seeds."""

from __future__ import annotations

import difflib
import json

from streamlit.testing.v1 import AppTest

APP = """
import numpy as np
import pandas as pd
import streamlit as st

seed = st.session_state.get("seed", 0)
rng = np.random.default_rng(seed)
df = pd.DataFrame({"x": np.arange(100), "y": rng.random(100), "z": rng.random(100)})
getattr(st, st.session_state.get("command", "line_chart"))(df, x="x")
"""


def spec_for(command: str, seed: int) -> tuple[str, list[str]]:
    at = AppTest.from_string(APP)
    at.session_state["seed"] = seed
    at.session_state["command"] = command
    at.run()
    proto = at.get("vega_lite_chart")[0].proto
    names = [d.name for d in proto.datasets]
    spec = proto.spec
    for i, name in enumerate(names):
        spec = spec.replace(name, f"__st_dataset_{i}")
    return json.dumps(json.loads(spec), indent=1, sort_keys=True), names


for command in ("line_chart", "area_chart", "bar_chart", "scatter_chart"):
    a, names_a = spec_for(command, 0)
    b, names_b = spec_for(command, 1)
    diff = [
        line
        for line in difflib.unified_diff(
            a.splitlines(), b.splitlines(), lineterm="", n=2
        )
        if not line.startswith(("---", "+++"))
    ]
    print(
        f"== {command}: {len(names_a)} dataset(s); spec differs beyond names: {bool(diff)}"
    )
    print("\n".join(diff[:40]))
```
