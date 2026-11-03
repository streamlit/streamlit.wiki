# Implementation plan: hide overlapping time, value, and log axis labels in `st.echarts_chart`

Branch `fix/echarts-hide-overlapping-axis-labels` (based on `origin/develop` at 5e04736d45), ECharts 6.1.0.
Inputs: `work-tmp/echarts-hide-overlap-research.md` (Phase 1) and `work-tmp/echarts_hide_overlap_scratch.test.ts.txt`.

## 1. Bug summary and repro

- **Symptom.** With `theme="streamlit"` (the default), a `"type": "time"` axis in a narrow `st.echarts_chart` draws tick labels on top of each other.
- **Repro.** 30 per-minute points (13:25 to 13:54) in `st.container(width=320)`, bar series, `xAxis: {type: "time"}`. In Chromium with the real fonts:
  - Develop draws 14 x labels (13:26, 13:28, …, 13:52). Each is 26.9px wide at a 17.6px pitch: **13 overlapping pairs**. 310px gives the same result.
  - With `axisLabel.hideOverlap: true`: 7 labels at 320px (13:28, 13:32, …, 13:52), 4 labels at 310px, 0 overlaps, even gaps.
- **Repro artifacts (reusable):**
  - `work-tmp/debug/echarts_time_overlap.py`: the reporter's canvas chart, plus SVG `base`/`hide` pairs for time, value, log and category cases and replicas of the snapshotted e2e charts.
  - `work-tmp/debug/measure_labels.py`: Playwright script that counts labels and overlapping pairs per chart and writes `label_measurements.json` and screenshots.
- **Reporter discrepancy.** The reporter saw 5 labels, which only happens in plain ECharts. Streamlit's `grid.outerBoundsMode: "same"` lays the axis out twice, which changes which labels are kept. Not a blocker.

## 2. Root cause

- ECharts time, value and log scales choose ticks from the data range and `splitNumber`, not from the pixel width. A narrow chart gets the same tick count as a wide one.
- ECharts only removes colliding labels on those axes when `axisLabel.hideOverlap` is set. Its default is unset.
- Category axes are not affected: their default `interval: "auto"` already estimates a step that doesn't collide.
- Streamlit's theme (`buildAxisDefaults()` in `CustomTheme.ts`) styles axis labels but never sets `hideOverlap`. No option-level pass writes `axisLabel`.

**Why a theme default is the right layer.**
- `AxisModel.mergeDefaultAndTheme` (`echarts/lib/coord/axisModelCreator.js`) runs `merge(option, theme[axisType + "Axis"])`. zrender `merge` only fills keys the spec hasn't set, recursively.
- So a spec's `axisLabel.hideOverlap: false` wins, and a spec that only sets `axisLabel.formatter` keeps the theme's `hideOverlap: true`.
- The theme key is chosen by axis **type**, so time-typed single axes and value-typed single, parallel and radius axes pick it up too. The `angleAxis`/`radiusAxis`/`singleAxis`/`parallelAxis` theme keys are never read.
- `theme=None` passes no theme object, so those charts are unchanged.

## 3. Existing patterns to follow

- Shared theme fragments (`selectStyle`, `bodyTextStyle`, `lineMarkerDefaults`) are commented locals in `buildStreamlitEChartsTheme`, referenced or spread by component keys. The new variant is another commented local built by spreading.
- Helpers declare explicit return types (`@typescript-eslint/explicit-function-return-type`).
- Unit tests: `describe("buildStreamlitEChartsTheme")` reads theme keys through casts; `describe("Streamlit theme resolved by ECharts")` uses `renderThemed(option).component(mainType).get(path)`.
- E2E app: targeted charts in `st.container(key="c_...")`, `**_NO_ANIM`, `height=_HEIGHT` (300), `renderer="svg"` for `svg text` queries, time data from `pd.date_range(...)` in `dataset.source`.
- E2E test: `_get_chart(app, key)`, `expect(chart).to_have_attribute("aria-busy", "false")`, `wait_until`. Overlap check like `print_layout_test.py` (`locator.evaluate_all(...getBoundingClientRect()...)` + `itertools.pairwise`; ruff flags `zip(a, a[1:])`).

