"""Browser benchmark harness for st.plotly_chart, st.echarts_chart, st.altair_chart.

Starts a Streamlit server (production frontend build from lib/streamlit/static),
opens each configuration of ``perf_app.py`` in a fresh Playwright context, and
records frontend timings with ``instrument.js`` plus CDP metrics. Every load is
appended as one JSON line to the output file, including timeouts, crashes,
and Streamlit errors.

Run from the worktree root::

    uv run python work-tmp/chart-perf/harness.py --reps 3 --out work-tmp/chart-perf/results/raw.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import psutil
from playwright.async_api import (
    Browser,
    BrowserContext,
    CDPSession,
    Page,
    async_playwright,
)
from playwright.async_api import Error as PlaywrightError

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
APP = HERE / "perf_app.py"
INIT_JS = (HERE / "instrument.js").read_text()

VIEWPORT = {"width": 1400, "height": 900}
DPR = 2
GPU_ARGS = [
    "--use-angle=metal",
    "--no-proxy-server",
    # macOS assistive-technology clients can switch renderer accessibility on
    # at any time, which makes DOM-heavy (SVG) charts 10x+ slower to render.
    # Keep it off for stable numbers; --ax measures that cost explicitly.
    "--disable-renderer-accessibility",
    "--ignore-gpu-blocklist",
    "--disable-renderer-backgrounding",
    "--disable-background-timer-throttling",
    "--disable-backgrounding-occluded-windows",
]
TESTIDS = {
    "plotly": "stPlotlyChart",
    "echarts": "stEChartsChart",
    "altair": "stVegaLiteChart",
}
SIZES = {
    "line": [1_000, 10_000, 100_000, 500_000, 1_000_000, 2_000_000],
    "scatter": [1_000, 10_000, 100_000, 500_000, 1_000_000, 2_000_000],
    "bar": [1_000, 10_000, 100_000, 500_000, 1_000_000],
}
WEBGL_JS = """() => {
  const c = document.createElement('canvas');
  const gl = c.getContext('webgl2') || c.getContext('webgl');
  if (!gl) return 'no webgl';
  const ext = gl.getExtension('WEBGL_debug_renderer_info');
  return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
}"""
MARKER_RE = re.compile(r"seed=(\d+) backend_ms=([\d.]+)(?: error=(\S+))?")
CDP_METRICS = (
    "TaskDuration",
    "ScriptDuration",
    "LayoutDuration",
    "RecalcStyleDuration",
    "JSHeapUsedSize",
    "JSHeapTotalSize",
    "Nodes",
    "LayoutCount",
)


def variants_for(lib: str, chart_type: str, n: int) -> list[str]:
    if lib == "plotly":
        if chart_type == "bar":
            return ["default"]
        # px "auto" is SVG up to 1,000 rows and WebGL above, so the forced
        # variant is whichever mode "auto" did not pick.
        return ["default", "webgl" if n <= 1_000 else "svg"]
    if lib == "echarts":
        return (
            ["default", "tuned", "nosym"]
            if chart_type == "line"
            else ["default", "tuned"]
        )
    return ["default", "canvas", "noaria", "canvas_noaria", "vldata", "vldata_canvas", "vldata_shape", "vldata_shape_canvas"]


def build_configs(
    types: list[str],
    libs: list[str],
    sizes: list[int] | None,
    variants: list[str] | None,
) -> list[dict]:
    configs = []
    for chart_type in types:
        for n in SIZES[chart_type]:
            if sizes and n not in sizes:
                continue
            for lib in libs:
                for variant in variants_for(lib, chart_type, n):
                    if variants and variant not in variants:
                        continue
                    configs.append(
                        {"type": chart_type, "lib": lib, "variant": variant, "n": n}
                    )
    return configs


def config_key(cfg: dict) -> tuple:
    return (cfg["type"], cfg["lib"], cfg["variant"])


AX_READ_JS = """() => Array.from(document.querySelectorAll('input[type=checkbox]'))
  .filter(c => c.checked).map(c => c.id || c.name).join(',') || 'off'"""


async def ax_mode(browser: Browser) -> str:
    """Chrome's global accessibility mode flags, read from chrome://accessibility."""
    ctx = await browser.new_context()
    try:
        page = await ctx.new_page()
        await page.goto("chrome://accessibility")
        await page.wait_for_selector("input[type=checkbox]", timeout=5000)
        return await page.evaluate(AX_READ_JS)
    except (TimeoutError, PlaywrightError) as e:
        return f"unreadable: {str(e)[:80]}"
    finally:
        await ctx.close()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@dataclass
