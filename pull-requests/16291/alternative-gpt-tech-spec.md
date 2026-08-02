---
author: lukasmasuch
created: 2026-08-02
---

# Native conditional styling for dataframes

## Summary

Represent conditional styles as a small JSON rule model, transport column styles through the
existing column-config JSON, and add a JSON field for row styles to `Dataframe.proto`. The frontend
parses and validates the model once, evaluates it against raw Arrow or edited values, and applies
Glide Data Grid theme overrides or a canvas data-bar layer only to cells being rendered.

This removes Pandas Styler's per-cell CSS generation and regex parsing from the native path while
allowing `st.data_editor` to restyle values immediately after an edit. See the
[product spec](./product-spec.md) for the public API and user-facing behavior.

## Problem

The existing Styler pipeline is data-sized and read-only-oriented:

1. `pandas_styler_utils.py` calls protected Pandas Styler APIs, computes all style output on the
   app server, translates it to CSS selectors, and serializes a formatted copy of the table.
2. `ArrowData.PandasStyler` sends a table UUID, one CSS string for the table, and Arrow bytes for
   display values.
3. The frontend builds a cell CSS id and repeatedly searches the table CSS string with regular
   expressions in `applyPandasStylerCss`.
4. `useDataLoader` returns edited cells before it reaches the Styler path, which is why editable
   columns do not receive Styler styles.

The native path needs a configuration-sized transport and must evaluate after the frontend has
resolved current edited values. It also needs same-row access for cross-column and row rules,
without turning every render into a scan of the entire table.

## Proposal

### Architecture

```mermaid
flowchart LR
    A[Python style helpers] --> B[Validate and normalize]
    B --> C[Column-config JSON / row_styles JSON]
    C --> D[Parse once in frontend]
    E[Arrow cells + EditingState] --> F[Raw row value accessor]
    D --> G[Compiled rule evaluator]
    F --> G
    G --> H[Cell theme override]
    G --> I[Canvas data-bar layer]
    H --> J[Glide Data Grid]
    I --> J
```

The style evaluator wraps the current eager or lazy `getCellContent` callback. It runs after column
formatting and edit reconciliation, but before the cell is returned to Glide. It never changes the
cell's `data`, `displayData`, `copyData`, `readonly`, validation, or editor configuration.

### Backend model

Add JSON-serializable TypedDicts and constructor functions in
`lib/streamlit/elements/lib/column_types.py`, and export the constructors from
`streamlit.column_config`.

```python
class StyleRuleConfig(TypedDict):
    type: Literal["rule"]
    when: StyleOperator
    value: NotRequired[JSONScalar | list[JSONScalar]]
    source_column: NotRequired[str | int]
    text_color: NotRequired[str]
    background_color: NotRequired[str]
    font_weight: NotRequired[Literal["normal", "bold"]]


class ColorScaleConfig(TypedDict):
    type: Literal["color_scale"]
    colors: list[str]
    values: NotRequired[list[int | float]]
    source_column: NotRequired[str | int]
    target: Literal["background", "text"]


class DataBarConfig(TypedDict):
    type: Literal["data_bar"]
    min_value: NotRequired[int | float]
    max_value: NotRequired[int | float]
    source_column: NotRequired[str | int]
    color: str
    negative_color: NotRequired[str]


class ColorFromColumnConfig(TypedDict):
    type: Literal["color_from_column"]
    source_column: str | int
    target: Literal["background", "text"]
```

Add `styles: list[StyleConfig]` to the generic `ColumnConfig` TypedDict rather than each
type-specific config. Each public column constructor accepts one style object or an iterable and
normalizes it to a list, treating a single config dictionary atomically rather than as an iterable
of keys. Keeping it outside `type_config` lets the frontend apply the same style wrapper to inferred
and explicitly configured column types.

The constructors perform structural validation immediately:

- Operator and `value` arity agree.
- A rule defines at least one style property.
- Colors are theme tokens or solid CSS-color-like values.
- Scale colors and stops have valid lengths and strictly increasing finite numeric values.
- Data-bar bounds are finite and `min_value < max_value` when both are supplied.
- `source_column` is a string or integer and is present where the public contract requires it.
- A column has at most one text-target color scale and at most one of a background-target color
  scale or data bar.

Date and datetime rule values are normalized to tagged ISO-8601 JSON values so the frontend can
compare them using the Arrow column type rather than treating them as arbitrary strings. Timedelta
values normalize to the same numeric unit used by the corresponding frontend column.

After the input is converted to an Arrow schema, validate source-column existence and obvious
operator/type incompatibilities. In particular, data-bar target and source columns and color-scale
source columns must be numeric, while `ColorFromColumn` sources must be string-compatible. This
validation happens in both `st.dataframe` and `st.data_editor`; do not depend on the editor-only
compatibility check.

