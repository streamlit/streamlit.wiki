# Implementation plan: keyed select widgets keep their selection when `format_func` labels change

Issue: https://github.com/streamlit/streamlit/issues/17175
Branch: `lukasmasuch/streamlit-17175-behaviour-fix`
Related open PR (same approach): https://github.com/streamlit/streamlit/pull/17232

Phase 1 reproduced the bug on `origin/develop`. It is feasible to fix in this repo, and it is not fixed on develop. The working tree already contains an uncommitted candidate that matches this plan. Phase 3 should align that diff with the steps below and fill the gaps called out under "Candidate diff". Do not revert the candidate and rewrite it.

## Bug summary and reproduction notes

Keyed `st.selectbox` and `st.multiselect` drop the user's selection on the rerun after `format_func` starts returning new display strings. The options and the key are unchanged. The Python value is still correct on the rerun that changes the labels. The UI keeps the old labels. The following rerun cannot map those stale labels and clears the widget.

`st.radio` and `st.select_slider` use the same wire format and the same `set_value` gate, so they are the same bug. Phase 1 exercised selectbox and multiselect. The fix covers all four.

Repro script: `work-tmp/debug/issue_17175.py`

Screenshots from the develop reproduction:

- `work-tmp/debug/issue_17175_after_selection.png`
- `work-tmp/debug/issue_17175_after_label_change.png`
- `work-tmp/debug/issue_17175_after_second_rerun.png`

The script uses `st.session_state["elapsed"]` in place of `int(time.time() - start_time)`. "Advance clock" increments that counter. "Rerun" runs again without changing labels. Both widgets are keyed. The selectbox uses `index=None`.

Observed on develop:

1. Select A, then D, E, and F. Python values are `A` and `[D, E, F]`. The UI shows the current formatted labels.
2. Advance the clock so `format_func` emits new labels. Python values stay `A` and `[D, E, F]`. The UI still shows the old labels, because the backend did not send `set_value`.
3. A later rerun submits those stale labels. The selectbox becomes `None` (`index=None`). The multiselect becomes `[]`.

After the fix, step 2 must push the new labels into the frontend without an extra rerun and without `on_change`. Step 3 must keep `A` and `[D, E, F]`, and the UI must show the new labels.

## Root cause

The wire value of these widgets is the formatted label, not the Python option:

- `SelectboxSerde` and `RadioSerde` use `string_value`.
- `MultiSelectSerde` and `SelectSliderSerde` use `string_array_value`.

`serialize` runs `format_func` and returns that string. `deserialize` maps the string back through `formatted_option_to_option_index` (multiselect uses `formatted_options.index`). A string that is not a current label does not map to the option.

Keyed identity is stable, so this is not a remount:

- `st.selectbox` uses `key_as_main_identity={"accept_new_options"}`.
- `st.multiselect` uses `key_as_main_identity={"max_selections", "accept_new_options"}`.
- `st.radio` and `st.select_slider` use `key_as_main_identity=True`.

`compute_and_register_element_id` still receives `options=formatted_options`. With a user key, those strings are not the identity (except the fields named above). The same widget id survives a label change.

`on_script_will_rerun` applies the browser proto and then deserializes with the previous run's serde while it checks callbacks (`WStates.__getitem__` caches the result as a `Value`). The old label still maps, so the first rerun after a label change still holds the right option and does not fire `on_change`. `register_widget` reads that cached value. It also captures `incoming_serialized_value` / `incoming_serialized_values` before it installs this run's serializer (`SessionState.register_widget`). If the value is already deserialized, `get_serialized` re-serializes it with the previous serializer, so the captured wire label is still the old one.

Each widget copies `serde.serialize(current_value)` into `raw_value` or `raw_values` and sets `set_value` only when `value_needs_reset` or `widget_state.value_changed`. A label-only change matches neither flag. The options list in the proto updates, but the frontend's stored selection stays the old label.

The next rerun deserializes that stale label with the new serde:

- Selectbox and radio return the unmatched string. `resolve_value_against_options` / `validate_and_sync_value_with_options` then reset to the default. With `index=None`, that default is `None`.
- Multiselect's `validate_and_sync_multiselect_value_with_options` drops strings that are not current options, so the selection becomes `[]`.
- Select slider's `deserialize` falls back to the default index when a label is missing.

