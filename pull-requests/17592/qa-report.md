# QA plan and report: agent API writes (PR 4, `feature/agent-api-writes`)

- **Date:** 2026-10-21
- **Branch:** `feature/agent-api-writes` @ `27d6bb21d8`, stacked on `origin/feature/agent-sessions-interact` (PR 3, [#17582](https://github.com/streamlit/streamlit/pull/17582)) @ `ed419f9e9f`
- **Scope:** only what `git diff origin/feature/agent-sessions-interact...HEAD` adds: `widget_state`, `trigger`, validation against the last snapshot, the new error codes, fragment/dialog scoping, bound-parameter dropping, and timed-out write collection.

## Summary

| | Count |
| --- | --- |
| Checks run | 472 |
| Passed | 432 |
| Failed | 7 (4 distinct issues, all Low) |
| Informational (spec-described lenient behavior or observations) | 33 |
| Blocked | 0 |

**Overall status: PASS with minor issues.** Every value widget type round-trips its reported value, accepts new values with exactly one callback, and handles `null`/`[]` as the spec describes. Every refusal code fires with the right HTTP status before anything runs. Forms, fragments, dialogs, triggers, bound query params, and timed-out write collection behave as specified. The same browser gestures produce identical text output on this branch and on PR 3, with the agent API on or off, so the branch is a no-op for browser sessions. Agent requests and the equivalent browser gestures produce identical callback logs and outputs, apart from the declared divergences.

The four issues are all about wrong error codes for rare edge cases, or a known limitation with a worse consequence than the plan describes. None of them corrupt state for a well-behaved client.

Also passing: the existing unit tests (`lib/tests/streamlit/runtime/agent`, `starlette_agent_routes_test.py`, `app_session_test.py`, `session_state_test.py`: 823 passed) and `make run-e2e-test e2e_playwright/agent_api_flows_test.py` (2 passed).

## Issues found

### Issue 1: A keyed `st.link_button` without `on_click` answers `unknown_key` although the snapshot lists its key

- **Severity:** Low
- **Checks:** `KD:k_link`, `T-LNKPLAIN`, `M-LNK`
- **Steps to reproduce:**
  1. App: `st.link_button("Plain link", "https://example.com", key="k_link")` (default `on_click="ignore"`).
  2. `POST {}`. The tree has a `link_button` node with `"key": "k_link"`.
  3. `POST {"session_id": ..., "trigger": {"key": "k_link"}}` (or `widget_state: {"k_link": 1}`).
- **Expected:** `400 unsupported_element` ("display-only"). The spec lists "a keyed display element" under `unsupported_element` (product spec, around L800). Keyed `st.dataframe`, `st.vega_lite_chart`, `st.altair_chart`, `st.pydeck_chart`, `st.container`, and `st.expander` all return this correctly.
- **Actual:** `404 unknown_key`: "No element with key 'k_link' is registered in this session. Read the keys from the latest snapshot." That contradicts the snapshot the client just read, and a client following the advice would loop.
- **Suspected root cause:** `widget_patch.resolve_element_id` (`lib/streamlit/runtime/agent/widget_patch.py` L130-146) only resolves an authored key through the widget key map (`get_widget_id_from_key`) or when the key is itself an `element_states` key. `st.link_button` with a key computes an element ID of the form `$$ID-<hash>-k_link`, but registers no widget (`button.py` L1573-1633), and reports `key=link_button_proto.id` (L1645). So `element_states` is keyed by the full `$$ID`, the widget key map has no entry, and resolution falls through to `unknown_key`. The snapshot maps it back for display with `_public_key` (`snapshot.py` L447-456). Suggested fix: resolve an authored key against the public keys of `element_states`, for example with a `user_key_from_element_id(id) == key` lookup or a map the snapshot builds once.

### Issue 2: `st.download_button(on_click="ignore")` answers `not_on_page` and blames a closed dialog or compile error

- **Severity:** Low
- **Checks:** `KD:k_dl`, `T-DLIGN`
- **Steps to reproduce:**
  1. App: `st.download_button("Ignore dl", data="a", file_name="a.txt", key="k_dl", on_click="ignore")`.
  2. `POST {}`, then `POST {"session_id": ..., "trigger": {"key": "k_dl"}}`.
- **Expected:** `400 unsupported_element`. The element is on the page, but the description has no action because a click never reaches the server.
- **Actual:** `409 not_on_page`: "is in the latest snapshot but cannot be used now: it is in a closed dialog, or the script failed to compile." Neither is true.
- **Suspected root cause:** `_addressable` (`widget_patch.py` L209-217) assumes that a registered widget the snapshot shows as not actionable must be in a closed dialog, or on a page that failed to compile. `download_button` always calls `register_widget(... value_type="trigger_value")` (`button.py` L1495-1506), even with `on_click="ignore"`, while its description sets `action=None` (L1524). Suggested fix: record why an element is not actionable in `ElementState` (closed dialog, compile error, or no action), and map "no action" to `unsupported_element`.

### Issue 3: After a timed-out write whose result is discarded, a write to a widget that run removed is accepted, and its callback fires

- **Severity:** Low. The plan accepts this staleness as a known limitation (§6.2), but the consequence is a callback running, not just a no-op.
- **Check:** `ST-2`
- **Steps to reproduce** (`stale_app.py`, `--server.agentRunTimeout=2`):
  1. The app renders `st.selectbox("Region", key="region", on_change=...)` unless the checkbox `hide` is set. The first run with `hide` set sleeps 4 s.
  2. `POST {"session_id", "widget_state": {"hide": true}}` returns `202 run_timed_out`. Wait until that run finishes, and do not collect it.
  3. `POST {"session_id", "widget_state": {"region": "APAC"}}`.
- **Expected:** `409 not_on_page`. Per the spec, validation exists so that "a key for a control that is no longer on the page" is not accepted and run.
- **Actual:** `200`. The `region` node is absent, but `region`'s `on_change` ran (`region_changes=1`), and `st.session_state.region == "APAC"` during that run. A consequential callback can fire for a control that is not on the page.
- **Suspected root cause:** `_run_interaction` discards the uncollected result (`interaction.py` L707-710 only carries over the query string), then validates against `session.element_states` (L814). That field is only updated in `_settle` (L848), so it still describes the page before the timed-out run. The session-state metadata for `region` still exists, so the callback runs. Suggested fix: when a pending timed-out run is discarded and the request carries writes, either refresh `element_states` from that run's messages, or refuse the writes until the client collects with `{session_id}`.

### Issue 4: Option objects that compare unequal across reruns fire different callbacks in the browser and through the agent API

- **Severity:** Low. This is a pre-existing browser behavior, and the agent behavior is arguably the correct one.
- **Checks:** `B-DC1`. Also seen in the first run of the widget suite before the test app moved its class to a module.
- **Steps to reproduce** (`dc_app.py`): a `@dataclass` defined in the script is used as `st.selectbox` options, with `on_change` loggers on the selectbox and on a checkbox. Select "Rome", then toggle the checkbox twice.
- **Browser** (identical on PR 3 and this branch): `["city", "city", "other", "city", "other"]`. The `city` callback re-fires on every rerun, because old and new option objects are unequal.
- **Agent:** `["city", "other", "other"]`.
- **Cause:** the agent sends only the addressed widgets (`build_widget_states`), while the browser resends every widget each time, and `SessionState._widget_changed` (`session_state.py` L1359-1366) compares the objects. Echoing such a widget's own reported value through the agent can also fire its callback. Worth a line in the divergences document; no fix is needed on this branch.

## Observations and declared behavior that was verified (not failures)

- **Batch callback order follows the request's JSON key order, not page order** (`O-1`, `O-2`). `_call_callbacks` iterates `_new_widget_state` in insertion order (`session_state.py` L970). The spec says a batch has no gesture order. Interdependent callbacks may still behave differently depending on how a client serializes the object, which may be worth documenting.
- **An authored key and its internal `$$ID` in one batch is accepted, and the last one wins** (`A-DUP1`). The plan lists `invalid_request` as optional hardening. A client cannot normally see the `$$ID` of a keyed widget.
- **States a browser cannot produce are accepted:** a multiselect with duplicates (`["a", "a"]`), an empty-string new option for `accept_new_options` (`""`, `[""]`), and a reversed slider range (the spec says it is stored as sent).
- **Silent coercions match the spec text:** an out-of-range number, slider, or pagination value resets to its default. A fraction is truncated. A malformed date or color resets. `max_chars` cuts the text. A short `select_slider` range resets. `time_input` with the default 15-minute step drops seconds (`"10:15:30"` → `10:15`).
- **Options that share a label are always refused,** so their reported value cannot round-trip (`HG-SAME`, spec L1044).
- **`menu_button` with `format_func` takes the label** (`"opt2"`) and passes the original option (`2`) to the app. The raw option text is refused.
- **After a callback raises,** the snapshot has no actions until a plain rerun, so a write answers `not_on_page` (`TO-11b`). This matches the browser, which also clears the page.
- **`GET /_stcore/agent/openapi.json` is not implemented** yet on this stack, so the requirement that it list every error code could not be checked. It is out of scope for PR 4.
- **Password values** never appear in a snapshot or an error body (`W-PW1`, `W-PW2`), and never in the server logs.
- **Declared divergences confirmed against a real browser:**
  - `clear_on_submit` is not applied (`fc_current` stays `'keep'`).
  - `on_change="ignore"` reruns through the API, while the browser waits.
  - Setting a bound widget drops its parameter from `query_params`, while the browser rewrites it.

## Test plan and results by area

Per-check details (expected, actual, status) are in `results-<suite>.json` next to this report. Below, each row is a group of checks.

### Value widgets (`widgets_app.py`, `qa_widgets.py`): 219 checks, 0 failed, 20 info

| Area | Scenario | Expected | Result |
| --- | --- | --- | --- |
| Round trip | Echo all 44 reported values in one batch, then each alone. Echo the newly reported value after each of 56 sets. | 200, values unchanged, no callbacks, one run | PASS |
| Set | checkbox, toggle, radio (incl. `index=None`), selectbox (default, `index=None`, `accept_new_options`, object options with `format_func`, int options by label and by number), multiselect (incl. `max_selections`, `accept_new_options`), select_slider single and range (labels and numbers), slider int, float, range, date, time, datetime, and tz-aware (offset form, naive form taking the slider's zone, bare date at midnight), number_input int, float, and `None`, text_input (unicode, RTL override), text_area, date_input single, range (2, 1, 0 items), and `None`, time_input, datetime_input (`T`, space, and bare-date forms), color_picker, pills single, default, multi, and required, segmented_control single and multi, feedback thumbs and stars (`1.0` counts as `1`), pagination, tabs, expander, popover with `on_change="rerun"` | Correct app value, exactly one callback | PASS |
| `null` | 25 widgets: non-clearable resets to the default, clearable with a default clears (`pills`, `segmented_control`, `feedback`), clearable with an empty default gives `None` (not `""` for `selectbox(index=None)`), and `[]` clears lists | As the spec describes | PASS |
| Refusals | 40 wrong values: wrong JSON type, bool for a number, text for a number, a bare value for an array, a list for a single value, `null` inside a list, not an option (the message lists the legal values), over `max_selections`/`maxItems`, raw microseconds for a temporal slider, a foreign or any offset, unreadable ISO text, int64 overflow | 400 `invalid_value` | PASS |
| Non-finite | `NaN`, `Infinity`, `-Infinity` (not valid JSON, so `invalid_request`), `1e400` (`invalid_value`) | 400 | PASS |
| Large ints | `2**53-1`, `10**30`, `10**400`, `2**70` | No 5xx | PASS |
| Password | Set it; the snapshot shows no value; 5 wrong-typed values | Never echoed | PASS |
| Empty batch | `widget_state: {}` and `widget_state: null` on a session | Plain rerun | PASS |
| Batch | Three changes in one request | One rerun, three callbacks | PASS |

### Triggers, addressing, forms, fragments, dialogs (`flows_app.py`, `qa_flows.py`): 104 checks, 2 failed (Issues 1 and 2)

| Area | Scenario | Result |
| --- | --- | --- |
| Button | Fires once and returns `True` for that run only. A rerun does not re-fire it. A `value` gives `invalid_value`; `value: null` is accepted. | PASS |
| download_button / link_button with `on_click` | Callback fires | PASS |
| `on_click="ignore"` variants | `unsupported_element` expected | **FAIL** (Issues 1 and 2) |
| Disabled button or slider | 409 `disabled_widget` | PASS |
| Keyless button by `$$ID` | Fires | PASS |
| menu_button | The option reaches the callback and the return value. It does not persist across a rerun. A missing value, an unknown option, a number, an object, or a list gives `invalid_value` listing the options. | PASS |
| chat_input | Text, unicode, and `""` reach the app. A rerun sends nothing. A missing value, a number, or a list gives `invalid_value`. | PASS |
| Value and trigger mix-ups | `not_a_trigger` and `not_a_value` (button, chat_input) | PASS |
| Malformed | `trigger` as `{}`, `{"key": 1}`, a list, an extra field, a string, or with no key. `widget_state` as a list or a string. | 400 `invalid_request`: PASS |
| Unknown keys | A typo, a fabricated `$$ID`, `""`, unicode, a 100k-character key, a key with NUL, a never-rendered conditional widget, and a batch that reveals and sets the widget in one go | 404 `unknown_key`: PASS |
| Stale keys | A conditional widget hidden by the last run, and a keyless slider's old `$$ID` after its bound changed (the message hints at `label`) | 409 `not_on_page`: PASS |
| Unsupported | `file_uploader` (support reason), a keyed container, a form key as a value and as a trigger | 400 `unsupported_element`: PASS |
| `on_change="ignore"` | The value applies and the app reruns | PASS |
| Bound query params | A creating call seeds the widget. Setting it drops `region` and keeps `utm`. The next rerun keeps the value. | PASS |
| Navigation mix | `query_params` or `page` with writes gives `invalid_request`. `context` with writes is accepted. A creating call with `widget_state`, `trigger`, or `widget_state: {}` gives `invalid_request` with no `session_id`. A misspelled field gives `invalid_request`. | PASS |
| Forms | Fields without a submit give `missing_form_submit`. Fields plus Draft, then partial fields plus Save, keep the omitted field. Submit alone works. `cross_form_batch` for: form A field with form B submit, a field with an outside widget, a submit with the other form's field, a field with an outside button, two forms without a submit. A submit with a `value` gives `invalid_value`. `clear_on_submit` is not applied (declared). | PASS |
| Fragments | A radio in a fragment reruns only the fragment. A callback calling `st.rerun(scope="fragment")` stays scoped. Fragment plus main, or two fragments, is a full rerun that applies every value. A write in a `run_every` fragment is scoped. `run_every` never fires between agent requests. | PASS |
| Dialogs | `on_dismiss="ignore"`: an in-dialog write and button keep it open and scoped, and there is no overlay key. `cross_dialog_batch` for a dialog widget with an outside widget, and an outside widget with a dialog trigger; the dialog stays open and nothing is applied. A plain rerun closes it. The closed dialog's widget and button give `not_on_page`. `on_dismiss="rerun"`: the overlay key closes it with a full rerun; overlay plus a body field gives `cross_dialog_batch`; the old overlay key afterwards is refused. A callable `on_dismiss` runs. A multi-step dialog advances with `st.rerun(scope="fragment")` and closes with `st.rerun()`. An outside trigger while a dialog is open is allowed. | PASS (D-15 was a test expectation error; browser parity confirms it) |
| Retry | The same click sent twice after a 200 fires twice | PASS |

### Edge, adversarial, timeouts, multipage, compile errors (`qa_edge.py`): 48 checks, 0 failed

| Area | Scenario | Result |
| --- | --- | --- |
| Timeouts (`slow_app.py`, 2 s timeout) | A slow write gives 202. A different write while it runs gives `session_busy`. The same write after the run collects it (`runs=2`). A timed-out click is collected by `{session_id}` with `clicks=1`. Resending the same click while it runs waits and gives 202 again; afterwards it collects with `clicks=2`, never 3. Of two concurrent writes, one gets 202 and one 409; the click counts once and the refused write is not applied. | PASS |
| Callbacks | A raising callback gives 200 with `status: "error"`, and the session recovers. A callback calling `st.rerun()` settles the chain. | PASS |
| Multipage (`mpa_app.py`) | A page-A widget after navigating to B gives `not_on_page`. Page-B and shared widgets can be written together. `page` with `widget_state` gives `invalid_request`. | PASS |
| Compile error | The snapshot has `status: "error"` and no actions, and a write gives `not_on_page`. After the fix, a write is still refused until a plain rerun, then works with state kept. | PASS |
| Huge (`huge_app.py`) | 10k-option selectbox: setting the last option takes 0.03 s, and an invalid one lists 20 options "and 9980 more.". Selecting all 10k multiselect options takes 0.6 s; a 10k list with one bad item is refused instantly. A 1 MB string, lists nested 100, 1k, and 100k deep, an object nested 50k deep, and 20k unknown keys never produce a 5xx. | PASS |
| Unicode | `日本`, `🎉`, and spaces in options. NFD versus NFC are distinct. A unicode authored key works (`O-3`). | PASS |
| Big int options | Named by a JSON number, and round-trip as reported text | PASS |
| Fuzz | 45 widgets × 18 hostile values (810 requests): only 200 or 400, never an app error after an accepted value. Every value widget refuses a trigger. | PASS |

### Corners (`misc_app.py`, `keyed_display_app.py`, `stale_app.py`, `order_app.py`): 34 checks, 4 failed (Issues 1-3)

The `chat_input(accept_file=True)` text path, pills with date options, `select_slider` with `format_func` (label in, raw value refused), feedback faces, a dialog opened from a fragment (the dialog node carries the opener's fragment and the body carries its own; in-dialog writes and dismiss stay scoped), and a form inside a fragment all pass. The failures are the keyed `link_button`/`download_button` codes and `ST-2`.

### Browser parity and regression (`qa_browser.py`, Playwright Chromium): 67 checks, 1 failed (Issue 4)

| Check | Method | Result |
| --- | --- | --- |
| R-OFF (20) | The same 18-gesture browser script on `flows_app.py` (button, download, link, menu, chat, bound selectbox, fragment radio, fragment `st.rerun`, form Draft and Save, `clear_on_submit`, `on_change="ignore"`, callable dismiss, multi-step dialog, ignore dialog) on **this branch versus PR 3** (a worktree of `ed419f9e9f`), API off. Text lines and `page_runs`/`frag_runs` increments compared after every gesture. | Identical: PASS |
| R-ON (20) | The same script on this branch, API on versus off | Identical: PASS |
| B-FLOW (20) | Browser versus agent (one request per gesture) on the same app | Identical, except the declared divergences (`ign_val` and its run counters, `fc_current`): PASS |
| B-W (5) | Deselecting a default pill, a segmented control, and a star (browser), versus `null` (agent). Selecting the 5th star versus `4`. Callback logs. | Identical: PASS |
| B-DC (2) | In-script dataclass options | **FAIL Low** (Issue 4) |

Screenshots of the final browser state are in `screenshots/`.

## Artifacts and cleanup

- **Apps:** `widgets_app.py`, `flows_app.py`, `dc_app.py`, `slow_app.py`, `stale_app.py`, `mpa_app.py`, `huge_app.py`, `misc_app.py`, `keyed_display_app.py`, `order_app.py`, `compile_app_valid.txt`, and `qa_types.py`.
- **Scripts:** `qa_client.py` (server launcher, client, recorder), `qa_widgets.py`, `qa_flows.py`, `qa_edge.py`, `qa_misc.py`, and `qa_browser.py`. Run them with `cd work-tmp/qa-agent-writes && uv run python qa_<suite>.py`; `qa_browser.py` needs `PYTHONPATH=<repo root>` and a `base-wt` worktree for the R-OFF comparison.
- **Raw results:** `results-*.json`, `flows_steps.json` (per-gesture lines for browser, base, and agent), and the `server-*.log` files.
- **Cleanup:** every server was started per suite and stopped on exit, and no `streamlit run` processes remain. The temporary PR 3 worktree was removed with `git worktree remove`. The repository has no tracked changes.
