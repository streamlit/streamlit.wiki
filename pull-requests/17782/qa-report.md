# QA Report: Server-side enforcement of widget constraints, Phase 1 (#16203)

## Summary

- **Date:** 2026-10-30
- **Branch:** `feature/server-side-widget-constraints` (head `4870e3c330`, not pushed, no PR yet)
- **Baseline for A/B:** `streamlit-nightly==1.66.2.dev20261028` (the newest nightly; it predates develop's selectbox `required`, which a small shim removes in the nightly copy of the app)
- **Scope:** Phase 1 items 1 to 5: boundary check and protocol integrity, closed option sets, the rendered-widget gate, bounds, shapes, formats, and length, and `required`.
- **Volume:**

  | Area | Cases |
  | --- | --- |
  | Browser | About 140 Playwright scenarios across two batches, plus restart and A/B runs |
  | Forged input | 108 AppTest cases and 11 raw-websocket cases |
  | Agent API | 332 suite cases and about 60 probes |

- **Results:**

  | Severity | Issues | Regressions among them |
  | --- | --- | --- |
  | High | 1 | 1 (a correct browser loses input) |
  | Medium | 1 | 1 (agent API) |
  | Low | 7 | 1 correct-browser regression; 2 accepted races or log-only effects; 4 agent-API wording or schema issues |
  | Info | 4 | none |

## Overall status

**FAIL.** One deterministic correct-browser regression: the first trigger after a reconnect to a new session is silently dropped (Issue 1). Everything else in the brief holds:

- Forged input is refused with the previous value kept and no callback.
- The agent API refuses invalid values with `invalid_value` naming the constraint.
- All behavior-change spot checks match the spec.
- Apart from Issues 1 and 3, the only correct-browser refusals were sync races the spec accepts.

## How it was tested

| Area | Method | Where |
| --- | --- | --- |
| Correct browser, widget matrix | `make debug` with `STREAMLIT_GLOBAL_E2E_TEST=true`, so every refusal logs at warning, as the e2e parity gate sees it. A Playwright driver diffs `backend.log` per scenario. | `work-tmp/qa/browser/` (`matrix_app.py`, `qa_matrix.py`, `qa_matrix_fixes.py`, `qa_dynamic.py`, `qa_other.py`); session log `work-tmp/debug/20261029-234312-matrix_app.py-66991/backend.log` |
| Correct browser, containers and flows | Same setup. Covers forms, `clear_on_submit`, fragments, `run_every`, dialogs, tabs, `st.navigation`, bound widgets, `on_change="ignore"`, `st.stop`, fastReruns, and reconnects. | `work-tmp/qa/browser2/` (`app.py`, `t_*.py`); session log `work-tmp/debug/20261029-234146-app.py-66283/backend.log` |
| Reconnect to a new session | Production-mode server, restarted under an open page; branch and nightly | `work-tmp/qa/browser/qa_restart.py`, `qa_restart_triggers.py`, `restart_triggers_app.py` |
| Forged input | `AppTest._run(widget_state=...)` with forged `WidgetStates`, plus a raw websocket client against a real server | `work-tmp/qa/forged/` (`forged_apptest.py`/`.out`, `ws_forged.py`, `ws_forged_debug.out`, `dialog_probe.py`) |
| Agent API | `--server.enableAgentApi=true` on an app with about 85 keyed widgets. Includes an echo test, legal and invalid changes, `query_params` navigation, and validating every response against the served OpenAPI document. | `work-tmp/qa/agent/` (`agent_app.py`, `suite.py`, `suite_output.txt`, `nav_output.txt`, `shared_label2_output.txt`) |
| Static wire-field audit | Each frontend widget's `widgetMgr.set*Value` call against the backend `value_type` it registers | — |

## Test plan and results

### 1. A correct browser must never be refused

#### Widget matrix

All cases pass with no refusal, except the two marked.

| ID | Scenario | Result |
| --- | --- | --- |
| S1–S6 | selectbox: plain, `index=None` with clear, `accept_new_options`, shared labels, required with and without default (Backspace clear), 500 options, mixed objects, unkeyed | PASS |
| R1 | radio (plain, `index=None`, shared labels), checkbox, toggle | PASS (the shared-label flip is pre-existing, Info 1) |
| M1–M5 | multiselect: plain, `max_selections`, `accept_new_options`, shared labels, "Select all" (plain, shared labels gives `[1, 2, 1, 2, 1]`, with `max_selections` gives first 3) | PASS |
| **M6** | multiselect `default=["a", "a"]`, then "Select all" | **REFUSED** `duplicate_items` (warning), click lost. Issue 3 |
| SS1 | select_slider single, range, thumbs crossing, `format_func`, shared labels | PASS |
| P1–P4, P6, P7 | pills and segmented_control: single, multi, required with and without default, emoji and material icons, shared labels, unkeyed | PASS |
| **P5** | pills label with edge whitespace (`"🔥 Fire "`) | **REFUSED** `not_an_option`; a no-op on nightly too. Issue 4 |
| FB1 | feedback thumbs, faces, stars, select and deselect | PASS |
| N1–N5 | number_input: int at max, float step 0.01, `value=None` cleared, awkward `min=0.123` with `step=0.1`, required clear, 2**52 to 2**53, negative range | PASS |
| SL1–SL3 | float sliders at awkward bounds (`0.123`/`0.1`, `0.0001`, `-0.126`, `step=0.3`, `max=2.49`/`step=2.5`, `1e-7`) via Home, End, PageUp/Down and mouse drags; ranges with crossing thumbs; date, time, and datetime sliders | PASS. Rounded bounds read as the bounds |
| D1–D6 | date_input: typed, calendar, range with start-only and reversed clicks, `None` with clear, required range (start-only is blocked by the browser), min/max with `DD.MM.YYYY`, empty range default | PASS |
| T1–T2 | time_input (seconds step, `None`, required), datetime_input (min/max, popover, `None`) | PASS |
| C1 | color_picker: 6-char, 3-char (`#abc` gives `#aabbcc`), uppercase, a bare `123456`, open and close without a change on a `"#fff"` default, saturation click | PASS |
| TX1–TX6 | text_input and text_area: `max_chars`, default past `max_chars`, required (empty, spaces, NBSP, U+0085, U+200B, U+FEFF), password, `on_change="ignore"`, emoji counted in UTF-16 | PASS. The server's whitespace set matches the browser's `trim()` |
| CH1 | chat_input with `max_chars=10`, long text, emoji | PASS |
| PG1, MB1, X1 | pagination; menu_button; button, keyed tabs `on_change`, slider in a tab, download_button | PASS |
| DY1 | app shrinks bounds, `max_chars` and date max under held values, then grows them | PASS |
| DY2 | app swaps the options under held values (selectbox, multiselect, pills, radio, select_slider) | PASS |
| DY3 | `required` toggled on for empty text and pills, then fill and clear | PASS |
| DY4 | `disabled` toggled on a moved slider | PASS |
| LG1 | `format_func` relabelling (language switch) on 10 option widgets, keyed and unkeyed | PASS |
| PR1 | programmatic writes past constraints (text past `max_chars`, required `""`, `#ABC`, reversed date range), then reruns | PASS: kept as written, no `on_change` |
| O1–O2 | data_editor (edit, add row), dataframe selection, file_uploader, expander, popover open state, slider in a popover | PASS |
| RS1 | 93 widget values set, server restarted under the open page | PASS: every value kept, 0 refusals |
| **RS2** | first trigger after a server restart: form submit, button, menu_button, chat_input | **FAIL**: all 4 silently lost; all 4 land on nightly. Issue 1 |

#### Containers and flows

All pass. Details are in the `browser2` scripts.

- Required fields in forms, submitted twice.
- `clear_on_submit` with defaults past `max_chars` and with required pills that have no default, submitted 4 times.
- `clear_on_submit` with required fields, followed by reruns from outside the form.
- A form that remounts while values are staged (the staged values stayed staged).
- A form inside a fragment and a form inside a dialog.
- A `run_every=1` fragment over 31 ticks, with typing, clicks, and selections inside and outside it; callback counts were exact.
- Dialog open, close, and reopen.
- Keyed tabs, with 5 fast switches.
- `st.navigation` (`page_link`, sidebar, `switch_page`, back and forward, the same key on two pages).
- Bound widgets and links.
- `on_change="ignore"` on 9 widget types.
- `st.empty` replacement and `st.stop()`.
- Clicks during a 3 s run (the fastReruns case is not refused).
- Same-session reconnect.
- A new-session reconnect with TTL 0. Values were kept; that run did not use a trigger as the first interaction.

Every correct-browser refusal in this batch was a race the spec accepts:

- `not_rendered` on a click made right after unchecking the "Show admin" checkbox.
- `not_rendered` on a button click sent in the same JS tick as a page switch. Its value side effect is Issue 5.

#### Static wire-field audit

Every widget's frontend setter matches the field the backend accepts. The int/double pair is accepted. Components v1 accepts json, bytes and Arrow. select_slider sends a string array while a slider sends doubles, and both match.

### 2. Forged input is refused (fork A, all PASS)

In every case the callback did not fire, the previous (non-default) value was kept, the session did not stick, and the sentinel value never appeared in the log (password field included).

| Guarantee | Result |
| --- | --- |
| Unknown option: selectbox, radio, multiselect, select_slider, pills, feedback, tabs, menu_button | PASS. `not_an_option` with `set_value` re-sync; keyed segmented_control reads it as unchanged (spec-accepted) |
| `accept_new_options` | PASS. `""` refused, a repeated new label refused, new text accepted |
| `max_selections`, duplicates | PASS (`too_many_items`, `duplicate_items`) |
| Out of range: number, slider, date slider, date, datetime, pagination | PASS (`out_of_range`) |
| Malformed or wrong shape: fractions for ints, NaN, inf, bad colors, reversed or 3-item ranges | PASS (`malformed`, `bad_shape`) |
| Text past `max_chars`: text, area, password, chat; UTF-16 counting | PASS (`too_long`) |
| A change that empties a required text, selectbox, date, or single pills | PASS (`empty_required`) |
| A value for a disabled widget, a disabled button trigger | PASS (`disabled`) |
| A trigger for a hidden admin button, a closed dialog's button, another page's button | PASS (`not_rendered`) |
| Wrong wire type, ints past 2**53, unreadable JSON or date text | PASS (`wrong_type`, `unreadable`) |
| A disabled bound widget through the URL (AppTest and a real server) | PASS. The parameter is ignored and removed from the URL |
| Real websocket path | PASS. The refused widget's delta carries `set_value=True` with the held value |

### 3. Agent API (fork B)

| Check | Result |
| --- | --- |
| Echo every snapshot value back, initially and after changes (126 cases) | **FAIL for shared-label defaults** (Issue 2); all others accepted with no callback |
| Legal changes: inclusive bounds, exact `max_chars` in UTF-16, new options, `null`, forms, fragments, triggers | PASS |
| Invalid values give `invalid_value` naming the bound, options, `max_selections`, `max_chars`, layout, or `required`; `disabled_widget`; `not_on_page`; atomic refusal | PASS |
| `query_params` navigation: a disabled bound widget is ignored, reversed ranges are sorted, bad links dropped, text cut in UTF-16 | PASS |
| Every response validates against the served OpenAPI document; no undocumented keys | PASS |
| No refusal line in the server log for legal values | PASS |

### 4. Behavior changes from the product spec (fork C, branch against nightly)

| Behavior change | Branch | Nightly | Matches spec |
| --- | --- | --- | --- |
| Self-disabling button returns `True` in its click's run, callback once | `True` (form submit too) | `False` | Yes |
| A link with a reversed range is sorted (slider, date_input) | `(20, 80)`, URL rewritten | kept reversed | Yes |
| A disabled bound widget ignores its URL parameter, on load and after `page_link` | ignored, parameter removed | applied | Yes |
| An empty parameter for a required widget is cleared | default kept | `''` | Yes |
| A link past `max_chars` is cut in UTF-16 units | `😀😀😀` gives `😀😀` | — | Yes |
| A float slider at a bound reads as the bound | `0.123`, `0.0001`, `2.49` | reset to the default | Yes |
| Programmatic text past `max_chars` across a new-session reconnect | refused, falls back to the default | — | Yes |

## Issues found

### Issue 1 (High, regression): the first trigger after a reconnect to a new session is silently dropped

- **Test ID:** RS2
- **Description:** The frontend does not rerun when it reconnects to a new session. So the user's first interaction carries the whole widget map to a session that has registered nothing yet. `SessionState._check_incoming_widget_states` drops any active trigger with no metadata (`session_state.py:1055`), so a form submit, a button click, a `menu_button` pick, or a `chat_input` message is lost. The typed chat text is lost too. The button returns `False` and nothing is logged, even under `global.e2eTest`, so the e2e parity gate cannot see it.
  - The tech spec ("A trigger with no metadata is dropped ... it is a click on a stale element right after a reconnect") treats this as a narrow race. In practice it is every first trigger after every reconnect to a new session.
  - That covers every server restart or redeploy, a move to another replica, and any disconnect longer than `server.disconnectedSessionTTL` (default 120 s), such as laptop sleep or a mobile tab in the background.
- **Steps to reproduce:**
  1. `PYTHONPATH=. uv run python work-tmp/qa/browser/qa_restart_triggers.py` runs the branch in production mode on port 8674. Add `NIGHTLY=1.66.2.dev20261028` for the baseline.
  2. The script loads `restart_triggers_app.py`, types `Ann` into the form field, and restarts the server.
  3. It waits until the status widget is gone (reconnected), then clicks "Submit". It repeats the restart for the button, menu_button "Delete", and a chat message `hi`.
- **Expected (nightly):** `log=['submitted:Ann']`, `['go_true']`, `['mb:Delete']`, `['chat:hi']`.
- **Actual (branch):** `log=[]` for all four, 0 refusal lines. The second click works.
- **Notes:**
  - Same picture with the 93-widget matrix (`qa_restart.py`): every value survived, but the first `btn` click returned `False` (nightly: `True`).
  - On both builds the callbacks of that first trigger do not run, because there is no metadata at callback time, so that part is pre-existing.
- **Suggested fix:** do not drop unregistered triggers at the boundary. Keep them in `_unregistered_client_ids` like values, and let `_check_unregistered_client_value` check them at registration, where `is_rendered=True` and the default is the previous value. A trigger whose widget never registers in that run is discarded as stale at run end. This restores today's "returns `True` without its callback" and still refuses a forged trigger for a widget the run does not render.
  - An e2e test should click a button as the first interaction after `disconnectWebsocket()` with TTL 0. `widget_state_new_session_test.py` clicks "Rerun" but never asserts that the click landed.

### Issue 2 (Medium, regression in the agent API): echoing a shared-label value flips the widget and fires `on_change`

- **Source:** fork B, `work-tmp/qa/agent/shared_label2_output.txt`
- **Repro:**
  1. Render `st.selectbox("x", ["a", "A", "b"], format_func=str.upper, key="k", on_change=cb)`. The snapshot reports `"A"`.
  2. POST `{"widget_state": {"k": "A"}}`.
- **Expected:** a no-op.
- **Actual:** 200, `cb` fires, and `st.session_state.k` goes from `'a'` to `'A'`.
- **Scope:**
  - Also affects radio, pills, and select_slider; multiselect resolves to the first option and is fine.
  - Develop refused this echo as ambiguous. The branch accepts it as unchanged on the wire, and then the session resolves the label to the last option.
- **Fix idea:** leave a value that is unchanged on the wire out of the encoded `WidgetStates`.
- **Browser side:** the same flip is pre-existing in the browser (Info 1).

### Issue 3 (Low, correct-browser regression): "Select all" is refused when the default repeats an option

- **Test ID:** M6 (known open issue in the implementation notes)
- **Repro:**
  1. Render `st.multiselect("ms", ["a", "b", "c"], default=["a", "a"], select_all=True, on_change=cb)`.
  2. Open the dropdown and pick "Select all".
- **Expected (nightly):** `['a', 'a', 'b', 'c']`, `cb` once.
- **Actual (branch):**
  - The value stays `['a', 'a']` and `cb` does not run.
  - `WARNING ... Refused a client value for widget ...-ms_dup_default (duplicate_items) ... the message was forged or came from a different frontend version`.
  - It logs at warning in production too, because `duplicate_items` is not a race kind.
- **Fix idea:** let a repeat pass up to the count already in the stored value, or dedupe the default.

### Issue 4 (Low, log-only): a pills label with edge whitespace logs a refusal

- **Test ID:** P5 (known open issue)
- **Repro:** `st.pills("p", ["fire", "ice"], format_func={"fire": "🔥 Fire ", "ice": " Ice"}.get)`, then click "🔥 Fire".
- **Result:** the click is a no-op on both builds; the frontend sends the trimmed `"🔥 Fire"`.
- **What is new:** a `not_an_option` refusal (debug in production, warning under the parity gate) and a re-sync.
- **Note:** a leading space alone (`" Ice"`) works. An e2e app with such a label would fail the gate.

### Issue 5 (Low, accepted race with an undocumented side effect): a page-change race resets the current page's values

- **Source:** fork C, `work-tmp/qa/browser2/navrace_0ms.png`
- **Repro:**
  1. On page B, set a selectbox to `b2` and a text to `"typed on b"`.
  2. In one JS tick, click a `page_link` to A and a button on B (`setTimeout(..., 0)`).
- **Branch:** the app stays on page B, the values are back at their defaults, the button callback does not run, and three `not_rendered` lines are logged.
- **Nightly:** the values are kept and the button fires.
- **Why it matters:** this is the spec's "another page" race, but the whole widget map of page B is refused, not only the click. No refusal at 30 ms or more.

### Issue 6 (Low, agent API): the slider's browser rounding band also applies to agents

`sl_awk` (`min_value=0.123`, `step=0.1`) accepts `0.12` and `0.121` from the agent and reads both as `0.123`, firing the callback. `0.119` is refused with "takes values from 0.123 to 0.9996". So a value outside the bound the agent was told about lands silently. The agent could be held to the exact bounds.

### Issue 7 (Low, agent API, pre-existing): seconds are silently dropped from time and datetime values

`"2026-05-05T11:30:45"` lands as 11:30, and `"10:00:30"` (step 900) lands as 10:00. The spec wants silent corrections gone, but this one is unchanged from develop.

### Issue 8 (Low, agent API wording and schema)

- An unbounded `number_input` reports "takes values from 0 to 9007199254740991", the JavaScript safe-integer limit, which the snapshot never shows.
- The `empty_required` message always appends "Text of only whitespace is empty, and so is a date range without both ends", even for a selectbox or a number input.
- Datetime bounds print with seconds (`2026-01-01T00:00:00`), while the widget takes `YYYY-MM-DDTHH:MM`.
- A required date range's `value_schema` has no `minItems: 2`.
- A date the deserializer cannot parse (`"tomorrow"`) gets the generic message. This is documented.

### Issue 9 (Low, observability)

`out_of_range`, `not_an_option`, `too_long`, `empty_required`, `disabled`, and `not_rendered` log at debug by design (D11), so a forging client that avoids the structural kinds leaves no trace at the default log level. Issue 1's dropped triggers log nothing at any level. Both support the rejection-counter follow-up.

### Info

1. **Pre-existing, identical on nightly: shared-label widgets flip on the first unrelated rerun.**
   - Affects selectbox, radio, select_slider, pills, segmented_control, and an unkeyed selectbox.
   - The browser sends the mounted default's label. The server resolves it to the last option with that label (`1` becomes `3` for `odd`/`even` labels), and `on_change` fires once without user input (`work-tmp/qa/browser/shared_app.py`, `qa_shared.py`).
   - The spec keeps "resolves as before", but this is worth its own issue.
2. **Components v2:** a trigger with malformed JSON is accepted silently, because `handle_deserialize` returns the raw string; an undeclared event name runs nothing and logs nothing. Out of scope (fork A).
3. **Pre-existing, same on nightly:** after leaving a page with bound widgets through sidebar navigation, Back returns to it with an empty query string, and a bound widget's change replaces the history entry (fork C).
4. **Frontend, not checked on nightly:**
   - A text input whose default is longer than its `max_chars` does not commit edits that stay over the limit, such as deleting one character.
   - `number_input` stepping from `0.123` with `step=0.1` lands on the step grid (`0.2`).
   - React Aria cannot reach `max_value=0.9996` (End gives `0.92`; known).

## Recommendations

1. Fix Issue 1 before release: check unregistered triggers at registration instead of dropping them at the boundary. Add an e2e test whose first interaction after a reconnect to a new session is a button and a form submit, and assert that it landed.
2. Fix Issue 2 by leaving wire-unchanged agent values out of the rerun's widget states.
3. Decide Issues 3 and 4 before the full e2e suite runs under the gate. Both are correct-browser refusals; Issue 3 logs at warning in production.
4. Correct the tech spec's "right after a reconnect" wording, and the product spec's sync-races bullet, to match whatever Issue 1's fix does.
5. Treat the agent message nits (Issue 8) as one small follow-up, together with stating `minimum`/`maximum`/`maxLength` in `value_schema`.

## Notes

- Debug sessions ran with `STREAMLIT_GLOBAL_E2E_TEST=true`, so every refusal is logged at warning level and none is deduplicated.
- The A/B baseline nightly needs a shim for selectbox `required` (`/tmp/qa-ab-shared/shim.py`).
- Not tested: forged uploads, data editor edit policy, and fragment-ID forging (Phase 2 or later); an old frontend across an upgrade; WebKit and Firefox (Chromium only).
- No source files were modified and nothing was committed. All servers started for QA are stopped.
