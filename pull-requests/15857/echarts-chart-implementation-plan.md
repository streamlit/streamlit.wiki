# Implementation Plan: Native Apache ECharts Support (`st.echarts_chart`)

> Research + planning artifact. **No code was written.** This plan is meant to be handed to an
> implementation agent that also has the two specs
> (`specs/2026-07-06-echarts-chart/product-spec.md`, `.../tech-spec.md`). It adds concrete
> codebase citations (file paths + line ranges) for every pattern to mirror.
>
> Branch: `lukasmasuch/newport-beach`. Base: `develop`. Feature is **additive** (no flag).

---

## 1. Summary of feature requirements

Add `st.echarts_chart` — a native, themed, selection-aware Apache ECharts chart command that
mirrors `st.plotly_chart` as closely as possible.

**Public API** (product spec §API):

```python
st.echarts_chart(
    options: Mapping[str, Any] | str | EChartsCompatible,  # dict, JSON string, or pyecharts chart
    *,
    width: "stretch" | "content" | int = "stretch",
    height: "content" | "stretch" | int = "content",     # "content" → 400px (ECharts has no intrinsic height)
    theme: Literal["streamlit"] | None = "streamlit",
    key: str | int | None = None,
    on_select: Literal["ignore", "rerun"] | Callable[..., None] = "ignore",
    selection_mode: SelectionMode | Iterable[SelectionMode] = ("points", "box", "lasso"),
    renderer: Literal["canvas", "svg"] = "canvas",
) -> DeltaGenerator | EChartsState
```

Key behaviors:
- **Options input**: Python `dict`, a JSON `str`, or a duck-typed `pyecharts` chart (has
  `.dump_options()`). `pyecharts` is **not** a Streamlit dependency (imported only if the user passes such an object; actually detected via duck typing, never imported).
- **JSON-only in v1**: no JS function values. Non-serializable / JS-callback input → helpful
  `StreamlitAPIException`. `allow_nan=False`, **no** `default=str` blanket fallback.
- **DataFrames in `dataset.source`**: convert dataframe-like sources to JSON records + set
  `dataset.dimensions` from column order when the user didn't set it (like `st.vega_lite_chart`).
- **Theming (frontend only)**: build an ECharts theme *object* from the Emotion theme and pass to
  `echarts.init(dom, themeObject, …)` **only** when `theme="streamlit"`; plus a light,
  non-destructive `applyStreamlitOptionDefaults` pass. User's explicit option values always win.
  `theme=None` → untouched options + ECharts default theme.
- **Selections**: `on_select`/`selection_mode` exactly like Plotly. `points` via ECharts `click`,
  `box`/`lasso` via `brush` + `brushSelected`/`brushEnd`. Returns `EChartsState` (mirrors `PlotlyState`).
- **Element ID**: computed **only when selections active** (Vega-Lite pattern, not Plotly's
  always-on ID). No key → normalized option payload participates in the ID (data change resets selection).
- **Merge**: `setOption(option, { notMerge: true })` (deterministic full replacement).
- **Theme/renderer are fixed at `init`**: changing either disposes + re-inits the instance.
- **Toolbar**: shared Streamlit chart toolbar (fullscreen + download via `chart.getDataURL`).
- **Sizing**: `width="content"` → 700px (raw options), `height="content"` → 400px; auto-resize via
  resize observer; respect fullscreen dims.
- **Security**: bundle `echarts@^6.1.0` (tooltip XSS fix), no `eval`/CDN, never inject an
  HTML-emitting tooltip formatter under `theme="streamlit"`. Required regression test for tooltip escaping.
- **Accessibility**: under `theme="streamlit"`, default `aria.enabled = true` when the user hasn't set it.

---

## 2. Existing patterns found (with citations)

### 2.1 Backend — `st.plotly_chart` (closest analog)
`lib/streamlit/elements/plotly_chart.py`:
- Imports to mirror: `validate_width`/`validate_height`/`Width`/`Height`/`LayoutConfig` (`elements/lib/layout_utils`) — lines 39-45; `check_widget_policies` — line 46; `compute_and_register_element_id`, `Key`, `to_key` (`elements/lib/utils`) — line 50; `StreamlitAPIException` — line 51; `gather_metrics` — line 54; `register_widget`, `WidgetCallback` — line 56; `AttributeDictionary` — line 57; `current_form_id` — line 38; `get_script_run_ctx` — line 55.
- `SelectionMode` TypeAlias + `_SELECTION_MODES` set — lines 86-87.
- `PlotlySelectionState(TypedDict)` (rich docstring w/ schema) — lines 92-177.
- `PlotlyState(TypedDict)` with `selection: Required[...]` — lines 180-220.
- `PlotlyChartSelectionSerde` (`deserialize` returns empty selection on `None`; `serialize` uses `json.dumps(..., default=str)`) — lines 223-251. **Note:** for ECharts, use a strict serializer (no `default=str`) per tech spec.
- `parse_selection_mode(...)` → `set[proto.SelectionMode.ValueType]` — lines 254-279.
- `_resolve_content_width` / `_resolve_content_height` (inspect figure, else default) — lines 282-373.
- Two `@overload`s: `on_select: Literal["ignore"]` → `DeltaGenerator`; `on_select: Literal["rerun"] | WidgetCallback = "rerun"` → `PlotlyState` — lines 376-413.
- Main method (`@gather_metrics("plotly_chart")`) — lines 415-756:
  - `validate_width(width, allow_content=True)` / `validate_height(...)` — lines 652-653.
  - theme validation (`{"streamlit", None}`) — lines 662-667.
  - `on_select` validation — lines 669-673.
  - `key = to_key(key)`; `is_selection_activated = on_select != "ignore"` — lines 675-676.
  - `check_widget_policies(...)` when selection active — lines 682-689.
  - proto assembly (`theme`, `form_id`, `spec`, `config`) — lines 699-705.
  - `compute_and_register_element_id("plotly_chart", user_key=key, key_as_main_identity=False, dg=self.dg, ...)` — lines 712-724. **Plotly always computes ID** (special case). ECharts must only compute when selections are active (see §5).
  - selection branch: `selection_mode.extend(parse_selection_mode(...))`, `register_widget(..., value_type="string_value")`, `_enqueue(..., layout_config=LayoutConfig(width, height))`, return `widget_state.value` — lines 730-751.
  - display branch: `_enqueue` and return `DeltaGenerator` — lines 753-756.
  - `dg` property — lines 758-761.