## 4. Files to modify

| File | Change |
|---|---|
| `frontend/lib/src/components/elements/EChartsChart/CustomTheme.ts` | Narrow the `buildAxisDefaults` return type. Add a spread `continuousAxisDefaults` with `axisLabel.hideOverlap: true`. Use it for `valueAxis`, `logAxis`, `timeAxis`. |
| `frontend/lib/src/components/elements/EChartsChart/CustomTheme.test.ts` | One theme-object test, one ECharts-resolved test. |
| `e2e_playwright/st_echarts_chart.py` | One narrow time-axis SVG chart appended at the **end** of the file. |
| `e2e_playwright/st_echarts_chart_test.py` | `import itertools`. Bump `_EXPECTED_CHART_COUNT` 31 → 32. Add one test. |

## 5. Implementation steps

### Step 1: E2E app chart (first, so it can be shown failing on develop)

Append after the final `st.write(f"echarts dataset selection: ...")` line:

```python
# A per-minute time axis in a narrow container. ECharts places time ticks by
# the data range, not the chart width, so labels that would overlap must be
# hidden.
_minutes = pd.DataFrame(
    {
        "minute": pd.date_range("2026-11-03 13:25", periods=30, freq="min"),
        "orders": np.arange(30) % 7 + 20,
    }
)
with st.container(key="c_narrow_time_axis", width=320):
    st.echarts_chart(
        {
            "dataset": {"source": _minutes},
            "xAxis": {"type": "time"},
            "yAxis": {"type": "value"},
            "series": [{"type": "bar", "encode": {"x": "minute", "y": "orders"}}],
            **_NO_ANIM,
        },
        renderer="svg",
        height=_HEIGHT,
    )
```

- Naive datetimes are parsed as local time, so labels read 13:xx in any browser timezone; the window stays within one hour, so every label is `HH:mm`.
- The end-of-file `dataset_selection_chart` click uses that chart's own box, so a chart below it doesn't interfere.

### Step 2: E2E test (red on develop)

- `import itertools`; `_EXPECTED_CHART_COUNT = 32`.
- Append after `test_large_data_defaults`:

```python
def test_narrow_time_axis_hides_overlapping_labels(app: Page):
    """A per-minute time axis in a narrow chart drops labels that would overlap.

    ECharts places time ticks by the data range, not the chart width, so at
    320px each label would otherwise run into its neighbor.
    """
    chart = _get_chart(app, "c_narrow_time_axis")
    expect(chart).to_have_attribute("aria-busy", "false")
    # Only the x axis prints "HH:mm"; the y axis prints plain numbers.
    labels = chart.locator("svg text").filter(has_text=re.compile(r"^\d{1,2}:\d{2}$"))
    # Must NOT happen: hiding overlaps removes every label.
    wait_until(app, lambda: labels.count() >= 2)

    spans = sorted(
        labels.evaluate_all(
            "elements => elements.map(element => {"
            " const box = element.getBoundingClientRect();"
            " return {text: element.textContent, left: box.left, right: box.right};"
            " })"
        ),
        key=lambda span: span["left"],
    )
    overlapping = [
        (left["text"], right["text"])
        for left, right in itertools.pairwise(spans)
        if left["right"] > right["left"]
    ]
    assert overlapping == [], f"Overlapping time axis labels: {overlapping}"
```

- Runs on all browsers (label widths depend on fonts). No snapshot.
- Red check: `lib/streamlit/static` holds the develop build; run the test before the frontend change, expect ~13 overlapping pairs.

### Step 3: Unit tests (red)

**A. In `describe("buildStreamlitEChartsTheme")`**, next to "themes axis names and opt-in split areas":

