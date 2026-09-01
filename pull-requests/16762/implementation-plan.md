# Implementation plan: restore widget values after `st.rerun` (#3533)

Issue: https://github.com/streamlit/streamlit/issues/3533
Research (authoritative): `work-tmp/3533-research.md`
Branch: `fix/restore-widget-values-after-rerun`

Do **not** flip `premature_stop`, change the frontend, change media/dataframe orphan cleanup, or use `persist_state`. No hard blocker found: `LocalScriptRunner` duplicates `_on_script_finished` instead of calling `super()`, so both copies must be updated.

---

## Bug summary and reproduction

Widgets **after** a body-level `if st.button(): st.rerun()` reset to defaults on the follow-up run. Python `st.write` shows the default; the frontend radio/toggle often still shows the previous selection (`WidgetStateManager` was never cleared). Clicking an unrelated widget resyncs because the next `BackMsg` sends the frontend-held values.

Reproduced on current `develop`. Same hole as #11790, #10114, #11204, #5537, #5859, #11266.

### Repro scripts (already in `work-tmp/debug/`)

| Script | Scenario |
|--------|----------|
| `repro_3533.py` | Original radios: Select1 before `st.rerun()`, Select2/Select3 after |
| `repro_3533_toggle.py` | Toggle after `st.rerun()` (`key="toggle_value"`) |
| `repro_3533_fragment.py` | `#11266`: `st.text_input` after `st.rerun()` inside `@st.fragment` |

### Browser (`make debug work-tmp/debug/repro_3533.py`)

1. Radios start as Egg.
2. Select Spam / Bacon / Sausage.
3. Click **Rerun**.

Observed: Select1 write **Spam** (correct); Select2 write **Egg** while UI still shows **Bacon**; Select3 write **Egg** while UI still shows **Sausage**.

### AppTest (backend cull; no visual mismatch)

After setting Spam/Bacon/Sausage then clicking Rerun: `['Spam', 'Egg', 'Egg']`. Toggle: `True` → `False`. Fragment text_input: `bar` → `foo`. AppTest cannot show the UI desync; e2e must assert write text vs selected UI.

---

## Root cause

Body-level `st.rerun()` queues a rerun and yields via `st.empty()` (`execution_control.py` 343–346). The next yield raises `RerunException` (`script_runner.py` `_enqueue_forward_msg` 422–431, `_maybe_handle_execution_control_request` 485–486). Widgets after that yield never `register_widget`, so they are missing from `widget_ids_this_run`.

`exec_func_with_error_handling` (`exec_code.py` 137–153) catches `RerunException` and sets **`premature_stop = False` on purpose** so triggers reset. Finished event is `SCRIPT_STOPPED_FOR_RERUN` (`script_runner.py` 857–885).

`_on_script_finished` then culls because both gates are true:

```906:910:lib/streamlit/runtime/scriptrunner/script_runner.py
        if not premature_stop:
            self._session_state.on_script_finished(
                ctx.shared.widget_ids_this_run.snapshot(),
                remove_stale_widgets=ctx.has_script_started,
            )
```

Same body in `LocalScriptRunner` (`local_script_runner.py` 170–177). For body-level `st.rerun()`, `has_script_started` is True (body *did* start). `_is_stale_widget` (`session_state.py` 1882–1896) drops ids not in `widget_ids_this_run`. The follow-up run re-registers and seeds `deserializer(None)` (Egg / False).

Callback `st.rerun()` is already safe: callbacks run before `ctx.on_script_start()` (`script_runner.py` 699–713), so `has_script_started` is False. Covered by `test_callback_rerun_keeps_widget_values`.

Frontend (`App.tsx` 1984–2008) skips `clearStaleNodes` / `removeInactiveWidgetState` on `FINISHED_EARLY_FOR_RERUN`, so radios stay mounted and `Radio.tsx` `getStateFromWidgetMgr` (112–117) keeps the old string. If backend values survive, the follow-up run matches `WidgetStateManager` and **no frontend change is needed**.

---

## Agreed fix

Keep `premature_stop = False` for `RerunException`. At **both** `_on_script_finished` sites, skip stale-widget removal on `SCRIPT_STOPPED_FOR_RERUN` while still calling `on_script_finished` so `_reset_triggers()` runs:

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

Truth table:

| Situation | `premature_stop` | `has_script_started` | `event` | Cull? |
|-----------|------------------|----------------------|---------|-------|
| Body-level `st.rerun()` / interrupt | False | True | `SCRIPT_STOPPED_FOR_RERUN` | No (the bug) |
| Callback-preempted run | False | False | `SCRIPT_STOPPED_FOR_RERUN` | No (already) |
| Successful full run | False | True | `SCRIPT_STOPPED_WITH_SUCCESS` | Yes |
| Successful fragment run | False | True | `FRAGMENT_STOPPED_WITH_SUCCESS` | Yes |
| `st.stop()` / uncaught error | True | * | * | Skip `on_script_finished` entirely |