### 2.2 Backend — Vega ingestion + Mermaid precedent
- `lib/streamlit/elements/vega_charts.py`: uses `from streamlit import dataframe_util, type_util` (line 37) and `dataframe_util.convert_anything_to_arrow_bytes(...)` for dataset data (lines 366-391, 2441). ECharts differs: convert dataframe → **JSON records** (not Arrow) and inline into `dataset.source`.
- `lib/streamlit/elements/mermaid_chart.py` (lines 29-92): `MermaidChartMixin.mermaid_chart` is **not** a proto element — it renders via a markdown fence (`self.dg._markdown(...)`). So Mermaid is *not* the backend model; it is the **frontend** lazy-JS precedent (see §2.7). Use `plotly_chart` as the backend model.
- Dataframe utilities (`lib/streamlit/dataframe_util.py`): `is_dataframe_like(obj)` — line 311; `convert_anything_to_pandas_df(...)` — line 559; `convert_pandas_df_to_data_format(...)` — line 1518. For `dataset.source`: `convert_anything_to_pandas_df(df)` then produce records (e.g. `df.to_dict(orient="records")`) with strict NaN handling; column order from `df.columns` → `dataset.dimensions`.
- `type_util` (`lib/streamlit/type_util.py`): `type_util.is_type(obj, "matplotlib.figure.Figure")` pattern (used in plotly_chart line 691) — use analogous duck-typing for pyecharts (`hasattr(options, "dump_options") and callable(...)`), **without importing pyecharts**.

### 2.3 Element ID computation
`lib/streamlit/elements/lib/utils.py`, `compute_and_register_element_id(...)` — lines 181-262.
- `key_as_main_identity: bool | set[str]` semantics — lines 223-243: when a `user_key` is set and `key_as_main_identity` is a **set**, only the whitelisted kwargs are hashed (lines 239-241). With no key, all kwargs participate. This is exactly what the tech spec wants: `key_as_main_identity={"selection_mode", "renderer"}` so that with a key the identity is stable across data changes, and without a key the normalized `spec` participates (data change → new widget → selection reset).

### 2.4 DeltaGenerator registration + `st` export
- `lib/streamlit/delta_generator.py`: imports `MermaidChartMixin` (line 74), `PlotlyMixin` (line 77); mixins listed in the `DeltaGenerator` base-class list — `MermaidChartMixin` (line 221), `PlotlyMixin` (line 228). Add `EChartsMixin` import + registration alongside (alphabetical-ish; place `EChartsChartMixin`/`EChartsMixin` near the other chart mixins).
- `lib/streamlit/__init__.py`: `plotly_chart = _main.plotly_chart` (line 240); `e`-cluster of exports (lines 207-215: `divider`, `download_button`, `expander`, `feedback`, `empty`, `error`, `exception`). Add `echarts_chart = _main.echarts_chart` in this vicinity.

### 2.5 Protobuf
- `proto/streamlit/proto/PlotlyChart.proto` (lines 19-46): field layout to mirror (`theme`, `id`, `selection_mode`, `form_id`, `spec`; enum `SelectionMode { POINTS=0; BOX=1; LASSO=2; }`).
- `proto/streamlit/proto/Element.proto`:
  - imports block — lines 19-76 (add `import "streamlit/proto/EChartsChart.proto";` alphabetically, e.g. between `DownloadButton` (36) and `Empty` (37)).
  - `oneof type { ... }` — lines 91-148; last entry `Pagination pagination = 66;` (line 146) with `// Next ID: 67` (line 147). **Next free index = 67.** Add `EChartsChart echarts_chart = 67;` and bump the comment to `// Next ID: 68`.
  - `reserved 3, 9, 10, 11, 17;` — line 150 (unchanged).
- `make protobuf` regenerates Python + TS bindings (see `proto/streamlit/proto/AGENTS.md`).

### 2.6 Frontend — `PlotlyChart` component family
`frontend/lib/src/components/elements/PlotlyChart/`:
- `PlotlyChart.tsx` (lines 89-535):
  - Imports/hooks to mirror: `ElementFullscreenContext` (31), `withFullScreenWrapper` (32), `FormClearHelper` (33), `useCalculatedDimensions` (34), `useEmotionTheme` (35), `useRequiredContext` (36).
  - `const theme = useEmotionTheme()` (96); `useRequiredContext(ElementFullscreenContext)` → `{ expanded, width, height, expand, collapse }` (97-103); `useCalculatedDimensions([], 0)` → `{ height, elementRef }` (105-106).
  - Spec parse memo (`JSON.parse(element.spec)`, keyed on `element.id, element.spec`) — lines 111-123.
  - Element-state restore via `widgetMgr.getElementState<...>(element.id, "figure")` — lines 129-136. (ECharts display-only charts should **not** depend on this; only restore brush state when `element.id` is populated — see tech spec.)
  - `isSelectionActivated` / per-mode booleans from `element.selectionMode` — lines 139-148.
  - Resize/dimension recompute — lines 307-345 (respect `isFullScreen` → `fullScreenHeight`).
  - `handleSelectionCallback` memoized on `element.id` (not `element`) — lines 350-358; `resetSelectionsCallback` — 403-419.
  - `FormClearHelper.manageFormClearListener(...)` effect (only when `formId` + selection active), disconnect on cleanup — lines 421-445.
  - `onInitialized`/`onUpdate` → `widgetMgr.setElementState(element.id, "figure", figure)` — lines 523-531.
  - `PlotlyChartWidthCheck` returns `null` until width known (avoids mis-rendering) — lines 537-548. **Directly relevant**: ECharts must not `init` into a zero-sized container.
  - `withFullScreenWrapper(...)` + `memo(...)` export — lines 550-553.
