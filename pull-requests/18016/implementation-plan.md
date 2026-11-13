# Issue #17888: Streamlit number formats in `st.echarts_chart` axis and series labels

Issue: https://github.com/streamlit/streamlit/issues/17888 (`type:enhancement`, `feature:st.echarts_chart`, assigned to lukasmasuch)

## Scope (decided by the user)

A string formatter that is a Streamlit number format (the `st.metric` formats that
`tooltip.valueFormatter` accepts today: named formats such as `"percent"`, `"dollar"`,
`"compact"`, `"bytes"`, and printf strings such as `"%,.0f"`) also works in:

- `axisLabel.formatter` on every axis component (`xAxis`, `yAxis`, `radiusAxis`, `angleAxis`,
  `singleAxis`, `parallelAxis`), single objects and arrays of axes.
- Series `label.formatter` (plus `endLabel.formatter`, see "Covered keys").
- Recommended in scope because it is nearly free: axis-level `axisPointer.label.formatter`
  (see "Covered keys").

Strings with a `{...}` placeholder (`"{value}%"`, `"{b}: {c}"`, `"{yyyy}"`, rich text
`"{a|...}"`) keep their ECharts meaning. `visualMap` and `dataZoom` labels are out of scope.

## Repro and observed behavior (develop @ 8d1020c92b)

- App: `work-tmp/bug-17888/repro.py` (four SVG-rendered charts: `"percent"` y axis on 0–1
  shares, `"dollar"` y axis, `"compact"` x axis on a horizontal bar, and a bar series with
  `label: {show: True, formatter: "%,.0f"}` next to a `"{value} u"` template axis as a control).
- Screenshot: `work-tmp/bug-17888/before.png`. Script: `work-tmp/bug-17888/screenshot.py`
  (`uv run python work-tmp/bug-17888/screenshot.py <app-url> <png>`), which also dumps each
  chart's `svg text` nodes.
- Observed SVG text:

  ```
  percent_axis: ['percent' x6, 'W1', 'W2', 'W3', 'W4']
  dollar_axis:  ['dollar' x6, 'North', 'South', 'East', 'West']
  compact_axis: ['North', 'South', 'East', 'West', 'compact', 'compact']
  series_label: ['0 u', '20,000 u', ..., '100,000 u', 'A', 'B', 'C', '%,.0f' x3]
  ```

  Every tick and bar label prints the literal format string. The `{value} u` template works,
  and the tooltip `valueFormatter: "percent"` works. No backend warning and no browser
  error are logged.

## Root cause

ECharts accepts only a template string or a JavaScript function in `axisLabel.formatter` and
`label.formatter`. A JSON spec can't carry functions, so Streamlit converts some string
formatters to functions in the frontend before `setOption`. That conversion lives in
`frontend/lib/src/components/elements/EChartsChart/tooltipFormatters.ts` and only visits
`tooltip` / `series[*].tooltip` (`applyTooltipFormatters` → `convertOptionAndMediaTooltips` →
`withTooltipFormatters` → `buildValueFormatter`). Nothing visits `axisLabel`, series `label`,
or `axisPointer.label`, so ECharts treats `"percent"` as a template without placeholders and
prints it on every tick (`makeLabelFormatter` in `echarts/lib/coord/axisHelper.js` does
`labelFormatter.replace('{value}', ...)`). This is a missing capability, not a regression:
the product spec lists "number formats for axis labels" under "Also not included" (#17755
added the tooltip conversion).

## Design

### Detection rule

Convert a formatter only when **all** hold:

1. It is a string without `{` (so ECharts templates, time templates, and rich text keep their
   meaning).
2. It is a named format in `NAMED_NUMBER_FORMATS`, or a printf string with an unescaped `%`
   placeholder that sprintf accepts. This is exactly the existing check in
   `buildValueFormatter`, so reuse it.

