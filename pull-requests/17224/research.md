# Issue #17195 research: programmatic empty dataframe selection

- **Issue:** https://github.com/streamlit/streamlit/issues/17195
- **Branch:** `lukasmasuch/damascus-v1` (base `origin/develop`)
- **Decision:** **feasible**
- **Phase 4 QA:** **yes** (user-visible row checkbox / highlight)

The bug is real on this branch. It is **not** already fixed. It is **not** a Glide-upstream gap for a first empty apply: Glide honors a controlled empty `GridSelection` when the apply effect actually runs.

## Decision notes

Triage guessed two apply-path gaps. Repro on current develop splits them:

| Hypothesis | Result on this branch |
|---|---|
| Skip identical empty JSON (`processedSelectionStateRef`) | **Confirmed.** Second programmatic empty after a user re-select: Python is empty, toolbar still has "Clear selection", canvas still shows the checked row. |
| Glide does not honor controlled empty `CompactSelection` in `single-row` | **Ruled out for first apply.** First empty clear unchecks the row and removes the toolbar action. |
| Backend rejects empty / omits `selection_state` proto | **Ruled out.** `_validate_selection_state` accepts empty; `value_changed` writes `proto.selection_state`; Python `event.selection` is empty. |
| Widget state vs one-shot proto field | One-shot field is written. Frontend skip prevents applying it the second time. |

The issue’s published 5-step first-clear (user row → "Select the first row" → user row → "Select no row") **succeeds** on this branch. The **same Python-empty / UI-selected split** appears on the next identical empty assignment in that session. That is the gap to fix; it is easy to hit (clear, click a row, clear again) and matches the reporter’s symptom.

## Repro result

Debug app: `work-tmp/debug/repro_17195.py`  
Playwright: `work-tmp/debug/repro_17195_playwright.py`  
App URL used: **http://localhost:3002** (backend http://localhost:8502)  
Session logs: `work-tmp/debug/20261001-133143-repro_17195.py-57917/`

Playwright notes (`work-tmp/debug/repro_17195_playwright_notes.txt`):

| Step | Python empty? | "Clear selection" in DOM | Canvas |
|---|---|---|---|
| 01 initial | yes | 0 | no row checked |
| 02 user click row | no (`rows: [1]`) | 1 | checked |
| 03 "Select the first row" | no (`rows: [0]`) | 1 | row 0 checked — `03-after-select-first-row-dataframe.png` |
| 04 second user click | no (`rows: [2]`) | 1 | checked — `04-after-second-user-row-click-dataframe.png` |
| 05 **first** "Select no row" (issue path) | **yes** | **0** | **cleared** — `05-after-select-no-row-issue-path-dataframe.png` |
| 07 user row then first empty | yes | 0 | cleared — `07-b-after-select-no-row-direct-dataframe.png` |
| 09 programmatic [0] then first empty | yes | 0 | cleared — `09-c-after-select-no-row-from-programmatic-dataframe.png` |
| 11 re-select after a successful empty | no (`rows: [1]`) | 1 | checked — `11-d-reselect-after-empty-dataframe.png` |
| 12 **second identical empty** | **yes** | **1** | **still checked** — `12-d-second-identical-empty-clear-dataframe.png` |

Step 12 is the bug: `st.code(event.selection)` is `{'rows': [], 'columns': [], 'cells': []}` while the grid still shows the previous row (checkbox + pink highlight) and the toolbar still exposes **Clear selection** (`isRowSelected` is still true in React).

Backend log: no Python `Error` / `Exception` / `Traceback`.  
Frontend log: only `Cannot send rerun backMessage when disconnected from server` on Playwright reloads (startup/navigation), not a dataframe exception.

## Architecture + code path

### 1. Session-state assignment (backend)

```python
st.session_state["data"] = {"selection": {"rows": [], "columns": [], "cells": []}}
```

must run **before** `st.dataframe(..., key="data")` on that rerun.