- `CustomTheme.tsx` (lines 1-458): theme mapping reference.
  - `applyStreamlitThemeTemplateLayout(layout, theme)` builds a big theme object from `genericFonts.bodyFont`/`headingFont`, `colors.headingColor`/`bodyText`/`bgColor`/`borderColor`/`transparent`, `getGray30/70/90`, `fontSizes`, `theme.spacing`, `theme.fontWeights` — lines 39-208. This is the template for `buildStreamlitEChartsTheme`.
  - `layoutWithThemeDefaults(layout, theme)` fills defaults only where user didn't set them (`layout.paper_bgcolor || default`) — lines 432-457. Template for `applyStreamlitOptionDefaults` (non-destructive fill).
  - Category/sequential/diverging color replacement (placeholder approach) — lines 219-395. **ECharts does NOT need this**: pass `color: theme.colors.chartCategoricalColors` and `visualMap.inRange.color` from `chartSequentialColors` directly in the theme object.
- `utils.ts` (lines 1-428): selection serialization reference.
  - `handleSelection(...)` builds `{ selection: { points, point_indices, box, lasso } }`, snake-cases keys via `keysToSnakeCase`, compares to `widgetMgr.getStringValue(element)` and only calls `widgetMgr.setStringValue(element, json, { fromUi: true }, fragmentId)` on change — lines 216-333 (no-op skip at 322-332).
  - `sendEmptySelection(...)` — lines 342-362.
  - `handleClickEvent(...)` for click-based selection — lines 374-427.
- `styled-components.ts` — `StyledPlotlyChartContainer` (`height: 100%`) — lines 19-21. Template for `StyledEChartsChartContainer` + `StyledEChartsError`.

### 2.7 Frontend — lazy-loaded JS charting precedent (`MermaidChart.tsx`)
`frontend/lib/src/components/shared/StreamlitMarkdown/MermaidChart.tsx` (lines 1-674):
- **Lazy import of a heavy JS lib** inside an effect: `const mermaidModule = await import("mermaid")` — line 455. ECharts: `const echarts = await import("echarts")` inside the component (component itself is `lazy()`-imported, so ECharts lands in the `EChartsChart` chunk).
- Theme config derived from Emotion theme (`getMermaidThemeConfig(theme)` incl. `darkMode`, `fontFamily`, palettes) — lines 229-399; re-init when theme config key changes — lines 460-475. (Analogous to ECharts theme-object build + re-init on theme change.)
- Skeleton loading state (`SquareSkeleton`, `aria-busy`) — lines 595-613.
- Error render path — lines 615-633.
- Shared **Toolbar** (`~lib/components/shared/Toolbar/Toolbar` → `Toolbar` + `ToolbarAction`) with fullscreen expand/collapse + download — lines 643-659; download-as-PNG handler (`canvas.toDataURL`, `scale = 2`) — lines 541-593. ECharts download uses `chart.getDataURL({ pixelRatio: 2 })` instead.
- `withFullScreenWrapper(...)` export — lines 672-673.
- Toolbar component files: `frontend/lib/src/components/shared/Toolbar/Toolbar.tsx` (+ `styled-components.ts`).

### 2.8 Frontend registration (`ElementNodeRenderer.tsx`)
`frontend/lib/src/components/core/Block/ElementNodeRenderer.tsx`:
- Proto TS imports (from `@streamlit/protobuf`): `PlotlyChart as PlotlyChartProto` (55), `VegaLiteChart as VegaLiteChartProto` (68). Add `EChartsChart as EChartsChartProto`.
- Lazy import: `const PlotlyChart = lazy(() => import("~lib/components/elements/PlotlyChart/PlotlyChart"))` — lines 129-131. Add analogous `EChartsChart` lazy import.
- `case "plotlyChart":` render branch with `<ElementContainer config={ElementContainerConfig.LARGE_ELEMENT}>` and `key={plotlyProto.id}` — lines 1094-1108.
- `case "vegaLiteChart":` uses `key={vegaLiteProto.id || undefined}` — **only sets key when it's a widget** (lines 749-762). **ECharts should follow this** (`key={echartsProto.id || undefined}`) because display-only charts intentionally have no ID.
- New branch: `case "echartsChart": { const echartsProto = node.element.echartsChart as EChartsChartProto; ... <EChartsChart key={echartsProto.id || undefined} element={echartsProto} {...widgetProps} /> }`.

### 2.9 Frontend — Vega selection hook (`useEChartsSelections` template)
`frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaLiteSelections.ts` (lines 57-186):
- `DEBOUNCE_TIME_MS = 150` (line 32); `debounce(...)` around writes (71).
- Read current widget state via `widgetMgr.getStringValue(widgetInfo)`, compare with `isEqual`, skip no-op, else `widgetMgr.setStringValue(widgetInfo, json, { fromUi: true }, fragmentId)` — lines 105-132.
- `onFormCleared()` writes an empty selection — lines 157-183.
- View-state restore on remount via `widgetMgr.getElementState`/`setElementState` — lines 77-92, 140-150. (For ECharts, restore is re-dispatching persisted `brush` areas; only for widget charts with an ID.)
- `WidgetInfo` / `WidgetStateManager` from `~lib/WidgetStateManager` (line 24).

