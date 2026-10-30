"""Time st.echarts_chart's Python-side payload build against Altair's.

Mirrors the methodology of the charting reference doc: median of 7 runs after
one warm-up, server work only (no browser render). The frame is two float64
columns, which reproduces the doc's ~157 KB Altair payload at 10k rows.
"""

from __future__ import annotations

import statistics
import time

import numpy as np
import pandas as pd

from streamlit.elements.echarts_chart import _normalize_spec, _serialize_option
from streamlit.elements.vega_charts import _to_arrow_dataset


def _median_ms(fn, runs: int = 7) -> float:
    fn()
    samples = []
    for _ in range(runs):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000)
    return statistics.median(samples)


def _echarts(df: pd.DataFrame) -> int:
    spec = {
        "dataset": {"source": df},
        "xAxis": {},
        "yAxis": {},
        "series": [{"type": "scatter"}],
    }
    option, datasets = _normalize_spec(spec)
    return len(_serialize_option(option)) + sum(len(b) for b in datasets.values())


def _altair(df: pd.DataFrame) -> int:
    datasets: dict = {}
    _to_arrow_dataset(df, datasets)
    return sum(len(b) for b in datasets.values())


def main() -> None:
    rng = np.random.default_rng(0)
    print(
        f"{'rows':>8} {'echarts ms':>11} {'echarts KB':>11} {'altair ms':>10} {'altair KB':>10}"
    )
    for rows in (1_000, 10_000, 100_000):
        df = pd.DataFrame({"x": rng.random(rows), "y": rng.random(rows)})
        e_ms = _median_ms(lambda: _echarts(df))
        a_ms = _median_ms(lambda: _altair(df))
        print(
            f"{rows:>8} {e_ms:>11.1f} {_echarts(df) / 1000:>11.0f}"
            f" {a_ms:>10.1f} {_altair(df) / 1000:>10.0f}"
        )


if __name__ == "__main__":
    main()