- `SessionState.__setitem__` puts the value in `_new_session_state` (`lib/streamlit/runtime/state/session_state.py` ~845–862).
- `is_new_state_value(user_key)` is `user_key in self._new_session_state` (~762–764), **regardless of whether the JSON is empty or equal to the previous value**.
- `register_widget` therefore sets `value_changed=True` (~1776–1792).

Empty assignment is not dropped as “default”.

### 2. Validation + `selection_state` proto

`st.dataframe` with `on_select != "ignore"` registers a string widget (`lib/streamlit/elements/arrow.py` ~1280–1364).

On `widget_state.value_changed`:

1. `_validate_selection_state` (~460–570) accepts empty lists. Empty in / empty out (`lib/tests/streamlit/elements/arrow_dataframe_test.py` `test_empty_selection_returns_empty`, ~1112–1123). `single-row` keeps at most one row; it does **not** coerce empty → `[0]` (that is `single-row-required` only, ~525–530).
2. `proto.selection_state = json.dumps(validated_state)` (~1346). Empty is always:

   `{"selection": {"rows": [], "columns": [], "cells": []}}`

   Python `json.dumps` spacing is stable, so this string is **byte-identical** every time.
3. Enqueue with `has_one_shot_effect=True` (~1347–1352).
4. Return the validated empty `DataframeState` (Python UI output is already empty on this rerun).

Proto field: `optional string selection_state = 11` in `proto/streamlit/proto/Dataframe.proto` ~44–47. Comment: present only when selection changed programmatically; absent → frontend owns selection.

`has_one_shot_effect` is copied onto `Element` in `lib/streamlit/delta_generator.py` ~589–590.

`ForwardMsg.hash` includes the full delta (including `selection_state` and `has_one_shot_effect`); metadata is excluded (`lib/streamlit/runtime/forward_msg_cache.py` `populate_hash_if_needed`). Two empty programmatic messages hash the same and can be sent as `ref_hash` after the first.

### 3. Frontend payload reuse

`AppRoot.applyDelta` (`frontend/lib/src/render-tree/AppRoot.ts` ~238–270):

- If `canReuseElementPayload` (~53–66), the **previous** `element` object is kept (same reference).
- Reuse requires matching `elementHash` and `!nextElement.hasOneShotEffect`.

Programmatic empty therefore arrives as a **fresh** proto (`hasOneShotEffect=true`). That is why the first empty apply works. Reuse does **not** strip `selection_state` on that message.

`ElementNodeRenderer` passes `element={dataframeProto}` into `DataFrame` (`frontend/lib/src/components/core/Block/ElementNodeRenderer.tsx` ~721–729). Widget `key={dataframeProto.id}` is stable, so `DataFrame` does **not** remount. `processedSelectionStateRef` and `gridSelection` survive reruns.

### 4. Parse empty → `GridSelection` (works)

`parseSelectionStateToGridSelection` (`frontend/lib/src/components/widgets/DataFrame/hooks/useWidgetState.ts` ~67–151):

- `returnEmptySelection=true` (programmatic path, ~613) returns `{ rows: CompactSelection.empty(), columns: empty, current: undefined }` instead of `undefined`.
- Unit test: `useWidgetState.test.ts` `returns empty selection for clearing (not undefined)` ~1237–1275.

`getProgrammaticSelectionState` (~564–631) also `setStringValue(..., fromUser: false)` so widget manager matches the empty JSON.

### 5. Apply effect (the gap)

`DataFrame.tsx` ~442–444, ~664–706:

```ts
const processedSelectionStateRef = useRef<string | null>(null)

useEffect(() => {
  if (
    !element.selectionState ||
    element.selectionState === processedSelectionStateRef.current
  ) {
    return
  }
  processedSelectionStateRef.current = selectionState
  const programmaticSelection = getProgrammaticSelectionState(...)
  if (programmaticSelection) {
    processSelectionChange(programmaticSelection, { shouldSync: false })
  }
}, [element.selectionState, ...])
```

History: shipped in #13594 (`e20270ba264`) as proto mutation `element.selectionState = null` after consume. #15008 (`d2106b19a5f`, May 2026) replaced mutation with this **string** ref so dataframe payloads can be reused without mutating protobuf.

