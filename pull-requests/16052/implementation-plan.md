# Plotly chart identity/state restoration implementation plan

## Goal and required behavior

Fix the related Plotly regressions without changing interactive-widget compatibility:

- [#11424](https://github.com/streamlit/streamlit/issues/11424): rendering the same passive Plotly chart multiple times must not raise `StreamlitDuplicateElementId`, and all copies must render.
- [#8882](https://github.com/streamlit/streamlit/issues/8882): passive Plotly updates must update the existing frontend instance so Plotly's `layout.uirevision` can preserve zoom/camera state.
- [#8782](https://github.com/streamlit/streamlit/issues/8782): passive Plotly updates should not be forced through content-derived React remounts, avoiding the associated reset/flicker.
- Passive chart, no `key`: leave `PlotlyChartProto.id` empty. It gets positional React identity, retains state while the component remains mounted (including ordinary prop updates/fullscreen), and may lose frontend-only state after a genuine unmount/remount.
- Passive chart, explicit `key`: assign an element ID whose identity is based on the key (plus normal page/script scoping), not spec/config/theme/dimensions. Persist its frontend figure state so it can recover after a genuine remount.
- Interactive chart (`on_select != "ignore"`): retain the current ID computation and widget registration exactly for compatibility. Do not introduce `key_as_main_identity` for selection widgets in this change because stale selected point indices across data replacement need a separate reconciliation design.
- Document the unkeyed-remount limitation and `key` remedy in the public `st.plotly_chart` `key` parameter documentation.

## Architecture and existing patterns

The `understanding-streamlit-architecture` skill and its backend/frontend/communication/element-identity references establish:

- Delta paths place elements in the immutable frontend tree; element IDs supply logical identity and frontend/backend state lookup.
- `RenderNodeVisitor` uses a valid element ID as the React key, otherwise the sibling index. It also suppresses duplicate keys. Consequently, the current content-derived ID both causes the backend duplicate error and would cause the frontend to hide duplicate passive charts.
- `WidgetStateManager.elementStates` is frontend-only storage. `PlotlyChart` currently saves the full Plotly figure under `(element.id, "figure")`; inactive IDs are removed after a completed run.
- Empty IDs are deliberately ignored by `getElementId`, so id-less passive elements naturally use positional keys and are excluded from active-ID cleanup. The Plotly component must not read or write `elementStates` with an empty ID, or unrelated id-less charts would share the `""` state bucket.
- `compute_and_register_element_id(..., key_as_main_identity=True)` is the established backend pattern for making explicit keys stable while ignoring mutable command kwargs. It still scopes by `active_script_hash` and still enforces duplicate user keys.
- Fullscreen does not require a persistent element ID: the fullscreen context/wrapper resizes the same Plotly component rather than intentionally replacing it.
- The old [#11614](https://github.com/streamlit/streamlit/pull/11614) correctly guarded frontend element-state access and synchronized new specs, but removed IDs from every passive chart. The updated solution must retain key-based IDs for passive keyed charts and add regression tests.

## Files to change

1. `lib/streamlit/elements/plotly_chart.py`
2. `lib/tests/streamlit/elements/plotly_chart_test.py`
3. `frontend/lib/src/components/elements/PlotlyChart/PlotlyChart.tsx`
4. `frontend/lib/src/components/elements/PlotlyChart/PlotlyChart.test.tsx`
5. A focused Plotly E2E app/test pair, preferably new files such as:
   - `e2e_playwright/st_plotly_chart_state.py`
   - `e2e_playwright/st_plotly_chart_state_test.py`
   This keeps state/identity regressions separate from the large visual gallery and interactive-selection suite.
6. If the implementation changes the documented internal identity description, update `.claude/skills/understanding-streamlit-architecture/references/element-identity.md` to say Plotly frontend-only state applies to identified (interactive or explicitly keyed) charts; the public contract must live in the `st.plotly_chart` docstring regardless.

No protobuf change is needed: `PlotlyChartProto.id` is already an optional/default-empty string.

## Ordered implementation steps

### 1. Split backend identity by interaction/key mode

In `PlotlyMixin.plotly_chart`, replace the unconditional ID computation with two branches after the spec/config are serialized:

1. If selections are activated, run the existing `compute_and_register_element_id` call unchanged (`key_as_main_identity=False` and the current spec/config/selection/theme/width/height inputs). Continue using that ID for `register_widget`.
2. Else, if `key is not None`, compute/register an element ID with `key_as_main_identity=True`. Passing the existing kwargs is acceptable because they are ignored when a key is supplied, but a small, explicit call is clearer: element type, `user_key`, `dg`, and `key_as_main_identity=True`. This preserves page scoping, duplicate-key validation, and the `st-key-*` CSS class while allowing spec/config/layout changes to update the same logical chart.
3. Else, do not assign/register an ID; the proto remains `""`.

Update the `key` parameter docstring to explain that an explicit key gives stable identity and lets Streamlit preserve frontend chart state (zoom, pan, legend visibility, 3D camera) across remounts; without a key that state may reset if the frontend component is unmounted. Keep the existing selection/session-state and CSS-class paragraphs. Avoid promising persistence across a run in which the element is absent, because inactive state cleanup intentionally deletes it.

### 2. Make frontend state storage conditional on a real ID

In `PlotlyChart.tsx`:

- Only call `widgetMgr.getElementState` when `element.id` is nonempty; otherwise initialize from the themed current spec.
- Guard both `onInitialized` and `onUpdate` calls to `setElementState` with `if (element.id)`.
- Continue updating local `plotlyFigure` in `onUpdate` for all charts.

This prevents every passive unkeyed chart from reading/writing the same empty-ID state entry.

### 3. Synchronize backend spec changes without remounting

Add an effect that applies the newly parsed/themed `initialFigureSpec` to `plotlyFigure` whenever `element.spec` changes. This feeds new `data`, `layout`, and `frames` to the same `react-plotly.js` instance; its `Plotly.react` update then honors Plotly's `layout.uirevision` behavior. Also include `initialFigureSpec` in the effect that derives click/hover/drag modes so those options are recomputed from changed backend layouts even when `element.id` stays empty/stable.

Do not blindly overwrite recovered state on every initial mount: that would immediately erase a keyed chart's restored zoom/camera when no `uirevision` was supplied. Track whether the mounted figure was restored and whether the backend source spec changed:

- Persist the backend source spec alongside the saved figure under a second element-state key (for example `(id, "spec")`) whenever saving the figure.
- On mount, if the saved figure's saved source spec equals the current `element.spec`, seed with the saved figure and skip the initial spec-sync effect; this retains current remount restoration even without `uirevision`.
- If a stable keyed chart remounts with a different backend spec, seed the Plotly instance with the saved figure, then apply the current spec once. Plotly can carry UI state only when `uirevision` permits it, while current data is never left stale.
- If old state has a figure but no saved source spec, prefer the backward-compatible same-spec behavior (do not immediately wipe it). This is low risk because the pre-change content-derived ID included the spec, and passive keyed IDs will migrate to a new hash once.
- For later prop updates in the same mounted component, always apply changed specs. A `useRef` holding the last applied source spec is a straightforward way to distinguish mount from later changes and avoid effect loops.

Keep config synchronization based on `element.config` (already in the memo dependencies), and apply theming to the incoming spec in the spec-sync path. Interactive callback dependency behavior can stay ID-based because interactive IDs retain their current content-based identity.

### 4. Backend unit coverage

Add focused tests in `plotly_chart_test.py`:

- Two identical passive unkeyed calls succeed and both protos have empty IDs (direct regression for #11424).
- A passive unkeyed proto has no ID.
- A passive keyed proto has a valid ID ending in the user key.
- Re-rendering passive keyed charts with the same key but changed figure/config/theme/dimensions yields the same computed ID across separate simulated runs/contexts (do not invoke both in one run, because duplicate explicit keys should still error).
- Duplicate passive explicit keys still raise the appropriate duplicate-key exception.
- Two identical interactive unkeyed charts still raise duplicate-element-ID, demonstrating the compatibility boundary.
- Existing selection/widget tests remain unchanged and continue to prove interactive registration.

Use the existing `DeltaGeneratorTestCase` patterns and, where necessary, mock `compute_and_register_element_id` to assert `key_as_main_identity=True` for passive keyed versus `False` for interactive.

### 5. Frontend unit coverage

Extend `PlotlyChart.test.tsx` using the mocked Plot component and RTL `rerender`/unmount:

- Id-less element never calls `getElementState` or `setElementState` on initialization/update.
- Identified element still recovers a saved figure and stores initialization/update state.
- Rerendering the same id-less element with a changed `spec` sends the new data/layout/frames to Plot.
- Rerendering a passive keyed element with unchanged ID and changed `spec` also applies the new spec.
- A recovered keyed figure with the same saved source spec is not immediately replaced by the backend initial figure.
- A recovered keyed figure with a different saved source spec is used as the seed and then synchronized to the current spec.
- Selection-derived click/hover/drag configuration follows the changed spec.
- Existing fullscreen dimension tests continue to pass, proving fullscreen works without relying on an ID.

### 6. E2E regressions

Create a focused app/test with stable locators/keys:

- Render two or more identical passive unkeyed figures and assert all chart elements are visible/count correctly (#11424).
- Unkeyed live update: change 3D chart data via another widget while `layout.uirevision` is constant; first rotate the camera, trigger the update, and assert the camera/view remains changed (or inspect the Plotly graph div's layout/camera in browser JS). This covers #8882 and confirms the same instance receives an update.
- Add a counterpart where `uirevision` changes and assert the backend camera/default is applied, proving Streamlit does not override Plotly's reset contract.
- Keyed remount: zoom/pan or rotate a passive chart, cause a structural positional change that actually unmounts/remounts it while retaining the same `key`, and assert the view is restored.
- Optional explicit no-key contract test: cause the same genuine structural remount for an unkeyed chart and assert reset. This documents the intended limitation but should avoid brittle pixel comparisons.
- For #8782, update a Plotly chart through `st.empty()` and assert the same graph container/DOM identity remains while its data changes. Prefer an identity/data assertion over a timing-sensitive visual “no flicker” assertion.
- Keep `st_plotly_chart_select_test.py::test_selection_state_remains_after_unmounting` unchanged and run it to verify interactive remount restoration is not regressed.

Per repository policy, run E2E through `make run-e2e-test <filename>`, never direct pytest.

### 7. Validation

Run in increasing scope:

1. `uv run pytest lib/tests/streamlit/elements/plotly_chart_test.py`
2. The Plotly frontend unit test through the repository's targeted frontend Vitest command/make-supported equivalent.
3. `make run-e2e-test st_plotly_chart_state_test.py`
4. `make run-e2e-test st_plotly_chart_select_test.py` (at minimum the existing remount test if target filtering is supported by the make target).
5. `make check` for all changed files.

## Compatibility and tradeoffs

- Passive unkeyed charts intentionally lose cross-remount frontend state. This is the necessary tradeoff for allowing identical passive charts and for treating changing content as an update instead of identity; the `key` documentation provides the opt-in remedy.
- Passive keyed IDs will change once after upgrading because their hashing inputs change. That can cause a one-time frontend-only state reset, but no backend widget/session state is involved.
- Stable keyed passive identity means config/theme/size/spec changes no longer force React remounts. The frontend must therefore treat every one of those values as updateable props; spec synchronization and existing config/theme/dimension dependencies cover them.
- Restoring a full mutated Plotly figure can otherwise resurrect stale data after a keyed remount. Saving the source spec next to the figure and applying the current spec only when it changed avoids that while preserving same-spec remount state.
- `uirevision` governs UI persistence across actual Plotly data/layout updates; `key` governs Streamlit identity and recovery across component remounts. Neither replaces the other.
- Do not broaden this PR to interactive key-main identity. Selection reconciliation when traces/point indices change is a separate behavioral decision.
