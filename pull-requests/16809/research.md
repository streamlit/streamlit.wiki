# Issue #8765 research

**Issue:** [streamlit/streamlit#8765](https://github.com/streamlit/streamlit/issues/8765) — New Selection mode on `st.altair_chart` doesn't work with `binding_radio` and `binding_select`

**Workspace:** `lukasmasuch/lusaka-v1` at `5065ca38f8`, same commit as `origin/develop`.

**Decision: feasible in this repo**

---

## Reproduced?

**Yes**, without a browser. The bug is still present on current `develop`. Existing tests do not cover bind + `on_select`, and the encodings-injection condition has not changed since the selections API shipped in [#8302](https://github.com/streamlit/streamlit/pull/8302) (Streamlit 1.35).

How:

1. Altair 6.2.2 dump of the issue chart (local dataframe, no `vega_datasets`) at `work-tmp/debug/dump_altair_spec_8765.py` → `work-tmp/debug/8765-altair-spec.json`.
2. A copy of `prepareSpecForSelections` + Vega-Lite 6.4.3 `compile()` in `work-tmp/debug/repro_8765_compile.mjs` (`generateSpec` is not exported).
3. Optional Streamlit app (not started): `work-tmp/debug/repro_8765.py`.

Altair emits a single radio bind on `og_select` with `select.fields: ["Origin"]` and **no** `encodings`. Streamlit Python (`_prepare_vega_lite_spec` / `_vega_lite_chart`) does not rewrite params. Mutation happens only on the frontend when `selectionMode.length > 0`.

| `selectionMode` | `og_select.select` | Vega-Lite radio bind signals |
|---|---|---|
| `[]` (`on_select="ignore"`) | `{ type, fields: ["Origin"], toggle }` | 1 (`og_select_Origin`) |
| `["single"]` (`on_select="rerun"`) | same **plus** `encodings: ["color", "x", "y"]` | 3 (`og_select_Origin`, `og_select_Miles_per_Gallon`, `og_select_Horsepower`) |

With `on_select`, compiled `og_select_store` initializes to `values: ["USA", "USA", "USA"]` for Origin + Miles_per_Gallon + Horsepower. `transform_filter` then requires all three to match, so no points remain. The extra radios reuse the Origin options (`USA` / `Europe`), so the chart cannot be recovered from the widgets.

The issue's `selection_mode="single"` does **not** protect `og_select`. `prepareSpecForSelections` runs whenever any selection is activated and rewrites **every** point param, not only names in `selectionMode`.

---

## Root cause

**File:** `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaElementPreprocessor.ts`

**Functions:** `generateSpec` (gate) → `prepareSpecForSelections` (mutation)

```317:319:frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaElementPreprocessor.ts
  if (selectionMode.length > 0) {
    prepareSpecForSelections(spec)
  }
```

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

Injection was added so unprojected click selections (`selection_point()` with neither `fields` nor `encodings`) become Vega-Lite **PointSelection** instead of **IndexSelection** (`_vgsid_`; [altair#3285](https://github.com/altair-viz/altair/issues/3285)). Vega-Lite already treats a param as projected when **either** `fields` **or** `encodings` is set (`frontend/node_modules/vega-lite/src/compile/selection/project.ts`). Streamlit only checks `encodings`, so a bind param that already projects over `fields` still gets every chart encoding (`color`, `x`, `y` for this spec).

Vega-Lite then unions fields + encodings and clones `bind` onto each projected item (`compile/selection/inputs.ts`):

- One radio per projected field (duplicate widgets).
- Tuple update requires every bind signal to be non-null.
- Scalar `value: "USA"` is applied to **all** projections, so the filter is Origin=USA **and** MPG="USA" **and** Horsepower="USA" → empty plot.

This is Streamlit mutating a valid spec, not a Vega-Lite or Altair bug.

Python docs already tell authors to set `fields` or `encodings` for consistent `on_select` output (`lib/streamlit/elements/vega_charts.py`). The preprocessor then adds encodings even when `fields` is already set.

---

## Feasibility

**feasible in this repo** — one frontend condition in `prepareSpecForSelections`; no public API or documented Altair bind behavior should change. The encodings injection remains for unprojected click selections.

Not product: widget bindings are existing Altair behavior that already works with `on_select="ignore"`.

Not upstream: Vega-Lite is compiling the mutated spec correctly.

Not already fixed: preprocessor tests never mention `fields` or `bind`; E2E `st_altair_chart_basic_select.py` has no bindings.

---

## Suggested fix sketch (do not implement)

In `prepareSpecForSelections`, inject encodings only when the point param has **neither** `encodings` **nor** `fields` (same predicate Vega-Lite uses before applying defaults). Keep shorthand `"point"` → `{ type: "point" }` conversion.

Optional extra: skip params that already have `bind`. Not required for this issue (the bind has `fields`), but it would stop the same duplication if someone binds without `fields`.

Do **not** fix this only by limiting mutation to names in `selectionMode`. That would hide the issue's exact repro (`selection_mode="single"`) but still break `on_select="rerun"` with default `selection_mode=None` (all params) and any case where the bind param itself is selected.

Do **not** remove encodings injection entirely: unprojected click selections would regress to IndexSelection (`vgsid`) and break the PointSelection contract from #8302 / altair#3285.

---

## Test ideas

### Frontend unit (`useVegaElementPreprocessor.test.ts`)

Extend `selection mode parameter preparation` (today: shorthand encodings, preserve user encodings, skip empty `selectionMode`; **no `fields` / `bind` cases**):

- Point param with `fields: ["Origin"]` and `bind.input: "radio"`: with `selectionMode` non-empty, `select` must keep `fields` and must **not** gain `encodings`.
- Same spec with `selectionMode: []`: unchanged (existing empty-mode behavior).
- Unprojected `{ name, select: "point" }` still gets `encodings: Object.keys(encoding)` (no regression of altair#3285).
- User `encodings: ["x"]` still preserved.
- Optional: `fields` + scalar `value` (#10308 shape) must not gain encodings.

A compile-level assertion (vega-lite `compile` in the test, or a small helper) that bind+fields yields **one** radio signal is stronger than inspecting `select` alone.

### E2E (`e2e_playwright/`)

- Chart with `binding_radio` / `binding_select` + `transform_filter` + `on_select="rerun"`: exactly one Region control, marks visible for the default Origin, changing the radio filters points.
- Same chart with `on_select="ignore"`: unchanged (no extra radios).
- Click `selection_point()` **without** fields + `on_select="rerun"`: selection payload is data fields, not only `_vgsid_` (guard the original injection).
- Optional: #10308 bar chart with `fields=["index"]` and `value=3` + `on_select="rerun"` highlights the default bar.

---

## Related issues / PRs

| ID | Relation |
|---|---|
| [#8765](https://github.com/streamlit/streamlit/issues/8765) | This bug (open, confirmed P3). |
| [#8302](https://github.com/streamlit/streamlit/pull/8302) | Introduced encodings injection (May 2024). |
| [#9959](https://github.com/streamlit/streamlit/pull/9959) | Moved it into `useVegaElementPreprocessor` unchanged. |
| [altair#3285](https://github.com/altair-viz/altair/issues/3285) | Why injection exists (PointSelection vs IndexSelection). |
| [#10308](https://github.com/streamlit/streamlit/issues/10308) | Same injection. `fields: ["index"]` + `value: 3` gains `encodings: ["x","y","color"]`; compiled store init is `[3, 3]` for index **and** lon, so the default highlight never matches. kmcgrady's "spec looks right" note is consistent with inspecting the Python proto **before** this frontend rewrite. The fields-guard should fix both. |
| [#9905](https://github.com/streamlit/streamlit/issues/9905) | Different: unnamed Altair `param` + spec-stability, not encodings injection. |
| [#9438](https://github.com/streamlit/streamlit/issues/9438) | Different: `pointerover` vs `mouseover`. |

---

## Phase 4 QA

**Yes, user-visible.** Duplicate radios/selects and an empty chart are the reported symptoms. After a fix, QA should exercise bind widgets with and without `on_select`, plus a no-fields click selection so PointSelection output does not regress.
