# Restore Vega-Lite interval brush overlays

Frontend-only follow-up to PR #17666. Visual restoration of interval
selection overlays after remount/fullscreen. No public Python API,
protobuf, or backend selection-semantics changes.

## Summary of requirements

After an interval selection is restored across a chart remount, Streamlit
already restores `<param>_store` data. That is enough for selected-mark
styling and the Python selection value, but the visible brush rectangle
disappears because the overlay is drawn from generated Vega **signals**,
which are not persisted.

Success criteria:

1. Restore the visible interval brush overlay when a compatible Vega-Lite
   chart view is recreated with the same widget key and selection
   parameters.
2. Preserve restored selection-store data, selected-mark styling, the
   Python selection value, and no-extra-rerun behavior.
3. Persist only the stable generated signals needed to reconstruct
   interval extents. Do not save all Vega signals, and do not save
   transient drag / translate / zoom / pointer anchors.
4. Handle 2D, x-only, and y-only interval selections, including multiple
   named interval parameters on one unit chart.
5. Clearing a selection must clear both selected data and the restored
   overlay. Incompatible structural spec or selection changes must not
   apply stale extents.
6. Point, legend-bound, and input-bound selections must remain unchanged.

## Relevant existing patterns

### Two state channels (do not mix them)

From the architecture skill (`element-identity.md`) and
`WidgetStateManager`:

| Channel | API | Synced to Python? | Triggers rerun? |
| --- | --- | --- | --- |
| Frontend-only element state | `getElementState` / `setElementState` | No | No |
| Widget value | `getStringValue` / `setStringValue` | Yes (`BackMsg`) | Yes when `fromUser: true` (default `triggerRerun`) |

Vega view state already lives in element state under `chartId` +
`"viewState"`. The Python selection lives in the widget string value
`{ selection: { [param]: ... } }`. This feature continues that split:
extent signals go into `viewState`, never into the widget value.

### Current capture / restore (`useVegaLiteSelections.ts`)

Capture (on selection send):

```ts
const viewState = vegaView.getState({
  data: (nameArg?: string, _operator?: unknown) => {
    return selectionMode.some(mode => `${mode}_store` === nameArg)
  },
  recurse: false,
})
widgetMgr.setElementState(chartId, "viewState", viewState)
```

Restore (on remount, inside `maybeConfigureSelections`, **after**
signal listeners are attached):

```ts
const viewState = widgetMgr.getElementState(chartId, "viewState")
if (notNullOrUndefined(viewState)) {
  try {
    return vegaView.setState(viewState)
  } catch (e) {
    LOG.warn("Failed to restore view state", e)
  }
}
```

`useVegaEmbed.createView` calls `maybeConfigureSelections(view)`
immediately after `embed()`, then inserts data, then
`await view.runAsync()` and `await view.resize().runAsync()`.

### Why signals are currently dropped

The original capture (commit `9b4d752c0f`) included this comment:

> There are also `signals` data, but I believe its not relevant for
> restoring the selection state.

That comment was later removed, but the behavior remains: **no `signals`
predicate is passed**. Vega's `View.getState` only uses the "export all
signals" default when **no options object** is passed. If options are
passed and `options.signals` is omitted, `vega-runtime` skips signals
entirely:

```js
// vega-runtime/src/state.js
if (options.signals) {
  var signals = (state.signals = {});
  Object.keys(ctx.signals).forEach(key => { /* ... */ });
}
```

So today's `viewState` is `{ data: { "<param>_store": [...] } }` with no
`signals` field. Restoring the store restyles marks; the brush rect stays
at its initial visual value `[]`.

### Overlay is a pair of rect marks driven by visual signals **and** the store

Compiled unit-chart brush marks (Vega-Lite 6.4.3 / 6.5.0) encode:

- Position from `{param}_x` / `{param}_y` pixel extents.
- Visibility gated on `data("<param>_store").length` (and matching unit).
- Stroke gated on `{param}_x[0] !== {param}_x[1]` (and y analog).

Both store **and** visual extents are required for a visible overlay.
Restoring only the store is why marks come back and the rectangle does
not.

