# PR 4 implementation plan: writes (values, triggers, forms, fragments, dialogs)

Branch `feature/agent-api-writes`, stacked on `feature/agent-sessions-interact` (PR 3,
#17582). Spec: `specs/2026-08-28-agent-app-interface/product-spec.md`, "Actions in v1"
(L768-945), the outcomes table in "When a run fails" (L755-767), and L362-364 (no writes on a
creating call). Prototype reference: `work-tmp/proto/runtime_agent_widget_patch.py` and the
write wiring in `work-tmp/proto/runtime_agent_interaction.py` L620-700.

## 1. Scope

The request side only: the descriptions are in PR 1 and `ElementState` in PR 2. After this PR an
agent can operate an app: filters, buttons, forms, chat, and dialogs across turns, with a widget
inside a fragment rerunning only that fragment. Nothing changes for browser sessions.

## 2. Requirements

**Request fields.** `widget_state` is an object of element key to JSON value. Unmentioned widgets
keep their values. `trigger` is at most one `{"key", "value"?}`. Both are refused with
`invalid_request` on a creating call (before a session exists), and when combined with `page` or
`query_params`. `context` may accompany writes: it is not navigation (spec L758 lists only
navigation and creating calls). `trigger: {}` and a non-string `key` are `invalid_request`, never a
silent plain rerun.

**Addressing** (L770-803). `key` is the authored key or the generated element ID, resolved the
way `st.session_state` resolves it. Validation is against the **last snapshot's `ElementState`**,
not live widget metadata, which outlives the widget. The code names the real problem:
`unknown_key` (never in this session), `not_on_page` (in this session but not in the latest
snapshot; a generated key adds "find it again by `label`"), `unsupported_element` (a `support`
reason, checked *before* disabled, or display-only), and `disabled_widget`. Then `not_a_value`
(a trigger sent in `widget_state`) and `not_a_trigger`.

**Three value checks** (L861-887), each `invalid_value`:

1. *JSON type* from `value_schema`. A number is not text unless it names an option (`str(n)` is a
   label). Text is not a number, so `st.feedback` takes `1`, not `"1"`. `1.0` counts as `1`.
   `true` is not a number or text. Dates and times are ISO text, sliders included (never raw
   microseconds). `st.datetime_input`, `st.time_input`, and sliders read any ISO 8601 form, a date
   alone meaning midnight. An offset the widget's values lack is refused, and for a tz-aware
   slider, an offset other than its zone's is refused. A list longer than `maxItems` is refused.
   A single-value schema reads a one-item list as that value and refuses any other list.
2. *Options*: membership in the advertised options (the error lists up to 20 legal values,
   then "and N more"), at most `max_selections` items, and new text accepted where
   `accept_new_options`. A label several options share is always refused (L1044), and a number
   naming an option stays legal on an accept-new widget.
3. *Readable*: the widget's own deserializer must accept the encoded value.

Not checked, by design: bounds, whole numbers on `number_input`/slider (truncated), `max_chars`,
malformed date/color text (reset), a reversed or short slider range, `required`, `validate`.

**`null`** (L847-853). `null` resets to the default, except on a `clearable` element, where it
clears. A list-valued widget is cleared with `[]`.

**Triggers.** `trigger_value` takes no payload. `st.chat_input` needs a string `value`, and `""`
counts as fired. `st.menu_button` needs one of its options. Every encoder path either returns a
`WidgetState` or raises `AgentRequestError`, so probing a trigger can never 500.

**Forms** (L893). A form's fields plus exactly one of its submit triggers. Fields without a
submit are `missing_form_submit`. Two forms, or a form field mixed with an unrelated control
(another widget or trigger), is `cross_form_batch`. `clear_on_submit` is not applied.

**Scoping** (L896-925). If every key shares one fragment, the rerun is scoped to that fragment,
as in the browser. A batch spanning regions is a full rerun. An open dialog's widgets mixed with
anything outside them is `cross_dialog_batch`, refused before anything runs. The dialog node
carries its opener's fragment and its body carries the dialog's. The overlay can be fired only
when `on_dismiss` registered a widget for it. If the runtime no longer holds the fragment, the
rerun falls back to a full rerun (stack plan).

**Bound widgets** (L619-631, L930-933). Setting a `bind="query-params"` widget drops its
parameter from the query string sent with that rerun.

**Retries.** `widget_state` and `trigger` join the action fields, so "the same request again"
collects a timed-out run instead of firing a click twice.

## 3. Verified facts, and where the current code differs from the prototype

| # | Fact (verified on this branch) | Consequence for the port |
| - | ------------------------------ | ------------------------ |
| 1 | `snapshot.ElementState` exists (PR 2) with no `options_open`. For `accept_new_options`, `options` is `None`. `choices` wins when published: `st.feedback` publishes **ints** `[0..n-1]` (the prototype used strings), and `st.tabs` publishes labels. `max_items` folds in `props.max_selections`. `clearable` comes from the description. Closed-dialog contents and every element after a compile error are `actionable=False`. | (a) With `options=None` the validator can neither tell "a number naming an option" nor detect a shared label on accept-new widgets (learnings 7k: "the snapshot keeps the list there as names rather than as a limit"). **Restore it:** `options` = advertised list always, plus `accepts_new_options: bool`. (b) Compare options as text (`str(option)`), so int `choices` work. (c) Drop the registry's `formatted_options` and `max_array_length`: the snapshot already has both, the registry has no list for accept-new selectboxes anyway, and the spec says validate against the snapshot. |
| 1b | Descriptions now set `clearable` for `selectbox(index=None)`, `number_input`/`date_input`/`time_input`/`datetime_input` with no value, `feedback`, and single, non-required `pills`/`segmented_control`. The prototype hard-coded only the last three. `SelectboxSerde.deserialize("")` returns `""`, not `None`, and so does `RadioSerde`. | Porting `_encode`'s "`null` + clearable + string wire → `""`" literally would make `st.selectbox(index=None)` return `""`. Generalize: see §4.3 `_encode`. |
| 2 | `_settle` stores only `session.pages`. `_EncodedSnapshot.snapshot.element_states` is dropped. | Add `AgentSession.element_states` and set it in `_settle`, before `_verify_page_exists`. |
| 3 | `interaction_test.py` L315-328 lists `widget_state`/`trigger` as unknown fields. `agent_api_interact_test.py` L171-180 asserts that refusal. | Both change (§7). |
| 4 | `SessionState.get_widget_metadata` is public (PR 2). The key-to-ID map is only `_key_id_mapper`. `FragmentStorage.contains` takes the storage lock, and its docstring says it may be called off the script thread. PR 3 deferred "fragment held" to PR 4 (PR 3 plan §4.2). `WidgetMetadata` and the key map are **not** pruned for stale widgets (`WStates.remove_stale_widgets` prunes only `states`). | New hooks: `SessionState.get_widget_id_from_key(user_key)` and `AppSession.has_fragment(fragment_id)`. Because metadata and the key map outlive the widget, `not_on_page` and `unknown_key` can be told apart as in the prototype. |
| 5 | `_validate_request_shape` runs in `asyncio.to_thread` before `registry.create`. | Put the creating-call and navigation+writes refusals there, so they come before allocation, like the prototype's pre-`create` check. |
| 6 | `_ACTION_FIELDS = ("page", "query_params", "context")`, and `_REQUEST_FIELDS` is derived from it. | Add `widget_state` and `trigger`. |
| 7 | No serde runs `format_func` in `deserialize`. They are dict/list lookups, and the multi button group compares author objects with `in`. Validation calls serializers only for temporal sliders (`SliderSerde`) and `time_input`/`datetime_input` (strftime). No serde reads the script context; only the widget functions do. | Validation is cheap but runs widget code and, through `__eq__`, author code, and its cost is O(options) per addressed widget. Run it in a worker with the detached ctx (§6.1). |
| 8 | `tree.Node.fragment_id` is `Delta.fragment_id` per node. The dialog block is recorded *after* its body, so its own dismiss trigger has `in_dialog=False` and the opener's fragment (`snapshot_test.py` L431-486). `AppSession.request_rerun` returns early, with no runner, for a fragment it no longer holds. Under PR 3's settle signal that is an immediate stale **200**, not the prototype's hang. | Keep the full-rerun fallback: without it, the write is silently dropped. Dismiss plus a body field yields two fragments with `touches_dialog`, so it is `cross_dialog_batch`, which is correct. |
| 9 | `errors_test._EXPECTED_STATUSES` must equal the `AgentErrorCode` literal. `starlette_agent_routes_test` parametrizes over `ERROR_CATALOG`, so new codes get route coverage for free. | Add 10 codes (§4.5). |
| 10 | `QueryParams.get_binding_for_widget` exists (PR 3 uses it). PR 3 inlines `urlencode` in `_query_string_for_page_change`. | Port `_filtered_query_string` and `_query_string_after_edits`, and reuse the helper for the page-change rule. |
| 11 | `st.rerun(scope="fragment")` during a full run is an error (PR 3 QA D4b). `st.rerun("<fragment key>")` from a callback reruns only that fragment, even from a full-run interaction. | The "callback reruns a fragment" test uses both: `scope="fragment"` from a widget in the fragment, and `st.rerun("panel")` from a button outside it. |
| 12 | Trigger payloads are reset in `on_script_finished`, before the post-settle build (PR 3 risk 6). | Snapshots never report a fired `chat_input`/`menu_button` value. Tests assert the app's output, not the trigger's `value`. |
| 13 | `number_input` is always `double_value`, even for ints. `pagination` is `int_value` (int64). | Large ints: beyond 2^53 they round to a double, then are reset by the widget's ±(2^53-1) bounds; pagination over int64 raises `ValueError`, which becomes `invalid_value`. Pin both with codec fixtures. |
| 14 | The prototype's `work-tmp/verify_{schema,fragments,dialog_status}.py` are not committed (`work-tmp` is gitignored). Local copies are in `~/conductor/workspaces/streamlit/agent-api-prototype/work-tmp/`. | Their checks are ported into integration tests (§7.3). |

## 4. Design

### 4.1 Public hooks

```python
# lib/streamlit/runtime/state/session_state.py
def get_widget_id_from_key(self, user_key: str) -> str | None:
    """The element ID the widget with ``user_key`` last registered under, if any."""
    return self._key_id_mapper.get_id_from_key(user_key)

# lib/streamlit/runtime/app_session.py
def has_fragment(self, fragment_id: str) -> bool:
    """Whether this session still holds ``fragment_id``, so a rerun of it would run.
    Threading: SAFE (the fragment storage locks)."""
    return self._fragment_storage.contains(fragment_id)
```

`request_rerun` can use `has_fragment` itself (its L671 check), which keeps the two in sync.

### 4.2 `ElementState` (snapshot.py, small)

- `options`: the advertised list (`choices`, else `props.options` when it is a list), **whether
  or not** the widget accepts new options. Update the comment.
- New `accepts_new_options: bool = False`, from `props.accept_new_options is True`.
- Update `snapshot_test.test_element_state_records_limits_a_request_is_checked_against`:
  `open_city.options == ["Paris"]` and `open_city.accepts_new_options is True`.

### 4.3 `runtime/agent/widget_patch.py`: function-by-function port

Module docstring as in the prototype, minus "the registry records each widget's options": only
the codec (`value_type`, serializer, deserializer) comes from the registry, and every acceptance
decision comes from `ElementState`.

| Prototype | Port | What changes and why |
| --------- | ---- | -------------------- |
| `_TRIGGER_VALUE_TYPES`, `_UNSETTABLE_VALUE_TYPES`, `_LISTED_OPTIONS`, `_ISO_TEXT_INPUTS`, `_EXPECTED` | Same | `_EXPECTED["string_array_value"]` becomes "a list of strings" (bare values are refused for array schemas, see `build_widget_states`). |
| `resolve_element_id(session_state, key, element_states)` | Same signature | `is_element_id(key)` instead of `startswith`. Use `session_state.get_widget_id_from_key(key)`. Refinement: if the mapped ID is not in `element_states` but `key` itself is (a keyed container, form, or display element now uses a key a stale widget once had), return `key`. Otherwise mapped ID, else `key` if in `element_states`, else `unknown_key`. |
| `_metadata(...)` | `_addressable(...) -> tuple[ElementState, WidgetMetadata]` | Use `session_state.get_widget_metadata`. Order: no state and no metadata → `unknown_key`; metadata but no state → `not_on_page` (generated-key hint kept); `support` → `unsupported_element`; `disabled` → `disabled_widget`. **New:** not actionable *with* metadata (inside a closed dialog, or the page failed to compile) → `not_on_page`, "is in the latest snapshot but cannot be used now: it is in a closed dialog, or the script failed to compile". Not actionable without metadata → `unsupported_element` (display-only). Returning the state saves a second lookup. |
| `build_widget_states(...)` | Same signature and returns `WidgetStates` | The order is kept: addressable → `not_a_value` → unsettable → one-item unwrap → JSON type → `max_items` → options → temporal/ISO → encode → readable → form bookkeeping. Changes: (a) refuse a non-list for `schema_type == "array"` (the spec's JSON-type check; the prototype wrapped it); (b) refuse `bool` for integer/number schemas up front; (c) `max_items` only from `ElementState` (already includes `max_selections`), with one message naming both; (d) call `_validate_options(..., options=state.options, accepts_new=state.accepts_new_options)`; (e) `option_labels=frozenset(str(o) for o in state.options or ())`; (f) pass `metadata` to `_encode` for the `null` rule. The trigger path is unchanged apart from options from `ElementState`. The `trigger.key` type check moves to the shape check (§4.4), and a defensive check stays here. |
| `_form_of` | Same | None. |
| `resolve_fragment(...)` | Same | None. It re-resolves keys, which is cheap. Called in the same worker call, after `build_widget_states`, so form errors win over `cross_dialog_batch` as before. |
| `_parse_iso` | Same | None. |
| `_validate_options(key, metadata, value, *, advertised, accepts_new, as_numbers)` | `_validate_options(key, value, *, options, accepts_new, as_numbers)` | No metadata, and no `max_array_length` (now in `max_items`). Count with `Counter(str(o) for o in options)` and look up `str(candidate)`. This works for int `choices` and string labels alike; `bool` was already refused. Errors list `str(o)` for numbers and `repr(o)` otherwise. |
| `_check_readable` | Same | None. |
| `_temporal_to_wire`, `_slider_default`, `_is_temporal`, `_check_slider_offsets` | Same | None. `SliderSerde` still takes `date`/`time`/`datetime` and returns micros. |
| `_iso_text_to_wire(key, metadata, command, value)` | Same | `command` is `ElementState.command` (`"datetime_input"`, `"time_input"`). Both serializers still write the one layout their deserializers read. |
| `_encode(..., option_labels, clearable)` | Gains `default_is_empty: bool` | The `null` rule: no clear, or a clearable element whose default is already empty (`metadata.deserializer(None)` is `None`, `()`, or `[]`, inside `try`) → a `WidgetState` with no value. A clearable element with a non-empty default → the empty form a browser sends: `[]` for an array wire, `""` for `string_value`. Only `feedback`, `pills`, and `segmented_control` with a default reach the second branch today. For the datetime case where session state holds `None`, the serde's default is already `None`, so the probe sends no value. |
| `_encode_trigger` | Same | Options for `st.menu_button` from `ElementState.options`. |
| `_as_bool`, `_as_number`, `_as_integer`, `_as_string` | Same | None. `OverflowError` (an int too big for a double) and protobuf's int64 `ValueError` both map to `invalid_value`. |

Errors never quote a value they cannot vouch for (passwords). Only option checks quote the
candidate, and options are never secret.

### 4.4 `interaction.py` wiring

- `_ACTION_FIELDS = ("widget_state", "trigger", "page", "query_params", "context")`.
- `AgentSession.element_states: dict[str, ElementState] = field(default_factory=dict)`. Set it in
  `_settle` next to `pages`.
- `_validate_request_shape`, after the unknown-field check, in this order:
  - `widget_state` must be an object.
  - `trigger` must be an object whose keys are a subset of `{key, value}`, with a string `key`;
    reuse the prototype's three messages.
  - If `session_id is None` and either field is not `None`: `invalid_request`, "cannot be sent
    on a creating call".
  - `page`/`query_params` together with either field: `invalid_request`, "Navigation ... cannot
    be combined with widget changes".
  - Then the existing checks. The return value is unchanged.
- `_run_interaction`: navigation and writes are exclusive by now. After the page and
  `query_params` block, and **before** any session mutation (`context_info`, `timed_out`,
  `request_context`, `begin_interaction`):

  ```python
  if widget_state is not None or trigger is not None:
      widget_states, fragment_id = await _validate_writes(app_session, session, widget_state, trigger)
      rerun.widget_states.CopyFrom(widget_states)
      rerun.query_string = _query_string_after_edits(
          app_session.session_state.query_params, widget_states, rerun.query_string)
      # A rerun of a fragment the runtime dropped would be ignored; a full rerun applies it.
      rerun.fragment_id = fragment_id if fragment_id and app_session.has_fragment(fragment_id) else ""
  ```

- `_validate_writes`: `asyncio.ensure_future(asyncio.to_thread(_validate_in_worker, ctx, ...))`.
  `ctx` comes from `app_session.create_detached_script_run_ctx(query_string=session.query_string,
  context_info=session.context_info)`. Await it with `asyncio.shield`. On `CancelledError`,
  `await _wait_ignoring_cancellation(fut)` and re-raise, so the session stays claimed until the
  worker stops reading state. Nothing ran, so `timed_out` stays `None`, and a retry is a fresh
  interaction.
- Factor the thread-context setup out of `_build_in_worker` into a `contextlib.contextmanager`
  `_script_ctx(ctx)` (set the attribute, `ThreadState.initialize`, clear it), used by both
  workers.
- Port `_filtered_query_string` and `_query_string_after_edits`. Rewrite
  `_query_string_for_page_change` on top of the helper, with no behavior change.
- Update the module and `interact` docstrings, and `runtime/agent/__init__.py`, to name
  `widget_patch`.

### 4.5 `errors.py`

Add these codes to `AgentErrorCode` and `ERROR_CATALOG`, with the prototype's meanings (§3 of
`runtime_agent_protocol.py` L60-147):

- `invalid_value` 400, `not_a_value` 400, `not_a_trigger` 400, `missing_form_submit` 400,
  `cross_dialog_batch` 400, `cross_form_batch` 400, `unsupported_element` 400.
- `unknown_key` 404.
- `not_on_page` 409 and `disabled_widget` 409.

Two meanings change:

- `not_on_page` gains "or it is in a closed dialog".
- `invalid_request` becomes "...an unknown field, a field of the wrong type or format, text that
  is not valid Unicode, `widget_state` or `trigger` on a creating call, or navigation combined
  with widget changes."

The header comment ("Most are refusals before any app code runs") stays true.

## 5. Files

| File | Change |
| ---- | ------ |
| `lib/streamlit/runtime/agent/widget_patch.py` | **New**, about 800 lines, ported per §4.3. |
| `lib/streamlit/runtime/agent/interaction.py` | Request fields, shape rules, `element_states` persistence, worker validation, query string after edits, fragment scoping with the fallback. |
| `lib/streamlit/runtime/agent/snapshot.py` | `ElementState.options` semantics and `accepts_new_options`. |
| `lib/streamlit/runtime/agent/errors.py` | 10 codes, and the `invalid_request`/`not_on_page` meanings. |
| `lib/streamlit/runtime/agent/__init__.py` | Docstring names `widget_patch`. |
| `lib/streamlit/runtime/state/session_state.py` | `get_widget_id_from_key`. |
| `lib/streamlit/runtime/app_session.py` | `has_fragment`, used in `request_rerun` too. |
| Tests | §7. |
| Docs | §8. |

## 6. Decisions and trade-offs

### 6.1 Validation runs in a worker thread with the detached context

**Recommended.** Validation runs after the session is claimed and settled, so no run can start
and the lock-free read is as safe as the snapshot build. The reasons for the worker anyway:

1. **Ground rule.** "Nothing heavy on the event loop": per addressed widget, the work is O(options)
   (the `Counter`, plus `MultiSelectSerde.deserialize`'s `list.index` per item), and an app can
   carry an option list of tens of thousands.
2. **App code.** Deserializers are widget code and can reach author `__eq__` (the multi button
   group). #16203 will move each widget's validators into it, and the spec says the agent path
   should call them, so this code grows. PR 3 moved the build off the loop for exactly that reason.
3. **Context.** The detached ctx gives any `st.session_state` or `st.context` read the session's
   context, as in the build.

Cost: one thread hop per write (tens of microseconds) and a cancellation path that reuses PR 3's
`_wait_ignoring_cancellation`. The alternative, running on the loop as the prototype did, is
simpler and fine for typical apps. It is the fallback if review prefers fewer moving parts.

### 6.2 Other decisions

- **Snapshot only for options.** The registry's `formatted_options` and `max_array_length` are
  dropped (§3, row 1). The registry supplies only the codec.
- **Bare value for an array schema → `invalid_value`.** This follows the spec's JSON-type check
  and deliberately diverges from the prototype, which wrapped it. Reported values for arrays are
  always lists, so round trips are unaffected. Single-value schemas on array wires (single
  `pills`, a single slider) still wrap.
- **`not_on_page` for closed-dialog and compile-error widgets.** The spec is silent. This answers
  "re-read the snapshot" rather than "this API cannot drive it". It is a small spec tweak (§8).
- **`null` probes `deserializer(None)`.** This relies on the serde contract that `None` means
  "default". A per-clearable-widget test pins it.
- **Stale `element_states` after discarding an uncollected timed-out result.** We validate against
  the last snapshot the client received, the same staleness PR 3 accepted for `session.pages`.
  Noted in divergences; no extra build.
- **One element addressed twice**, by authored key and by `$$ID`: the last write wins, as the
  prototype did. Optional hardening: `invalid_request`. Not planned.
- **Keep the prototype's public API** (`resolve_element_id`, `build_widget_states`,
  `resolve_fragment`) for traceability. Both are called from one worker function.

## 7. Implementation order (commits)

1. **Agent write hooks on SessionState and AppSession**: `get_widget_id_from_key` and
   `has_fragment`, with tests in `session_state_test.py` and `app_session_test.py`.
2. **Agent API write error codes**: `errors.py` and `errors_test.py` (`_EXPECTED_STATUSES`
   gains the 10 codes).
3. **Keep advertised options on accept-new widgets**: `ElementState` change and its snapshot test.
4. **Validate and encode agent widget writes**: `widget_patch.py`, `widget_patch_test.py`, and a
   shared widget gallery in `snapshot_test_case.py`.
5. **Accept `widget_state` and `trigger` in interact**: `interaction.py`, `interaction_test.py`,
   and `interaction_integration_test.py`.
6. **Write refusals end to end**: `starlette_agent_routes_test.py`.
7. **E2E for the spec's four flows**: a new app and test, plus the updated
   `agent_api_interact_test.py`.
8. **Docs**: §8.

### 7.1 Unit: `lib/tests/streamlit/runtime/agent/widget_patch_test.py` (new)

`class WidgetPatchTest(SnapshotCase)`. Each test renders widgets, calls `_build()` for
`element_states`, then calls `widget_patch` with `self._session_state()`. Move the widget list
of `widget_values_test.test_widget_values_match_their_value_schema` into a
`render_value_widgets()` helper in `snapshot_test_case.py`, extended with:

- `st.popover(on_change="rerun")`, and date, time, and tz-aware datetime sliders;
- accept-new selectbox and multiselect, and `format_func` option widgets;
- `feedback` with a default, `pills` single with a default;
- `number_input(value=None)`, `radio(index=None)`, `toggle`, `text_area`, `color_picker`,
  `pagination`.

Tests:

- `test_every_reported_value_is_accepted_and_reads_back_unchanged`: every node in `actions` with
  `kind == "value"` and a `value`, sent alone and then as one batch. The encoded state must pass
  through `metadata.deserializer` to the stored value. Password inputs are skipped, since they
  report no value.
- `test_keys_resolve_like_session_state`: an authored key, a `$$ID` key, a keyed display element,
  and a form and a widget sharing a key (the widget wins).
- `test_each_refusal_names_what_the_snapshot_recorded`:
  - `unknown_key`: a typo;
  - `not_on_page`: a branch collapsed via `clear_queue` and a re-render, plus the
    regenerated-key hint;
  - `unsupported_element`: a `support` reason, checked before `disabled`, and a display-only
    element;
  - `disabled_widget`;
  - `not_on_page`: inside a closed dialog, and after a compile error.
- `test_values_and_triggers_are_not_interchangeable`: `not_a_value` and `not_a_trigger`.
- `test_json_type_check`:
  - number vs text, including a number naming an option;
  - `st.feedback` `1` vs `"1"`, and `1.0` → `1`;
  - `true` refused for a number and for text;
  - a bare value for an array schema refused;
  - a one-item list for a single schema accepted, a longer list refused.
- `test_options_and_limits`:
  - not an option, with the listing capped at 20 plus "and N more";
  - over `max_selections`, and over the date range's `maxItems`;
  - accept-new takes new text and a number naming an option, but refuses a shared label;
  - tab labels, and `select_slider`.
- `test_a_value_the_widget_cannot_read_is_refused`: a `WidgetMetadata` with a raising
  deserializer, patched into the registry.
- `test_null_resets_or_clears`:
  - non-clearable → default;
  - clearable with a default (`feedback`, single `pills`/`segmented_control`) → cleared;
  - clearable with an empty default (`selectbox(index=None)`, so **not** `""`, plus
    number/date/time/datetime inputs) → null;
  - a multiselect cleared with `[]`;
  - `null` inside a list refused.
- `test_iso_temporal_values`:
  - `datetime_input` takes seconds, a fraction, a space separator, or a bare date → its layout;
  - `time_input` takes `HH:MM:SS` and keeps the step's format;
  - an offset is refused on both;
  - sliders: ISO only (numbers refused), a bare date is midnight in the slider's zone, the
    zone's own offset accepted, a foreign offset refused, and a naive slider with an offset
    refused.
- `test_codec_fixtures`:
  - dates and date ranges: `[]`, `[start]`, `[start, end]`, and three items (refused);
  - decimal option labels: `"0.10"` accepted, `0.1` refused;
  - large ints: `2**53 - 1` round-trips on `number_input`, `2**63` is pinned as reset to the
    default, pagination over int64 → `invalid_value`, and an int option named by a number;
  - NaN and ±inf → `invalid_value`;
  - object-valued options (dataclass plus `format_func`);
  - options that share a label → `invalid_value`.
- `test_format_func_round_trip`: `[1, 12]` labeled with month names. `"December"` → `12`; `12` →
  `invalid_value`.
- `test_trigger_payloads`:
  - a button with a `value` → `invalid_value`;
  - `chat_input` without text, or with non-text → `invalid_value`, while `""` is accepted;
  - `menu_button` with an unknown option, an object, or no payload → `invalid_value`;
  - a dialog overlay key exists only with `on_dismiss`.
- `test_form_rules`:
  - accepted: submit alone, and fields plus a submit;
  - `missing_form_submit`: fields without a submit;
  - `cross_form_batch`: two forms, a field plus an outside widget, a field plus an outside
    trigger, and form A's submit with form B's field.
- `test_resolve_fragment`:
  - keys in one fragment → that fragment;
  - main plus a fragment, or two fragments → `""`;
  - only dialog keys → the dialog's fragment;
  - dialog plus outside, or dismiss plus a body field → `cross_dialog_batch`.
- `test_errors_do_not_quote_a_password`: a number sent to a password `text_input`.

### 7.2 Unit: `interaction_test.py` (update)

- `test_validate_refuses_unknown_fields`: drop the `widget_state` and `trigger` cases.
- New `test_validate_refuses_writes_on_a_creating_call`: `widget_state`, `trigger`, `trigger: {}`,
  and `widget_state: {}`.
- New `test_validate_refuses_navigation_with_widget_changes`: page plus `widget_state`, and
  `query_params` plus `trigger`. Also asserts that `context` plus `widget_state` is accepted.
- `test_validate_refuses_wrong_types` gains `widget_state: []`, `trigger: "x"`, `{"key": 1}`, and
  `{"key": "k", "extra": 1}`.
- `test_validate_refuses_text_that_is_not_unicode` gains a surrogate in a `widget_state` key and
  in a `trigger.value`.
- `test_validate_accepts_a_full_request` covers a write request.
- `test_only_a_retry_of_the_timed_out_interaction_collects`: the same click collects, and a
  different value does not.
- New `test_query_string_after_edits_drops_only_the_set_bound_parameters`.

### 7.3 Integration: `interaction_integration_test.py` (real Runtime, `_App`, `run_gate`)

These port `verify_fragments`, `verify_schema`, and `verify_dialog_status`.

- `test_a_write_runs_callbacks_once_and_reports_the_new_value`: a trigger fires once, and a
  `{session_id}` rerun does not fire it again.
- `test_sending_every_reported_value_back_changes_nothing`: every widget has an `on_change`
  counter. Echoing all values in one request leaves the counters at 0 and the values identical.
- `test_a_refused_write_runs_nothing`: `invalid_value` and `not_on_page` leave the run count
  unchanged.
- `test_a_widget_that_appears_only_after_another_changes`: a batch naming the hidden key is
  `unknown_key`. The second request works.
- `test_a_widget_in_a_fragment_reruns_only_that_fragment`:
  - the body counter is unchanged and the fragment's `fragment` id is kept;
  - an outside write is a full rerun;
  - a shrinking fragment drops rows but keeps the rest of the page;
  - a two-fragment batch and a fragment-plus-outside batch are full reruns, and every value lands.
- `test_a_callback_that_reruns_a_fragment_keeps_the_rest_of_the_page`:
  `st.rerun(scope="fragment")` from a widget in the fragment, and `st.rerun("panel")` from an
  outside button.
- `test_a_fragment_the_runtime_dropped_falls_back_to_a_full_rerun`: patch `has_fragment` to
  return `False`; the value lands and the body reruns.
- `test_a_dialog_stays_open_through_its_steps_and_closes_when_dismissed`:
  - an in-dialog batch keeps it open;
  - save without `st.rerun` keeps it open;
  - `st.rerun()` closes it;
  - the `on_dismiss="rerun"` overlay key closes it;
  - with `"ignore"`, `{session_id}` closes it;
  - a key afterwards → `not_on_page` or `unknown_key`.
- `test_cross_dialog_batch_is_refused_before_anything_runs`: the dialog is still open and nothing
  is saved.
- `test_a_form_with_two_submit_buttons`:
  - `missing_form_submit` refused;
  - each submit logs its button;
  - an omitted field keeps its submitted value (`clear_on_submit` is not applied).
- `test_setting_a_bound_widget_drops_its_parameter`: the next rerun keeps the new value.
- `test_a_timed_out_click_is_collected_not_fired_twice`: the same request again collects, and the
  callback count stays 1.
- `test_chat_input_payload_reaches_the_app`: the transcript grows over two turns.
- `test_a_client_leaving_during_validation_keeps_the_session_claimed`: `build_widget_states`
  blocks on an event; cancel; `busy` stays set until the worker returns.

### 7.4 Route: `starlette_agent_routes_test.py`

New `test_write_refusals_end_to_end` on `_served_app`, with a script holding a disabled widget, a
widget behind a checkbox, and a selectbox:

- 400 `invalid_value`;
- 404 `unknown_key`;
- 409 `not_on_page`;
- 409 `disabled_widget`;
- 400 `invalid_request` for `widget_state` on a creating call, and no session is created
  (no `session_id`).

### 7.5 E2E (only via `make run-e2e-test`)

**Recommendation: a new module, `e2e_playwright/agent_api_flows.py` plus
`agent_api_flows_test.py`.** Do not extend `agent_api_interact.py`, for three reasons:

1. That app's sidebar run counter, bound `region`, and 8 s `slow` page would perturb
   conformance logs.
2. Its externally marked tests run against a hosted deployment of that script.
3. Conformance needs the browser `app` fixture, which that module does not use.

The cost is one more server boot. `app_server_extra_args` = `["--server.enableAgentApi=true"]`.

The app is `st.navigation` with four pages. Each callback appends to `st.session_state.log`, and
each page prints `log=<json>` and a `values=`/`output` line, plus `page_runs=` and
`fragment_runs=` counters:

- `dashboard`: bound `region` selectbox, `metrics` multiselect, and `year` slider with
  `on_change`, a filtered `rows=` line, and an `@st.fragment` holding a `detail` radio.
- `profile`: `st.form` with `name` and `age`, and two submit buttons, `save` and `draft`, each
  with `on_click`.
- `chat`: `st.chat_input(key="prompt")` and an echoed transcript.
- `rename`: `@st.dialog(on_dismiss=callback)` with a step-1 `new_name` field and `next`
  (`st.rerun(scope="fragment")`), a step-2 `confirm` (`st.rerun()`), and an `archive` checkbox
  outside the dialog.

Tests: each drives the browser (`app.goto(build_app_url(...))`, fill/click,
`wait_for_app_run`), then the same gestures through the API one request per gesture, and asserts
the `log`, `values`, and output lines are equal. Counter *deltas* are compared, not absolutes.

1. `test_dashboard_and_form_flows_match_a_browser_session`:
   - callback order and values for the filters;
   - the fragment radio leaves `page_runs` unchanged in both sessions;
   - one batched API request matches the browser's final values;
   - setting `region` drops it from `query_params`, API side only (the browser rewrites its URL,
     a documented divergence);
   - the form: `draft`, then `save`;
   - one negative: `missing_form_submit`.
2. `test_chat_and_dialog_flows_match_a_browser_session`:
   - two chat turns;
   - dialog open → `next` → `confirm`, and open → dismiss (the browser presses Escape);
   - one negative: `cross_dialog_batch` (`new_name` plus `archive`), after which an in-dialog
     write still succeeds, which shows the refused request ran nothing.

Also update `agent_api_interact_test.py::test_create_rerun_navigate_and_refuse_unknown_page`
L171-180: send `{"session_id", "page": "report", "widget_state": {"region": "APAC"}}` → 400
`invalid_request` (navigation with widget changes). The comment changes, and the "runs
unchanged" check stays.

## 8. Docs

- `lib/streamlit/AGENTS.md`, "Agent API element descriptions", Widgets bullet: one sentence
  saying requests are checked against the description, so a wrong one refuses legal values:
  - `value_schema` for the JSON type and `maxItems`;
  - `options` or `choices` for membership, `props.max_selections`;
  - `clearable` for what `null` does.

  Then run `uv run python scripts/generate_agent_rules.py`, which regenerates
  `.cursor/rules/python_lib.mdc` and `.github/instructions/python_lib.instructions.md`.
- `.claude/skills/understanding-streamlit-architecture/references/backend.md` L55: the
  `rerun_script` carries the request's validated widget states and is scoped to a fragment the
  way a browser's is.
- `runtime/agent/__init__.py` docstring: `widget_patch`.
- Spec tweak (`product-spec.md` L800-803): `not_on_page` also covers an element in a closed dialog
  or on a page that failed to compile. Nothing else diverges; the full-rerun fallback for a
  dropped fragment is internal.
- PR artifacts: `agent-wiki/pull-requests/<PR>/divergences.md` (the decisions in §6, the ported
  verify checks, and stale `element_states` after a discarded timed-out result).

## 9. Risks and open questions

1. Every write goes through the same `handle_backmsg` path as a browser. PR 3's four lock-free
   invariants (claimed, settled, `runOnSave` off, one client) still hold, because validation runs
   inside the claim.
2. Conformance flakiness: if the browser runs extra times on load, compare callback logs and
   counter deltas only.
3. PR 5 edits `interaction.py` too. Keep the write wiring in one block, plus `_validate_writes`,
   to ease the rebase.
4. Review should confirm the worker-thread choice (§6.1) and the `not_on_page` wording for
   closed dialogs.
