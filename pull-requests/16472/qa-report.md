# QA Report: `commit_edits` callback for `st.data_editor`

## Summary
- **Date:** 2026-08-11
- **Branch:** `lukasmasuch/brussels` (base `develop`)
- **Feature:** optional `commit_edits` callback on `st.data_editor` (transactional write-back)
- **Overall verdict:** ✅ **PASS with one Medium-severity issue.** The feature meets the spec for
  all core behaviors (success/reject/failure semantics, disable-in-flight, fragments, all `num_rows`
  modes, call-time validation, return-type preservation, and regression safety). One real
  usability/correctness defect was found: a naive callback that returns `edited_df` after a **row
  addition** fails validation with a **misleading** error, even for unchanged string columns.
- **The specifically-suspected item #9 (toolbar "Delete row(s)") does NOT reproduce** — toolbar
  delete commits correctly in commit mode.

### Tallies
| Suite | Result |
|-------|--------|
| Authoritative E2E (`st_data_editor_commit_edits_test.py`) | **7/7 passed** |
| Call-time validation + return-type (AppTest) | **7/7 passed** |
| Exploratory Playwright (fresh-session, robust) | **All targeted scenarios pass**; 1 defect found |

## How testing was performed
- **App:** `work-tmp/qa-brussels/test_app.py` (14 editors covering every scenario), served via
  `make debug` at `http://localhost:3002`.
- **Backend/validation:** `work-tmp/qa-brussels/validation_test.py` (AppTest; call-time errors +
  return-type round-trips).
- **Interactive:** `work-tmp/qa-brussels/qa_test.py` (single-session sweep),
  `work-tmp/qa-brussels/qa_focus.py` (fresh session per case + robust cell-open retry),
  `work-tmp/qa-brussels/qa_slowadd.py` (deterministic add-row reproduction),
  `work-tmp/qa-brussels/qa_probe.py` (DOM probe).
- **Ground truth:** the repo's own E2E suite `make run-e2e-test st_data_editor_commit_edits_test.py`.

> Note on method: my first single-session Playwright sweep produced several false failures caused by
> (a) flaky `dblclick`-to-open-cell interactions and (b) edit/session-state carryover between cases
> on shared editors. Re-running each case in a **fresh browser session** with a **retry-until-open**
> helper cleared all of them, and the authoritative E2E suite passed 7/7. Those were test artifacts,
> not product bugs.

## Test results

### Passed
| ID | Scenario | Evidence |
|----|----------|----------|
| RENDER | 14 editors render; no commit runs on load; no exceptions | E2E `test_editors_render_without_error`; probe |
| F1 | Success commit: cell edit transformed (uppercased) + persisted; committed value shown; pending edits cleared (verified via unrelated rerun → empty state) | E2E + exploratory |
| F2 | Reject/revert: callback returns `source_df` → edits clear, baseline shown, `st.warning` visible, callback not re-invoked on unrelated rerun | E2E + `qa_focus` |
| F3 | Failure: callback raises → standard exception UI + edit preserved; editor re-enabled; a NEW edit re-invokes; unrelated rerun does NOT retry and clears the exception | E2E + `qa_focus` |
| F4/F5 | Dynamic add + delete; **consecutive row-count-changing commits with no intervening rerun** (delete then add) both commit (identity-stability fix) | E2E + exploratory |
| F6a | `num_rows="add"` commit works (toolbar add) | exploratory |
| F6b | `num_rows="delete"` commit works (hotkey delete) | exploratory |
| F7 | Disable-in-flight: add/delete affordances removed while the commit run is in flight, then re-enabled after completion | E2E + exploratory (see caveat under BUG-1) |
| F9 | Fragment: commit_edits editor inside `@st.fragment` commits and re-enables on fragment completion | E2E + `qa_focus` |
| F8 | Return-type preservation: list-of-dicts input → returns `list`; numpy input → returns `ndarray`; list-of-dicts cell-edit commit round-trips and persists | AppTest + exploratory markers |
| V1 | `commit_edits` without `key` → `StreamlitAPIException` (exact spec message) | AppTest |
| V2 | `commit_edits` + `on_change` → exception (exact message) | AppTest |
| V3 | `commit_edits` inside `st.form` → exception (exact message) | AppTest |
| V4 | `commit_edits` with `pandas.Styler` → exception (exact message) | AppTest |
| V5 | `commit_edits` async callback → exception (exact message) | AppTest |
| **#9** | **Toolbar "Delete row(s)"** in commit mode: select row → click toolbar delete → row deleted **and committed** (`count 3→2`, `calls 0→1`, `deleted_rows:[0]`), matching the plain editor and the hotkey path | `qa_focus` (fresh session) |
| R1 | Plain `st.data_editor` (no `commit_edits`) editing works normally | E2E-adjacent + `qa_focus` |
| R2 | `st.dataframe` renders normally (14 grids total, no exceptions) | probe (see note) |