Vega-Lite maintainers documented the same split in
[vega/vega-lite#1830](https://github.com/vega/vega-lite/issues/1830):
setting the store via the View API "may not always correctly update the
brush mark state."

### Widget-update suppression already in this hook

`sendSelections` skips `setStringValue` when `isEqual(currentWidgetState,
updatedState)`. Combined with Vega `setState` applying state under
`_trigger = false` (see below), store-only restore already avoids an
extra rerun. Interval-signal restore must keep that guarantee.

### Closest sibling: ECharts brush restore

`useEChartsSelections` persists brush areas in element state, re-applies
them with `isRestoringRef.current = true`, and ignores events while that
flag is set so restore does not emit a user rerun. Vega should use the
same idea, adapted to Vega's async `setState`.

### Identity / incompatible specs

`st.altair_chart` / `st.vega_lite_chart` hash `key_as_main_identity={"selection_mode"}`.
Param **names** changing allocates a new element id and drops old
`viewState` via `removeInactive`. Param names staying the same while
encodings/fields change **reuses** the id, so stale extents can be
present and must be ignored at restore time.

### Existing tests that this work must not regress

- `useVegaLiteSelections.test.ts`: listener wiring, widget-value
  processing, `isEqual` skip, form clear, PR #17666 send-timing.
- `st_altair_chart_basic_select_test.py`:
  - Interval Python values (scatter / bar / area / histogram).
  - Double-click clears interval text.
  - Scatter interval snapshot (`st_altair_chart-scatter_interval_selection`).
  - Point remount snapshot (`test_selection_state_remains_after_unmounting_snapshot`)
    plus `Runs: 6` / not `Runs: 7`.
  - Legend-bound and input-bound selections.
- There is **no** interval remount / overlay-restore e2e today. The
  unmount helper button already exists in
  `st_altair_chart_basic_select.py`.

## Verified Vega-Lite interval signal names

Evidence compiled with `vega-lite@6.4.3` (main checkout
`frontend/node_modules`). Worktree `frontend/lib/package.json` pins
`vega-lite` **6.5.0**. GitHub `v6.5.0`
`src/compile/selection/interval.ts` uses the same `BRUSH`, visual/data
extent, and scale-trigger construction. Implementers should re-compile
one 2D spec against the worktree's installed 6.5.0 before landing.

Compiler source for names:

- Visual / data names: `src/compile/selection/project.ts`
  `signalName(p, range)` → `varName(\`${name}_${range === "visual" ? p.channel : p.field}\`)`.
- Brush rects: `interval.ts` `marks()` uses `x.signals.visual` /
  `y.signals.visual` (`{param}_x`, `{param}_y`).
- Data extents invert from visual: `interval.ts` `channelSignals()`.
- Transients: `translate.ts` (`_translate_anchor`, `_translate_delta`),
  `zoom.ts` (`_zoom_anchor`, `_zoom_delta`), `interval.ts`
  (`_scale_trigger`, `_tuple`), `assemble.ts` (`_modify`, named param
  `vlSelectionResolve(store)`).

### 2D interval (`select: { type: "interval" }`, name `brush`)

Top-level signals (unit chart; no nested group signals):

`unit`, `brush`, `brush_x`, `brush_Horsepower`, `brush_y`,
`brush_Miles_per_Gallon`, `brush_scale_trigger`, `brush_tuple`,
`brush_tuple_fields`, `brush_translate_anchor`, `brush_translate_delta`,
`brush_zoom_anchor`, `brush_zoom_delta`, `brush_modify`

Data: `brush_store`

Brush mark excerpt:

```json
{
  "name": "brush_brush",
  "type": "rect",
  "encode": {
    "update": {
      "x":  [{ "test": "data(\"brush_store\").length && data(\"brush_store\")[0].unit === \"\"", "signal": "brush_x[0]" }, { "value": 0 }],
      "y":  [{ "test": "data(\"brush_store\").length && data(\"brush_store\")[0].unit === \"\"", "signal": "brush_y[0]" }, { "value": 0 }],
      "x2": [{ "test": "data(\"brush_store\").length && data(\"brush_store\")[0].unit === \"\"", "signal": "brush_x[1]" }, { "value": 0 }],
      "y2": [{ "test": "data(\"brush_store\").length && data(\"brush_store\")[0].unit === \"\"", "signal": "brush_y[1]" }, { "value": 0 }],
      "stroke": [{ "test": "brush_x[0] !== brush_x[1] && brush_y[0] !== brush_y[1]", "value": "white" }, { "value": null }]
    }
  }
}
```

Altair's unnamed interval compiles the same way with `param_1_*`.

### X-only (`encodings: ["x"]`, name `xbrush`)

Signals: `unit`, `xbrush`, `xbrush_x`, `xbrush_Horsepower`,
`xbrush_scale_trigger`, `xbrush_tuple`, `xbrush_tuple_fields`, plus
translate/zoom/modify.

No `xbrush_y`. Brush `y`/`y2` span the full band (`value: 0` /
`field: { group: "height" }`). Stroke test is `xbrush_x[0] !== xbrush_x[1]`.

### Y-only (`encodings: ["y"]`, name `ybrush`)

Signals: `unit`, `ybrush`, `ybrush_y`, `ybrush_Miles_per_Gallon`, plus
derived/transient. No `ybrush_x`. Brush `x`/`x2` span the full width.

### Multiple named interval params on one unit chart

`xsel` (x-only) + `ysel` (y-only) both compile as **top-level** signals
and separate stores (`xsel_store`, `ysel_store`) with separate
`{name}_brush` marks. One `getState` / `setState` round-trip can restore
both.

### Point / legend-bound / input-bound (must not gain new persisted signals)

| Kind | Signals (no `_x` / `_y`) | Overlay marks |
| --- | --- | --- |
| Point | `pts`, `pts_tuple`, `pts_toggle`, `pts_modify` | none |
| Legend-bound | `legend_pick`, `legend_pick_tuple`, `legend_pick_tuple_fields`, `legend_pick_toggle`, `legend_pick_modify` | none |
| Input-bound | `bind_origin`, `bind_origin_tuple`, `bind_origin_tuple_fields`, `bind_origin_toggle`, `bind_origin_modify` (plus `{param}_{field}` bind signals from `inputs.ts`) | none |

### Concat / facet caveat (out of primary scope)

An `hconcat` interval compiles visual/data extent signals into a **group
subcontext** (`/concat_0_group`: `hconcat_selection_x`, …). Only `unit`
and the named param are top-level. With `recurse: false` those extents
are not captured. Keep `recurse: false` for this PR (restoring
subcontext data has thrown before). Unit charts, including the existing
scatter/bar e2e cases, are top-level. Multi-view overlay restore is a
follow-up.

### Signal value shapes

| Signal | Role | Typical values |
| --- | --- | --- |
| `{param}_x` / `{param}_y` | Pixel extent that draws the rect | `[]` (empty), `[x0, x1]` during/after drag, `[0, 0]` after clear |
| `{param}_{field}` | Data-space extent | `null` when visual start === end, else `[min, max]` (or ordinal domain values) |
| `{param}` | Named selection Streamlit already listens to | Object derived from the store via `vlSelectionResolve` |
| `{param}_translate_*` / `{param}_zoom_*` | Gesture anchors | `{x, y, extent_x, …}` or a zoom scale factor |
| `{param}_scale_trigger` | Pulse to rebuild visual from data on scale change | `{}` |
| `unit` | Pointer-driven group tuple | `{}` / current group |

## Exact signal filter proposed

Keep the current data filter and `recurse: false`. Add a `signals`
predicate that persists **only interval extent signals** for params in
`selectionMode` that actually have visual extents.

```ts
const INTERVAL_TRANSIENT_SIGNAL_SUFFIXES = new Set([
  "tuple",
  "tuple_fields",
  "scale_trigger",
  "modify",
  "translate_anchor",
  "translate_delta",
  "zoom_anchor",
  "zoom_delta",
  "toggle",
  "init",
])

const hasSignal = (view: VegaView, name: string): boolean => {
  try {
    view.signal(name)
    return true
  } catch {
    return false
  }
}

const intervalParams = selectionMode.filter(
  param => hasSignal(vegaView, `${param}_x`) || hasSignal(vegaView, `${param}_y`)
)

const isPersistedIntervalExtentSignal = (name: string): boolean =>
  intervalParams.some(param => {
    const prefix = `${param}_`
    if (!name.startsWith(prefix)) {
      return false
    }
    const suffix = name.slice(prefix.length)
    if (INTERVAL_TRANSIENT_SIGNAL_SUFFIXES.has(suffix)) {
      return false
    }
    // Visual extents and data-space extents (field names, including
    // `{param}_x_1` if a field is also named "x").
    return suffix.length > 0
  })

const viewState = vegaView.getState({
  data: (nameArg?: string) =>
    selectionMode.some(mode => `${mode}_store` === nameArg),
  signals: (name: string) => isPersistedIntervalExtentSignal(name),
  recurse: false,
})
```

For the 2D `brush` example this **includes**:

- `brush_x`, `brush_y` (visual; required to draw the rect immediately)
- `brush_Horsepower`, `brush_Miles_per_Gallon` (data-space; required so
  `brush_scale_trigger` can rebuild visual after resize/fullscreen)

and **excludes**:

- `brush` (named selection; derived from the store; Streamlit's listener
  target — persisting it is redundant and more likely to notify)
- `brush_tuple`, `brush_tuple_fields`, `brush_modify` (store machinery)
- `brush_scale_trigger` (pulse object, not an extent)
- `brush_translate_anchor`, `brush_translate_delta`, `brush_zoom_anchor`,
  `brush_zoom_delta` (in-progress gesture)
- `unit` (pointer position)
- Any point / legend / bind signals, because those params have no
  `{param}_x` / `{param}_y` and are dropped by `intervalParams`

### Why this is safe

1. **Smallest set that reconstructs the overlay.** The rect is
   `{param}_x` / `{param}_y`. Data-space `{param}_{field}` is the scale
   inverse, used by `{param}_scale_trigger` on resize:

   ```
   events: { signal: "<param>_scale_trigger" }
   update: [<scale>(<data>[0]), <scale>(<data>[1])]
   ```

   `createView` always `resize().runAsync()` after restore, and
   fullscreen remounts at a new size. Visual-only restore would invert
   stale pixels through the new scale, rewrite the store, and could
   change the Python selection. Persisting data extents lets the
   scale-trigger rewrite pixels from data instead.

2. **Transient gesture signals are never saved.** Restoring
   `_translate_anchor` / `_zoom_delta` / `unit` would resume a drag or
   jump the brush on pointer-move. They are excluded by suffix.

3. **Point / legend / bind stay on the store-only path.** They have no
   visual `_x`/`_y`, so `intervalParams` is empty for them. Input-bound
   `{param}_{field}` scalars (e.g. `"USA"`) are not captured even though
   the name pattern looks similar.

4. **Empty extents are captured.** Clear sets visual to `[0, 0]` and
   data to `null` (`clear.ts`). The next `getState` overwrites
   `viewState` with empty extents + empty store, so remount does not
   bring the rect back.

5. **Signals are frontend-only.** They never enter `setStringValue` /
   protobufs.

### Vega `getState` / `setState` behavior to rely on

`vega-view/src/state.js`:

- `getState(options)`: `signals` / `data` predicates decide what is
  exported. `recurse: false` skips `subcontext`.
- `setState(state)` queues `runAsync` with `_trigger = false` while
  applying state, then sets `_trigger = true`. Applied signals use
  Vega's `SKIP` flag (`vega-runtime/src/state.js`), so the apply pulse
  should not notify Streamlit listeners.
- Missing signal names throw (`df.update(undefined, …)`). Restore must
  drop unknown keys before `setState`, and keep the existing try/catch.

Do **not** call `getState()` with no options: that would dump every
signal including transients and recurse into subcontexts.

## How restoration avoids extra reruns / widget updates

Three layers, all required:

1. **Do not persist the named selection signal** (`{param}`). That is
   the only signal `addSignalListener` is subscribed to. Restoring it is
   unnecessary (it is `vlSelectionResolve(store)`).
2. **Suppress `sendSelections` while restore pulses settle.** Vega
   `_trigger = false` covers the `setState` apply pulse, but
   `createView` then runs `runAsync()` + `resize().runAsync()`. Scale
   changes can update visual extents and theoretically notify `{param}`.
   Mirror ECharts:
   - `isRestoringViewState = true` before `setState`.
   - `handleSignal` returns immediately while the flag is set (no
     debounce, no `setStringValue`, no `setElementState` overwrite).
   - Clear the flag from `useVegaEmbed.createView` **after** the first
     successful `resize().runAsync()`, via a new
     `endSelectionRestore()` returned from `useVegaLiteSelections`.
   - Also clear the flag in `teardownSelections` so a superseded embed
     cannot get stuck suppressed.
3. **Keep the `isEqual` skip** on widget JSON. If a notification slips
   through with the same selection, it still must not `setStringValue`.

Do **not** send restore updates with `fromUser: false` as the primary
mechanism. That would still write widget state and is easy to misuse on
the user-gesture path. The user path stays `fromUser: true`.

Unit tests must assert `setStringValue` is **not** called when
`maybeConfigureSelections` restores a viewState whose named-param
listener fires (simulate `setState` invoking the listener, and/or
`endSelectionRestore` after a mock `runAsync`).

## Clearing and incompatible specs

### User clear (double-click / empty interval)

Existing discrete-input path already sends the empty named signal.
`sendSelections` will `getState` with the new filter and persist empty
store + `[0, 0]` / `null` extents. Restore of that snapshot shows no
rect (`store.length` is 0; visual start === end). No extra code path
beyond making sure empty extents pass the signal filter (they should:
names still match, values are `[0, 0]` or `null`).

### Form clear

`onFormCleared` currently resets only the widget string. After
`clear_on_submit`, a remount would restore the previous overlay.

Also `widgetMgr.deleteElementState(chartId, "viewState")` (or set
`viewState` to `{ data: {}, signals: {} }`) inside `onFormCleared`.

Live-view overlay clearing on form submit without remount is existing
behavior for Vega and is out of scope unless it falls out of deleting
state + a remount.

### Incompatible structural / selection changes

Before `setState`:

1. If `viewState.signals` is missing (old snapshots from current
   develop), restore `data` only — today's behavior, no overlay. Do not
   throw.
2. Drop any signal whose name is not present on the new view
   (`hasSignal`). This covers encodings shrinking from 2D to x-only
   (`{param}_y` gone) without aborting store restore.
3. If **none** of the persisted interval signals exist on the new view
   (param renamed, or interval replaced by point under the same key —
   though `selection_mode` identity usually remounts as a new widget),
   restore **data only** and do not apply stale signals.
4. Keep try/catch. On throw: `LOG.warn`,
   `deleteElementState(chartId, "viewState")`, continue with a fresh
   view. Never leave a half-applied overlay.

Do not change backend identity hashing in this PR.

## Files to create or modify

### Frontend

| File | Change |
| --- | --- |
| `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaLiteSelections.ts` | Signal filter, restore sanitization, restore-suppression flag, `endSelectionRestore`, form-clear `viewState` delete |
| `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaLiteSelections.test.ts` | Capture/restore/clear/incompatible/multi-param/suppression tests |
| `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaEmbed.ts` | Call `endSelectionRestore()` after the initial `resize().runAsync()` (and on early-return superseded paths so the flag cannot stick) |
| `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaEmbed.test.ts` | Assert `endSelectionRestore` is invoked after create |

Optional small helper in the same folder (only if it keeps the hook
readable): `intervalViewState.ts` with the suffix set, `hasSignal`, and
`sanitizeViewStateForRestore`. Prefer keeping it in the hook file if
the helper is ~40 lines.

### E2E

| File | Change |
| --- | --- |
| `e2e_playwright/st_altair_chart_basic_select.py` | Add an x-only interval chart **at the end** (do not insert in the middle; existing tests index charts with `.nth()`). Reuse the existing unmount button. |
| `e2e_playwright/st_altair_chart_basic_select_test.py` | Interval remount overlay snapshot + x-only remount; assert Python selection text and `Runs` do not increment an extra time |

### Backend / proto

None.

## Implementation steps (in order)

1. **Reproduce locally** with `make debug` on
   `e2e_playwright/st_altair_chart_basic_select.py`: draw the scatter
   interval, click "Create some elements to unmount component", confirm
   selected marks persist and the rect vanishes. This is the baseline.
2. **Re-verify 6.5.0 signal names** in the worktree once frontend deps
   are installed (`yarn` in `frontend/`). Compile one 2D spec; names
   must still be `{param}_x` / `{param}_y` / `{param}_{field}`.
3. **Add the signal filter** to `getState` in `sendSelections`. Keep
   the data filter and `recurse: false`. Document the include/exclude
   list next to the predicate (current behavior, not history).
4. **Sanitize on restore**: drop unknown signal keys; tolerate missing
   `signals` (legacy snapshots); try/catch + delete stale `viewState` on
   throw.
5. **Add restore suppression**: `isRestoringViewState` around `setState`;
   `handleSignal` no-ops while set; return `endSelectionRestore` from
   the hook; call it from `useVegaEmbed` after the first resize pulse.
6. **Form clear**: `deleteElementState(chartId, "viewState")` in
   `onFormCleared`.
7. **Unit tests** in `useVegaLiteSelections.test.ts` (cases below).
8. **E2E**: add x-only chart at the end of the app file; add remount
   tests that snapshot overlay geometry and freeze `Runs` / Python
   selection.
9. **`make check`** (and `make run-e2e-test st_altair_chart_basic_select_test.py`
   for the new cases). Do not run raw `pytest` on `e2e_playwright/`.

## Key decisions and trade-offs

| Decision | Choice | Alternatives considered |
| --- | --- | --- |
| What to persist | Visual `_x`/`_y` **and** data-space `{param}_{field}` | Visual-only: overlay works at the same size but fullscreen/resize inverts stale pixels and can rewrite the store. Data-only: overlay stays hidden until a scale pulse; same-size remount without a scale change would still miss the rect. |
| How to identify interval params | Presence of `{param}_x` or `{param}_y` via `view.signal` | Persist every `{param}_*`: would capture input-bound field signals. Hard-code field names: breaks on real Altair data. |
| `recurse` | Keep `false` | `true` would restore concat/facet group extents but previously threw on subcontext data. Out of scope; document as a follow-up. |
| Extra-rerun guard | Restore flag through first resize + existing `isEqual` | `fromUser: false` on restore sends: still writes widget state. Attach listeners only after resize: more invasive in `createView` and easier to miss events. |
| Incompatible encodings | Drop missing signal keys; still restore store | Skip entire `viewState`: marks would not restyle while Python still shows a selection. Change `key_as_main_identity` to include encodings: backend identity change, out of scope. |
| Multi-view concat | Not in this PR | Would need a safe `recurse: true` with the same predicates plus a concat remount e2e. |
| New helper module | Only if the hook gets hard to read | Keep filter locals in the hook to match current style. |

## Test strategy

### Unit tests (`useVegaLiteSelections.test.ts`)

Drive `getState` / `setState` through the existing mock view. Capture
the predicates passed to `getState` and evaluate them against real
compiled names.

1. **Capture 2D extents.** `selectionMode: ["brush"]`. After a signal
   fire, `getState` is called with a `signals` function that returns
   true for `brush_x`, `brush_y`, `brush_Horsepower`,
   `brush_Miles_per_Gallon` and false for `brush`, `brush_tuple`,
   `brush_translate_anchor`, `brush_zoom_delta`, `brush_scale_trigger`,
   `brush_modify`, `unit`. Data predicate still accepts only
   `brush_store`.
2. **Capture x-only / y-only.** Mock `view.signal` so only `_x` or only
   `_y` exists. Predicate accepts `{param}_x` + `{param}_{xField}` and
   rejects `{param}_y` (and the reverse).
3. **Multiple interval params.** `selectionMode: ["xsel", "ysel"]` with
   both visual signals present. Both `xsel_x` and `ysel_y` are included.
4. **Point / legend / bind unchanged.** `selectionMode: ["pts"]` (no
   `_x`/`_y`). Signals predicate is false for every `pts*` name.
   `setElementState` still stores `_store` data only.
5. **Restore applies signals + data.** `getElementState` returns
   `{ signals: { brush_x: [10, 80], brush_y: [20, 90], brush_Horsepower: [80, 150] }, data: { brush_store: [...] } }`.
   `setState` is called with that object. `setStringValue` is not.
6. **Restore-triggered listener is suppressed.** Mock `setState` to
   invoke the registered `brush` listener with a selection value.
   `setStringValue` must not run. After `endSelectionRestore()`, a later
   listener fire **does** update the widget (and still skips when
   `isEqual`).
7. **Clear persists empty extents.** Fire a null/empty selection.
   Captured signals may include `brush_x: [0, 0]` or `[]` and
   `brush_Horsepower: null`; store is empty. A subsequent restore of
   that snapshot still calls `setState` with empty extents.
8. **Form clear deletes viewState.** `onFormCleared` calls
   `deleteElementState("chartId", "viewState")` (or equivalent empty
   write) in addition to the empty widget JSON.
9. **Incompatible signals dropped.** Restored state includes
   `stale_y` / `param_1_y` while `hasSignal` is false for that name.
   `setState` is called **without** the missing key. Store data is still
   passed. `setState` throw → warn + `deleteElementState`.
10. **Legacy snapshots.** `viewState` with only `data` (no `signals`)
    still `setState`s successfully.

Keep all existing send-timing tests green; they should be unaffected if
`getState` still returns a truthy object.

### E2E tests (extend existing files)

Add charts only at the **end** of `st_altair_chart_basic_select.py` so
`.nth()` locators stay valid.

**App additions:**

- Scatter (or bar) with
  `alt.selection_interval(encodings=["x"], name="x_interval")`,
  `on_select="rerun"`, `key="scatter_interval_x"`.
- Print the selection string and rely on the existing unmount button
  plus the existing `Runs:` counter.

**Tests in `st_altair_chart_basic_select_test.py`:**

1. **`test_interval_overlay_remains_after_unmounting_snapshot`**
   - Draw the same rectangle as
     `test_interval_selection_scatter_chart_displays_selection_snapshot`.
   - Assert the existing Python interval regex is visible.
   - Snapshot the overlay (can reuse
     `st_altair_chart-scatter_interval_selection` **before** unmount).
   - Click the unmount button; `wait_for_app_run` with the same delay
     as the point remount test.
   - Assert the same Python selection text still visible.
   - Assert `Runs` matches the point remount expectation (`Runs: 6`,
     not `Runs: 7`) so restore did not schedule another rerun.
   - Snapshot again with the same image name and a small
     `image_threshold` (same pattern as
     `test_selection_state_remains_after_unmounting_snapshot`).
     This is the overlay-geometry assertion: the brush rect must match.

2. **`test_x_interval_overlay_remains_after_unmounting`**
   - Locate the new x-only chart by key (`get_element_by_key` +
     `get_vega_graphics_document`), not by `nth`.
   - Drag a horizontal brush; assert Python selection has the projected
     field interval (regex on the x encoding, not a 2D pair).
   - Unmount; assert selection text unchanged and no extra `Runs`.
   - Snapshot overlay before/after remount (new snapshot name).
   - Complementary: after remount, double-click to clear and assert both
     the selection text and overlay are gone (covers requirement 5 in
     the projected case).

3. **Do not weaken** legend-bound / input-bound / point remount tests.

Run with:

```bash
make run-e2e-test st_altair_chart_basic_select_test.py
```

## Out of scope

- Public Python API, protobufs, backend serde, `selection_mode` identity.
- Concat / facet / geographic-projection interval overlays (`recurse`).
- Scale-bound interval (`bind: "scales"`) — Vega-Lite does not add brush
  marks for those.
- Changing PR #17666 send timing.