class Server:
    log_dir: Path
    proc: subprocess.Popen | None = None
    port: int = 0
    starts: int = 0
    log_path: Path | None = None

    @property
    def url(self) -> str:
        return f"http://localhost:{self.port}"

    def start(self) -> None:
        self.port = free_port()
        self.starts += 1
        self.log_path = self.log_dir / f"server-{self.starts}-{self.port}.log"
        log = self.log_path.open("w")
        cmd = [
            "uv",
            "run",
            "streamlit",
            "run",
            str(APP),
            "--server.headless=true",
            f"--server.port={self.port}",
            "--global.developmentMode=false",
            "--server.maxMessageSize=1000",
            "--browser.gatherUsageStats=false",
            "--server.fileWatcherType=none",
            "--server.runOnSave=false",
        ]
        self.proc = subprocess.Popen(
            cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, start_new_session=True
        )
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(
                    f"server exited: {self.log_path.read_text()[-2000:]}"
                )
            try:
                with urllib.request.urlopen(
                    f"{self.url}/_stcore/health", timeout=2
                ) as r:
                    if r.read().decode().strip() == "ok":
                        break
            except OSError:
                pass
            time.sleep(0.5)
        else:
            raise RuntimeError("server did not become healthy")
        log_text = self.log_path.read_text()
        if f":{self.port}" not in log_text:
            raise RuntimeError(
                f"server log does not mention port {self.port}: {log_text[-1000:]}"
            )
        # The frontend must be the production build, not a dev server.
        with urllib.request.urlopen(self.url, timeout=5) as r:
            html = r.read().decode()
        if "/static/js/index." not in html:
            raise RuntimeError("index.html does not reference the production bundle")

    def rss_mb(self) -> float:
        if not self.proc:
            return 0.0
        try:
            parent = psutil.Process(self.proc.pid)
            procs = [parent, *parent.children(recursive=True)]
            return sum(p.memory_info().rss for p in procs) / 1e6
        except psutil.Error:
            return 0.0

    def stop(self) -> None:
        if not self.proc:
            return
        try:
            os.killpg(self.proc.pid, signal.SIGTERM)
            self.proc.wait(timeout=15)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        self.proc = None


async def cdp_metrics(cdp: CDPSession) -> dict[str, float]:
    res = await cdp.send("Performance.getMetrics")
    return {m["name"]: m["value"] for m in res["metrics"] if m["name"] in CDP_METRICS}


async def proc_info(bcdp: CDPSession) -> list[dict]:
    try:
        res = await bcdp.send("SystemInfo.getProcessInfo")
        return res["processInfo"]
    except PlaywrightError:
        return []


def proc_deltas(before: list[dict], after: list[dict]) -> dict[str, Any]:
    prev = {p["id"]: p["cpuTime"] for p in before}
    renderers = [
        (p["cpuTime"] - prev.get(p["id"], 0.0), p["id"])
        for p in after
        if p["type"] == "renderer"
    ]
    gpu = [
        (p["cpuTime"] - prev.get(p["id"], 0.0), p["id"])
        for p in after
        if p["type"].lower() == "gpu"
    ]
    out: dict[str, Any] = {}
    if renderers:
        cpu, pid = max(renderers)
        out["renderer_cpu_ms"] = cpu * 1000
        out["renderer_pid"] = pid
        try:
            out["renderer_rss_mb"] = psutil.Process(pid).memory_info().rss / 1e6
        except psutil.Error:
            pass
    if gpu:
        out["gpu_cpu_ms"] = max(gpu)[0] * 1000
    return out


