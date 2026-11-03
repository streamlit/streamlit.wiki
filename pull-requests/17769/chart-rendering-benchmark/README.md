# Chart rendering benchmark: final results

> Agent-generated artifacts for PR #17769, not human-reviewed. The write-up is
> [2026-10-30-chart-rendering-performance.md](../../../references/2026-10-30-chart-rendering-performance.md), with the harness inlined in [2026-10-30-chart-rendering-performance-harness.md](../../../references/2026-10-30-chart-rendering-performance-harness.md).

**Update 2026-11-03:** the ECharts default variant was re-run on `develop` at `28ca9ca64c` (with #17788's automatic large-data settings). Its rows are labeled "ECharts default, develop (auto large-data settings)" in `tables.md` / `summary.csv`, with variant `autodefaults` and `build=28ca9ca64c` in `runs.csv` and the raw JSON lines. Everything else comes from `66731a35c6`.

The benchmark loads the same line, scatter, and bar DataFrames (1k–2M rows) with `st.plotly_chart`, `st.echarts_chart`, and `st.altair_chart` in headless Chromium (`chromium-headless-shell` 156, Metal WebGL, DPR 2) against a production frontend build at `66731a35c6`. For each load it measures time to painted / settled / visually final, long tasks, long animation frames, memory, CPU, payload, a pointer sweep, and the Update rerun.

## Results

| File | What it is |
|---|---|
| [`tables.md`](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/chart-rendering-benchmark/tables.md) | Every result table (failure matrix, and per chart type: settled, long tasks, busy, present, final, frontend share, update, heap/DOM, CDP metrics, process CPU, backend/payload, pointer sweep) |
| [`summary.csv`](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/chart-rendering-benchmark/summary.csv) | Medians per config (type, lib, variant, rows) with min/max of settled time and long-task total |
| [`runs.csv`](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/chart-rendering-benchmark/runs.csv) | Every repetition of the main run (293 loads), with the 1-minute load average at the time |
| [`side-experiments.csv`](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/chart-rendering-benchmark/side-experiments.csv) | Accessibility on (CDP), Vega-Lite `aria=False`, no rAF loop, and the Altair update-path runs (rebuild vs. data swap) |
| [`update-path.md`](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/chart-rendering-benchmark/update-path.md) | Altair update cost: full view rebuild vs. swapping data into the existing view |
| [`chart-perf.png`](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/chart-rendering-benchmark/chart-perf.png) | Time to settled and long-task total vs. rows, log-log, all variants |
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
