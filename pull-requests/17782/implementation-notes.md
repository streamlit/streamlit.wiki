# Implementation notes: server-side widget constraints

Hand-off notes for the agents that implement the later items of
`work-tmp/server-side-widget-constraints-implementation-plan.md`. Append a section per PR.

## PR A, item 1: boundary check and protocol integrity (done)

Branch `feature/server-side-widget-constraints`, on top of spec commit `0b51276980`.
Not pushed.

| Commit | Plan step | Subject |
| --- | --- | --- |
| `48b87cdbba` | 1.1 | Add widget_checks and the validator hook |
| `74a750596e` | 1.2 | Keep a client value's wire field on its Value |
| `e64fa4abd8` | 1.3 | Check client widget states at the boundary |
| `687bbe3fd1` | 1.4 | Decide disabled at the boundary |
| `4ccdf507db` | 1.5 | Ignore a disabled bound widget's URL parameter |
| `8c9e4a024e` | 1.6 | Refuse agent writes through the shared check |
| `f737824880` | 1.7 | Add the e2e parity gate for refused values |
| `f805a72ff4` | 1.1 / 1.6 | Test that every violation kind is handled |

### What exists now

- `lib/streamlit/runtime/state/widget_checks.py`: `ViolationKind`, `Violation`,
  `CheckResult`, `accepted_value_fields`, `browser_refuses`, `check_client_value`,
  `log_violation`, `REFUSAL_LOG_MARKER`. Check order: wire field (`wrong_type`) →
  readable (`unreadable`) → unchanged passes → `disabled` → `metadata.validator`.
- `common.py`: `WidgetValidator` protocol, `WidgetMetadata.validator` and
  `WidgetMetadata.accepted_value_fields`, `pack_widget_state_value` (inverse of
  `unpack_widget_state_value`).
- `widgets.register_widget(..., validator=..., accepted_value_fields=...)`.
  Components v1 passes `{"json_value", "bytes_value", "arrow_value"}`.
- `session_state.py`:
  - `Value.wire_field`; `WStates.__getitem__` no longer rewrites `value_type`;
    `get_serialized` packs to `wire_field or value_type`. `WStates.cache_value`,
    `WStates.drop`, and a `WStates.clear()` override (see deviations).
  - `SessionState._check_incoming_widget_states()` runs in `on_script_will_rerun`
    right after `set_widgets_from_proto`. It returns `(changed: tuple, rejected:
    frozenset)`. `_call_callbacks(changed_widget_ids, ...)`: both paths iterate only
    those IDs. `_widget_changed` is deleted.
  - New fields: `_rejected_client_values`, `_pending_resync`,
    `_unregistered_client_ids`, `_warned_widget_ids`.
  - `register_widget`: `_check_unregistered_client_value(metadata)` for IDs with no
    metadata at the boundary (checked against this run's metadata, `previous` =
    `deserializer(None)`), before URL binding; `client_value_refused` joins the
    `widget_value_changed` OR. The #16209 register-time discard and the two
    `_call_callbacks` disabled skips are gone.
  - URL binding: `_url_has_priority(widget_id, user_key, *, is_history_navigation)`
    holds binding's priority rules, shared by `_handle_query_param_binding` and
    `_url_would_seed`. A disabled bound widget never seeds; `register_widget`
    corrects the param (`remove_param` / `set_corrected_value`) where an enabled one
    would have seeded.
  - Replay capture: `_filter_active_trigger_widget_states(states, exclude=...)` takes
    the last entry per ID and skips `_rejected_client_values`; the overlay uses the
    same exclusion.
- Agent (`widget_writes.py`): `_check_with_widget` runs the shared check on every
  encoded value and trigger with `compare_wire=True`; `_VIOLATION_ERRORS` maps kinds to
  errors. `_check_readable` is deleted.
- E2E: the parity gate in `e2e_playwright/conftest.py` (region "Browser parity gate"),
  marker `allow_refused_widget_values`, `--rerun-except` for the marker in
  `pytest.ini`. New e2e tests: `st_button_test::test_self_disabling_button_returns_true`,
  `widget_state_new_session_test.py`,
  `st_query_params_history_test::test_link_cannot_set_a_disabled_bound_widget`.
- Benchmarks: `lib/tests/streamlit/runtime/state/session_state_perf_test.py`
  (`make python-performance-tests`). Local medians, base → item 1: 1,000 widgets with
  one change 4.69 ms → 2.00 ms; 10k-option selectbox 28 µs → 28 µs; 20 MB unchanged data
  editor payload 57.6 ms → 56.9 ms.

### How later items plug in

- **New kinds.** Add each kind to `ViolationKind`, to `_EXPLANATIONS` (log text,
  required: `log_violation` indexes it), to `_RACE_KINDS` if a correct browser can
  cause it in a race (decision D11: `not_an_option`, `too_many_items`, `out_of_range`,
  `too_long`, `empty_required`, `not_rendered`), and to the agent's
  `widget_writes._VIOLATION_ERRORS` (required: it indexes the table). Two tests fail
  until both tables cover every kind:
  `widget_checks_test::test_every_violation_kind_has_a_log_explanation` and
  `widget_writes_test::test_every_violation_kind_maps_to_an_agent_error`. Give options
  and bounds their own message builders that read `violation.detail`, never the value.
  `_refused_value` is the generic "not one it accepts" message.
- **`ambiguous_option` (item 2).** Change only `widget_checks.browser_refuses` to
  `violation is not None and violation.kind != "ambiguous_option"`. Every browser path
  (boundary, registration check) goes through it, and `check_client_value` already
  sets `changed = not browser_refuses(violation)` after the validator, so an accepted
  ambiguous value counts as changed. The agent refuses every violation, ambiguous
  included. Note `browser_refuses` is a `TypeGuard`, so it narrows only when True.
- **Validators.** Pass `validator=serde.validate` to `register_widget`. The signature
  is `validate(self, ui_value, *, previous=None, value=None) -> Violation | None`. It
  only sees changed values. `ui_value` comes from `unpack_widget_state_value`, so array
  fields are protobuf `RepeatedScalarContainer`s (D37); use real protos in tests. A
  validator that raises refuses the value as `unreadable` and logs the exception type
  and location at warning level.
- **Item 3 (`is_rendered`).** `check_client_value` has no `is_rendered` parameter
  yet. Add it, and the check between "unchanged passes" and `disabled`. Callers:
  `_check_incoming_widget_states` (`widget_id in rendered_ids`),
  `_check_unregistered_client_value` (`True`: registering is rendering), and the
  agent's `_check_with_widget`. Item 3 must also add to `_pending_resync` only rendered
  IDs; today every refused non-trigger widget goes in, pruned by `_is_stale_widget` in
  `_remove_stale_widgets`.
- **Item 6 (`partial`).** `CheckResult` has no `partial` field yet; the tech spec's
  boundary sample shows where it goes.
- **URL seeding (items 2 and 4)** is untouched: `_seed_widget_from_url` does not call
  `validate` yet.
- **Tests.** Forged browser messages go in
  `lib/tests/streamlit/runtime/state/client_value_checks_test.py`, which has
  `forged(element_id, **field)` and `forged_many(*states)`. Pure check tests go in
  `widget_checks_test.py`. Session-state scenarios are in the
  "Client value boundary" region at the end of `session_state_test.py`
  (`_boundary_metadata`, `_session_with`, `_message`, `refusal_logs`).
  `MockScriptRunCtx` now has `script_requests = None`, so state tests can drive
  `on_script_will_rerun` directly. Tests that stage values and call `_call_callbacks`
  pass `_changed_ids(ss)`.

### Deviations from the plan

1. **`check_client_value` signature.** `compare_wire: bool = False` plus
   `stored_state` instead of `stored_state` plus `has_stored_value`: the agent needs
   wire mode even when no stored wire form can be built. No `is_rendered` (item 3) and
   no `CheckResult.partial` (item 6): unused parameters would only be dead code now.
2. **`browser_refuses` hook** instead of comparing with `"ambiguous_option"` in
   session state, because that kind does not exist until item 2.