@dataclass
class WaitResult:
    status: str
    last: dict | None = None
    detail: str | None = None


async def wait_settled(
    page: Page, crashed: asyncio.Event, timeout_s: float, quiet_ms: float = 1000
) -> WaitResult:
    deadline = time.monotonic() + timeout_s
    last = None
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return WaitResult("timeout", last)
        if crashed.is_set():
            return WaitResult("crash", last)
        try:
            s = await asyncio.wait_for(
                page.evaluate("() => window.__perf && window.__perf.status()"),
                timeout=remaining,
            )
        except TimeoutError:
            return WaitResult("timeout", last, "evaluate blocked")
        except PlaywrightError as e:
            if crashed.is_set() or "crash" in str(e).lower():
                return WaitResult("crash", last, str(e)[:200])
            return WaitResult("pwerror", last, str(e)[:300])
        if s:
            last = s
            if s["error"]:
                return WaitResult("error", s, s["error"])
            if (
                s["present"]
                and s["tPresent"] > 0
                and s["now"] - max(s["lastActivity"], s["tPresent"]) >= quiet_ms
            ):
                return WaitResult("ok", s)
        await asyncio.sleep(0.1)


def phase_stats(d: dict, start: float, end: float, prefix: str) -> dict[str, Any]:
    lts = [(s, dur) for s, dur in d["lt"] if start <= s <= end]
    loafs = [(s, dur, b) for s, dur, b in d["loaf"] if start <= s <= end]
    msgs = [(t, n) for t, n in d["msgs"] if start <= t <= end]
    gaps = [(t, g) for t, g in d["gaps"] if start <= t <= end]
    out: dict[str, Any] = {
        f"{prefix}lt_total_ms": sum(dur for _, dur in lts),
        f"{prefix}lt_max_ms": max((dur for _, dur in lts), default=0.0),
        f"{prefix}lt_count": len(lts),
        f"{prefix}tbt_ms": sum(max(0.0, dur - 50) for _, dur in lts),
        f"{prefix}loaf_blocking_ms": sum(b for _, _, b in loafs),
        f"{prefix}loaf_total_ms": sum(dur for _, dur, _ in loafs),
        f"{prefix}gap_count": len(gaps),
        f"{prefix}gap_max_ms": max((g for _, g in gaps), default=0.0),
        f"{prefix}msg_count": len(msgs),
        f"{prefix}msg_bytes": sum(n for _, n in msgs),
        f"{prefix}last_lt_end": max((s + dur for s, dur in lts), default=None),
    }
    # Main-thread busy: union of long-task and long-animation-frame intervals.
    # LoAF also covers long rendering steps the longtask API does not report.
    intervals = sorted(
        [(s, s + dur) for s, dur in lts] + [(s, s + dur) for s, dur, _ in loafs]
    )
    merged: list[list[float]] = []
    for a, b in intervals:
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    out[f"{prefix}busy_ms"] = sum(b - a for a, b in merged)
    out[f"{prefix}busy_max_ms"] = max((b - a for a, b in merged), default=0.0)
    out[f"{prefix}lt_raw"] = [[round(s, 1), round(dur, 1)] for s, dur in lts]
    out[f"{prefix}loaf_raw"] = [
        [round(s, 1), round(dur, 1), round(b, 1)] for s, dur, b in loafs
    ]
    if msgs:
        t_big, n_big = max(msgs, key=lambda m: m[1])
        out[f"{prefix}chart_msg_bytes"] = n_big
        out[f"{prefix}chart_msg_t"] = t_big
    return out


def parse_marker(marker: str | None) -> dict[str, Any]:
    if not marker:
        return {}
    m = MARKER_RE.search(marker)
    if not m:
        return {}
    return {
        "seed": int(m.group(1)),
        "backend_ms": float(m.group(2)),
        "backend_error": m.group(3),
    }


