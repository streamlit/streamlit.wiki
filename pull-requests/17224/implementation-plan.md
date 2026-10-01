# Implementation plan: #17195 programmatic empty dataframe selection (second identical empty)

- **Issue:** https://github.com/streamlit/streamlit/issues/17195
- **Branch:** `lukasmasuch/damascus-v1` (base `origin/develop`)
- **Decision:** feasible; **not already fixed**
- **Phase 4 QA:** **yes** (row checkbox, row highlight, toolbar **Clear selection**)

Do **not** implement in this file. Fix is local to the DataFrame apply effect plus tests.

## Bug summary

Assigning an empty dataframe selection via `st.session_state` before `st.dataframe(..., key=...)` updates Python (`event.selection` is empty). The **first** empty apply also clears Glide (row unchecked, toolbar **Clear selection** gone).

A **second identical empty JSON** in the same mount, after the user re-selects a row, updates Python again but **does not** clear the grid: the row stays checked/highlighted and **Clear selection** stays in the toolbar.

Empty JSON is always:

```text
{"selection": {"rows": [], "columns": [], "cells": []}}
```

Python `json.dumps` spacing is stable, so every empty programmatic write is **byte-identical**.

## Reproduction notes

Research: `work-tmp/17195-research.md`. Repro: `work-tmp/17195-repro-notes.md`, app `work-tmp/debug/repro_17195.py`.

| Path | Result on this branch |
|---|---|
| Issue 5-step first clear (user row → “Select the first row” → user row → “Select no row”) | **Works.** Python empty, toolbar count 0, canvas cleared (`05-after-select-no-row-issue-path-dataframe.png`). |
| Direct first empty after a user or programmatic row | **Works.** |
| After a successful empty: user re-select → **same** “Select no row” | **Fails.** Python empty, **Clear selection** still in DOM, row still checked (`12-d-second-identical-empty-clear-dataframe.png`). |

The issue’s published first-clear path is **not** the regression. The gap is **clear → click a row → clear again**. Easy to hit; same Python-empty / UI-selected split the reporter described.

Ruled out: Glide ignoring a first controlled empty `GridSelection`; backend dropping empty / omitting `selection_state`; parser returning `undefined` for empty (`useWidgetState.test.ts` already covers empty → empty `GridSelection`).

## Root cause

`processedSelectionStateRef` in `DataFrame.tsx` (~442–444, apply effect ~664–706) skips apply when `element.selectionState === processedSelectionStateRef.current`.

Shipped in #15008 as a **string** skip so payloads can be reused without mutating protobuf. Original #13594 consumed by `element.selectionState = null`, so a **new** proto with the same empty string would apply again.

Sequence:

1. First empty JSON: ref is `null` or a different string → `processSelectionChange(empty, { shouldSync: false })` → UI clears.
2. User clicks a row. Widget syncs a non-empty value. That rerun has **no** `selection_state` (not `value_changed`). Effect hits `!element.selectionState` and **returns**. **Ref still holds the empty JSON.** `DataFrame` does not remount (`key={dataframeProto.id}` is stable).
3. Second empty write: backend sends the same string + `hasOneShotEffect`. Effect runs (`undefined` → empty string) but the equality guard **returns without** `processSelectionChange`. React `gridSelection` stays on the user row. Toolbar **Clear selection** is gated on `isRowSelected` (`gridSelection.rows.length > 0`) (~1020–1038).

`if (programmaticSelection)` is not the skip: empty `GridSelection` is truthy.

## Relevant existing patterns

- Apply effect already uses `getProgrammaticSelectionState` + `processSelectionChange(..., { shouldSync: false })`. Keep that. Do not `sync` with `fromUser: true`.
- Toolbar **Clear selection** is the unit/e2e observable for Glide selection (`DataFrame.test.tsx` `queryByLabelText("Clear selection")`; e2e `toolbar_buttons.get_by_label("Clear selection")`).
- `selectRow()` in `DataFrame.test.tsx` (~123–129) already drives `onGridSelectionChange`.
- `render()` from `~lib/test_util` is RTL and **returns `rerender`**. Existing use: “hides the search overlay…” (~528–550).
- `renderRowSelectionDataFrame` (~148–161) **drops** the render result and remounts if called again. Regression tests **must not** remount (ref would reset and hide the bug).
- E2E app `e2e_playwright/st_dataframe_selections.py` (~294–337): `programmatic_row_selection_df` pre-set to `[1, 3]`, **Clear dataframe selection** writes the empty JSON, multi-row. Same skip as `single-row`; no new app.
- `test_programmatic_clear_row_selection_via_session_state` (~1044–1070): **one** clear, Python markdown only. Would still pass today.
- Canvas click after programmatic apply: `wait_for_timeout(250)` + comment (~1023–1029) — selection is not DOM-observable.
- Toolbar absence: `test_single_row_required_selection` / `test_clear_selection_via_toolbar` (~514–537): `stElementToolbar` → `stElementToolbarButton` → `get_by_label("Clear selection")` count.
- Parser/backend empty handling already tested; do not retouch unless a tiny proto assertion is added (not required).

## Files to create or modify

| File | Change |
|---|---|
| `frontend/lib/src/components/widgets/DataFrame/DataFrame.tsx` | Reset skip token when the one-shot field is absent. Keep string skip only for re-renders of the **same** payload. |
| `frontend/lib/src/components/widgets/DataFrame/DataFrame.test.tsx` | Return `rerender` from the row-selection helper (or a sibling factory). First-empty-clear + second identical empty after simulated row click. |
| `e2e_playwright/st_dataframe_selections_test.py` | Extend `test_programmatic_clear_row_selection_via_session_state` with toolbar + second clear. |