### 2.10 Theme helpers (`frontend/lib/src/theme/getColors.ts`)
- `getGray70` — lines 218-222; `getGray30` — 224-228; `getGray90` — 230-234; `getBlue80` — 236-240.
- `hasLightBackgroundColor(theme)` — lines 71-73 (drive ECharts `darkMode`).
- `chartCategoricalColors` / `chartSequentialColors` / `chartDivergingColors` live on `theme.colors` — lines 100-102 (config overrides `theme.chartCategoricalColors`/`chartSequentialColors` already flow into these). Fonts via `theme.genericFonts.bodyFont` / `headingFont`; sizes via `theme.fontSizes`; `convertRemToPx` from `~lib/theme/utils` (used in Plotly CustomTheme line 29).

### 2.11 Tests
- Python unit: `lib/tests/streamlit/elements/plotly_chart_test.py` — `DeltaGeneratorTestCase`, `self.get_delta_from_queue().new_element.plotly_chart`, `parameterized`/`pytest.raises` (lines 34-80). New file mirrors this.
- Typing: `lib/tests/streamlit/typing/plotly_chart_types.py` — `assert_type` inside `if TYPE_CHECKING:`, importing `PlotlyMixin`/`PlotlyState` from the module, `plotly_chart = PlotlyMixin().plotly_chart` (lines 27-247). New file mirrors this.
- Element mocks: `lib/tests/streamlit/element_mocks.py` — plotly widget entry (`on_select="rerun"`, lines 128-129), plotly non-widget entry (`on_select="ignore"`, lines 234-235), mermaid entry (251-252). Add both widget + non-widget ECharts entries.
- E2E: `e2e_playwright/st_plotly_chart.py` (+ `_test.py`) as structural reference (lines 1-70+). Run via `make run-e2e-test st_echarts_chart_test.py`.
- New-feature checklist / ordering: `wiki/new-feature-guide.md` (lines 15-38).

---

## 3. Files to create or modify (exhaustive)

### 3.1 Protobuf
| File | Action | Contents |
|------|--------|----------|
| `proto/streamlit/proto/EChartsChart.proto` | **create** | New message per tech spec §Protobuf: `spec=1`, `theme=2`, `id=3`, `repeated SelectionMode selection_mode=4`, `form_id=5`, `Renderer renderer=6`; enums `SelectionMode { POINTS=0; BOX=1; LASSO=2; }` and `Renderer { CANVAS=0; SVG=1; }`. **No** `width`/`height` fields. Copy the Apache license header from `PlotlyChart.proto`. |
| `proto/streamlit/proto/Element.proto` | modify | Add `import "streamlit/proto/EChartsChart.proto";` (near line 36-37); add `EChartsChart echarts_chart = 67;` to the `oneof type` (after line 146); bump `// Next ID: 67` → `// Next ID: 68` (line 147). |
| (generated) `lib/streamlit/proto/EChartsChart_pb2.py(i)`, `Element_pb2.py(i)`, `frontend/lib/src/proto.d.ts` / `@streamlit/protobuf` bindings | regenerate | Produced by `make protobuf`; do not hand-edit. |

### 3.2 Backend (Python)
| File | Action | Contents |
|------|--------|----------|
| `lib/streamlit/elements/echarts_chart.py` | **create** | `EChartsMixin` + `echarts_chart` (2 overloads + impl), `EChartsSelectionState`/`EChartsState` TypedDicts, `EChartsChartSelectionSerde`, `_parse_selection_mode` helper, `EChartsCompatible` Protocol, `_normalize_options`, strict JSON serializer, `dataset.source` dataframe conversion, `_resolve_content_width`/`_resolve_content_height`. See §4 for details. |
| `lib/streamlit/delta_generator.py` | modify | Import `EChartsMixin` (near line 74/77) and add it to the `DeltaGenerator` mixin list (near line 221/228). |
| `lib/streamlit/__init__.py` | modify | Add `echarts_chart = _main.echarts_chart` (near lines 207-215). |
| `lib/streamlit/elements/lib/streamlit_echarts_theme.py` | **do NOT create** | Per repo rule (`lib/streamlit/AGENTS.md` → Theming/Layout), all theming is in the frontend. Backend only forwards the `theme` string. (Contrast Plotly, which pre-configures a Python theme via `configure_streamlit_plotly_theme()` at import — **do not** replicate for ECharts.) |

### 3.3 Frontend (TypeScript) — `frontend/lib/src/components/elements/EChartsChart/`
| File | Action | Contents |
|------|--------|----------|
| `EChartsChart.tsx` | **create** | Lazy-loaded component. Parse `element.spec`; hold `echarts` instance in a ref; `echarts.init(dom, themeArg, { renderer, width, height })` (themeArg only when `element.theme === "streamlit"`); `setOption(option, { notMerge: true })`; init only when container has positive dims; dispose+recreate on renderer/theme change; skip no-op `setOption`; resize via `useCalculatedDimensions`/observer; shared Toolbar (fullscreen + download `getDataURL({ pixelRatio: 2 })`); dispose on unmount; error boundary → `StyledEChartsError`; wrap in `withFullScreenWrapper` + `memo`. **Import full bundle: `import * as echarts from "echarts"`** (dynamic import so it lands in this chunk). |
| `CustomTheme.ts` | **create** | `buildStreamlitEChartsTheme(emotionTheme)` (theme object for `echarts.init`) + `applyStreamlitOptionDefaults(option, emotionTheme)` (non-destructive fill of `grid.containLabel`, `visualMap`/`dataZoom` colors, `aria.enabled`, etc., only when absent). Uses `getGray30/70/90`, `chartCategoricalColors`, `chartSequentialColors`, `genericFonts`, `headingColor`, `bgColor`, `borderColor`, `hasLightBackgroundColor` → `darkMode`. |
| `useEChartsSelections.ts` | **create** | Hook analogous to `useVegaLiteSelections`. Binds `click` (points), `brush`+`toolbox.feature.brush` (box/lasso), `brushSelected`/`brushEnd` (event-ordering guard → 1 write/gesture), debounce ~150ms, no-op skip, `setStringValue({fromUi:true})`, double-click + form-clear reset, restore persisted brush areas when `element.id` set. |
| `styled-components.ts` | **create** | `StyledEChartsChartContainer` (`height: 100%`), `StyledEChartsError`. |
| `EChartsChart.test.tsx` | **create** | See §6. |
| `CustomTheme.test.ts` | **create** | See §6. |
| `useEChartsSelections.test.ts` | **create** | See §6. |

