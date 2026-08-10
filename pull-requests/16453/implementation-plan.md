# Implementation plan: issue #16388 (delete a widget key leaves the frontend stale)

Issue: https://github.com/streamlit/streamlit/issues/16388
Related: https://github.com/streamlit/streamlit/issues/5442

## 1. Summary of the bug and expected behavior

Deleting a keyed widget's entry from `st.session_state` resets the value on the Python side only. The
browser keeps the old value. On the next rerun the browser resends the old value and the backend
adopts it, so the delete is undone.

Reproduced at two layers on `develop`:

`SessionState` level (widget id `$$ID-abc123-foo`, default `"default"`):

```
run1:                'default' value_changed=False
run2 frontend=hello: 'hello'   value_changed=False
run3 after del:      'default' value_changed=False   <-- must be True
run4 noop rerun:     'hello'   value_changed=False   <-- stale value re-adopted
```

`AppTest` level (`st.text_input("Foo", value="default", key="foo")`):

```
typed:      got 'hello'
delete run: got 'default'  set_value=False  proto.value=''
noop run:   got 'hello'
```

Expected behavior: after the delete, the widget falls back to its default in both the backend and the
browser, and stays there until the user or the script changes it again.

## 2. Root cause

### 2.1 `__delitem__` removes state but records no intent

`lib/streamlit/runtime/state/session_state.py:807-826`

```python
    def __delitem__(self, key: str) -> None:
        widget_id = self._get_widget_id(key)

        if not (key in self or widget_id in self):
            raise KeyError(_missing_key_error_message(key))

        if key in self._new_session_state:
            del self._new_session_state[key]

        if key in self._old_state:
            del self._old_state[key]

        if key in self._key_id_mapper:
            self._key_id_mapper.delete(key)

        if widget_id in self._new_widget_state:
            del self._new_widget_state[widget_id]

        if widget_id in self._old_state:
            del self._old_state[widget_id]
```

The method removes every stored value and the key-to-id mapping. It records nothing that a later
`register_widget` call can act on.

### 2.2 `register_widget` therefore reports "no change"

`lib/streamlit/runtime/state/session_state.py:1345-1354` writes the default, because the id and the
user key are both gone:

```python
        if (
            widget_id not in self
            and (user_key is None or user_key not in self)
            and not url_value_seeded
        ):
            # This is the first time the widget is registered, so we save its
            # value in widget state (unless we already seeded from URL).
            deserializer = metadata.deserializer
            initial_widget_value = deepcopy(deserializer(None))
            self._new_widget_state.set_from_value(widget_id, initial_widget_value)
```

`lib/streamlit/runtime/state/session_state.py:1444-1450` then computes the flag:

```python
        widget_value_changed = (
            (user_key is not None and self.is_new_state_value(user_key))
            or restored_bound_value
            or restored_persisted_value
            or dropped_page_scoped_value
            or disabled_value_discarded
        )
```

No term covers key deletion.

### 2.3 `value_changed=False` means the element proto carries no correction

`lib/streamlit/elements/widgets/text_widgets.py:740-751`

```python
        if widget_state.value_changed:
            if widget_state.value is not None:
                text_input_proto.value = widget_state.value
            text_input_proto.set_value = True

        layout_config = create_layout_config(width=width)

        self.dg._enqueue(
            "text_input",
            text_input_proto,
            layout_config=layout_config,
            has_one_shot_effect=widget_state.value_changed,
        )
```

With the flag false, `set_value` stays false. `frontend/lib/src/hooks/useBasicWidgetState.ts` only
adopts a backend value inside the effect guarded by `if (!element.setValue) return`. The browser keeps
the old value.

### 2.4 The next rerun re-imports the stale value

`frontend/lib/src/WidgetStateManager.ts:189-193` builds the `BackMsg` payload from every stored widget
state:

```ts
  public createWidgetStatesMsg(): WidgetStates {
    const msg = new WidgetStates()
    this.widgetStates.forEach(value => msg.widgets.push(value))
    return msg
  }
```

`lib/streamlit/runtime/state/session_state.py:828-835` imports all of them with no filter:

