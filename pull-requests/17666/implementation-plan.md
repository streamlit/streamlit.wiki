# Vega-Lite selection send-on-gesture-end implementation plan

## Scope and requirement summary

Change only the frontend Vega-Lite selection path. There is no backend,
protobuf, or public API change.

1. Send selection changes caused by discrete input in the same JavaScript task:
   click, double-click, keyboard input, and pointer release must not wait for the
   150 ms selection debounce.
2. While a pointer is held on a chart, retain only the latest signal value for
   each selection parameter. Flush the retained values once on `pointerup`,
   including a release outside the chart, or on `pointercancel`. Parameters
   flushed by one release must be included in one widget update/BackMsg.
3. Preserve the existing 150 ms trailing debounce for continuous changes that
   are not part of a held pointer gesture, notably hover selections and wheel
   zoom.
4. In forms, write every selection signal to the form's pending widget state
   immediately so an immediate submit cannot send the previous selection.
5. Before a Vega view is finalized or replaced, flush pending selection state
   and remove all DOM and Vega signal listeners installed for that view.
6. Preserve selection normalization (`vlPoint.or`), full-state `isEqual`
   deduplication, frontend-only Vega `viewState` persistence and restoration,
   no rerun from restoring an unchanged selection, fragment routing, and
   `onFormCleared`.

Accepted behavior changes:

- Python will not receive intermediate interval values while a pointer remains
  held.
- Rapid clicks produce one rerun per click. Double-clicking a mark can send the
  selected mark and then the clear as two reruns.

Out of scope: dataframe selections, Plotly, ECharts, backend rerun behavior,
protobufs, and public API documentation. Dataframe and ECharts selection timing
should be listed as possible follow-ups in the eventual PR description.

## Current architecture and relevant patterns

- `useVegaLiteSelections.ts` currently creates one 150 ms trailing-debounced
  Vega signal listener per selected parameter. The delayed callback stores the
  Vega data state in `WidgetStateManager.elementStates`, normalizes
  `vlPoint.or`, merges the parameter into the chart's JSON string widget value,
  compares the full state with `isEqual`, and calls `setStringValue` only when
  it changed.
- `useVegaEmbed.ts` owns the imperative Vega view lifecycle. `createView`
  finalizes an old view before embedding a replacement, and its per-view
  finalizer already unbinds range-progress handling before calling
  `vega-embed`'s `finalize`. This finalizer is the correct place to tear down
  selection listeners while the old view is still valid.
- `ArrowVegaLiteChart.tsx` invokes `finalizeView` from the layout-effect cleanup
  for unmounts, structural spec changes, fullscreen/show-data transitions, and
  invalid-dimension transitions. Routing cleanup through `useVegaEmbed`
  therefore covers all required replacement/remount paths without adding a
  second React effect.
- `WidgetStateManager.setStringValue` mutates the in-browser widget state
  synchronously. For non-form widgets, `scheduleFlush` batches all writes made
  in one JavaScript macrotask into one `updateWidgets` BackMsg. Form writes are
  staged synchronously without a rerun until submit. The selection hook should
  rely on this existing batching rather than add transport-level behavior.
- Vega's interval selection emits repeatedly during pointer movement and,
  in the measured version, emits no final signal on release. Pointer state must
  therefore be observed at the chart DOM boundary and release must be observed
  on `window`.
- The frontend uses capture/bubble DOM listener cleanup pairs and window-level
  `pointerup`/`pointercancel` listeners for drag lifecycles elsewhere. Vega also
  exposes `removeSignalListener`, which should be used to make per-view
  teardown explicit before finalization.
- The existing unit tests mock the generic `debounce` helper as immediate, so
  they do not test timing. New timing tests must use real fake-timer behavior
  (or test the new local timer controller directly) while preserving the
  immediate mock for unrelated legacy cases.
- Existing E2E coverage already has stable chart locators, selection-state
  assertions, a top-level `Runs:` counter, form selection coverage, and
  rendered Vega binding controls. It does not currently prove timing or rerun
  counts. In particular, `_click` calls `wait_for_app_run`, whose default
  210 ms initial wait would continue to hide the form race even if the explicit
  210 ms sleep were removed.

## Assessment of the reference patch

The reference patch is a useful behavioral prototype and should be used for its
overall routing policy:

- forms first;
- hold while a pointer is down;
- send discrete signals immediately;
- debounce everything else;
- flush held state from window release/cancel and teardown;
- call selection teardown from the Vega finalizer.

The production implementation should improve it in these areas:

1. **Consolidate held values, not closures.** Store the latest raw
   `SignalValue` in a `Map` keyed by selection parameter. On release, normalize
   and merge all entries into one widget JSON value and make one
   `setStringValue` call. This directly proves atomic multi-parameter state and
   then uses `WidgetStateManager`'s existing macrotask flush for one BackMsg.
2. **Do not leave stale trailing timers.** The generic `debounce` function has
   no cancel or flush API. In the patch, a previously scheduled hover/wheel
   update can fire after a newer immediate click or after view finalization.
   Use per-parameter controllable timers (or an equivalently cancellable local
   helper): a newer held or immediate signal cancels that parameter's trailing
   timer, and teardown explicitly flushes/cancels pending work.
3. **Scope discrete classification to the causal input task.** A persistent
   `lastEventType` can incorrectly classify a later programmatic signal as a
   click until another tracked event occurs. Record a task-scoped discrete
   marker, reset it safely after the input dispatch, and explicitly classify
   pointer movement and wheel input as continuous.
4. **Include Vega signal listener cleanup.** Keep the exact listener callback
   registered for each parameter and call `removeSignalListener` during
   teardown, in addition to removing chart/window DOM listeners.
5. **Flush after release processing.** Keep the pointer in the held state while
   Vega handles the release event, then flush by the end of that same task. This
   captures a final release-driven signal if Vega emits one and still satisfies
   the no-timer-delay requirement. The implementation should guard against
   duplicate release/cancel handling.
6. **Strengthen lifecycle tests.** Verify teardown ordering in `useVegaEmbed`,
   listener removal, pending timer handling, and no post-finalize stale write;
   the reference patch only adjusts the hook mock shape.
7. **Expand timing coverage.** Add the required outside-release,
   `pointercancel`, multi-parameter, rerun-count, legend-binding, and
   input-binding tests rather than stopping at the patch's five timing cases.

For teardown, flush both held values and any trailing-debounced value while the
Vega view is still valid, then clear its timers. This preserves a user's latest
continuous selection that the current implementation would eventually send,
but prevents old-view timers from writing after a replacement. It can make that
last continuous update arrive earlier only when teardown occurs during the
150 ms window.

## Files to modify

Production frontend:

- `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaLiteSelections.ts`
  - Implement gesture-aware routing, controllable per-parameter trailing
    timers, consolidated selection writes, and complete teardown.
- `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaEmbed.ts`
  - Receive the selection teardown callback and invoke it from the per-view
    finalizer before Vega's `finalize`.

Frontend unit tests:

- `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaLiteSelections.test.ts`
  - Extend view mocks for `container`/`removeSignalListener`; add behavioral
    timing, cleanup, preservation, and BackMsg batching tests.
- `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaEmbed.test.ts`
  - Extend the mocked hook output and assert teardown is called before Vega
    finalization for explicit finalization and view replacement.

E2E app and tests:

- `e2e_playwright/st_altair_chart_basic_select.py`
  - Expose deterministic run-count and bound-selection state needed by tests;
    add a keyed legend-bound selection scenario and make at least one existing
    input-bound parameter part of `selection_mode`.
- `e2e_playwright/st_altair_chart_basic_select_test.py`
  - Add/strengthen form timing, click and drag rerun-count, outside-release,
    legend-binding, and input-binding coverage.

No new production module is needed. No backend, proto, generated file,
documentation, snapshot, or dependency change is expected. The only new file
in Phase 2 is this implementation plan.

## Ordered implementation steps

1. Refactor the existing delayed callback in `useVegaLiteSelections.ts` into a
   stable `sendSelections` operation that accepts one or more
   parameter/value pairs.
   - Read the current chart widget JSON once.
   - Normalize every incoming `vlPoint.or` value.
   - Merge all changed parameters into the existing `selection` object.
   - Store the current Vega `viewState` once.
   - Keep the full-object `isEqual` check and existing widget update metadata.
2. Add per-view gesture state inside `maybeConfigureSelections`:
   - whether a chart pointer is held/releasing;
   - latest held values by parameter;
   - latest trailing-debounce value and timer by parameter;
   - task-scoped discrete-input classification;
   - the registered signal and DOM listener references.
   Keep this state local to the configured Vega view; retain only its teardown
   function in a hook ref so replacing a view first tears down the old state.