Exact call-time messages verified:
- `st.data_editor: commit_edits requires a stable widget identity. Pass a key= argument so edit state can be preserved across reruns.`
- `st.data_editor: commit_edits cannot be combined with on_change. Use commit_edits alone for transactional write-back.`
- `st.data_editor: commit_edits is not supported inside forms.`
- `st.data_editor: commit_edits does not support pandas.Styler input.`
- `st.data_editor: commit_edits does not support async callbacks.`

### Item #9 (toolbar "Delete row(s)") — detailed conclusion
This was flagged as a suspected issue. **It does not reproduce.** In a fresh session:
- **Commit editor** (`num_rows="dynamic"`, `commit_edits` set): select a row → hover → click the
  toolbar **"Delete row(s)"** → the row is deleted and the commit callback runs
  (`tb-commit-count` 3→2, `tb-commit-calls` 0→1). Evidence:
  `work-tmp/qa-brussels/focus_tb_commit_after.png`.
- **Plain editor** (same, no `commit_edits`, control): toolbar delete drops the row (`3→2`).
  Evidence: `work-tmp/qa-brussels/focus_tb_plain_after.png`.
- **Hotkey delete** on the commit editor (control): also commits (`3→2`, calls `0→1`).

The earlier one-off appearance of "toolbar delete not committing" during my long single-session
sweep was a **state-carryover artifact** (the editor's row count had already been reduced by a prior
toolbar-delete step, so the follow-up hotkey step operated on an unexpected grid state). It did not
reproduce once each case ran in isolation. The spec-verification doc's suspicion about the toolbar
"blurring the selection before deletion" was **not** observed.

## Issues found

### BUG-1 (Medium): `return edited_df` after a row addition raises a misleading validation error
- **Severity:** Medium (real DX/correctness gap on a primary path; has a workaround; the documented
  examples happen to avoid it).
- **Scenario:** any `num_rows="add"`/`"dynamic"` commit editor whose callback returns the provided
  `edited_df` (or a frame derived from it, e.g. `edited_df.reset_index(drop=True)`) after the user
  **adds a row**.
- **Symptom:** `StreamlitAPIException: st.data_editor: commit_edits must preserve the column data
  types and nullability of the source dataframe.` — even though the user changed **no** column
  type and **no** nullability. Evidence: `work-tmp/qa-brussels/slowadd_result.png`.
- **Steps to reproduce:**
  1. `df = pd.DataFrame({"item": ["s1", "s2"]})` (plain string column).
  2. `st.data_editor(df, key="e", num_rows="dynamic", commit_edits=lambda s, e, edits: e)`.
  3. Click the toolbar **Add row**.
  4. → exception is shown; the pending add is preserved.
- **Expected:** the commit succeeds (the callback returned the edited frame unchanged in type), or at
  minimum the error accurately describes the incompatibility.
- **Actual:** validation rejects the frame, and the message blames "data types and nullability"
  which did not change.
- **Root cause (pinned):** `_validate_edited_dataframe_compatibility`
  (`lib/streamlit/elements/widgets/data_editor.py:822`) compares Arrow fields via
  `str(field.type)`. The **baseline** frame converts to Arrow `large_string`, but the
  **row-addition** code path (`_assign_row_values` → `df.loc[label] = {...}` in
  `_apply_dataframe_edits`) yields a pandas object column that `pa.Table.from_pandas` infers as
  Arrow **`string`**. So the comparison is `('item','string',True) != ('item','large_string',True)`
  and it raises. Verified directly:

  ```text
  baseline fields: [('item', 'large_string', True)]
  edited   fields: [('item', 'string',       True)]   # after df.loc[...] add
  VALIDATION RAISED: ... must preserve the column data types and nullability ...
  ```

  Building the same data fresh — `pd.DataFrame({"item": ["s1","s2",None]})` — infers `large_string`
  and validates fine; and adding a `None` to a numeric column legitimately promotes `int64→double`
  (a genuine, defensible rejection). The string case, however, is a **false rejection** driven by an
  internal `large_string`/`string` inference inconsistency, not by any user-visible change.
- **Why cell edits and deletes don't hit it:** cell edits use `df.iat[...]` and deletes drop rows;
  both keep the column as `large_string`. Only the **add** path flips it to `string`. This matches
  the observed pass/fail pattern (F1 success, F6b delete, F8b list-edit, F9 fragment-edit all pass;
  only add-then-`return edited_df` fails).
- **Impact / who hits this:** the *most intuitive* callback for a dynamic editor
  (`commit_edits=lambda s, e, edits: e`, or lightly modifying `edited_df`) fails on row additions
  with a message that points users in the wrong direction (nullability/dtypes). The spec's own
  examples sidestep it by returning a **freshly reloaded** DB frame, but that is not obvious.