### 3.4 Frontend registration + deps
| File | Action | Contents |
|------|--------|----------|
| `frontend/lib/src/components/core/Block/ElementNodeRenderer.tsx` | modify | Import `EChartsChart as EChartsChartProto` from `@streamlit/protobuf` (near line 68); add `const EChartsChart = lazy(() => import("~lib/components/elements/EChartsChart/EChartsChart"))` (near line 129); add `case "echartsChart":` render branch (mirror plotly branch 1094-1108 but with `key={echartsProto.id || undefined}` like vega branch 749-762). |
| `frontend/lib/package.json` | modify | Add `"echarts": "^6.1.0"` to `dependencies` (line 38+; alphabetical). Cite the GitHub Security Advisory (tooltip XSS, `series.type="lines"`, fixed in 6.1.0) in a comment/PR description. Confirm `6.1.0` is on npm `latest` (given). |
| `frontend/lib/package.json` types | verify | ECharts ships its own TS types (`echarts` package), so no `@types/echarts` needed. |
| `frontend/app/vite.config.ts` | verify (likely no change) | ECharts lives in the lazily-imported `EChartsChart` chunk automatically. Only touch if a `manualChunks`/optimizeDeps entry is needed (the mermaid lodash note at line 150 is unrelated). |

### 3.5 Tests
| File | Action |
|------|--------|
| `lib/tests/streamlit/elements/echarts_chart_test.py` | **create** — §6.1 |
| `lib/tests/streamlit/typing/echarts_chart_types.py` | **create** — §6.2 |
| `lib/tests/streamlit/element_mocks.py` | modify — add widget + non-widget ECharts entries |
| `frontend/lib/src/components/elements/EChartsChart/EChartsChart.test.tsx` | **create** — §6.3 |
| `frontend/lib/src/components/elements/EChartsChart/CustomTheme.test.ts` | **create** — §6.3 |
| `frontend/lib/src/components/elements/EChartsChart/useEChartsSelections.test.ts` | **create** — §6.3 |
| `e2e_playwright/st_echarts_chart.py` | **create** — §6.5 app script |
| `e2e_playwright/st_echarts_chart_test.py` | **create** — §6.5 playwright test |

### 3.6 Docs / exports
| File | Action |
|------|--------|
| `lib/streamlit/__init__.py` | already listed (export `echarts_chart`). |
| API docstring | full Numpydoc in the `echarts_chart` method (Parameters + Examples, `Returns` describing `EChartsState`), following `plotly_chart`'s docstring style and `lib/streamlit/AGENTS.md` docstring rules. |
| Website docs (external repo) | out of scope for this PR's code, but note: new API reference page + charts overview entry + tutorial (product spec Checklist). |

---

## 4. Backend design detail (`echarts_chart.py`)

Mirror `plotly_chart.py` structure. Key differences called out.

```
SelectionMode: TypeAlias = Literal["lasso", "points", "box"]
_SELECTION_MODES: Final[set[SelectionMode]] = {"lasso", "points", "box"}
_DEFAULT_CONTENT_WIDTH = 700     # ECharts has no intrinsic width
_DEFAULT_CONTENT_HEIGHT = 400    # ECharts has no intrinsic height

class EChartsCompatible(Protocol):
    def dump_options(self) -> str: ...

class EChartsSelectionState(TypedDict, total=False):
    points: Required[list[dict[str, Any]]]
    point_indices: Required[list[int]]
    box: Required[list[dict[str, Any]]]
    lasso: Required[list[dict[str, Any]]]

class EChartsState(TypedDict, total=False):
    selection: Required[EChartsSelectionState]
```

**Serde** (`EChartsChartSelectionSerde`): `deserialize(None)` returns
`{"selection": {"points": [], "point_indices": [], "box": [], "lasso": []}}` wrapped in
`AttributeDictionary`; `serialize` uses `json.dumps(...)` (do NOT need `default=str` — state is already JSON-clean). Mirror `PlotlyChartSelectionSerde` (plotly_chart.py 223-251).

**`_parse_selection_mode`**: identical shape to `parse_selection_mode` (plotly_chart.py 254-279), mapping to `EChartsChartProto.SelectionMode.{POINTS,BOX,LASSO}`.

**`_normalize_options(options) -> dict`** (the core new logic; product spec §Options input, tech spec §Backend step 3):
1. If `Mapping` → `copy.deepcopy` before mutation.
2. If `str` → `json.loads` (wrap in try/except → helpful `StreamlitAPIException` re: JSON-only v1).
3. If has callable `dump_options` (duck-typed pyecharts, no import) → call, then `json.loads` (same try/except; if a `--x_x--` `JsCode` sentinel or bare `function`/`=>` token is present, name JS callbacks as the unsupported cause).
4. Else → `StreamlitAPIException`.
5. **`dataset.source` dataframes**: walk `option["dataset"]` (dict *or* list of dicts); for each `source` that `dataframe_util.is_dataframe_like(...)`, convert via `dataframe_util.convert_anything_to_pandas_df(...)` → JSON records; set sibling `dimensions` from column order when absent. Keep it recursive/defensive.
6. **Strict serialization**: `json.dumps(option, allow_nan=False)` with **no** `default=str`. Normalize known dataframe-derived scalar types (e.g. numpy/pandas timestamps) *before* dumping; any remaining non-serializable object / NaN / Inf raises a helpful `StreamlitAPIException` (JS callbacks / non-JSON values not supported in v1). Store the resulting string in `proto.spec`.

