"""Repro for #16614: Vega "Infinite extent" console warnings.

Pick one case with the ``case`` query param (e.g. ``?case=altair_bar``) so the
console warnings can be attributed to a single element. Without the param,
every static case renders on one page.
"""

from __future__ import annotations

import random

import altair as alt
import numpy as np
import pandas as pd

import streamlit as st

case = st.query_params.get("case", "all")

BAR_DF = pd.DataFrame({"x": ["a", "b", "c"], "y": [1, 3, 2]})
LINE_DF = pd.DataFrame({"x": [1, 2, 3, 4], "y": [1, 3, 2, 4]})
WIDE_DF = pd.DataFrame(
    np.random.default_rng(0).standard_normal((20, 3)), columns=["a", "b", "c"]
)
SPARK = [1, 4, 2, 5, 3, 6, 4]


def altair_bar() -> None:
    # Exact issue snippet (pandas instead of polars).
    st.altair_chart(alt.Chart(BAR_DF).mark_bar().encode(x="x:N", y="y:Q"))


def altair_line() -> None:
    st.altair_chart(alt.Chart(LINE_DF).mark_line().encode(x="x:Q", y="y:Q"))


def altair_interactive() -> None:
    st.altair_chart(
        alt.Chart(LINE_DF).mark_line().encode(x="x:Q", y="y:Q").interactive()
    )


def altair_selection() -> None:
    sel = alt.selection_point(name="pick", fields=["x"])
    st.altair_chart(
        alt.Chart(BAR_DF)
        .mark_bar()
        .encode(
            x="x:N", y="y:Q", opacity=alt.condition(sel, alt.value(1), alt.value(0.3))
        )
        .add_params(sel),
        on_select="rerun",
        key="altair_sel",
    )


def altair_interval_selection() -> None:
    brush = alt.selection_interval(name="brush", encodings=["x"])
    st.altair_chart(
        alt.Chart(LINE_DF).mark_point().encode(x="x:Q", y="y:Q").add_params(brush),
        on_select="rerun",
        key="altair_brush",
    )


def vega_lite() -> None:
    st.vega_lite_chart(
        LINE_DF,
        {
            "mark": "bar",
            "encoding": {
                "x": {"field": "x", "type": "ordinal"},
                "y": {"field": "y", "type": "quantitative"},
            },
        },
    )


def vega_lite_inline() -> None:
    # Data inlined in the spec (no Arrow data), as a control.
    st.vega_lite_chart(
        {
            "data": {"values": BAR_DF.to_dict("records")},
            "mark": "bar",
            "encoding": {
                "x": {"field": "x", "type": "nominal"},
                "y": {"field": "y", "type": "quantitative"},
            },
        }
    )


def line_chart() -> None:
    st.line_chart(WIDE_DF)


def bar_chart() -> None:
    st.bar_chart(WIDE_DF)


def area_chart() -> None:
    st.area_chart(WIDE_DF)


def scatter_chart() -> None:
    st.scatter_chart(WIDE_DF)


def metric_line() -> None:
    st.metric("Line", 10, 2, chart_data=SPARK, chart_type="line")


def metric_bar() -> None:
    st.metric("Bar", 10, 2, chart_data=SPARK, chart_type="bar")


def metric_area() -> None:
    st.metric("Area", 10, 2, chart_data=SPARK, chart_type="area")


def empty_bar_chart() -> None:
    st.bar_chart(pd.DataFrame())


def empty_line_chart_cols() -> None:
    st.line_chart(pd.DataFrame({"a": pd.Series([], dtype=float)}))


def empty_altair() -> None:
    st.altair_chart(
        alt.Chart(
            pd.DataFrame(
                {"x": pd.Series([], dtype=str), "y": pd.Series([], dtype=float)}
            )
        )
        .mark_bar()
        .encode(x="x:N", y="y:Q")
    )


def dataframe_stats() -> None:
    st.dataframe(
        LINE_DF,
        key="stats_df",
        width="content",
        column_config={
            c: st.column_config.Column(width="small") for c in ["_index", *LINE_DF]
        },
    )


STATIC_CASES = {
    "altair_bar": altair_bar,
    "altair_line": altair_line,
    "altair_interactive": altair_interactive,
    "altair_selection": altair_selection,
    "altair_interval_selection": altair_interval_selection,
    "vega_lite": vega_lite,
    "vega_lite_inline": vega_lite_inline,
    "line_chart": line_chart,
    "bar_chart": bar_chart,
    "area_chart": area_chart,
    "scatter_chart": scatter_chart,
    "metric_line": metric_line,
    "metric_bar": metric_bar,
    "metric_area": metric_area,
    "empty_bar_chart": empty_bar_chart,
    "empty_line_chart_cols": empty_line_chart_cols,
    "empty_altair": empty_altair,
    "dataframe_stats": dataframe_stats,
}

if case in STATIC_CASES:
    STATIC_CASES[case]()
elif case == "all":
    for fn in STATIC_CASES.values():
        fn()
elif case == "swap":
    # Rerun-driven data changes: data A -> data B (same shape) -> empty -> data.
    step = st.session_state.setdefault("step", 0)
    if st.button("Next step", key="next"):
        st.session_state.step = step = step + 1
    st.write(f"step={step}")
    phase = step % 4
    if phase == 2:
        bar_df = BAR_DF.iloc[0:0]
        line_df = WIDE_DF.iloc[0:0]
    else:
        scale = 1 + phase
        bar_df = BAR_DF.assign(y=BAR_DF["y"] * scale)
        line_df = WIDE_DF * scale
    st.altair_chart(
        alt.Chart(bar_df).mark_bar().encode(x="x:N", y="y:Q"), key="swap_altair"
    )
    st.line_chart(line_df)
    st.metric("Swap", step, chart_data=[v * (1 + phase) for v in SPARK])
elif case == "fragment":

    @st.fragment(run_every=1)
    def ticker() -> None:
        tick = st.session_state.get("tick", 0) + 1
        st.session_state.tick = tick
        st.write(f"tick={tick}")
        st.metric("Tick", tick, chart_data=[random.random() for _ in range(10)])
        st.line_chart(
            pd.DataFrame({"v": [random.random() for _ in range(10)]}),
        )
        st.altair_chart(
            alt.Chart(
                pd.DataFrame(
                    {"x": ["a", "b", "c"], "y": [random.random() for _ in range(3)]}
                )
            )
            .mark_bar()
            .encode(x="x:N", y="y:Q"),
            key="frag_altair",
        )

    ticker()
elif case.startswith("e2e:"):
    # Run an existing e2e app script, e.g. ?case=e2e:st_vega_charts_width
    import runpy

    runpy.run_path(f"e2e_playwright/{case[4:]}.py", run_name="__main__")