`ColorFromColumn` values cannot all be validated without scanning the data. The browser ignores an
invalid runtime color and logs one deduplicated development warning per source column.

### Transport

Column styles use the existing `Dataframe.columns` JSON field:

```json
{
  "delta": {
    "type_config": {"type": "number", "format": "%+.1f%%"},
    "styles": [
      {
        "type": "rule",
        "when": "less_than",
        "value": 0,
        "text_color": "red"
      }
    ]
  }
}
```

Add a field to `Dataframe.proto`:

```proto
// Native whole-row style configuration as JSON.
optional string row_styles = 15;
```

The backend normalizes `row_style` to a JSON list and marshals it into `row_styles`. A dedicated
field is preferable to a magic column-config key because row styles are table configuration, may
reference any source column, and must not collide with a real column name.

The protobuf contains JSON instead of a nested style schema for consistency with the current
column-config transport. A future migration should move column and row configuration to protobuf
together rather than introducing two representations now.

Include normalized row-style JSON in the same element-identity calculation as `column_config` for
unkeyed elements. Keyed selection dataframes and fixed-row editors preserve their current
key-identity semantics; changing presentation alone must not erase selection or pending edits.

No style values are added to Arrow data except an application-provided helper column used by
`ColorFromColumn`.

### Frontend types and parsing

Extend `ColumnConfigProps` with `styles?: StyleConfig[]` and `BaseColumnProps` with compiled style
metadata. Add a parser that:

1. Validates discriminants and fields from untrusted JSON.
2. Resolves `source_column` through `allColumns`, including hidden columns and `"_index"`.
3. Converts tagged temporal values to comparable numeric representations.
4. Resolves named colors lazily against the current Emotion theme.
5. Compiles each predicate to a small function over a raw scalar.
6. Builds a reverse dependency map from source-column index to styled target columns and row rules.

Parsing/compilation is memoized on `element.columns`, `element.rowStyles`, the Arrow schema, and the
theme. Invalid frontend configuration is ignored with a deduplicated log warning; backend-created
invalid config should already have raised.

Do not use `eval`, `Function`, CSS selectors, a general expression parser, or DOM CSS injection.

### Raw row value access

Introduce a shared value accessor with this contract:

```ts
type GetRawCellValue = (originalColumn: number, originalRow: number) => unknown
```

For eager data, it checks `EditingState` first and otherwise reads the Arrow cell. This factors the
same precedence currently embedded in `useDataLoader` into one reusable helper. Added rows always
resolve through `EditingState`.

For lazy data, it reads the loaded chunk cache. Absolute rules only execute for loaded rows, so no
new data fetch is required. `st.dataframe` lazy mode is read-only in the current implementation.

The accessor uses original row/column indices. Frontend sorting maps the visible row back to the
original row before evaluation, ensuring styles stay with the data. Server-sorted lazy chunks are
already returned in display order, and style sources come from the same chunk row.

### Cell-style evaluation

Create a `useConditionalCellStyles` hook that accepts the base `getCellContent`, visible and all
columns, raw value accessor, row-style configuration, and derived numeric domains. It returns a
wrapped `getCellContent` and data-bar drawing metadata.

For each requested cell:

1. Get the fully formatted/current cell from the base loader.
2. Map the visible row to its original row.
3. Evaluate matching row rules from their raw source values.
4. Evaluate the target column's rules from the current or configured source value.
5. Merge styles using the public precedence rules.
6. Resolve theme-aware foreground/background colors.
7. Merge the result into the cell's existing `themeOverride`.
8. Attach internal data-bar metadata without changing the raw or copied value.

Predicates are pure and small. Rule lists should have a documented soft limit of 100 entries per
column/table; reject more than 1,000 entries to prevent accidental render-time denial of service.
The limit is on configuration, not cell count.

`StyleRule` comparison semantics:

- Normalize Arrow numeric/decimal values and edited numeric values to comparable numbers without
  changing the column's existing safe-integer/error behavior.
- Compare dates/datetimes as normalized epoch values after applying existing timezone handling.
- Compare strings by exact Unicode code-point value for ordering and equality.
- Treat Arrow null, JavaScript `null`/`undefined`, pandas missing values represented as Arrow null,
  and NaN as null for style predicates.
- A type-incompatible runtime value does not match an ordering rule.

### Color scales and automatic domains

Explicit color-scale stops are compiled once. Interpolate solid colors in linear sRGB including
alpha, after resolving theme tokens. Clamp values outside the stop range.

When `values` is omitted in eager mode, scan the current source column for finite numbers and use
its minimum and maximum. Intermediate colors are spaced evenly. When all finite values are equal,
use the middle color (or the first color for a two-color scale) for every finite value.

Maintain an `AutoDomainRegistry` keyed by style id and source-column index. It is computed once
after Arrow/edit-state hydration. After an edit to a source column:

- Update the domain incrementally when the edit expands the minimum or maximum.
- If the edit replaced the current minimum or maximum with an interior value, rescan that one
  source column.
- Refresh the visible cells of every dependent target column.

For dynamic rows, additions and deletions use the same incremental/rescan behavior. A rescan is
O(rows) but happens only when an extrema row changes. Explicit stops avoid all scans after initial
validation.

Lazy mode requires explicit stops, as defined in the product spec, and therefore has no global
domain scan.

### Data-bar rendering

Data bars must be a native canvas layer, not a generated CSS background. Extend
`useCustomRenderer` or add a renderer wrapper that draws, in order:

1. The resolved cell/row background.
2. A clipped translucent bar within the cell padding.
3. The normal Glide cell content.
4. Existing error, required, focus, hover, and selection indicators.

The bar geometry is derived from the fixed or automatic numeric domain:

- If the domain spans zero, zero maps to an axis inside the cell; negative values extend left and
  positive values right.
- If the domain is nonnegative, bars start at the left content edge.
- If the domain is nonpositive, bars end at the right content edge.
- Values are clipped to the domain only for geometry.

Resolve `color` and `negative_color` through the same theme-aware color utility. Apply an opacity
that preserves readable text and distinguishability in light and dark themes. Do not alter
`displayData`, so NumberColumn formatting and editing continue to work.

### Edit invalidation

The existing edit path refreshes the edited cell. Extend it to use the compiled reverse dependency
map:

- Always refresh the edited cell.
- Refresh target cells in the same row whose rules, scales, data bars, or `ColorFromColumn` read the
  edited source column.
- Refresh the entire row when a `row_style` source changes.
- Refresh visible cells in a dependent auto-domain column if its min/max changes.

Use `DataEditorRef.updateCells` to repaint precise coordinates. Do not force a React remount or a
script rerun.

Editing overlays keep their current theme. Conditional presentation is applied to the committed
grid cell, preventing custom backgrounds from reducing input/validation readability.

### Style merging and interactions

Represent resolved presentation internally as:

```ts
interface ResolvedCellStyle {
  textColor?: string
  backgroundColor?: string
  fontWeight?: "normal" | "bold"
  dataBar?: ResolvedDataBar
}
```

Merge from low to high priority: dataframe theme, supported Pandas Styler properties, native row
style, native column style. Later rules overwrite only defined properties.

Glide interaction state remains above native styling:

- Selection and hover backgrounds must remain distinguishable. Compose/tint them over the custom
  background rather than replacing focus/selection indicators.
- Error and required triangles and keyboard focus outlines are never hidden.
- Pinned-column fading must not reduce styled text below the intended contrast behavior.

When Streamlit chooses foreground color for a custom background, blend alpha colors against the
resolved base background and choose whichever normal theme text color has the higher WCAG contrast.
If the developer explicitly supplies `text_color`, use it unchanged.

Some custom cells do not draw with Glide's standard `textDark` or `bgCell` tokens. Audit all column
renderers and make the supported properties consistent where they have visible text/background.
Media cells naturally have no text to recolor; their cell background can still be styled.

### Pandas Styler compatibility

Keep the existing Styler transport and parsing unchanged for backward compatibility. The native
wrapper runs after `getCellFromArrow` has applied Styler properties, so merging can be
property-specific.

For editable cells, the base loader currently returns an edited cell before Styler processing.
Native styling runs outside that branch and therefore applies normally. This spec does not expand
Pandas Styler onto editable cells.

When a `ColorScale` or data bar replaces a Styler background, do not parse unsupported Styler
`background`/`background-image` CSS as part of this feature. Issue #10768 is addressed through the
native `DataBar`, not by expanding the CSS parser.

### Lazy-dataframe integration

Validate lazy compatibility after resolving delivery mode:

- Absolute rules and `ColorFromColumn` require no special handling.
- `ColorScale(values=None)` or a `DataBar` missing either bound is incompatible with lazy delivery.
- `lazy=True` raises an actionable error naming the target style and missing domain.
- `lazy=None` chooses eager delivery when possible, matching other compatibility fallbacks.

Style sources must be included in every lazy Arrow chunk even when the source column is hidden or
omitted from `column_order`. This is already true for normal hidden columns because chunks contain
the source schema; adapters must not project them away based only on visibility.

Style evaluation occurs only after a chunk is available. Loading cells have no conditional style.

## Performance requirements

The native path must satisfy these invariants:

- Serialized style configuration is O(number of rules/stops), independent of row count.
- No per-cell CSS selectors, formatted-value copy, DOM nodes, regex searches, or server callbacks.
- Rule evaluation is O(visible cells × applicable rules), not O(all dataframe cells) per frame.
- Cross-column access is O(1) for a loaded row.
- Color parsing/interpolation setup and predicate compilation do not occur inside the draw loop.
- Static and explicit-domain styles do not scan the dataframe after initialization.