```ts
it("hides overlapping labels on time, value, and log axes only", () => {
  const echartsTheme = buildStreamlitEChartsTheme(theme)
  const axisLabelOf = (key: string): Record<string, unknown> =>
    (echartsTheme[key] as { axisLabel: Record<string, unknown> }).axisLabel

  const categoryLabel = axisLabelOf("categoryAxis")
  for (const key of ["timeAxis", "valueAxis", "logAxis"]) {
    // Same label styling as category axes, plus the flag.
    expect(axisLabelOf(key)).toEqual({ ...categoryLabel, hideOverlap: true })
  }
  // Must NOT happen: the flag leaks into the object category axes share.
  // Category axes already skip labels that don't fit (`interval: "auto"`).
  expect(categoryLabel.hideOverlap).toBeUndefined()
})
```

**B. In `describe("Streamlit theme resolved by ECharts")`**:

```ts
it("hides overlapping time axis labels unless the spec turns it off", () => {
  const resolveTimeXAxis = (xAxis: Record<string, unknown>): ResolvedModel =>
    renderThemed({
      xAxis: { type: "time", ...xAxis },
      yAxis: { type: "value" },
      series: [{ type: "line", data: [[0, 1], [60_000, 2]] }],
    }).component("xAxis")

  expect(resolveTimeXAxis({}).get(["axisLabel", "hideOverlap"])).toBe(true)
  // ECharts merges the theme under the spec key by key, so a formatter
  // alone keeps the default.
  const formatted = resolveTimeXAxis({ axisLabel: { formatter: "{HH}:{mm}" } })
  expect(formatted.get(["axisLabel", "hideOverlap"])).toBe(true)
  expect(formatted.get(["axisLabel", "formatter"])).toBe("{HH}:{mm}")
  // Must NOT happen: the theme overrides the spec's explicit false.
  expect(
    resolveTimeXAxis({ axisLabel: { hideOverlap: false } }).get([
      "axisLabel",
      "hideOverlap",
    ])
  ).toBe(false)
})
```

- Pitfall: don't pass `axisLabel: undefined`; zrender `merge` checks `key in target`, so a present-but-undefined key blocks the theme.
- Existing tests ("themes the non-cartesian axes", "themes title, tooltip, legend, and axes", "themes axis names and opt-in split areas") stay valid unchanged.
- No drawn-label-count unit test: `vitest-canvas-mock` measures 1px per char, so it would need a global `setPlatformAPI` override and private zrender internals. The e2e test covers real drawing.

### Step 4: The fix in `CustomTheme.ts`

1. `buildAxisDefaults` return type: `Record<string, unknown>` → `Record<string, Record<string, unknown>>` (every top-level value is an object), so `axisDefaults.axisLabel` spreads without a cast.
2. After `const axisDefaults = buildAxisDefaults(theme, bodyFontSize)`:

```ts
  // Time, value, and log axes place ticks by the data range, not the chart
  // width, so a narrow chart can draw their labels over each other. Category
  // axes already skip labels that don't fit (`interval: "auto"`). ECharts
  // picks this theme key by axis type, so value- and time-typed single,
  // parallel, and radius axes get it too.
  const continuousAxisDefaults = {
    ...axisDefaults,
    axisLabel: { ...axisDefaults.axisLabel, hideOverlap: true },
  }
```

3. Theme keys:

```ts
    categoryAxis: axisDefaults,
    valueAxis: continuousAxisDefaults,
    logAxis: continuousAxisDefaults,
    timeAxis: continuousAxisDefaults,
```

Leave `angleAxis`, `radiusAxis`, `parallelAxis`, `singleAxis` and their comments unchanged.

## 6. Test strategy and verification

| Layer | What it proves |
|---|---|
| Unit, theme object | time/value/log labels equal the category label plus `hideOverlap: true`; `categoryAxis` not mutated. |
| Unit, resolved by ECharts | The theme reaches a real time `xAxis` model; spec `false` wins; spec formatter keeps the flag and the formatter. |
| E2E, new test | In real browsers, a 320px per-minute time axis draws ≥2 labels, none overlapping. Fails on develop. |
| E2E, existing | Count bump covered by three tests. `test_large_data_defaults` bounds still hold (hidden labels hide major ticks, so path counts only drop, within `0 < n < 100`). |
| Snapshots | No change expected (Phase 1: byte-identical SSR SVG for every snapshotted chart). Confirm in CI; investigate any ECharts snapshot diff before `update-snapshots`. |