async def hover_sweep(page: Page, lib: str, crashed: asyncio.Event) -> dict[str, Any]:
    """Sweep the pointer across the middle half of the chart in 20 moves.

    Each ``mouse.move`` resolves once the renderer acked the input event, so
    the wall time per move is the pointer-move latency. The sweep has a 20 s
    budget; a page that cannot settle within 30 s afterwards skips the update.
    """
    box = await page.locator(f'[data-testid="{TESTIDS[lib]}"]').first.bounding_box()
    if not box:
        return {"hover_status": "nobox"}
    cy = box["y"] + box["height"] / 2
    x0 = box["x"] + box["width"] * 0.25
    span = box["width"] * 0.5
    await asyncio.wait_for(page.mouse.move(x0, cy), timeout=30)
    await asyncio.sleep(0.3)
    t0 = await page.evaluate("() => performance.now()")
    w0 = time.perf_counter()
    steps = 20
    done = 0
    status = "ok"
    try:
        async with asyncio.timeout(20):
            for i in range(1, steps + 1):
                await page.mouse.move(x0 + span * i / steps, cy)
                done = i
    except TimeoutError:
        status = "timeout"
    wall_ms = (time.perf_counter() - w0) * 1000
    res = await wait_settled(page, crashed, 30, quiet_ms=500)
    if res.status != "ok":
        return {
            "hover_status": f"{status}/settle-{res.status}",
            "hover_moves": done,
            "hover_unsettled": True,
        }
    d = await page.evaluate("() => window.__perf.dump()")
    t1 = res.last["now"] if res.last else t0
    stats = phase_stats(d, t0, t1, "hover_")
    return {
        "hover_status": status,
        "hover_moves": done,
        "hover_ms_per_move": wall_ms / max(done, 1),
        "hover_lt_total_ms": stats["hover_lt_total_ms"],
        "hover_lt_max_ms": stats["hover_lt_max_ms"],
        "hover_gap_max_ms": stats["hover_gap_max_ms"],
        "hover_settle_ms": max(res.last["lastBusy"], t0) - t0 if res.last else None,
    }


