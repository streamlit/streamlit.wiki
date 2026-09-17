# Implementation plan: #8076 plot size changes on Plotly scroll-zoom

**Issue:** https://github.com/streamlit/streamlit/issues/8076
**Branch:** `lukasmasuch/doha-v1`
**HEAD researched:** `6636d9c99b` (plotly.js 4.1.0, react-plotly.js 4.1.0)
**Phase 1:** feasible (high confidence). User-facing UI bug; **Phase 4 QA is warranted.**

Do not implement in this step. Frontend-only. No backend, protobuf, or `reactPlotlyCompat.ts` changes.

---

## 1. Bug summary and reproduction

When `st.plotly_chart` is used with Plotly `scrollZoom`, the **plot box / axis domain changes while zooming**, instead of only the data range changing. Native Plotly (`fig.show()`) does not do this. Box-zoom inside Streamlit is also fine.

Reporter repro (2024, Streamlit 1.31; still reproduces on current develop):

```python
import streamlit as st
import plotly.express as px
from skimage import data

config = {"scrollZoom": True}
fig = px.imshow(data.astronaut(), binary_format="jpeg", binary_compression_level=0)
st.plotly_chart(fig, config=config)
fig.show(config=config)
```

**Current (plotly.js 4.x) symptoms vs original catastrophic shrink:**

| Case | Behavior on develop HEAD |
|---|---|
| `px.imshow` + default Streamlit theme + 12 wheel ticks | `xaxis.domain` jitters (observed: `0.662393 → 0.660511 → 0.671965 → 0.660511`) |
| Scatter + Streamlit theme | Plot-box shrinks via automargin tick labels |
| `theme=None` or `automargin=False` | Stable |
| Native Plotly `fig.show()` | Stable |

An existing local repro lives at `work-tmp/debug/plotly_scroll_zoom_repro.py` (plus a probe script). E2E must **not** depend on `skimage` (not an e2e extra). Use a small numpy image and explicit `scaleanchor` / `constrain: "domain"` so the test does not rely on `px.imshow` defaults.

Related but **out of scope** (do not conflate):