```python
    def set_widgets_from_proto(self, widget_states: WidgetStatesProto) -> None:
        """Set the value of all widgets represented in the given WidgetStatesProto."""
        widget_states_size = widget_states.ByteSize()
        if widget_states_size > get_max_widget_state_size_bytes():
            raise WidgetStateSizeError(widget_states_size)

        for state in widget_states.widgets:
            self._new_widget_state.set_widget_from_proto(state)
```

`on_script_will_rerun` (lines 837-847) calls it on every rerun. The stale value returns,
`widget_id in self` is true, and the default is never written again.

### 2.5 Element ids stay stable across the delete

`compute_and_register_element_id` excludes the default value from the id when the caller passes `key`.
`lib/streamlit/elements/widgets/slider.py:799-806` and
`lib/streamlit/elements/widgets/text_widgets.py:627-634` both use `key_as_main_identity`. The widget
re-registers under the same id after the delete, so a stale frontend entry always matches it.

## 3. Why `st.slider` does not behave differently

The claim comes from a user comment on issue #5442 in 2022 ("Interestingly it does work as expected
for the slider"). No maintainer confirmed it. The research refutes it for the current code base:

- `st.slider` and `st.text_input` use the same registration path and the same flag. Compare
  `lib/streamlit/elements/widgets/slider.py:1113-1146` with
  `lib/streamlit/elements/widgets/text_widgets.py:740-751`. Both gate `set_value` on
  `widget_state.value_changed`.
- Both frontend components use the same hook, `useBasicWidgetState`
  (`frontend/lib/src/components/widgets/Slider/Slider.tsx:163-175` and
  `frontend/lib/src/components/widgets/TextInput/TextInput.tsx:133-146`). Neither has a
  slider-specific reset path.
