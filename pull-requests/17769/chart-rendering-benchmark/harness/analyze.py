"""Summarize harness JSONL results into CSVs, Markdown tables, and a figure.

Usage (from the worktree root)::

    uv run python work-tmp/chart-perf/analyze.py work-tmp/chart-perf/results/raw.jsonl [more.jsonl ...]

Writes ``runs.csv`` (every repetition), ``summary.csv`` (medians per config),
``tables.md`` and ``chart-perf.png`` next to the first input file.
"""

from __future__ import annotations

import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

TYPES = ("line", "scatter", "bar")
ROW_ORDER = [
    ("plotly", "default"),
    ("plotly", "webgl"),
    ("plotly", "svg"),
    ("echarts", "default"),
    ("echarts", "autodefaults"),
    ("echarts", "nosym"),
    ("echarts", "tuned"),
    ("altair", "default"),
    ("altair", "canvas"),
]
ROW_LABEL = {
    ("plotly", "default"): "Plotly (px default, auto)",
    ("plotly", "webgl"): "Plotly render_mode=webgl",
    ("plotly", "svg"): "Plotly render_mode=svg",
    ("echarts", "default"): "ECharts default (66731a35c6)",
    ("echarts", "autodefaults"): "ECharts default, develop (auto large-data settings)",
    ("echarts", "nosym"): "ECharts showSymbol=False",
    ("echarts", "tuned"): "ECharts tuned",
    ("altair", "default"): "Altair default (SVG)",
    ("altair", "canvas"): "Altair canvas",
}
SIZE_LABEL = {
    1_000: "1k",
    10_000: "10k",
    100_000: "100k",
    500_000: "500k",
    1_000_000: "1M",
    2_000_000: "2M",
}

FLAT_FIELDS = [
    "build",
    "rep",
    "type",
    "lib",
    "variant",
    "n",
    "status",
    "status_detail",
    "update_status",
    "hover_status",
    "backend_ms",
    "load_chart_msg_bytes",
    "load_msg_bytes",
    "load_chart_msg_t",
    "t_ws_open",
    "t_present",
    "t_settled",
    "t_final",
    "t_last_draw",
    "load_last_lt_end",
    "load_lt_total_ms",
    "load_lt_max_ms",
    "load_lt_count",
    "load_tbt_ms",
    "load_loaf_blocking_ms",
    "load_busy_ms",
    "load_busy_max_ms",
    "load_gap_max_ms",
    "draws2d",
    "drawsGl",
    "fps",
    "cdp_task_ms",
    "cdp_script_ms",
    "cdp_layout_ms",
    "cdp_style_ms",
    "heap_used_mb",
    "heap_used_mb_pre_gc",
    "dom_nodes",
    "load_renderer_cpu_ms",
    "load_gpu_cpu_ms",
    "load_renderer_rss_mb",
    "hover_ms_per_move",
    "hover_lt_total_ms",
    "hover_lt_max_ms",
    "upd_backend_ms",
    "upd_chart_msg_t",
    "upd_present_ms",
    "upd_settled_ms",
    "upd_final_ms",
    "upd_lt_total_ms",
    "upd_lt_max_ms",
    "upd_busy_ms",
    "upd_cdp_script_ms",
    "upd_heap_used_mb",
    "upd_renderer_cpu_ms",
    "upd_gpu_cpu_ms",
    "loadavg1",
    "wall_s",
    "server_start",
    "webgl",
]