async def measure(
    browser: Browser,
    bcdp: CDPSession,
    server: Server,
    cfg: dict,
    args: argparse.Namespace,
) -> dict:
    rec: dict[str, Any] = dict(cfg)
    rec["ts"] = time.time()
    rec["loadavg"] = os.getloadavg()
    rec["server_rss_mb_before"] = server.rss_mb()
    ctx: BrowserContext = await browser.new_context(
        viewport=VIEWPORT, device_scale_factor=DPR, color_scheme="light"
    )
    try:
        await ctx.add_init_script(INIT_JS)
        page = await ctx.new_page()
        crashed = asyncio.Event()
        page.on("crash", lambda _: crashed.set())
        console_errors: list[str] = []
        rec["console_errors"] = console_errors
        page.on(
            "console",
            lambda m: console_errors.append(f"{m.type}: {m.text[:200]}")
            if m.type in ("error", "warning") and len(console_errors) < 8
            else None,
        )
        page.on(
            "pageerror",
            lambda e: console_errors.append(f"pageerror: {str(e)[:200]}") if len(console_errors) < 8 else None,
        )
        cdp = await ctx.new_cdp_session(page)
        await cdp.send("Performance.enable")
        if args.ax:
            await cdp.send("Accessibility.enable")
        m0 = await cdp_metrics(cdp)
        p0 = await proc_info(bcdp)
        query = f"lib={cfg['lib']}&type={cfg['type']}&n={cfg['n']}&variant={cfg['variant']}&seed=0"
        if args.nohooks:
            query += "&nohooks=1"
        if args.noraf:
            query += "&noraf=1"
        await page.goto(f"{server.url}/?{query}", wait_until="commit", timeout=60_000)
        res = await wait_settled(page, crashed, args.timeout)
        rec["status"] = res.status
        rec["status_detail"] = res.detail
        if res.status != "ok":
            if res.last:
                rec["last_status"] = res.last
            if res.status in ("error", "timeout"):
                try:
                    d = await asyncio.wait_for(
                        page.evaluate("() => window.__perf.dump()"), timeout=10
                    )
                    rec.update(phase_stats(d, 0, d["lastFrame"] or 1e12, "load_"))
                    rec.update(parse_marker(d["marker"]))
                    rec["error_text"] = d["error"]
                except (TimeoutError, PlaywrightError):
                    pass
            # Is WebGL still available in this browser? (GPU-process trouble
            # disables it for the rest of the browser's life.)
            try:
                probe_ctx = await browser.new_context()
                probe = await probe_ctx.new_page()
                rec["webgl_probe_after"] = await asyncio.wait_for(probe.evaluate(WEBGL_JS), timeout=10)
                await probe_ctx.close()
            except (TimeoutError, PlaywrightError) as e:
                rec["webgl_probe_after"] = f"probe failed: {str(e)[:100]}"
            return rec

        s = res.last
        assert s is not None
        d = await page.evaluate("() => window.__perf.dump()")
        m1 = await cdp_metrics(cdp)
        p1 = await proc_info(bcdp)
        await cdp.send("HeapProfiler.collectGarbage")
        m1gc = await cdp_metrics(cdp)
        # Settled: content present and no long task afterwards (main thread).
        # Final: additionally no draw calls or long frame gaps (visually done).
        t_settled = max(s["tPresent"], s["lastBusy"])
        t_final = max(s["tPresent"], s["lastActivity"])
        rec.update(parse_marker(d["marker"]))
        rec.update(phase_stats(d, 0, t_final, "load_"))
        rec.update(
            {
                "t_ws_created": d["wsCreated"],
                "t_ws_open": d["wsOpen"],
                "t_present_detected": d["presentDetected"],
                "t_present": s["tPresent"],
                "t_marker": d["tMarker"],
                "t_last_draw": d["lastDraw"] or None,
                "t_first_draw": d["firstDraw"] or None,
                "t_settled": t_settled,
                "t_final": t_final,
                "draws2d": d["draws2d"],
                "drawsGl": d["drawsGl"],
                "fps": (d["frames"] - 1) * 1000 / (d["lastFrame"] - d["firstFrame"])
                if d["lastFrame"] > d["firstFrame"]
                else None,
                "resources": d["resources"],
                "t_dcl": d["domContentLoaded"],
                "cdp_load": {k: m1.get(k, 0) - m0.get(k, 0) for k in CDP_METRICS},
                "heap_used_mb": m1gc.get("JSHeapUsedSize", 0) / 1e6,
                "heap_used_mb_pre_gc": m1.get("JSHeapUsedSize", 0) / 1e6,
                "dom_nodes": m1gc.get("Nodes"),
            }
        )
        rec.update({f"load_{k}": v for k, v in proc_deltas(p0, p1).items()})

        if args.hover and cfg["lib"] in TESTIDS:
            try:
                rec.update(await hover_sweep(page, cfg["lib"], crashed))
            except (TimeoutError, PlaywrightError) as e:
                rec["hover_status"] = f"error: {str(e)[:150]}"
            if rec.get("hover_unsettled"):
                rec["update_status"] = "skipped-hover-unsettled"
                return rec

        # Update path: bump the seed, same size.
        m2a = await cdp_metrics(cdp)
        p2a = await proc_info(bcdp)
        new_seed = (rec.get("seed") or 0) + 1
        await page.evaluate(f"() => window.__perf.armUpdate({new_seed})")
        try:
            await page.click('[data-testid="stButton"] button', timeout=30_000)
        except PlaywrightError as e:
            rec["update_status"] = f"click-failed: {str(e)[:150]}"
            return rec
        ures = await wait_settled(page, crashed, args.timeout)
        rec["update_status"] = ures.status
        rec["update_status_detail"] = ures.detail
        if ures.status != "ok":
            return rec
        us = ures.last
        assert us is not None
        d2 = await page.evaluate("() => window.__perf.dump()")
        m2 = await cdp_metrics(cdp)
        p2 = await proc_info(bcdp)
        await cdp.send("HeapProfiler.collectGarbage")
        m2gc = await cdp_metrics(cdp)
        clicks = [c for c in d2["clicks"] if c >= d2["phaseStart"]]
        t_click = clicks[0] if clicks else d2["phaseStart"]
        u_settled = max(us["tPresent"], us["lastBusy"])
        u_final = max(us["tPresent"], us["lastActivity"])
        ustats = phase_stats(d2, t_click, u_final, "upd_")
        if "upd_chart_msg_t" in ustats:
            ustats["upd_chart_msg_t"] -= t_click
        ustats["upd_last_lt_end"] = (
            ustats["upd_last_lt_end"] - t_click if ustats["upd_last_lt_end"] else None
        )
        rec.update(ustats)
        um = parse_marker(d2["marker"])
        rec.update(
            {
                "upd_backend_ms": um.get("backend_ms"),
                "upd_present_ms": us["tPresent"] - t_click,
                "upd_settled_ms": u_settled - t_click,
                "upd_final_ms": u_final - t_click,
                "upd_last_draw_ms": (d2["lastDraw"] - t_click)
                if d2["lastDraw"] > t_click
                else None,
                "cdp_update": {k: m2.get(k, 0) - m2a.get(k, 0) for k in CDP_METRICS},
                "upd_heap_used_mb": m2gc.get("JSHeapUsedSize", 0) / 1e6,
                "upd_dom_nodes": m2gc.get("Nodes"),
            }
        )
        rec.update({f"upd_{k}": v for k, v in proc_deltas(p2a, p2).items()})
        return rec
    finally:
        try:
            await asyncio.wait_for(ctx.close(), timeout=30)
        except (TimeoutError, PlaywrightError):
            rec["ctx_close_failed"] = True