The follow-up run is already queued and will re-register widgets, then cull anything truly gone.

### Must not

- Set `premature_stop = True` for `RerunException` — `if st.button("Rerun"): st.rerun()` would loop because `_reset_triggers()` never runs (`exec_code.py` 149–153).
- Change frontend unless a post-fix e2e still shows UI ≠ write.
- Change media/dataframe orphan cleanup (`script_runner.py` 916–926; still gated only on `has_script_started`).
- Use `persist_state` / query-param bind.

### Comments / docstring (same PR)

- Next to both call sites: incomplete `widget_ids_this_run` on `SCRIPT_STOPPED_FOR_RERUN`; follow-up run culls.
- `SessionState.on_script_finished` (`session_state.py` 1254–1275): today it says pass False when the body never ran. Extend to also cover a body that stopped early for rerun (`widget_ids_this_run` incomplete). Triggers still reset either way.
- Do **not** change `has_script_started` (`script_run_context.py` 316–322) or `exec_code.py` 149–153.

---

## Relevant existing patterns

| File | Symbol | How to mirror |
|------|--------|----------------|
| `lib/tests/streamlit/runtime/state/session_state_test.py` | `test_callback_rerun_keeps_widget_values` (583) | Closest analog. Module-level pytest + `AppTest.from_function`. Add a **body-level** `if st.button(): st.rerun()` with widgets **after** the call. |
| same | `test_callback_rerun_resets_triggers` (617) | Same shape for the loop: button True in the interrupted run, False on the follow-up body; second click still fires. |
| same | `test_on_script_finished_keeps_widget_values_when_stale_removal_skipped` (759) | Documents `remove_stale_widgets=False` still resets triggers. Keep passing. |
| same | `test_on_script_finished_removes_stale_widgets_by_default` (773) | Successful runs still cull. Keep passing. |
| `lib/tests/streamlit/runtime/scriptrunner/code_exec_test.py` | `ExecCodeTest.test_func_throws_rerun_exception` (75) | Asserts `premature_stop is False`. Do not change `exec_code.py`. |
| `lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py` | `ScriptRunnerTest` + `_finished_run_ctx` (102) | Direct `_on_script_finished` calls, same as `test_orphan_cleanup_skipped_when_body_never_ran` (1299) / `test_orphan_cleanup_runs_when_body_ran` (1319). Patch `on_script_finished` and assert kwargs. |
| same | `test_remove_nonexistent_elements` (1279) | Successful run still drops unseen widget ids. Keep passing. |
| same | event sequences with `SCRIPT_STOPPED_FOR_RERUN` (988, 1107) | Keep passing; they do not assert cull. |
| `lib/tests/streamlit/testing/app_test_test.py` | `test_dynamic_widget_does_not_duplicate_on_rerun` (370), `test_removed_widget_does_not_persist_on_rerun` (410) | AppTest + `st.rerun()` style; not this bug. Keep passing so skipped cull does not leak removed widgets after the **successful** follow-up. |
| `e2e_playwright/st_rerun.py` + `st_rerun_test.py` | `test_st_rerun_in_widget_callback_preserves_widget_values` (91) | Add body-level radios/toggle **at the end** of the existing app (do not create a new e2e script). Helpers: `select_radio_option`, `click_toggle`, `click_button`, `expect_prefixed_markdown`, `get_radio` / `get_radio_option`, `get_toggle`. |

No existing test covers “widgets *after* a body-level `st.rerun()` keep their values.”

---

## Files to create or modify

**No new production files.** No new test *modules* required.

| File | Change |
|------|--------|
| `lib/streamlit/runtime/scriptrunner/script_runner.py` | Gate `remove_stale_widgets` as above (~906–910). Comment. Leave media/dataframe block (916–926) unchanged. |
| `lib/streamlit/testing/v1/local_script_runner.py` | Identical gate (~173–177). `LocalScriptRunner(ScriptRunner)` **overrides** `_on_script_finished` and does not call `super()`. |
| `lib/streamlit/runtime/state/session_state.py` | Docstring on `on_script_finished` only. |
| `lib/tests/streamlit/runtime/state/session_state_test.py` | New pytest functions next to the callback-rerun tests (~583+). |
| `lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py` | New `ScriptRunnerTest` methods next to the orphan-cleanup tests (~1299+). |
| `e2e_playwright/st_rerun.py` | Append #3533 widgets **after** the existing callback block (line 110). |
| `e2e_playwright/st_rerun_test.py` | One aggregated scenario test. Import radio/toggle helpers. |

