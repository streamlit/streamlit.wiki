"""Copy the final benchmark results and harness into an agent-wiki PR folder.

Usage: uv run python work-tmp/chart-perf/export_pr_artifacts.py <agent-wiki dir> <pr number>
"""

from __future__ import annotations

import csv
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
FINAL = RESULTS / "final"
REF = "references/2026-10-30-chart-rendering-performance.md"
HARNESS_REF = "references/2026-10-30-chart-rendering-performance-harness.md"
EXPLORER = "https://issues.streamlit.app/agent_wiki_explorer?file="

SCRIPTS = [
    "perf_app.py",
    "instrument.js",
    "harness.py",
    "analyze.py",
    "profile_config.py",
    "run_profiles.py",
    "trace_config.py",
    "hot_function.py",
    "interpreter_share.py",
    "ax_test.py",
    "compare_side.py",
    "compare_update_paths.py",
    "update_visual_check.py",
    "unrelated_rerun.py",
    "stale_vega_repro_app.py",
    "stale_vega_repro_verify.py",
    "plotly_bar_repro.py",
    "webgl_check.py",
    "noise_stats.py",
    "make_config_list.py",
    "make_rep_lists.py",
    "tag_develop_run.py",
    "export_pr_artifacts.py",
    "compare_builds.py",
    "show_data_check.py",
]
RAW_MAIN = {
    "main-rep1.jsonl": FINAL / "raw_rep1.jsonl",
    "main-rep1-continuation.jsonl": FINAL / "raw_rep1_continuation.jsonl",
    "main-reps2-3.jsonl": FINAL / "raw_reps23.jsonl",
    "main-echarts-default-develop-28ca9ca64c.jsonl": FINAL / "raw_echarts_develop.jsonl",
    "baseline-develop-28ca9ca64c.jsonl": RESULTS / "raw_baseline_develop.jsonl",
}
RAW_SIDE = {
    "accessibility_on": RESULTS / "ax.jsonl",
    "vega_aria": RESULTS / "aria.jsonl",
    "no_raf_loop": RESULTS / "noraf.jsonl",
    "update_path_rebuild_vs_swap": RESULTS / "update_path.jsonl",
    "update_path_swap_shape_change": RESULTS / "update_path_shape.jsonl",
    "lazy_grid_before_develop": RESULTS / "lazygrid_before.jsonl",
    "lazy_grid_after_prototype": RESULTS / "lazygrid_after.jsonl",
}
SIDE_FIELDS = [
    "experiment",
    "type",
    "lib",
    "variant",
    "n",
    "rep",
    "status",
    "backend_ms",
    "t_present",
    "t_settled",
    "t_final",
    "load_lt_total_ms",
    "load_lt_max_ms",
    "load_busy_ms",
    "heap_used_mb",
    "dom_nodes",
    "update_status",
    "upd_settled_ms",
    "upd_lt_total_ms",
    "loadavg1",
]


