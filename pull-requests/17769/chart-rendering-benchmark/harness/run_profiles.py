"""Run profile_config.py for a fixed set of configs and print a bucket table.

Usage (from the worktree root)::

    uv run python work-tmp/chart-perf/run_profiles.py [n]
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
N = sys.argv[1] if len(sys.argv) > 1 else "100000"
CONFIGS = [
    ("plotly", "line", "default"),
    ("plotly", "scatter", "default"),
    ("plotly", "scatter", "svg"),
    ("echarts", "line", "default"),
    ("echarts", "line", "tuned"),
    ("echarts", "scatter", "default"),
    ("echarts", "scatter", "tuned"),
    ("echarts", "bar", "default"),
    ("echarts", "bar", "tuned"),
    ("altair", "line", "default"),
    ("altair", "scatter", "default"),
    ("altair", "scatter", "canvas"),
    ("altair", "bar", "default"),
    ("altair", "bar", "canvas"),
]
BUCKET_ORDER = [
    "plotly.js",
    "echarts/zrender",
    "vega/vega-lite/vega-embed",
    "apache-arrow + Streamlit Arrow utils",
    "protobuf decode",
    "Streamlit app/React/other JS",
    "(native)",
]


def main() -> None:
    for lib, chart_type, variant in CONFIGS:
        print(f"== {lib} {chart_type} {variant} n={N}", flush=True)
        subprocess.run(
            [
                "uv",
                "run",
                "python",
                str(HERE / "profile_config.py"),
                lib,
                chart_type,
                N,
                variant,
                "100",
            ],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
        )
    print("| Config | settled | " + " | ".join(BUCKET_ORDER) + " |")
    print("|---|---:|" + "---:|" * len(BUCKET_ORDER))
    for lib, chart_type, variant in CONFIGS:
        path = (
            HERE
            / "results"
            / "profiles"
            / f"{lib}-{chart_type}-{N}-{variant}.summary.json"
        )
        if not path.exists():
            print(f"| {lib} {chart_type} {variant} | missing |")
            continue
        s = json.loads(path.read_text())
        b = s["buckets_ms"]
        settled = s["t_settled"]
        print(
            f"| {lib} {chart_type} {variant} | {settled:.0f} | "
            + " | ".join(f"{b.get(k, 0):.0f}" for k in BUCKET_ORDER)
            + " |"
        )


if __name__ == "__main__":
    main()