**Validation** (Fail Fast): `validate_width(width, allow_content=True)`, `validate_height(height, allow_content=True)`; `theme in {"streamlit", None}`; `renderer in {"canvas", "svg"}`; `on_select in {"ignore","rerun"} or callable`; `_parse_selection_mode(selection_mode)` validates modes.

**Proto assembly + ID** (tech spec §Backend step 4, mirrors plotly 699-724 but ID gated):
- Always set `proto.spec`, `proto.theme = theme or ""`, `proto.renderer = CANVAS/SVG`.
- `is_selection_activated = on_select != "ignore"`.
- **Only when `is_selection_activated`**: `proto.form_id = current_form_id(self.dg)`; compute
  `proto.id = compute_and_register_element_id("echarts_chart", user_key=key,
  key_as_main_identity={"selection_mode", "renderer"}, dg=self.dg, spec=proto.spec,
  selection_mode=selection_mode, theme=theme, renderer=renderer, width=width, height=height)`;
  `proto.selection_mode.extend(_parse_selection_mode(...))`; `register_widget(proto.id, ...,
  value_type="string_value")`; `_enqueue("echarts_chart", proto, layout_config=LayoutConfig(final_width, final_height))`; return `widget_state.value`.
- **When `on_select="ignore"`**: leave `proto.id`/`form_id` empty; `_enqueue(...)`; return `DeltaGenerator`.
  - **Open point (tech spec §Reruns):** if display-only charts visibly replay entry animations on remount (fullscreen/tabs/expanders/unrelated reruns), fall back to computing a **stable non-widget ID for all charts** (Plotly-style, plotly 709-724). Decide during e2e validation.

**Content sizing**: `_resolve_content_width`/`_resolve_content_height` — for pyecharts objects, prefer the chart's own width/height when discoverable; otherwise 700 / 400. Mirror plotly 282-373. (Backend only resolves the `"content"` default value; actual layout is frontend.)

**Metrics + `dg` property**: `@gather_metrics("echarts_chart")` on the impl; `dg` property (plotly 758-761).

---

## 5. Frontend design detail

### 5.1 `EChartsChart.tsx`
- Props `{ element: EChartsChartProto, widgetMgr, disabled, fragmentId, disableFullscreenMode }` (mirror PlotlyChart 80-95).
- `useEmotionTheme()`, `useRequiredContext(ElementFullscreenContext)`, `useCalculatedDimensions([], 0)`; a `PlotlyChartWidthCheck`-style guard so we **never init into a 0-width container** (PlotlyChart 537-548).
- Parse `element.spec` memoized on the **spec string** (not `element.id`, which is empty for display charts) — contrast PlotlyChart 111-123.
- Instance lifecycle in a ref:
  - `init` once with `themeArg` = `buildStreamlitEChartsTheme(theme)` when `element.theme === "streamlit"`, else `undefined`; `{ renderer: element.renderer === SVG ? "svg" : "canvas" }`.
  - `setOption(applyStreamlitOptionDefaults(userOption, theme), { notMerge: true })`; skip if prepared option unchanged (avoid animation replay).
  - On **renderer or theme change**: `dispose()` + re-`init` + reset option/selection memo; then re-`setOption`; re-dispatch persisted brush areas if a widget.
  - Resize: `chart.resize()` on dimension change; fullscreen dims from context.
  - Unmount: `chart.dispose()` + remove listeners.
- Toolbar: reuse `Toolbar`/`ToolbarAction` (`~lib/components/shared/Toolbar/Toolbar`), download via `chart.getDataURL({ pixelRatio: 2 })` (MermaidChart 643-659 for structure).
- Error: try/catch around `setOption` → render `StyledEChartsError` (like MermaidChart 615-633), don't throw.
- Loading skeleton before ECharts chunk resolves (Suspense fallback is handled by the `lazy()` boundary in ElementNodeRenderer; optionally a `SquareSkeleton` while dims are 0).
- Export: `memo(withFullScreenWrapper(EChartsChartWidthCheck))` (PlotlyChart 550-553).

### 5.2 `CustomTheme.ts`
- `buildStreamlitEChartsTheme(theme)` → object with `color: theme.colors.chartCategoricalColors`, `backgroundColor: "transparent"`, `darkMode: !hasLightBackgroundColor(theme)`, `textStyle` (`genericFonts.bodyFont`, `getGray70`, `convertRemToPx(fontSizes.*)`), `title.textStyle`/`subtextStyle` (`headingFont`, `colors.headingColor`), `legend.textStyle`, `tooltip` (`backgroundColor: colors.bgColor`, `borderColor: colors.borderColor`, text color), per-axis defaults (`categoryAxis`/`valueAxis`/`logAxis`/`timeAxis` → `axisLine`/`axisTick`/`axisLabel`/`splitLine` from `getGray30`/`getGray70`), `visualMap.inRange.color` from `chartSequentialColors`, plus `dataZoom`/`brush`/`toolbox.iconStyle`. Model on `applyStreamlitThemeTemplateLayout` (Plotly CustomTheme 39-208).
- `applyStreamlitOptionDefaults(option, theme)` → non-destructive fill (like `layoutWithThemeDefaults`, Plotly CustomTheme 432-457): set `grid.containLabel`, `aria.enabled = true`, `visualMap`/`dataZoom` colors **only when the user hasn't set them**. **Never** inject a tooltip/label `formatter` or change `tooltip.renderMode` (security requirement).
- Both run **only** when `theme === "streamlit"`.