def main() -> None:
    wiki, pr = Path(sys.argv[1]), sys.argv[2]
    base = f"pull-requests/{pr}/chart-rendering-benchmark"
    out = wiki / base
    for sub in ("harness", "raw"):
        (out / sub).mkdir(parents=True, exist_ok=True)

    for name in ("runs.csv", "summary.csv", "tables.md", "chart-perf.png"):
        shutil.copy(FINAL / name, out / name)
    (out / "update-path.md").write_text(
        "# Altair update cost: rebuild vs. data swap\n\n"
        "Click → settled / long-task total for the Update rerun (new data, same size), median of 2 repetitions, "
        "headless Chromium on an M4, build `66731a35c6`. *Re-embed* is a normal `st.altair_chart`: content-hashed "
        "dataset names change the spec, so the Vega view is rebuilt. *Data swap* passes the frame as "
        "`st.vega_lite_chart` data and changes its row count by one, so the frontend replaces the rows in the "
        "existing view. #17793 later made Altair use the swap path. See the \"Altair update path\" section of the "
        f"[benchmark reference](../../../{REF}).\n\n" + (RESULTS / "update_path_table.md").read_text()
    )
    for name, src in RAW_MAIN.items():
        shutil.copy(src, out / "raw" / name)
    for exp, src in RAW_SIDE.items():
        shutil.copy(src, out / "raw" / f"side-{exp.replace('_', '-')}.jsonl")
    for name in SCRIPTS:
        shutil.copy(HERE / name, out / "harness" / name)

    with (out / "side-experiments.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SIDE_FIELDS, extrasaction="ignore")
        w.writeheader()
        for exp, src in RAW_SIDE.items():
            for line in src.read_text().splitlines():
                r = json.loads(line)
                r["experiment"] = exp
                r["loadavg1"] = (r.get("loadavg") or [None])[0]
                w.writerow(r)

    link = lambda p: f"[`{p}`]({EXPLORER}{base}/{p})"  # noqa: E731
    (out / "README.md").write_text(
        f"""# Chart rendering benchmark: final results

> Agent-generated artifacts for PR #{pr}, not human-reviewed. The write-up is
> [{Path(REF).name}](../../../{REF}), with the harness inlined in [{Path(HARNESS_REF).name}](../../../{HARNESS_REF}).

**Update 2026-11-03:** the ECharts default variant was re-run on `develop` at `28ca9ca64c` (with #17788's automatic large-data settings). Its rows are labeled \"ECharts default, develop (auto large-data settings)\" in `tables.md` / `summary.csv`, with variant `autodefaults` and `build=28ca9ca64c` in `runs.csv` and the raw JSON lines. Everything else comes from `66731a35c6`.

The benchmark loads the same line, scatter, and bar DataFrames (1k–2M rows) with `st.plotly_chart`, `st.echarts_chart`, and `st.altair_chart` in headless Chromium (`chromium-headless-shell` 156, Metal WebGL, DPR 2) against a production frontend build at `66731a35c6`. For each load it measures time to painted / settled / visually final, long tasks, long animation frames, memory, CPU, payload, a pointer sweep, and the Update rerun.

## Results

| File | What it is |
|---|---|
| {link("tables.md")} | Every result table (failure matrix, and per chart type: settled, long tasks, busy, present, final, frontend share, update, heap/DOM, CDP metrics, process CPU, backend/payload, pointer sweep) |
| {link("summary.csv")} | Medians per config (type, lib, variant, rows) with min/max of settled time and long-task total |
| {link("runs.csv")} | Every repetition of the main run (293 loads), with the 1-minute load average at the time |
| {link("side-experiments.csv")} | Accessibility on (CDP), Vega-Lite `aria=False`, no rAF loop, and the Altair update-path runs (rebuild vs. data swap) |
| {link("update-path.md")} | Altair update cost: full view rebuild vs. swapping data into the existing view |
| {link("chart-perf.png")} | Time to settled and long-task total vs. rows, log-log, all variants |
| `raw/` | The harness's JSON lines, one per load, including raw long-task and LoAF lists (`main-*.jsonl` for the main matrix, `side-*.jsonl` for the side experiments) |
| `harness/` | All scripts, as files (app, `instrument.js`, harness, analysis, profiling, repros) |

## Rerun

Copy `harness/` to `work-tmp/chart-perf/` in a Streamlit checkout with a production frontend build in
`lib/streamlit/static`, then run from the repo root:

```bash
uv run python work-tmp/chart-perf/harness.py --reps 3 --out work-tmp/chart-perf/results/raw.jsonl
uv run python work-tmp/chart-perf/analyze.py work-tmp/chart-perf/results/raw.jsonl
```

`analyze.py raw/main-rep1.jsonl raw/main-rep1-continuation.jsonl raw/main-reps2-3.jsonl raw/main-echarts-default-develop-28ca9ca64c.jsonl` regenerates `tables.md`,
`summary.csv`, `runs.csv`, and the figure from the uploaded raw data.
"""
    )
    print(f"exported to {out}")


if __name__ == "__main__":
    main()