Add a benchmark based on the #10952 reproduction (1,000 rows × 30 numeric columns):

1. Unstyled dataframe/editor baseline.
2. One static native background rule on all 30 columns.
3. Three threshold rules on all 30 columns.
4. Equivalent supported Pandas Styler background output.

The native static/rule cases should keep scroll interaction within 10% of the unstyled baseline and
must be materially faster than Styler. Initial configuration/paint time should remain within 20%
of baseline on a representative mid-range laptop. Treat these as release gates after establishing a
stable benchmark harness; document hardware and use medians over repeated runs.

## Security and privacy

- Never execute rule strings or user code in the frontend.
- Accept only known style fields and solid colors. Reject CSS declarations, selectors, URLs,
  gradients, `var()`, and other executable/resource-loading forms.
- Theme color resolution and color interpolation operate on parsed numeric color channels.
- Do not include rule values, thresholds, source-column names, or colors in telemetry.
- Hidden style-source columns follow existing dataframe visibility behavior and are not a security
  boundary.

## Testing

### Backend unit tests

- Constructor output and removal of `None` values.
- Every operator/value arity and invalid combination.
- Color, scale-stop, data-bar bound, and duplicate-background validation.
- Scalar normalization for numbers, booleans, strings, dates, datetimes, null, and NaN.
- Source-column resolution for names, positions, and `_index`.
- Eager/lazy compatibility errors and `lazy=None` fallback.
- Column and row JSON marshalling.
- Style inclusion in unkeyed element identity without resetting keyed edit/selection state.

### Frontend unit tests

- Parser rejects malformed/untrusted JSON without throwing during render.
- Predicate semantics for all supported types and operators.
- Rule ordering and property-level precedence.
- Cross-column, hidden-column, index, sorted-row, and added-row sources.
- Edited cells and dependent cells repaint immediately.
- Automatic domain updates, extrema rescans, constant columns, nulls, NaN, and clipping.
- Theme token resolution, color interpolation, alpha blending, and automatic text contrast.
- Data-bar geometry for positive, negative, diverging, zero, and out-of-domain values.
- Merging with Styler, row hover, selection, pinned cells, error cells, and missing placeholders.
- Eager and lazy chunk cells share the same fixed-domain result.

### E2E tests

- `st.dataframe` threshold colors, a color scale, a data bar, and row styling in light/dark themes.
- `st.data_editor` edit across a threshold without waiting for the rerun result.
- Cross-column rule refresh after editing the source cell.
- Add/delete row styling.
- Sorting keeps row styles attached to data.
- Native style plus `format` and supported Pandas Styler properties.
- Lazy dataframe with fixed rules/domain and actionable rejection of automatic domain.
- Keyboard focus, selection, copy, and returned values remain unchanged.

Use `make run-e2e-test <filename>` for the E2E file, following repository policy.

## Rollout and metrics

This is an additive API and needs no feature flag. Gather only aggregate constructor/use metrics:

- Count uses of `StyleRule`, `ColorScale`, `DataBar`, and `ColorFromColumn`.
- Count dataframe/editor elements with `row_style`.
- Optionally count whether a style uses the current cell or another column.

Do not collect operators, thresholds, values, colors, or column names.

Ship the benchmark and frontend performance instrumentation before documenting Styler replacement
claims. Keep the existing Styler route as a fallback for unsupported styling.

## Alternatives considered

### Serialize resolved style per cell

Rejected. A compact binary representation would be faster than today's CSS parsing, but payload and
server computation would still scale with the number of cells, editable values would become stale,
and lazy chunks would require server-side style calculation.

### Execute Python callbacks through reruns

Rejected. This cannot provide immediate editing feedback, creates one or more server roundtrips per
interaction, and makes scrolling/lazy loading dependent on user code. `ColorFromColumn` covers
precomputed application logic explicitly.

### Transpile or interpret Python callables in JavaScript

Rejected. Python closures, libraries, arbitrary objects, and runtime behavior cannot be translated
reliably. The security and maintenance surface is disproportionate to conditional styling.

### String expression language

Rejected. It would require a parser, quoting/escaping rules, runtime type semantics, and security
review while providing worse type checking than explicit operators. It also encourages arbitrarily
complex expressions in the cell-render path.

### Put row rules in a magic column-config key

Rejected. Names such as `"_row"` can collide with real columns, are hard to discover, and mix
table-level configuration into a mapping whose keys otherwise resolve to data columns.

### Add dedicated styled column types

Examples include `ConditionalNumberColumn`, `HeatmapColumn`, or another read-only progress column.
Rejected because styling is orthogonal to data type and editability. Composition through `style`
keeps `NumberColumn` behavior and lets the same rule model work for text, date, checkbox, and
inferred columns.
