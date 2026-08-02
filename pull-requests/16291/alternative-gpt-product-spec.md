---
author: lukasmasuch
created: 2026-08-02
---

# Native conditional styling for dataframes

## Summary

Add native, declarative conditional styling to `st.dataframe` and `st.data_editor`.
Developers configure value rules, color scales, and data bars through `st.column_config`,
while a new `row_style` parameter supports subtotal, alert, and status-row highlighting.
The browser evaluates styles from raw cell values, so editable cells update immediately and
style configuration stays constant-size instead of sending Pandas Styler CSS for every cell.

## Problem

Conditional table formatting is one of the most important visual tools in a dashboard. It lets
readers scan a table for negative deltas, missed targets, risk bands, outliers, and totals instead
of interpreting every number individually. Streamlit currently has no native way to express those
semantics:

- `column_config` can choose a static chart or category color, but cannot choose a color from a
  scalar cell value or another field in the row.
- `pandas.Styler` can produce background colors and gradients for `st.dataframe`, but Streamlit
  computes and serializes the result on the app server. The resulting per-cell CSS is slow for
  larger tables ([#10952](https://github.com/streamlit/streamlit/issues/10952)).
- Styler styles only apply to non-editable columns in `st.data_editor`, so an editable value cannot
  be styled and its appearance cannot react locally to an edit
  ([#10953](https://github.com/streamlit/streamlit/issues/10953)).
- Streamlit only supports a subset of Styler output. For example, the CSS gradient used by
  `Styler.bar` is not rendered in `st.dataframe`
  ([#10768](https://github.com/streamlit/streamlit/issues/10768)).
- Developers fall back to custom components, Plotly tables, or `streamlit-aggrid`. These options
  lose native Streamlit behavior or expose a much larger JavaScript-oriented API
  ([#6340](https://github.com/streamlit/streamlit/issues/6340)).

The direct request is tracked in
[#11014](https://github.com/streamlit/streamlit/issues/11014). Common dashboard examples include:

- Show negative revenue delta in red and positive delta in green.
- Shade a health score red, yellow, or green at business-defined thresholds.
- Render a continuous heat map or an in-cell data bar without replacing an editable number with a
  read-only `ProgressColumn`.
- Highlight subtotal, total, overdue, or newly edited rows.
- Derive a color with application-specific Python logic without generating CSS for every cell.

### Prior art

The common model across data tools is a small set of declarative formatting primitives:

- [Power BI](https://learn.microsoft.com/en-in/power-bi/visuals/power-bi-visualization-conditional-formatting)
  separates conditional formatting into rules, gradients, and field-provided colors, and supports
  background color, font color, and data bars in tables.
- [Pandas Styler](https://pandas.pydata.org/docs/user_guide/style.html#builtin-styles) provides
  discrete highlights, background/text gradients, and in-cell bars.
- [AG Grid](https://www.ag-grid.com/javascript-data-grid/cell-styles/) evaluates style callbacks or
  class rules against the cell value and the row data, and reevaluates affected rules after edits.
- [Dash DataTable](https://dash.plotly.com/datatable/conditional-formatting) uses a table-level list
  of CSS dictionaries and string filter expressions. It is flexible, but exposes CSS, has a custom
  expression language, and is now deprecated in favor of Dash AG Grid.

Streamlit should cover the same high-value primitives without exposing CSS dictionaries,
JavaScript functions, or an expression language.

## Goals

- Make red/green value rules easy to discover and type-check.
- Support discrete rules, continuous color scales, in-cell data bars, and whole-row rules.
- Apply the same API to `st.dataframe` and editable columns in `st.data_editor`.
- Reevaluate affected styles immediately in the browser after an edit, without a script rerun.
- Let a rule use the displayed cell, another visible column, an index, or a hidden helper column.
- Preserve raw values for editing, return values, sorting, selection, copying, and CSV export.
- Work with all dataframe-like inputs rather than requiring pandas.
- Keep the transport proportional to the number of rules, not the number of styled cells.
- Respect Streamlit themes and preserve readable text and interaction states.

## Non-goals

- Reimplement the full Pandas Styler or CSS specification.
- Execute arbitrary Python or JavaScript callbacks in the browser.
- Conditionally change display formats, column types, editability, validation, width, or row height.
- Style headers, index headers, column groups, or dataframe toolbar controls.
- Add icons, badges, borders, custom fonts, or arbitrary background images in the first version.
- Remove or deprecate Pandas Styler support.

## Proposal

### API overview

All `st.column_config` constructors gain a keyword-only `style` parameter:

```python
style: StyleConfig | Iterable[StyleConfig] | None = None
```

For example, `NumberColumn` becomes:

```python
st.column_config.NumberColumn(
    label: str | None = None,
    *,
    # Existing parameters are unchanged.
    style: StyleConfig | Iterable[StyleConfig] | None = None,
)
```

`StyleConfig` is one of four declarative objects created under the existing
`st.column_config` namespace:

```python
StyleConfig = StyleRule | ColorScale | DataBar | ColorFromColumn
```

`st.dataframe` and `st.data_editor` also gain a keyword-only `row_style` parameter. It accepts
`StyleRule` and `ColorFromColumn`, with the same rule and precedence behavior as column styles:

```python
st.dataframe(
    data,
    *,
    # Existing parameters are unchanged.
    row_style: RowStyleConfig | Iterable[RowStyleConfig] | None = None,
)

st.data_editor(
    data,
    *,
    # Existing parameters are unchanged.
    row_style: RowStyleConfig | Iterable[RowStyleConfig] | None = None,
)

RowStyleConfig = StyleRule | ColorFromColumn
```

The style helpers live in `st.column_config` because cell styling is normally configured with a
column. Reusing them for `row_style` avoids adding a new public submodule for four helpers.

| Primitive | Source value | Column `style` | `row_style` |
|-----------|--------------|----------------|-------------|
| `StyleRule` | Any compatible scalar | ✅ | ✅ |
| `ColorScale` | Numeric | ✅ | — |
| `DataBar` | Numeric, with a numeric target column | ✅ | — |
| `ColorFromColumn` | Solid-color string | ✅ | ✅ |

### 1. Discrete rules

```python
st.column_config.StyleRule(
    when: Literal[
        "always",
        "equal",
        "not_equal",
        "less_than",
        "less_than_or_equal",
        "greater_than",
        "greater_than_or_equal",
        "between",
        "in",
        "not_in",
        "is_null",
        "is_not_null",
    ] = "always",
    value: Scalar | Sequence[Scalar] | None = None,
    *,
    source_column: str | int | None = None,
    text_color: StyleColor | None = None,
    background_color: StyleColor | None = None,
    font_weight: Literal["normal", "bold"] | None = None,
)
```

- `when` defines a small, typed predicate language. Streamlit never evaluates user-provided code.
- `value` is a scalar for comparison rules, a two-item sequence for `"between"`, and a sequence
  for `"in"` or `"not_in"`. It must be omitted for `"always"`, `"is_null"`, and
  `"is_not_null"`.
- `source_column=None` evaluates the value of the cell being styled. Set it to a column name,
  positional column index, or `"_index"` to style from another field in the same row.
- A `row_style` rule must provide `source_column` unless `when="always"`.
- `"between"` includes both endpoints.
- At least one visual property must be set.

Rules are applied in list order. If multiple rules match, a later rule overrides only the visual
properties it defines. This allows a general rule followed by a narrow exception.

#### Simplest example: red/green delta

```python
import streamlit as st

st.dataframe(
    orders,
    column_config={
        "revenue_delta": st.column_config.NumberColumn(
            "Revenue delta",
            format="%+.1f%%",
            style=[
                st.column_config.StyleRule(
                    "less_than", 0, text_color="red"
                ),
                st.column_config.StyleRule(
                    "greater_than", 0, text_color="green"
                ),
            ],
        )
    },
)
```

Rules compare the raw value. `format` changes only the displayed string, so the rule above compares
`-2.5`, not `"-2.5%"`.

#### Threshold bands

```python
health_style = [
    st.column_config.StyleRule(
        "less_than", 70, background_color="red", font_weight="bold"
    ),
    st.column_config.StyleRule(
        "greater_than_or_equal", 70, background_color="yellow"
    ),
    st.column_config.StyleRule(
        "greater_than_or_equal", 90, background_color="green"
    ),
]

st.data_editor(
    customers,
    column_config={
        "health_score": st.column_config.NumberColumn(
            "Health", min_value=0, max_value=100, style=health_style
        )
    },
)
```

The style updates as soon as the edited value is committed. It does not wait for the widget's
script rerun.

#### Static styling

`when="always"` is useful for replacing Styler when an entire editable or read-only column needs
the same treatment:

```python
st.column_config.NumberColumn(
    "Forecast",
    style=st.column_config.StyleRule(background_color="gray"),
)
```

### 2. Continuous color scales

```python
st.column_config.ColorScale(
    colors: Sequence[StyleColor],
    values: Sequence[int | float] | None = None,
    *,
    source_column: str | int | None = None,
    target: Literal["background", "text"] = "background",
)
```

- `colors` contains at least two colors.
- If `values` is provided, it must have the same length as `colors` and be strictly increasing.
  Values between stops are interpolated; values outside the range are clamped.
- If `values=None`, the browser derives the minimum and maximum from the source column and spaces
  any intermediate colors evenly.
- `source_column=None` uses the styled cell's value. A different numeric source column can drive the
  scale.
- Null and NaN values are left unstyled.

```python
st.dataframe(
    regions,
    column_config={
        "margin": st.column_config.NumberColumn(
            "Margin",
            format="percent",
            style=st.column_config.ColorScale(
                colors=["red", "white", "green"],
                values=[-0.2, 0, 0.2],
            ),
        )
    },
)
```

### 3. Data bars

```python
st.column_config.DataBar(
    *,
    min_value: int | float | None = None,
    max_value: int | float | None = None,
    source_column: str | int | None = None,
    color: StyleColor = "primary",
    negative_color: StyleColor | None = None,
)
```

Data bars are drawn behind the cell's existing content. Unlike `ProgressColumn`, a data bar does
not change the column type and does not disable editing.

- The target must be an inferred or configured numeric column. A configured `source_column`, if
  present, must also be numeric.
- If `min_value` or `max_value` is omitted, the browser derives it from the source column.
- Values outside an explicit range are clipped visually but remain unchanged.
- If the range crosses zero, positive bars extend right from zero and negative bars extend left.
- `negative_color=None` uses `color` for both directions.
- Null and NaN values show no bar.

```python
st.data_editor(
    customers,
    column_config={
        "health_score": st.column_config.NumberColumn(
            "Health",
            min_value=0,
            max_value=100,
            style=st.column_config.DataBar(
                min_value=0, max_value=100, color="primary"
            ),
        )
    },
)
```

```python
st.dataframe(
    orders,
    column_config={
        "delta": st.column_config.NumberColumn(
            style=st.column_config.DataBar(
                min_value=-100,
                max_value=100,
                color="green",
                negative_color="red",
            )
        )
    },
)
```

At most one text-target `ColorScale` can be configured per column. For the background layer, a
column can have either one `ColorScale` or one `DataBar`, but not both. `StyleRule` objects may be
combined with those primitives for threshold-specific text, background, or font-weight changes.

### 4. Colors from a helper column

Python callables cannot be serialized to the browser, and running a callback on the app server
after every edit would recreate the roundtrip this feature is meant to avoid. For application logic
that is not expressible as declarative rules, `ColorFromColumn` uses a color stored in the data:

```python
st.column_config.ColorFromColumn(
    source_column: str | int,
    *,
    target: Literal["background", "text"] = "text",
)
```

```python
orders["_delta_color"] = orders.apply(compute_delta_color, axis=1)

st.dataframe(
    orders,
    column_config={
        "delta": st.column_config.NumberColumn(
            style=st.column_config.ColorFromColumn("_delta_color")
        ),
        "_delta_color": None,
    },
)
```

The helper column can contain a Streamlit theme color, a supported CSS color, or null for no style.
It is ordinary data rather than generated CSS, and it can be hidden without preventing the browser
from using it. Like all hidden dataframe columns, it is not a security boundary and can be revealed
through the column visibility menu.

If the helper column itself is editable, dependent colors update in the browser. If a Python
callable produced it, changes to other cells cannot rerun that Python logic until the next app
rerun; declarative rules should be preferred when live editing matters.

### 5. Whole-row highlighting

`row_style` applies a rule to every visible cell in a matching row:

```python
st.data_editor(
    orders,
    row_style=[
        st.column_config.StyleRule(
            "in",
            ["Subtotal", "Total"],
            source_column="row_type",
            background_color="gray",
            font_weight="bold",
        ),
        st.column_config.StyleRule(
            "equal",
            "Overdue",
            source_column="status",
            text_color="red",
        ),
    ],
)
```

Rules stay attached to the underlying row when users sort the table. They do not use the visible row
position. A hidden column may drive a row rule.

`ColorFromColumn` can provide a per-row text or background color for advanced cases:

```python
st.dataframe(
    orders,
    row_style=st.column_config.ColorFromColumn(
        "_row_color", target="background"
    ),
    column_config={"_row_color": None},
)
```

## Detailed behavior

### Supported values and operators

Rules support numbers, strings, booleans, dates, datetimes, and null values. Comparisons are
type-aware and use the raw Arrow/edit value:

- Ordering operators require compatible numeric, date, datetime, or string values.
- `"in"` and `"not_in"` compare against a finite sequence of values.
- `"is_null"` matches `None`, pandas missing values, Arrow nulls, and JavaScript null values.
- NaN is treated as missing for styling and therefore matches `"is_null"`.
- Invalid operator/value combinations raise a `StreamlitAPIException` with the affected source
  column and expected value type.

### Color values and themes

`StyleColor` accepts the existing Streamlit theme color names (`"red"`, `"blue"`, `"green"`,
`"yellow"`, `"orange"`, `"violet"`, `"gray"`/`"grey"`, and `"primary"`) or a solid CSS color
such as `"#ff4b4b"`, `"rgb(255, 75, 75)"`, or `"rgba(255, 75, 75, 0.2)"`.

Named colors are target-aware: a text style uses the theme's readable text variant and a
background style uses its subtle background variant. Therefore, `background_color="red"` is
theme-aware rather than a saturated CSS-red fill. Explicit CSS colors are used exactly.

When a background style does not also specify `text_color`, Streamlit automatically selects the
default light or dark text color with the stronger contrast against the resolved background. An
explicit `text_color` is never changed.

Arbitrary CSS, gradients, URLs, variables, and declarations are rejected. This API accepts only
solid colors and the three listed visual properties.

### Styling precedence

From highest to lowest priority:

1. Focus, selection, hover, edit, required-value, and error indicators.
2. A matching native column `style`.
3. A matching native `row_style`.
4. Pandas Styler properties on read-only cells.
5. The dataframe theme.

Within `style` or `row_style`, later matching entries override earlier entries property by
property. A data bar is a separate layer behind the text and does not replace selection, focus, or
validation indicators.

If native and Pandas styles are both provided, native styles override only the properties they
set. Existing Pandas formatting and any non-overlapping supported Styler properties remain.

### Editing

- Native style applies to editable and read-only cells.
- Committing an edit reevaluates the edited cell, every style in that row that depends on the
  edited column, and any auto-domain scale or data bar that depends on it.
- New rows use the same rules. Empty cells receive only `"is_null"` or `"always"` styles.
- The input overlay keeps the normal editor appearance for readability; the committed cell shows
  its new style immediately.
- Styles do not change validation, the editor's return value, or `st.session_state`.

### Lazy dataframes

Absolute `StyleRule` and `ColorFromColumn` styles work with lazy `st.dataframe` sources because
they need only the current row.

An automatic `ColorScale` or `DataBar` domain cannot be correct when most rows are still on the app
server. Therefore:

- In eager `st.dataframe` and `st.data_editor`, omitted scale/bar bounds are derived in the browser.
- In lazy mode, `ColorScale.values` and both `DataBar.min_value` and `DataBar.max_value` are
  required. With `lazy=True`, missing bounds raise a `StreamlitAPIException`. With `lazy=None`,
  Streamlit uses eager delivery when an automatic domain is requested and that input can use the
  eager path.
- Each received lazy chunk is styled locally using the fixed rules/domain. Styling does not trigger
  an additional request or script rerun.

### Sorting, selection, export, and formatting

- Rules use raw source values and remain attached to data rows after frontend or server-side sort.
- Cell and row selections continue to report the same positions/identifiers as today.
- Copy, CSV export, and `st.data_editor` return raw values without style metadata or helper-column
  transformations.
- Existing `format` settings control displayed text and compose with all native styles.
- Search matches displayed content as it does today; it does not search color names or style rules.

### Accessibility

Conditional color is supplemental presentation. It does not alter the cell's accessible value or
create a separate screen-reader announcement. Documentation must warn developers not to make color
the only indicator of status, consistent with
[WCAG 2.2 guidance on use of color](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html).

Streamlit preserves focus/error outlines and automatically chooses text color for unspecified
foregrounds. The implementation should meet the
[WCAG 2.2 4.5:1 minimum contrast target](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)
for normal cell text when Streamlit chooses both foreground and background. Developers who
explicitly set both colors remain responsible for their contrast.

## Alternatives considered

### Option 1: Declarative style primitives in `column_config` plus `row_style` — preferred

```python
st.column_config.NumberColumn(
    style=st.column_config.StyleRule("less_than", 0, text_color="red")
)
```

**Pros**

- Serializable once and evaluated in the browser.
- Typed, discoverable, and consistent across dataframe inputs and column types.
- Covers simple thresholds, continuous scales, data bars, cross-column rules, and rows.
- Reuses `column_config` and composes with formatting/editing.
- Can be extended later with icons or badges without introducing arbitrary CSS.

**Cons**

- More verbose than a Python lambda for a one-line rule.
- Requires a constrained operator vocabulary.
- Adds four helper constructors and one dataframe/editor parameter.

### Option 2: Add `color=` accepting a callable or threshold map to `NumberColumn`

```python
st.column_config.NumberColumn(color=lambda value: "red" if value < 0 else "green")
```

**Pros**

- Very concise for the motivating numeric example.
- Familiar to Pandas users.

**Cons**

- Python callables cannot run in the browser. Evaluating them on the server recreates a per-cell
  payload and cannot react to edits without a rerun.
- Threshold-map boundary semantics are hard to make obvious and type-safe.
- `color` is ambiguous between text, background, and a data bar.
- Does not generalize to text statuses, multiple properties, another source column, or row styles.

Rejected as the primary API. `ColorFromColumn` provides an explicit escape hatch for Python-derived
colors without pretending that Python code executes client-side.

### Option 3: Table-level CSS dictionaries and filter expressions

```python
st.dataframe(
    df,
    styles=[
        {
            "if": {"filter_query": "{delta} < 0", "column": "delta"},
            "color": "red",
        }
    ],
)
```

**Pros**

- One list can target cells, columns, and rows.
- Similar to Dash DataTable and expressive for cross-column logic.

**Cons**

- Exposes CSS vocabulary and a custom expression language to Python developers.
- String expressions have weak IDE/type-checker support, quoting problems, and a larger parser and
  security surface.
- A top-level list separates a column's formatting and styling configuration.
- It is easy to create selectors that are expensive to reevaluate.

Rejected in favor of typed operators and narrowly supported visual properties.

### Option 4: Expand Pandas Styler support

**Pros**

- Existing, powerful API with no new Streamlit surface.
- Supports arbitrary Python logic.

**Cons**

- Requires pandas and does not serve Streamlit's other dataframe-like inputs naturally.
- Computes presentation on the app server and serializes per-cell output.
- Cannot respond to edits locally and currently skips editable cells.
- Retains the current CSS parsing and rendering-performance limitations.

Pandas Styler remains useful for Python-computed, read-only presentation, but it does not solve the
native interactive dashboard use case.

## Phased delivery

### Phase 1

- `StyleRule`, `ColorScale`, `DataBar`, and `ColorFromColumn`.
- `style` on all column config constructors.
- `row_style` on `st.dataframe` and `st.data_editor`.
- Text color, background color, and normal/bold font weight.
- Eager and lazy behavior described above.
- Immediate client-side reevaluation after edits.

### Follow-ups based on demand

- Conditional icons or badges so color is not the only status cue.
- Header and index-header styling.
- Quantile/percentile rules and theme sequential/diverging palette shortcuts.
- A style legend.
- Server-provided summary statistics for automatic scales on lazy sources.
- Conditional borders, underline, italic, or strikethrough.
- Reuse of native style primitives in `st.table`.

## Checklist

| Item | ✅ or comment |
|------|---------------|
| Works on SiS, Cloud, etc? | ✅ Pure configuration plus existing dataframe frontend rendering |
| No breaking API changes | ✅ Additive constructors and keyword-only parameters |
| No new dependencies | ✅ Uses existing color/theme utilities and canvas grid renderer |
| Metrics collected | ✅ Count style helper kinds and `row_style` use; never collect values or colors |
| Any security/legal impact? | ✅ No eval, callbacks, arbitrary CSS, URLs, or new third-party code |
| Any docs changes needed? | ✅ Column-config docs, dataframe/editor API docs, examples, and Styler comparison |
