# QA Report: delete a widget key resets the widget (issue #16388)

> **Status update, after this report: Issue 1 is fixed.** This report describes the code as it
> was when QA ran it. The fix now records the widget's value at delete time and compares it with
> the value the frontend sends on the consuming run. A user change that arrives after a
> script-body delete is newer than the delete, so it wins and `on_change` fires. A plain resend
> of the deleted value still triggers the reset. Repros A, B, and C were re-run in Chromium and
> all pass. Notes 1, 2, and 3 below still stand. Note 2 is now covered in the user-facing
> documentation. See section 5 of `issue-16388-implementation-plan.md` for the final design.

## Summary

- **Date:** 2026-08-10
- **Branch:** `issue-16388` (worktree `/Users/bnisco/omniboard-worktrees/streamlit/issue-16388`)
- **Base:** `origin/develop` at `e26edee3c6`
- **Browser assertions:** 128
- **Passed:** 128
- **Failed:** 0
- **Blocked:** 0
- **Behavior probes with no fixed expectation (recorded as observations):** 13
- **Widget types covered:** 18
- **Python unit tests:** pass
- **E2E suites:** pass

## Overall status

**PASS, with one major finding and three notes.**

The fix does what it promises. A delete returns the widget to its default in the browser
and in Python. The reset is one-shot, so the user can change the widget again. This holds
for 18 widget types, for `pop()` and `clear()`, for a `bind="query-params"` widget, inside
a form, inside a fragment, across a page switch, and for a `persist_state` widget.

One behavior change needs a decision before merge. A deferred reset consumes the user's
next change to the same widget. The user's input disappears with no message. The
documentation in this change states the opposite. See Issue 1.

## Test environment

- Debug server: `make debug work-tmp/qa-issue-16388/test_app.py`, app URL `http://localhost:3001`
- Log directory: `work-tmp/debug/20260810-113141-test_app.py-15157/`
- Browser: Chromium only, headless, viewport 1400x1000
- QA app: `work-tmp/qa-issue-16388/test_app.py` plus `work-tmp/qa-issue-16388/pages/*.py`
- QA script: `work-tmp/qa-issue-16388/qa_test.py`
- Backend comparison probe: `work-tmp/qa-issue-16388/apptest_probe.py`
- Raw results: `work-tmp/qa-issue-16388/results_*.json`
- Screenshots: `work-tmp/qa-issue-16388/*.png`

## Source documentation read