Effect:

1. First empty JSON: ref is `null` or a non-empty JSON → apply → `processSelectionChange(empty, { shouldSync: false })` → `setGridSelection(empty)` (`useSelectionHandler.ts` ~219–220). UI clears (repro 05/07/09/10).
2. User clicks a row: widget syncs a non-empty value; this rerun has **no** `selection_state` (not `value_changed` on the dataframe). Effect hits `!element.selectionState` and returns. **Ref still holds the empty JSON.**
3. Second "Select no row": backend sends the same empty JSON + `hasOneShotEffect`. Effect sees `element.selectionState === processedSelectionStateRef.current` and **returns without calling `processSelectionChange`**. React `gridSelection` stays on the user row. Python is already empty from session state.

Empty `GridSelection` objects are truthy, so `if (programmaticSelection)` is not the skip. Toolbar "Clear selection" (`DataFrame.tsx` ~1020–1038) is gated on `isRowSelected` (`gridSelection.rows.length > 0`), which is why it remains after step 12.

`onGridSelectionChange` (`DataFrame.tsx` ~1263–1280) is unrelated to this skip: the apply function never runs.

## Root cause (most likely)

**Skip-identical-empty-JSON via `processedSelectionStateRef`.**

Evidence:

- Code: `DataFrame.tsx` 671–676 compares the one-shot JSON string, not proto object identity and not “this rerun’s one-shot”.
- Empty JSON is always the same `json.dumps` output.
- Repro 12: Python empty, React still selected, canvas still checked. First empty (different JSON than the previous programmatic `[0]`, or ref was null) clears Glide correctly.
- Original consume-by-mutation (`element.selectionState = null`) would re-apply a **new** proto with the same empty string. The #15008 string ref does not.

Not Glide-controlled-empty for the confirmed failure (first empty visually clears).  
Not backend validation / missing proto (Python + first-clear UI prove the payload is applied once).

## Existing tests and gaps

### Backend (`lib/tests/streamlit/elements/arrow_dataframe_test.py`)