Backward compatibility: in ECharts, a label string without `{` prints the same literal text on
every tick or mark, so no working chart uses `"percent"` or `"%,.0f"` there. Existing charts
don't change. Malformed printf strings (`"100%"`, `"%q"`) and other strings without `{` stay
untouched, so ECharts keeps printing them literally (nothing is dropped, unlike
`valueFormatter`, where ECharts would throw on a string). Python logs a warning for the
malformed-printf case (see Backend). The frontend logs nothing for labels, because nothing is
dropped.

### Covered keys

- Axes: for each key in `["xAxis", "yAxis", "radiusAxis", "angleAxis", "singleAxis",
  "parallelAxis"]`, each axis object (or array entry):
  - `axisLabel.formatter`. ECharts calls the function as `(value, index, extra)`. `value` is a
    number on value, log, and time axes, and the category name (usually a string) on category
    axes (verified with `work-tmp/bug-17888/params_probe.mjs`).
  - `axisPointer.label.formatter` (**recommend in**). ECharts calls it with
    `params = {value, axisDimension, axisIndex, seriesData}`. It drives the axis pointer label
    and the axis-trigger tooltip header of that axis, so a `"percent"` value x axis can
    show `5%` in the tooltip header too. It costs a few lines in the same axis walk, with
    the same formatter reading `params.value`. Only the axis-level key is converted. Shared
    `tooltip.axisPointer`, `grid.tooltip.axisPointer`, and top-level `axisPointer` stay out:
    they span several axes, and the axis-level key covers the use case.
    `applyTimeLabelFormatters` already treats any non-null axis-level formatter as an author
    formatter, so it stays compatible in either order.
- Series: for each `series[*]` object: `label.formatter` and `endLabel.formatter` (line end
  labels, common in dashboards, same `getFormattedLabel` path with interpolated values). State
  labels (`emphasis/blur/select.label.formatter`) are not converted. When unset, ECharts falls
  back to the normal label text (`retrieve2(stateText, baseText)` in
  `echarts/lib/label/labelStyle.js`), so a converted `label.formatter` already covers hover
  states.
- Option variants: the root option, timeline `baseOption` and `options[*]`, and every
  `media[*].option`, the same locations `applyTooltipFormatters` already converts and Python's
  `_iter_option_variants` already walks.
- Not converted: per-data-item labels (`series.data[i].label`, so large data arrays aren't
  walked, matching the tooltip rule), `markPoint` / `markLine` / `markArea` labels, pie
  `labelLine`, `visualMap.formatter`, `dataZoom.labelFormatter`, radar `axisName`, gauge
  `detail` / `axisLabel` (gauge is a series key, not an axis; possible follow-up).

### Formatter behavior

Refactor `buildValueFormatter` into a shared core:

```ts
/** Returns a number → string formatter for a Streamlit number format, or null. */
function buildNumberFormatter(format: string): ((value: number) => string) | null
```

It holds the existing detection plus the one-time `formatNumber(1, format)` sprintf check, and
formats with `formatNumber(value, format, undefined, { stripWholeDecimals: true })`, as the
tooltips do (`"$50,000"` rather than `"$50,000.00"`). Then:

- Tooltip `valueFormatter` (unchanged behavior): coerce numeric strings, format finite numbers,
  else `formatTooltipItem` (blank → `-`, ISO datetimes, booleans).
- Label formatters (new) need a different fallback, because a label must show what ECharts
  would show, not tooltip dashes. Coerce numeric strings with `isNumericString`, format finite
  numbers, and otherwise return `String(value)` (empty string for `null`/`undefined`). That
  keeps non-numeric category names (`"Mon"`) and text values as they are.