def load(paths: list[Path]) -> list[dict]:
    rows = []
    for path in paths:
        for line in path.read_text().splitlines():
            if line.strip():
                rows.append(json.loads(line))
    for r in rows:
        # A Plotly WebGL page that never issued a draw call while the main
        # thread sat idle is the browser's GPU process having lost WebGL (the
        # post-failure probe confirms it where available), not a chart result.
        last = r.get("last_status") or {}
        if (
            r.get("status") == "timeout"
            and r["lib"] == "plotly"
            and r["variant"] in ("default", "webgl")
            and r["type"] != "bar"
            and not last.get("lastDraw")
            and (r.get("load_lt_total_ms") or 0) < 5000
        ):
            r["status"] = "webgl-lost"
        cdp = r.get("cdp_load") or {}
        r["cdp_task_ms"] = cdp.get("TaskDuration", 0) * 1000 if cdp else None
        r["cdp_script_ms"] = cdp.get("ScriptDuration", 0) * 1000 if cdp else None
        r["cdp_layout_ms"] = cdp.get("LayoutDuration", 0) * 1000 if cdp else None
        r["cdp_style_ms"] = cdp.get("RecalcStyleDuration", 0) * 1000 if cdp else None
        ucdp = r.get("cdp_update") or {}
        r["upd_cdp_script_ms"] = ucdp.get("ScriptDuration", 0) * 1000 if ucdp else None
        r["loadavg1"] = (r.get("loadavg") or [None])[0]
        if r.get("t_settled") is not None and r.get("load_chart_msg_t") is not None:
            r["fe_settled_ms"] = r["t_settled"] - r["load_chart_msg_t"]
        if r.get("t_final") is not None and r.get("load_chart_msg_t") is not None:
            r["fe_final_ms"] = r["t_final"] - r["load_chart_msg_t"]
    return rows


def median(values: list[float]) -> float | None:
    vals = [v for v in values if isinstance(v, (int, float))]
    return statistics.median(vals) if vals else None


def summarize(rows: list[dict]) -> dict[tuple, dict[str, Any]]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        groups[r["type"], r["lib"], r["variant"], r["n"]].append(r)
    out = {}
    for key, rs in groups.items():
        ok = [r for r in rs if r.get("status") == "ok"]
        statuses = sorted({r.get("status") for r in rs})
        s: dict[str, Any] = {
            "attempts": len([r for r in rs if r.get("status") not in ("skipped", "webgl-lost")]),
            "ok": len(ok),
            "statuses": statuses,
            "details": sorted(
                {
                    str(r.get("status_detail") or r.get("error_text") or "")[:120]
                    for r in rs
                    if r.get("status") != "ok"
                }
            ),
            "update_statuses": sorted({str(r.get("update_status")) for r in ok}),
            "failed_painted": median(
                [
                    (r.get("last_status") or {}).get("tPresent") or None
                    for r in rs
                    if r.get("status") not in ("ok", "skipped")
                ]
            ),
            "failed_lt_ms": median(
                [
                    r.get("load_lt_total_ms")
                    for r in rs
                    if r.get("status") not in ("ok", "skipped")
                ]
            ),
        }
        numeric = set()
        for r in ok:
            numeric.update(
                k
                for k, v in r.items()
                if isinstance(v, (int, float)) and not isinstance(v, bool)
            )
        for k in numeric:
            s[k] = median([r.get(k) for r in ok])
            vals = [r.get(k) for r in ok if isinstance(r.get(k), (int, float))]
            if len(vals) > 1:
                s[f"{k}__min"] = min(vals)
                s[f"{k}__max"] = max(vals)
        upd_ok = [r for r in ok if r.get("update_status") == "ok"]
        for k in (
            "upd_settled_ms",
            "upd_final_ms",
            "upd_lt_total_ms",
            "upd_lt_max_ms",
            "upd_present_ms",
        ):
            s[k] = median([r.get(k) for r in upd_ok])
        out[key] = s
    return out


def fmt_ms(v: float | None) -> str:
    if v is None:
        return "–"
    if v >= 10_000:
        return f"{v / 1000:.0f} s"
    if v >= 1_000:
        return f"{v / 1000:.1f} s"
    return f"{v:.0f}"


def fmt_num(v: float | None, digits: int = 0) -> str:
    return "–" if v is None else f"{v:,.{digits}f}"