3. Add chart capture listeners for pointer-down and input classification, and
   window listeners for `pointerup` and `pointercancel`.
   - Click, double-click, keydown/keyup, and release classify synchronous
     selection signals as discrete.
   - Pointer movement and wheel input classify signals as continuous.
   - A window release is observed even when its target is outside the chart.
   - Complete release handling after Vega's release handlers but within the
     same task, then flush the held map once.
4. Route every Vega signal in this precedence order:
   - valid form: cancel stale trailing work for the parameter and send now;
   - pointer held/releasing: cancel stale trailing work and replace that
     parameter's held value;
   - current discrete input task: cancel stale trailing work and send now;
   - otherwise: replace that parameter's 150 ms trailing timer/value.
5. Implement idempotent teardown.
   - Stop accepting view events and remove every chart/window DOM listener.
   - Remove every registered Vega signal listener.
   - Flush held and trailing values in one consolidated write while the view
     is valid, then clear timers/maps and task markers.
   - Make repeated teardown calls no-ops.
6. Return `teardownSelections` from the hook. In `useVegaEmbed.ts`, include it
   in the destructured hook output and call it in `vegaFinalizerRef.current`
   after unbinding range progress and before Vega `finalize`. Update callback
   dependencies without disturbing generation/race protection.
7. Update unit-test view factories and the `useVegaEmbed` hook mock. Add the
   focused unit cases listed below, using fake timers only where timing is part
   of the contract.
8. Extend the basic Altair E2E app with stable keyed scenarios and observable
   output for input- and legend-bound selection values. Reuse the existing
   global run counter; do not insert charts before the index-based legacy
   locators unless all affected indices are deliberately updated.
9. Strengthen the E2E tests.
   - In the form test, perform the chart click directly and click Submit
     immediately. Do not call `_click`, because its `wait_for_app_run` contains
     a hidden 210 ms initial wait.
   - For drag count, make several pointer moves, deliberately remain held for
     longer than 150 ms, assert no rerun while held, release, then assert
     exactly one resulting rerun.
   - Add a drag that exits the chart before `mouse.up`.
   - Assert a mark click increments `Runs:` by exactly one.
   - Interact with the keyed legend and bound input controls and assert their
     values are present in Python-rendered selection state.
10. Run focused tests, build, E2E, full changed-file checks, and exploratory QA.
    Re-run the investigation measurement harness against the final build if it
    remains compatible; otherwise use the established findings in the PR.

## Unit test strategy

Add a reusable setup helper that creates a real container, captures signal
callbacks by parameter, and can use either the mocked manager or a real
`WidgetStateManager`.

Timing/routing cases:

- Parameterize click, double-click, keydown, and keyup: a signal in the input
  task calls `setStringValue` before timers advance.
- Verify a discrete marker expires, so a later signal with no causal input is
  debounced rather than misclassified from an old click.
- During pointer-down, fire multiple values for one parameter, advance beyond
  150 ms, and assert no write; on release assert only the last value is sent.
- Simulate release on `window` with the pointer outside the chart.
- Repeat release behavior with `pointercancel`.
- Simulate a signal during release handling and assert the final value is
  included in the single release flush.
- Hold two parameters, release once, and assert one consolidated JSON widget
  write contains both. With a real `WidgetStateManager`, advance its 0 ms
  batching timer and assert exactly one `sendRerunBackMsg` containing both
  parameters.
- For pointer-move hover and wheel input, fire multiple values, assert nothing
  at 149 ms, then assert only the latest value at 150 ms.
- Schedule a debounced value, then send a newer discrete/held value for the
  same parameter and prove the old timer cannot overwrite it.
- In a form, fire multiple signals during a held pointer and assert every value
  is staged immediately without advancing timers.

Lifecycle/preservation cases:

- Teardown while held flushes the latest values, removes all DOM and signal
  listeners, and is idempotent.
- Teardown with a pending continuous value flushes it once and leaves no timer
  able to write after finalization.
- Configuring a replacement view tears down listeners from the previous view.
- `useVegaEmbed` invokes selection teardown before Vega `finalize`, both from
  `finalizeView` and when creating a replacement view.