- **Workaround (works today):** rebuild the frame instead of returning `edited_df` directly, e.g.
  `pd.DataFrame(edited_df.to_dict("list"))` / reload from source — this restores `large_string`.
  Confirmed working in the app's `commit_orders`/`commit_add` editors (F4/F5, F6a pass).
- **Recommendations:**
  1. Normalize the callback result through the **same** Arrow conversion as the baseline before
     comparing (or treat `string`/`large_string` — and other equivalent Arrow encodings — as equal
     in `_arrow_fields`), so logically-unchanged frames aren't rejected.
  2. If it must still reject, make the message specific (report the offending column and the actual
     `expected` vs `got` Arrow types) so the "nullability/data types" text isn't misleading.
  3. Consider normalizing the added-row path so `_apply_dataframe_edits` preserves the baseline
     Arrow string encoding.

### OBS-1 (Low): existing E2E disable-in-flight test masks BUG-1
`test_commit_disables_editor_while_in_flight` (and the shipped `st_data_editor_commit_edits.py`
`commit_slow`) adds a row and returns `edited_df`, which triggers BUG-1. The test still passes
because it only asserts `slow-count == 3` (the count is 3 only because `commit_slow` mutates
`st.session_state.slow_df` **before** it returns, i.e. before validation raises) and that the editor
re-enables. It does **not** assert the absence of an exception. So the disable/re-enable *behavior*
is validated correctly, but the test gives false confidence that this particular commit *succeeds*.
Recommend: (a) change that E2E editor's callback to a schema-preserving rebuild so it exercises a
genuine success, and (b) add an `expect_no_exception` assertion to the in-flight test.

### OBS-2 (Low / by design): callback side effects are not rolled back on a rejected commit
Because `commit_slow` does `st.session_state.slow_df = result` before returning and validation raises
afterward, the app's own session state is left mutated even though the commit was "rejected" and the
edits were preserved. This is consistent with the spec ("the app is responsible for persistence" and
"commit the batch atomically"), but it is a sharp edge worth a one-line docstring caution:
side effects performed before returning are not undone if the returned frame fails validation.

### OBS-3 (Info, not a bug): `st.dataframe(key=...)` does not emit an `st-key-` class
`get_element_by_key("plain_dataframe")` found 0 nodes even though the `st.dataframe` renders fine
(this is why R2 initially looked like a failure in the single-session sweep). Unlike widgets,
`st.dataframe` does not appear to add the `st-key-<key>` CSS class. This is unrelated to
`commit_edits`; noted only as a locator caveat for future tests.

### OBS-4 (Info, by design): commit-run state marker still shows the submitted edit
On the successful-commit render, `st.session_state[key]` still reflects the just-submitted edit
(e.g. `deleted_rows:[0]`); it only clears on the next rerun (the frontend clears with
`fromUi=false`, no extra rerun). This matches the design and the existing E2E tests (which do an
unrelated rerun to observe the cleared state). Not a defect.

## Recommendations (priority order)
1. **Fix BUG-1**: stop rejecting logically-unchanged frames on row additions (normalize the result
   through the baseline's Arrow path or treat `string`/`large_string` as equivalent), and/or fix the
   misleading error message. This is the main thing preventing the simplest callback pattern from
   working on the feature's headline (row add/delete) use case.
2. Harden the disable-in-flight E2E editor to a schema-preserving callback and add an
   `expect_no_exception` assertion (OBS-1).
3. Add a short docstring note that callback side effects before `return` are not rolled back on a
   rejected/failed commit (OBS-2).

## Verdict
The `commit_edits` feature is well-implemented and matches the spec across success, reject-by-return,
raise/preserve, no-auto-retry, disable-in-flight, fragments, all `num_rows` modes, call-time
validation, and return-type preservation; the plain `st.data_editor` and `st.dataframe` paths remain
unaffected (new code is inert without `commit_edits`). The toolbar-delete concern (#9) does not
reproduce. The one blocker for a polished release is **BUG-1**: the most natural add-row callback
(`return edited_df`) is falsely rejected with a misleading error. Recommend fixing BUG-1 (and the
message) before GA; everything else is ready.

## Artifacts (`work-tmp/qa-brussels/`)
- `test-plan.md` — the QA test plan
- `test_app.py` — the comprehensive Streamlit test app (14 editors)
- `validation_test.py` — AppTest call-time + return-type checks (7/7 pass)
- `qa_test.py`, `qa_focus.py`, `qa_slowadd.py`, `qa_probe.py` — Playwright scripts
- `qa_run.log`, `focus_run.log`, `e2e_run.log` — run logs
- Screenshots: `slowadd_result.png` (BUG-1 evidence), `focus_tb_commit_after.png` /
  `focus_tb_plain_after.png` (#9 evidence), `f7_disabled_in_flight.png`, `00_initial_full.png`,
  `overview_top.png`