- `Slider.tsx` at tag `1.13.0` (the reporter's version) used the same
  `componentDidMount` / `maybeUpdateFromProtobuf` pattern as the other widgets of that era. There was
  no slider-specific reset.
- The only slider-specific reset is `SliderSerde.deserialize`
  (`lib/streamlit/elements/widgets/slider.py:197-225`), which falls back to the default when a value
  is out of `[min_value, max_value]` or has the wrong arity. That path never triggers for a value that
  came from the slider UI.

Conclusion: `st.slider` has the same bug. Treat all widgets uniformly. Do not build any
slider-specific behavior.

## 4. Existing patterns to follow

The code already has four reasons to push a backend value to the browser. Add a fifth in the same
style.

| Reason | Code |
|---|---|
| Programmatic set | `is_new_state_value(user_key)`, line 1445 |
| Bound value restored to the URL | `restored_bound_value`, lines 1380-1405 |
| `persist_state` value restored on remount | `restored_persisted_value`, lines 1416-1432 |
| `page`-scoped value dropped on a page switch | `dropped_page_scoped_value`, lines 1300-1313 |
| Forged value discarded for a disabled widget | `disabled_value_discarded`, lines 1327-1343 |

The `disabled` case (PR #16209) is the closest precedent. It drops the frontend entry, clears
`incoming_serialized_value`, sets the flag, and suppresses the widget's callback. Reuse that shape.

Other reusable pieces:

- `_drop_widget_value(widget_id, user_key)` at lines 1233-1243 already removes a value by id and by
  user key and leaves `_new_session_state` alone.
- `PersistedWidgetTracker._pending_resets` (line 433) is the existing precedent for a one-shot,
  cross-run "reset on next registration" flag.
- `_is_stale_widget` (lines 1684-1698) is the shared staleness predicate. Use it to prune the new set.
- `has_one_shot_effect` (`lib/streamlit/delta_generator.py:582-583`,
  `proto/streamlit/proto/Element.proto:88`) stops the frontend from reusing a cached payload for a
  `set_value` message. Every widget that reads `value_changed` already passes it.

## 5. Design

Add one field to `SessionState`:

```python
    # Widget values that `del st.session_state[key]` removed, keyed by widget id.
    # On the widget's next registration, drop the value the frontend resends for
    # the same id and tell the frontend to fall back to the widget's default.
    # The recorded value tells a resent value from a fresh user change.
    # One-shot per id.
    _pending_delete_resets: dict[str, Any] = field(default_factory=dict)
```

`__delitem__` records the widget's current value under its id. `register_widget` consumes the
entry. `_remove_stale_widgets` prunes the mapping. `_call_callbacks` skips a callback for an id
whose incoming value still equals the recorded value.

The entry survives one run boundary. That is required, because the delete can happen after the
widget already registered.

**Why the mapping holds the deleted value and not only the id.** The first version of this design
used `_widget_ids_pending_delete_reset: set[str]`. QA found that a set discards the user's next
change to the widget, because the backend cannot tell a resent stale value from a fresh user
change. The recorded value makes the two cases distinguishable:

- The incoming value equals the recorded value: the frontend resent the value the app deleted.
  Apply the reset.
- The incoming value differs: the user changed the widget after the delete, so that change is
  newer than the delete. Skip the reset and honour the change.
- No incoming value exists: the delete removed it in this same run (case A below). Apply the
  reset.

**Which value `__delitem__` records.** `__delitem__` records `self._getitem(widget_id, key)`, so a
value the app set earlier in the same run wins over the older wire value in `_new_widget_state`. That
is correct, because the frontend adopts the value the app set and resends it on the next run. Reading
`_new_widget_state` first was measured and is wrong: it records the value the frontend held *before*
the app's set, so a delete after `st.session_state[key] = value` in the same run never resets.

Known gap: the app's value reaches the frontend through the widget's serializer. A set that uses
another container type, for example a tuple for `st.multiselect`, records a tuple while the frontend
stores and resends a list, so the comparison fails and the reset does not apply. That case behaves as
Streamlit did before this change, so it is a missing improvement and not a regression.

### 5.1 Deletion in a callback versus deletion in the script body

| Case | Order of events | Behavior after the fix |
|---|---|---|
| A. Delete in a callback | `set_widgets_from_proto` imports the stale value, the callback deletes it, then the script body registers the widget | The entry is consumed in the same run. `__delitem__` already removed the frontend value, so no incoming value exists and the reset always applies. `value_changed` is true, so the element proto carries `set_value=True` and the default. The browser adopts the default and stores it, so the next `BackMsg` carries the default. |
| B. Delete in the script body, after the widget rendered | The widget already returned the old value this run, then the delete runs | The reset applies on the next run, and only if the frontend resends the recorded value. At the start of that run `set_widgets_from_proto` re-imports a value. If it equals the recorded value, registration drops it, writes the default, and sets `value_changed`. If it differs, the user changed the widget, so registration keeps the new value and reports `value_changed=False`. |

Case B keeps the two sides consistent for the rest of the delete run (both show the old value) and
resets on the next rerun. Do not raise an exception for case B. `__setitem__` raises for a set after
instantiation (lines 794-803), but raising for `del` would break existing apps that clean up keys late
in the script. This asymmetry is deliberate.

A script that deletes the key on every run therefore keeps a user's value for one run and returns to
the default on the run after that. The widget is never pinned to its default.

### 5.2 Widget not rendered in the current run

Drop the flag when the widget is stale for that run. `_remove_stale_widgets` already removes the
widget's stored value in that case, and `WidgetStateManager.removeInactive`
(`frontend/lib/src/WidgetStateManager.ts:898-905`) removes it on the browser side. Both sides start
from the default when the widget reappears, so the flag is not needed.

Prune with the same predicate the surrounding code uses, so a fragment rerun does not drop a flag for
a widget outside the running fragments:

```python
        self._widget_ids_pending_delete_reset = {
            wid
            for wid in self._widget_ids_pending_delete_reset
            if not _is_stale_widget(
                self._new_widget_state.widget_metadata.get(wid),
                active_widget_ids,
                ctx.fragment_ids_this_run,
            )
        }
```

### 5.3 `bind="query-params"` needs extra work

Without extra handling, deleting a bound widget's key does not reset it:

- The resolved value equals the default and neither `_old_state` nor `_new_session_state` holds the
  key, so the bind block falls into `else: self.query_params.discard_param_no_forward_msg(user_key)`
  at line 1414. That drops the backend copy and sends no message, so the browser URL keeps
  `?foo=hello`.
- `ScriptRunContext.__init__` calls `set_initial_query_params(query_string)` and
  `populate_from_query_string(query_string)` on every same-page rerun
  (`lib/streamlit/runtime/scriptrunner_utils/script_run_context.py:310-320`). The next run therefore
  re-reads `?foo=hello` and `_handle_query_param_binding` seeds the widget from the URL, because
  `is_initial_load` is true once `_old_state` no longer holds the widget id.
- `maybeSyncValueToUrl` returns early when `source.fromUi` is false
  (`frontend/lib/src/WidgetStateManager.ts:1448-1453`), so the browser will not clear the URL by
  itself when it adopts a backend value.

So the backend must clear the parameter and must not seed from the URL during the resetting
registration:

1. Consume the flag near the top of `register_widget`, before `_handle_query_param_binding` runs.
2. Pass the consumed flag into `_handle_query_param_binding`. Keep the `bind_widget` registration,
   then return `False` without seeding.
3. Call `self.query_params.remove_param(user_key)` for a bound widget. That method sends the
   query-param `ForwardMsg` (`lib/streamlit/runtime/state/query_params.py:645-666`), so the browser
   URL loses the parameter and the following run does not re-seed.

### 5.4 Suppress a stale callback in case B

In case B the next run imports the stale value before registration, so `_widget_changed(wid)` is true
and the widget's `on_change` fires with the value the user just deleted. Add the guard to the
comprehension at lines 865-873, next to the existing `not metadata.disabled` term. The comprehension
runs before any callback, so case A is unaffected even if the deleted widget's own callback appears
later in the list.

The guard uses the same value comparison as `register_widget`, not plain membership. A change the user
makes after the delete must still fire `on_change`, because that change wins over the reset. Only a
resent deleted value suppresses the callback. This keeps the callback and the resolved value in
agreement: the callback fires exactly when the widget keeps the incoming value.

Share one predicate between the two call sites, for example
`SessionState._needs_delete_reset(widget_id)`, so the two decisions cannot drift apart.

### 5.5 Clear the captured wire value

`register_widget` captures `incoming_serialized_value` and `incoming_serialized_values` at lines
1264-1279, before the drop. Set both to `None` when the reset applies, exactly as the `disabled` path
does at line 1339. Otherwise `st.selectbox` can reconcile the deleted wire label against its options
in `resolve_value_against_options`
(`lib/streamlit/elements/widgets/selectbox.py:740-748`) and return the deleted value.

### 5.6 Bulk deletion

`SessionStateProxy` is a `MutableMapping`
(`lib/streamlit/runtime/state/session_state_proxy.py:69`). Its `clear()`, `pop()`, and `popitem()` all
route through `__delitem__`. They get the fix for free. The current bug was confirmed for
`st.session_state.clear()` with `AppTest`: `after clear: got 'default' set_value=False`.

`SessionState.clear()` (lines 654-661) is a different, internal method. `AppSession
._handle_clear_cache_request` calls it (`lib/streamlit/runtime/app_session.py:1048`). Optionally mark
every mapped widget id pending before the wipe, for symmetry:

```python
        self._widget_ids_pending_delete_reset.update(
            self._key_id_mapper.id_key_mapping.keys()
        )
```

Note that the clear-cache request does not force a rerun, so the effect appears on the next rerun.
Treat this as an optional extra, not as part of the fix.

### 5.7 Widgets that cannot be corrected

These widgets have no `set_value` (or equivalent) field, and their backends ignore `value_changed`.
For them the delete resets the backend value but the browser keeps the old value, and the value
returns on the next rerun:

- `st.file_uploader` (`FileUploader.proto`;
  `lib/streamlit/elements/widgets/file_uploader.py:589-599` ignores the result flag)
- `st.camera_input`
- `st.audio_input`
- `st.data_editor` (`Arrow` / editing state)
- `st.plotly_chart`, `st.altair_chart` / `st.vega_lite_chart`, `st.pydeck_chart` selection state
- custom components v1 (`ComponentInstance`) and v2 (`BidiComponent`)

Two widgets have a partial path:

- `st.dataframe` with `on_select` uses `selection_state` and already honours `value_changed`
  (`lib/streamlit/elements/arrow.py:1291-1305`), so it does reset.
- `st.chat_input` returns `None` when `value_changed` is true
  (`lib/streamlit/elements/widgets/chat.py:1135`) and only sets `set_value` for a plain `str`. Its
  default is `None`, so the flag is harmless.

Document the gap. Do not extend the protos in this change.

Widgets with a full `set_value` path, all covered by the fix: `text_input`, `text_area`,
`number_input`, `slider`, `select_slider`, `selectbox`, `multiselect`, `radio`, `checkbox`, `toggle`,
`color_picker`, `date_input`, `time_input`, `datetime_input`, `pills`, `segmented_control`,
`feedback`, `pagination`, `chat_input`.

## 6. Files to create or change

### Backend (one file carries the whole fix)

`lib/streamlit/runtime/state/session_state.py`

1. Add the `_widget_ids_pending_delete_reset` field to `SessionState` (near line 626, beside
   `_query_param_bound_widget_ids`).
2. `clear()` (654-661): clear the new set. Optionally mark the mapped ids first (see 5.6).
3. `__delitem__` (807-826): before `self._key_id_mapper.delete(key)`, record the widget id when the
   key maps to a widget:

   ```python
   if key in self._key_id_mapper:
       self._widget_ids_pending_delete_reset.add(widget_id)
       self._key_id_mapper.delete(key)
   ```

   Keep every other line as it is. A key with no mapping is a plain session-state key and gets no
   flag.
4. `_call_callbacks` (865-873): add `and wid not in self._widget_ids_pending_delete_reset` to the
   comprehension, with a short comment.
5. `register_widget` (1245+): after `_set_widget_metadata` and `_set_key_widget_mapping`, consume the
   flag:

   ```python
   deleted_value_reset = widget_id in self._widget_ids_pending_delete_reset
   if deleted_value_reset:
       self._widget_ids_pending_delete_reset.discard(widget_id)
       self._drop_widget_value(widget_id, user_key or widget_id)
       incoming_serialized_value = None
       incoming_serialized_values = None
       if metadata.bind == "query-params" and user_key is not None:
           self.query_params.remove_param(user_key)
   ```

   Use an explicit membership test plus `discard`, since `set.discard` returns `None`.
6. `_handle_query_param_binding` (1459-1497): accept a keyword-only `skip_url_seeding: bool = False`.
   Keep `bind_widget`, then `return False` when the flag is set. Update the single call site at line
   1290.
7. `widget_value_changed` (1444-1450): add `or deleted_value_reset`, and extend the comment block
   above it with the new reason.
8. `_remove_stale_widgets` (1206-1207): prune the new set with `_is_stale_widget` (see 5.2).

`lib/streamlit/runtime/state/safe_session_state.py`: no change. `__delitem__` already forwards under
the lock (lines 111-114).

`lib/streamlit/runtime/state/widgets.py`: no change.

### Proto

No change. `set_value` and `has_one_shot_effect` already exist.

### Frontend

No change. `useBasicWidgetState` already adopts a value when `element.setValue` is true, and
`canReuseElementPayload` in `frontend/lib/src/render-tree/AppRoot.ts:46-66` already refuses to reuse a
payload that carries `hasOneShotEffect`.

### Tests

- `lib/tests/streamlit/runtime/state/session_state_test.py` (extend)
- `lib/tests/streamlit/elements/{text_input,selectbox,slider,number_input,multiselect}_test.py`
  (extend)
- `e2e_playwright/st_session_state_widget_reset.py` (new)
- `e2e_playwright/st_session_state_widget_reset_test.py` (new)

### Documentation

`lib/streamlit/.agents/skills/developing-with-streamlit/references/session-state.md`: add a short
"Resetting a widget by deleting its key" section after "Widget-state association". State that the
widget returns to its default in the browser and in Python, that the reset applies on the next rerun
when the delete happens after the widget rendered, and list the widgets that cannot be corrected
(5.7).

## 7. Implementation order

1. Add the failing tests first: the `SessionState` unit cases and the `AppTest` cases from section 8.1
   and 8.2. Confirm they fail.
2. Add the field, the `__delitem__` recording, and the `register_widget` consumption with
   `_drop_widget_value` and the `widget_value_changed` term. The `text_input` cases now pass.
3. Add the `_remove_stale_widgets` pruning and its tests.
4. Add the `_call_callbacks` suppression and its test.
5. Add the `bind="query-params"` handling: the `skip_url_seeding` parameter and `remove_param`. Add its
   tests.
6. Handle `clear()` and confirm that `st.session_state.clear()` and `pop()` reset widgets.
7. Add the e2e app and the e2e test file.
8. Update the agent documentation.
9. Run `make python-lint`, `make python-types`, and the focused test files.

## 8. Test strategy

### 8.1 `lib/tests/streamlit/runtime/state/session_state_test.py`

Add a class `DeletedWidgetKeyResetTest(DeltaGeneratorTestCase)`. Use the existing helpers
`_create_test_widget_metadata`, `_create_persist_state_metadata`, `_create_disabled_test_metadata`,
and `MockScriptRunCtx` (line 1694). Patch
`streamlit.runtime.state.session_state.get_script_run_ctx`.

Cases:

1. `test_delete_in_callback_signals_value_changed`: register, store a user value, compact, import the
   value, delete the key, register again. Assert `result.value == "default"`,
   `result.value_changed is True`.
2. `test_delete_then_resent_frontend_value_is_dropped`: after the delete, set `_new_widget_state` to
   the stale value (the next run's import), then register. Assert `result.value == "default"`,
   `result.value_changed is True`, and `widget_id not in session_state._new_widget_state.states`
   before the default write.
3. `test_reset_is_one_shot`: after the resetting registration, import a new frontend value and
   register again. Assert the new value is accepted and `value_changed is False`. This guards against
   pinning the widget to its default for ever.
4. `test_delete_of_plain_key_sets_no_flag`: delete a key that has no widget mapping. Assert the
   pending set stays empty.
5. `test_programmatic_set_after_delete_wins`: delete, then `session_state["foo"] = "x"`, then
   register. Assert `result.value == "x"` and `value_changed is True`.
6. `test_incoming_serialized_value_cleared_on_reset`: `result.incoming_serialized_value is None` and
   `result.incoming_serialized_values is None` after a delete, for `string_value` and
   `string_array_value` metadata.
7. `test_flag_pruned_when_widget_goes_stale`: delete, run `_remove_stale_widgets(frozenset())`, assert
   the pending set is empty.
8. `test_flag_survives_when_widget_is_active`: delete, run `_remove_stale_widgets({widget_id})`,
   assert the id is still pending.
9. `test_flag_survives_fragment_run_for_widget_outside_fragment`: metadata with `fragment_id=None`,
   ctx with `fragment_ids_this_run=["frag"]`, assert the id is still pending.
10. `test_callback_suppressed_for_pending_reset`: metadata with a callback, pending flag set, stale
    value imported, run `_call_callbacks`, assert the callback did not run.
11. `test_bound_widget_delete_removes_url_param`: bind metadata plus a stored param, delete, register.
    Assert `remove_param` was called and `"foo" not in query_params._query_params`.
12. `test_bound_widget_delete_skips_url_seeding`: set `_initial_query_params` to the old value, delete,
    register. Assert `result.value == "default"` and `result.value_changed is True`.
13. `test_persist_state_widget_delete_resets`: `persist_state="session"` metadata, delete while the
    value is preserved under the user key, register. Assert the default and `value_changed is True`.
14. `test_disabled_widget_delete_resets`: both flags set at once. Assert one reset and no exception.
15. `test_clear_resets_all_keyed_widgets` (only if 5.6 is implemented).

Add a class `DeletedWidgetKeyAppTest(unittest.TestCase)` in the style of `DisabledWidgetAppTest`
(line 3981). The shape below reproduces the bug today, so it is a true regression test:

```python
def test_delete_in_callback_pushes_default_to_frontend(self) -> None:
    def script() -> None:
        import streamlit as st

        t = st.text_input("Foo", value="default", key="foo")
        st.write("got " + repr(t))

        def delete() -> None:
            del st.session_state["foo"]

        st.button("Delete", on_click=delete)
        st.button("Noop")

    at = AppTest.from_function(script).run()
    at.text_input[0].set_value("hello").run()
    assert at.markdown[0].value == "got 'hello'"

    # The frontend still holds "hello" when the Delete button is clicked.
    at.text_input[0].set_value("hello")
    at.button[0].click().run()

    assert at.markdown[0].value == "got 'default'"
    # The proto must carry the correction, or the browser keeps "hello" and
    # resends it on the next rerun (issue #16388).
    assert at.text_input[0].proto.set_value is True
    assert at.text_input[0].proto.value == "default"

    # A real frontend has adopted the default by now, so it sends the default.
    at.button[1].click().run()
    assert at.markdown[0].value == "got 'default'"
```

Add matching `AppTest` cases for a mid-script delete, for `st.session_state.clear()`, for
`st.session_state.pop("foo")`, and for `st.selectbox` (to cover the `incoming_serialized_value` path
and `resolve_value_against_options`).

Note the harness limit: `AppTest`'s widget nodes read their value from session state when the test did
not set one (`lib/streamlit/testing/v1/element_tree.py:1795-1803`), so a test must call `set_value`
again on each run to simulate a browser that still holds the old value.

### 8.2 Element-level protos

`lib/tests/streamlit/elements/text_input_test.py`, `selectbox_test.py`, `slider_test.py`,
`number_input_test.py`, `multiselect_test.py`: one case each that deletes the key in a callback and
asserts `set_value is True` with the default in the proto. `slider_test.py` is the case that refutes
the #5442 slider claim, so keep it.

### 8.3 e2e tests

New app `e2e_playwright/st_session_state_widget_reset.py`, modelled on
`e2e_playwright/widget_state_persistence.py`:

```python
import streamlit as st

KEYS = ["text", "num", "sel", "multi", "slide", "check"]

def _delete_all() -> None:
    for k in KEYS:
        st.session_state.pop(k, None)

st.text_input("Text", value="default", key="text")
st.number_input("Num", value=1, key="num")
st.selectbox("Sel", ["A", "B", "C"], key="sel")
st.multiselect("Multi", ["A", "B", "C"], key="multi")
st.slider("Slide", 0, 10, 3, key="slide")
st.checkbox("Check", value=False, key="check")

st.button("Delete in callback", key="delete_cb", on_click=_delete_all)
st.button("Noop", key="noop")

for k in KEYS:
    with st.container(key=f"{k}_value"):
        st.write(f"{k}: {st.session_state.get(k, 'UNSET')}")
```

New test file `e2e_playwright/st_session_state_widget_reset_test.py`. Use `wait_for_app_run`,
`click_button`, `get_element_by_key`, `get_text_input`, and the shared widget helpers from
`e2e_playwright/shared/app_utils.py`.

Tests:

1. `test_delete_in_callback_resets_widget_ui_and_value`: change every widget, click "Delete in
   callback", then assert the rendered widget value equals the default (`to_have_value`,
   `to_be_checked`, selected option text) **and** the session-state readout equals the default. Assert
   the widget UI, not only the readout. That is the assertion that fails today.
2. `test_reset_survives_a_plain_rerun`: after the delete, click "Noop" and assert the values stay at
   the default. This is the re-adoption regression.
3. `test_widget_is_usable_after_reset`: change one widget after the reset and assert the new value is
   accepted.
4. `test_slider_resets_like_the_other_widgets`: the explicit check against the #5442 claim.
5. Add a bound-widget case in the existing query-param e2e suite: delete the key of a
   `bind="query-params"` widget and assert the URL loses the parameter and the widget shows its
   default after a further rerun.

No snapshot tests are needed. All assertions are on values.

## 9. Key decisions and trade-offs

1. **One flag, all widgets.** No per-widget code. A single `SessionState` change gives every widget
   that honours `value_changed` the correct behavior.
2. **One-shot per widget id.** A persistent flag would pin the widget to its default for ever. A
   one-shot flag resets once and then lets the user change the widget again. Test 8.1 case 3 locks
   this in.
3. **The flag survives one run boundary.** This is required for a delete that happens after the widget
   already registered. It costs one pruning rule.
4. **A mid-script delete resets on the next rerun, and a user change beats it.** Streamlit already
   refuses a *set* after instantiation (lines 794-803). A *delete* stays permitted for compatibility,
   and the reset is deferred. Both sides stay consistent during the delete run.

   The deferred reset must not consume the user's next change to the widget. A QA run against the
   first version of this design (a plain set of ids) found two failures: one keystroke disappeared
   with no message after a script-body delete, and a script that deletes the key on every run pinned
   the widget to its default for ever. Both were regressions against `develop`. The mapping in
   section 5 fixes them: the reset applies only while the frontend still resends the recorded deleted
   value. A newer user change wins, so a value lives for one run in the delete-every-run case rather
   than never being accepted.
5. **No exception for a delete after instantiation.** Raising would be the most explicit design, but it
   would break apps that clean up keys at the end of the script.
6. **Behavior that stays the same.** Stale-widget cleanup keeps its current rules. Deleting a plain
   (non-widget) key keeps its current behavior. A first registration still reports
   `value_changed=False`, so a fresh widget renders its own default without an extra message.
   `st.session_state[key] = value` keeps its precedence over a deletion in the same run.
7. **The `disabled` precedent is reused, not duplicated.** `_drop_widget_value`, the
   `incoming_serialized_value` clearing, and the callback suppression all follow PR #16209.
8. **No proto or frontend change.** The protocol already supports the correction. Widgets without
   `set_value` stay unfixed, and the plan documents that.

## 10. Open questions and risks

1. **Bound widgets are the riskiest part.** The URL is a second source of truth and
   `_initial_query_params` refreshes on every same-page rerun. The `remove_param` plus
   `skip_url_seeding` combination must be covered by the tests in 8.1 cases 11 and 12, and by the e2e
   case in 8.3 test 5. Verify that `remove_param` does not also wipe unrelated parameters when several
   bound widgets are present.
2. **Form widgets.** `createWidgetState` writes a non-UI value into the top-level map, while
   `getWidgetState` prefers a form's pending map
   (`frontend/lib/src/WidgetStateManager.ts:913-938`). A widget inside a form with pending edits may
   keep showing the pending value after a backend push. This is a pre-existing quirk of every
   programmatic set. Confirm it and, if it matters, file a follow-up.
3. **Fragment reruns.** The pruning predicate must use `_is_stale_widget` and not plain membership in
   `active_widget_ids`, or a delete inside a fragment for a widget outside the fragment loses its flag
   and the stale value returns. Test 8.1 case 9 covers it.
4. **Spurious `on_change` in case B. RESOLVED.** The suppression in 5.4 fixes the first run after a
   mid-script delete. QA confirmed that the first version of the guard, plain membership in a set of
   ids, did suppress a legitimate callback and did discard the user's value. The guard now compares
   the incoming value with the recorded deleted value, so it suppresses only a resent deleted value.

   The remaining exposure is the comparison itself, and it is narrower than the exposure the code
   already carries. `_widget_changed` (line 1074) does the same plain `!=` on deserialized widget
   values, and it is the *first* term of the Path 1 comprehension, so it runs for every widget in
   `_new_widget_state` on every rerun, not only for widgets with a callback. Our comparison runs only
   for a widget that has a pending entry.

   A widget value that gives no bool for `==` therefore already crashes `_widget_changed` today: a
   list of numpy arrays raises `ValueError`, a `torch.Tensor` raises `RuntimeError`, and a custom
   `__eq__` can raise `TypeError`. The shared helper catches `ValueError` only and reports "equal", so
   the reset the app asked for still applies. Nothing broader is caught, because a broader catch would
   claim more robustness than the surrounding code has.
5. **Widgets without `set_value`.** `st.file_uploader`, `st.camera_input`, `st.audio_input`,
   `st.data_editor`, and chart selection state stay half-reset. Decide whether to file follow-up
   issues per widget.
6. **`AppTest` fidelity.** `AppTest`'s simulated browser reads the value from session state, so it
   cannot show the divergence without an explicit `set_value` on each run. Consider a follow-up that
   makes `AppTest` widget nodes hold their own value across runs, which would make this class of bug
   visible by default.
7. **`SessionState.clear()` and the clear-cache request.** That path does not force a rerun, so the
   reset appears later. Confirm the desired behavior before including 5.6.