- Keep or strengthen existing assertions for:
  - `vlPoint.or` normalization;
  - `viewState` storage;
  - full-state `isEqual` dedupe;
  - state restoration via `setState`, with the restore signal producing no
    widget write/rerun when it matches current state;
  - fragment/form metadata;
  - `onFormCleared`.

Focused commands:

```text
cd frontend
yarn test lib/src/components/elements/ArrowVegaLiteChart/useVegaLiteSelections.test.ts
yarn test lib/src/components/elements/ArrowVegaLiteChart/useVegaEmbed.test.ts
```

Then run `make frontend-types` and the relevant frontend lint/format checks from
the repository root.

## E2E test strategy

Use `e2e_playwright/st_altair_chart_basic_select.py` and its existing test file
to avoid another expensive app startup.

- **Immediate form submit:** Direct chart click followed immediately by form
  submit, with no explicit sleep and no helper that waits 210 ms. Assert both
  the returned form selection and session state contain the clicked value.
- **Exactly one click rerun:** Record initial `Runs: 1`, click a mark, wait for
  completion, assert `Runs: 2`, and assert `Runs: 3` is absent.
- **Exactly one multi-step/slow brush rerun:** Press, move through several
  points, pause past 150 ms while still held, and assert the run count remains
  1. Continue and release, then assert the selected range and exactly
  `Runs: 2` with no third run.
- **Release outside:** Start a brush inside the keyed chart, move beyond its
  bounding box, release there, and assert the final Python selection plus one
  rerun.
- **Legend binding:** Click a legend entry on a keyed `bind="legend"` point
  selection and assert Python renders the selected field/value.
- **Input binding:** Change a keyed bound radio/select/range control whose
  parameter is included in `selection_mode`; wait for the rerun and assert
  Python renders the new bound value. Retain the existing no-duplicate-binding
  assertions.

Run via the repository target only:

```text
make frontend-fast
PYTHONPATH=/Users/laurawilby/dev/streamlit/work-tmp/investigate/vega-selection-debounce/work-tmp/ipv4only \
  make run-e2e-test st_altair_chart_basic_select_test.py
```

Run the multiview selection E2E file as a regression check because it contains
multiple selection parameters:

```text
PYTHONPATH=/Users/laurawilby/dev/streamlit/work-tmp/investigate/vega-selection-debounce/work-tmp/ipv4only \
  make run-e2e-test st_altair_chart_multiview_select_test.py
```

Do not run E2E tests directly with `uv run pytest`.

## Exploratory QA and performance validation

Use `make debug` with the investigation app or the E2E app and Playwright:

- click, rapid click, double-click clear, keyboard-driven bound input;
- fast brush, slow brush with pauses, translated brush, release outside, and
  synthetic `pointercancel`;
- hover-driven point selection and wheel zoom to confirm they still coalesce;
- form click followed immediately by submit;
- legend and input bindings;
- remount, structural spec replacement, and fullscreen transitions while a
  value is held/pending;
- browser console for leaked-listener or finalized-view errors.

Inspect Python run counters and, where useful, WebSocket widget updates to
confirm one release produces one BackMsg and no delayed stale update follows.
If practical, rerun the investigation harness against the final production
build and compare:

- median release-to-final-update latency (expected 135–150 ms improvement);
- fast drag reruns (expected 1);
- slow drag reruns (expected reduction from 5 to 1);
- rapid-click reruns (expected one per click).

Finally run `make check`. The eventual PR description should include the
user-visible latency/form fix, measured before/after latency and rerun counts,
both accepted trade-offs, and dataframe/ECharts follow-ups.

## Key decisions and trade-offs

- Keep policy inside the Vega-Lite hook rather than changing global debounce or
  widget transport behavior.
- Use event causality, not a shorter timeout, to distinguish gestures.
- Preserve per-parameter trailing debounce semantics for unrelated continuous
  signals.
- Consolidate release values into one chart-state write; still rely on
  `WidgetStateManager` for standard BackMsg batching.
- Observe release globally so leaving the chart does not strand a held value.
- Delay release completion only to the end of the current event task, never by
  a timer, so Vega can contribute a release signal without adding user-visible
  latency.
- Flush pending old-view work before finalization and cancel its timers,
  favoring state preservation and deterministic cleanup over allowing detached
  callbacks to fire later.
- Accept the specified loss of intermediate held-brush states and the increase
  to one rerun per rapid click/double-click phase; do not add in-flight-rerun
  coalescing in this feature.