- Axis label: format the `value` argument.
- Axis pointer label: format `params.value`.
- Series label: pick the value ECharts' default label shows (`getDefaultLabel` in
  `echarts/lib/chart/helper/labelHelper.js`: the **last label-friendly coordinate dimension**,
  skipping ordinal and time dimensions, in data dimension order, unless `encode.label` is set):
  1. If `params.value` is not an array or plain object (bar/line/pie numbers, a radar label
     already narrowed by `labelDimIndex`, a line `endLabel` interpolated number), use it.
  2. Otherwise flatten `params.encode` (ECharts passes coordinate dims as dimension
     indices, e.g. `{x: [0], y: [1]}`, `{y: [0], x: [1]}`, heatmap `{x, y, value}`), sort
     ascending, and read each with the existing `readDimensionValue(value, dimensionNames,
     "[i]")`. That helper already handles array rows and object rows (object rows are keyed
     through `params.dimensionNames`). Take the last value that is a finite number. Fall back
     to the last numeric string, then to ECharts-like text (`String`), or `""`. Strictly
     preferring numbers stands in for ECharts' ordinal/time skip, because category values
     arrive as strings and dataframe datetimes as ISO strings.

  `params_probe.mjs` confirmed this against ECharts 6.1 default labels for a vertical bar, a
  horizontal bar, reordered dataset columns, object rows, scatter pairs, and a heatmap. In
  each case the rule picks the number the default label shows (`1234.5`, `2000.25`,
  `5.5`, ...). Pie: `params.value` is the number, so a number format shows the formatted
  value instead of ECharts' default name label, which is expected because the author asked
  for a value format.

  Known gap: `series.encode.label` isn't in `params.encode` (ECharts only passes coordinate
  dims). Since ECharts itself discourages `encode.label` ("FIXME ... not recommended"), leave
  it out and document "the value ECharts shows by default". If a reviewer insists, read
  `series.encode.label` from the spec when converting that series, which is a few lines.

- Number semantics come from `formatNumber`: `"percent"` multiplies by 100 (`0.05 → 5%`, up to
  2 fraction digits), `"compact"` gives Intl compact (`1.2M`), `"dollar"` uses USD narrow
  symbol with whole amounts stripped, `"bytes"` gives Intl compact byte units (decimal `KB/MB/GB`,
  not the `MiB` the issue mentions), and printf supports the `,`/`_` grouping flags.
- Output is plain text without braces (inputs containing `{` are never converted), so it can't
  trigger ECharts rich-text parsing. Labels are drawn as canvas/SVG text, so there is no HTML
  sink.

### Where the code goes (reuse, no duplication)

`frontend/lib/src/components/elements/EChartsChart/tooltipFormatters.ts` already hosts
`applyTimeLabelFormatters`, which isn't tooltip-only, so keep the new code there (no
file rename churn):

1. Extract the variant walk from `applyTooltipFormatters` / `convertOptionAndMediaTooltips` into
   a private helper, for example
   `mapOptionVariants(option, convert: (variant, chartOption) => EChartsOptionObject)`. It
   covers root, `baseOption`, `options[*]`, and `media[*].option` on each, uses
   `withProperty` / `mapPreservingIdentity`, and returns the input when nothing changed.
   `applyTooltipFormatters` then calls it with `convertOptionTooltips`, with no behavior change.
2. Split `buildValueFormatter` into `buildNumberFormatter` (shared) and the tooltip wrapper.
3. Add `export function applyLabelNumberFormats(option)` (name open), built on the same
   walker. A variant converter maps the axis keys (`axisLabel` and `axisPointer.label`
   sub-objects) and `series` (`label`, `endLabel`) through a small
   `withNumberFormatter(container, key, makeCallback)` helper that returns the same object
   when the formatter isn't a convertible string.