### 5.3 `useEChartsSelections.ts` (model: `useVegaLiteSelections`)
- Input: `element` (`selectionMode`, `id`, `formId`), `widgetMgr`, `fragmentId`, and the chart instance.
- **Points**: `chart.on("click", handler)` → build `{ component_type, series_type, series_index, series_name, data_index, name, value, data }`; update `points` + `point_indices`.
- **Box/Lasso**: merge default `brush` + `toolbox.feature.brush` (only if absent), enable `rect`/`polygon` per mode; `chart.on("brushSelected", …)` (→ resolve `params.batch[].selected` to points/indices) and `chart.on("brushEnd", …)` (→ convert pixel ranges via `chart.convertFromPixel(...)` to axis coords; store `box`/`lasso` as `{x, y, grid_index}`; fall back to raw pixels + `coordinate_system` marker).
- **Event-ordering guard**: cache latest batch + latest areas, emit exactly one widget update per gesture; empty batch/areas → empty selection.
- Debounce ~150ms; compare with current `widgetMgr.getStringValue(...)`; skip no-ops; `widgetMgr.setStringValue(widgetInfo, json, { fromUi: true }, fragmentId)`.
- **Reset**: double-click + `FormClearHelper.manageFormClearListener` → `chart.dispatchAction({ type: "brush", areas: [] })` + write empty selection.
- **Restore**: when `element.id` set, re-dispatch persisted brush areas on remount/fullscreen **and after each `setOption({ notMerge: true })`**.
- **Display-only** (`on_select="ignore"`, no `element.id`): bind no handlers, emit nothing.
- Shared JSON contract with the Python serde (like `VegaLiteState`/`PlotlyState`).

---

## 6. Test strategy

### 6.1 Python unit (`lib/tests/streamlit/elements/echarts_chart_test.py`)
Use `DeltaGeneratorTestCase` + `self.get_delta_from_queue().new_element.echarts_chart` (plotly test 34-80).
- dict input → `spec` is valid JSON, `theme`/`renderer` set, no `id` (display-only).
- JSON-string input → parsed into `spec`.
- pyecharts duck-typed input via a **fake** object exposing `dump_options()` returning JSON.
- `dataset.source` dataframe (pandas; polars/pyarrow behind `@pytest.mark.require_integration`, imported inside the test per `lib/tests/AGENTS.md`) → records + `dimensions` from columns.
- non-serializable / JS-callback input (bare `function(){}` in a JSON string, `--x_x--` sentinel, a lambda in a dict, NaN/Inf) → `StreamlitAPIException` with a helpful message; assert arbitrary objects are **not** silently stringified (anti-regression: no `default=str`).
- validation errors for `theme`, `renderer`, `on_select`, `selection_mode`.
- proto fields correct incl. `renderer` (canvas default vs svg).
- selection serde round-trip; `deserialize(None)` → empty selection.
- **No ID** when `on_select="ignore"`; **ID present** + changes when `selection_mode`/`renderer` change (and with no key, when `spec` changes); stable when a `key` is given and only data changes.

### 6.2 Typing (`lib/tests/streamlit/typing/echarts_chart_types.py`)
Mirror `plotly_chart_types.py` (27-247): all inside `if TYPE_CHECKING:`, `echarts_chart = EChartsMixin().echarts_chart`. `assert_type(echarts_chart(opts, on_select="ignore"), DeltaGenerator)` and `assert_type(echarts_chart(opts, on_select="rerun"), EChartsState)`; callable → `EChartsState`; invalid `theme`/`renderer`/`selection_mode` marked `# type: ignore[call-overload]`.

### 6.3 Frontend unit (Vitest + RTL)
- `EChartsChart.test.tsx`: `setOption`/`resize`/`dispose` lifecycle (**mock `echarts.init`**); display-only works with empty proto `id`; theme/renderer change recreates the instance; no-op `setOption` skipped; error render path. **Security regression (required):** a tooltip/label containing `"<img src=x onerror=alert(1)>"` renders as **escaped text** under `theme="streamlit"` and does not execute; assert `applyStreamlitOptionDefaults` never adds an HTML formatter / changes `renderMode`.
- `CustomTheme.test.ts`: theme-object maps Emotion colors/fonts; `applyStreamlitOptionDefaults` fills gaps but **user option values survive**; `aria.enabled` defaulted only when unset; nothing applied when `theme=None`.
- `useEChartsSelections.test.ts`: `click` → point widget state; `brushSelected`+`brushEnd` in **both orderings** → single box/lasso update; brush clear → empty; no-op skip on `setStringValue`; form-clear reset; display-only binds no handlers.
- Follow `frontend/AGENTS.md` RTL guidance (positive + negative assertions).

### 6.4 (covered above) Security regression — required in both frontend unit **and** e2e.