3. **Disabled URL correction.** `_handle_query_param_binding` still returns `bool`
   (13 tests call it directly). The plan's condition, `(is_history_navigation or
   widget_id not in _old_state) and param present`, misses a page change back to a page
   with the bound widget: compaction copies the user-key value into `_old_state` under
   the widget ID, yet an enabled widget still seeds there. The agent navigation
   integration test caught it. Seeding and the correction now share
   `_url_has_priority`. The tech spec says so (D13 paragraph).
4. **`WStates.clear()` override.** The inherited `MutableMapping.clear` reads each
   value and stops at the first entry without metadata, so it kept those entries (and
   every entry after them) in `_new_widget_state` across compaction. The boundary
   iterates the stored states, so it needs them to hold exactly the message. Covered by
   `test_compact_state_drops_values_without_metadata`.
5. **Test locations.** AppTest forged-message tests are in
   `runtime/state/client_value_checks_test.py` (plan section 7) instead of
   `testing/app_test_forged_states_test.py`, and the helpers live in that module rather
   than a separate `forged_states.py`.
6. **Disabled link e2e test** is in `st_query_params_history` rather than
   `st_query_params`, whose only test reads the single markdown block on the page.
7. **E2E gate shape.** The gate does not read `app_server`'s value, because modules
   override `app_server` with other types. It reads every server `start_app_server`
   started (`AsyncSubprocess.retain_output`, `read_output`, `discard_output`), so
   per-test servers (`st_main_layout`, `skills_*`) are covered. The autouse fixture is
   `fail_on_refused_widget_values`. A refusal logged between two tests is reported by
   the next test. A unit test (`widget_checks_test.py`) keeps the marker in
   `widget_checks`, the conftest, and `pytest.ini` in sync.
8. **`session_state_test.py::test_session_state_stats`** budget raised from 3,000 to
   3,500 bytes: three empty sets per session.
9. **`st_tabs_selection.py`** keeps its callback pattern; only its comment changed.

### Verification

- Unit tests: whole `lib/tests/` suite passes (see the final report for counts).
  `make python-types` passes (ty and mypy).
- E2E, run locally after `make frontend-fast` (it builds in this worktree with node 24
  on PATH):
  - `widget_state_new_session_test.py`: 1 passed.
  - `st_query_params_history_test.py`: 4 passed.
  - `st_button_test.py` without snapshot tests: 19 passed.
  - Batch of 12 widget files (number input, text input, selectbox, slider, chat
    input, Components v1, tabs selection, checkbox, multiselect, date input, time
    input, radio): 401 passed, 121 errors, all "Missing or mismatched snapshots"
    (macOS has none), and **no refusal logged**.
  - Gate self-test: with a temporary check that refuses every changed value,
    `st_button_test::test_value_correct_on_click` errored at teardown with the
    refusal line and was not rerun. Reverted.
- The full e2e suite under the gate runs only in CI. Triage each refusal failure after
  the first CI run (D31): a validator bug, or a race that needs the marker.

### Open issues

- **Agent triggers now run the deserializer** (they did not go through
  `_check_readable` before). For `st.chat_input` that pops upload records, but an
  agent chat value carries no files.
- `get_serialized` still double-encodes `json_trigger_value` (bidi serializer returns
  JSON text). Harmless, unchanged.
- An EMPTY `WidgetState` (no field) is now re-serialized with the registered
  `value_type` instead of staying empty, because `Value.wire_field` is `None` for it.
  For a widget with a non-`None` default, `get_widget_states()` therefore reports the
  default in its field. Nothing relies on the empty form; noted in case item 5's
  emptiness rules care.

### Product-spec wording to fix

- **"What Streamlit guarantees"**, first bullet: "It has the wire type the widget
  registered" is stricter than the code. The check accepts the field the frontend
  sends: the lossless int/double pairs (INT `number_input` registers `double_value` but
  the browser sends `int_value`) and, for Components v1, bytes and Arrow. Suggest: "It
  arrived in a wire field the widget's frontend sends, and the widget can read it."
- **Behavior changes, disabled bound widget**: say the parameter is also ignored after
  a page change that brings the widget back, not only on initial load and back/forward.
- **Rollout, E2E parity gate**: mention the opt-out marker
  `allow_refused_widget_values` for tests that provoke a sync race on purpose (D31).

## PR B, item 2: closed option sets (done)

Same branch, on top of item 1 (`f805a72ff4`). Not pushed.

| Commit | Plan step | Subject |
| --- | --- | --- |
| `b7ee1ebbd1` | 2.1 | Add the option checks to widget_checks |
| `6f8c81b933` | 2.2 | Check selectbox, radio, and multiselect options |
| `8389076470` | 2.3 | Check the other closed option sets |
| `a1f9740d3c` | 2.4 | Check agent options with the widget validators |
| `ca1425e295` | 2.x | Benchmark the option check of a large selectbox |
| `bedec3e929` | docs | Describe the option checks in the backend guide |

### What exists now

- **`widget_checks.py`**
  - Kinds `not_an_option`, `too_many_items`, `duplicate_items`, `ambiguous_option`.
    `_RACE_KINDS` gains `not_an_option` and `too_many_items` (debug); `duplicate_items`
    logs at warning. `browser_refuses` accepts `ambiguous_option`.
  - `one_of(counts, value, *, accept_new=False)` and `items_of(counts, values, *,
    max_items=None, unique=True, accept_new=False)`; `counts` is a `Counter` of the
    labels. Order in `items_of`: `too_many_items` → `not_an_option` → `duplicate_items`
    → `ambiguous_option`.
  - Detail shapes (never a sent label): `not_an_option` `{"options": tuple,
    "positions": tuple}` (no `positions` from `one_of`); `too_many_items`
    `{"max_items": n}`; `duplicate_items` `{"positions": (i,)}` (first extra repeat);
    `ambiguous_option` `{"positions": (i,)}` from `items_of`, empty from `one_of`.
  - With `accept_new`, any non-empty label is legal, a shared label included (no
    `ambiguous_option`), and a new label may appear once.
- **Serdes with `validate`** (all `validate(self, ui_value, **_kwargs)`, `None` → `None`,
  lazy `_label_counts` `cached_property`):
  - `SelectboxSerde` (new `accept_new_options`), `RadioSerde`, `MultiSelectSerde` (new
    `max_selections`, `accept_new_options`).
  - `SelectSliderSerde`: new **required** `formatted_options`; membership only
    (`unique=False`). AppTest's `element_tree.SelectSlider._widget_state` passes it.
  - `_SingleSelectButtonGroupSerde` (`max_items=1`), `_MultiSelectButtonGroupSerde`;
    `_button_group` gains a required `validator` parameter.
  - `FeedbackSerde` (labels `"0"`..`"n-1"`; `""` accepted), `_TabsSerde` (new `labels`),
    `MenuButtonSerde`.
- **Deserializers**
  - `select_slider`: an unknown label passes through; a range with an unknown end is
    not sorted. The empty and wrong-length fallbacks stay (item 4). `serialize` falls
    back to `str()` per item when `format_func` raises, as the other option serdes do,
    so a passed-through label round-trips.
  - Button groups: the session-state stale-label recovery stays (D30). Without a
    fallback, single mode returns the unknown label (default fallback removed); multi
    mode keeps unknown labels as strings (the all-stale default return is removed).
  - `feedback` returns an out-of-range index as the int. `menu_button` unchanged
    (unknown → `None`, no click).
  - `multiselect` keeps its first-match resolution of a shared label (D10).
- **URL seeding** (`session_state.py`): module function `_validate_url_value(metadata,
  value) -> (value, ok)`, called in `_seed_widget_from_url` after `_sanitize_url_array`,
  followed by a second default-equality check. It validates
  `serializer(value)` (passing `value=value`), accepts `ambiguous_option`, and repairs
  `not_an_option` positions with the default's items only for a `string_array_value`
  widget with `clearable=False` whose default has the same length (that is
  `select_slider`). The `except` is `Exception` and logs only the exception type.
- **Agent** (`widget_writes.py`): `_validate_options` deleted. `_Sent(key, value,
  as_numbers)` carries what an error may draw on; error builders take `(violation,
  sent)`. `_not_an_option` / `_ambiguous_option` / `_duplicate_items` quote the request's
  JSON item at `detail["positions"][0]` (or the whole value); `_too_many_items` names
  `max_selections`. `_as_string(value, *, closed_options)`: a JSON number becomes text
  only when `state.options is not None`. `snapshot._max_items(description)` reads only
  `value_schema.maxItems`; the multiselect's limit is the validator's.
- **Docs**: `lib/streamlit/AGENTS.md` agent-description sentence (and its generated
  copies via `scripts/generate_agent_rules.py`), the backend architecture guide, tech
  spec.
- **Tests**: `client_value_checks_test.py` (forged-state tables for every option widget,
  shared labels and "Select all", `accept_new_options`, options changed by the click,
  new-session map with shared labels, URL repair/clear table through AppTest, language
  switch on keyed and keyless pills under `global.e2eTest` with no refusal);
  `widget_checks_test.py` helper tables; serde tests in `select_slider_test.py`,
  `button_group_test.py`, `feedback_test.py`; agent cases in `widget_writes_test.py`.
- **Benchmark**: `session_state_perf_test.py` now registers each serde's validator, and
  the selectbox case builds a new serde per rerun. Local median 28 µs → 233 µs; a
  `Counter` over 10k labels costs ~190 µs, less than the label→index dict each script
  run already builds (~280 µs), and only in a run where that widget's value changed.
  The 1,000-widget case runs no item 2 code: 2.67 ms here against 2.72 ms for item 1's
  `session_state.py` and `widget_checks.py` measured the same session (item 1's notes
  give 2.00 ms from another session, so compare runs from one session only).

### How later items plug in

- **New kinds and agent messages.** The agent's error builders now take
  `(violation, sent: _Sent)`; use `sent.key`, and quote `sent.value` only for option
  messages. Add each new kind to `_VIOLATION_ERRORS` (test enforces it).
- **Validator signature.** Use `validate(self, ui_value, **_kwargs: Any)`: ruff's ARG002
  flags unused `previous`/`value` keywords, `ignore-variadic-names` exempts `**_kwargs`,
  and mypy and ty accept it against `WidgetValidator`. A validator that needs a keyword
  (data editor) declares it explicitly.
- **URL seeding (item 4).** Extend `_validate_url_value` for truncation (`too_long`) and
  the reversed-range sort (`bad_shape` with an order detail, D18). It receives
  `serializer(deserializer(parsed))`, so validators must accept both a `list` (URL path)
  and a protobuf container (boundary). Every bindable widget's serializer returns what
  `unpack_widget_state_value` would; triggers are not bindable. The call site is after
  `_sanitize_url_array` (see deviations), and a repaired value equal to the default
  clears the parameter.
- **`select_slider` (item 4).** Its `validate` checks membership only. Add the item count
  and order there, and drop the deserializer's wrong-length/empty fallbacks
  (`deserialize`, the two `_get_default` returns). The URL repair only replaces
  positions when the default's wire has the same length, so a wrong count still clears.
- **`feedback` (item 4).** Done here (D7): nothing left.
- **Item 5.** Single-mode pills `required`: add `empty_required` to
  `_SingleSelectButtonGroupSerde.validate` (an empty selection arrives as `[]`; `None`
  is EMPTY and returns early today).
- **Item 3.** No interaction; option kinds are already race kinds.
- **URL-binding refactor.** `formatted_options`, `max_array_length`,
  `allow_url_duplicates`, and `_sanitize_url_array` are untouched and still run before
  `validate`. The refactor can drive drop/dedupe/truncate from the new details
  (`positions`, `max_items`).
- **Embedded skill doc** `references/session-state.md` ("Widget input constraints are
  mostly client-side") still says options are browser-enforced and shows an options
  re-check example. Per the plan it is rewritten with item 5 or the final item; after
  item 2 the options example is a server guarantee.

### Deviations from the plan

1. **URL `validate` call site.** After `_sanitize_url_array`, not before the first
   default-equality check, with a second default check after it. Validating first would
   clear multiselect and button-group parameters that the sanitizer repairs today (the
   `st_multiselect_test` regression net). Tech spec updated.
2. **Fixed-length repair criterion** is `string_array_value` + `clearable=False` + equal
   default length, not a select_slider-specific flag.
3. **`accept_new` suppresses `ambiguous_option`** in both helpers, so the agent case
   `accept_new_shared_label` stays accepted, as before.
4. **`ambiguous_option` from `items_of` carries `positions`**, so the agent names the
   shared label in a list, as `_validate_options` did.
5. **Agent option messages quote the request's JSON item**, not the wire string, so the
   existing messages are unchanged (`0.1 is not one …`, `7 is not one …`); the plan
   expected quotes to appear.
6. **No `label_counts` helper**: serdes call `Counter(...)` directly.
7. **`SelectSliderSerde.serialize` `str()` fallback** (see above). AppTest's
   "Could not serialize value" path is no longer reached by a raising `format_func`.
8. **Validators take `**_kwargs`** instead of explicit `previous`/`value` keywords.
9. **Pills icon/whitespace alias not added** (see open issues).
10. **`menu_button` comment** documents that an unknown label is no click; no
    deserializer change, as planned.
11. **Agent test widget change**: `_render_option_widgets`'s `shared` selectbox now has
    options `["x", "a", "A"]` so its default is not a shared label; new
    `shared_default` and `shared_tags` widgets cover the unchanged and list cases.

### Verification

- Unit: `runtime/state/`, `runtime/agent/`, `elements/`, `testing/`, `components/`:
  8163 passed, 5 skipped (`-n 8 --dist loadfile`). `make python-types` passes.
- Whole `lib/tests` (`-n 8 --dist loadfile`): 14612 passed, 8 failed, none related:
  six `watcher/local_sources_watcher_test.py` tests fail in this worktree (its path is
  under the hidden `.claude/` directory) also when run alone, and
  `streamlit_test.py::test_importtime_median_under_threshold` and
  `delta_generator_test.py::RunWarningTest::test_run_warning_absence` pass when run
  alone (load during the parallel run).
- E2E under the parity gate, 12 files (selectbox, multiselect, radio, pills,
  segmented_control, select_slider, feedback, tabs, tabs_selection, menu_button,
  query_params, query_params_history): 275 passed, 52 errors, all "Missing or
  mismatched snapshots", **no refusal logged**.

### Open issues

- **Keyed pills/segmented_control read a forged unknown label as unchanged** (D30): the
  stale-label recovery maps it to the held value, so no callback runs and the value is
  kept, but nothing is logged or re-synced. A changed value with a stale label (a click
  during the relabel race) is refused at debug level. Documented in the tech spec.
- **Pills label with an icon and edge whitespace**, such as `"🔥 Fire "`: the browser
  rebuilds `` `${icon} ${content}`.trim() `` and sends `"🔥 Fire"`, which is not a
  backend label. The click was a no-op before; now it is refused at debug level. A fix
  needs an alias in both the mapping and the counts, or the frontend to send the
  backend label. No e2e app uses such a label.
- **Author `default` that repeats an option** (`st.multiselect(..., default=["a", "a"])`,
  also multi pills): the browser shows both; an echo or a normal toggle (which dedupes)
  passes, but "Select all" sends `["a", "a", "b"]`, refused as `duplicate_items` at
  warning level. Rare. Options: let a repeat up to the stored count pass, or dedupe the
  default.
- **A shared label as the default** (`st.selectbox(["a", "A"], format_func=str.upper)`):
  the stored `"a"` serializes to `"A"`, which resolves to the last option `"A"`. The
  agent now accepts that wire-equal echo as unchanged, and the runtime then resolves it
  as for a browser. Pre-existing resolution behavior.
- **Pre-existing test order dependence**: `session_state_test.py::
  test_per_key_callbacks_only_fire_for_changed_keys` and `::
  test_json_trigger_aggregator_routes_to_named_callback` fail when run alone
  (`FragmentThreadState not initialized`), also at `f805a72ff4`. They pass in file order
  and with `--dist loadfile`, but default xdist distribution can split them off.

### Product-spec wording to fix

- **"What Streamlit guarantees"**, options bullet: "with no duplicates" should allow a
  label several options share to be listed as often as they share it (multiselect
  "Select all"), and say a shared label resolves as before (multiselect: first option,
  others: last).
- **Agent interaction API table**: the `_validate_options` and `ElementState.options`
  row says both are replaced. `ElementState.options` stays (D17), only to encode a JSON
  number as an option label and to list options in errors.
- **Behavior changes**: add that a keyed `st.pills` / `st.segmented_control` reads a
  label it cannot resolve as its held selection (no callback, no re-sync), and that an
  agent's shared label equal to the stored value on the wire is accepted.

## PR C, item 4: bounds, shapes, formats, length (done)

Same branch, on top of item 2 (`bedec3e929`). Not pushed.

| Commit | Plan step | Subject |
| --- | --- | --- |
| `de7bece166` | 4.1 | Add the bound, format, and length checks |
| `c0c6cdb4a0` | 4.2 | Check number_input, slider, and pagination bounds |
| `4ee9f81553` | 4.3 | Check date, datetime, and time input values |
| `1f5d6176c5` | 4.4 | Check color_picker and select_slider shapes |
| `60e0eb70bb` | 4.5 | Check max_chars on text and chat inputs |
| `3e0c89cd34` | 4.6 | Name the bound in agent refusals |

### Order-dependent tests (asked before starting)

`session_state_test.py::test_per_key_callbacks_only_fire_for_changed_keys` and
`::test_json_trigger_aggregator_routes_to_named_callback` also fail when run alone at the
base commit `0b51276980` (checked in a temporary worktree at that commit with the same
venv: both raise `FragmentThreadState not initialized`). They predate this work; item 1
did not cause them. Nothing changed for them.

### What exists now

- **`widget_checks.py`**
  - Kinds `out_of_range`, `bad_shape`, `malformed`, `too_long`. `_RACE_KINDS` gains
    `out_of_range` and `too_long` (debug); `bad_shape` and `malformed` log at warning.
  - Helpers: `within(value, min, max)` (inclusive, `None` = no bound, NaN is out of
    range), `finite`, `whole_number` (an `int` or an integral float), `item_count(values,
    *, allowed)`, `ordered(values)` (non-strict), `iso_date` / `iso_time` /
    `iso_datetime_minutes` (each `value | Violation`; `re.fullmatch` with `[0-9]`, then
    `fromisoformat`), `hex_color`, `utf16_length` (`encode("utf-16-le",
    "surrogatepass") // 2`), `text_length(text, max_chars)` (`0`/`None` = no limit),
    `truncate_utf16(text, max_chars)` (never splits a code point).
  - Detail shapes (never the value): `out_of_range` `{"min_value", "max_value"}`;
    `bad_shape` `{"item_counts": tuple}` or `{"order": True}`; `malformed`
    `{"expected": "a whole number" | "a date as YYYY-MM-DD" | ...}` (a phrase the agent
    quotes); `too_long` `{"max_chars": n}`.
