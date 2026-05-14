# Grid Layout Research Notes

## Sources Reviewed

- [GitHub issue #11101](https://github.com/streamlit/streamlit/issues/11101)
- [GitHub issue #5353](https://github.com/streamlit/streamlit/issues/5353)
- [GitHub issue #6592](https://github.com/streamlit/streamlit/issues/6592)
- [GitHub issue #3052](https://github.com/streamlit/streamlit/issues/3052)
- Local research attachments in `.context/attachments/`
- Existing Streamlit layout implementation in `lib/streamlit/elements/layouts.py`,
  `Block.proto`, and frontend block rendering
- [CSS Grid `minmax()`](https://developer.mozilla.org/en-US/docs/Web/CSS/minmax)
- [CSS Grid template areas](https://developer.mozilla.org/en-US/docs/Web/CSS/grid-template-areas)
- [CSS Grid auto flow](https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Properties/grid-auto-flow)
- [Matplotlib GridSpec](https://matplotlib.org/3.5.0/tutorials/intermediate/gridspec.html)
- [Matplotlib `subplot_mosaic`](https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.subplot_mosaic.html)
- [Chakra SimpleGrid](https://chakra-ui.com/docs/components/simple-grid)
- [Mantine SimpleGrid](https://v3.mantine.dev/core/simple-grid/)
- [Mantine Grid](https://mantine.dev/core/grid/)
- [Material UI Grid](https://mui.com/material-ui/react-grid/)
- [Bootstrap Grid](https://getbootstrap.com/docs/5.0/layout/grid/)
- [Elastic UI FlexGrid](https://eui.elastic.co/docs/components/layout/flex/grid/)
- [Gradio Row](https://www.gradio.app/docs/gradio/row)
- [React Grid Layout](https://github.com/react-grid-layout/react-grid-layout)
- [`streamlit-extras` grid](https://arnaudmiribel.github.io/streamlit-extras/extras/grid/)

## Main Findings

The strongest pattern is that mature UI libraries separate two concepts:

1. A simple responsive grid for repeated equal-width items.
2. An advanced grid for explicit spans, named areas, breakpoints, and dashboard-builder
   behavior.

For Streamlit, the simple repeated-item grid should come first because it solves the
highest-friction workaround: chunking dynamic lists into repeated `st.columns` rows. This
also matches internal notes that the gallery/card use case is more common than complex
dashboard spanning.

## API Sketches

### 1. Responsive Auto-Placement

```python
grid = st.grid(4, min_column_width=220, border=True)

for item in items:
    with grid.container():
        render_card(item)
```

Best for:

- KPI cards
- catalog/gallery views
- dynamic lists
- wrapping buttons/chips when equal tracks are desired

This is the recommended MVP.

Compatible extensions from the alternate draft that make sense, but are not needed for the
minimal API:

- `key` for CSS class parity with `st.container`.
- `cell_height="equal"` as a uniform-card-height mode, in addition to content-sized rows and
  fixed pixel heights.
- `grid.cell()` / `grid.cells(n)` as semantic helpers for creating one multi-element cell.

### 2. Auto Grid With No Max Columns

```python
with st.grid("auto", min_column_width=96, gap="xsmall"):
    for icon in icons:
        st.button(icon, key=icon, width="stretch")
```

Best for dense galleries and unknown item counts. Dashboard apps should usually cap columns
with an integer to avoid too many columns on very wide monitors.

### 3. Repeating Row Specs

```python
grid = st.grid(3, [2, 1], 1)

grid.metric(...)
grid.metric(...)
grid.metric(...)
grid.line_chart(...)
grid.dataframe(...)
```

Best for users who want `streamlit-extras` behavior in core. The drawback is that responsive
collapse rules become unclear when each row has a different number of weighted cells.

### 4. Fixed Cell List

```python
cells = st.grid(num_cells=12, columns=4)

for cell, item in zip(cells, items):
    with cell:
        render_card(item)
```

Best for random access, but weak for dynamic apps. It recreates empty-cell issues and makes
responsive visual order harder to reason about.

### 5. Named Mosaic

```python
grid = st.grid_template("""
header header filters
chart  chart  table
kpi1   kpi2   table
""")

with grid["chart"]:
    st.line_chart(df)
```

Best for complex dashboards. This should likely be a follow-up after the core grid block
exists.

### 6. Cursor-Based Spans

```python
grid = st.grid(4, min_column_width=260, cell_height=180)

with grid.span(columns=2):
    st.line_chart(df)

with grid.span(rows=2, columns=2):
    st.dataframe(df)
```

Best for dynamic dashboards where most cells are auto-placed, but a few charts or tables need
to be wider/taller than the default cell. This is a better fit for the proposed MVP than
absolute cell addressing.

### 7. Separate Auto Grid Command

```python
with st.auto_grid(min_width=250, max_columns=4, cell_height="equal") as grid:
    for item in items:
        with grid.container():
            render_card(item)
```

Best as a mental model for galleries, but not recommended as a separate top-level API because
`st.grid(columns=4, min_column_width=250)` covers the same behavior while keeping one grid
container.

### 8. Weighted Tracks

```python
grid = st.grid(columns=[2, 1, 1], min_column_width=None)
```

Best for fixed dashboards and familiar from `st.columns`. Not recommended for the MVP because
weighted tracks do not have an obvious responsive-collapse behavior.

## Recommendation

Implement API 1 and 2 as the MVP through a single `st.grid` command:

```python
st.grid(columns="auto", *, min_column_width=220, cell_height="content", ...)
```

Defer row specs, fixed cell lists, spans, and mosaic templates until we can evaluate real
usage and docs feedback. The frontend should still use CSS Grid so those extensions remain
possible without replacing the underlying block.