**Do not change:** proto, `arrow.py`, Glide, `parseSelectionStateToGridSelection` / `useWidgetState.ts`, `st_dataframe_selections.py` (existing Clear button + multi-row is enough). No new e2e app. Skip Python unit tests.

## Implementation steps

1. **Apply-effect skip (preferred: reset-on-absent)** in `DataFrame.tsx` ~670–706:

   - If `!element.selectionState`: set `processedSelectionStateRef.current = null` and `return`. User-click reruns (and any rerun without the one-shot field) clear the skip token so a later identical empty JSON applies.
   - Else if `element.selectionState === processedSelectionStateRef.current`: `return` (no-op for React Strict Mode / same-payload re-renders).
   - Else: existing path — store the string, `getProgrammaticSelectionState`, `processSelectionChange(..., { shouldSync: false })` if truthy.

   Update the comment to describe consume-without-mutation (original #13594 semantics).

   Acceptable alternative: skip by proto **object identity** (`processedElementRef.current === element`). Prefer reset-on-absent: smaller, matches consume-on-absent, no extra ref.

2. **Do not** mutate `element.selectionState`. **Do not** change Glide props, parser, or backend.

3. **Unit tests** — see below. Capture `rerender` from one `render()`; reuse one `widgetMgr`.

4. **E2E** — extend the existing clear test; do not add a `single-row` block unless the unit+e2e gap is still unclear after the multi-row path (same skip).

## Test strategy

### Unit (`DataFrame.test.tsx`)

Toolbar **Clear selection** is the assertion (`getByLabelText` / `queryByLabelText`). Do not inspect the ref.

Refactor `renderRowSelectionDataFrame` (or add a small factory) so tests can `rerender` with a new `DataframeProto` and the **same** `widgetMgr`. Calling `render()` again remounts and **cannot** reproduce the bug.

Empty payload constant (same string twice), e.g. `JSON.stringify({ selection: { rows: [], columns: [], cells: [] } })`.

**Keep** `applies programmatic selection from selectionState` (~830–838): non-empty `selectionState` → **Clear selection** present.

**First-empty-clear** (works today; must stay green): `rerender` from a non-empty programmatic selection (or user `selectRow`) to empty JSON → `queryByLabelText("Clear selection")` **not** in the document.

**Regression (the bug).** Effect only re-runs when `element.selectionState` **changes**, and reset-on-absent only fires when the field is **missing**. Sequence must include that gap:

1. Apply empty JSON (or apply a row then empty). Assert **Clear selection** gone.
2. `selectRow(...)` via existing `onGridSelectionChange` helper. Assert **Clear selection** present.
3. `rerender` with **no** `selectionState` (user-click rerun / one-shot consumed). Ref must survive; this is what clears the skip token after the fix.
4. `rerender` the **same** empty JSON string as step 1. Assert **Clear selection** gone.

Negative: after step 4, **Clear selection** must not remain. A remount-only test would pass without the fix — do not add one as the only coverage.

### E2E (`st_dataframe_selections_test.py`)

Extend `test_programmatic_clear_row_selection_via_session_state` (reuse `_get_programmatic_row_selection_df`, `click_button(..., "Clear dataframe selection")`, `select_row`, `expect_prefixed_markdown`). `expect`, not `assert`. One targeted negative: toolbar **Clear selection** count 0 after clears.

1. Keep initial `[1, 3]` + first **Clear dataframe selection** + Python empty + existing `[1, 3]` must-not-appear check.
2. After first clear: toolbar **Clear selection** count **0** (`stElementToolbar` / `stElementToolbarButton` / `get_by_label("Clear selection")`, same as ~187–191 / ~514–527).
3. `canvas.scroll_into_view_if_needed()`, `wait_for_timeout(250)` with the existing comment (~1023–1029), `select_row` (e.g. position `2` → row index `1`, same as the sibling programmatic test). `wait_for_app_run`. Python has that row; toolbar **Clear selection** present (or button count 5).
4. Click **Clear dataframe selection** again. Python empty **and** `get_by_label("Clear selection")` count **0**.

No snapshot required unless a later visual check is cheap; toolbar + markdown is enough (canvas pixels are not DOM-observable).

### Python unit

Skip. `_validate_selection_state` already accepts empty. No proto/nonce change.

### How to verify

1. **Manual / debug (Phase 4):** from repo root, `make debug work-tmp/debug/repro_17195.py`. After servers are healthy, run `work-tmp/debug/repro_17195_playwright.py` (see `work-tmp/17195-repro-notes.md` for `STREAMLIT_APP_URL`). First empty (step 05) must stay green. Step 12 (second identical empty) must clear the row and drop **Clear selection**. Spot-check checkbox + highlight in the browser.
2. **Unit:** from `frontend/`, `yarn test lib/src/components/widgets/DataFrame/DataFrame.test.tsx` (or `yarn test -t "selectionState"` on that file).
3. **E2E:** `make frontend-fast` if the frontend changed, then  
   `make run-e2e-test e2e_playwright/st_dataframe_selections_test.py::test_programmatic_clear_row_selection_via_session_state`  
   Ignore snapshot mismatches unless this test starts taking snapshots.

## Phase 4 QA

**Yes.** User-visible: row checkbox, row highlight, toolbar **Clear selection**. Cover issue-path first clear (stay green) and clear → click a row → clear again (the regression). Multi-row in the existing e2e app is enough; `single-row` is the same skip.

## Out of scope

- Proto mutation, `has_one_shot_effect` / generation nonce, Glide, parser, backend validation.
- Calling `clearSelection()` instead of `processSelectionChange(empty)` (optional, not required).
- New e2e app or column/cell second-empty coverage (same string skip; row path is the repro).