- **Serdes with `validate`** (`**_kwargs`, `None` → `None` everywhere):
  - `NumberInputSerde`: `finite`, `whole_number` for INT, then `within` with the
    serde's bounds, which are the JS safe-number sentinels when unset (the browser's own
    limits). Deserializer: `int()` only when finite, no fallback (fixes `?n=inf`).
  - `SliderSerde`: `item_count({1}|{2})`, per item `finite`, `whole_number` for INT,
    `within`, then `ordered`. A temporal slider's `out_of_range` detail holds the bounds
    in the slider's type (dates/times), not microseconds. Deserializer: no length or
    bounds fallback; a wrong length passes through as a tuple; `deserialize_single_value`
    passes NaN/inf through (a URL string still raises `TypeError` in `math.isfinite`).
  - `PaginationSerde`: `whole_number`, `within(1, num_pages)`. Deserializer returns the
    page as sent; the post-registration guard still resets a bad session-state page.
  - `DateInputSerde`: `item_count({0,1,2}|{0,1})`, per item `iso_date` + `within`, then
    `ordered`. Deserializer: no fallback; unparseable text raises `ValueError` (message
    without the value); single mode still takes the first of two dates (URL behavior
    kept); legacy `YYYY/MM/DD` still read.
  - `DateTimeInputSerde`: `item_count({0,1})`, `iso_datetime_minutes`, `within`.
    Deserializer: `[]` still reads as the default; unparseable text raises.
  - `TimeInputSerde`: `iso_time` (either layout for any step). Deserializer raises for
    text in neither layout; seconds stripping kept.
  - `ColorPickerSerde`: `""`/`None` accepted (unset), the author's `value` accepted as
    written, else `hex_color`. Deserializer only adds a missing `#`.
  - `SelectSliderSerde`: `item_count({2}|{1})` first, then `items_of`, then (range only,
    and only when `items_of` did not refuse) `ordered` by `formatted_option_to_index`, so
    a shared label is ordered by the option it resolves to, and an `ambiguous_option`
    survives only if the order is fine. Deserializer: `None` → default; a wrong length
    (including `[]`) passes through as a tuple. New `_is_range` property.
  - `TextInputSerde` / `TextAreaSerde`: shared `_validate_text`: the author's `value` is
    accepted as written, else `text_length`. Deserializers no longer slice.
  - `ChatInputSerde`: `text_length(ui_value.data, max_chars)` when `HasField("data")`.
    Deserializer no longer slices.
- **URL seeding** (`session_state.py`): `_validate_url_value` now calls
  `_repair_url_wire(metadata, wire, violation)`, which returns a repaired wire or
  `None`: the item 2 `not_an_option` position repair, `sorted(wire)` for `bad_shape`
  with `order` (slider doubles, date ISO strings), and `truncate_utf16` for `too_long`.
  One repair, then one re-validation.