Do not add widgets *before* `my_fragment()` in `st_rerun.py`: `test_fragment_scoped_st_rerun` uses `stMarkdown.nth(1)` for `fragment run count`.

---

## Implementation steps

1. **Production (both runners)**  
   Apply the `remove_stale_widgets` expression and a short comment at:
   - `script_runner.py` `_on_script_finished` (896–910)
   - `local_script_runner.py` `_on_script_finished` (170–177)

2. **Docstring**  
   Update `SessionState.on_script_finished` (`session_state.py` 1269–1274) so False also means “body stopped early for rerun.”

3. **Unit tests** (see Test strategy).

4. **E2E** (see Test strategy). Append to existing `st_rerun` files.

5. **Verify** with commands below, then `make check`. Re-run the three repro scripts under `make debug` if e2e is not enough for a sanity check.

6. **Phase 4 QA** (required — see below).

---

## Test strategy

### Unit / AppTest

Add pytest functions in `session_state_test.py` (same style as `test_callback_rerun_keeps_widget_values`: `AppTest.from_function`, keyed widgets, docstring):

1. **`test_body_level_rerun_keeps_widget_values`** — the #3533 repro.  
   Script: radio before the button, `if st.button("Rerun"): st.rerun()`, two radios + a toggle after. `set_value` Spam/Bacon/Sausage and toggle True, then `at.button[0].click().run()`.  
   Assert values stay Spam/Bacon/Sausage and toggle True (`at.radio(key=...)`, `at.toggle(key=...)`, `session_state`).  
   Bug today: after click `['Spam', 'Egg', 'Egg']` and toggle False (see `work-tmp/debug/repro_3533_apptest.py`).

2. **`test_body_level_rerun_resets_triggers`** — no Rerun loop.  
   Mirror `test_callback_rerun_resets_triggers`: increment `body_runs`; `clicked = st.button(...)`; record `body_saw_click = clicked`; `if clicked: st.rerun()`. After click: `body_runs == 2`, `body_saw_click is False`. Second click: `body_runs == 3`. If triggers are not reset, AppTest hangs / run count explodes.

3. **`test_fragment_rerun_keeps_later_widget_values`** — #11266.  
   `@st.fragment` with `if st.button(): st.rerun()` then `st.text_input(..., value="foo", key="t")`. Set `"bar"`, click, assert `"bar"` (not default `"foo"`).

Add `ScriptRunnerTest` methods in `script_runner_test.py` (patch `self._session_state.on_script_finished`, use `_finished_run_ctx`):

4. **`test_stale_widget_removal_skipped_when_stopped_for_rerun`**  
   `has_script_started=True`, `event=SCRIPT_STOPPED_FOR_RERUN`, `premature_stop=False` → `remove_stale_widgets=False`. Also proves `on_script_finished` **was** called (triggers still reset). This also covers fast-reruns-off / user-interaction interrupt, which uses the same event (`exec_code.py` 151–152).

5. **Counterpart (anti-stuck-gate):** `has_script_started=True` + `SCRIPT_STOPPED_WITH_SUCCESS` → `remove_stale_widgets=True`. Optionally the same for `FRAGMENT_STOPPED_WITH_SUCCESS`. Without this, a gate stuck at False would keep (4) green while leaking stale widgets.

Do **not** change `test_orphan_cleanup_*` (media still runs on `SCRIPT_STOPPED_FOR_RERUN` when the body started).

**Keep green (no edits unless they fail for a real reason):**

- `test_callback_rerun_keeps_widget_values`, `test_callback_rerun_resets_triggers`
- `test_on_script_finished_keeps_widget_values_when_stale_removal_skipped`
- `test_on_script_finished_removes_stale_widgets_by_default`
- `ExecCodeTest.test_func_throws_rerun_exception` (`premature_stop is False`)
- `ScriptRunnerTest.test_remove_nonexistent_elements`
- `test_removed_widget_does_not_persist_on_rerun` / `test_dynamic_widget_does_not_duplicate_on_rerun`

```bash
uv run pytest lib/tests/streamlit/runtime/state/session_state_test.py -k "rerun or on_script_finished or fragment_rerun"
uv run pytest lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py -k "stale_widget_removal or orphan_cleanup or remove_nonexistent"
uv run pytest lib/tests/streamlit/runtime/scriptrunner/code_exec_test.py -k test_func_throws_rerun_exception
uv run pytest lib/tests/streamlit/testing/app_test_test.py -k "does_not_duplicate_on_rerun or does_not_persist_on_rerun"
```