4. Wire it in `EChartsChart.tsx` `preparedOption` next to `applyTooltipFormatters`, for both
   themes: `applyTimeLabelFormatters(applyLabelNumberFormats(applyTooltipFormatters(...)))`.
   Update the bullet list comment above `preparedOption` ("Tooltip string formatters turned
   into functions" → "Tooltip and label string formatters ...").

Keep the change in the ECharts element folder; no shared `util/` changes (`formatNumber`,
`isNumericString`, `NAMED_NUMBER_FORMATS` are reused as is).

## Backend (`lib/streamlit/elements/echarts_chart.py`)

- Warning (mirrors `_warn_on_unsupported_value_formatters`, kept narrow): add
  `_iter_label_formatters(option)`. It yields `(location, value)` for axis
  `axisLabel.formatter` / `axisPointer.label.formatter` over the axis keys and series
  `label.formatter` / `endLabel.formatter` across `_iter_option_variants`, using
  `_iter_config_entries` and `_iter_series`. Then add
  `_warn_on_malformed_label_number_formats(option)`, called from `_normalize_spec` next to the
  tooltip check. It warns only when the value is a `str`, contains no `{`, contains an
  unescaped `%` (`"%" in value.replace("%%", "")`), and `not _is_number_format(value)`. Those
  strings look like intended printf formats, and ECharts would print them literally on every
  tick. It doesn't warn on templates, named formats, valid printf, `""`, non-strings, or other
  literal text. Use `_LOGGER.warning("%s", message, stack_info=True)` and name the location
  (e.g. `` `yAxis.axisLabel.formatter` ``). Suggested message: "The provided ECharts spec sets
  `<location>` to '%q', which is neither a number format nor an ECharts template, so ECharts
  shows it as literal text. Use a named format such as "percent" or a printf-style string
  such as "%.1f%%", or a template such as "{value}%"."
- Docstring:
  - In the JS-callback note, "To format tooltip values, see the tooltip note below." becomes
    something like "To format numbers in tooltips and labels, see the formatting note below."
  - Rework the tooltip note's intro ("Streamlit extends two tooltip options ...") into
    "formatter options", and add a bullet. A string `axisLabel.formatter` or
    `axisPointer.label.formatter` on an axis, or `label.formatter` / `endLabel.formatter` on a
    series, also accepts these number formats. A string with a `{...}` placeholder stays an
    ECharts template. Axis labels format numeric ticks (non-numeric category names stay as
    they are). Series labels format the value ECharts shows by default, such as the y value of
    a vertical bar. `"percent"` multiplies by 100, so `0.05` shows as `5%`. Per-item labels
    and markPoint/markLine labels are not converted. Keep it short. The note is already long,
    so state each rule once.
- No signature, proto, AppTest, typing-test, or agent-spec changes (the spec still travels as
  JSON; `agent_data.raw_spec` reports the author's string, which reads as the format).

## Product spec (`specs/2026-07-06-echarts-chart/product-spec.md`)

Extending the merged spec in the implementation PR (precedent: #17755):

- "Tooltip formatting": add a short **"Number formats in labels"** bullet or paragraph after
  the `{@dim}` bullet. Cover the detection rule (no `{`, the same number-format check), the
  covered keys and variants, the series-label value pick, malformed strings left as ECharts
  literal text plus a Python warning, and why no working spec changes. Keep the heading:
  `#tooltip-formatting` is linked from several places.
- "Also not included": drop "number formats for axis labels" and add "`visualMap` /
  `dataZoom` label formats and per-item / mark labels".
- "Tradeoffs" (JSON-only spec bullet): "number formats on axis labels and per-dimension tooltip
  formats still need pre-formatted strings" becomes "per-dimension tooltip formats still need
  pre-formatted strings".
- Test plan list (around "Tooltip formatting: string `valueFormatter` ..."): add a bullet for
  label number formats (axis, axis pointer, series/end labels, templates untouched, malformed
  strings left literal and warned in Python, timeline/media variants).
- Security section ("A `valueFormatter` and the time axis label formatter return plain
  text"): add the label number formatters to that sentence.

## Embedded skill docs (`lib/streamlit/.agents/skills/developing-with-streamlit/`)

- `references/charts.md`, bullet "Format without JavaScript.": add that `axisLabel.formatter`
  and series `label.formatter` accept the same formats (`"percent"` on 0–1 shares, `"compact"`,
  `"dollar"`), so data doesn't need rescaling. One sentence.
- `assets/templates/apps/dashboard-compute/streamlit_app.py`: its comment says "ECharts label
  templates can't multiply values, so create_bar_chart scales shares to 0-100", which becomes
  false. Drop the `* 100`, set `"max": 1`, `axisLabel.formatter: "percent"`, and tooltip
  `valueFormatter: "percent"` (or `"%.1f%%"` → `"percent"`). Small change, keeps comments
  truthful.
- `assets/templates/apps/dashboard-revenue/charts.py` share mode (`* 100`, `"{value}%"`,
  `"%.1f%%"`, `.round(1)`): optional. Switching needs `.round(3)` so shares don't lose
  precision. Do it only if it stays a few lines; otherwise leave it as a follow-up.
- Open PR #18006 (`docs/recommend-echarts-chart-command`, not on develop) adds the same `* 100`
  plus `"{value}%"` workaround to `dashboard-feature-usage` and `dashboard-seattle-weather`.
  This is the "feature-usage template" cost. Whichever PR merges second simplifies those two
  templates. Mention it in the PR description; don't edit files that aren't on develop.

## Test strategy

Frontend unit tests (`tooltipFormatters.test.ts`, new `describe("applyLabelNumberFormats")`):

- Axis: `yAxis.axisLabel.formatter: "percent"` becomes a function, and `f(0.05) === "5%"`;
  `"dollar"` on `[0, 50000]` gives `"$0"`, `"$50,000"`; `"compact"` on `1_200_000` gives `"1.2M"`;
  printf `"%,.0f"`; a numeric category string `"0.25"` with `"percent"` gives `"25%"`; a
  non-numeric category `"Mon"` passes through unchanged (negative).
- Axis arrays (`xAxis: [a, b]`) and other axis keys (`radiusAxis`, `singleAxis`) convert;
  untouched entries keep identity.
- Templates and other strings stay strings, and the option is returned by identity
  (`"{value}%"`, `"${value}K"`, `"{yyyy}"`, `""`, malformed `"%q"` / `"100%"`, literal
  `"km"`). No `LOG.warn` for labels.
- `axisPointer.label.formatter: "percent"` on an axis formats `params.value`. Combined with
  `applyTimeLabelFormatters`, a time axis with an author axis pointer number format isn't
  overridden.
- Series label: a plain number value, a dataset array row with `encode {x:[0], y:[1]}`, a
  horizontal bar `{y:[0], x:[1]}`, an object row, and a heatmap `[x, y, v]`. A non-numeric
  value falls back to `String(value)`. `endLabel.formatter` converts. A per-data-item label is
  untouched.
- Timeline `baseOption` / `options[*]` and `media[*].option` variants convert, without mutating
  the input.
- Use the existing "with the params of a rendered chart" SSR harness (`echarts.init(null,
  null, {ssr: true})` plus `getModel().getSeriesByIndex(0)`) to assert that, for dataset
  vertical/horizontal bars, the converted formatter applied to real `getDataParams(i)` formats
  the same number ECharts' default label (`getFormattedLabel(i, "normal")` without a
  formatter) shows. Optionally render `renderToSVGString()` and assert that the axis tick text
  contains `"50%"` and doesn't contain `"percent"`.
- Existing tooltip tests must stay green, which guards the walker refactor.
- `EChartsChart.test.tsx` (near line 596, which asserts that the applied
  `tooltip.valueFormatter` is a function): add one assertion that the applied
  `yAxis.axisLabel.formatter` is a function, which proves the `preparedOption` wiring.
- Confirm the new tests fail without the fix (revert the wiring or the converter and rerun).

Python unit tests (`lib/tests/streamlit/elements/echarts_chart_test.py`, next to
`test_warns_on_unsupported_tooltip_value_formatter`, same `parameterized.expand` style):

- Warns once for `yAxis.axisLabel.formatter: "%q"`, `xAxis: [{...: "100%"}]`, series
  `label.formatter: "%.2q"`, `endLabel`, axis `axisPointer.label`, a timeline `baseOption`
  axis, and `media`. The message names the location, and the spec reaches the frontend
  unchanged.
- No warning for `"percent"`, `"%,.0f"`, `"%.1f%%"`, `"{value}%"`, `"{value} %"`, `""`,
  `None`, a non-string, literal `"km"`, or a per-data-item label.

E2E (`e2e_playwright/st_echarts_chart.py` / `_test.py`):

- Add one chart at the **end** of the app script (after `c_marks_and_area`; mid-script inserts
  shift snapshots): `key="c_label_number_formats"`, `renderer="svg"` (SVG puts tick text in
  the DOM, the same pattern as `c_narrow_time_axis`). Category x, value y with `max: 1` and
  `axisLabel.formatter: "percent"`, and a bar series `data: [0.25, 0.5]` with
  `label: {show: True, position: "top", formatter: "%.2f pts"}`, plus `**_NO_ANIM`.
- Bump `_EXPECTED_CHART_COUNT` from 41 to 42.
- Fold the assertions into `test_tooltip_formatting_without_javascript` (one fewer page load)
  and update its docstring: expect `svg text` with exact text `"50%"` and `"100%"`, and a label
  `"0.50 pts"`. Must NOT: no `svg text` with exact text `"percent"`. No new snapshot.
- Run: `make run-e2e-test st_echarts_chart_test.py` (needs `make frontend-fast` first).

## QA

Warranted: it is a user-visible rendering change. Run `qa-testing-feature` after Phase 2 with
the repro app. Cover canvas and SVG renderers, light and dark themes, timeline/media specs, a
time-axis chart with an axis pointer formatter (interaction with `applyTimeLabelFormatters`),
and `hideOverlap` on a compact value axis.

## Open questions and risks

- **Label/impact:** the issue is `type:enhancement`. The bug-fix skill says `change:bugfix`. A
  repo memory says display-only output changes count as fix PRs, but this one extends
  accepted spec syntax. Suggest `change:feature` plus `impact:users`, or follow the skill
  (`change:bugfix`). The finalizing step decides.
- **AI review and the spec:** a memory says AI review blocks new API without a spec, but
  extending a merged spec in-PR passed (#17755). The spec edits above are required in the same
  PR.
- **Series value pick is a heuristic.** It matches ECharts' default label for the common shapes
  (verified). It can differ when a numeric category or index sits after the value dimension in
  data order, or with `encode.label`. Document it as "the value ECharts shows by default".
- **Category axes with numeric names:** a number format also formats numeric category names
  (e.g. `"2026"` with `"%,d"` gives `"2,026"`), which is what the author asked for. Time axes
  aren't special-cased: a number format there formats timestamps, which is author error, and
  so is the literal output today.
- **`"bytes"` is decimal units** (`formatNumber` semantics, shared with `st.metric`), not the
  `MiB` the issue mentions. Out of scope here.
- **Theme default shortening of value-axis numbers** (issue open question) and date formats
  for time axes stay out of scope.
- **Out-of-scope follow-ups:** `visualMap.formatter`, `dataZoom.labelFormatter`, gauge
  `detail.formatter`, mark labels, and shared `tooltip.axisPointer` / top-level `axisPointer`
  label formats.

## Environment notes for Phase 2

- This worktree needed setup: `make frontend-init` (with node 24 first on `PATH`), Python
  protos via grpcio-tools 1.78.0 (`--python_out` + `--mypy_out`), and frontend protos via
  `./scripts/run_in_subdirectory.py frontend yarn workspace @streamlit/protobuf run
  generate-protobuf`. All three are done. `make debug` built `frontend/utils` and
  `component-v2-lib` itself.
- `make debug` served on 3001/8501 here (another session holds 3000). Ports were freed after
  stopping.