def fail_cell(s: dict) -> str:
    st = [x for x in s["statuses"] if x != "ok"]
    if not st:
        return "–"
    label = st[0]
    if label == "skipped":
        return "skip"
    if label == "error":
        det = " ".join(s["details"]).lower()
        if "message" in det and "size" in det:
            return "msg-size"
        return "error"
    if label == "timeout" and s.get("failed_painted"):
        return f"timeout (painted {fmt_ms(s['failed_painted'])})"
    return label


def table(
    summary: dict, chart_type: str, metric: str, title: str, formatter, sizes: list[int]
) -> str:
    lines = [
        f"**{title}**",
        "",
        "| Library / variant | " + " | ".join(SIZE_LABEL[n] for n in sizes) + " |",
    ]
    lines.append("|---|" + "---:|" * len(sizes))
    for lib, variant in ROW_ORDER:
        cells = []
        present = False
        for n in sizes:
            s = summary.get((chart_type, lib, variant, n))
            if not s:
                cells.append("")
                continue
            present = True
            if s["ok"] == 0:
                cells.append(f"*{fail_cell(s)}*")
                continue
            cell = (
                formatter(s.get(metric))
                if not callable(metric)
                else formatter(metric(s))
            )
            if s["ok"] < s["attempts"]:
                cell += f" ({s['ok']}/{s['attempts']})"
            cells.append(cell)
        if present:
            lines.append(f"| {ROW_LABEL[lib, variant]} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def two(metric_a: str, metric_b: str, fa, fb):
    def formatter_s(s: dict) -> str:
        return f"{fa(s.get(metric_a))} / {fb(s.get(metric_b))}"

    return formatter_s


def combo_table(
    summary: dict, chart_type: str, fn, title: str, sizes: list[int]
) -> str:
    lines = [
        f"**{title}**",
        "",
        "| Library / variant | " + " | ".join(SIZE_LABEL[n] for n in sizes) + " |",
    ]
    lines.append("|---|" + "---:|" * len(sizes))
    for lib, variant in ROW_ORDER:
        cells = []
        present = False
        for n in sizes:
            s = summary.get((chart_type, lib, variant, n))
            if not s:
                cells.append("")
                continue
            present = True
            if s["ok"] == 0:
                cells.append(f"*{fail_cell(s)}*")
                continue
            cell = fn(s)
            if s["ok"] < s["attempts"]:
                cell += f" ({s['ok']}/{s['attempts']})"
            cells.append(cell)
        if present:
            lines.append(f"| {ROW_LABEL[lib, variant]} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def sizes_for(summary: dict, chart_type: str) -> list[int]:
    return sorted({k[3] for k in summary if k[0] == chart_type and k[1] != "none"})


def write_tables(summary: dict, rows: list[dict], out: Path) -> None:
    parts = []
    base = [r for r in rows if r["lib"] == "none" and r.get("status") == "ok"]
    if base:
        parts.append("### Baseline (no chart)\n")
        parts.append(
            f"{len(base)} loads: nav→page ready (marker painted) median {fmt_ms(median([r['t_present'] for r in base]))} ms, "
            f"long tasks {fmt_ms(median([r['load_lt_total_ms'] for r in base]))} ms, "
            f"JS heap {fmt_num(median([r['heap_used_mb'] for r in base]), 1)} MB, "
            f"DOM nodes {fmt_num(median([r['dom_nodes'] for r in base]))}, "
            f"update (rerun) {fmt_ms(median([r.get('upd_settled_ms') for r in base]))} ms.\n"
        )
    for chart_type in TYPES:
        sizes = sizes_for(summary, chart_type)
        if not sizes:
            continue
        parts.append(f"### {chart_type.capitalize()} chart\n")
        parts.append(
            table(
                summary,
                chart_type,
                "t_settled",
                "Time to settled (nav → chart painted and no long task for 1 s), median",
                fmt_ms,
                sizes,
            )
        )
        parts.append(
            table(
                summary,
                chart_type,
                "load_lt_total_ms",
                "Long-task total during load (ms), median",
                fmt_ms,
                sizes,
            )
        )
        parts.append(
            table(
                summary,
                chart_type,
                "load_lt_max_ms",
                "Longest single long task during load (ms), median",
                fmt_ms,
                sizes,
            )
        )
        parts.append(
            combo_table(
                summary,
                chart_type,
                lambda s: (
                    f"{fmt_ms(s.get('load_busy_ms'))} / {fmt_ms(s.get('load_busy_max_ms'))}"
                ),
                "Main-thread busy during load: union of long tasks and long animation frames / longest busy stretch (ms), median",
                sizes,
            )
        )
        parts.append(
            table(
                summary,
                chart_type,
                "t_present",
                "Time to first chart content painted (nav → present + 2 rAF), median",
                fmt_ms,
                sizes,
            )
        )
        parts.append(
            table(
                summary,
                chart_type,
                "t_final",
                "Time to visually final (settled and no canvas draws / frame gaps for 1 s), median",
                fmt_ms,
                sizes,
            )
        )
        parts.append(
            table(
                summary,
                chart_type,
                "fe_settled_ms",
                "Frontend share: chart message arrival → settled (ms), median",
                fmt_ms,
                sizes,
            )
        )
        parts.append(
            combo_table(
                summary,
                chart_type,
                lambda s: (
                    f"{fmt_ms(s.get('upd_settled_ms'))} / {fmt_ms(s.get('upd_lt_total_ms'))}"
                ),
                "Update (click → settled) / long-task total during update, median",
                sizes,
            )
        )
        parts.append(
            combo_table(
                summary,
                chart_type,
                lambda s: (
                    f"{fmt_num(s.get('heap_used_mb'))} / {fmt_num((s.get('dom_nodes') or 0) / 1000, 1)}k"
                ),
                "JS heap after GC (MB) / DOM nodes, after load, median",
                sizes,
            )
        )
        parts.append(
            combo_table(
                summary,
                chart_type,
                lambda s: (
                    f"{fmt_ms(s.get('cdp_script_ms'))} / {fmt_ms((s.get('cdp_layout_ms') or 0) + (s.get('cdp_style_ms') or 0))} / {fmt_ms(s.get('cdp_task_ms'))}"
                ),
                "CDP Performance.getMetrics deltas during load: Script / Layout+RecalcStyle / Task (ms), median",
                sizes,
            )
        )
        parts.append(
            combo_table(
                summary,
                chart_type,
                lambda s: (
                    f"{fmt_ms(s.get('load_renderer_cpu_ms'))} / {fmt_ms(s.get('load_gpu_cpu_ms'))} / {fmt_num(s.get('load_renderer_rss_mb'))}"
                ),
                "Renderer CPU (ms) / GPU-process CPU (ms) / renderer RSS (MB), load, median",
                sizes,
            )
        )
        parts.append(
            combo_table(
                summary,
                chart_type,
                lambda s: (
                    f"{fmt_ms(s.get('backend_ms'))} / {fmt_num((s.get('load_chart_msg_bytes') or 0) / 1e6, 2)}"
                ),
                "Backend chart command (ms) / chart message size (MB), median",
                sizes,
            )
        )
        parts.append(
            combo_table(
                summary,
                chart_type,
                lambda s: (
                    f"{fmt_ms(s.get('hover_ms_per_move'))} / {fmt_ms(s.get('hover_lt_total_ms'))}"
                ),
                "Pointer sweep: ms per mousemove ack / long-task total during 20 moves, median",
                sizes,
            )
        )
    parts.insert(
        0,
        "### Lazily loaded chunks (decoded bytes, 1k runs)\n\n"
        + chunk_bytes(rows)
        + "\n",
    )
    parts.insert(0, "### Failure / timeout matrix\n\n" + failure_matrix(summary))
    parts.insert(0, "### Headline\n\n" + headline(summary))
    out.write_text("\n".join(parts))


def headline(
    summary: dict, sizes: tuple[int, ...] = (10_000, 100_000, 1_000_000)
) -> str:
    """Compact table: settled / long-task total per chart type at a few sizes."""
    lines = []
    for chart_type in TYPES:
        lines.append(
            f"**{chart_type.capitalize()}** — time to settled / long-task total"
        )
        lines.append("")
        lines.append(
            "| Library / variant | " + " | ".join(SIZE_LABEL[n] for n in sizes) + " |"
        )
        lines.append("|---|" + "---:|" * len(sizes))
        for lib, variant in ROW_ORDER:
            cells = []
            present = False
            for n in sizes:
                st = summary.get((chart_type, lib, variant, n))
                if not st:
                    cells.append("")
                    continue
                present = True
                if st["ok"] == 0:
                    cells.append(f"*{fail_cell(st)}*")
                else:
                    cells.append(
                        f"{fmt_ms(st.get('t_settled'))} / {fmt_ms(st.get('load_lt_total_ms'))}"
                    )
            if present:
                lines.append(
                    f"| {ROW_LABEL[lib, variant]} | " + " | ".join(cells) + " |"
                )
        lines.append("")
    return "\n".join(lines)


def failure_matrix(summary: dict) -> str:
    lines = []
    for chart_type in TYPES:
        sizes = sizes_for(summary, chart_type)
        lines.append(f"**{chart_type.capitalize()}**")
        lines.append("")
        lines.append(
            "| Library / variant | " + " | ".join(SIZE_LABEL[n] for n in sizes) + " |"
        )
        lines.append("|---|" + "---|" * len(sizes))
        for lib, variant in ROW_ORDER:
            cells = []
            present = False
            for n in sizes:
                st = summary.get((chart_type, lib, variant, n))
                if not st:
                    cells.append("")
                    continue
                present = True
                if st["ok"] == st["attempts"] and st["ok"]:
                    upd = [u for u in st["update_statuses"] if u != "ok"]
                    cells.append(
                        f"ok {st['ok']}/{st['attempts']}"
                        + (f", update {upd[0]}" if upd else "")
                    )
                elif st["ok"]:
                    cells.append(
                        f"ok {st['ok']}/{st['attempts']}, "
                        + ",".join(x for x in st["statuses"] if x != "ok")
                    )
                else:
                    cells.append(fail_cell(st))
            if present:
                lines.append(
                    f"| {ROW_LABEL[lib, variant]} | " + " | ".join(cells) + " |"
                )
        lines.append("")
    return "\n".join(lines)


def chunk_bytes(rows: list[dict]) -> str:
    """Lazily loaded JS/CSS bytes per library and build (resources requested after the websocket opened)."""
    totals: dict[str, list[float]] = {}
    for r in rows:
        if r.get("status") == "ok" and r.get("resources") and r["n"] == 1_000:
            label = r["lib"] + (f" ({r['build']})" if r.get("build") else "")
            totals.setdefault(label, []).append(sum(x[4] or 0 for x in r["resources"]) / 1e6)
    return ", ".join(f"{label}: {median(v):.2f} MB" for label, v in sorted(totals.items()))


def write_csvs(rows: list[dict], summary: dict, out_dir: Path) -> None:
    with (out_dir / "runs.csv").open("w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=FLAT_FIELDS + ["fe_settled_ms", "fe_final_ms"],
            extrasaction="ignore",
        )
        w.writeheader()
        for r in sorted(
            rows,
            key=lambda r: (r["type"], r["lib"], r["variant"], r["n"], r.get("rep", 0)),
        ):
            w.writerow(r)
    keys = [
        "attempts",
        "ok",
        "statuses",
        "backend_ms",
        "load_chart_msg_bytes",
        "t_present",
        "t_settled",
        "t_final",
        "fe_settled_ms",
        "load_lt_total_ms",
        "load_lt_max_ms",
        "load_tbt_ms",
        "load_loaf_blocking_ms",
        "load_busy_ms",
        "load_busy_max_ms",
        "cdp_script_ms",
        "cdp_layout_ms",
        "cdp_style_ms",
        "cdp_task_ms",
        "heap_used_mb",
        "dom_nodes",
        "load_renderer_cpu_ms",
        "load_gpu_cpu_ms",
        "load_renderer_rss_mb",
        "hover_ms_per_move",
        "hover_lt_total_ms",
        "upd_settled_ms",
        "upd_final_ms",
        "upd_lt_total_ms",
        "upd_lt_max_ms",
        "upd_busy_ms",
        "upd_heap_used_mb",
        "t_settled__min",
        "t_settled__max",
        "load_lt_total_ms__min",
        "load_lt_total_ms__max",
        "loadavg1",
    ]
    with (out_dir / "summary.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["type", "lib", "variant", "n", *keys])
        for key in sorted(summary):
            s = summary[key]
            w.writerow(
                [
                    *key,
                    *[
                        (";".join(s[k]) if isinstance(s.get(k), list) else s.get(k))
                        for k in keys
                    ],
                ]
            )


def write_figure(summary: dict, out: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = {"plotly": "#636efa", "echarts": "#e8590c", "altair": "#2f9e44"}
    styles = {
        "default": "-",
        "webgl": ":",
        "svg": "--",
        "tuned": "--",
        "nosym": ":",
        "canvas": "--",
        "autodefaults": "-.",
    }
    fig, axes = plt.subplots(2, 3, figsize=(15, 8.5), sharex=True)
    for col, chart_type in enumerate(TYPES):
        for row, (metric, label) in enumerate(
            (
                ("t_settled", "Time to settled (s)"),
                ("load_lt_total_ms", "Long-task total (s)"),
            )
        ):
            ax = axes[row][col]
            for lib, variant in ROW_ORDER:
                pts = sorted(
                    (k[3], s.get(metric))
                    for k, s in summary.items()
                    if k[0] == chart_type
                    and k[1] == lib
                    and k[2] == variant
                    and s["ok"]
                    and s.get(metric)
                )
                failed = sorted(
                    k[3]
                    for k, s in summary.items()
                    if k[0] == chart_type and k[1] == lib and k[2] == variant and s["attempts"] and not s["ok"]
                )
                if failed:
                    # Failures (timeout at 120 s or renderer crash) at the cap.
                    ax.plot(failed[:1], [120], "x", color=colors[lib], ms=8, mew=2)
                if not pts:
                    continue
                xs, ys = zip(*pts)
                ax.plot(
                    xs,
                    [y / 1000 for y in ys],
                    styles[variant],
                    color=colors[lib],
                    marker="o",
                    ms=3,
                    label=ROW_LABEL[lib, variant],
                )
            ax.set_xscale("log")
            ax.set_yscale("log")
            ax.axhline(120, color="#999", lw=0.8, ls=":")
            ax.grid(True, which="both", alpha=0.25)
            ax.set_title(f"{chart_type} — {label}", fontsize=10)
            if row == 1:
                ax.set_xlabel("rows")
    handles, labels = [], []
    for ax in axes.flat:
        for h, lab in zip(*ax.get_legend_handles_labels()):
            if lab not in labels:
                handles.append(h)
                labels.append(lab)
    fig.legend(handles, labels, loc="lower center", ncol=4, fontsize=9, frameon=False)
    fig.suptitle(
        "Chart load in headless Chromium (M4, DPR 2), median of 3; x = first failure (120 s timeout or crash); "
        "long-task panel omits zero values",
        fontsize=10,
    )
    fig.tight_layout(rect=(0, 0.07, 1, 0.97))
    fig.savefig(out, dpi=110)


def main() -> None:
    paths = [Path(p) for p in sys.argv[1:]]
    rows = load(paths)
    summary = summarize(rows)
    out_dir = paths[0].parent
    write_csvs(rows, summary, out_dir)
    write_tables(summary, rows, out_dir / "tables.md")
    write_figure(summary, out_dir / "chart-perf.png")
    print(f"{len(rows)} rows, {len(summary)} configs -> {out_dir}")


if __name__ == "__main__":
    main()