- **Agent** (`widget_writes.py`, `snapshot.py`): `ElementState.max_items` and
  `_max_items` deleted; `_check_json_type` keeps only the null-in-list check. Messages:
  `_out_of_range` ("takes values from A to B, inclusive", ISO text for dates/times),
  `_bad_shape` ("takes the lower end of its range first" / "takes 2 items" / "takes at
  most 2 items"), `_malformed` ("takes a whole number." etc. from `expected`),
  `_too_long` ("takes at most N characters, as its `max_chars` says ..."). The module
  docstring's "constraints a widget owns are left to the widget" paragraph is gone.
- **Docs**: `lib/streamlit/AGENTS.md` (and generated copies): `value_schema` no longer
  decides `maxItems`; bounds, `max_chars`, layouts, and range length are the validator's.
  Backend guide (`understanding-streamlit-architecture/references/backend.md`) and tech
  spec updated.
- **Tests**: helper tables in `widget_checks_test.py`; serde tests rewritten in
  `number_input_test`, `slider_test`, `pagination_test`, `date_input_test`,
  `datetime_input_test` (min/max test strengthened with a non-default previous value),
  `time_input_test`, `color_picker_test`, `select_slider_test`, `chat_test`,
  `text_input_test` (both text serdes); `client_value_checks_test.py` gains forged
  tables (refused + accepted) and URL tables for every item 4 widget, the conversion
  that lands on the held value, `max_chars=0`, chat over `max_chars`, programmatic text
  past `max_chars` (kept, no `on_change`, no refusal under `global.e2eTest`), a new
  session dropping it, and a `clear_on_submit` form sending an over-long default; a
  validator-based seeding test and a sort test in `SeedWidgetFromUrlTest`; agent cases in
  `widget_writes_test.py::test_bounds_shapes_and_lengths` and the flipped ones.

### How later items plug in

- **Item 5 (`required`).**
  - `NumberInputSerde` has no `required` field yet; add it and put `empty_required` at
    the top of `validate`, where `None` returns early today.
  - **Text: put the emptiness check before the author's-value exemption** in
    `_validate_text`. Otherwise a required text input with an empty default `""` would
    accept a change to `""` because it equals the default.
  - `DateInputSerde.validate` already accepts `[]` and `[start]`; item 5 adds the
    required rules (`[]` empty even with a default, start-only empty when required).
  - `DateTimeInputSerde.deserialize([])` returns the default, not `None`; emptiness must
    follow "an unset value reads as the default".
  - `TimeInputSerde`: `None` → default.
- **Item 3.** No interaction: `out_of_range` and `too_long` are already race kinds.
- **URL-binding refactor.** `_repair_url_wire` is where drop/dedupe/truncate from
  `positions` / `max_items` details belong.
- **Embedded skill doc** `references/session-state.md` ("Widget input constraints are
  mostly client-side") still describes bounds and `max_chars` as browser-enforced; per
  the plan it is rewritten with item 5 or the final item.

### Deviations from the plan

1. **Agent tests flip where the behavior flips.** `fraction_to_a_whole_number`,
   `integer_past_int64`, and `chat_past_max_chars` changed to a refusal in 4.2 / 4.5 with
   the generic message (4.1 mapped the new kinds to `_refused_value`), and 4.6 names the
   bound. Every commit is green.
2. **The author's value is accepted as written** by the text serdes and the color
   picker. D9 only drops the slice, but a `clear_on_submit` form sends the default back
   as a change, which `too_long` would refuse (covered by
   `test_a_default_past_max_chars_is_never_refused`, which fails without it). The color
   picker's own author check uses `re.match`, which lets `"#fff\n"` through, so it gets
   the same exemption.
3. **Wrong-length slider and select_slider values pass through as tuples**, so the URL
   path keeps clearing them and a single slider never reads the first of two values.
   `date_input` single mode and `datetime_input` keep taking the first item, which keeps
   their URL behavior (a two-date link for a single date seeds the first).
4. **`deserialize_single_value` passes NaN/inf through** for every slider type, so a
   forged non-finite value is `malformed` (warning) rather than `unreadable`.
5. **`select_slider` checks the count before the options**, and orders only labels that
   name options.
6. **Temporal slider bounds are reported in the slider's type** in the `out_of_range`
   detail.
7. **`_validate_url_value` split** into `_repair_url_wire`; one repair per value.
8. **AppTest `set_range` with reversed ends is dropped** like a browser value (D27);
   `element_tree_test.py::test_select_slider` now sets an ordered range and asserts the
   reversed one is dropped.
9. **Pagination `validate` takes `float | None`**, since the double field is accepted.
10. The tech spec's color-picker exemption text landed in 4.5's commit, not 4.4's.
11. **No new session-state benchmark.** Validators run only on changed values; the text
    check is `O(len)` and skips counting when `2 * len(text) <= max_chars`.

### Verification

- Unit: `runtime/state/`, `runtime/agent/`, `elements/`, `testing/`, `components/` (`-n 8
  --dist loadfile`): 8474 passed, 5 skipped. `make python-types` passes (ty and mypy).
- Whole `lib/tests` (`-n 8 --dist loadfile`): 14924 passed, 7 failed, none related: the
  six `watcher/local_sources_watcher_test.py` failures from item 2's notes (path under
  `.claude/`), and `delta_generator_test.py::RunWarningTest::test_run_warning_absence`,
  which passes alone.
- E2E under the parity gate, 13 files (number_input, slider, select_slider, date_input,
  datetime_input, time_input, color_picker, text_input, text_area, chat_input,
  pagination, query_params, query_params_history) with `-n 8`: 380 passed, 1 skipped,
  30 errors, all "Missing or mismatched snapshots" (macOS), 3 failed, and **no refusal
  logged**. The 3 failures were load timing: `st_text_area_test::
  test_text_area_required_blocks_empty_commits_and_form_submits` and two
  `st_chat_input_test` audio-recording tests pass alone, and both whole files pass with
  `-n 2` (85 passed, 1 skipped, no refusal). The frontend build was unchanged by item 4.

### Open issues

- **React Aria step rounding at the slider's `min`.** React Aria's `snapValueToStep`
  rounds to the step's precision after clamping, so `min_value=0.123, step=0.1` could
  commit `0.12`, below `min`. It is refused as `out_of_range` (debug, re-synced); before
  item 4 the deserializer replaced it with the default silently. Reasoned from the
  library code, not reproduced, and no e2e app uses such a slider.
- **An agent date the deserializer cannot parse** ("tomorrow") is `unreadable` with the
  generic message; only text it can parse ("2026/01/05", "2026-1-5") gets the layout.
  `date_input` is not in `_ISO_TEXT_INPUTS`, so the agent does not normalize ISO forms
  such as `20260105` for it.
- **Pre-existing reconciliation**: `_validate_date_value` resets an empty range `()` to
  the default when bounds are explicit; the callback still fires with `()`.
- **Conversions onto the held value read as unchanged** (spec-accepted): `7.5` for an INT
  input holding `7`, a legacy-layout date equal to the held date, `"9:15"` for a time
  input holding `09:15`, the first of two dates for a single date input.

### Product-spec wording to fix

- **"What Streamlit guarantees"**, bounds bullet: an author's own default passes as
  written, also past `max_chars` and for a color the author check lets through, because
  the browser shows it and sends it back.
- **Behavior changes**, links: a reversed range in a link is now sorted (`st.slider`,
  `st.date_input`), and a three-date range link and a color with a trailing newline now
  clear the parameter.
- **Behavior changes**, `AppTest`: `set_range` with reversed ends is now dropped.
- **Agent interaction API, "What agents gain"**: "a malformed date ... the error names
  the bound" holds for text the deserializer reads; unparseable text gets the generic
  `invalid_value` message.

## PR D, item 5: `required` per field, and the slider rounding fix (done)

Same branch, on top of item 4 (`3e0c89cd34`). Not pushed.

| Commit | Plan step | Subject |
| --- | --- | --- |
| `20284d29f3` | 5.1 | Add the emptiness check to widget_checks |
| `a083a5d094` | 5.2 | Refuse a change that empties a required widget |
| `12d182b15c` | 5.3 | Refuse agent writes that empty a required widget |
| `c349fa5b62` | item 4 follow-up | Accept a slider bound the browser rounds |
| `fdba107856` | docs | Say the server does not check a widget's step |
| `ad08c36da8` | e2e triage | Keep a form's staged value staged on remount (frontend) |
| `02b35861f0` | e2e triage | Let a required selection in a form go back empty |
| `2ae4c40e4b` | cleanup | Name the slider's browser range apart |

### What exists now

- **`widget_checks.py`**
  - Kind `empty_required`, in `_RACE_KINDS` (debug): `required` is outside keyed
    identity, so a rerun can turn it on just before a user's change to empty arrives.
  - `is_empty(value)`: `None`, an empty `Sized` (list, tuple, protobuf array), or text
    that `str.strip(_ECMASCRIPT_WHITESPACE)` empties. The set is the 25 code points
    JavaScript's `trim()` removes, checked against Node (`widget_checks_test::
    test_whitespace_matches_the_browser_trim`). Python's own `strip()` differs by
    U+001C–U+001F, U+0085, and U+FEFF.
  - `filled(value, *, required)` returns the shared `empty_required` Violation (no
    detail) or `None`.
  - `check_client_value(compare_wire=True)`: a state with **no value field** skips the
    wire comparison and is compared deserialized, as in a browser session. That is the
    unset form, which reads as the default with no conversion. Without it, `null` to an
    empty required text input (stored `""`, which has a field on the wire) reached the
    validator, read as the empty default, and was refused.
- **Serdes**, each with a `required: bool = False` field set from the parameter; the
  emptiness check runs first in `validate`:
  - `TextInputSerde`, `TextAreaSerde`: `_validate_text` checks `filled(value if
    ui_value is None else ui_value)` **before** the author's-value exemption.
  - `NumberInputSerde`, `TimeInputSerde`: `None` → `filled(self.value)`.
  - `DateTimeInputSerde`: `None` and `[]` → `filled(self.value)` (both read as the
    default; `self.value` is the proto default, which session-state `None` empties).
  - `DateInputSerde`: `[]` is empty even with a default; `None` reads as the default; a
    range with fewer than two dates is empty.
  - `_SingleSelectButtonGroupSerde` (new `required` and `in_form` keywords): `[]` is
    empty whatever the default; `None` is empty only without a default
    (`default_option_index is None`). **Inside a form** (`is_in_form(self.dg)`), a
    required one without a default may return to it (see the e2e triage below).
- **URL seeding** needs no change: `_validate_url_value` runs `validate`, so a link that
  would empty a required widget with a non-empty default clears the parameter. A link
  equal to an empty default is cleared earlier, as before.
- **Agent** (`widget_writes.py`): `_empty_required` message, "'key' is required and
  cannot be emptied. Text of only whitespace is empty, and so is a date range without
  both ends." The chat trigger comment and the module docstring no longer call
  `required` browser-only. The `agent_spec.element(...)` comments in `text_input`,
  `text_area`, and `number_input` no longer say `required` is the browser's.
- **Docstrings**: the six `required` `.. note::` blocks (text input, text area, number,
  date, time, datetime) now say the server refuses a change that empties the field,
  that an untouched field still returns its empty default, and that only the browser
  blocks a form submit while such a field is empty. `st.pills` and
  `st.segmented_control` gained a similar note. The `validate` and `type` notes on
  `st.text_input` still say they run only in the browser.
- **Docs**: `lib/streamlit/AGENTS.md` (and generated copies) lists `required` among
  the validator's decisions; the backend guide describes `filled`. Embedded skill:
  `references/session-state.md` section renamed to "Widget input constraints" (what the
  server enforces, and what it does not: `validate`, data editor edits and column
  constraints, dataframe and chart selections, an untouched required widget in a form,
  authorization); `references/performance.md` updated its link and the "UX guardrail"
  sentence; `references/testing.md` says AppTest values pass the same check (bounds,
  `max_chars`, `required`; not options, because AppTest's `select` raises for an
  unknown option before sending).
- **Tests**: `widget_checks_test.py` (`is_empty`, `filled`, the whitespace set, the
  unset-form comparison); serde tables in `text_input_test`, `number_input_test`,
  `date_input_test`, `time_input_test`, `datetime_input_test`, `button_group_test`;
  three AppTest tests flipped from "AppTest can still set empty" to the refusal
  (`text_area_test`, `datetime_input_test`, `time_input_test`);
  `client_value_checks_test.py` gains a forged table for every required widget, the
  untouched-empty map (same session and a new session, no refusal under
  `global.e2eTest`), a new session keeping filled values, a key turning `required` on,
  a new session dropping programmatic empty text, and a URL table;
  `widget_writes_test.py::test_required`.

### Task B: slider rounding near the bounds (real, fixed)

- **Reproduced.** A vitest rendered the real `Slider` component and pressed Home/End:
  `min_value=0.123, step=0.1` commits `[0.12]`; `min_value=0.0001` with the default
  `step=0.01` commits `[0]`; `-0.126` commits `[-0.13]`; `max_value=0.9996, step=0.1`
  commits `[1]`; `max_value=2.49, step=2.5` commits `[2.5]`. React Aria's
  `snapValueToStep` clamps and then rounds to `roundToStepPrecision` (one decimal place
  more than `step.toString()` has, the point counted), and its top clamp floors a
  *rounded* step count, so it can pass `max_value` by more than the rounding. With item
  4 each of these was refused (`out_of_range`, re-synced); before item 4 the
  deserializer silently reset it to the default. The parity gate fails
  `st_slider_test::test_bounds_the_browser_rounds_read_as_the_bounds` without the fix
  (checked by disabling it).
- **Fix** (`slider.py`): `SliderSerde.step` (the proto step), and module helpers
  `_step_precision` (mirrors `step.toString()` via `Decimal(repr(step))`, including
  JavaScript's exponent notation below 1e-6), `_round_to_precision` (`Math.round`
  semantics: halves toward +∞), and `_browser_bounds(min, max, step)`, which computes
  React Aria's two extremes with the same IEEE arithmetic. `validate` accepts values in
  `[low, high]` and still reports the author's bounds; `deserialize_single_value` reads
  a FLOAT value in `[low, min)` as `min` and in `(max, high]` as `max`, so the app and
  the post-registration `StreamlitValueBelowMinError` check never see a value past a
  bound. A whole step (every INT, date, and time slider, and a float step like `1.0`)
  has precision 0 and exact bounds. Precision above 22 (steps below 1e-21) is not
  mirrored.
- **Cross-check.** 4,000 random float sliders (seeded), run through React Aria's
  `snapValueToStep` plus Streamlit's `sliderTrackMax`/`fromTrackValue` for Home, End,
  pointer positions 0–100 %, and arrow steps from each end: 2,136 committed values were
  past a bound, every one equal to the mirrored extreme; none refused; every one read
  back within the bounds. Scripts in `work-tmp/item5/` (`slider_cases.py`,
  `slider_check.py`; the vitest was temporary and is deleted).
- **`number_input`**: no band needed. Its `commitValue` refuses an out-of-range value in
  the browser before writing it, and stepping uses `preciseStepArithmetic` followed by
  the same check.
- **Links**: `?ratio=0.12` for `min_value=0.123` seeds `0.123` and rewrites the URL.

### E2E triage: two correct-browser refusals the parity gate found

1. **Frontend leak of staged form values** (`ad08c36da8`, frontend). On mount,
   `useBasicWidgetClientState` read the widget's value from `WidgetStateManager`, which
   returns the form's staged value first, and wrote it back with `fromUser: false`,
   which `createWidgetState` puts in the *main* state. A form whose block remounts, for
   example when an element appears above it, therefore leaked its staged values, and the
   next rerun sent them without a submit. `st_text_area_test::
   test_text_area_required_blocks_empty_commits_and_form_submits` hit it: after a
   `clear_on_submit` submit, the "Apply ignore text area" button writes an element
   above the form, the form's text areas remount, and the cleared `""` reached the
   server with the next rerun (refused as `empty_required`). Before item 5 the server
   silently emptied both fields. Fix: `WidgetStateManager.hasPendingFormValue(widget)`,
   and the hook writes nothing on mount when the form holds a value for the widget.
   Vitests: `useBasicWidgetState.test.ts` ("remount with a value staged in a form",
   fails without the fix) and `WidgetStateManager.test.ts`. Widget, hook, and manager
   vitests: 151 files, 4424 passed. `make frontend-types` passes; oxfmt, oxlint, and
   eslint are clean on the four files. The frontend was rebuilt (`make frontend-fast`).
2. **Required pills in a `clear_on_submit` form** (`02b35861f0`). A form that clears on
   submit restores a required `st.pills` / `st.segmented_control` to its empty default
   (`resetValueOnly`), and `ButtonGroup` registers no form submit validator (the
   required-widgets spec lists gating it as a follow-up), so the next submit sends
   `[]`. Reproduced by making `st_pills.py`'s form pills required and extending
   `test_pills_work_in_forms` with a second submit (refused before the change). The
   serde now accepts a return to an empty default inside any form; outside a form, and
   with a default (the clear restores it), `[]` is still refused. Covered by
   `button_group_test` and `client_value_checks_test::
   test_a_required_selection_in_a_form_can_return_to_an_empty_default`.

### How item 7 (forms) is affected

- **The browser does not gate a form submit for an empty required pills or segmented
  control.** The tech spec's form rule ("every rendered required field of that form
  must be non-empty") would refuse a correct browser's submit. Item 7 needs either the
  frontend gate (required-widgets spec follow-up) first or an exception for these two.
- The `in_form` exemption is broader than needed: only a form with `clear_on_submit`
  restores the default. `FormData` holds only `form_id`, and `DeltaGenerator` rebuilds
  it as `FormData(current_form_id(dg))` for nested blocks, so carrying
  `clear_on_submit` to the widget means touching `delta_generator.py` (hot path). Item 7
  brings form membership to `WidgetMetadata` and can narrow it there.
- **Other widgets' mount writes.** The leak fix covers every widget on
  `useBasicWidgetState` / `useBasicWidgetClientState` (button groups, checkbox, color
  picker, date/time/datetime, feedback, multiselect, number, pagination, radio,
  selectbox, slider, text input, text area). File uploader, camera and audio input,
  data editor, and custom components keep their own state code; item 7's
  `form_not_submitted` rule will refuse any of them that leaks a staged value, so audit
  their mount paths.

### How item 3 plugs in

- No interaction with the validators: the rendered gate runs before `disabled` and the
  validator, and `empty_required` is already a race kind.
- The new no-field rule in `check_client_value` is inside "unchanged passes", which
  stays before the gate, so an agent `null` that reads as the stored value passes for
  a widget that is not rendered too. The snapshot check answers `not_on_page` first
  anyway.
- The embedded skill doc (`references/session-state.md`) says the server checks
  values "against the widget as the app rendered it"; after item 3 that also covers a
  widget the latest run did not render, so no edit is needed unless item 3 wants to
  name it.

### Deviations from the plan

1. **Helper name**: `filled(value, *, required)` instead of `required_change`.
2. **Agent wire comparison**: the plan relied on 1.1's empty normalization (missing
   field equals an empty array). That misses text inputs, whose stored `""` has a field.
   A state with no value field now skips the wire comparison (see above). Tech spec
   updated (check 3 and Agent API integration).
3. **Docstring wording** describes current behavior only, without "after the form rule
   ships"; pills and segmented control got a `.. note::` like the others.
4. **Agent spec** (`specs/2026-08-28-agent-app-interface/product-spec.md`) not edited:
   no code generates its unsupported list, and items 2 and 4 did not edit it either.
   Wording below.
5. **Extra docs**: `references/testing.md` (AppTest refusals) and the backend guide,
   and `step` listed as not enforced (`fdba107856`).
6. **Proto comments** (`proto/streamlit/proto/*Input.proto`, `TextArea.proto`: "cannot
   be committed (client-side)") unchanged; they describe the frontend's behavior and
   generated files are not checked in.
7. **Slider fix scope**: besides the validator, the deserializer reads a rounded bound
   as the bound. Accepting `0.12` without that would make the app see a value below
   `min_value` and raise `StreamlitValueBelowMinError` in the post-registration check.
8. **e2e**: two sliders appended to `e2e_playwright/st_slider.py`
   (`NUM_SLIDER_WIDGETS` 42 → 44) and one new test; `st_pills.py`'s form pills is now
   required, and `test_pills_work_in_forms` submits twice.
9. **A frontend change** (`ad08c36da8`), which the plan did not foresee, and the
   `in_form` exemption for required button groups. Both came from the parity gate.

### Verification

- Unit: `runtime/state/`, `runtime/agent/`, `elements/`, `testing/`, `components/`, and
  `web/skills_test.py` (`-n 8 --dist loadfile`): 8876 passed, 5 skipped. `make
  python-types` passes (ty and mypy).
- Whole `lib/tests` (`-n 8 --dist loadfile`): 15026 passed, 45 failed, none related:
  the six `local_sources_watcher_test.py` failures (path under `.claude/`), and 35
  `config_test.py`, one `event_based_path_watcher_test.py`, and
  `delta_generator_test::RunWarningTest` failures that all pass when those files run
  alone (281 passed).
- Frontend: vitests for widgets, hooks, `WidgetStateManager`, and DeckGL: 151 files,
  4424 passed. `make frontend-types` passes. Rebuilt with `make frontend-fast`.
- E2E under the parity gate, all on the rebuilt frontend:
  - Batch 1 (9 files, `-n 8`, old build): two refusals, both triaged above; six other
    failures were timeouts under load.
  - Batch 2 (text_input, text_area, number_input, date_input, time_input,
    datetime_input, pills, segmented_control, slider, form; `-n 4`): 342 passed, 13
    errors, all missing macOS snapshots in `st_form_test.py`, **no refusal logged**.
  - Batch 3 (checkbox, color_picker, feedback, form_container_association,
    fragment_dynamic_form, multiselect, pagination, radio, select_slider, selectbox,
    toggle, and the three widget_state files; `-n 4`): 242 passed, 6 errors, all
    missing macOS snapshots, **no refusal logged**.
  - `st_slider_test::test_bounds_the_browser_rounds_read_as_the_bounds` fails with the
    refusal when the slider band is disabled, and `test_pills_work_in_forms` fails
    without the form exemption.

### Open issues

- **Reconnect with programmatic empty.** App code may still empty a required widget
  (`st.session_state.name = ""` for a default of `"Bob"`), and the browser's echo is
  unchanged. A reconnect to a new session refuses it at registration and falls back to
  the default, like programmatic text past `max_chars`. Same for a keyed widget whose
  `required` turned on while it was empty. Covered by
  `test_a_new_session_drops_programmatic_empty_text_for_a_required_widget`.
- **React Aria cannot always reach `max_value`.** With `min_value=0.123,
  max_value=0.9996, step=0.1`, End commits `0.92`. Pre-existing frontend behavior; the
  server accepts what the browser sends. A frontend clamp of React Aria's output to
  `[min, max]` in `trackToValue` would also remove the need for the server band in new
  frontends (keep the band for open tabs across an upgrade).
- **Range thumbs**: React Aria restricts each thumb by the other's raw value. Ordering
  after its rounding was not analyzed beyond the bounds; no failure seen in the 4,000
  single-thumb cases, and `ordered` is non-strict.

### Product-spec wording to fix

- **"What Streamlit guarantees"**, `required` bullet: add that a link cannot empty a
  required widget either, and that inside a form a required `st.pills` or
  `st.segmented_control` without a default can return to that empty default (a form
  that clears on submit restores it, and the browser does not gate the submit).
- **Behavior changes**: the reconnect sentence ("keeps its values as today, apart from
  text past `max_chars` from app code") should also except an empty value app code
  wrote to a required widget whose default is not empty. Links: an empty parameter for
  a required widget, or a start-only range link for a required range, now clears the
  parameter. AppTest: `set_value(None)` on a filled required widget is dropped too (the
  spec names `""` only).
- **Agent spec** (`specs/2026-08-28-agent-app-interface/product-spec.md`), "Validation
  only the browser performs" row: suggest "`validate` is reported but not enforced. A
  request cannot empty a `required` widget, but a form submit with a required field that
  was never filled is still accepted until the form rule (#16203, item 7)." The
  "Values" follow-up and "Widget constraints are a separate layer" paragraphs need the
  same update for items 2, 4, and 5.
- **"What Streamlit guarantees"**, bounds bullet: a float slider accepts the bound
  React Aria rounds to the step's precision and reads it as the bound
  (`min_value=0.123`, `step=0.1` sends `0.12`), so the app still never sees a value
  past `min_value`/`max_value`. **Behavior changes**: such a click used to reset the
  slider to its default silently and now selects the bound. And the frontend no longer
  sends a form's staged values outside a submit when the form remounts.

## PR E, item 3: rendered-widget gate (done)

Same branch, on top of item 5 (`2ae4c40e4b`). Not pushed. Nothing below `2ae4c40e4b`
changed, so a release can stop there without item 3.

| Commit | Plan step | Subject |
| --- | --- | --- |
| `40a4a31b77` | 3.1 | Track the widgets each run rendered |
| `adea9fe861` | 3.2 | Refuse changes for widgets no run rendered |
| `21a584b3a3` | e2e triage | Keep a Components v2 trigger widget rendered |
| `6d2f1944b2` | 3.3 | Describe the rendered-widget gate in the guides |
| `1865317a29` | docs | Word the trigger aggregator note as it works |
| `e94a1eea09` | e2e triage | Allow the dialog close race in its e2e test |
| `6e7c32d03b` | docs | Name the page change among the prune's callers |
| `394cad2f4f` | cleanup | Drop an unused rendered-widget test parameter |

### What exists now

- **`WStates.rendered_ids: set[str]`**, added by `SessionState.register_widget` right
  after `_set_widget_metadata`. `WStates.clear()` and `SessionState.clear()` keep it, as
  they keep metadata. Every rendered ID has metadata (metadata is never removed).
- **`SessionState.prune_rendered_widgets(widget_ids_this_run)`** (locked wrapper on
  `SafeSessionState`): needs a ctx. A full run keeps `rendered_ids ∩ widget_ids_this_run`
  (one set intersection); a fragment run keeps the IDs `_is_stale_widget` does not call
  stale. Then `_pending_resync &= rendered_ids`. It never adds an ID.
  - Called from `_remove_stale_widgets` (replacing item 1's own `_pending_resync` pass),
    so it runs after completed runs and in the page-change cleanup (client IDs).
  - Called from `ScriptRunner._on_script_finished` and `LocalScriptRunner` in a new
    `elif ctx.has_script_started and not self._stop_requested:` branch after
    `if not premature_stop:`: `st.stop()`, an uncaught exception, or a
    `FragmentHandledException` ended the body. States are left alone.
- **`ScriptRunner._stop_requested`**, set by `ScriptRunner.request_stop()`. `st.stop()`
  goes through `ctx.script_requests.request_stop()` and leaves it False. `AppSession`
  calls `request_stop()` for fastReruns, the user's stop button, and shutdown; AppTest
  calls it on a timeout. See deviation 1.
- **Check 4** in `widget_checks.check_client_value(..., is_rendered: bool)` (required,
  keyword-only), between "unchanged passes" and `disabled`. Kind `not_rendered` (shared
  `_NOT_RENDERED`), in `_RACE_KINDS` (debug), with an `_EXPLANATIONS` entry. Callers:
  - `_check_incoming_widget_states`: `widget_id in rendered_ids`. A refused ID enters
    `_pending_resync` only if it is rendered and not a trigger.
  - `_check_unregistered_client_value`: `True` (registering renders).
  - Agent `_check_with_widget`: `session_state.is_widget_rendered(encoded.id)` (new
    method). `_VIOLATION_ERRORS["not_rendered"] = _not_rendered`: code `not_on_page`,
    "The element with key 'k' is not on the page: the latest run did not render it. Read
    `actions` from the latest snapshot."
- **Components v2** (`bidi_component/main.py`): the component adds its trigger
  aggregator's ID to `ctx.shared.widget_ids_this_run` before registering it (e2e
  triage 1).
- **Docs**: tech spec (gate section: prune points, the external-stop rule, the
  aggregator, how check 4 uses the set; boundary sample; Testing bullet), backend guide,
  embedded skill `references/session-state.md` (one bullet: rendering).
- **Tests**
  - `session_state_test.py`: `_render(ss, *ids)` helper. `_session_with` renders its
    metadata. The six plan-listed tests (four replay overlay tests,
    `test_on_script_will_rerun_omits_bound_widgets_on_history_navigation`,
    `test_disabled_widget_change_does_not_force_app_wide_rerun`) and
    `DisabledWidgetCallbackTest` (which would otherwise pass as `not_rendered` instead of
    `disabled`) render their widgets; so does `widgets_test.py::test_call_callbacks`.
    New "Rendered widgets" region: registration; full, fragment, and interrupted prunes;
    client IDs never add; the pending re-sync pruned with its widget; an early stop keeps
    values; a hidden widget's change and trigger refused at debug with no re-sync; an
    unchanged value passes; a warning under `global.e2eTest`; the `run_every` hide race
    replayed; an interrupted run keeps accepting; a value refused outside a fragment
    corrected at the next full run; a new session's map checked at registration with no
    log line for its dropped trigger.
  - `script_runner_test.py`: the early-stop prune on `ScriptRunner._on_script_finished`,
    and none when the body never ran or the session requested the stop.
  - New `scriptrunner/script_runner_rendered_ids_test.py` (AppTest, which inherits
    `_run_script`): `st.stop()` and an exception prune, a raising callback does not, and
    a page change (`switch_page` plus a map with a forged ID) leaves only the new page's
    widgets.
  - `client_value_checks_test.py` "Rendered-widget gate" region: a hidden admin button
    (and the rendered control), a dialog closed by a full rerun, `st.stop()` keeps the
    value and refuses the trigger, `placeholder.empty()` still counts as rendered, the
    previous page (the page-change message itself still fires, as the spec says; the
    next message does not), and a Components v2 trigger before and after its component is
    hidden.
  - `widget_checks_test.py`: `is_rendered=True` on the 17 calls, a check-4 order table,
    `not_rendered` in the debug-log test. `widget_writes_test.py`: `not_on_page` for a
    value and a trigger the session no longer counts as rendered, and an unchanged value
    that still passes.
  - Instrumented once (check 4 raising): only the new check-4 test and the benchmarks
    reached it, so no existing test passes for the wrong reason. With check 4 off, 9 new
    tests fail; with AppTest's early-stop prune off, 3 fail.
- **Benchmarks** (`session_state_perf_test.py`): `_register` marks widgets rendered; new
  `test_pruning_a_thousand_rendered_widgets[None|fragment]`. Local medians: the prune
  takes 11 µs after a full run and 58 µs after a fragment run (1,000 rendered widgets).
  The 1,000-widget rerun measured 1.89–1.92 ms with the membership test and 1.87–1.93 ms
  with it replaced by `True`, in one session: no measurable cost.

### E2E triage

All runs under the parity gate with `-n 4`, on the frontend build from item 5 (item 3
changes no frontend code). Two refusals, both triaged:

1. **Components v2 triggers (real gate bug, fixed in `21a584b3a3`).**
   `st_fragment_queue_test::test_fragment_queue_preserves_coalesced_triggers` failed with
   `…-trigger_cmp__events (not_rendered)`. A component registers its trigger aggregator
   under an ID derived from its own (`_make_trigger_id(computed_id, "events")`), which
   never entered `widget_ids_this_run`, so every completed run pruned it and the gate
   refused every Components v2 trigger after the first run. Reproduced in AppTest
   (`test_a_components_v2_trigger_follows_its_component`, which fails without the fix);
   the bidi unit tests missed it because they call `on_script_will_rerun` right after
   registering, with no run end in between.
2. **Dialog close race (accepted, marked in `e94a1eea09`).**
   `st_dialog_test::test_dialog_with_rerun_closes_even_if_button_is_clicked_multiple_times`
   clicks "Close Dialog" up to five times 0.2 s apart. The first click's `st.rerun()`
   completes a full run that no longer opens the dialog; the later clicks reach the
   server before the browser closes it and are refused as `not_rendered`. This is the
   race in the spec's table (the browser was about to remove the widget). The test passes
   with `@pytest.mark.allow_refused_widget_values(reason=...)` and a comment.

Results (every error is "Missing or mismatched snapshots" on macOS unless noted):

- **Fragments** (basics, chat_response, dynamic_containers, dynamic_form,
  key_rerun_fast_reruns_disabled, key_rerun, mixed_execution_flow, multiple_fragments,
  parallel, queue, run_every, nested, effects_with_fragment_interactions): 71 passed,
  1 skipped, 3 errors, 1 failed. The failure and one error were refusal 1; after the fix,
  `st_fragment_queue_test` plus `bidi_components/` (basics, error_handling,
  session_state_interactions): 11 passed, no refusal.
- **Dialogs, navigation, stop, rerun** (st_dialog, st_navigation,
  st_navigation_expanded, st_page_link, multipage_apps/mpa_basics,
  multipage_apps/mpa_v2_transition, multipage_apps_v2/mpa_v2_basics,
  mpa_v2_page_visibility, mpa_v2_initial_load, st_stop, st_rerun, fast_rerun_safety,
  st_empty, st_session_state): 170 passed, 33 errors; one error was refusal 2, which
  passes with the marker.
- **Tabs, forms, URL, chat, reconnects** (st_tabs, st_tabs_selection, st_form,
  st_form_container_association, st_query_params, st_query_params_history,
  st_chat_input, widget_state, widget_state_persistence, widget_state_new_session,
  websocket_reconnects, st_expander_state, st_popover): 174 passed, 1 skipped, 9 errors,
  no refusal.
- **Widgets** (button, checkbox, toggle, selectbox, multiselect, radio, text_input,
  number_input, slider, pills, data_editor_editing, dataframe_selections,
  file_uploader, menu_button, download_button, link_button): 451 passed, 1 skipped,
  43 errors, no refusal.

### Verification

- Unit: `runtime/`, `elements/`, `testing/`, `components/` (`-n 8 --dist loadfile`):
  11,250 passed, 26 skipped; with `web/skills_test.py` before the aggregator fix, 11,513
  passed. Single-process reruns after the last commit: `runtime/scriptrunner/` 141,
  `runtime/agent/` 415, `components/` 347, `testing/` 359 (`-n 2`), all passed.
  `make python-types` passes (ty and mypy).
- Whole `lib/tests` (`-n 8 --dist loadfile`): 15,061 passed, 83 skipped, 45 failed, none
  related: the six `watcher/local_sources_watcher_test.py` failures (path under
  `.claude/`), and 35 `config_test.py`, `delta_generator_test::RunWarningTest::
  test_run_warning_absence`, and `auth_util_test::
  test_provider_token_round_trip_suppresses_auth_warnings`, which pass when their files
  run alone (314 passed).

### Deviations from the plan

1. **A stop the session requested prunes nothing** (`ScriptRunner._stop_requested`). The
   plan prunes on every `premature_stop` after the body started. But `st.stop()` and
   `ScriptRunner.request_stop()` raise the same `StopException`, and with
   `runner.fastReruns` (on by default) `AppSession` stops a running runner, ignores its
   events, and starts a new one for the next message. Pruning in the old runner would
   drop every widget below the interruption point while the browser still shows them,
   racing with the new runner's check of the very message that caused the rerun: a click
   at the bottom of the page during a long run would be refused. The user's stop button
   takes the same path; not pruning there only leaves the set larger than the page. Tech
   spec updated.
2. **The Components v2 aggregator joins `widget_ids_this_run`** (e2e triage 1). The
   alternative, a per-run "registered IDs" set on `SharedRunState` read by the prune,
   costs a lock per registration and a second prune input. The aggregator is the only
   registered ID missing from the set: an audit of all 42 production `register_widget`
   calls found no other (cached-widget replay no longer exists).
3. **`check_client_value`'s `is_rendered` is required**, not defaulted, so a new caller
   cannot skip the gate by omission. 17 test calls changed.
4. **`SessionState.is_widget_rendered`** is new; the plan had the agent read
   `rendered_ids` directly.
5. **Test placement.** The page-change tests run through AppTest, whose runner inherits
   `_run_script`, so `switch_page` takes the real page-change path. The spec said AppTest
   does not exercise this ordering; corrected. `script_runner_rendered_ids_test.py`
   exists as planned, AppTest-driven, and the `ScriptRunner` copy of the early-stop rule
   is tested directly in `script_runner_test.py`.
6. **`_pending_resync` prune** moved into `prune_rendered_widgets` as `&= rendered_ids`
   instead of its own `_is_stale_widget` pass, so it also runs on an early stop.
7. **No changelog file** exists in the repo; the release-note wording is below.

### Open issues

- **The page-change message fires a previous-page trigger** (spec-accepted): it is
  checked against the previous page, so a forged click in it lands, as one message
  earlier would. Pinned by `test_a_button_on_the_previous_page_does_not_fire`.
- **A callback that raises leaves the set as it was**, though the browser then clears
  every element the run did not send (the run sends only the exception). Permissive.
- **Nested fragments** follow `_is_stale_widget`: a parent fragment's rerun does not
  prune a child fragment's widgets that it did not re-render, as for states. Permissive.
- **An element ID computed but never registered** (an exception between
  `compute_and_register_element_id` and `register_widget`) stays rendered if an earlier
  run rendered it. Permissive.
- **The aggregator's derived key** (`"<component key>__events"`) now raises
  `StreamlitWidgetAlreadyInstantiatedError` when app code assigns it after the component
  rendered, like any widget key, and the aggregator's unfired state (`None`) now survives
  stale cleanup and appears in `get_widget_states()` (only the agent's page change reads
  it; it passes as unchanged). Before, such an assignment was accepted at any point.
- **Item 9** (fragment gate) still has `st.stop()` and exceptions skip
  `FragmentStorage.clear()`.
- **CI watch list**: other e2e tests that click a widget their own rerun hides, or race a
  `run_every` fragment, can hit the same accepted race as the dialog test. Triage each
  refusal from the first full CI run: a missing registration (as with the aggregator) is
  a bug, a click on a widget a completed run already hid is the race.

### Release-note wording (proposed)

- "A click or change for a widget the app no longer renders, such as a button behind a
  condition that is now false, in a dialog that closed, after `st.stop()`, or on another
  page, is ignored and runs no callback. A click that reaches the server just after a
  rerun hid the widget, for example a second click on a button in a dialog its first
  click closed, or a click during a `run_every` rerun that removes the button, is ignored
  too: the browser was about to remove the widget."

### Product-spec wording to fix

- **Ranking table, item 3, and the contract**: "registered" includes a widget the app
  replaced later in the same run (`st.empty()`); one sentence keeps "rendered" from being
  read as "visible".
- **Behavior changes, sync races**: add the user's own repeated click (a second click on
  a button whose first click's rerun hid it), and that the page-change message itself
  still accepts the previous page's widgets.
- **Behavior changes**: a Components v2 component's derived trigger key
  (`"<key>__events"`) can no longer be assigned in `st.session_state` after the
  component renders.

## State of Phase 1 (for the reviewer)

All five Phase 1 items are on `feature/server-side-widget-constraints`, stacked on the
spec commit `0b51276980`, not pushed, and not yet run in CI.

| PR | Item | Commits | Top |
| --- | --- | --- | --- |
| A | 1: boundary, integrity, `disabled`, disabled URL rule, parity gate | 8 | `f805a72ff4` |
| B | 2: closed option sets | 6 | `bedec3e929` |
| C | 4: bounds, shapes, formats, length | 6 | `3e0c89cd34` |
| D | 5: `required`, slider rounding, two parity-gate fixes (one frontend) | 8 | `2ae4c40e4b` |
| E | 3: rendered-widget gate, Components v2 aggregator fix | 8 | `394cad2f4f` |

- **What a client value goes through**: once, before callbacks, in order: the wire
  field, readability, unchanged passes, rendered, `disabled`, then the widget's validator
  (options, `max_selections`, bounds, layouts, `max_chars`, `required`). A refusal keeps
  the previous value, runs no callback, re-syncs a rendered widget with `set_value`, and
  is logged without the value. A new session's map is checked at registration. The agent
  API runs the same check and refuses with the constraint named. URL seeding reuses the
  validators to repair or clear, and a disabled bound widget ignores its parameter.
- **Releases** (plan D1): items 1 and 3 must ship in different releases. Item 3 is on
  top, so a release can stop at `2ae4c40e4b`.
- **Before review**: merge `origin/develop` (CI lints the PR merged with develop), run
  the full e2e suite in CI under the parity gate, and triage every refusal. Locally,
  each item ran e2e samples only (see each section). One test carries
  `allow_refused_widget_values` (the dialog close race).
- **Follow-ups**: the URL-binding refactor (its own PR after item 4); item 7, which needs
  a frontend submit gate for required pills and segmented control first (item 5 notes);
  items 6, 8, and 9; the product-spec wording collected under each item; the agent
  spec's unsupported list; and the open issues of items 1–5 and 3.

## Post-merge: `origin/develop` into the branch (done)

Merge commit `73dc5d2fed` (develop → spec branch → this branch; Python protos regenerated).
Not pushed.

| Commit | Subject |
| --- | --- |
| `5f9314ab44` | Pass changed IDs in develop's callback tests |
| `dba46a9c21` | Initialize thread state in two callback tests |
| `66c8616053` | Expect AppTest to drop an unformattable value |
| `c8357b10fa` | Describe server-checked values in the OpenAPI doc |
| `272d96cbfe` | Refuse a change that clears a required selectbox |
| `ec75e0924c` | Align the product spec with Phase 1 as built |
| `4870e3c330` | Say which widget checks the agent spec relies on |

### The 16 post-merge failures

- **4 × `session_state_test.py`** (`test_json_change_callbacks_treat_non_dict_values_as_empty`
  ×2, `test_json_trigger_aggregator_dispatches_each_event_in_a_list`,
  `test_json_trigger_ignores_payload_whose_deserializer_raises_key_error`): develop's
  coverage PR (#17721) added them calling `_call_callbacks()` with no changed IDs, which
  this branch's boundary reports. They now pass `_changed_ids(ss)` and build the session
  with `_session_with`, which also initializes the `FragmentThreadState` the callbacks
  need, so they pass alone. The KeyError test covered develop's `_widget_changed`, which
  this branch deleted; it now goes through `on_script_will_rerun`, where the boundary
  refuses the payload as `unreadable`, and asserts no callback ran and the ID was refused.
  `5f9314ab44`. The two pre-existing order-dependent neighbors
  (`test_per_key_callbacks_only_fire_for_changed_keys`,
  `test_json_trigger_aggregator_routes_to_named_callback`) got the same `_session_with`
  fix and now pass alone (`dba46a9c21`).
- **7 × `widget_writes_test.py`** (`test_values_the_widget_adjusts_are_applied_as_the_app_applies_them`
  ×6, `test_an_out_of_range_number_input_value_resets`): develop's OpenAPI document
  (#17710) described, and these tests pinned, pre-branch agent behavior (reset, truncate,
  cut, keep reversed, `required` browser-only). Items 2, 4, and 5 refuse those values on
  purpose. `protocol.py` (`widget_state`, `value_schema`, `query_params`) and
  `errors.py` (`invalid_value`) now describe the refusals; a bound link is still
  repaired where it can be (sorted range, `max_chars` cut) and dropped otherwise. Five of
  the seven cases were already in item 4's `test_bounds_shapes_and_lengths`; the other
  two (fraction for an INT slider, impossible date `2026-13-45`) joined that table, and
  the two develop tests were removed. `c8357b10fa`.
- **1 × `element_tree_test.py::test_select_slider_rejects_unserializable_value`**:
  expected AppTest to raise "Could not serialize value". Item 2 deviation 7 made
  `SelectSliderSerde.serialize` fall back to `str()`, so the text is sent, refused as
  `not_an_option`, and the value stays (D27). Renamed to
  `test_select_slider_drops_unserializable_value` and asserts that. The `except` in
  `element_tree.SelectSlider._widget_state` is now unreachable from `format_func`.
  `66c8616053`.
- **4 × `app_test_test.py::test_non_dict_seed_raises[*]`**: xdist ordering flake, not
  from this branch or the merge (both tests are in base `0b51276980`).
  `element_tree_test.py::test_short_timeout` raises out of `AppTest._run` after it set
  `Runtime._instance = mock_runtime`, and `_run` restores it only on success, so a
  later `assert Runtime._instance is None` on the same worker fails. Reproduced with
  `pytest element_tree_test.py::test_short_timeout app_test_test.py::test_non_dict_seed_raises`
  (4 failed); passes alone and in three `-n 8` reruns. Not fixed: the fix is a
  `try/finally` in `AppTest._run` (develop code), better as its own PR.

### `st.selectbox` `required` (develop #17676)

Only selectbox gained `required` on develop since `0b51276980` (checked `lib/streamlit/elements`
and `proto/`).

- `SelectboxSerde.required`; `validate`: `None` reads as the default, so it is empty only
  without a default option (`default_option_index is None` or no options), then
  `filled(None, required=...)`. Any label, even blank text, is a selection, because the
  frontend checks `isNullOrUndefined(value)`. A keyed selectbox whose session-state value
  is `None` already gets `index = None`, so the browser's echo stays unchanged.
- **No form exemption**, unlike required pills: develop's frontend registers a form submit
  validator for a required selectbox, so a `clear_on_submit` form never submits it empty.
  `test_a_required_selectbox_in_a_form_cannot_return_to_empty` pins the difference.
- **Links**: no code change. `?key=` for `index=0` clears through the
  `is_empty_url_value and not clearable` rule before the validator; for `index=None` it
  equals the default and is cleared, as item 5 says. URL table row added.
- **Agent**: `null` to a filled required selectbox with `index=None` is `empty_required`;
  `null` to an empty one is a no-op; `null` with a default option resets to it. The
  agent comment "Checked by the browser, not by this interface" is gone. Develop's
  `clearable=index is None and not required` stays.
- **Docstring** `.. note::` rewritten in item 5's wording (develop had "This check runs in
  the user's browser and can be bypassed").
- Develop's `test_selectbox_required_is_exposed_in_app_test` flipped: `set_value(None)`
  after a selection keeps it.
- Tests: serde table (`selectbox_test.py`), forged table, untouched map, new-session
  restore, form test, URL row (`client_value_checks_test.py`), three agent rows
  (`widget_writes_test.py::test_required`). Mutation check: with `required=False` passed
  to the serde, the forged row, the form test, and the AppTest test fail.
- Docs: tech spec item 5 list (selectbox, and a fourth "case that differs"), constraint
  inventory row. The embedded skill docs needed no edit: the merge kept the branch's
  generic "Widget input constraints" section ("a client can't empty a required widget"),
  and `performance.md`'s develop list already names selectbox.

### Product and agent spec

- Product spec (`ec75e0924c`): every item's "Product-spec wording to fix" list, item 3's
  release-note wording (as the "A widget the app no longer renders accepts nothing"
  bullet and the repeated-click race), and selectbox in the item 5 row.
- **"A correct browser notices" changed from four to six cases**: (1) the self-disabling
  button and (2) the disabled bound widget's URL parameter are unchanged; (3) "text past
  `max_chars` from app code or a link" became "values from app code or a link that break
  a constraint" (adds sorted reversed-range links, and cleared three-date range,
  trailing-newline color, empty required, and start-only required range links); new (4) a
  float slider's click at a bound now selects the bound instead of a silent reset; new
  (5) a form keeps its staged values when it remounts (the frontend fix); (6) the sync
  races, now naming the user's own repeated click. Also new: app code sees the
  Components v2 trigger-key change, and the reconnect exception adds an empty value app
  code wrote to a required widget with a non-empty default. The Checklist rows say the
  same, and the "Works on SiS" row now names the frontend fix.
- Agent spec (`4870e3c330`): the "separate layer" paragraph, the "Until #16203" list
  (now JSON type by the agent, the rest by the widget, with bounds/layouts/lengths and
  `required` bullets), the "Everything else shows" paragraph (only a constraint change in
  the run the request caused), two `value_schema` bullets that cited resets, the security
  note, the "Validation only the browser performs" row (item 5 notes' wording), the
  shared-label row (an echo is accepted), and the "Values" follow-up.

### Verification

- The four directories (`runtime/state`, `runtime/agent`, `elements`, `testing`, `-n 8
  -p no:randomly`): 8417 passed after the Task 1 fixes; with selectbox and
  `web/skills_test.py`, 8691 passed, 5 skipped.
- Whole `lib/tests` (`-n 8 -p no:randomly`): 15,300 passed, 83 skipped, 7 failed: the six
  `local_sources_watcher_test.py` failures (path under `.claude/`) and
  `delta_generator_test.py::RunWarningTest::test_run_warning_absence`, which passes with
  its file alone (123 passed).
- `make python-types` (ty and mypy) passes before every commit.
- Frontend rebuilt with `mise exec node@24 -- make frontend-fast` (no utils or
  component-v2-lib rebuild needed).
- E2E under the parity gate (`-n 4`): selectbox, multiselect, text_input, query_params,
  query_params_history: 140 passed, 15 errors; st_form and widget_state_new_session: 28
  passed, 10 errors. Every error is "Missing or mismatched snapshots" (macOS), and **no
  refusal was logged**. Develop's required-selectbox form (`clear_on_submit=True`) passes.

### Open issues

- **`AppTest._run` leaks the mock `Runtime`** when the run raises (a timeout, as in
  `test_short_timeout`), which makes `test_non_dict_seed_raises` order-dependent under
  xdist. A `try/finally` restoring `Runtime._instance` and `st.secrets` is the fix.
- `element_tree.SelectSlider._widget_state`'s "Could not serialize value" branch is now
  unreachable from `format_func`; it could get a `# pragma: no cover` or go.
- A keyed required selectbox with a default option that app code set to `None` shows
  empty; the browser's echo stays unchanged (the widget's `index` becomes `None`), but a
  reconnect to a new session reads it as the default option (reasoned from the code, not
  tested). Same pattern as item 5's programmatic-empty reconnect.

## QA fixes (done)

Fixes for `work-tmp/qa/server-side-widget-constraints-qa-report.md`, on top of
`4870e3c330`. Not pushed. One commit per fix, each with a test that fails without it.
For issues 1–4 and the slider, that was checked by reverting the fix's source file; the
other issue 5 tests assert the new message or schema.

| Commit | QA issue | Subject |
| --- | --- | --- |
| `ae6acfd0ab` | 1 (High) | Count the first click after a reconnect |
| `d5626646e7` | 2 (Medium) | Leave unchanged agent values out of the rerun |
| `144e11b7d8` | 3 (Low) | Accept a multiselect repeat the held value has |
| `eae0ca663b` | 4 (Low) | Read a pill label as the browser sends it |
| `9a870529b7` | 6 (5a) | Hold agent slider values to the bounds as written |
| `1369c9daba` | 8 (5b) | Name only the number bounds the author set |
| `3fa5071bb3` | 8 (5c, 5d) | Word agent refusals for the widget at hand |
| `aecee0b4c3` | 8 (5e) | Report minItems for a filled required date range |

### Issue 1: the first trigger after a reconnect to a new session

- **Fix** (`session_state.py`): the boundary no longer drops an active trigger without
  metadata. It joins `_unregistered_client_ids`, like a value, and
  `_check_unregistered_client_value` checks it when its widget registers: wire field,
  readability, unchanged (against `deserializer(None)`, so an active trigger always
  differs), `is_rendered=True`, `disabled`, and the validator (menu_button options,
  chat `max_chars`). A trigger whose widget does not register in that run is removed by
  `_remove_stale_widgets` at the end of the run (missing metadata is stale), with no log
  line. A refused trigger sets no `client_value_refused`: a trigger resets anyway.
- **Callbacks: decision.** The trigger's callback does not run; the widget returns the
  trigger (button `True`, form submit with the message's values, menu_button label,
  chat message with its text). This is the nightly's behavior too: callbacks run in
  `on_script_will_rerun`, before the body, and an unregistered entry has no metadata
  then, which is also why values restored on a reconnect fire no `on_change`. Running
  the callback at registration would run it mid-script, after the elements above the
  widget were sent, and a callback that sets an instantiated widget's key would raise
  `StreamlitWidgetAlreadyInstantiatedError`. Documented in the tech spec's "Widgets
  this session never registered" paragraph.
- **Replay capture** now also excludes `_unregistered_client_ids`: otherwise a callback in
  the same message that requests a targeted rerun would replay the unchecked trigger,
  and the overlay skips checks. Such a trigger is then lost, which only a session that
  already registered other widgets can see (not a fresh reconnect).
- **Not reopened:** a forged trigger for a widget the run does not render never
  registers, so it is dropped; one for a disabled widget is refused at registration
  (`disabled`, debug, warning under `global.e2eTest`). A page-change message that also
  carries a forged trigger for a never-registered button on the new page makes that
  button return `True` in the new page's first run without its callback. That gains
  nothing over clicking it one message later, which also runs the callback.
- **Tests:** `session_state_test.py` (the boundary leaves unknown triggers for
  registration; a click counts, no callback, resets at run end; `disabled` and a
  validator refuse at registration; a click whose widget never registers is gone after
  the run; replay capture skips it), `client_value_checks_test.py` (the new-session map
  now returns `clicked=True`; form submit, menu_button, chat as the first interaction,
  and a disabled button, an unknown menu label, and chat past `max_chars` refused; no
  callback in any case), e2e `widget_state_new_session_test.py` (the button click now
  asserts `clicked: True`; new `test_the_first_trigger_after_a_reconnect_lands`: form
  submit and chat message after `disconnectWebsocket()` with TTL 0). Both e2e tests
  fail without the fix.
- **Specs:** tech spec (code sample, the paragraph, replay capture, the dedup sentence,
  Testing bullets), product spec (the reconnect sentence, the sync-races bullet no
  longer calls it a dropped stale click, the SiS checklist row), backend guide.

### Issue 2: echoing a shared label

- **Fix** (`widget_writes.py`): `_check_with_widget` returns `result.changed`, and
  `build_widget_states` leaves a value that is unchanged on the wire out of the
  `WidgetStates` (it still counts for duplicate keys and form checks). The runtime then
  has no label to resolve, so the widget keeps `"a"` and no `on_change` runs. A shared
  label naming another option than the held one is still `ambiguous_option`.
- Side effects checked: every reported value echoed back now sends nothing
  (`test_every_reported_value_is_accepted_and_changes_nothing` asserts no state at all,
  so no reported value differs from the stored one on the wire); `null` to an empty
  widget sends nothing; `accept_new_options` with a shared label held keeps the held
  option (`same_open` reads `"x"`, was `"y"`). A bound widget's echo no longer drops its
  URL parameter in `_query_string_after_edits`, which is right: nothing changed.
- **Tests:** `widget_writes_test.py::test_a_shared_label_names_only_the_held_option`
  (selectbox, radio, pills, select_slider, multiselect: echo sends nothing, holds `"a"`;
  the same label to a widget holding `"b"` is refused), and
  `interaction_integration_test.py::test_sending_back_a_shared_label_keeps_the_held_option`
  (real runtime: no `on_change`, every widget keeps `"a"`). `_check` reads the held
  value when nothing is sent.
- **Docs:** OpenAPI `value` and `widget_state` descriptions, tech spec Agent API
  integration, product spec bullet, agent spec (echo row and the "always legal" line).

### Issue 3: multiselect "Select all" after a repeated default

- **What the browser sends** (`Multiselect.tsx`): "Select all" is
  `[...value, ...optionsToAdd]`, where `optionsToAdd` are the displayed options, and the
  displayed options exclude every selected value (`useMultiselectFiltering`). A normal
  add keeps every held item too (`preservedValues`). Removing a tag removes every
  instance; Backspace removes the last item. So the browser keeps the held repeats and
  never adds one: `default=["a", "a"]` then "Select all" sends `["a", "a", "b", "c"]`.
- **Fix:** `items_of(..., held=...)` lets a label repeat up to
  `max(options sharing it, held count, 1)`. `MultiSelectSerde.validate` takes
  `previous` and passes the label counts of the stored value (only when it repeats a
  label). A forged extra repeat is still `duplicate_items`. Multi pills unchanged: the
  frontend's selection is a set of indices, so a toggle dedupes.
- **Tests:** `widget_checks_test.py::test_items_of` rows, `multiselect_test.py`
  serde test, `client_value_checks_test.py::test_a_repeat_the_held_value_has_is_accepted`
  (accepted and refused rows under `global.e2eTest`), and e2e
  `st_multiselect_test::test_select_all_parameter` (new "select_all repeated default"
  widget, `MULTISELECT_COUNT` 39 → 40). The e2e test fails without the fix with the
  `duplicate_items` refusal.
- **Edge left:** a session-state value that repeats an option (`st.session_state.k =
  ["a", "a"]` with default `[]`) followed by a reconnect to a new session is checked
  against the default at registration, so its repeat is refused as `duplicate_items`
  (warning) and the widget falls back to the default. Same class as programmatic text
  past `max_chars` on a reconnect.

### Issue 4: pill labels with an icon and edge whitespace

- **Preferred fix done** (`button_group.py`): `_browser_label` mirrors
  `getOptionBaseContent` (`` icon ? `${icon} ${content}`.trim() : content ``, with
  `widget_checks.browser_trim`, the ECMAScript set). `_internal_button_group` builds the
  serde's labels, its `format_func`, and `options_format_func` (sync and AppTest) from
  `wire_format_func`, so serialize, deserialize, counts, URL binding, AppTest, and the
  agent's `options` all use the browser's label. The proto's `content`/`content_icon`
  are unchanged, and so are element IDs. The click now selects the option, and a
  session-state value reaches the browser as a label `contentStringsToIndices` matches
  (before, `raw_values` held `"🔥 Fire "`, which the browser could not show selected).
- **Cost:** `extract_leading_icon` costs ~85 µs for an emoji label, so `_browser_label`
  returns early when rebuilding around the first space cannot change the label (no
  whitespace in the first token and no edge whitespace), which is exact
  (`work-tmp/qa-fixes/browser_label_check.py` compares it with the full computation).
  ~0.1 µs on that path.
- **Tests:** `button_group_test.py::test_browser_label_is_what_the_frontend_sends`,
  `client_value_checks_test.py` (clicks on keyed and unkeyed pills, the echo of a
  `"💨 "` default, no refusal under `global.e2eTest`, no re-sync; a session-state value
  sent as `["🔥 Fire"]`), e2e `st_pills_test::test_pills_with_edge_whitespace_labels`
  (fails without the fix with the `not_an_option` refusal).
- **Specs:** tech spec (button group paragraph after the keyed-pills exception),
  product spec (a seventh correct-browser change: such a pill can be selected; the two
  lists that enumerate them).

### Issue 5 items (QA issues 6 and 8)

- **Slider band on the agent path (QA 6), fixed.** `WidgetValidator` gains `exact: bool
  = False`; `check_client_value` passes `exact=compare_wire`, so only the agent API sets
  it. `SliderSerde.validate` then checks `[min_value, max_value]` as written. Every
  validator already took `**_kwargs`. `0.12` for `min_value=0.123` is refused as
  "'rounded' takes values from 0.123 to 1.0, inclusive."; browsers and links keep the
  band.
- **Unbounded `number_input` (QA 8), fixed.** `NumberInputSerde.has_min`/`has_max`
  (from `has_user_min`/`has_user_max`). The `out_of_range` detail names only set bounds
  (`None` for the other), so `-1` for `min_value=0` reads "takes values of at least 0".
  A whole number past a stand-in limit (only an INT input can reach one) is `malformed`
  with `expected` "a whole number up to 9007199254740991, the largest a browser holds
  exactly", which now logs at warning: no correct browser sends it.
- **`required` message (QA 8), fixed.** The reason is added only where the value is not
  plainly empty: non-empty text ("Text of only whitespace is empty.") or a non-empty
  list ("A date range without both ends is empty."). Only a text input refuses
  non-empty text, and only a date range a non-empty list.
- **Datetime bounds (QA 8), fixed.** `_bound_text` writes a `datetime` or `time` to the
  minute unless it has seconds or microseconds (`2026-01-01T00:00`).
- **Required date range `minItems` (QA 8), fixed.** `partial=False` when the range is
  required and currently holds both ends. A required range that is still empty or holds
  its start reports that value, which a request may send back as a no-op, so it keeps
  the partial schema (`test_widget_values_match_their_value_schema` holds).

### Verification

- **QA repros on the final head** (outputs in `work-tmp/qa-fixes/`):
  - Issue 1: `qa_restart_triggers.py` gives `['submitted:Ann']`, `['go_true']`,
    `['mb:Delete']`, `['chat:hi']`, the nightly's results, with 0 refusal lines.
    `qa_restart.py` (93 widgets): the first `btn` click in the new session counts
    (`val=0 -> val=1`), every other value is kept, 0 refusals.
  - Issue 2: `agent/shared_label2.py`: selectbox, radio, pills, select_slider, and
    multiselect keep `"a"` with `callbacks=[]`. `agent/suite.py`: 353 of 356 passed, 0
    schema errors. The three failures are `di_range=[]` and `ni_free max double`, the
    same as the QA baseline, and `ni_req=-1`, which expected the old safe-integer
    message (see follow-ups).
  - Issues 3 and 4: `qa_matrix.py` against a production server under `global.e2eTest`:
    M6 gives `['a', 'a', 'b', 'c']` with `cb=1`, and P5 selects `fire` and then `ice`.
    The full matrix passed 43 of 48. The 5 failures were driver locator timeouts
    (N4, SL1, D4, T2, TX3). `qa_matrix_fixes.py` and a rerun of SL1 then passed all
    of them except D4, whose calendar click timed out after the browser had correctly
    blocked the start-only range. The server logged **0 refusal lines** over the
    whole run.
- **Unit tests**: whole `lib/tests` (`-n 8 -p no:randomly`): 15,366 passed, 83
  skipped, 7 failed. Those are the six `local_sources_watcher_test.py` failures and
  `delta_generator_test::RunWarningTest::test_run_warning_absence`, which passes when
  its file runs alone (123 passed).
- **Types**: `make python-types` (ty and mypy) passes before every commit and at head.
- **E2E under the parity gate** (`-n 4`, the frontend build is unchanged): st_button,
  st_form, st_chat_input, st_menu_button, st_multiselect, st_pills, st_selectbox,
  st_radio, widget_state_new_session, websocket_reconnects. 285 passed, 1 skipped, 33
  errors, every one "Missing or mismatched snapshots" (macOS), and **no refusal
  logged**.

### Follow-ups

- **Out of scope, noted as asked:**
  - Info 1: shared-label widgets (selectbox, radio, select_slider, pills, segmented
    control) flip to the last option with the label on the first unrelated browser
    rerun and fire `on_change`. Pre-existing (nightly too). The agent's page-change
    path still resends `get_widget_states()` and so shares it.
  - QA issue 5: the page-change race in one JS tick refuses page B's whole map
    (spec-accepted race).
  - QA issue 9: the race kinds log at debug level (design D11), so a forging client
    that avoids the structural kinds leaves no trace at the default level. The
    rejection-counter follow-up covers it.
- **From these fixes:**
  - Fire the callback of the first trigger after a reconnect: either the server runs
    once to register the widgets and then reruns with the deferred trigger, or the
    frontend reruns when it reconnects to a new session.
  - A fragment interaction as the first interaction after a reconnect is dropped by
    `AppSession.request_rerun` (`has_fragment` is false in the new session).
    Pre-existing, unrelated to the boundary.
  - QA issue 7 (seconds dropped from agent time and datetime values) was not in the fix
    list; pre-existing.
  - State `minimum`/`maximum`/`maxLength` in `value_schema` (QA recommendation 5).
  - The agent QA suite's `ni_free max double` case expects a refusal for `1.797e308`,
    which is within the unbounded float input's limits; its `ni_req=-1` case expects the
    old safe-integer message. Both are suite expectations, not code issues.

## Review fixes (done)

Fixes for the code review of Phase 1, on top of `11b763b972`. Not pushed. One commit
per finding, each with a test that fails without it, checked by reverting the source
change (or, for the frontend, by breaking it on purpose). Scratch scripts and logs are in
`work-tmp/review-fixes/`.

| Commit | Finding | Subject |
| --- | --- | --- |
| `4f704ed787` | 1 (High) | Cut programmatic chat text to max_chars |
| `cb157bba9a` | 2 (Medium) | Pin a range slider's commit at a rounded bound (not reproducible; test only) |
| `4bb95d3b25` | 3 (Medium) | Keep huge float slider bounds from overflowing |
| `778a93d3ff` | 4 (Medium) | Test that every widget registers a validator |
| `d9b1a3474f` | 5 (Low) | Log text past max_chars at warning level |
| `dce195bcc4` | 6 (Low) | Accept the paired numeric field for number inputs only |
| `75479cebf8` | 7 (Low) | Order a select_slider range by any option a label names |
| `15ec6f5653` | 8 (Low) | Keep the color when transparent is typed |
| `5e2e1ce9fd` | 9 (Low) | Attribute late refusals to the test that caused them |
| `bd9d5d2449` | 10 (docs) | Name what the widget checks leave out |
| `9bb131818d` | 11 (nits) | Clarify the widget check docs and comments |
| `93a4b7b4fa` | 12a | Make the unstaged form remount test able to fail |
| `1e01851c10` | 12b | Annotate the new widget check test methods |
| `2475c349cb` | 13 | Test that max_chars counts alike on both sides |

### 1. Programmatic chat text past `max_chars`

- **Verified**: `ChatInput.tsx`'s `setValue` effect writes `element.value` into the field
  without the `handleChange` length check, and Enter sends it as a new trigger, which
  `ChatInputSerde.validate` refused as `too_long`; `submitChatInput` clears the field, so
  the message was lost.
- **Fix** (`chat.py`): the pushed `chat_input_proto.value` is
  `widget_checks.truncate_utf16(value, max_chars)` when `max_chars` is set. The submit
  then lands cut to the limit, as the old deserializer cut it (now in UTF-16 units).
- **Test**: `client_value_checks_test.py::test_programmatic_chat_text_is_cut_to_max_chars`
  (ASCII, an emoji that does not fit whole, and text within the limit; then the submit is
  accepted with no refusal under `global.e2eTest`). AppTest note: a value written to
  `at.session_state` between runs is compacted before the next run, so it never sets
  `value_changed`; the app writes the chat key itself (`_chat_draft_app`).
- **Specs**: tech spec (the programmatic-writes bullet now says the "kept as written"
  decision holds for text inputs and areas, which echo, and a chat input re-sends as a new
  trigger, so it is cut when pushed; Testing bullet), product spec (a new correct-browser
  behavior change, "eight" then "nine" with finding 8; the checklist row; open question 1
  limited to text inputs and areas).

### 2. Range slider reversed by rounding: not reproducible

- The review predicted `[1.0, 0.9996]` for End on the lower thumb of
  `st.slider("r", 0.0, 0.9996, (0.0, 0.9996), step=0.1)`. React Aria's `useSliderState`
  snaps every prop value when it renders (`restrictValues`), so the upper thumb is already
  `1.0` and End commits `[1.0, 1.0]`; Home on the upper thumb of `(0.123, 0.5)` commits
  `[0.12, 0.12]`. Recorded in a throwaway vitest (`zzRecordRange.test.tsx.txt`), and an
  e2e range case passed on chromium, firefox, and webkit **without** any validator change.
  A thumb's own snap is bounded by its neighbor's already-rounded value, so a reversed pair
  never leaves the browser.
- **No validator change.** The serde table pins the real commits (`[1.0, 1.0]`,
  `[0.12, 0.12]`), and `st_slider_test::test_bounds_the_browser_rounds_read_as_the_bounds`
  presses End on a range's lower thumb, so the parity gate catches a React Aria change
  that would send the ends reversed. `NUM_SLIDER_WIDGETS` 44 → 45.

### 3. Huge float slider bounds

- **Verified**: `st.slider("x", 0.0, 1e306, 0.5, step=0.5)` raised `OverflowError` in
  `_round_to_precision` (`math.floor(inf)`), read for the default on every run.
- **Fix**: `_round_to_precision` returns a non-finite scaled value as is (as JavaScript
  does), and `_browser_bounds` returns `(min_value, max_value)` when the step quotient,
  `low`, or `high` is not finite.
- **Tests**: `test_browser_bounds` rows (`0..1e306`, `-1e308..1e308`) and
  `SliderEdgeCasesTest::test_huge_float_bounds_render`.

### 4. Validator coverage test

- **Mechanism**: static. `validator_coverage_test.py` walks every `register_widget` call
  in `lib/streamlit` outside `runtime/state/` with `ast`, keyed by
  `<module>::<qualified function>`, and fails for a call with no `validator=` or a literal
  `None` unless `_WITHOUT_VALIDATOR` lists the function with the reason. A staleness test
  fails for a listed function that no longer registers without one, and a sanity test
  checks the walk finds `selectbox` and `tabs`. Chosen over running the element mocks,
  because the mocks miss Components v1/v2, `ButtonColumn`, an opened dialog, and the form
  submit button (proxied by a text input).
- **Listed**: checkbox/toggle, the three buttons and the dialog (triggers), expander and
  popover (open state), Components v1 and v2 (no constraints), data editor (item 6),
  `ButtonColumn` (item 8), dataframe/Vega/Plotly/ECharts/pydeck selections (items 8, 12),
  file/camera/audio uploads (item 11).
- Fails when `color_picker` drops `validator=` (checked). Tech spec and
  `wiki/new-feature-guide.md` point at it.

### 5. `too_long` is a warning kind

- `max_chars` is in `key_as_main_identity` for `text_input`, `text_area`, and
  `chat_input`, so no rerun lowers it under the same ID; after fix 1 a correct browser
  never sends `too_long`. Removed from `_RACE_KINDS`, explanation reworded as asked, tech
  spec log-level paragraph updated. One case still logs it: a reconnect to a new session
  that sends back programmatic text past `max_chars` (as a repeated multiselect value
  logs `duplicate_items`); the spec now says so.

### 6. Numeric pairs only where the frontend sends them

- **Verified**: a forged `int_array_value` for a slider was accepted and cached with
  `wire_field="int_array_value"`; `get_widget_states()` then raised `TypeError` (the
  serializer writes floats). A `double_value` page reached the app as `3.0`.
- **Fix**: `_DEFAULT_FIELDS` is now `{value_type}` only. `st.number_input` passes
  `accepted_value_fields={"double_value", "int_value"}` for **both** data types, not only
  INT: `key_as_main_identity=True`, so a keyed input that switches INT → FLOAT keeps its
  ID and the browser can still hold an `int_value` for it, which INT-only would refuse at
  warning level. The ±2^53 check applies to any listed numeric field other than
  `value_type` (`_NUMERIC_FIELDS`). Pagination accepts only `int_value` (what its
  frontend, AppTest, and the agent send), so a double page is `wrong_type`, and its
  validator dropped the now-dead `whole_number`. The plan's audit (section 4, mismatch 4)
  kept `int_array_value` for sliders "as the lossless pair"; that is what this undoes.
- **Tests**: `widget_checks_test` (listed fields interchangeable within ±2^53; an unlisted
  pair is `wrong_type`), `client_value_checks_test` (refused rows for `page` 3.0 and a
  slider int array; `test_a_numeric_field_the_frontend_never_sends_is_refused` asserts
  `get_widget_states()` serializes).
- **Docs**: `widgets.py` and `common.py` docstrings, tech spec check 1 and item 4,
  `backend.md`, the `number_input` comment that cited the blanket pair.

### 7. `st.select_slider` with a shared label

- **Verified**: options `jan1 feb1 mar1 jan2` with `format_func=lambda o: o[:3]` and
  default `(jan1, mar1)`: the browser's own mount echo `["jan", "mar"]` was refused as
  `bad_shape` at warning level ("jan" resolves to index 3).
- **Fix**: "accept any ordered assignment": a range is ordered if
  `min(indexes of the low label) <= max(indexes of the high label)`, with a lazily built
  `_label_indexes`. Stricter than skipping the order check: `["c", "X"]` and `["X", "b"]`
  are still refused. The value still resolves as before, to `(mar1, jan2)` (QA Info 1).
- **Tests**: serde table rows, `test_select_slider_serde_validate_orders_a_shared_label_by_any_option`,
  `client_value_checks_test::test_a_shared_label_at_a_range_end_is_accepted`.

### 8. Color picker `transparent`

- **Verified** in react-color 2.19.3: `ChromeFields.handleChange` passes a hex that
  `isValidHex` accepts, which includes `"transparent"`, and `toState` reports
  `hex: "transparent"`; `BaseColorPicker` committed it on close. The vitest reproduced it
  before the fix.
- **Fix**: `onColorChange` ignores `color.hex === "transparent"` and keeps the previous
  color. The server refusal stays. Named colors such as `red` already convert to hex.
- This is a correct-browser behavior change (the app used to receive `"transparent"`),
  so the product spec lists it ("nine") and the checklist names two frontend fixes.

### 9. Parity gate attribution

- `_PreviousTest` records the last test's node ID and marker. A refusal logged before a
  test starts belongs to the previous test: dropped if it was marked, otherwise reported,
  naming that test, even when the current test is marked. Refusals during a test follow
  its own marker. `app_server` teardown applies the same rule.
- **Regression check**: no harness tests the conftest, so `gate_sim.py` drives the fixture
  with fake servers. Old gate: a marked test's late refusal failed the next test, and an
  unmarked test's late refusal passed behind a marked one. New gate: both attributed
  correctly. Not committed as a test.

### 10–12. Docs, nits, test gaps

- `protocol.py`: seconds are dropped by `st.datetime_input`, and by `st.time_input` unless
  `step` is not a whole number of minutes. `session-state.md` (280 lines): custom component
  values and uploads (contents, reported MIME type, per-widget `max_upload_size`; only the
  extension against `type` and `server.maxUploadSize` are checked).
- Nits applied as proposed for `widget_checks.py`; the others written fresh:
  `session_state.py` (split sentence), `number_input.py` (which inputs reach a stand-in
  bound), `widget_writes.py` (sub-bullets).
- `useBasicWidgetState.test.ts`: the unstaged case mounts with an empty manager and a
  default, and fails when the hook writes nothing (checked). 16 test methods got
  `-> None` (found with an `ast` walk over the branch's added lines). The branch's e2e test
  functions keep their neighbors' convention of no return annotation.

### 13. `max_chars` parity

- Python `_MAX_CHARS_PARITY` (`widget_checks_test.py`) and `MAX_CHARS_PARITY` in
  `useOnInputChange.test.ts` and `ChatInput.test.tsx`: ASCII, CJK, three astral emoji,
  combining marks, a ZWJ family, a flag, line breaks, and a mixed string. Each side accepts
  the string at its UTF-16 length and refuses it one unit shorter; the comments point at
  each other. A code-point count in the frontend fails 8 vitest rows (checked).
- E2E (`e2e_playwright/shared/input_utils.py` holds the strings and `code_points`): a
  `max_chars=8` text input, text area, and chat input; the apps write the code points, so
  a hidden combining mark or joiner shows. Fill (and `press_sequentially` for one string),
  commit, assert the code points; then one unit past is blocked and the value is
  unchanged. A server that counts UTF-8 bytes fails the text input test through the
  parity gate (checked). `TEXT_INPUT_ELEMENTS` 47 → 48, `NUM_TEXT_AREAS` 32 → 33.

### 14. External test: not marked

The reconnect behavior hits the skill's category 3 (session transport), but
`widget_state_new_session_test.py` does not fit the `external_test` conventions:

- It needs `--server.disconnectedSessionTTL 0` from `app_server_extra_args`. On a host,
  a reconnect resumes the same session unless the deployment sets that option.
- It proves a new session with `GET /_stcore/metrics?families=session_events`, which a
  hosting proxy may not expose.
- It drives `window.streamlitDebug.disconnectWebsocket()` and its locators through
  `Page`, not `app_target`, so in external host (iframe) mode it would act on the host
  page.

An external variant needs `app_target`, a frame-scoped disconnect, and an assertion that
does not read the metrics, against a deployment with a short TTL.

### Verification

- **Unit tests**: whole `lib/tests` (`-n 8 -p no:randomly`): 15,396 passed, 83 skipped,
  8 failed: the six `local_sources_watcher_test.py` failures, and
  `delta_generator_test::RunWarningTest::test_run_warning_absence` and
  `streamlit_test::test_importtime_median_under_threshold`, which pass alone (123 and 1
  passed).
- **Types**: `make python-types` and `mise exec node@24 -- make frontend-types` pass at
  head and before every commit. oxfmt, oxlint, and eslint pass on each changed TS file.
- **Vitest**: BaseColorPicker, ColorPicker, useBasicWidgetState, useOnInputChange,
  ChatInput, TextInput, TextArea: 410 passed.
- **E2E under the parity gate**, frontend rebuilt (`mise exec node@24 -- make
  frontend-fast`), chromium, `-n 4`: text_input, text_area, chat_input, slider,
  select_slider, color_picker, pagination, number_input, widget_state_new_session: 279
  passed, 1 skipped, 33 errors, every one "Missing or mismatched snapshots" at teardown
  (macOS), and **no refusal logged**. The new count asserts pass.
- **Three browsers**: the three `max_chars` parity tests and the slider rounding test
  passed on chromium, firefox, and webkit (3 + 3 + 3 + 3).
