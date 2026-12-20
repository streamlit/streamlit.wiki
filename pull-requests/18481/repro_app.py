"""Repro for st.echarts_chart(height="stretch") never shrinking below 350px.

Each case renders an ECharts chart (``ec_<case>``) and the matching Vega
``st.line_chart`` (``vg_<case>``) in the same layout, so the measure script
can compare them. Bounded cases (B*) should fill their parent; content-height
cases (C*) should keep the ~350px default as a floor.
"""

import pandas as pd

import streamlit as st

st.set_page_config(layout="wide")

df = pd.DataFrame({"x": range(20), "y": [i % 7 for i in range(20)]})
spec = {
    "dataset": {"source": df},
    "xAxis": {"type": "value"},
    "yAxis": {},
    "series": [{"type": "line"}],
    "animation": False,
}


def chart(kind: str) -> None:
    if kind == "ec":
        st.echarts_chart(spec, height="stretch")
    else:
        st.line_chart(df, x="x", y="y", height="stretch")


KINDS = ("ec", "vg")

st.header("Bounded parents (chart should fill the parent)")

# B1: Reporter repro. Card spanning two 150px grid rows (cell ~316px).
for kind in KINDS:
    st.subheader(f"B1 {kind}: card in 2x2 cell of st.grid(row_height=150)")
    with st.container(key=f"{kind}_b1"):
        grid = st.grid(3, row_height=150)
        with grid.cell(column_span=2, row_span=2):
            with st.card("Title", caption="Caption", key=f"{kind}_b1_card"):
                chart(kind)
        grid.metric("A", "1", border=True, height="stretch")
        grid.metric("B", "2", border=True, height="stretch")
        grid.metric("C (next row)", "3", border=True, height="stretch")

# B2: Chart directly inside a 2-row grid.cell() (no card).
for kind in KINDS:
    st.subheader(f"B2 {kind}: chart in 2x2 grid.cell(), row_height=150")
    with st.container(key=f"{kind}_b2"):
        grid = st.grid(3, row_height=150)
        with grid.cell(column_span=2, row_span=2):
            chart(kind)
        grid.metric("A", "1", border=True, height="stretch")
        grid.metric("B", "2", border=True, height="stretch")
        grid.metric("C (next row)", "3", border=True, height="stretch")

# B3: Chart as a direct grid child in a single 200px row.
for kind in KINDS:
    st.subheader(f"B3 {kind}: chart as direct grid child, row_height=200")
    with st.container(key=f"{kind}_b3"):
        grid = st.grid(2, row_height=200)
        if kind == "ec":
            grid.echarts_chart(spec, height="stretch")
        else:
            grid.line_chart(df, x="x", y="y", height="stretch")
        grid.metric("A", "1", border=True, height="stretch")
        grid.metric("B (next row)", "2", border=True, height="stretch")

# B4: st.container(height=300) with only the chart.
for kind in KINDS:
    st.subheader(f"B4 {kind}: st.container(height=300, border=True)")
    with st.container(height=300, border=True, key=f"{kind}_b4"):
        chart(kind)

# B5: st.container(height=300) with a caption sibling (siblings share).
for kind in KINDS:
    st.subheader(f"B5 {kind}: st.container(height=300) with a caption sibling")
    with st.container(height=300, border=True, key=f"{kind}_b5"):
        st.caption("A caption above the chart")
        chart(kind)

# B6: st.card(height=300) at top level.
for kind in KINDS:
    st.subheader(f"B6 {kind}: st.card(height=300)")
    with st.card("Fixed card", height=300, key=f"{kind}_b6"):
        chart(kind)

# B7: st.tabs(height=300).
for kind in KINDS:
    st.subheader(f"B7 {kind}: st.tabs(height=300)")
    with st.container(key=f"{kind}_b7"):
        (tab,) = st.tabs(["Tab"], height=300)
        with tab:
            chart(kind)

# B8: Horizontal st.container(height=300) with a short sibling.
for kind in KINDS:
    st.subheader(f"B8 {kind}: st.container(height=300, horizontal=True)")
    with st.container(height=300, horizontal=True, border=True, key=f"{kind}_b8"):
        chart(kind)
        st.metric("A", "1", border=True)

# B9: st.container(height=300) where a sibling takes most of the height.
for kind in KINDS:
    st.subheader(f"B9 {kind}: st.container(height=300) + 220px sibling")
    with st.container(height=300, border=True, key=f"{kind}_b9"):
        st.text_area("Tall sibling", height=220, key=f"{kind}_b9_ta")
        chart(kind)

st.header("Content-height parents (chart should keep ~350px floor)")

# C1: Top level.
for kind in KINDS:
    st.subheader(f"C1 {kind}: top level")
    with st.container(key=f"{kind}_c1"):
        chart(kind)

# C2: st.grid(row_height="content") with a short metric neighbor.
for kind in KINDS:
    st.subheader(f"C2 {kind}: grid.cell() in st.grid(row_height='content')")
    with st.container(key=f"{kind}_c2"):
        grid = st.grid(2)
        with grid.cell():
            chart(kind)
        grid.metric("A", "1", border=True, height="stretch")

# C3: Card in a content-height grid.
for kind in KINDS:
    st.subheader(f"C3 {kind}: card in st.grid(row_height='content')")
    with st.container(key=f"{kind}_c3"):
        grid = st.grid(2)
        with grid.cell():
            with st.card("Card", key=f"{kind}_c3_card"):
                chart(kind)
        grid.metric("A", "1", border=True, height="stretch")

# C4: st.columns.
for kind in KINDS:
    st.subheader(f"C4 {kind}: st.columns")
    with st.container(key=f"{kind}_c4"):
        left, right = st.columns(2)
        with left:
            chart(kind)
        right.metric("A", "1", border=True)

# C5: Horizontal container with a short sibling.
for kind in KINDS:
    st.subheader(f"C5 {kind}: horizontal container, short sibling")
    with st.container(horizontal=True, key=f"{kind}_c5"):
        chart(kind)
        st.metric("A", "1", border=True)

# C6: Horizontal container with a taller sibling (chart should match it).
for kind in KINDS:
    st.subheader(f"C6 {kind}: horizontal container, taller sibling")
    with st.container(horizontal=True, key=f"{kind}_c6"):
        chart(kind)
        st.text_area("Tall", height=500, key=f"{kind}_c6_ta")

# C7: Tabs (content height).
for kind in KINDS:
    st.subheader(f"C7 {kind}: st.tabs")
    with st.container(key=f"{kind}_c7"):
        (tab,) = st.tabs(["Tab"])
        with tab:
            chart(kind)

# C8: Expander.
for kind in KINDS:
    st.subheader(f"C8 {kind}: st.expander")
    with st.container(key=f"{kind}_c8"):
        with st.expander("Expander", expanded=True):
            chart(kind)

# C9: Top-level card (stretch card in a content-height root).
for kind in KINDS:
    st.subheader(f"C9 {kind}: top-level st.card")
    with st.card("Top-level card", key=f"{kind}_c9"):
        chart(kind)

# C10: Stretch container in a content-height parent.
for kind in KINDS:
    st.subheader(f"C10 {kind}: st.container(height='stretch') at top level")
    with st.container(height="stretch", border=True, key=f"{kind}_c10"):
        chart(kind)

# C11: Form (content height).
for kind in KINDS:
    st.subheader(f"C11 {kind}: st.form")
    with st.container(key=f"{kind}_c11"):
        with st.form(key=f"{kind}_c11_form"):
            chart(kind)
            st.form_submit_button("Submit")

st.write("end")