### 6.5 E2E (`e2e_playwright/st_echarts_chart.py` + `_test.py`)
Aggregate scenarios (E2E is expensive): basic bar + mixed (dataZoom) chart; light/dark theme snapshots (`themed_app`); custom colors not overwritten; width/height + fullscreen; `on_select="rerun"` point/box/lasso selection driving `st.write`; SVG renderer; pyecharts object; download toolbar; **tooltip-escaping security regression**; **remount/state-persistence** (unrelated widget rerun, tabs, expander — confirm display-only charts don't replay entry animations and active selections restore). Also: `key` → `st-key-<key>` CSS class; widget identity stable with `key`. Run: `make run-e2e-test st_echarts_chart_test.py` (rebuild FE first with `make frontend-fast`). Add ECharts entries to `element_mocks.py`.

---

## 7. Implementation steps in order (per `wiki/new-feature-guide.md`)

1. **Protobuf**: create `EChartsChart.proto`; wire into `Element.proto` (`echarts_chart = 67`, import, bump Next ID). Run `make protobuf`.
2. **Backend**: create `elements/echarts_chart.py` (`EChartsMixin`, TypedDicts, serde, `_normalize_options`, dataframe ingestion, ID gating); register mixin in `delta_generator.py`; export in `__init__.py`.
3. **Python unit tests** + typing test + `element_mocks.py` entries. Run `uv run pytest lib/tests/streamlit/elements/echarts_chart_test.py`.
4. **Frontend**: add `echarts@^6.1.0` to `frontend/lib/package.json`; create `EChartsChart/` component, `CustomTheme.ts`, `useEChartsSelections.ts`, `styled-components.ts`; register lazy import + `case "echartsChart"` in `ElementNodeRenderer.tsx`.
5. **Vitest tests**: `EChartsChart.test.tsx`, `CustomTheme.test.ts`, `useEChartsSelections.test.ts` (incl. security regression).
6. **E2E**: `st_echarts_chart.py` + `_test.py`; `make frontend-fast` then `make run-e2e-test st_echarts_chart_test.py`. Use remount scenarios to **decide the display-only ID question** (§4 open point).
7. **Docstring** for the public method (Numpydoc).
8. `make autofix` then `make check` (add `E2E_CHECK=true` if desired).

---

## 8. Key decisions & trade-offs

- **Theming as an init-theme object (not placeholder replacement).** ECharts has first-class `echarts.init(dom, themeObject)`, so build the object in `CustomTheme.ts` and let the option passed to `setOption` sit on top; `applyStreamlitOptionDefaults` fills only absent keys. Cleaner than Plotly's color-placeholder string replacement (Plotly CustomTheme 219-395) and lets explicit user values always win. Trade-off: theme is fixed at `init`, so dark/light toggle requires dispose + re-init (brief flash / possible entry-animation replay) — accepted (theme toggles are rare).
- **Selections via click (points) + brush (box/lasso).** Uses ECharts `click` rather than mutating every series' `selectedMode` → does not modify the user's option and works for chart types without a `select` state. Trade-off: no built-in selected/faded visual state in v1.
- **`notMerge: true`.** Deterministic full replacement (Streamlit "same inputs → same UI"), matching Plotly re-render from full spec. `replace_merge`/`universalTransition` deferred. Consequence: full replacement clears drawn brush areas, so persisted brush must be re-dispatched after each `setOption`.
- **No `width`/`height` in the proto.** Element sizing uses the standard element-container config (`LayoutConfig` + `HeightConfig`/`WidthConfig`), same as other charts; `"content"` defaults resolve to 700×400 for raw options (400 height because ECharts has no intrinsic height).
- **ID only when selections active.** Follows Vega-Lite (`key={id || undefined}`, ElementNodeRenderer 749-762), not Plotly's always-on ID. No-key selection charts fold the normalized `spec` into the ID (data change → selection reset). `key_as_main_identity={"selection_mode","renderer"}` keeps identity stable across data changes when a key is provided. **Watch item:** may need to switch to Plotly-style always-on ID if display-only remounts replay animations (validate via e2e).
- **JSON-only serialization with `allow_nan=False`, no `default=str`.** Prevents silent stringification of JS callbacks/arbitrary objects and NaN/Inf; forces a helpful error instead — the security/consistency posture shared with Plotly/Vega.
- **Full ECharts bundle, lazy-loaded.** `import * as echarts from "echarts"` in a `lazy()` component chunk (like mermaid's dynamic import, MermaidChart 455). Tree-shaking is impossible for arbitrary runtime option objects; lazy loading keeps the initial app bundle unaffected (wheel size grows once).
- **No backend theme module.** Unlike Plotly's `configure_streamlit_plotly_theme()` import-time call (plotly_chart 47-69), ECharts does all theming in the frontend per repo rule.

---

## 9. Open questions / risks

1. **Display-only remount animation replay (primary risk).** Tech/product specs leave this as a validate-then-decide item: if unrelated reruns / fullscreen / tabs / expanders remount display-only charts and replay entry animations, switch from "ID only when selection active" to a **stable non-widget ID for all charts** (Plotly special-case, plotly_chart 709-724). Requires e2e evidence before finalizing §4.
2. **`echarts@6.1.0` availability + advisory.** Given as released on npm `latest` and containing the tooltip XSS fix. Implementation must still confirm and cite the GitHub Security Advisory. Fallback: pin the specific patched `6.0.x` if a patched `6.1.x` were unavailable (not expected).
3. **`dataset.source` conversion fidelity.** Need robust handling of datetimes / NaN / mixed dtypes when producing JSON records with `allow_nan=False` (normalize before dump). Determine exact record shape ECharts expects (array-of-objects vs array-of-arrays + `dimensions`); spec says preserve column order via `dimensions`.
4. **Brush pixel→axis conversion.** `chart.convertFromPixel` needs a valid coordinate system; charts without cartesian coords (pie/gauge/graph) must fall back gracefully (raw pixels + `coordinate_system` marker) without throwing.
5. **`point_indices` semantics.** Reliable only for single-series charts (ECharts `data_index` is series-local); documented in the schema. Ensure docstring + tests communicate `points[].series_index`/`series_name` for multi-series disambiguation.
6. **`brushSelected`/`brushEnd` ordering.** Must be covered by the event-ordering guard (one write/gesture) and tested in both orderings.
7. **pyecharts `dump_options()` JS output.** Emits raw, unquoted `function(){…}` → cryptic `JSONDecodeError`; the try/except must produce a helpful "JS callbacks unsupported in v1" message (detect `--x_x--`/`function`/`=>`).
8. **Bundle/wheel size.** One-time on-disk growth from bundling full ECharts; acceptable per product spec, but verify the chunk is truly lazy (not pulled into the initial bundle) after `make frontend-fast`.
9. **Docstring examples' `.. output::` URLs** are placeholders until docs apps exist (website docs are a separate follow-up).
```