### Phase 1 repro rerun

1. `cp work-tmp/debug/label_measurements.json work-tmp/debug/label_measurements.develop.json`.
2. `make debug work-tmp/debug/echarts_time_overlap.py` in the background; read the printed App URL.
3. `PYTHONPATH=. uv run python work-tmp/debug/measure_labels.py`.
4. Expect every `__base` time/value/log row to equal its `__hide` row (`c_time_bar__base`: 7 labels, 0 overlaps; `c_time_bar_310__base`: 4; `c_hbar_value_x__base`: `0, 1,000,000, 3,000,000`; `c_log_x_narrow__base`: 5; `c_xmax104_704__base`: `104` gone). Category rows unchanged (`c_category_long_interval0__base`: 8 labels, 7 overlaps). `c_e2e_*` replicas unchanged.
5. Stop the debug server.

## 7. Risks and trade-offs to state in the PR

1. **Scope.** Time, value, log axes under `theme="streamlit"`, including (via type-keyed lookup) time-typed `singleAxis` and value-typed `parallelAxis`/`radiusAxis`/`singleAxis`. Not affected: category axes (incl. `interval: 0`), angle axes (own label drawing), radar, `theme=None`. Opt out per axis with `"axisLabel": {"hideOverlap": False}`.
2. **Stricter min/max check on value axes.** With the flag, the 3px label margins count, so a non-nice `max`/`min` within ~6px of its neighbor is hidden (measured: horizontal `max: 104` at 704px hides `104`). `showMaxLabel: true` or `hideOverlap: false` restores it.
3. **Uneven steps.** Narrow horizontal value axes with long labels go from overlapping text to uneven steps (1M-scale at 320px: `0, 1,000,000, 3,000,000`). Same for narrow log x axes.
4. **`customValues`.** Colliding `axisLabel.customValues` labels on a value axis are now thinned.
5. **Hidden ticks.** ECharts hides the major tick of each hidden label (`syncLabelIgnoreToMajorTicks`); split lines stay; `minorTick.show` keeps every major tick.
6. **Which labels survive.** Streamlit's `outerBoundsMode: "same"` double pass plus ECharts 6.1's `suggestIgnore` sort keeps 4 labels at 310px where 5 fit. No overlaps; optional upstream issue.
7. **E2E font timing (low risk).** If the new test flakes, check whether Source Sans was loaded when ECharts measured.

## 8. QA decision (Phase 4)

User-visible chart rendering change, but tiny (one theme key on three axis types, ECharts' own feature). The Phase 1 repro rerun gives a before/after diff over 20+ variants. Run a scoped `/qa-testing-feature` pass focused on narrow time/value/log charts, user opt-outs, and light/dark theme switching.

## 9. Validation commands

```bash
PYTEST_ADDOPTS='-k narrow_time_axis' make run-e2e-test e2e_playwright/st_echarts_chart_test.py   # red first
cd frontend && yarn test lib/src/components/elements/EChartsChart/CustomTheme.test.ts
make frontend-fast
PYTEST_ADDOPTS='-k narrow_time_axis' make run-e2e-test e2e_playwright/st_echarts_chart_test.py   # green
make run-e2e-test st_echarts_chart_test.py
make check
```

On darwin, failures that are only "Missing snapshot" are expected.

## 10. Follow-ups (out of scope)

- Remove the dead `angleAxis`/`radiusAxis`/`parallelAxis`/`singleAxis` theme keys, their comments, the JSDoc mention and the "non-cartesian axes" test in a separate cleanup PR.
- Optional upstream ECharts issue about the `suggestIgnore` sort under `outerBoundsMode` two-pass layout.
