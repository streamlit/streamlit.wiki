"""Streamlit app for the chart rendering benchmark.

Query parameters select what to render:

- ``lib``: ``plotly``, ``echarts``, ``altair``, or ``none`` (baseline, no chart).
- ``type``: ``line``, ``scatter``, or ``bar``.
- ``n``: number of rows.
- ``variant``: ``default`` or a library-specific tuned variant (see ``_render``).
- ``seed``: initial random seed. The "Update" button bumps it by one.
- ``warm=1``: generate every dataset and run one small chart per library, so
  the measured runs neither generate data nor pay first-call import costs.

Only the chart command is timed. The result is printed in an ``st.text``
marker after the chart, which the harness parses.
"""

from __future__ import annotations

import time

import altair as alt
import numpy as np
import pandas as pd
import plotly.express as px

import streamlit as st

SIZES = (1_000, 10_000, 100_000, 500_000, 1_000_000, 2_000_000)
TYPES = ("line", "scatter", "bar")
HEIGHT = 400


@st.cache_resource(max_entries=64)
def make_df(chart_type: str, n: int, seed: int) -> pd.DataFrame:
    """Build the benchmark frame. Cached so data generation is never timed."""
    rng = np.random.default_rng(seed)
    if chart_type == "line":
        return pd.DataFrame(
            {
                "x": pd.date_range("2020-01-01", periods=n, freq="min"),
                "y": np.cumsum(rng.standard_normal(n)),
            }
        )
    if chart_type == "scatter":
        return pd.DataFrame({"x": rng.standard_normal(n), "y": rng.standard_normal(n)})
    return pd.DataFrame({"x": np.arange(n), "y": rng.random(n)})


def _plotly(df: pd.DataFrame, chart_type: str, variant: str) -> None:
    render_mode = {"webgl": "webgl", "svg": "svg"}.get(variant, "auto")
    if chart_type == "line":
        fig = px.line(df, x="x", y="y", render_mode=render_mode)
    elif chart_type == "scatter":
        fig = px.scatter(df, x="x", y="y", render_mode=render_mode)
    else:
        fig = px.bar(df, x="x", y="y")
    st.plotly_chart(fig, height=HEIGHT)


def _echarts(df: pd.DataFrame, chart_type: str, variant: str) -> None:
    series: dict = {"type": chart_type, "encode": {"x": "x", "y": "y"}}
    if variant == "tuned":
        if chart_type == "line":
            series["sampling"] = "lttb"
        else:
            series["large"] = True
    elif variant == "nosym":
        series["showSymbol"] = False
    option = {
        "dataset": {"source": df},
        "xAxis": {"type": "time" if chart_type == "line" else "value"},
        "yAxis": {"type": "value"},
        "series": [series],
    }
    st.echarts_chart(option, height=HEIGHT)


def _vega_lite_data(df: pd.DataFrame, chart_type: str, variant: str) -> None:
    """Same chart as `_altair`, but with the frame as `st.vega_lite_chart` data.

    The frame then travels as the unnamed default dataset, so the spec (and the
    frontend's structural spec key) stays identical across reruns that only
    change the data, and the frontend can swap the data into the existing view.
    """
    mark = {"line": "line", "scatter": "point", "bar": "bar"}[chart_type]
    x_type = "temporal" if chart_type == "line" else "quantitative"
    spec: dict = {
        "mark": mark,
        "encoding": {
            "x": {"field": "x", "type": x_type},
            "y": {"field": "y", "type": "quantitative"},
        },
    }
    if variant.endswith("canvas"):
        spec["usermeta"] = {"embedOptions": {"renderer": "canvas"}}
    st.vega_lite_chart(df, spec, height=HEIGHT)


def _altair(df: pd.DataFrame, chart_type: str, variant: str) -> None:
    if variant.startswith("vldata"):
        _vega_lite_data(df, chart_type, variant)
        return
    base = alt.Chart(df)
    if chart_type == "line":
        chart = base.mark_line().encode(x="x:T", y="y:Q")
    elif chart_type == "scatter":
        chart = base.mark_point().encode(x="x:Q", y="y:Q")
    else:
        chart = base.mark_bar().encode(x="x:Q", y="y:Q")
    if variant in ("canvas", "canvas_noaria"):
        chart = chart.properties(usermeta={"embedOptions": {"renderer": "canvas"}})
    if variant in ("noaria", "canvas_noaria"):
        # Vega-Lite otherwise builds an ARIA description string per mark with
        # a per-datum expression (evaluated by the CSP-safe interpreter).
        chart = chart.configure(aria=False)
    st.altair_chart(chart, height=HEIGHT)


RENDERERS = {"plotly": _plotly, "echarts": _echarts, "altair": _altair}


def _warm() -> None:
    start = time.perf_counter()
    for chart_type in TYPES:
        for n in SIZES:
            for seed in (0, 1):
                make_df(chart_type, n, seed)
    gen_s = time.perf_counter() - start
    for lib, render in RENDERERS.items():
        for chart_type in TYPES:
            render(make_df(chart_type, 1_000, 0), chart_type, "default")
            if lib == "altair":
                render(make_df(chart_type, 1_000, 0), chart_type, "canvas")
    st.text(f"WARM_DONE gen_s={gen_s:.1f}")


def main() -> None:
    params = st.query_params
    if params.get("warm") == "1":
        _warm()
        return

    lib = params.get("lib", "none")
    chart_type = params.get("type", "line")
    n = int(params.get("n", "1000"))
    variant = params.get("variant", "default")
    if "seed" not in st.session_state:
        st.session_state.seed = int(params.get("seed", "0"))

    def bump_seed() -> None:
        st.session_state.seed += 1

    st.button("Update", key="perf_update", on_click=bump_seed)
    seed = st.session_state.seed
    df = make_df(chart_type, n, seed)
    if variant.startswith("vldata_shape") and seed % 2:
        # The frontend only swaps data into an existing Vega view when the
        # Quiver key (shape and byte size, not values) changes, so drop one row.
        df = df.iloc[:-1]

    if lib == "none":
        st.text(f"PERF_MARKER seed={seed} backend_ms=0.00")
        return

    start = time.perf_counter()
    try:
        RENDERERS[lib](df, chart_type, variant)
    except Exception as exc:
        backend_ms = (time.perf_counter() - start) * 1000
        st.text(
            f"PERF_MARKER seed={seed} backend_ms={backend_ms:.2f} "
            f"error={type(exc).__name__}"
        )
        raise
    backend_ms = (time.perf_counter() - start) * 1000
    st.text(f"PERF_MARKER seed={seed} backend_ms={backend_ms:.2f}")
    if params.get("noop") == "1":
        # An unrelated rerun: same data, only this counter changes.
        st.session_state.noop_count = st.session_state.get("noop_count", 0)
        if st.button("Unrelated rerun", key="perf_noop"):
            st.session_state.noop_count += 1
        st.text(f"NOOP_COUNT {st.session_state.noop_count}")


main()