- [#8882](https://github.com/streamlit/streamlit/issues/8882) / PR [#16052](https://github.com/streamlit/streamlit/pull/16052): 3D camera persistence via `uirevision` / element identity across reruns.
- [#11178](https://github.com/streamlit/streamlit/issues/11178): `go.Image` plot shrinks on fullscreen toggle. Same size-feedback mechanism; fixing React-owned size should help, but do not expand this bug into a fullscreen-image project.

---

## 2. Root cause

`PlotlyChart` is a **fully controlled** `react-plotly.js` figure. Streamlit re-feeds Plotly-computed layout into `Plotly.react` on every scroll-zoom tick.

### Control loop

1. `Plot` is rendered with `data={plotlyFigure.data}` and `layout={plotlyFigure.layout}` (`PlotlyChart.tsx` ~506–508).
2. Wheel zoom fires Plotly `plotly_relayouting` on every tick. `react-plotly.js` `onUpdate` passes `figure` whose `layout` is the **live mutated** `graphDiv.layout` (already includes constrained `xaxis`/`yaxis.domain`, automargin-computed `margin`, and Plotly-reported `width`/`height`).
3. `onUpdate` (~544–548) always does:
   - `widgetMgr.setElementState(element.id, "figure", figure)` (frontend-only remount recovery)
   - `setPlotlyFigure(figure)` (React state = Plotly’s computed figure)
4. Render (~348–362) then overwrites `layout.width` / `layout.height` from the container **without** `autosize: false`, via **setState during render**.
5. `Plotly.react` receives that layout. For `px.imshow`, the spec already has `xaxis.scaleanchor = "y"` and `xaxis`/`yaxis.constrain = "domain"`. Re-applying those constraints **on top of an already-computed domain** jitters `domain`.
6. Streamlit theme amplifies this: `applyStreamlitThemeTemplateLayout` (`CustomTheme.tsx` ~101–155) sets `xaxis.automargin: true`, `yaxis.automargin: true`, and `margin: { l: 0, r: 0 }`. Automargin then mutates margins from tick labels; re-feeding those margins shrinks the scatter plot-box.

`lib/streamlit/elements/plotly_chart.py` is JSON pass-through (`plotly.io.to_json` + `json.dumps(config)`). No backend change.

### Why a previous patch failed

PR [#15035](https://github.com/streamlit/streamlit/pull/15035) / commit `05447233b1` skipped `setPlotlyFigure` for non-selection charts. That broke the controlled-component contract: the next parent render (resize, fullscreen, theme, selection) passed a **stale** `layout` and Plotly reverted zoom. A `latestFigureRef` follow-up then broke `st_plotly_chart_select_test.py`. **Do not reuse that approach.**

---

## 3. Relevant existing patterns

Keep these; the fix should look like surrounding PlotlyChart code.

| Pattern | Where | How this bug should use it |
|---|---|---|
| Helpers in `utils.ts`, tests in `utils.test.ts` | `applyTheming`, `handleSelection`, `parseLassoPath` | Put sanitization here, not inline in the component |
| Figure type | `Figure` from `~lib/util/reactPlotlyCompat` | Same type for helper input/output |
| Frontend-only remount state | `widgetMgr.getElementState` / `setElementState` `(element.id, "figure")` | Keep persisting a figure; persist the **sanitized** one |
| Selection still needs React figure state | `plotlyFigure.layout.dragmode` effect (~464–498); `RESET_SELECTION_TIMEOUT_MS` (~63, ~391–414) | `onUpdate` must still `setPlotlyFigure` with dragmode, selections, `selectedpoints` |
| Theme post-process of a spec | `respectUserFontOnTemplateTraces` in `CustomTheme.tsx` | Same style for optional automargin override on constrained axes |
| Mapbox rewrite before Plotly sees the figure | `migratePlotlyMapboxFigure` | Run sanitization **after** Plotly-originated figures, not on the backend spec |
| RTL + mocked `Plot` | `PlotlyChart.test.tsx`: `MockPlot`, `getLastPlotProps()`, `act(() => lastCallProps.onUpdate?.(...))` | Assert the **next** `layout` passed to `Plot` |
| E2E locators | `data-testid="stPlotlyChart"`; prefer `key` + `get_element_by_key` from `e2e_playwright/shared/app_utils.py` | New scroll-zoom app should use keys, not `.nth(i)` |
| Plotly graph div | `st_plotly_chart_select_test.py` uses `chart.locator(".js-plotly-plot").evaluate(...)` | Read `_fullLayout.xaxis.domain` and `_fullLayout._size` the same way |
| Wheel in Playwright | `st_number_input_test.py`: hover/focus then `app.mouse.wheel(0, -50)` | Hover plot center, then N wheel ticks |
| Chromium-only Plotly interaction | `st_plotly_chart_select_test.py` / dimensions snapshots | Mark scroll-zoom e2e `@pytest.mark.only_browser("chromium")` |
| Do not add charts to the 14-snapshot gallery | `st_plotly_chart.py` + `expect(...).to_have_count(14)` | New focused app/test pair, like dimensions/select |

Frontend conventions to follow (`frontend/AGENTS.md`):

- Event handlers named `handle*` (`handleUpdate`, `handleInitialized`).
- Refs named `*Ref`.
- `setState` updaters must be pure (clone layout; never mutate `figure.layout` — it is Plotly’s live object).
- Do not JSON-clone the full figure on every wheel tick (imshow `data` can be large). Shallow-copy the figure; copy `layout` and only the axis objects you strip.
- Unit tests: from `frontend/`, `yarn test lib/src/components/elements/PlotlyChart/PlotlyChart.test.tsx`.
- E2E: `make run-e2e-test e2e_playwright/st_plotly_chart_scroll_zoom_test.py` (never raw pytest). Need `make frontend-fast` first if the frontend changed.

---

## 4. Chosen approach

Three stacked, targeted changes. (1) and (2) are required; (3) is in-scope for the reporter’s imshow + default theme case.

### 4.1 React owns size

When Streamlit assigns container `width`/`height`, pass `autosize: false`.

Stop treating Plotly-reported `layout.width` / `layout.height` as source of truth in `onUpdate` / `onInitialized`. Overlay Streamlit’s `calculatedWidth` / `calculatedHeight` onto the `Plot` `layout` prop.

This is also the right place to **remove the render-phase `setPlotlyFigure` block** (~348–362). That block violates the “pure render” rule and is part of the size feedback loop (#11178). Derive `plotLayout` with `useMemo` instead.

Keep the `width === -1` tab-loading fallback (that value is truthy, so `PlotlyChartWidthCheck` still mounts). Store last valid width/height in refs (`lastValidWidthRef` / `lastValidHeightRef`), not in the figure.

### 4.2 Persist interaction state without re-feeding computed domains

Still call `setPlotlyFigure` on every `onUpdate` (controlled component; selection/zoom/camera). Before that, run a helper that:

**Adopts (Plotly-owned interaction):** cartesian `range`, `scene.camera`, map/geo view, `dragmode`, `selections`, `selectedpoints`, legend visibility.

**Does not adopt (Plotly-computed, constraint/autosize output):**

- `width` / `height` / `autosize` — restore Streamlit size, force `autosize: false`
- `domain` on any cartesian axis (`xaxis`, `yaxis`, `xaxis2`, …) that has `scaleanchor` or `constrain === "domain"` — delete `domain` on a **copied** axis object so `Plotly.react` recomputes it from constraints + current size instead of compounding the last computed domain
- `margin` when automargin is in play — restore `previousLayout.margin` (theme/user margin) so automargin does not accumulate

**Never delete** `scaleanchor` or `constrain`.

Persist the sanitized figure in `widgetMgr`, and sanitize recovered `getElementState` figures on mount, so remount does not re-introduce computed domain.

Do **not** hold the live figure only in a ref and skip React state. That is the reverted #15035 design.

### 4.3 Optional but recommended: theme automargin on constrained axes only

In `applyStreamlitTheme` (not in the template defaults), after `applyStreamlitThemeTemplateLayout`, if a **layout-level** cartesian axis has `scaleanchor` or `constrain === "domain"`, set that axis `automargin: false`. Layout-level values override template `xaxis`/`yaxis.automargin: true`.

Do **not** change `automargin` for ordinary scatter/line charts. `theme=None` already uses `layoutWithThemeDefaults` and is stable.

---

## 5. Files to create or modify

### Modify

| File | Change |
|---|---|
| `frontend/lib/src/components/elements/PlotlyChart/utils.ts` | Add `sanitizePlotlyFigureForReact` (+ small axis-key helper) |
| `frontend/lib/src/components/elements/PlotlyChart/utils.test.ts` | Unit tests for that helper (this file already mocks `./CustomTheme`; keep sanitization free of that mock) |
| `frontend/lib/src/components/elements/PlotlyChart/PlotlyChart.tsx` | Derived `plotLayout`; sanitize `onInitialized` / `onUpdate`; size refs; drop render-phase setState |
| `frontend/lib/src/components/elements/PlotlyChart/PlotlyChart.test.tsx` | New onUpdate/size tests; update existing “saves figure to widget state on update/initialize” tests (stored figure is sanitized, not identity-equal to the raw Plotly object) |
| `frontend/lib/src/components/elements/PlotlyChart/CustomTheme.tsx` | `suppressAutomarginOnConstrainedAxes`; call from `applyStreamlitTheme` |
| `frontend/lib/src/components/elements/PlotlyChart/CustomTheme.test.tsx` | Constrained axes lose automargin; unconstrained axes keep `automargin: true` |

### Create

| File | Change |
|---|---|
| `e2e_playwright/st_plotly_chart_scroll_zoom.py` | Focused app: imshow+streamlit theme, imshow+`theme=None`, scatter+streamlit theme; all `scrollZoom: True`; stable `key`s; a button that rerenders without changing the figure |
| `e2e_playwright/st_plotly_chart_scroll_zoom_test.py` | Playwright: domain / plot-box tolerances + “zoom actually happened” + zoom survives parent rerender |

### Do not modify

- `lib/streamlit/elements/plotly_chart.py` (pass-through)
- `frontend/lib/src/util/reactPlotlyCompat.ts` (`Figure` / `onUpdate` types already match)
- `e2e_playwright/st_plotly_chart.py` (14-chart snapshot gallery; count assertions)
- `e2e_playwright/st_plotly_chart_select.py` / `_test.py` (must stay green, not be extended)
- Template defaults in `applyStreamlitThemeTemplateLayout` for all charts (`automargin: true` stays the default)

---

## 6. Implementation steps (in order)

### Step 1 — Helper in `utils.ts`

Add (names can be equivalent, but keep them exported for tests):

```ts
export function isCartesianAxisKey(key: string): boolean {
  return /^(x|y)axis\d*$/.test(key)
}

export function sanitizePlotlyFigureForReact(
  figure: PlotlyFigureType,
  ownedSize: { width?: number; height?: number },
  previousLayout?: Partial<Plotly.Layout>
): PlotlyFigureType
```

Behavior:

1. Return a new figure `{ data: figure.data, frames: figure.frames, layout: nextLayout }`. Do not mutate `figure.layout`.
2. `nextLayout = { ...figure.layout, width: ownedSize.width, height: ownedSize.height, autosize: false }`.
3. For each cartesian axis key: if the axis object has `scaleanchor` or `constrain === "domain"`, copy the axis and `delete` `domain` (leave `range`, `scaleanchor`, `constrain`).
4. If `previousLayout?.margin` is defined, set `nextLayout.margin` to that value (do not keep Plotly automargin output).
5. Leave `scene.camera`, map/geo, `selections`, `dragmode`, and `data` as in `figure`.

Tests in `utils.test.ts` (new `describe("sanitizePlotlyFigureForReact")`):

- Constrained imshow-like layout: input domain `[0.66, 1]` is absent on the result; `range` and `scaleanchor` remain.
- Unconstrained scatter: explicit `xaxis.domain` is **preserved**.
- `xaxis2` / `yaxis2` with `constrain: "domain"` also lose `domain`.
- Result `width`/`height` match `ownedSize`, not Plotly’s; `autosize === false`.
- Result `margin` matches `previousLayout.margin` when provided.
- `scene.camera` is copied through.
- Input `figure.layout` is unchanged (live-object safety).
- `data` is the same reference (no deep clone).

### Step 2 — `PlotlyChart.tsx` size overlay and sanitized updates

Imports: add `useRef`; import `sanitizePlotlyFigureForReact`.

**Size:**

- `lastValidWidthRef` / `lastValidHeightRef`.
- When `width !== -1`, write `Math.max(width, MIN_WIDTH)` into the width ref.
- When `chartContainerHeight > 0`, write it into the height ref.
- Fullscreen still overrides both from `ElementFullscreenContext`.
- Fallback when `width === -1` or height is 0: previous ref value, then `plotlyFigure.layout.width` / `DEFAULT_PLOTLY_HEIGHT`.

**Derived layout** (replace render-phase setState ~348–362):

```ts
const plotLayout = useMemo(
  () => ({
    ...plotlyFigure.layout,
    width: calculatedWidth,
    height: calculatedHeight,
    autosize: false as const,
  }),
  [plotlyFigure.layout, calculatedWidth, calculatedHeight]
)
```

Pass `layout={plotLayout}` to `Plot`. Visibility can stay keyed off `plotLayout.width === undefined`.

**Handlers** (follow `handleSelectionCallback` style: `useCallback`, `element.id` in deps):

```ts
onInitialized={handleInitialized}
onUpdate={handleUpdate}
```

Both:

```ts
const sanitized = sanitizePlotlyFigureForReact(
  figure,
  { width: calculatedWidth, height: calculatedHeight },
  plotlyFigure.layout
)
if (element.id) {
  widgetMgr.setElementState(element.id, "figure", sanitized)
}
setPlotlyFigure(sanitized)
```

(`element.id` is always set on current develop; the guard is cheap and matches the identity discussion in #16052.)

**Mount recovery:** if `widgetMgr.getElementState(..., "figure")` exists, pass it through `sanitizePlotlyFigureForReact` after `migratePlotlyMapboxFigure`, using current calculated size.

Do **not** skip `setPlotlyFigure` for non-selection charts.

### Step 3 — Theme automargin override

In `CustomTheme.tsx`, add `suppressAutomarginOnConstrainedAxes(layout: Record<string, unknown>): void` (or keep it unexported and test via `applyStreamlitTheme`).

Call it from `applyStreamlitTheme` after `applyStreamlitThemeTemplateLayout(templateLayout, theme)`.

Walk `layout` keys with the same cartesian-axis regex. If an axis record has `scaleanchor` or `constrain === "domain"`, set `automargin: false` on that layout axis (creates the axis object if needed so it overrides the template).

`applyStreamlitThemeTemplateLayout` tests that expect template `xaxis.automargin: true` **must stay green** — do not change template defaults.

New `applyStreamlitTheme` test: spec with `layout.xaxis.scaleanchor = "y"` and `constrain: "domain"` ends with `layout.xaxis.automargin === false`, while a spec without those fields still inherits template automargin (`layout.template.layout.xaxis.automargin === true` and no layout-level override).

### Step 4 — Component unit tests in `PlotlyChart.test.tsx`

Use existing `renderComponent`, `getLastPlotProps()`, `MockPlot`, `act`.

Add a helper spec (module-level constant, per this file’s style):

```ts
const CONSTRAINED_SPEC = JSON.stringify({
  data: [{ type: "heatmap", z: [[1, 2], [3, 4]] }],
  layout: {
    xaxis: {
      scaleanchor: "y",
      constrain: "domain",
      domain: [0.66, 1],
      range: [-0.5, 1.5],
    },
    yaxis: { constrain: "domain", domain: [0, 0.85], range: [-0.5, 1.5] },
  },
})
```

Cases:

1. **onUpdate with constrained domain does not change Plot `layout` domain.** Render constrained element. `act` `onUpdate` with a figure whose axes include a *different* domain (the jittered one). `getLastPlotProps().layout.xaxis.domain` is `undefined` (or equal to the pre-update React domain, not the Plotly-reported one). `layout.xaxis.range` **does** update. `layout.xaxis.scaleanchor` stays `"y"`.
2. **onUpdate does not adopt Plotly width/height.** `onUpdate` with `layout: { width: 10, height: 10 }`. Next Plot props still have context width `600` and mocked `useCalculatedDimensions` height `450`. `autosize === false`.
3. **onUpdate still persists zoom/selection/camera into React state.** Range, `layout.selections`, `scene.camera`, `dragmode` from the update appear on the next Plot props.
4. **`setElementState` stores the sanitized figure**, not the raw object (update the existing `"saves figure to widget state on update"` and `"saves figure to widget state on initialize"` tests).
5. **Existing tests remain:** fullscreen dimensions (`layout.width === 1000`, `height === 900`), selection clickmode/dragmode, recovered widgetMgr state, toolbar, mapbox migration, form-clear timeout.

Negative assertion: `scaleanchor` is never stripped.

### Step 5 — E2E app and tests

**`e2e_playwright/st_plotly_chart_scroll_zoom.py`**

Copyright header like `st_plotly_chart_dimensions.py`. No `skimage`. Something equivalent to:

```python
import numpy as np
import plotly.express as px
import streamlit as st

img = np.arange(64 * 64, dtype=np.uint8).reshape(64, 64)
config = {"scrollZoom": True}

def _imshow():
    fig = px.imshow(img, color_continuous_scale="gray")
    fig.update_xaxes(scaleanchor="y", constrain="domain")
    fig.update_yaxes(constrain="domain")
    return fig

st.plotly_chart(_imshow(), theme="streamlit", config=config, key="imshow_streamlit")
st.plotly_chart(_imshow(), theme=None, config=config, key="imshow_none")

scatter = px.scatter(x=[1, 10, 100, 1000], y=[1, 2, 3, 4])
st.plotly_chart(scatter, theme="streamlit", config=config, key="scatter_streamlit")

if st.button("Rerun without changing figures"):
    st.write("reran")
```

Keep charts short (`height` ~300) so they stay under the 640px snapshot clip if a snapshot is added later. Prefer metric assertions over snapshots for this bug.

**`e2e_playwright/st_plotly_chart_scroll_zoom_test.py`**

Module helpers (same style as `_check_toolbar_visibility` in `st_plotly_chart_select_test.py`):

```python
def _plotly_div(chart: Locator) -> Locator:
    return chart.locator(".js-plotly-plot")

def _layout_metrics(chart: Locator) -> dict:
    return _plotly_div(chart).evaluate(
        """el => ({
            xDomain: el._fullLayout.xaxis.domain.slice(),
            yDomain: el._fullLayout.yaxis.domain.slice(),
            plotW: el._fullLayout._size.w,
            plotH: el._fullLayout._size.h,
            xRange: el._fullLayout.xaxis.range.slice(),
        })"""
    )
```

Locate charts with `get_element_by_key(app, "imshow_streamlit")` (not `get_by_test_id("stPlotlyChart").nth(0)`).

Scroll-zoom helper: `scroll_into_view_if_needed`, hover, move mouse to plot center, 12× `app.mouse.wheel(0, -80)`. If Chromium does not zoom (range unchanged), fall back to dispatching `WheelEvent` on `.nsewdrag` via `evaluate` (Plotly listens on the plot drag layer).

**Tests (chromium-only):**

1. **imshow + streamlit theme (the reporter case).** After 12 wheel ticks:
   - `xRange` span **decreased** (zoom happened; this is the “must happen” check).
   - `xDomain[0]` / `xDomain[1]` each stay within **0.005** of the pre-zoom values (tight; repro jitter was ~0.01).
   - `plotW` / `plotH` stay within **2px** of pre-zoom.
2. **imshow + `theme=None`.** Same assertions (must not regress the already-stable path).
3. **scatter + streamlit theme.** Domain may be unused; assert `plotW`/`plotH` within 2px and range span decreased.
4. **Parent rerender does not reset zoom** (regression for #15035): zoom imshow, click `Rerun without changing figures`, `wait_for_app_run`, assert `xRange` still matches the post-zoom range (not the original). This is the “must NOT revert zoom” check.

Do not snapshot every wheel frame. One optional post-zoom snapshot is acceptable but not required; numeric `_fullLayout` checks are the source of truth.

### Step 6 — Regression suites that must stay green

After `make frontend-fast`:

1. `cd frontend && yarn test lib/src/components/elements/PlotlyChart/utils.test.ts`
2. `cd frontend && yarn test lib/src/components/elements/PlotlyChart/PlotlyChart.test.tsx`
3. `cd frontend && yarn test lib/src/components/elements/PlotlyChart/CustomTheme.test.tsx`
4. `make run-e2e-test e2e_playwright/st_plotly_chart_scroll_zoom_test.py`
5. `make run-e2e-test e2e_playwright/st_plotly_chart_select_test.py` — especially `test_selection_state_remains_after_unmounting`, box/lasso/double-click zoom tests
6. `make run-e2e-test e2e_playwright/st_plotly_chart_test.py` — fullscreen reset + theming snapshots
7. `make run-e2e-test e2e_playwright/st_plotly_chart_dimensions_test.py` — width/height/fullscreen size
8. `make check` on touched frontend files if that is part of the local workflow

Ignore snapshot-update prompts unless a snapshot actually changed for a real visual reason (`autosize: false` should not move ordinary gallery charts).

---

## 7. Test strategy (how the fix is verified)

### Unit — helper

Directly encodes the root cause: constrained `domain` in a Plotly-reported figure does not survive sanitization; zoom `range` and `scaleanchor` do; Streamlit size wins over Plotly size.

### Unit — component

`onUpdate` is the production callback. Tests prove the **Plot `layout` prop** (what `Plotly.react` will see) does not take computed domain/size, while selection/camera/range still flow through React state. That is the contract #15035 violated.

### E2E — repro scenario

Full stack: `px.imshow` + Streamlit theme + `scrollZoom` + real wheel events + Plotly `_fullLayout`. This is the only way to catch domain jitter from `Plotly.react` itself.

Verification is **numeric**, not a GIF: domain drift &lt; 0.005 over 12 ticks, plot-box drift &lt; 2px, and zoom range actually changes. Then a no-op rerun proves zoom is not stale.

### Manual / Phase 4

See below.

---

## 8. Phase 4 QA is warranted: **yes**

User-facing interaction bug on a popular element; plotly.js 4 changed the severity but not the loop; theme and image constraints interact visually. After the automated suite:

- Run the reporter-style imshow app (numpy image is enough) with default theme and `scrollZoom`, Chromium + Firefox, light and dark.
- Confirm box-zoom, pan, double-click reset axes, modebar zoom-in still work.
- Toggle fullscreen on an imshow chart and exit (spot-check #11178; file a follow-up if it still shrinks).
- Selection: box select on a scatter with `on_select="rerun"`, remount via the existing select app.
- 3D orbit a surface chart (do not treat camera-across-widget-rerun as in-scope; just don’t reset camera on a single wheel/drag).
- `theme=None` imshow still looks like native Plotly.

---

## 9. Risks, trade-offs, and what not to break

| Risk | Mitigation |
|---|---|
| Stale zoom on parent re-render | Always `setPlotlyFigure` with sanitized figure (the #15035 failure). E2E rerun test. |
| Selection E2E red | Keep dragmode/`selections`/`selectedpoints` in React state. Run `st_plotly_chart_select_test.py`. |
| User-specified `domain` on unconstrained axes | Only strip `domain` when `scaleanchor` or `constrain === "domain"`. Unit test preserves scatter domain. |
| Subplots (`xaxis2`, …) | Regex `^(x\|y)axis\d*$`, not only `xaxis`/`yaxis`. |
| 3D camera | Pass `scene.camera` through unchanged. Do not invent `uirevision` (#8882). |
| Map / geo view | Do not strip map center/zoom. |
| Explicit user `autosize: true` | Streamlit already assigns pixel width/height from the container. Forcing `autosize: false` is required for that model. |
| Tick labels clipping after zoom | Restoring theme margin and letting Plotly automargin run internally (without persisting output) is native behavior. Do not freeze automargin off for all charts. |
| One extra `Plotly.react` on init | `onInitialized` strips domain → layout prop changes once. Acceptable. |
| Live-layout mutation | Always copy layout/axes; never `delete figure.layout.xaxis.domain` in place. |
| Snapshot noise | `autosize: false` plus not persisting automargin might shift first paint by a fraction of a pixel. Re-run gallery tests; only update snapshots if the change is real and explained. |
| Performance | Still one React update per wheel tick (same as today). Do not JSON-clone `data`. |

**Explicitly do not:**

- Globally disable `scaleanchor` or `constrain`.
- Skip `setPlotlyFigure` for non-selection charts.
- Hold the only live figure in a ref.
- Change `automargin` for every chart in `applyStreamlitThemeTemplateLayout`.
- Fold in #8882 / PR #16052 (identity / `uirevision` / empty ids).
- Expand the 14-chart visual gallery or weaken selection tests.
- Change Python `plotly_chart.py`.