The frontend already knows how to apply a backend value. `Selectbox`, `Multiselect`, `Radio`, and `Slider` all use `useBasicWidgetState`. When `element.setValue` is true, the effect calls `setNextValueWithSource({ value, fromUser: false })`. `WidgetStateManager` treats a missing `triggerRerun` as `fromUser`, so this write updates widget state and does not schedule a rerun. `AppRoot.canReuseElementPayload` (`frontend/lib/src/render-tree/AppRoot.ts`) reuses the previous element object when the element hash matches and `hasOneShotEffect` is false. A reused object can miss a new `setValue`. `has_one_shot_effect` must be true whenever this path sends `set_value` because the labels changed.

### Live `format_func`

The paragraph above is true when `format_func` closes over a value from the previous run. It is not true when `format_func` reads current session state or the clock on every call, which is the reproduction in issue 17175 (`time.time()`).

Callbacks deserialize the proto before `register_widget` runs. After that, the stored state is a `Value`, and `get_serialized` runs the previous serializer. That serializer calls the same live `format_func`, which already returns the new label. `incoming_serialized_*` then matches the new serialization, `labels_changed` stays false, and `set_value` is never sent. The UI keeps the old label. The next rerun clears the widget.

`WStates` now keeps the browser's `string_value` or `string_array_value` from the proto that arrived, including after deserialization. `register_widget` prefers that payload over `get_serialized`. A programmatic `Value` drops the stored payload. Disabled widgets and URL binding still clear the incoming fields they return to callers. The string-array payload is copied on read so a caller cannot mutate what was stored.

The e2e `format_func` reads `st.session_state` on every call so this path is what the browser test exercises. A selectbox AppTest holds the previous label until `set_value` updates it, because AppTest would otherwise reformat the outgoing value itself.

## Relevant existing patterns

Copy the label-refresh block in `lib/streamlit/elements/widgets/button_group.py` (the comment and the `labels_changed` check just before `proto.raw_values` / `proto.set_value`, around the `correct_serialization` comparison).

That block:

1. Serializes the current Python value with this run's serializer.
2. Compares it to `widget_state.incoming_serialized_values`, which was captured before this run's serializer ran.
3. Sets `raw_values` and `set_value` when they differ, in addition to the existing `value_needs_reset` and `value_changed` cases.
4. Passes the same condition as `has_one_shot_effect` on `_enqueue`.

The comparison is order-sensitive. `button_group` tests lock that `serialize` preserves the frontend's selection order (`test_multi_select_no_set_value_pushed_when_labels_unchanged`). A serialize-by-option-index change would push `set_value` on every multi-select rerun. `MultiSelectSerde.serialize` already walks the selected values in stored order. Keep that order.

`button_group` also has a `session_state_fallback` inside its serde (`_SingleSelectButtonGroupSerde.deserialize` and `_MultiSelectButtonGroupSerde.deserialize`). That fallback exists so a stale wire label, deserialized with the new mapping, does not become the default and look like a user change. Do not copy it. These four widgets already keep the Python value on the first rerun via the previous serde. Resending `set_value` on that rerun makes the next submission carry the new label, so the callback stays quiet. Add the fallback only if the `on_change` unit tests below show a callback when nothing but the label changed.

`RegisterWidgetResult.incoming_serialized_value` and `incoming_serialized_values` (`lib/streamlit/runtime/state/common.py`) are the fields to compare. They are `None` when no wire value is stored, and `register_widget` clears them when a disabled widget's frontend value is discarded or when URL binding replaces that value. `labels_changed` must stay false in those cases.

## Files to create or modify

Modify:

- `lib/streamlit/elements/widgets/selectbox.py`
- `lib/streamlit/elements/widgets/multiselect.py`
- `lib/streamlit/elements/widgets/radio.py`
- `lib/streamlit/elements/widgets/select_slider.py`
- `lib/streamlit/runtime/state/session_state.py`
- `lib/tests/streamlit/elements/selectbox_test.py`
- `lib/tests/streamlit/runtime/state/session_state_test.py`
- `lib/tests/streamlit/elements/multiselect_test.py`
- `lib/tests/streamlit/elements/radio_test.py`
- `lib/tests/streamlit/elements/select_slider_test.py`