AppTest is the backend-cull assertion. It cannot prove UI vs write.

### E2E

Extend `e2e_playwright/st_rerun.py` **at the end** (after the callback block). Unique labels so they do not collide with `selectbox selection:` / `app run count:`:

```python
# Issue #3533: widgets after a body-level st.rerun() must keep their values.
select1 = st.radio("Select1", ["Egg", "Spam", "Bacon", "Sausage"], key="select1_after")
st.write(f"Select1 write: {select1}")

if st.button("body-level rerun"):
    st.rerun()

select2 = st.radio("Select2", ["Egg", "Spam", "Bacon", "Sausage"], key="select2_after")
st.write(f"Select2 write: {select2}")
select3 = st.radio("Select3", ["Egg", "Spam", "Bacon", "Sausage"], key="select3_after")
st.write(f"Select3 write: {select3}")
toggle_after = st.toggle("Toggle after rerun", key="toggle_after")
st.write(f"toggle after write: {toggle_after}")
```

Use keys so identity is stable. Do not insert markdown before `my_fragment()`.

One aggregated test in `st_rerun_test.py` (e2e is expensive; same pattern as `test_st_rerun_in_widget_callback_preserves_widget_values`):

**`test_body_level_st_rerun_preserves_widget_values_and_does_not_loop`**

1. `_expect_initial_reruns_finished` / `_expect_initial_reruns_count_text` (app run count **4**).
2. `select_radio_option(app, "Spam", label="Select1")` (and Bacon/Sausage for Select2/Select3); `click_toggle(app, "Toggle after rerun")`.
3. Writes match: `expect_prefixed_markdown(..., "Select2 write:", "Bacon", exact_match=True)` etc.; toggle write `True`.
4. Click `body-level rerun` (`click_button`).
5. **Repro assertion:** writes still Spam/Bacon/Sausage and `True` — not Egg/False. This is the Python return value (#3533).
6. **UI matches writes** (the visual desync):  
   `expect(get_radio_option(get_radio(app, "Select2"), "Bacon").locator("input")).to_be_checked()`  
   Negative: Egg on Select2 is **not** checked. Same for Select3/Sausage and the toggle (`get_toggle(...).locator("input")` `to_be_checked()`).
7. **No loop:** `app run count` is **5** (4 initial auto-reruns + one body-level rerun), then stable. Second click of `body-level rerun` → count **6**, selections still preserved (trigger not stuck).

Do not assert exact body-run counts on the existing callback test (its docstring already warns about intermediate double-run values).

```bash
make run-e2e-test e2e_playwright/st_rerun_test.py
# or:
make run-e2e-test e2e_playwright/st_rerun_test.py::test_body_level_st_rerun_preserves_widget_values_and_does_not_loop
```

If writes are correct but UI is still wrong, stop and re-evaluate frontend — that would mean the agreed backend-only fix is insufficient.

### How the fix is verified end-to-end

- AppTest: after Rerun, Select2/Select3 are Bacon/Sausage (not Egg); toggle stays True.
- E2E: after **body-level rerun**, `Select2 write: Bacon` **and** the Bacon radio input is checked (the original screenshot mismatch).
- E2E: app run count +1 per click, not unbounded.
- Existing callback e2e and `test_func_throws_rerun_exception` still pass.

Then: `make check` (and `E2E_CHECK=true make check` if you want changed e2e included).

---

## Phase 4 QA: warranted

**Yes — run `/qa-testing-feature`.** This is user-visible widget state after interaction (radios, toggle, fragment text_input, Rerun button), not a localized backend-only / error-message fix.

QA should use `make debug` with the existing repro scripts plus the updated `e2e_playwright/st_rerun.py`:

- Original radio repro: writes and UI both Spam/Bacon/Sausage after Rerun.
- Toggle repro: stays True; no “do nothing” click needed to resync.
- Fragment `#11266`: text_input stays `bar`.
- `if st.button("Rerun"): st.rerun()` completes once (no spinner loop).
- Regression: callback `st.rerun()` still preserves values (`test_st_rerun_in_widget_callback_preserves_widget_values` path).
- Regression: a widget omitted on a **successful** follow-up run still disappears (do not leak stale widgets).

---

## Risks (from research; no change of approach)

- Skipping cull on `SCRIPT_STOPPED_FOR_RERUN` also applies to fast-reruns-off interrupts; that is likely *more* correct. Covered by the `_on_script_finished` unit test.
- Widgets omitted *before* `st.rerun()` on the interrupted run linger only until the immediate follow-up, which still culls.
- Media orphan cleanup on the interrupted run is unchanged / out of scope unless a media repro appears.