@dataclass
class Runner:
    args: argparse.Namespace
    server: Server
    out: Path
    pw: Any = None
    browser: Browser | None = None
    bcdp: CDPSession | None = None
    webgl: str = ""
    loads_since_restart: int = 0
    meta: dict = field(default_factory=dict)

    async def start_browser(self) -> None:
        launch: dict[str, Any] = {"headless": not self.args.headed, "args": GPU_ARGS}
        if self.args.channel:
            launch["channel"] = self.args.channel
        self.browser = await self.pw.chromium.launch(**launch)
        self.bcdp = await self.browser.new_browser_cdp_session()
        page = await self.browser.new_page()
        self.webgl = await page.evaluate(WEBGL_JS)
        await page.close()
        print(f"[browser] {self.browser.version} webgl={self.webgl}", flush=True)

    async def webgl_available(self) -> bool:
        assert self.browser is not None
        try:
            ctx = await self.browser.new_context()
            page = await ctx.new_page()
            renderer = await asyncio.wait_for(page.evaluate(WEBGL_JS), timeout=10)
            await ctx.close()
        except (TimeoutError, PlaywrightError):
            return False
        return "Metal" in renderer

    async def stop_browser(self) -> None:
        if self.browser:
            try:
                await asyncio.wait_for(self.browser.close(), timeout=30)
            except (TimeoutError, PlaywrightError):
                pass
        self.browser = None

    async def warm(self) -> None:
        assert self.browser is not None
        ctx = await self.browser.new_context(viewport=VIEWPORT)
        page = await ctx.new_page()
        await page.goto(f"{self.server.url}/?warm=1")
        await page.get_by_text("WARM_DONE").wait_for(timeout=180_000)
        txt = await page.get_by_text("WARM_DONE").text_content()
        await asyncio.sleep(1)
        await ctx.close()
        print(f"[warm] {txt}", flush=True)

    async def restart(self) -> None:
        await self.stop_browser()
        self.server.stop()
        self.server.start()
        print(
            f"[server] started on {self.server.url} log={self.server.log_path}",
            flush=True,
        )
        await self.start_browser()
        await self.warm()
        self.loads_since_restart = 0

    async def wait_for_quiet(self) -> float:
        """Wait (bounded) until the 1-minute load average is below the gate."""
        start = time.monotonic()
        while (
            os.getloadavg()[0] >= self.args.load_gate
            and time.monotonic() - start < self.args.load_gate_max_s
        ):
            await asyncio.sleep(10)
        return time.monotonic() - start

    async def run(self, cfg: dict, rep: int) -> dict:
        waited = await self.wait_for_quiet()
        if (
            self.loads_since_restart >= self.args.restart_every
            or self.server.rss_mb() > self.args.max_server_rss_mb
        ):
            await self.restart()
        assert self.browser is not None
        assert self.bcdp is not None
        # A heavy earlier page can leave the GPU process without WebGL for the
        # rest of the browser's life; restart instead of measuring a blank chart.
        if not await self.webgl_available():
            print("[webgl] unavailable before run, restarting", flush=True)
            await self.restart()
        # chrome://accessibility only exists in full Chromium, not the shell.
        ax_before = await ax_mode(self.browser) if self.args.channel else "n/a"
        t0 = time.monotonic()
        try:
            rec = await measure(self.browser, self.bcdp, self.server, cfg, self.args)
        except Exception as e:
            rec = dict(
                cfg,
                status="harness_error",
                status_detail=f"{type(e).__name__}: {str(e)[:300]}",
            )
        rec["rep"] = rep
        rec["load_gate_wait_s"] = waited
        rec["ax_before"] = ax_before
        rec["ax_after"] = (
            await ax_mode(self.browser) if self.browser and self.args.channel else "n/a"
        )
        rec["wall_s"] = time.monotonic() - t0
        rec["webgl"] = self.webgl
        rec["browser_version"] = self.browser.version if self.browser else None
        rec["server_start"] = self.server.starts
        rec["server_rss_mb_after"] = self.server.rss_mb()
        self.loads_since_restart += 1
        with self.out.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        print(summary_line(rec), flush=True)
        if (
            rec["status"] != "ok"
            or rec.get("update_status") not in (None, "ok")
            or rec.get("ctx_close_failed")
        ):
            await self.restart()
        return rec