Create (the candidate already added these as untracked files; extend them):

- `e2e_playwright/st_select_widgets_format_func_labels.py`
- `e2e_playwright/st_select_widgets_format_func_labels_test.py`

Leave unchanged:

- Serde classes, except if a test shows selection order is not preserved. It is preserved today.
- `compute_and_register_element_id` arguments and `key_as_main_identity`.
- `format_func` docstrings (`selectbox.py`, `radio.py`, `multiselect.py`, and the select-slider docstring).
- Frontend hooks, `WidgetStateManager`, and query-param binding.
- `button_group.py`.

## Implementation steps

The candidate diff already implements steps 1–4. Phase 3 should keep that behavior, keep the working-tree comments where they still match the code, and apply steps 5–6.

### 1. Selectbox and radio (`string_value`)

After the existing option validation (`resolve_value_against_options` in selectbox, `validate_and_sync_value_with_options` in radio), serialize once and detect a label change:

```python
serialized_value = serde.serialize(current_value)
labels_changed = (
    serialized_value is not None
    and widget_state.incoming_serialized_value is not None
    and serialized_value in formatted_option_to_option_index
    and widget_state.incoming_serialized_value != serialized_value
)
```

When `value_needs_reset or widget_state.value_changed or labels_changed`, keep the existing `raw_value` assignment and set `set_value = True`. Pass the same three-way OR as `has_one_shot_effect`.

The membership check is required. `serialize` returns `format_func(v)` even when `v` is not an option. For `accept_new_options` on selectbox, that string is user-entered text and must not be replaced. Radio has no `accept_new_options`, but the same check avoids pushing a non-option serialization. The explicit `serialized_value is not None` check matches the candidate; an empty selection (`index=None`, nothing chosen) must not set `labels_changed`.

### 2. Multiselect (`string_array_value`)

```python
serialized_values = serde.serialize(current_values)
labels_changed = (
    widget_state.incoming_serialized_values is not None
    and widget_state.incoming_serialized_values != serialized_values
    and all(
        value in formatted_option_to_option_index for value in serialized_values
    )
)
```

On a hit, assign `proto.raw_values[:] = serialized_values` and set `set_value`. Include `labels_changed` in `has_one_shot_effect`.

`all(...)` is the `accept_new_options` guard. If any serialized entry is not a current formatted option, skip the compare for the whole selection. That includes a mixed selection of real options plus typed text. Rewriting the typed text through `format_func` is the outcome this guard prevents.

Compare the lists as ordered sequences. Do not sort them and do not rebuild them by walking `options`.

### 3. Select slider (`string_array_value`)

```python
serialized_value = serde.serialize(current_value)
labels_changed = (
    widget_state.incoming_serialized_values is not None
    and widget_state.incoming_serialized_values != serialized_value
)
```

On a hit, assign `slider_proto.raw_value[:] = serialized_value` and set `set_value`. Include `labels_changed` in `has_one_shot_effect`.

Select slider has no `accept_new_options` path. A validated selection serializes to formatted option labels (one string, or two for a range, in range order). Do not add the membership guard and do not add free-text handling. This matches the candidate and PR 17232. The "skip unless every value is a real formatted option" rule is for widgets whose serializer can emit user-entered text.

### 4. What the proto write must not change

- `value_needs_reset` and `widget_state.value_changed` still set `set_value`, as they do today.
- The Python return value stays `current_value`. This path updates the frontend label. It does not change the option the script returns.
- `on_change` is dispatched in `on_script_will_rerun`, before this block runs. A label-only difference must not be a widget-value change, so the callback does not run on that rerun. The `fromUser: false` apply means the browser does not start another run just to echo the new label. The next real rerun submits the new label, which maps to the same option, so the callback stays quiet then too.
- Do not install `session_state_fallback` on these serdes unless step 5's callback assertions fail.

### 5. Tests to add on top of the candidate