- `work-tmp/issue-16388-implementation-plan.md`, all sections
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/session-state.md`,
  section "Resetting a widget by deleting its key"
- `lib/streamlit/runtime/state/session_state.py` (the whole backend change)
- `e2e_playwright/st_session_state_widget_reset.py` and `..._test.py`
- No agent-wiki documents exist for this work. No pull request exists for the branch, so
  `agent-wiki/pull-requests/<n>/` does not apply.

## Test plan executed

The plan lives in `work-tmp/qa-issue-16388/test-plan.md`. It has six groups plus two extra
groups that this run added after the first findings:

| Group | Page | Covers |
|-------|------|--------|
| repro | `/repro` | the exact repro, an unkeyed widget, a plain key, `on_change` |
| widgets | `/widgets` | 18 widget types, delete in a callback |
| scope | `/scope` | script-body delete, `clear()`, `pop()`, a widget the run does not render |
| bound | `/bound` | `bind="query-params"`, unrelated params, a second bound widget |
| formfrag | `/formfrag` | `st.form` with and without a pending edit, `st.fragment` |
| edge | `/edge` | delete on every run, delete before the widget renders |
| extra | `/extra` | `persist_state` widget, `st.file_uploader` (documented gap) |
| multi | `/multi_a`, `/multi_b` | delete, switch pages, come back |

## Test results

### 1. The exact repro from the issue

Each row shows the value rendered in the input and the value the script returned.

| ID | Step | Expected | Observed | Status |
|----|------|----------|----------|--------|
| R0 | initial render | input `default`, returned `'default'` | input `default`, returned `'default'` | PASS |
| R1 | click Populate | input `hello`, returned `'hello'` | input `hello`, returned `'hello'` | PASS |
| R2 | click Delete | input `default`, returned `'default'` | input `default`, returned `'default'` | PASS |
| R3 | click Noop | input `default`, returned `'default'` | input `default`, returned `'default'` | PASS |
| R4 | type `typed` | input `typed`, returned `'typed'` | input `typed`, returned `'typed'` | PASS |
| R5 | click Noop again | input `typed`, returned `'typed'` | input `typed`, returned `'typed'` | PASS |

R2 and R3 are the two assertions that fail on `develop`. Screenshot:
`work-tmp/qa-issue-16388/r2_after_delete.png`.

### 2. Every widget type, delete in a callback

The script changed all 18 widgets, then a button callback deleted all 18 keys. Each row
lists the changed value, then the value after the delete. The "UI" column reads the widget
itself, not the session-state readout. Both were asserted for every row.

| ID | Widget | Changed to (UI) | After delete (UI) | Default expected | Status |
|----|--------|-----------------|-------------------|------------------|--------|
| W.w_text | `st.text_input` | `tchanged` | `tdefault` | `tdefault` | PASS |
| W.w_area | `st.text_area` | `achanged` | `adefault` | `adefault` | PASS |
| W.w_num | `st.number_input` | `7` | `1` | `1` | PASS |
| W.w_slide | `st.slider` | `4` | `3` | `3` | PASS |
| W.w_selslide | `st.select_slider` | `c` | `b` | `b` | PASS |
| W.w_sel | `st.selectbox` | `C` | `A` | `A` | PASS |
| W.w_multi | `st.multiselect` | `B` | no tags | no tags | PASS |
| W.w_radio | `st.radio` | `B` | `A` | `A` | PASS |
| W.w_check | `st.checkbox` | checked | unchecked | unchecked | PASS |
| W.w_toggle | `st.toggle` | checked | unchecked | unchecked | PASS |
| W.w_color | `st.color_picker` | `rgb(0, 255, 0)` | `rgb(255, 0, 0)` | `rgb(255, 0, 0)` | PASS |
| W.w_date | `st.date_input` | `2025/06/15` | `2024/01/01` | `2024/01/01` | PASS |
| W.w_time | `st.time_input` | `10:45` | `08:30` | `08:30` | PASS |
| W.w_pills | `st.pills` | `B` | none selected | none selected | PASS |
| W.w_seg | `st.segmented_control` | `B` | none selected | none selected | PASS |
| W.w_feedback | `st.feedback` | Thumbs down | none selected | none selected | PASS |
| W.w_dt | `st.datetime_input` | `2025/06/15, 10:45` | `2024/01/01, 08:30` | `2024/01/01, 08:30` | PASS |
| W.w_page | `st.pagination` | page `4` | page `2` | page `2` | PASS |

The session-state readout matched the default for all 18. Examples:
`w_multi: []`, `w_pills: None`, `w_feedback: None`,
`w_date: datetime.date(2024, 1, 1)`, `w_dt: datetime.datetime(2024, 1, 1, 8, 30)`,
`w_page: 2`.

| ID | Scenario | Expected | Observed | Status |
|----|----------|----------|----------|--------|
| W2.* | click Noop after the delete | all 18 stay at their default, UI and readout | all 18 stayed at their default | PASS |
| W3 | change `w_text` after the reset | `reused` | `reused` | PASS |
| W3b | click Noop after W3 | `reused` | `reused` | PASS |

Screenshots: `w_all_changed.png`, `w1_after_delete.png`, `w2_after_noop.png`.

Widget types covered from the plan's list in section 5.7: `text_input`, `text_area`,
`number_input`, `slider`, `select_slider`, `selectbox`, `multiselect`, `radio`, `checkbox`,
`toggle`, `color_picker`, `date_input`, `time_input`, `datetime_input`, `pills`,
`segmented_control`, `feedback`, `pagination`. Not covered: `chat_input` (its default is
`None`, so a delete has no visible effect).

### 3. Delete in the script body, after the widget rendered (plan case B)

| ID | Scenario | Expected | Observed | Status |
|----|----------|----------|----------|--------|
| S1 | the delete run | UI `schanged`, returned `'schanged'`, marker `body delete ran` | UI `schanged`, returned `'schanged'`, marker `body delete ran` | PASS |
| S2 | the next plain rerun | UI `sdefault`, returned `'sdefault'` | UI `sdefault`, returned `'sdefault'` | PASS |
| S3 | change the widget, then rerun | `s2` after the rerun | `s2` | PASS |
| S8b | delete earlier in the script body, before the widget renders | UI `predefault`, returned `'predefault'` in the same run | UI `predefault`, returned `'predefault'` | PASS |
| S8c | the next plain rerun | `predefault` holds | `predefault` | PASS |
| S8d | change the widget after S8c | `pre2` | `pre2` | PASS |

The two sides stay consistent during the delete run, exactly as plan section 5.1 case B
describes. Screenshots: `s1_body_delete_run.png`, `s8_pre_render_delete.png`.

### 4. The reset is one-shot

Every group asserts this. All checks pass.

| ID | Scenario | Expected | Observed | Status |
|----|----------|----------|----------|--------|
| R4/R5 | text input after a callback delete | `typed`, holds over a rerun | `typed`, held | PASS |
| W3/W3b | `w_text` after a bulk delete | `reused`, holds over a rerun | `reused`, held | PASS |
| S3 | after a deferred reset | `s2`, holds over a rerun | `s2`, held | PASS |
| S5b | after `pop()` | a later change sticks | held | PASS |
| Q6 | bound widget after the reset | `again` plus `ba=again` in the URL | `again`, `ba=again` | PASS |
| G1c | fragment widget after the reset | `ival2` | `ival2` | PASS |
| G2d | outer widget after the reset | `oval2` | `oval2` | PASS |
| M2 | after a page round trip | `mval2` | `mval2` | PASS |
| C3b | after the reset ate a keystroke (Issue 1) | `cb4` | `cb4` | PASS |
| S8d | after a pre-render delete | `pre2` | `pre2` | PASS |

No widget stayed pinned to its default, apart from the app pattern in Issue 1 repro B,
where the script asks for a reset on every run.

### 5. `st.session_state.clear()` and `st.session_state.pop(key)`

| ID | Scenario | Expected | Observed | Status |
|----|----------|----------|----------|--------|
| S4a | three widgets moved off their defaults | `before_clear`, `C`, checked | `before_clear`, `C`, checked | PASS |
| S4b | `clear()` in a callback | UI `sdefault` / `A` / unchecked, readouts `s_text: 'sdefault'`, `s_sel: 'A'`, `s_check: False` | same | PASS |
| S4c | plain rerun after `clear()` | the defaults hold | held | PASS |
| S5a | `pop("s_text")` in a callback | UI `sdefault`, readout `s_text: 'sdefault'` | same | PASS |
| S5b | plain rerun after `pop()` | the default holds | held | PASS |

Screenshot: `s4_after_clear.png`.

### 6. `bind="query-params"`

The page loaded with an unrelated parameter, `?other=keepme`. Two bound widgets were
present.

| ID | Scenario | Expected | Observed | Status |
|----|----------|----------|----------|--------|
| Q1 | change both bound widgets | URL holds `ba=aval`, `bb=bval`, `other=keepme` | all three present | PASS |
| Q1b | query-param readout | `{'ba': 'aval', 'bb': 'bval', 'other': 'keepme'}` | same | PASS |
| Q2 | delete `ba` in a callback | `ba` gone from the URL, `bb=bval` and `other=keepme` kept, UI `adef`, readout `ba: 'adef'` | same | PASS |
| Q5 | the second bound widget | `bval`, readout `bb: 'bval'` | same | PASS |
| Q3 | plain rerun after the delete | no `ba` in the URL, UI `adef`, `other=keepme` still present | same | PASS |
| Q6 | change `ba` again | `ba=again` in the URL, UI `again` | same | PASS |
| Q7 | reload the page after a delete | UI `adef`, readout `ba: 'adef'` | same | PASS |

`remove_param` removed only the deleted widget's parameter. It did not touch the other
bound widget or the unrelated parameter. This answers plan risk 10.1. Screenshot:
`q2_after_bound_delete.png`.

### 7. Widget inside `st.form`

| ID | Scenario | Observed | Verdict |
|----|----------|----------|---------|
| F1a | submit `fval` | UI `fval`, returned `'fval'`, state `'fval'` | correct |
| F1b | delete the key from outside the form | UI `fdefault`, returned `'fdefault'`, state `'fdefault'` | correct |
| F1c | plain rerun after the delete | UI `fdefault`, returned `'fdefault'`, state `'fdefault'` | correct |
| F2a | delete while the form holds an unsubmitted edit `pending_edit` | UI `fdefault`, returned `'fdefault'`, state `'fdefault'` | correct on screen |
| F2b | then click Submit | UI `fdefault`, returned `'pending_edit'`, state `'pending_edit'` | divergence, see Note 1 |
| F3a | control: a plain programmatic set instead of a delete | UI `set_by_code`, returned `'set_by_code'` | control |
| F3b | control: then click Submit | UI `set_by_code`, returned `'pending_edit2'` | same divergence |

F3 is the control case. A plain `st.session_state[key] = value` shows the same divergence,
so the quirk pre-dates this change. Plan open question 2 is answered: the behavior is real,
and it is not caused by this fix. Screenshots: `f1_after_form_delete.png`,
`f2_pending_edit_delete.png`.

### 8. Widget inside `st.fragment`

| ID | Scenario | Expected | Observed | Status |
|----|----------|----------|----------|--------|
| G1a | change the widget inside the fragment | `ival` | `ival` | PASS |
| G1b | delete its key during a fragment rerun | UI `idefault`, readout `fr_inner: 'idefault'` | same | PASS |
| G1c | change it again | `ival2` | `ival2` | PASS |
| G2a | change the widget outside the fragment | `oval` | `oval` | PASS |
| G2b | delete the outer key during a fragment rerun | (observation) | outer UI `oval`, outer readout `fr_outer: 'oval'` (not re-rendered), in-fragment readout `fr_outer_in_frag: 'UNSET'`, `full_runs` unchanged at 2 | see Note 2 |
| G2c | next full rerun | UI `odefault`, readout `fr_outer: 'odefault'` | same | PASS |
| G2d | change the outer widget again | `oval2` | `oval2` | PASS |
| G3a | delete the outer key, then run the fragment again | outer UI still `oval3`, inner `ival3` | same | PASS |
| G3b | then a full rerun | outer UI `odefault` | `odefault` | PASS |
| G4 | change the outer widget while its reset is pending | (observation) | UI `odefault`, readout `fr_outer: 'odefault'`, the user's `oval5` was discarded | Issue 1, repro C |

G3 confirms plan risk 10.3. The pending flag survived two fragment reruns and the reset
still applied on the next full run. `full_runs` proved the fragment reruns did not run the
full script. Screenshots: `g1_fragment_inner_reset.png`, `g2_fragment_outer_delete.png`.

### 9. Widget that the current run does not render

| ID | Scenario | Expected | Observed | Status |
|----|----------|----------|----------|--------|
| S6a | change the widget | `hchanged`, readout `s_hidden: 'hchanged'` | same | PASS |
| S6b | hide the widget and delete its key in one callback | readout `s_hidden: NOT RENDERED` | same | PASS |
| S6c | render the widget again | UI `hdefault`, readout `s_hidden: 'hdefault'` | same | PASS |

Screenshot: `s6_reappeared.png`.

### 10. `on_change` callbacks

The app appended each callback call to a list and rendered the list.

| ID | Scenario | Expected | Observed | Status |
|----|----------|----------|----------|--------|
| C1 | normal user change | UI `cb1`, returned `'cb1'`, log `['cb1']` | same | PASS |
| C2a | script-body delete run | UI `cb1`, returned `'cb1'`, log `[]` | same | PASS |
| C2b | the rerun that applies the reset | UI `cb_default`, returned `'cb_default'`, log `[]` | same | PASS |
| C3 | the user changes the widget on the run that applies the reset | (observation) | UI `cb_default`, returned `'cb_default'`, log `[]`; the typed `cb3` disappeared | Issue 1, repro A |
| C3b | change the widget once more | `cb4` | `cb4` | PASS |

C1 proves a legitimate `on_change` still fires. C2b proves no stale `on_change` fires on
the run that applies a deferred reset, as plan section 5.4 requires. C3 answers plan risk
10.4. See Issue 1. Screenshot: `c3_change_during_deferred_reset.png`.

### 11. Widget with no `key`

| ID | Scenario | Expected | Observed | Status |
|----|----------|----------|----------|--------|
| K1 | change an unkeyed widget, then delete another widget's key twice | unkeyed value `unkeyed_changed` kept | `unkeyed_changed` | PASS |

### 12. Plain (non-widget) session-state key

| ID | Scenario | Expected | Observed | Status |
|----|----------|----------|----------|--------|
| P1a | set the plain key | `plain: 'plain_value'` | same | PASS |
| P1b | delete the plain key | `plain: 'UNSET'` | same | PASS |
| P1c | widgets after the plain-key delete | `keepme` and `unkeyed_changed` kept | same | PASS |

### 13. Multipage

| ID | Scenario | Expected | Observed | Status |
|----|----------|----------|----------|--------|
| M1a | change the widget on page A | `mval` | `mval` | PASS |
| M1b | delete its key | UI `mdefault`, readout `m_text: 'mdefault'` | same | PASS |
| M1c | go to page B, come back to page A | UI `mdefault`, readout `m_text: 'mdefault'` | same | PASS |
| M2 | change the widget again | `mval2` | `mval2` | PASS |

Screenshot: `m1_after_page_round_trip.png`.

### 14. Extra cases this run added

| ID | Scenario | Expected | Observed | Status |
|----|----------|----------|----------|--------|
| PS1 | change a `persist_state="session"` widget | `psval` | `psval` | PASS |
| PS2 | delete its key | UI `psdefault`, readout `ps_text: 'psdefault'` | same | PASS |
| PS3 | reload the page | UI `psdefault` | `psdefault` | PASS |
| NF1 | upload a file to `st.file_uploader` | `nf_file: cat.jpg` | same | PASS |
| NF2 | delete the key | (observation) | readout `nf_file: None`, the file chip `cat.jpg` still on screen | matches the docs |
| NF3 | plain rerun | (observation) | readout `nf_file: cat.jpg`, chip still present | matches the docs |
| S7a | a script that deletes the key on every run: first render | `alwaysdefault` | `alwaysdefault` | PASS |
| S7b | the user types `user_typed` | (observation) | UI `alwaysdefault`, readout `s_always: 'alwaysdefault'` | Issue 1, repro B |
| S7c | plain rerun | (observation) | still `alwaysdefault` | Issue 1, repro B |

NF2 and NF3 confirm the documented gap for `st.file_uploader`. The documentation in this
change is accurate for that widget. Screenshots: `nf2_file_uploader_delete.png`,
`s7_unconditional_delete.png`.

## Regression suites

| Suite | Result |
|-------|--------|
| `uv run pytest lib/tests/streamlit/runtime/state/ -q` | 732 passed |
| `uv run pytest lib/tests/streamlit/elements/ -q` | 4609 passed, 2 skipped, 295 subtests passed |
| `make run-e2e-test st_session_state_widget_reset_test.py` | 5 passed |
| `make run-e2e-test widget_state_test.py` | 6 passed |
| `make run-e2e-test st_query_params_test.py` | 4 passed |
| `make run-e2e-test st_session_state_test.py` | 4 passed |
| `make run-e2e-test st_form_test.py` | 27 passed |
| `make run-e2e-test widget_state_persistence_test.py` | 4 passed |
| `make run-e2e-test st_fragment_basics_test.py` | 33 passed, 1 skipped |

`st_form_test.py` and `st_fragment_basics_test.py` reported missing-snapshot errors on
their first local run (13 and 1). Both files passed with zero errors on a second run, after
the fixture wrote the missing snapshots. Per `e2e_playwright/AGENTS.md`, missing-snapshot
errors are not failures.

## Log inspection

The backend log holds one traceback:
`StreamlitAPIException: Unable to create Page. The file 'home.py' could not be found.`
This came from the QA app itself. The QA run added a page to the navigation list before it
wrote the page file, and hot reload picked up the half-finished edit. It is a test-setup
artifact, not a product defect.

The frontend log holds only pre-existing React and baseweb deprecation warnings
(`defaultProps`, `findDOMNode`, `:first-child`), which also appear on `develop`. It holds no
application error.

## Issues found

### Issue 1: a deferred reset silently discards the user's next change to the widget

- **Severity:** major
- **Test IDs:** C3, G4, S7b, S7c
- **Screenshots:** `c3_change_during_deferred_reset.png`, `s7_unconditional_delete.png`

**Description**

When the script deletes a widget key after the widget already rendered, the reset applies
on the next run. If the user changes that same widget before the browser sees any
correction, the run that applies the reset drops the user's new value and pushes the default
instead. The `on_change` callback does not fire, because `_call_callbacks` suppresses it for
any id in `_widget_ids_pending_delete_reset`. The user sees the field snap back to its
default and gets no message.

The fragment case behaves the same way. A delete of an outer widget's key during a fragment
rerun leaves the flag pending, and the user's next change to that outer widget is discarded.

The pathological form is an app that deletes the key on every run. The widget then never
accepts a change.

**Steps to reproduce (A: a single lost keystroke)**

1. Run this app:
   ```python
   import streamlit as st

   value = st.text_input("Cb", value="cb_default", key="cb")
   st.write("got " + repr(value))

   def arm() -> None:
       st.session_state["armed"] = True

   st.button("Arm", on_click=arm)

   if st.session_state.get("armed"):
       st.session_state["armed"] = False
       st.session_state.pop("cb", None)
   ```
2. Type `cb2` in the input and press Enter. The app shows `got 'cb2'`.
3. Click Arm. The app still shows `got 'cb2'`. The delete ran at the end of the script.
4. Type `cb3` in the input and press Enter.

- **Expected:** the input shows `cb3`, the app shows `got 'cb3'`, and `on_change` fires.
- **Actual:** the input snaps back to `cb_default`, the app shows `got 'cb_default'`, and
  `on_change` does not fire. The typed value is gone.

**Steps to reproduce (B: a widget that never accepts a change)**

1. Run this app:
   ```python
   import streamlit as st

   value = st.text_input("Always", value="alwaysdefault", key="s_always")
   st.write("got " + repr(value))
   st.session_state.pop("s_always", None)
   ```
2. Type any value and press Enter.

- **Expected:** debatable. The app asks for a reset on every run, so the widget could
  reasonably stay at its default. The documentation, however, promises the opposite.
- **Actual:** the input always shows `alwaysdefault` and the app always shows
  `got 'alwaysdefault'`. The widget is unusable.

**Steps to reproduce (C: the fragment variant)**

1. Render a text input outside a fragment with `key="fr_outer"`.
2. Inside a fragment, add a button whose callback runs
   `st.session_state.pop("fr_outer", None)`.
3. Change the outer input, then click the fragment button, then change the outer input again.

- **Expected:** the outer input keeps the second change.
- **Actual:** the outer input reverts to its default.

**Comparison with `develop`**

`work-tmp/qa-issue-16388/apptest_probe.py` runs both cases at the `AppTest` level and calls
`set_value` on each run, so the harness models a browser that still holds the old value.
The same script ran in a throwaway worktree at `origin/develop`.

| Case | `develop` | branch `issue-16388` |
|------|-----------|----------------------|
| A, run 4 (user typed `cb3`) | `got 'cb3'`, `set_value=False` | `got 'cb_default'`, `set_value=True`, `proto.value='cb_default'` |
| B, run 2 (user typed `x`) | `got 'x'`, `set_value=False` | `got 'alwaysdefault'`, `set_value=True`, `proto.value='alwaysdefault'` |
| B, run 3 (browser still holds `x`) | `got 'x'` | `got 'alwaysdefault'` |

So this is a behavior change, not a pre-existing quirk.

**Why it matters**

The documentation this change adds says: "The reset happens once. The user can change the
widget again on any later run." Repro A shows the very next change does not survive. Repro
B shows a widget that never accepts a change. The claim is inaccurate for the deferred case.

**Recommendation**

Pick one of these and record the choice:

1. Let a frontend value that arrives after the delete win. On the resetting registration,
   keep the incoming value when it differs from the value that was current when the delete
   happened. This needs the deleted value recorded next to the id, so the code can tell a
   resent stale value from a fresh user change.
2. Keep the current behavior and correct the documentation. State that a change made
   between a script-body delete and the next run is discarded, and that a delete on every
   run pins the widget to its default. Recommend deleting in a callback instead.

Option 2 is small and safe. Option 1 is closer to what a user expects.

## Notes

### Note 1: a form with an unsubmitted edit shows one value and submits another

- **Severity:** note (pre-existing, not caused by this change)
- **Test IDs:** F2a, F2b, with the control F3a and F3b

Type a value into a widget inside `st.form` but do not submit. Then trigger a rerun from
outside the form that resets or sets that widget's key. The input shows the new backend
value, but the form's pending map still holds the unsubmitted text. The next Submit sends
the unsubmitted text, so the app receives a value the user cannot see in the field.

Observed with a delete (F2b: field shows `fdefault`, app receives `'pending_edit'`) and with
a plain `st.session_state[key] = value` (F3b: field shows `set_by_code`, app receives
`'pending_edit2'`). The control run proves the quirk belongs to every programmatic write
into a form, not to this fix. This answers plan open question 2. File a separate issue if
the team wants it fixed.

### Note 2: inside a fragment run, a deleted outer widget's key reads as missing

- **Severity:** note
- **Test ID:** G2b

When a fragment rerun deletes the key of a widget that lives outside the fragment, the rest
of that fragment run sees no entry for the key. `st.session_state.get("fr_outer")` returned
`UNSET` while the widget on screen still showed `oval`. The outer widget did not re-register
during the fragment run, so nothing wrote its default back.

The behavior is consistent with the design. The documentation says "the widget keeps the old
value for the rest of that run", which reads as if the key still holds the old value. Add a
sentence for the fragment case, or reword to "the widget on screen keeps the old value".

### Note 3: the clear-cache path does not reset widgets

- **Severity:** note
- Plan section 5.6 lists an optional extra: mark every mapped widget id pending inside
  `SessionState.clear()`, which `AppSession._handle_clear_cache_request` calls. The diff
  clears the new set in that method but does not mark the ids, so "Clear cache" does not
  reset widgets. This matches the plan's decision to treat the extra as optional. No action
  needed, but the plan's open question 7 can now be closed as "not implemented".

## What could not be tested, and why

| Area | Reason |
|------|--------|
| Firefox and WebKit | The QA run used Chromium only. The suite is value-based, not layout-based, so a browser-specific difference is unlikely but not ruled out. |
| `st.chat_input` | Its default is `None`, so a delete produces no visible change. Plan section 5.7 already notes the flag is harmless there. |
| `st.data_editor`, `st.camera_input`, `st.audio_input`, chart selection state, custom components v1 and v2 | Documented in plan section 5.7 as not correctable. Only `st.file_uploader` was checked as a sample (NF2, NF3), and it matched the documentation. The others were not driven. |
| `st.dataframe` with `on_select` | Plan section 5.7 says it does reset because it honours `value_changed`. Not verified. |
| The "Clear cache" menu action | Needs the app menu plus a cache to clear. See Note 3. |
| Two browser tabs on one session, and reconnect after a dropped websocket | Out of scope for this run. The delete flag lives in the session, so a reconnect could interact with it. |
| `bind="query-params"` on a non-text widget, for example a bound `st.color_picker` or `st.multiselect` | Only bound text inputs were driven. `st_query_params_test.py` covers the bound color picker and it passes. |
| Snapshot (visual) comparison | Not needed. Every assertion reads a value. |

## Recommendations

1. Decide on Issue 1 before merge. Either change the behavior, or correct the sentence
   "The user can change the widget again on any later run." in
   `lib/streamlit/.agents/skills/developing-with-streamlit/references/session-state.md`.
2. Add an e2e case for Issue 1 repro A to `e2e_playwright/st_session_state_widget_reset_test.py`,
   whatever the decision. It locks in the chosen behavior.
3. Add the two widget types the plan lists but the new e2e app leaves out, if cheap:
   `st.datetime_input` and `st.pagination`. Both reset correctly (W.w_dt, W.w_page).
4. Reword the "keeps the old value for the rest of that run" sentence to name the widget on
   screen, and add the fragment case. See Note 2.
5. Close plan open question 2 with the F3 control result: the form pending-edit divergence
   pre-dates this change. File it separately if it matters.
6. Close plan open question 7 as "not implemented"; see Note 3.

## Files produced

- `work-tmp/qa-issue-16388/test-plan.md`
- `work-tmp/qa-issue-16388/test_app.py` and `work-tmp/qa-issue-16388/pages/*.py`
- `work-tmp/qa-issue-16388/qa_test.py`
- `work-tmp/qa-issue-16388/apptest_probe.py`
- `work-tmp/qa-issue-16388/probe.py`
- `work-tmp/qa-issue-16388/results_*.json`
- `work-tmp/qa-issue-16388/*.png`
- `work-tmp/issue-16388-qa-report.md` (this file)