def summary_line(r: dict) -> str:
    def f(v: Any) -> str:
        return f"{v:.0f}" if isinstance(v, (int, float)) else str(v)

    return (
        f"[{r.get('rep')}] {r['type']:<7} {r['lib']:<7} {r['variant']:<7} n={r['n']:<8} {r['status']:<8} "
        f"backend={f(r.get('backend_ms'))} msg={f((r.get('load_chart_msg_bytes') or 0) / 1e3)}KB "
        f"present={f(r.get('t_present'))} settled={f(r.get('t_settled'))} final={f(r.get('t_final'))} lt={f(r.get('load_lt_total_ms'))}/"
        f"{f(r.get('load_lt_max_ms'))} heap={f(r.get('heap_used_mb'))} upd={r.get('update_status')}:"
        f"{f(r.get('upd_settled_ms'))}/{f(r.get('upd_final_ms'))} updlt={f(r.get('upd_lt_total_ms'))} hover={f(r.get('hover_ms_per_move'))} "
        f"wall={r.get('wall_s', 0):.0f}s load={os.getloadavg()[0]:.1f} ax={r.get('ax_before')}->{r.get('ax_after')}"
    )


async def main_async(args: argparse.Namespace) -> None:
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    log_dir = out.parent / "server-logs"
    log_dir.mkdir(exist_ok=True)
    rng = random.Random(args.seed)
    configs = build_configs(args.types, args.libs, args.sizes, args.variants)
    if args.config_list:
        wanted = {tuple(c) for c in json.loads(Path(args.config_list).read_text())}
        configs = [c for c in configs if (c["type"], c["lib"], c["variant"], c["n"]) in wanted]
    print(f"{len(configs)} configs x {args.reps} reps", flush=True)
    server = Server(log_dir)
    async with async_playwright() as pw:
        runner = Runner(args, server, out, pw)
        try:
            await runner.restart()
            # Rep 1 runs sizes in ascending order (shuffled within a size) so a
            # failure at one size marks larger sizes of that config as skipped.
            ceiling: dict[tuple, int] = {}
            ok_configs: list[dict] = []
            by_size: dict[int, list[dict]] = {}
            for cfg in configs:
                by_size.setdefault(cfg["n"], []).append(cfg)
            if args.rep_start > 1:
                # Later repetitions only: every listed config, fully shuffled.
                ok_configs = configs.copy()
                by_size = {}
            for n in sorted(by_size):
                batch = by_size[n][:]
                rng.shuffle(batch)
                if args.baseline and n == min(by_size):
                    batch.insert(
                        rng.randrange(len(batch) + 1),
                        {
                            "type": "line",
                            "lib": "none",
                            "variant": "baseline",
                            "n": 1000,
                        },
                    )
                for cfg in batch:
                    key = config_key(cfg)
                    if key in ceiling:
                        rec = dict(
                            cfg,
                            rep=1,
                            status="skipped",
                            status_detail=f"failed at n={ceiling[key]}",
                        )
                        with out.open("a") as f:
                            f.write(json.dumps(rec) + "\n")
                        continue
                    rec = await runner.run(cfg, 1)
                    if rec["status"] != "ok" and args.retry and cfg["lib"] != "none":
                        # One retry on a fresh server and browser (run() restarts
                        # after a failure) so a transient failure does not set a
                        # ceiling. Both attempts stay in the results file.
                        rec = await runner.run(dict(cfg, retry=1), 1)
                    if rec["status"] == "ok":
                        ok_configs.append(cfg)
                    elif cfg["lib"] != "none":
                        ceiling[key] = cfg["n"]
            for rep in range(max(2, args.rep_start), args.reps + 1):
                batch = ok_configs.copy()
                if args.baseline:
                    batch.append(
                        {
                            "type": "line",
                            "lib": "none",
                            "variant": "baseline",
                            "n": 1000,
                        }
                    )
                rng.shuffle(batch)
                await runner.restart()
                for cfg in batch:
                    await runner.run(cfg, rep)
        finally:
            await runner.stop_browser()
            server.stop()


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--types", nargs="+", default=["line", "scatter", "bar"])
    parser.add_argument("--libs", nargs="+", default=["plotly", "echarts", "altair"])
    parser.add_argument("--sizes", nargs="+", type=int, default=None)
    parser.add_argument("--variants", nargs="+", default=None)
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--restart-every", type=int, default=30)
    parser.add_argument("--max-server-rss-mb", type=float, default=6000)
    parser.add_argument("--no-hover", dest="hover", action="store_false")
    parser.add_argument("--no-baseline", dest="baseline", action="store_false")
    parser.add_argument(
        "--nohooks",
        action="store_true",
        help="disable draw-call hooks (overhead check)",
    )
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--noraf", action="store_true", help="no permanent rAF loop in the page (frame gaps not measured)")
    parser.add_argument(
        "--ax", action="store_true", help="force renderer accessibility on via CDP"
    )
    parser.add_argument(
        "--load-gate",
        type=float,
        default=6.0,
        help="wait while 1-min load average is above this",
    )
    parser.add_argument("--load-gate-max-s", type=float, default=300)
    parser.add_argument(
        "--channel",
        default="",
        help="'' = chromium-headless-shell (default; immune to macOS assistive-tech clients "
        "switching accessibility on), 'chromium' = new headless full Chromium",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--rep-start", type=int, default=1, help="start at this repetition (>1 skips the ascending rep 1)")
    parser.add_argument("--no-retry", dest="retry", action="store_false", help="do not retry a failed rep-1 load")
    parser.add_argument("--config-list", help="JSON list of [type, lib, variant, n] to restrict the run to")
    parser.add_argument("--out", default=str(HERE / "results" / "raw.jsonl"))
    args = parser.parse_args()
    asyncio.run(main_async(args))


if __name__ == "__main__":
    sys.exit(main())
