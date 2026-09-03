# Implementation plan: Streamlit #8765 (`lusaka-v1`)

**Issue:** [streamlit/streamlit#8765](https://github.com/streamlit/streamlit/issues/8765) — `st.altair_chart(..., on_select="rerun")` duplicates Altair `binding_radio` / `binding_select` widgets and empties `transform_filter`.

**Branch:** already on `lukasmasuch/lusaka-v1`. Do **not** rename it. (If this work started from `develop`, the branch would have been `fix/altair-bind-selection-encodings`; that does not apply here.)

**Do not implement in this step.** This file is the implementation plan only.

Authoritative research for this run: `work-tmp/8765-research.md`.

---

## Bug summary and reproduction notes

When selections are enabled (`on_select="rerun"` or a callback), Streamlit's frontend preprocessor `prepareSpecForSelections` injects every top-level chart encoding onto **every** point param that lacks `encodings`. Altair widget bindings already project via `fields` (e.g. `fields: ["Origin"]`) and have **no** `encodings`. After injection, Vega-Lite unions `fields` + `encodings` and clones `bind` onto each projected item:

- Duplicate radio/select widgets (one per encoding, not one per field).
- `transform_filter` requires every projected field to match. A scalar `value: "USA"` is applied to Origin **and** Miles_per_Gallon **and** Horsepower, so no points remain.

The issue repro uses **two** point params and `selection_mode="single"`:

```python
input_dropdown = alt.binding_radio(
    options=df.Origin.unique().tolist(),
    labels=df.Origin.unique().tolist(),
    name="Region: ",
)
single_selection = alt.selection_point(name="single", toggle=False)
selection = alt.selection_point(
    name="og_select",
    fields=["Origin"],
    bind=input_dropdown,
    value=df.Origin.unique().tolist()[0],
    toggle=False,
)
chart = (
    alt.Chart(...)
    .mark_point()
    .encode(
        x="Miles_per_Gallon:Q",
        y="Horsepower:Q",
        color=alt.condition(single_selection, "Origin:N", alt.value("lightgray")),
    )
    .transform_filter(selection)
    .add_params(single_selection, selection)
)
st.altair_chart(chart, on_select="rerun", selection_mode="single")
```

**Reproduction notes (confirmed on current `develop` / this workspace):**

- Python does **not** rewrite `params`. `_prepare_vega_lite_spec` / `_vega_lite_chart` only set autosize, stabilize JSON, and copy selection **names** into `vega_lite_proto.selection_mode`. Mutation happens only on the frontend when `selectionMode.length > 0`.
- `selection_mode="single"` does **not** protect `og_select`. `prepareSpecForSelections` rewrites every point param, not only names in `selectionMode`.
- With `on_select="ignore"` (`selectionMode === []`), `prepareSpecForSelections` is skipped and the chart is correct (one Region radio, points visible).
- Same injection also breaks default-highlight charts that set `fields` + scalar `value` ([#10308](https://github.com/streamlit/streamlit/issues/10308)); the fields-guard should fix both.

**Out of scope / non-fixes:**

- Do **not** remove encodings injection entirely. Unprojected `selection_point()` (neither `fields` nor `encodings`) must still become Vega-Lite PointSelection, not IndexSelection (`_vgsid_`). See [altair#3285](https://github.com/altair-viz/altair/issues/3285) and the comment in `prepareSpecForSelections`.
- Do **not** limit mutation to param names in `selectionMode`. That would hide this exact repro (`selection_mode="single"`) and still break `on_select="rerun"` with default `selection_mode=None` (all params) whenever the bind param itself is selected.

---

## Root cause

**File:** `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaElementPreprocessor.ts`

**Gate** (`generateSpec`):

```317:319:frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaElementPreprocessor.ts
  if (selectionMode.length > 0) {
    prepareSpecForSelections(spec)
  }
```

**Bug** (`prepareSpecForSelections`): encodings are injected whenever a point param lacks `encodings`, even if it already has `fields`:

```193:205:frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaElementPreprocessor.ts
      if (
        param.select.type === "point" &&
        !("encodings" in param.select) &&
        isNullOrUndefined(param.select.encodings)
      ) {
        // If encodings are not specified by the user, we add all the encodings from
        // the chart to the selection parameter. This is required so that points
        // selections are correctly resolved to a PointSelection and not an IndexSelection:
        // https://github.com/altair-viz/altair/issues/3285#issuecomment-1858860696
        param.select.encodings = Object.keys(
          spec.encoding as Record<string, unknown>
        )
      }
```

Vega-Lite already treats a param as projected when **either** `fields` **or** `encodings` is set (`frontend/node_modules/vega-lite/src/compile/selection/project.ts`, comment: “If no explicit projection (either fields or encodings) is specified, set some defaults.”). Streamlit only checks `encodings`.

Keep shorthand `"point"` → `{ type: "point" }` conversion above this block (lines 169–181). After conversion, an unprojected shorthand still has neither `encodings` nor `fields`, so injection still runs for altair#3285.

---

## Relevant existing patterns found in the codebase

### Frontend preprocessor (the fix site)

- `prepareSpecForSelections` is not exported. Tests go through `useVegaElementPreprocessor` via `renderHook` from `~lib/components/shared/ElementFullscreen/testUtils`, same as the rest of `useVegaElementPreprocessor.test.ts`.
- `describe("selection mode parameter preparation")` already covers:
  - `"adds all chart encodings to shorthand point selections"` — shorthand `"point"` becomes `{ type: "point", encodings: ["x", "y"] }`. **Must keep passing** (altair#3285).
  - `"preserves user-specified encodings on point selections"` — `{ type: "point", encodings: ["x"] }` is left alone.
  - `"converts shorthand interval selections without adding encodings"`.
  - `"does not transform params when selectionMode is empty"` — `prepareSpecForSelections` is skipped; shorthand stays `"point"`.
- There are **no** existing `fields` or `bind` cases. `SelectParam` in the test file does not mention them.
- Tests inspect the processed `spec.params` object. They do not currently call Vega-Lite `compile()`. `vega-lite` 6.4.3 is already a dependency of `@streamlit/lib` (`frontend/lib/package.json`). `Metric.test.tsx` already imports types from `"vega-lite"`.

### Python (do not change)

- `lib/streamlit/elements/vega_charts.py` docs already tell authors to set `fields` **or** `encodings` for consistent `on_select` output (altair_chart docstring around the `on_select` / `selection_mode` parameters). The preprocessor currently ignores `fields`.
- `_prepare_vega_lite_spec` does not touch `params`. `_parse_selection_mode` only extracts param **names** into the proto. `lib/tests/streamlit/elements/vega_charts_test.py` (`test_altair_on_select`, `test_respects_selection_mode_parameter`) covers that wiring. No Python test change is required.

### E2E

- `e2e_playwright/st_altair_chart_basic_select.py` + `_test.py`: click/interval selections with `on_select="rerun"`. Uses `get_vega_graphics_document`, `get_element_by_key`, `expect_prefixed_markdown`, and canvas click helpers. **No bindings.** Do **not** append bind charts here: the app is already large (cars / movies / iowa_electricity), existing tests index charts with `.nth()`, and every extra mark would load on every test in that file.
- `test_point_selection_scatter_chart_displays_selection_text` already asserts a PointSelection payload (`Origin`, `Horsepower`, `Miles_per_Gallon`) rather than `_vgsid_`. That is the existing altair#3285 E2E guard; cite it, do not duplicate.
- `e2e_playwright/st_altair_chart_multiview_select.py`: dedicated selection app with `key=` and `get_element_by_key` — prefer this locator style over `.nth()`.
- `e2e_playwright/st_altair_chart_title.py`: small dedicated app + test pair. Same pattern for a focused bug.
- E2E AGENTS.md: no external URLs; prefer keys over index; one aggregated scenario over many micro-tests; never `uv run pytest` on `e2e_playwright` (use `make run-e2e-test`).
- Vega bind widgets are native HTML inside the Vega-embed container (`input[type=radio]` / `<select>`), labeled with the Altair bind `name` (e.g. `"Region: "`). Duplicate injection repeats that label once per encoding.

### Optional `bind` skip

Altair does **not** auto-add `fields` when `bind` is set. A Vega-Lite param with `bind` and neither `fields` nor `encodings` is possible and would still get encodings injection. Altair’s documented widget-binding examples (and #8765) always set `fields`. **Do not add a `bind` skip** unless a real product case shows up during implementation; the fields-guard is the agreed fix.

---

## List of files to create or modify

| Action | Path |
|---|---|
| **Modify** | `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaElementPreprocessor.ts` |
| **Modify** | `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaElementPreprocessor.test.ts` |
| **Create** | `e2e_playwright/st_altair_chart_selection_bindings.py` |
| **Create** | `e2e_playwright/st_altair_chart_selection_bindings_test.py` |

Do **not** modify `lib/streamlit/elements/vega_charts.py`, Python unit tests, or `st_altair_chart_basic_select.py`.

---

## Implementation steps in order

### 1. Guard encodings injection on `fields` (the fix)

In `prepareSpecForSelections`, inject encodings only when the point param has **neither** `encodings` **nor** `fields`. Keep the existing `encodings` check style (`"encodings" in` + `isNullOrUndefined`) and add the same pair for `fields`. Do not refactor the encodings check while touching it.

Exact condition (replace the current `if` at lines 193–197):

```ts
      if (
        param.select.type === "point" &&
        !("encodings" in param.select) &&
        isNullOrUndefined(param.select.encodings) &&
        !("fields" in param.select) &&
        isNullOrUndefined(param.select.fields)
      ) {
```

Also:

1. Update the JSDoc on `prepareSpecForSelections` (“automatically adding encodings (if missing)”) so it says encodings are added only for **unprojected** point selections (neither `encodings` nor `fields`).
2. Update the inline comment above the assignment so it still cites altair#3285 **and** states that params which already project via `fields` (including Altair widget binds) must be left alone.
3. Optionally add `fields?: string[]` on the `VegaLiteParam["select"]` object type (currently only `encodings?: string[]` is named; `fields` already fits `[key: string]: unknown`). Not required for the runtime fix.
4. Keep shorthand `"interval"` / `"point"` → `{ type }` conversion unchanged.
5. Do **not** filter params by `selectionMode` names.
6. Do **not** skip params solely because they have `bind`.

### 2. Frontend unit tests

Stay inside `describe("selection mode parameter preparation")`. Reuse `renderWithParams`. Extend `SelectParam` so tests can pass `fields`, `bind`, and `value`:

```ts
    type SelectParam = {
      name: string
      select?:
        | string
        | {
            type?: string
            encodings?: string[]
            fields?: string[]
            [key: string]: unknown
          }
      bind?: unknown
      value?: unknown
    }
```

Add these cases (names are the intended `it(...)` titles):

| Test name | Setup (`selectionMode` default `["point"]` unless noted) | Assert |
|---|---|---|
| `does not add encodings to point selections that already specify fields` | `{ name: "pt", select: { type: "point", fields: ["Origin"] } }` | `select` equals `{ type: "point", fields: ["Origin"] }`; `encodings` is absent |
| `does not add encodings to point selections with fields and a radio bind` | `#8765` shape: `select: { type: "point", fields: ["Origin"], toggle: false }`, `bind: { input: "radio", options: ["USA", "Europe", "Japan"], name: "Region: " }`, `value: "USA"` | `fields` preserved; `encodings` absent; `bind` unchanged |
| `does not add encodings when fields and a scalar value are set` | `#10308` shape: `select: { type: "point", fields: ["index"] }`, `value: 3` | `fields` preserved; `encodings` absent |
| existing `adds all chart encodings to shorthand point selections` | `{ name: "pt", select: "point" }` | still `{ type: "point", encodings: ["x", "y"] }` |
| existing `preserves user-specified encodings on point selections` | `encodings: ["x"]` | unchanged |
| existing `does not transform params when selectionMode is empty` | shorthand `"point"`, `selectionMode: []` | still `"point"` |

For the radio-bind test, also compile the **processed** spec with Vega-Lite (already a lib dependency) and assert **one** radio bind signal — that is the user-visible symptom, stronger than inspecting `select` alone:

```ts
import { compile } from "vega-lite"
import type { TopLevelSpec } from "vega-lite"

const compiled = compile(result.current.spec as unknown as TopLevelSpec)
const radioBinds = (compiled.spec.signals ?? []).filter(
  signal =>
    signal.bind !== undefined &&
    typeof signal.bind === "object" &&
    "input" in signal.bind &&
    signal.bind.input === "radio"
)
expect(radioBinds).toHaveLength(1)
```

`renderWithParams` currently returns only `params`. Either return the full processed spec for this case, or add a small `renderSpecWithParams` helper next to it. If `compile()` fails because `generateSpec` injects Streamlit theme/config, keep the `select` assertions (they are sufficient for the contract) and drop the compile check rather than weakening the fields-guard.

Positive + negative (frontend AGENTS.md): when asserting encodings were added for shorthand, also assert they were **not** added when `fields` is present.

### 3. E2E app + tests (issue repro)

Create a **small dedicated** pair rather than extending `st_altair_chart_basic_select.py`.

**App:** `e2e_playwright/st_altair_chart_selection_bindings.py`

- Local `pandas.DataFrame` with `Origin`, `Miles_per_Gallon`, `Horsepower` (a few rows per origin: USA / Europe / Japan). Do **not** use `vega_datasets` or `data.cars.url` (E2E AGENTS.md: no external URLs).
- Build the issue chart: `binding_radio` on `fields=["Origin"]`, `value="USA"`, `toggle=False`, `transform_filter`, plus a second `selection_point(name="single")` for color.
- Render **three** charts with `width="stretch"` and stable keys (not `use_container_width`):
  1. `key="bind_radio_ignore"` — same chart, `on_select="ignore"` (control; already works today).
  2. `key="bind_radio_rerun"` — same chart, `on_select="rerun"`, `selection_mode="single"` (**exact issue repro**).
  3. `key="bind_select_rerun"` — same data/encodings/filter, but `alt.binding_select(...)` instead of radio, `on_select="rerun"`, `selection_mode="single"`.
- Bind `name="Region: "` so the label is unique and easy to count.
- Keep the app short: no forms/fragments/callbacks (those are already covered by `st_altair_chart_basic_select.py`).

**Test:** `e2e_playwright/st_altair_chart_selection_bindings_test.py`

Match style of `st_altair_chart_multiview_select_test.py` / `st_altair_chart_title_test.py`: Apache header, `get_element_by_key`, `get_vega_graphics_document`, `expect`, no `.nth()` on a global chart list.

Prefer **two aggregated tests** (E2E AGENTS.md: expensive, don’t micro-test):

1. `test_binding_radio_not_duplicated_with_on_select`
   - Locate ignore + rerun charts via `get_element_by_key`.
   - `expect(get_vega_graphics_document(chart)).to_be_visible()` for both.
   - **Must not happen:** duplicate Region controls.
     - `expect(chart.get_by_text("Region:")).to_have_count(1)` on **both** charts.
     - `expect(chart.get_by_role("radio")).to_have_count(3)` (USA / Europe / Japan), not 9.
   - Click the Europe radio on the rerun chart (Vega client-side filter; `og_select` is not in `selection_mode`, so no Streamlit rerun is required).
   - After click: still one `"Region:"`, still three radios, graphics-document still visible.
   - Snapshot the rerun chart (element, not full page) as `st_altair_chart_selection_bindings-radio_on_select_rerun`. This is what catches an empty plot if widget counts somehow pass. Keep the chart short (&lt; 640px). Ignore missing-snapshot failures locally; CI updates via `make update-snapshots`.

2. `test_binding_select_not_duplicated_with_on_select`
   - One `"Region:"` label and one `get_by_role("combobox")` / `<select>` on `bind_select_rerun`.
   - Graphics-document visible.
   - Optional: change the select value and assert the control count is still 1.

Do **not** add a third E2E for click-without-fields PointSelection; `st_altair_chart_basic_select_test.py::test_point_selection_scatter_chart_displays_selection_text` already requires `Origin` / `Horsepower` / `Miles_per_Gallon` in the payload. Run that file as a regression after the frontend change.

Do **not** add a dedicated #10308 E2E unless the unit test is insufficient; the fields-guard is the same branch.

### 4. Verification commands

Frontend unit (from `frontend/`):

```bash
cd frontend
yarn test lib/src/components/elements/ArrowVegaLiteChart/useVegaElementPreprocessor.test.ts
yarn test -t "selection mode parameter preparation" lib/src/components/elements/ArrowVegaLiteChart/useVegaElementPreprocessor.test.ts
```

After the TS change, rebuild frontend assets before E2E:

```bash
make frontend-fast
```

E2E (never `uv run pytest` on `e2e_playwright` from the repo root; the Makefile target is the supported path):

```bash
make run-e2e-test e2e_playwright/st_altair_chart_selection_bindings_test.py
```

Regression for altair#3285 / unprojected click selection:

```bash
make run-e2e-test e2e_playwright/st_altair_chart_basic_select_test.py::test_point_selection_scatter_chart_displays_selection_text
```

Optional debug:

```bash
make debug-e2e-test e2e_playwright/st_altair_chart_selection_bindings_test.py
```

---

## Test strategy

### Unit

- **New:** fields-only, fields+radio bind (#8765), fields+scalar value (#10308).
- **Existing, must stay green:** shorthand encodings injection; user encodings preserved; empty `selectionMode` skips transformation; interval shorthand does not get encodings.
- **How verified:** Vitest through the hook, inspecting `spec.params[].select`. Bind case additionally compiles with `vega-lite` and expects a single radio signal when practical.
- **Not in unit tests:** DOM widget clicks, Streamlit rerun, Python proto.

### E2E

- **Repro scenario:** radio bind + `transform_filter` + `on_select="rerun"` + `selection_mode="single"` → exactly one Region control, three radios, visible chart (snapshot), changing the radio does not spawn extra widgets.
- **Control:** same chart with `on_select="ignore"` → also one Region control (proves ignore is unchanged and gives a baseline widget count).
- **Sister case:** `binding_select` + `on_select="rerun"` → one combobox.
- **Regression (existing file):** unprojected `selection_point()` + `on_select="rerun"` still returns data fields, not only `_vgsid_`.
- **How verified:** Playwright `expect` on bind labels/roles + `get_vega_graphics_document` + one snapshot of the failing chart. Widget counts are the deterministic signal; the snapshot catches an empty plot.

### What this does not test

- Limiting rewrite to `selectionMode` names (we are not doing that).
- Removing encodings injection (we are not doing that).
- Python-side spec mutation (none exists).

---

## Whether Phase 4 QA is warranted

**Yes. User-visible UI / widget / interaction.**

Symptoms are duplicate Vega bind radios/selects and an empty scatter plot when `on_select` is enabled. That is not a localized backend-only change.

After the fix, QA should exercise:

1. Altair `binding_radio` + `transform_filter` with `on_select="ignore"` (one Region control, points visible).
2. Same chart with `on_select="rerun"` and `selection_mode="single"` (issue repro): still one Region control, points visible, changing the radio filters points.
3. `binding_select` with `on_select="rerun"` (one dropdown, points visible).
4. Click `selection_point()` **without** `fields`/`encodings` and `on_select="rerun"`: selection payload still includes encoded data fields, not only `_vgsid_` (do not regress altair#3285 / #8302).
5. Optional: #10308-style bar chart with `fields=["index"]` and a default `value` still highlights the intended bar once `on_select="rerun"` is on.
)
