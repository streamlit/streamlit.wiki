# `st.echarts_chart` — Spec compliance verification

Verification of the implementation against
`specs/2026-07-06-echarts-chart/product-spec.md` and `tech-spec.md`.

## Requirements coverage

| Spec requirement | Status | Notes |
|---|---|---|
| `st.echarts_chart(options, *, width, height, theme, key, on_select, selection_mode, renderer)` API | ✅ | `lib/streamlit/elements/echarts_chart.py`, mirrors `plotly_chart`. Two `@overload`s for the return type. |
| `options` accepts dict / JSON str / pyecharts (duck-typed `dump_options`) | ✅ | `_normalize_options`. pyecharts detected via duck typing, never imported. |
| JSON-only (no JS callbacks); helpful error on JS/`JsCode`/non-serializable | ✅ | `_loads_json_option` + `_serialize_options` (`allow_nan=False`, no `default=str`). `--x_x--`/`function`/`=>` detection names JS callbacks. |
| `dataset.source` dataframe → JSON records + `dimensions` from column order | ✅ | `_convert_dataset_sources` (dict or list of datasets) via `dataframe_util`. |
| `theme="streamlit"` (default) / `None` | ✅ | Frontend theming only (`CustomTheme.ts`); backend forwards the string. |
| Streamlit theming: categorical/sequential palettes, fonts, transparent bg, gray axes, interaction components, dark mode | ✅ | `buildStreamlitEChartsTheme` (init-theme object) + `applyStreamlitOptionDefaults` (non-destructive). |
| User's explicit option values always win | ✅ | Theme sits under the option; defaults only fill absent keys. |
| Dark/light re-theme (no rerun) → dispose + re-init | ✅ | `themeArg` memo + init effect keyed on `themeArg`/renderer. |
| Selections: `on_select` `ignore`/`rerun`/callable; `selection_mode` points/box/lasso | ✅ | `useEChartsSelections`: click (points) + brush (box/lasso), `brushSelected`/`brushEnd` with an event-ordering guard. |
| `EChartsState` mirrors `PlotlyState` (`points`, `point_indices`, `box`, `lasso`) | ✅ | TypedDicts + `EChartsChartSelectionSerde`; `deserialize(None)` → empty selection. |
| Selection state read-only; not settable via Session State | ✅ | Serde-based widget state, same as Plotly/Vega. |
| Sizing: width default `stretch`, `content` → 700; height `content` → 400; auto-resize | ✅ | `_resolve_content_width/height` (pyecharts own dims when available); resize observer via `useCalculatedDimensions`. |
| `notMerge: true` full replacement; skip no-op setOption on reruns | ✅ | setOption effect with `appliedOptionRef` no-op guard. |
| Toolbar: fullscreen + download PNG (`getDataURL({pixelRatio:2})`) | ✅ | Shared `Toolbar`/`ToolbarAction`; `withFullScreenWrapper`. |
| Loading skeleton (`aria-busy`) + styled runtime error (no crash) | ✅ | `aria-busy` from `hasRendered`; try/catch → `StyledEChartsError`. |
| Accessibility: `aria.enabled=true` default under `streamlit` theme (only if unset) | ✅ | `applyStreamlitOptionDefaults`. |
| Security: bundle `echarts@^6.1.0` (tooltip XSS fix); never inject HTML tooltip formatter / change `renderMode` | ✅ | `frontend/lib/package.json` `"echarts": "^6.1.0"`; defaults never touch `tooltip.formatter`/`renderMode`. FE + e2e regression tests. |
| Protobuf `EChartsChart` (spec/theme/id/selection_mode/form_id/renderer), no width/height | ✅ | `proto/streamlit/proto/EChartsChart.proto`; `Element.echarts_chart = 67`. |
| ID only when selections active; `key_as_main_identity={selection_mode, renderer}` | ✅ | Vega-Lite pattern (see divergence 1). |
| Lazy-loaded full ECharts bundle | ✅ | `lazy(() => import("…/EChartsChart"))`; `import * as echarts from "echarts"`. |
| `st` namespace export + `gather_metrics` | ✅ | `__init__.py`; `@gather_metrics("echarts_chart")`. |
| Tests: Python unit, typing, FE unit (incl. tooltip-XSS regression), e2e | ✅ | 60 py / 32 FE / 11 e2e passing; typing via mypy. |

## Deliberate divergences / decisions

1. **Display-only charts have no element ID (Vega-Lite pattern).** Per tech spec §Backend
   step 4, the ID is computed only when `on_select != "ignore"`. Consequence: the promised
   `st-key-<key>` CSS class is emitted only for selection-enabled charts, **exactly matching
   `st.vega_lite_chart`** (whose docstring makes the same promise and has the same behavior).
   The tech spec frames switching to a Plotly-style always-on ID as a *conditional* follow-up
   ("if those paths commonly remount display-only charts and produce visible animation replay").
   E2E validation (unrelated reruns, expander, fullscreen) found **no** entry-animation replay
   or errors on the common paths, so the condition to switch was not met. Recorded as a possible
   follow-up in the PR description.

2. **`selection_mode` validated on every call (Fail Fast).** Validated up front regardless of
   `on_select`, so an invalid mode errors even for display-only charts. Stricter than Plotly's
   lazy validation; matches the tech spec's Fail-Fast validation list.

3. **DataFrame→records via `df.to_json(orient="records", date_format="iso")`.** Cleanly
   normalizes datetimes (ISO), NaN/NaT (`null`), and numpy scalars to JSON-native values before
   the strict `json.dumps(allow_nan=False)`.

4. **Added `st.echarts_chart` to the developing-with-streamlit API reference** so
   `test_api_reference_doc_covers_public_api` passes (doc/API sync check).

## Test results (local)

- Python unit: `lib/tests/streamlit/elements/echarts_chart_test.py` → 60 passed, 1 skipped (Polars integration).
- Frontend unit: `EChartsChart` dir → 32 passed (3 files), incl. tooltip-XSS regression.
- E2E: `st_echarts_chart_test.py` → 11 passed (Chromium), incl. point selection, tooltip-XSS,
  download, fullscreen, light/dark themed snapshots. macOS snapshots are gitignored; Linux
  baselines are generated by CI.
- Types/lint/format/build: `make frontend-types`, `make frontend-lint`, `make frontend-format`,
  `make frontend-fast` all clean; backend mypy + ruff clean.