The candidate already has the resend tests and the pure user-entered-text tests. Fill these gaps:

- `on_change` counter on multiselect, radio, and select slider, matching `test_selectbox_resends_new_label_when_format_func_output_changes`. Reset the counter, change only the label input, run, and assert the counter is still 0 while `set_value` is true and the Python value is unchanged. Run once more with the labels stable and assert the counter is still 0 and `set_value` is false.
- Mixed `accept_new_options` for selectbox is a single value, so the pure-custom selectbox test is enough there. For multiselect, add a case with one real option and one typed string (for example `["D", "custom"]`). After the label counter changes, `set_value` stays false and `"custom"` is still the raw typed string. Use the same `Multiselect._widget_state` monkeypatch as `test_multiselect_label_change_does_not_rewrite_user_entered_values`. AppTest otherwise formats every value, which hides the bug the guard exists for. Do not assert that `"D"` survives a later browser rerun. Dropping the real option in a mixed selection is an accepted limitation.
- Extend the e2e app and test to keyed radio and keyed select slider. The current e2e covers only selectbox and multiselect.

### 6. Candidate diff

Keep the uncommitted edits in the eight `lib/` files and the two e2e files. They already implement the `labels_changed` condition, `has_one_shot_effect`, the selectbox/radio membership check, the multiselect `all(...)` guard, and select slider's list compare without that guard.

Small differences from the PR 17232 comments are fine. The working tree mentions `gh-17175` and `accept_new_options` in the comments. Keep those comments if the code still does what they say.

Do not edit `format_func` docs. After this fix, "no impact on the return value" is true for keyed widgets. Do not add a warning.

## Test strategy: unit and E2E cases that cover the repro scenario, and how the fix will be verified

### Unit tests (AppTest)

AppTest rebuilds the next run's widget state from the Python value via `format_func`. It does not resubmit the previous label the way the browser does. Unit tests therefore lock the proto the backend emits. The browser's stale-label failure is locked by the e2e second rerun.

For each of the four widgets, keyed, with `format_func` embedding a session-state counter:

1. Select a non-default value and run. Multiselect selects out of option order (`F`, then `D`) so `raw_values` must come back in selection order (`["F (3)", "D (3)"]` after the counter becomes 3), not option-index order.
2. Change the counter and run.
3. Assert the Python value is unchanged, `proto.set_value` is true, and the raw field is the new label.
   - Selectbox and radio: `proto.raw_value` is a string (`"E (3)"`).
   - Multiselect and select slider: `proto.raw_values` / `proto.raw_value` is a list.
4. Assert an `on_change` callback did not increment. Selectbox already does this. Add it for the other three.
5. Run again without changing labels. Assert `set_value` is false and the value is unchanged. This locks "no churn" when the incoming labels already match.

Select slider stays parametrized for a single value and a range (`("E", "F")` -> `["E (3)", "F (3)"]`). Add the callback assertion to that test or a sibling.

`accept_new_options` (selectbox and multiselect only):

- Keep the pure `"custom"` tests. After the counter changes, the value is still `"custom"` (or `["custom"]`) and `set_value` is false. They monkeypatch `Selectbox._widget_state` / `Multiselect._widget_state` so the wire value is the typed text, which is what the frontend sends.
- Add the mixed multiselect case from step 5.

Radio and select slider do not get `accept_new_options` tests.

Do not add a test that an unkeyed widget resets, and do not add a test that the query string updates. Those are out of scope. Existing identity tests should still pass.

If the callback assertion fails on the label-change run, stop and re-check whether `session_state_fallback` is actually required. Do not add it while the assertion passes.

Run:

```bash
cd lib && uv run pytest \
  tests/streamlit/elements/selectbox_test.py \
  tests/streamlit/elements/multiselect_test.py \
  tests/streamlit/elements/radio_test.py \
  tests/streamlit/elements/select_slider_test.py \
  -k "resends_new or user_entered or format_func_output_changes"
```

### E2E

One app, `e2e_playwright/st_select_widgets_format_func_labels.py`, with a button that bumps a label counter and a shared `format_func`. Keyed widgets:

- selectbox, `index=None`
- multiselect
- radio, `index=None`
- select slider, single value
- select slider, range, if it can be driven with the existing slider helpers

Write each Python value with `st.write` so `expect_prefixed_markdown` can read it.

`e2e_playwright/st_select_widgets_format_func_labels_test.py` follows the Phase 1 script:

1. Select values. Selectbox via `select_selectbox_option`. Multiselect via the existing option clicks, in non-index order (`F`, then `D`). Radio via `select_radio_option`. Select slider via `get_slider` and `ArrowRight`, as in `e2e_playwright/st_select_slider_test.py`.
2. Assert the markdown values are the Python options.
3. Click the bump button. Assert the UI shows the new labels and the markdown values are unchanged.
4. `rerun_app`. Assert the markdown values are still the original options, the UI still shows the new labels, and the pre-bump labels are gone. This is the step that cleared the selectbox and multiselect on develop.

The candidate e2e already does steps 1–4 for selectbox and multiselect. Extend it to radio and select slider. A range slider that is awkward to drive in Playwright can stay covered by the unit parametrize; the single-value select slider still needs the e2e second rerun, because that is what proves `has_one_shot_effect` and `fromUser: false` for that widget.

Run:

```bash
make run-e2e-test e2e_playwright/st_select_widgets_format_func_labels_test.py
```

No frontend rebuild is required for this backend-only change. If the e2e harness is stale for some other reason, follow the message printed by `run-e2e-test`.

### Manual check against the Phase 1 repro

After the unit tests and e2e pass, the issue script is already covered. A manual pass of `work-tmp/debug/issue_17175.py` is optional. The e2e second `rerun_app` is the check that replaces those screenshots.

## Whether Phase 4 QA is warranted

Yes. This changes user-visible selection state on four widgets: the label updates on a rerun the user did not aim at the widget, a later rerun must not clear the selection, and `on_change` must not fire for the label change.

QA should, in the browser:

- Repeat the repro for selectbox, multiselect, radio, and select slider: select, change labels, rerun again. Values stay put and the UI shows the new labels.
- Change a selection normally and confirm the Python value updates and `on_change` fires for that change.
- Type a new option into selectbox and multiselect with `accept_new_options=True`, then change labels, and confirm the typed text is not passed through `format_func`.

QA should treat these as known limitations, not failures:

- An unkeyed widget still loses state when the formatted labels change, because that still creates a new element id.
- A multiselect mix of a real option and typed text may drop the real option after the label change.
- `bind="query-params"` may keep the previous label in the URL.

## Key decisions and remaining limitations

Decisions already made:

- Fix keyed `st.selectbox`, `st.multiselect`, `st.radio`, and `st.select_slider`. Same bug class.
- Leave unkeyed widget identity as it is. Without a key, `options=formatted_options` is part of the element id, so a label change still creates a new widget and the previous selection does not carry over.
- Leave `accept_new_options` user-entered text untouched. The compare runs only when every serialized value is a current formatted option. Selectbox and multiselect implement that guard. Select slider has no free-text values, so it compares the serialized list directly.
- `on_change` stays quiet when only the label changes. `set_value` on the first rerun is applied with `fromUser: false`, so it does not start a run. The next rerun submits the new label and maps it to the same option. Do not add the pills `session_state_fallback` unless the callback unit tests fail.
- Leave query-param sync as it is. `WidgetStateManager.maybeSyncValueToUrl` returns immediately when `fromUser` is false (`frontend/lib/src/WidgetStateManager.ts`). The backend does not rewrite the param for this label refresh.
- Leave the `format_func` docstrings unchanged. They already say the function does not affect the return value. That remains true for keyed widgets. Do not add a warning.

Remaining limitations to record in the PR, not to fix here:

- Unkeyed widgets still reset when formatted labels change, because the element id changes.
- A mixed `accept_new_options` multiselect (real options plus typed text) skips the label refresh for the whole selection. A later rerun can drop the real options. Keeping the typed text unchanged is the chosen behavior.
- `bind="query-params"` can leave the old formatted label in the URL, because the corrective `set_value` is `fromUser: false`. A later load can seed from that stale param. This fix does not rewrite query params.