- `_validate_selection_state` empty → empty (~1112–1123).
- `DataframeSelectionSerde.deserialize` empty default (~1378, ~1440).
- `test_programmatic_selection_returns_attribute_dictionary` (~1493–1541): AppTest, **non-empty** `[1]`, attribute access (#14454). No empty-clear, no proto `selection_state` assertion for empty.

No test that `value_changed` empty writes `proto.selection_state` / `has_one_shot_effect`.

### Frontend unit

- `useWidgetState.test.ts`: parser returns empty `GridSelection` (not `undefined`) for programmatic clear (~1237–1275). Does not drive `DataFrame` apply / skip-ref.
- `useSelectionHandler.test.ts`: `clearSelection` / `processSelectionChange` with empty rows. Does not go through the one-shot effect.
- `DataFrame.test.tsx` ~830–838: **only** initial non-empty `selectionState` → "Clear selection" appears. No rerender empty, no second identical empty after a simulated row click.

### E2E (`e2e_playwright/st_dataframe_selections.py` / `_test.py`)

- App pre-sets `programmatic_row_selection_df` to rows `[1, 3]` (`st_dataframe_selections.py` ~297–337) and has "Clear dataframe selection".
- `test_programmatic_row_selection_via_session_state` (~970–1041): non-empty change + snapshot of **initial** pre-set UI. After "Set selection to rows 0, 2, 4" it only checks markdown, then a manual toggle. Comment ~1023–1029: canvas state is not DOM-observable, so they `wait_for_timeout(250)` before clicking.
- `test_programmatic_clear_row_selection_via_session_state` (~1044–1070): **one** clear from the pre-set `[1, 3]`. Asserts **Python markdown only**. No snapshot, no toolbar, no second clear after a user row click.

That e2e would still pass with the skip-ref bug (it never sends empty JSON twice in one mount).

## Proposed minimal fix (do not implement here)

Restore one-shot semantics from #13594 without mutating proto.

**Preferred (smallest, matches original mutation):** in the `DataFrame.tsx` apply effect (~670–706):

1. If `!element.selectionState`, set `processedSelectionStateRef.current = null` and return. User row clicks (and any rerun without the one-shot field) clear the skip token so a later identical empty JSON applies.
2. Keep the “already processed this string” guard only as a no-op for re-renders of the **same** one-shot payload.

**Slightly stronger, still local:** skip by **proto object identity** (`processedElementRef.current === element`) instead of JSON string. `hasOneShotEffect` already forces a new proto per programmatic write, so a second empty delivery applies even if JSON matches. Same-object re-renders still skip.

Do **not** need to change Glide props, `parseSelectionStateToGridSelection`, or backend validation.

Do **not** `sync` empty with `fromUser: true` (would extra-rerun). Keep `processSelectionChange(empty, { shouldSync: false })`; first-clear screenshots show that updates the grid.

Optional extra (not required): if parsed rows/columns/cells are all empty, call existing `clearSelection()` instead of `processSelectionChange`. Same React state; toolbar already uses `clearSelection`.

### Files to touch

| File | Change |
|---|---|
| `frontend/lib/src/components/widgets/DataFrame/DataFrame.tsx` | Fix skip in the programmatic `selectionState` effect (~664–706). |
| `frontend/lib/src/components/widgets/DataFrame/DataFrame.test.tsx` | Rerender: apply empty after a row is selected; apply empty, simulate `onGridSelectionChange` with a row, rerender **same** empty JSON, assert "Clear selection" **gone**. Today ~830–838 only covers non-empty initial apply. |
| `e2e_playwright/st_dataframe_selections_test.py` | After existing first clear, `select_row`, then clear again. Assert Python empty **and** no row highlight (snapshot of programmatic df, or hover + "Clear selection" absent). Extend `test_programmatic_clear_row_selection_via_session_state` rather than a new app. |
| `e2e_playwright/st_dataframe_selections.py` | Only if a `single-row` block is needed to match the issue; current clear coverage is `multi-row`, which hits the same skip. |

No proto / `arrow.py` change required unless you add a generation/nonce (`setValue`-style). Other widgets use a boolean `setValue` plus `has_one_shot_effect`; dataframe uses presence of `selection_state`. Resetting the ref (or object-identity skip) is enough.

## Risks / edge cases

- **First-load empty vs later clear:** first load has no `selection_state`; UI starts empty. Fine. Later clear is the one-shot path.
- **First empty in a session:** works today; keep it working. Reset-on-absent must not re-apply a **stale non-empty** `selection_state` still hanging on a reused payload after a user click. Hashes include `selection_state`, and user-click reruns omit the field (`hash` differs → no reuse of the one-shot proto). Object-identity skip avoids this class of bug.
- **Two "Select no row" clicks with no user select in between:** second is a no-op (UI already empty). Harmless either way.
- **Multi-row / columns / cells:** same skip for any identical JSON, including empty columns/cells. Fix is mode-agnostic.
- **`single-row-required`:** `_validate_selection_state` rewrites empty rows to `[0]` when `num_rows > 0`. Not this issue.
- **Sorted grid:** `getProgrammaticSelectionState` maps original→display indices; empty has nothing to map. Fine.
- **React Strict Mode:** double-invoking the effect with the same proto is why a skip exists; object identity still prevents a loop.
- **ForwardMsg `ref_hash`:** second empty may be a cached copy of the first empty message; still a new JS object when not reused in `AppRoot`, so object-identity skip reapplies; string skip does not.

## Related

- #10128 / #13594 — programmatic selections (parser already returns empty for clear).
- #14454 / #14455 — `AttributeDictionary` on programmatic return (Python-only).
- #15008 — payload reuse; introduced the string ref that causes this skip.
- #16388 — similar Python-cleared / UI-stale pattern on another widget (`del` vs empty assignment).

## Phase 4 QA

**Yes.** User-visible: row checkbox, row highlight, toolbar "Clear selection". Cover:

- Issue path first clear (should stay green).
- Clear → click a row → clear again (the regression).
- Multi-row and column/cell empty if cheap.
- `single-row` as in the issue.
