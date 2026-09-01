# Issue #3533 research: widget values not restored after `st.rerun`

**Decision: feasible in this repo**

The bug still exists on current `develop` (`9013b390a0`). It is a backend stale-widget cull on `SCRIPT_STOPPED_FOR_RERUN`, plus a frontend `WidgetStateManager` desync that keeps the old visual selection. No product decision and no upstream dependency. Do not flip `premature_stop`; use the existing `remove_stale_widgets` flag.

Issue: https://github.com/streamlit/streamlit/issues/3533 (open, P3, confirmed)

---

## Reproduction

**Reproduced on current develop.** Workspace HEAD matches `origin/develop` (`9013b390a0`).

### Scripts

- Original radio: `work-tmp/debug/repro_3533.py`
- 2024 toggle: `work-tmp/debug/repro_3533_toggle.py`
- Fragment variant (#11266): `work-tmp/debug/repro_3533_fragment.py`
- AppTest drivers: `work-tmp/debug/repro_3533_apptest.py`, `work-tmp/debug/repro_3533_apptest_extra.py`
- Playwright driver: `work-tmp/debug/repro_3533_playwright.py`
- Screenshots: `work-tmp/debug/repro_3533_before.png`, `work-tmp/debug/repro_3533_after.png`

### Live app (`make debug work-tmp/debug/repro_3533.py`)

App URL `http://localhost:3001`. Steps:

1. All radios start as Egg.
2. Select Spam / Bacon / Sausage.
3. Click **Rerun**.

Observed after click:

- Select1 write: **Spam** (widget before `st.rerun()` — correct)
- Select2 write: **Egg** while radio UI still shows **Bacon**
- Select3 write: **Egg** while radio UI still shows **Sausage**

This matches the original report exactly.

### AppTest (backend cull, no frontend)

Radio (after setting Spam/Bacon/Sausage then clicking Rerun):

- before: `['Spam', 'Bacon', 'Sausage']`
- after: `['Spam', 'Egg', 'Egg']`

Toggle (`key='toggle_value'`): `True` → `False` after Rerun. AppTest “do nothing” does **not** restore `True`, because AppTest has no leftover frontend widget state to send back. The “click do nothing to resync” symptom is frontend-only.

Fragment (#11266 pattern, text_input after `st.rerun()` inside `@st.fragment`): `bar` → default `foo`.

---

## Root cause

**The premature_stop / stale-widget-cull theory is confirmed**, with two updates vs older analysis:

1. Body-level `st.rerun()` no longer raises `RerunException` immediately. It queues a rerun and yields via `st.empty()`. The exception still happens at the next yield, so widgets after the call still never register.
2. Callback-queued `st.rerun()` is already protected by `has_script_started=False`. Body-level `st.rerun()` is the remaining hole because the body *did* start.

### Control flow (current code)

1. **`st.rerun()`** (`lib/streamlit/commands/execution_control.py`)
   - Callbacks: `raise RerunException(rerun_data)` (lines 333–341).
   - Script body: `ctx.script_requests.request_rerun(rerun_data)` then `st.empty()` (lines 343–346). `st.empty()` enqueues a ForwardMsg.

2. **Yield → `RerunException`** (`lib/streamlit/runtime/scriptrunner/script_runner.py`)
   - `_enqueue_forward_msg` always calls `_maybe_handle_execution_control_request` (lines 422–431).
   - Pending `ScriptRequestType.RERUN` raises `RerunException` (lines 480–486).
   - Widgets after that yield never run, so they never call `register_widget` / never land in `widget_ids_this_run` (`lib/streamlit/elements/lib/utils.py` lines 157–158).

3. **`exec_func_with_error_handling`** (`lib/streamlit/runtime/scriptrunner/exec_code.py` lines 137–153)
   - Catches `RerunException`.
   - Sets **`premature_stop = False`** on purpose: “count as a script completion so triggers reset.”
   - `st.stop()` / errors set `premature_stop = True`.

4. **Finished event** (`script_runner.py` lines 857–885)
   - `rerun_exception_data` → `ScriptRunnerEvent.SCRIPT_STOPPED_FOR_RERUN`.
   - Then `_on_script_finished(ctx, finished_event, premature_stop)`.

5. **`_on_script_finished`** (`script_runner.py` lines 896–910; same in `lib/streamlit/testing/v1/local_script_runner.py` lines 170–177)

   ```python
   if not premature_stop:
       self._session_state.on_script_finished(
           ctx.shared.widget_ids_this_run.snapshot(),
           remove_stale_widgets=ctx.has_script_started,
       )
   ```

   For body-level `st.rerun()`: `premature_stop` is False **and** `has_script_started` is True → stale widgets are removed.

6. **`SessionState.on_script_finished`** (`lib/streamlit/runtime/state/session_state.py` lines 1254–1278)
   - Always `_reset_triggers()` (buttons/chat-input/etc. back to False/None).
   - If `remove_stale_widgets`: `_remove_stale_widgets(widget_ids_this_run)` (lines 1298+).
   - `_is_stale_widget` (lines 1882–1896): id not in `active_widget_ids` (and not an out-of-fragment widget on a fragment run) → stale.

7. **Follow-up run** (`script_runner.py` while-loop at 891–894, then `ctx.reset` at 611–618 which clears `widget_ids_this_run` via `shared.reset()`)
   - Culled widgets are absent from session state.
   - `register_widget` treats them as first registration and seeds `deserializer(None)` (session_state.py lines 1543–1552) — radio default Egg, toggle default False.

8. **Frontend visual mismatch**
   - `App.tsx` skips `clearStaleNodes` / `removeInactiveWidgetState` on `FINISHED_EARLY_FOR_RERUN` (lines 1984–2008) so the radio nodes never unmount.
   - Follow-up successful run re-emits the same widget IDs; they stay “active,” so `WidgetStateManager` keeps the old strings.
   - `Radio.tsx` reads display value from `widgetMgr.getStringValue(element)` (`getStateFromWidgetMgr`, lines 112–117), not from the Python return value that `st.write` used.
   - Clicking an unrelated widget sends the frontend-held values in the next `BackMsg`, which is why “do nothing” resyncs in the browser.

### Why callback `st.rerun()` does not hit this

Callbacks run before `ctx.on_script_start()` (`script_runner.py` lines 699–713). A callback `RerunException` is handled while `has_script_started` is still False, so `remove_stale_widgets=False`. That path is covered by `test_callback_rerun_keeps_widget_values` and e2e `test_st_rerun_in_widget_callback_preserves_widget_values`. Body-level `if st.button(): st.rerun()` is not.

Lukas’s GitHub comment is still right: the bug is that `st.rerun` is **not** treated as `premature_stop`. The comment’s “switching `premature_stop` to False” wording is a slip; current code already has False. Flipping **to True** is what would bring other issues (see below).

---

## Must-not-break

1. **`premature_stop` must stay False for `RerunException`.** If True, `_on_script_finished` skips `on_script_finished` entirely, so `_reset_triggers()` never runs.

2. **Trigger reset / Rerun-button looping.** `if st.button("Rerun"): st.rerun()` relies on the interrupted run counting as completion so the trigger is cleared before the follow-up body. If the button stays True, the follow-up calls `st.rerun()` again → infinite `SCRIPT_STOPPED_FOR_RERUN` loop. Covered by `test_callback_rerun_resets_triggers` (callback analog) and `exec_code.py` comments at 149–153. `code_exec_test.py::test_func_throws_rerun_exception` asserts `premature_stop is False`.

3. **`has_script_started` skip must remain for callback-preempted runs.** Those runs register *zero* widgets; culling would drop every value (`test_callback_rerun_keeps_widget_values`, `ScriptRunContext.has_script_started` docstring lines 316–322).

4. **Fragment-scoped rerun.** `SCRIPT_STOPPED_FOR_RERUN` is used for both full-app and fragment `st.rerun()`. Completed fragment runs use `FRAGMENT_STOPPED_WITH_SUCCESS` and must still cull stale widgets **inside** that fragment (`_is_stale_widget` uses `fragment_ids_this_run`). Skipping cull only on `SCRIPT_STOPPED_FOR_RERUN` leaves successful fragment cleanup intact. The follow-up fragment/app run will cull widgets that truly disappeared.

5. **Successful full runs** (`SCRIPT_STOPPED_WITH_SUCCESS`) must still remove stale widgets (`test_on_script_finished_removes_stale_widgets_by_default`).

6. **Media/dataframe orphan cleanup** currently still runs on `SCRIPT_STOPPED_FOR_RERUN` when `has_script_started` (script_runner.py 920–926). That is the “media analog of the stale-widget hole” for callback-preempted runs (`test_orphan_cleanup_skipped_when_body_never_ran`). Body-level `st.rerun()` may have a similar brief orphan window; do not change it unless a repro shows a user-facing break.

---

## Existing tests / patterns to extend

| File | Test / pattern | Role |
|------|----------------|------|
| `lib/tests/streamlit/runtime/state/session_state_test.py` | `test_callback_rerun_keeps_widget_values` | Closest analog; add a **body-level** `if st.button(): st.rerun()` case with widgets **after** the call |
| same | `test_callback_rerun_resets_triggers` | Must keep passing (no loop) |
| same | `test_on_script_finished_keeps_widget_values_when_stale_removal_skipped` | Documents `remove_stale_widgets=False` still resets triggers |
| same | `test_on_script_finished_removes_stale_widgets_by_default` | Successful runs still cull |
| `lib/tests/streamlit/runtime/scriptrunner/code_exec_test.py` | `test_func_throws_rerun_exception` | Keep `premature_stop is False` |
| `lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py` | `_on_script_finished` + `has_script_started`; `SCRIPT_STOPPED_FOR_RERUN` event sequences | Add assertion that `SCRIPT_STOPPED_FOR_RERUN` passes `remove_stale_widgets=False` |
| `lib/tests/streamlit/testing/app_test_test.py` | `test_dynamic_widget_does_not_duplicate_on_rerun`, `test_removed_widget_does_not_persist_on_rerun` | Rerun + AppTest tree; not this bug, but AppTest style |
| `e2e_playwright/st_rerun.py` + `st_rerun_test.py` | `test_st_rerun_in_widget_callback_preserves_widget_values` | Add body-level radios/toggle after `st.rerun()` and assert write text matches UI |

No existing test covers “widgets *after* a body-level `st.rerun()` keep their values.”

---

## Suggested fix sketch

Keep `premature_stop = False` for `RerunException`. At both `_on_script_finished` call sites (`ScriptRunner` and `LocalScriptRunner`), skip stale-widget removal when the finished event is `SCRIPT_STOPPED_FOR_RERUN`, while still calling `on_script_finished` so triggers reset:

```python
if not premature_stop:
    self._session_state.on_script_finished(
        ctx.shared.widget_ids_this_run.snapshot(),
        remove_stale_widgets=(
            ctx.has_script_started
            and event != ScriptRunnerEvent.SCRIPT_STOPPED_FOR_RERUN
        ),
    )
```

This reuses machinery already documented on `SessionState.on_script_finished`: “Pass False when the run never executed its body… Triggers still reset either way.” Here the run executed *part* of its body; the follow-up run (already queued) will re-register widgets and cull anything truly gone.

No frontend change required if backend values survive: the follow-up run returns the previous selections, matching `WidgetStateManager`.

Do **not** use `persist_state` / query-param bind as the fix; those only help keyed widgets and are the wrong contract.

---

## Related issues / PRs

All the same underlying hole (widgets after `st.rerun()` culled, UI keeps old state):

- #11790 (closed as duplicate of #3533) — checkbox after rerun
- #10114 — selectbox after rerun
- #11204 — selectboxes after a mid-script rerun
- #5537, #5859 — `experimental_rerun` checkbox/selectbox
- #11266 (closed, pointed at #3533) — `st.rerun()` inside `@st.fragment` before a text_input; **reproduced** on current develop (`bar` → `foo`)
- Stale PR #3956 (2021, closed unmerged) — tried to plumb widget state through `RerunException(None)`; different era, not the right current fix

---

## Risks / open questions

- **Fast reruns off / user-interaction interrupt** also uses `SCRIPT_STOPPED_FOR_RERUN` (`exec_code.py` 151–152). Skipping cull there is likely *more* correct (incomplete `widget_ids_this_run`); the completing follow-up run still culls. Worth a unit test so it stays that way.
- **Widgets intentionally omitted before `st.rerun()`** on the interrupted run would linger until the follow-up completes. The follow-up is immediate, so this should be a non-issue.
- **Media orphan cleanup** on the interrupted run is still gated only on `has_script_started`, not on the finished event. Out of scope unless a media/download repro appears.
- **AppTest cannot show the visual mismatch**; use e2e for UI vs `st.write`. AppTest is the right place for the backend cull assertion.
- Workaround that already works: put `st.rerun()` *after* the widgets, or use a widget callback (`on_click=lambda: st.rerun()`), which is already protected.

No production files were modified. Debug servers were started with `make debug work-tmp/debug/repro_3533.py`.
