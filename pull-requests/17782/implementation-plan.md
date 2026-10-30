# Implementation plan: server-side widget constraints, Phase 1

Plan for items 1 to 5 of the ranked delivery plan in
`specs/2026-10-28-server-side-widget-constraints/` (`product-spec.md`, `tech-spec.md`,
`constraint-inventory.md`). The tech spec is the authoritative mechanism. Everything
below was checked against the code on `feature/server-side-widget-constraints`, which is
`develop` plus the three spec files. Line numbers refer to that tree.

Decisions on the two open questions, taken as the specs propose:

- **Product open question 1:** programmatic text past `max_chars` stays as written. No
  truncation at registration.
- **Tech open question 1:** each deserializer stops replacing refused values. URL seeding
  takes over today's fallback and truncation through `validate`.

**The URL-binding refactor is not in this plan.** The product spec ranks it as "A
URL-binding refactor follows item 4, as its own behavior-preserving PR", outside the
numbered items. The tech spec says "It should be its own PR, so a regression is easy to
bisect." Phase 1 contains only what items 2 and 4 require of the URL path: seeding calls
`validate` where a deserializer used to fall back or truncate, and repairs what
deserializers repaired before. The refactor removes `formatted_options`,
`max_array_length`, and `allow_url_duplicates` from `WidgetMetadata` and moves
`_sanitize_url_array` onto violation details. It should follow item 4 as a separate PR,
which also makes it a clean bisect point. The `disabled` rule for URL parameters *is* in
this plan, in item 1, because the tech spec places it there ("This rule is part of item 1
… and not of the URL-binding refactor").

---

## 1. Requirements per item

### Item 1: boundary check, protocol integrity, `disabled`

- **One check at the boundary.** Every client `WidgetState` is checked in
  `SessionState.on_script_will_rerun`, after `set_widgets_from_proto` and before any
  callback. Browser states are checked only after history navigation has omitted the
  URL-bound values. Each check runs against the metadata of the run that rendered the
  widget, which is the metadata stored at that moment.
- **Order of checks** in `widget_checks.check_client_value`; the first violation wins:
  1. wire field (`wrong_type`)
  2. readable (`unreadable`)
  3. unchanged passes
  4. rendered (`not_rendered`, item 3)
  5. `disabled`
  6. `metadata.validator` (items 2, 4, 5)

  It never raises. A validator that raises is logged at warning level and refuses the
  value as `unreadable`.
- **Wire fields** come from what the frontend sends (audit in section 4), not from the
  registered `value_type`. These are always accepted:
  - Lossless numeric pairs: `int_value` with `double_value`, and the int and double
    array fields, within ±2^53.
  - For Components v1, `bytes_value` and `arrow_value` besides `json_value`.
  - An empty `WidgetState`, with no value field set, which means "cleared" (see section 4).

  `WStates.__getitem__` stops overwriting `metadata.value_type`. The field that actually
  arrived is kept on the cached `Value`, and `get_serialized` reads it from there.
- **Readability.** Unpacking (`json.loads`) and the shown run's deserializer run inside
  one `try`. Any exception refuses the value, including `StreamlitAPIException` from
  `enforce_filename_restriction`. The result is cached as the `Value`, so the value is
  deserialized once.
- **Unchanged passes.** The deserialized value is compared with `_old_state`. This
  comparison replaces `_widget_changed`, and `_call_callbacks` takes the changed IDs from
  it. An active trigger always differs.
- **A rejected value is dropped** from `_new_widget_state`; `_old_state` keeps the previous
  value. No callback runs. Rendered, non-trigger widgets are re-synced: they go into
  `_pending_resync`, and `register_widget` sets `value_changed` unless a programmatic
  value takes over.
- **IDs with no metadata** skip the boundary, as when a browser reconnects to a new
  session.
  - An active trigger with no metadata is dropped at the boundary.
  - Any other value is checked when its widget registers, with checks 1, 2, 3, 5, and 6
    against this run's metadata. Check 3 compares it with the default.
  - At registration, `ambiguous_option` is accepted, and any other violation drops the
    value. The drop clears `incoming_serialized_value(s)` and re-syncs.
- **Replay capture** takes the last entry per ID and filters out `_rejected_client_values`.
- **Logging never includes the value.**
  - Debug level for violations a correct browser can cause: `not_rendered`, and the
    option and bound kinds.
  - Warning level otherwise, once per widget per session. The dedup set holds only IDs
    with metadata.
- **`disabled` consolidation.** The `disabled` decision moves to the boundary, against
  the metadata the client saw. Removed:
  - the registration-time discard, apart from the registration check above
  - the two `_call_callbacks` skips

  Effects:
  - A self-disabling button returns `True` in the run its click caused.
  - A widget that was disabled when shown and is enabled during the run is still refused.
- **A disabled bound widget ignores its URL parameter** on initial load and on
  back/forward navigation. It keeps its default or previous value. The server corrects
  or removes the parameter with its own forward message (`set_corrected_value` /
  `remove_param`). Agent `query_params` on navigation can no longer set it.
- **Agent API.** `build_widget_states` calls `check_client_value` after encoding. Wire
  comparison is the stricter check 3. Violations map to agent codes. `_check_readable`
  is deleted.
- **Rollout mitigations, from item 1:**
  - the e2e parity gate: every rejection is logged at warning level under
    `global.e2eTest`, and any rejection fails the e2e test
  - the per-widget audit of the wire fields the frontend sends (section 4)

### Item 2: closed option sets

- Validators on the serdes of:
  - `selectbox`, `radio`, `multiselect`
  - `select_slider` (the options part)
  - `pills` and `segmented_control` (`button_group`)
  - `feedback`
  - `st.tabs` (`_TabsSerde` gains the tab labels)
- Plan addition: `menu_button`, see decision D6.
- Shared helpers `one_of(labels, value, accept_new)` and
  `items_of(labels, values, max_items, unique, accept_new)`. Label counts are a lazy
  `Counter` per serde (`cached_property`).
- Kinds: `not_an_option`, `too_many_items`, `duplicate_items`, `ambiguous_option`.
  - `ambiguous_option` is reported only when the value has no other violation. The
    boundary and registration accept it; the agent API refuses it.
  - A shared label repeated at most as often as options share it is `ambiguous_option`,
    not `duplicate_items`. This covers "Select all".
  - With `accept_new_options`, any non-empty label is legal. `max_items` and `unique`
    still apply.
- `st.multiselect` no longer raises `StreamlitSelectionCountExceedsMaxError` for client
  values. It still raises for the author's `default` or a session-state value.
- **Deserializers stop replacing refused values.**
  - `select_slider` passes an unknown label through as the label, as `selectbox` does.
  - `button_group` stops dropping and falling back for unknown labels.
  - `feedback` stops resetting an out-of-range index.
  - `menu_button` keeps mapping an unknown label to `None` (decision D6).
- **URL seeding calls `validate`** on `serializer(deserializer(parsed))`. It repairs what
  deserializers repaired:
  - An unknown `select_slider` label falls back to that position's default.
  - Anything else that violates clears the parameter. `ambiguous_option` is accepted.
- **Agent API.**
  - Deleted: `_validate_options`, and the `max_selections` half of
    `ElementState.max_items`.
  - `ElementState.options` stays, but only for encoding numbers and error listings
    (decision D17).
  - `max_selections` is refused instead of raised.
  - Violation details list the options (`_list_options`).

### Item 3: rendered-widget gate

- `WStates.rendered_ids` holds the widgets registered by the latest run that covered
  them. A full run covers every widget; a fragment run covers only its fragment's
  widgets.
- **Added** by `register_widget`. Only registration adds an ID.
- **Pruned**, never replaced:
  - by `_remove_stale_widgets`, using `_is_stale_widget`'s fragment scoping
  - on `st.stop()` or an uncaught exception, when the script started
  - **not** pruned when `remove_stale_widgets=False`
- The page-change call at `script_runner.py:694` prunes rendered IDs against the client's
  IDs and adds none.
- Check 4 refuses `not_rendered`, logged at debug level.
- `_pending_resync` holds only rendered IDs and is pruned together with `rendered_ids`.
- Agent API: `not_rendered` maps to `not_on_page`; the snapshot check answers first.

### Item 4: bounds, shapes, formats, length

- **Validators:**
  - `number_input`: finite, within `min`/`max`; `INT` only whole numbers.
  - `slider`: bounds, fixed item count, ordered range; `INT` only whole numbers.
  - `select_slider` range: count and order.
  - `date_input`:
    - ISO `YYYY-MM-DD`, within bounds
    - at most 2 items, ordered; an empty or start-only range is allowed
  - `datetime_input`: `YYYY-MM-DDTHH:MM`, within bounds.
  - `time_input`: `HH:MM`, or `HH:MM:SS` for any `step`.
  - `color_picker`: `#rgb` or `#rrggbb` in either case, checked with `fullmatch`.
  - `pagination`: an integer in `1..num_pages`.
  - `feedback`: `""` or an index in range.
  - Text and chat inputs: `max_chars`, counted in UTF-16 code units; `0` means no limit.
- Kinds: `out_of_range`, `bad_shape`, `malformed`, `too_long`.
- **Deserializers keep their conversions and stop replacing.**
  - Kept: `int()`, sorting.
  - Removed: bounds fallback and format fallback.
  - The text serdes drop the `max_chars` slice (see decision D9 on defaults).
  - The legacy `YYYY/MM/DD` and `YYYY/MM/DD, HH:MM` layouts are still read for URL values.
- **URL seeding** truncates text to `max_chars` in UTF-16 code units without splitting a
  character. `?n=2.9` still seeds `2`. Out-of-range values still clear the parameter. A
  repaired value equal to the default still clears it.
- **Agent API.** Deleted:
  - the range half of `max_items`
  - the docstring rule that "constraints a widget owns are left to the widget"

  A silent reset or truncation becomes `invalid_value` naming the bound, for example
  `2.5` sent to an `INT` input.

### Item 5: `required` per field

- A required widget may not *change* to empty. An unchanged value passes check 3, so an
  empty default is never refused.
- **Emptiness:** `None`, `[]`, `()`, or whitespace-only text, using the ECMAScript
  `trim()` set.
  - An unset value reads as the default, so it is empty only when the default is empty.
  - `date_input`: `[]` is empty even with a default, and a required range with only a
    start date is empty.
- **Widgets with `required`:** `text_input`, `text_area`, `number_input`, `date_input`,
  `time_input`, `datetime_input`, and single-mode `pills` / `segmented_control`. The
  serde inventory confirmed this list.
- Kind: `empty_required`.
- **Agent API.** `null` to an empty widget is a no-op. Empty forms are normalized in the
  wire comparison: a missing field equals an empty array.
- **Docs:** the `required` docstring notes are updated (decision D14).

---

## 2. Existing patterns and code locations

### State layer (`lib/streamlit/runtime/state/`)

**`session_state.py`, `WStates` and value types**

| What | Where |
| --- | --- |
| `Value` and `Serialized`: frozen, slotted dataclasses | `:140-154` |
| `WStates` | `:157-346` |
| `WStates.__getitem__`: deserializes lazily, then overwrites `value_type` | `:170-207`, overwrite at `:198-204` |
| `WStates.set_widget_from_proto` | `:240` |
| `WStates.remove_stale_widgets` | `:252` |
| `WStates.get_serialized`: uses `metadata.value_type` | `:268-314`, at `:293` |
| `WStates.call_callback` | `:324` |

**`session_state.py`, `SessionState`**

| What | Where |
| --- | --- |
| `_sanitize_url_array`: URL-only filter, dedupe, truncate | `:101-137` |
| `SessionState` fields | `:644-678` |
| `_current_interaction_widget_states`, the raw message kept for replay capture | `:676` |
| `_compact_state`: catches only `KeyError` | `:684-697` |
| `SessionState.clear()`, called on a clear-cache request (`app_session.py:1401`) | `:699` |
| `set_widgets_from_proto`: size limit only | `:871-878` |
| `on_script_will_rerun` | `:880-931` |
| `_call_callbacks` | `:933-1077` |
| Path 1 loop, with the disabled skip | `:956-967`, skip at `:960` |
| Path 2 loop over every state, with the disabled skip | `:977-992`, skip at `:981` |
| `_omit_query_bound_widget_states` | `:1141` |
| `_filter_active_trigger_widget_states`: replay capture source, no dedupe | `:1159-1174` |
| `_overlay_replay_trigger_states` | `:1176` |
| `_capture_replay_trigger_values` | `:1201` |
| Replay capture call site | `:1042-1061` |
| `_dispatch_trigger_callbacks` | `:1217` |
| `_dispatch_json_change_callbacks`: Components v2 per-key diff | `:1286` |
| `_widget_changed` | `:1345-1352` |
| `on_script_finished` | `:1354-1382` |
| `_reset_triggers`: uses `metadata.value_type` | `:1384-1400` |
| `_remove_stale_widgets` | `:1402-1511` |
| `_is_stale_widget` | `:2085-2099` |

**`session_state.py`, `register_widget` and URL binding**

| What | Where |
| --- | --- |
| `register_widget` | `:1591-1827` |
| Captures `incoming_serialized_value(s)` | `:1610-1625` |
| URL binding | `:1632-1648` |
| `persist_state` | `:1650-1668` |
| The #16209 disabled discard | `:1670-1696` |
| First-registration default | `:1698-1707` |
| URL sync after resolution | `:1715-1767` |
| `widget_value_changed` | `:1814-1820` |
| `_handle_query_param_binding`: disabled exemption at `:1868` | `:1829-1898` |
| `_seed_widget_from_url`: default-equality check, membership check, array sanitize, `except (ValueError, TypeError, IndexError)` | `:1900-2003`, at `:1936`, `:1956`, `:1968`, `:1996` |
| `_clear_url_param` (`remove_param`) | `:2005` |
| `_auto_correct_url_if_needed` | `:2009` |

**`common.py`**

| What | Where |
| --- | --- |
| `ValueFieldName` | `:104-118` |
| `unpack_widget_state_value` | `:125-139` |
| `WidgetMetadata` | `:149-224` |
| `formatted_options` | `:189-194` |
| `clearable` | `:196-203` |
| `max_array_length` | `:205-209` |
| `allow_url_duplicates` | `:211-217` |
| `disabled` | `:219-224` |
| `RegisterWidgetResult` | `:230-279` |

**`widgets.py`**

| What | Where |
| --- | --- |
| `register_widget` | `:47-218` |
| Docstring: the "best-effort guess" `value_type` | `:91-98` |
| Docstring: `disabled` | `:127-132` |
| `WidgetMetadata(...)` construction | `:199-217` |
| `register_widget_from_metadata` | `:221-241` |

**Elsewhere in the state layer**

| What | Where |
| --- | --- |
| `query_params.py`: `parse_url_param`; `int_value` falls back to the raw string | `:189-281`, fallback at `:241-244` |
| `query_params.py`: `remove_param` | `:650` |
| `query_params.py`: `discard_param_no_forward_msg` | `:673` |
| `query_params.py`: `get_initial_value` | `:710` |
| `query_params.py`: `stored_param_matches_corrected_value` | `:732` |
| `query_params.py`: `set_corrected_value` | `:745` |
| `safe_session_state.py`: lock wrappers | `:60-90` |
| `scriptrunner_utils/script_requests.py`: `_coalesce_widget_states` | `:128-185` |
| `scriptrunner_utils/script_requests.py`: `_TRIGGER_PROTO_FIELDS` | `:188` |
| `scriptrunner_utils/script_requests.py`: `_has_active_trigger_value` | `:198` |

### Script runners

| What | Where |
| --- | --- |
| Page-change `on_script_finished(widget_ids)`, with IDs from `rerun_data.widget_states` | `script_runner.py:660-694` |
| `on_script_will_rerun` call | `script_runner.py:797` |
| `exec_func_with_error_handling` | `script_runner.py:947` |
| `_on_script_finished` | `script_runner.py:992-1012` |
| `if not premature_stop:` | `script_runner.py:1001` |
| `remove_stale_widgets=(ctx.has_script_started and event != SCRIPT_STOPPED_FOR_RERUN)` | `script_runner.py:1008` |
| `premature_stop` is True for `StopException`, `FragmentHandledException`, and an uncaught `Exception` | `exec_code.py:136-170` |
| AppTest's copy of the gate, which must stay in sync | `testing/v1/local_script_runner.py:208-220` |
| Element ID registration into `widget_ids_this_run` | `elements/lib/utils.py:170-203` |

### Agent API

| What | Where |
| --- | --- |
| `build_widget_states` | `widget_writes.py:286-448` |
| Its check order | `_require_actionable` → `_check_json_type` → `_validate_options` → `_iso_text_to_wire` → `_temporal_to_wire` → `_encode` → `_check_readable` |
| `_validate_options` call | `widget_writes.py:366` |
| `_check_readable` call | `widget_writes.py:385` |
| Module docstring rule "Constraints a widget owns are left to the widget" | `widget_writes.py:41-45` |
| `_check_json_type`, with the `max_items` check | `widget_writes.py:545-600`, check at `:578-583` |
| `_validate_options` | `widget_writes.py:615-651` |
| `_check_readable` | `widget_writes.py:654-669` |
| `_encode` | `widget_writes.py:827-898` |
| `_encode_trigger`, with menu_button options at `:940` and the chat "required is not enforced" comment at `:957` | `widget_writes.py:901-963` |
| `_as_string`: a number only if it names an option | `widget_writes.py:990-999` |
| `ElementState.options`, `max_items`, `schema_type`, `clearable` | `snapshot.py:65-113` |
| Options populated from `choices`, `options`, `accept_new_options` | `snapshot.py:373-386` |
| `_max_items` | `snapshot.py:466-477` |
| `_validate_in_worker` | `interaction.py:1065-1096` |
| `_widget_states_for_page_change`, which uses `session_state.get_widget_states()` | `interaction.py:1376-1395` |
| `_query_string_after_edits` | `interaction.py:1341` |

### Prior art: #16209 (`113da4ba8e`)

- It added `WidgetMetadata.disabled` and threaded `register_widget(..., disabled=...)`
  through 22 widget modules.
- It added the register-time discard (`session_state.py:1670-1696`) and the callback
  skips (`:960`, `:981`).
- It added the URL exemption (`:1868`, `url_binding_resolved`).
- About 412 lines of tests in `session_state_test.py` cover:
  - discard, keyed and keyless
  - the enabled control
  - the first-run default
  - programmatic precedence
  - suppression of single and multiple callbacks
  - AppTest checkbox and button
- It also updated:
  - `.claude/skills/understanding-streamlit-architecture/references/backend.md:167`
  - `lib/streamlit/.agents/skills/developing-with-streamlit/references/session-state.md:83-97`

  Both docs must be updated again: item 1 for `disabled`, and item 5 or the final item
  for the "constraints are mostly client-side" section.

### Observed today, reproduced with `AppTest`

- **Self-disabling button.** It returns `False` after firing its callback:
  `ret=False calls=1`.
- **Hidden button.** A forged trigger for a button the app has since hidden fires its
  callback: `hcalls=1`.
- **Map resent to a fresh session** (a trigger, an unknown selectbox label, and text
  past `max_chars`):
  - the button returns `True` without its callback
  - the selectbox resets to `'a'`
  - the text is truncated to `'abc'`
  - no callback fires
- **Text past `max_chars` in the same session.** It is truncated, and `on_change` fires.

---

## 3. Commit-by-commit order

### Stack layout and releases

Every commit belongs to exactly one item, and the items stack in this order:

| PR in the stack | Item | Commits | Est. lines (prod + tests) |
| --- | --- | --- | --- |
| A | 1: boundary, integrity, `disabled`, URL rule, parity gate | 1.1–1.7 | ~650 + ~900 |
| B | 2: closed option sets | 2.1–2.4 | ~380 + ~550 |
| C | 4: bounds, shapes, formats, length | 4.1–4.6 | ~520 + ~700 |
| D | 5: `required` per field | 5.1–5.3 | ~170 + ~320 |
| E | 3: rendered-widget gate | 3.1–3.3 | ~150 + ~380 |

This is **1 → 2 → 4 → 5 → 3**, not the spec's ranking order (decision D1).

- Item 3 is the one with a real race behavior change, and the Rollout requires it in a
  different release from item 1.
- Items 2, 4, and 5 depend on item 1 only. Item 3 depends on item 1 only, and touches
  `rendered_ids`, the script runners, and one check in `widget_checks`.
- With item 3 at the top of the stack, it can be held for the next release without
  rebasing anything.

**Proposed releases**

- **Release N:** A (+ B), since items 1 and 2 are "Low–Med" and "Low" risk.
- **Release N+1:** C, D, and E. Or C and D in N, and E alone in N+1.
- Item 7 comes later anyway.

The URL-binding refactor PR goes after C, between C and D or after E. It is not part of
this plan.

The spec's ranking order 1 → 2 → 3 → 4 → 5 also works. Items 4 and 5 then sit on top of
item 3, and holding item 3 back needs a rebase. The conflicts are small, limited to the
`check_client_value` signature and the agent mapping table.

### PR A, item 1: boundary check and protocol integrity

#### Commit 1.1: Add `widget_checks` and the `WidgetMetadata.validator` hook

**New file `lib/streamlit/runtime/state/widget_checks.py`:**

```python
ViolationKind: TypeAlias = Literal[
    "wrong_type", "unreadable", "disabled",
    # item 2: "not_an_option", "too_many_items", "duplicate_items", "ambiguous_option"
    # item 3: "not_rendered"
    # item 4: "out_of_range", "bad_shape", "malformed", "too_long"
    # item 5: "empty_required"
]

class Violation(NamedTuple):
    kind: ViolationKind
    # Facts that explain the refusal, never the sent value. Read-only shared default.
    detail: Mapping[str, Any] = MappingProxyType({})

class CheckResult(NamedTuple):
    violation: Violation | None
    value: Any = None          # deserialized value once readable
    partial: Any = None        # item 6; always None in Phase 1
    changed: bool = False      # always False for a refused value

def accepted_value_fields(metadata: WidgetMetadata[Any]) -> frozenset[ValueFieldName]
def check_client_value(
    state: WidgetStateProto,
    *,
    metadata: WidgetMetadata[Any],
    previous: Any,
    is_rendered: bool = True,                     # item 3 starts passing it
    stored_state: WidgetStateProto | None = None, # agent: compare wire, not value
    has_stored_value: bool = True,                # agent: False means "no stored value"
) -> CheckResult
def log_violation(widget_id: str, violation: Violation, *, warned: set[str]) -> None
```

**Private helpers in `widget_checks.py`:**

- `_DEFAULT_FIELDS: Final[Mapping[ValueFieldName, frozenset[ValueFieldName]]]` maps
  each `value_type` to its accepted set. `double_value` and `int_value` accept each
  other, and so do the two numeric array fields.
- `_within_double_precision(state) -> bool` checks ±2^53 for a cross-type numeric field
  and for each array item.
- `_unchanged(value, previous) -> bool` wraps `!=` in a `try`. An exception counts as
  changed.
- `_wire_equal(sent, stored) -> bool` serves the agent mode. Before comparing, it
  normalizes empty forms: a missing field and an empty array are equal.
- `_RACE_KINDS: Final[frozenset[ViolationKind]]` is the set logged at debug level
  (decision D11).
- `_MARKER: Final = "Refused a client value for widget"` is the text the parity gate
  greps for.

**`check_client_value` body**

- **Check 1.**
  - `field = state.WhichOneof("value")`. `None` is always accepted: it is the cleared
    form, and `unpack` gives `None`.
  - If `field not in accepted_value_fields(metadata)`, return `wrong_type` with detail
    `{"expected": sorted(fields)}`.
  - If the field is cross-type numeric and outside ±2^53, return `wrong_type` too.
- **Check 2.** Run `metadata.deserializer(unpack_widget_state_value(state))` inside a
  `try` that catches `Exception`. A failure returns `unreadable`.
- **Check 3.**
  - Value mode: if `_unchanged(value, previous)`, return
    `CheckResult(None, value, changed=False)`.
  - Agent mode, when `stored_state` is passed: `_wire_equal` decides.
- **Check 4** is a no-op until item 3, which reads `is_rendered`.
- **Check 5.** If `metadata.disabled`, return `disabled`.
- **Check 6.**
  - If `metadata.validator` is set, call `validator(ui_value, previous=previous,
    value=value)` inside a `try`. If it raises, log a warning with `exc_info` and return
    `unreadable`.
  - Return `CheckResult(violation, value, changed=violation is None)`.

**`log_violation`**

- It logs at debug level when `kind in _RACE_KINDS` and `config.get_option(
  "global.e2eTest")` is false (decision D12).
- Otherwise it logs at warning level, once per `widget_id` per session, using `warned`.
- The message is `"%s %s (%s). %s"`: `_MARKER`, the widget ID, the kind, and a short
  remediation. It never contains the value.

**`common.py`**

- `class WidgetValidator(Protocol)` with
  `__call__(self, ui_value: Any, *, previous: Any = None, value: Any = None) ->
  Violation | None`. `Violation` is imported under `TYPE_CHECKING`, so there is no
  cycle.
- `WidgetMetadata.validator: WidgetValidator | None = field(default=None, repr=False)`.
- `WidgetMetadata.accepted_value_fields: frozenset[ValueFieldName] | None = None`. Only
  Components v1 sets it (decision D5).
- `pack_widget_state_value(widget_id: str, field: ValueFieldName | None,
  serialized: Any) -> WidgetStateProto`. It is the inverse of
  `unpack_widget_state_value`, extracted from `WStates.get_serialized:290-314`, and the
  agent uses it for the stored wire value.

**`widgets.py`**

- New `register_widget` kwargs: `validator: WidgetValidator | None = None` and
  `accepted_value_fields: frozenset[ValueFieldName] | None = None`.
- Pass both into `WidgetMetadata` at `:199-217`.
- Fix the `value_type` docstring at `:91-98`: it is the field the widget sends, and it
  is no longer "updated to be the correct type".

**`components/v1/custom_component.py:204`:** pass `accepted_value_fields=frozenset({
"json_value", "bytes_value", "arrow_value"})`.

**Tests:** new `lib/tests/streamlit/runtime/state/widget_checks_test.py`, with pytest
functions and parametrize. It covers:

- every check's accept and refuse cases, and that the first violation wins
- the empty `WidgetState`
- `int_value` against `double_value` at ±2^53 and at 2^53+1, and the int and double
  array fields
- Components v1 `bytes_value` and `arrow_value`
- a `json_value` that fails `json.loads`
- a deserializer that raises a `StreamlitAPIException`
- a validator that raises
- a validator that is never called for an unchanged value
- agent wire mode: equal wire, `int_value` against `double_value` (the validator runs),
  missing field against an empty array
- `log_violation`: the level per kind, warning-once dedup, `global.e2eTest` upgrading
  every kind, and the value never in the message (use `caplog` with a "secret" value)

#### Commit 1.2: Keep the wire field that arrived on the cached `Value`

**`session_state.py`**

- `Value` gains `wire_field: ValueFieldName | None = None` (`:147-151`). It is slotted
  and frozen, so it adds one slot.
- `WStates.__getitem__` (`:192-207`) stores `Value(deserialized, wire_field)` and deletes
  the metadata overwrite at `:198-204`.
- `WStates.get_serialized` (`:293`): `field = item.wire_field or metadata.value_type`.
  The body uses `pack_widget_state_value`.
- New `WStates.cache_value(widget_id: str, value: Any, wire_field: ValueFieldName |
  None) -> None` and `WStates.drop(widget_id: str) -> None`. `drop` is a
  `self.states.pop(widget_id, None)`.

**Tests in `session_state_test.py`**

- `metadata.value_type` keeps the registered type after a different field arrives.
  Replace any test that asserts the overwrite; see section 7.
- A Components v1 `bytes_value` survives `get_widget_states()`. It crashed before,
  because `json.dumps(bytes)` raises.
- `_reset_triggers` still resets a button that received a forged `string_value`. Item 1
  refuses that value anyway, but this covers the type bookkeeping.

#### Commit 1.3: Check client widget states at the boundary

**New `SessionState` fields, after `:676`**

```python
_rejected_client_values: frozenset[str] = frozenset()   # this message
_pending_resync: set[str] = field(default_factory=set)  # until the widget registers
_unregistered_client_ids: set[str] = field(default_factory=set)  # checked at registration
_warned_widget_ids: set[str] = field(default_factory=set)        # log dedup
```

**`on_script_will_rerun` (`:912-925`)**

After `set_widgets_from_proto(fresh_widget_states)`:

```python
changed, self._rejected_client_values = self._check_incoming_widget_states()
self._call_callbacks(changed, incoming_replay_trigger_states=..., ...)
```

**`_check_incoming_widget_states(self) -> tuple[tuple[str, ...], frozenset[str]]`**

- It iterates `list(self._new_widget_state.states.items())`. After
  `set_widgets_from_proto`, that already holds the last entry per ID in first-seen
  order, so no `latest` dict is needed (decision D3).
- `changed` is an **ordered tuple** (decision D2).
- It first clears `_unregistered_client_ids`. An entry whose widget does not register
  in this run is dropped anyway:
  - `_is_stale_widget` treats missing metadata as stale at the end of the run
  - after an interrupted run, the next `_compact_state` skips it on its `KeyError`
- `_warned_widget_ids` is bounded by the metadata IDs, which are never pruned. A
  no-metadata ID is never logged.
- For each entry:
  - **No metadata:**
    - An active trigger is dropped and added to `rejected`. It is not logged.
    - Anything else is added to `_unregistered_client_ids` and left `Serialized`.
  - **With metadata:**
    - Call `check_client_value(state, metadata=..., previous=self._old_state.get(wid))`.
    - Accepted, or `ambiguous_option`: `cache_value`, and append the ID to `changed`
      when `result.changed`.
    - Otherwise: `drop`, add the ID to `rejected`, and call `log_violation`. If the
      widget's `value_type not in _TRIGGER_PROTO_FIELDS`, add it to `_pending_resync`.
      Item 3 also requires it to be rendered.

**`_call_callbacks(self, changed_widget_ids: Sequence[str], *, ...)`**

- Path 1 and Path 2 iterate `changed_widget_ids` instead of `self._new_widget_state` and
  `.states.keys()`. That keeps message order.
- Delete `_widget_changed` (`:1345-1352`).
- Path 2 keeps `_dispatch_trigger_callbacks` and `_dispatch_json_change_callbacks`
  unchanged. They now see only changed, accepted IDs, which avoids the "dropped value
  diffs as every key changed" trap (decision D4).
- The disabled skips at `:960` and `:981` stay until 1.4.

**Replay capture (`:1042-1047`)**

`_filter_active_trigger_widget_states(states, *, exclude: frozenset[str] =
frozenset())` keeps only the last entry per ID and skips IDs in `exclude`. The capture
passes `exclude=self._rejected_client_values`. `_overlay_replay_trigger_states`
computes active fresh IDs the same way, so a refused fresh trigger does not block a
legal replay.

**`register_widget` (`:1605-1627`)**, right after the incoming-wire capture and before
`_set_widget_metadata`:

```python
client_value_refused = False
if widget_id in self._unregistered_client_ids:
    self._unregistered_client_ids.discard(widget_id)
    client_value_refused = self._check_unregistered_client_value(metadata)
    if client_value_refused:
        incoming_serialized_value = incoming_serialized_values = None
if widget_id in self._pending_resync:
    self._pending_resync.discard(widget_id)
    client_value_refused = True
```

- `_check_unregistered_client_value(self, metadata) -> bool` reads the `Serialized`
  entry and calls `check_client_value(..., previous=metadata.deserializer(None))`.
- Check 4 does not apply there. Item 3 passes `is_rendered=True`, because registering
  is rendering.
- On acceptance or `ambiguous_option`, it caches the value and returns `False`.
  Otherwise it drops the entry, logs, and returns `True`.
- `client_value_refused and (user_key is None or user_key not in
  self._new_session_state)` joins the `widget_value_changed` OR at `:1814-1820`. This
  replaces `disabled_value_discarded` in 1.4.
- The check runs before URL binding (decision D8), so a dropped value lets an
  initial-load URL seed.

**`_remove_stale_widgets`**: also drop stale IDs from `_pending_resync`, using
`_is_stale_widget` with the same fragment scoping.

**`clear()`**: reset `_pending_resync`, `_unregistered_client_ids`, and
`_rejected_client_values`. `widget_metadata` stays, as today.

**Tests in `session_state_test.py`, new class `ClientValueBoundaryTest`, and in
`lib/tests/streamlit/testing/app_test_forged_states_test.py`**

The second file is new. It uses `AppTest._run(widget_state=...)` with a small helper
`forged(id, **field)`. The tests:

- `string_value "x"` sent to `st.button` returns `False`, fires no `on_click`, and logs
  a warning.
- `string_value` sent to `st.slider` refuses the value, and the **next run does not
  raise**. Today the session is stuck.
- A `json_value` that fails to parse for a component.
- A `chat_input` value with a disallowed filename is dropped and does not raise.
- A message that repeats an ID is judged on its last entry, for callbacks and for replay
  capture alike. For capture, use a targeted rerun from a fragment callback beside a
  refused trigger.
- An unknown-ID trigger is dropped without logging. An unknown-ID value is kept and
  checked at registration.
- **New-session map.** A fresh `AppTest` whose first `_run` carries a whole map:
  - values are kept and no callback fires
  - a violating entry (a wrong type) falls back to the default with `set_value`
  - a trigger in the map is dropped
  - an empty `required` default and a shared `format_func` label pass; the label test
    lands in item 2 and the `required` test in item 5
- Callbacks still run in message order across Path 1 and Path 2.
- A refused value keeps the **previous** value, not the default, and sends `set_value`,
  also while the widget holds its default.
- `on_change="ignore"` widgets and forms keep working. They need no change.

#### Commit 1.4: Decide `disabled` at the boundary

- **`widget_checks.check_client_value`:** check 5 becomes active.
- **`session_state.py`:**
  - Delete the discard at `:1670-1696`.
  - The registration check from 1.3 covers unregistered entries, against this run's
    `disabled`, which matches today's behavior for them.
  - Delete the `metadata.disabled` skips at `:960` and `:981`.
  - Delete the comment block at `:942-951`.
- **`common.py:219-224`, the `disabled` field docs:** it is enforced at the boundary
  against the metadata the client was shown.
- **`widgets.py:127-132`:** the same docstring update.
- **`e2e_playwright/st_tabs_selection.py:31-34`.** #16209 rewrote this app to mutate in
  `on_click` because a self-disabling button returned `False`. Update the comment.
  Optionally restore the direct pattern, which now works.
- **Tests.** Adapt #16209's 412 lines in `session_state_test.py`. Most keep their
  assertions; the ones about register-time discard change (section 7). New tests:
  - A self-disabling button returns `True` in the run its click caused.
  - A widget disabled when shown and enabled during the run: the value is refused and
    no callback runs.
  - A widget enabled when shown and disabled in its own callback keeps the value.
  - A wrong-type value for a disabled widget is refused, and the session does not crash
    on the next run.
  - A programmatic `st.session_state` value for a disabled widget still wins.

#### Commit 1.5: Ignore a disabled bound widget's URL parameter

**`_handle_query_param_binding` (`:1829-1898`)**

It returns a private `_UrlBinding(NamedTuple)` with `resolved: bool` and
`correct_disabled_param: bool`, instead of `bool`. It has one caller, at `:1636`.

After `bind_widget(...)`, the binding is still recorded:

```python
if metadata.disabled:
    # A disabled widget accepts no client input from any channel, the URL included.
    return _UrlBinding(
        resolved=False,
        correct_disabled_param=(
            (is_history_navigation or widget_id not in self._old_state)
            and self.query_params.get_initial_value(user_key) is not None
        ),
    )
```

Delete the `and not metadata.disabled` exemption at `:1868`.

**`register_widget`, URL sync (`:1733-1767`)**

When `correct_disabled_param`, correct the parameter before the normal branches:

- if `widget_value == default`, call `remove_param(user_key)`
- otherwise call `set_corrected_value(user_key, serializer(widget_value), value_type)`,
  unless `stored_param_matches_corrected_value`

Both send a forward message. The regular sync would not (decision D13).

**History navigation**

- `_omit_query_bound_widget_states` still omits the bound widget's incoming state.
- The early return means the `del self._new_widget_state[widget_id]` at `:1875` and the
  default restore at `:1895-1898` no longer run.
- So the widget keeps its `_old_state` value, and the URL is corrected to it.

**Tests in `session_state_test.py` and `lib/tests/streamlit/runtime/state/
query_params_test.py`**

- On initial load, `?f=x` for a `disabled=True` bound selectbox keeps the default, and
  `remove_param` sends a `page_info_changed`.
- On history navigation, the widget keeps its previous non-default value and the
  parameter is rewritten to it.
- An enabled widget is unchanged (regression).
- Agent: `query_params` on a navigation request (`interaction_test.py`) cannot set a
  disabled bound widget.

#### Commit 1.6: Refuse agent writes through the shared check

**`widget_writes.py`**

- After `_encode` (`:374-385`) and after `_encode_trigger` (`:414-422`), call
  `_check_with_widget(key, element_id, metadata, encoded, session_state)`. It:
  - reads the stored value with `session_state.get_widget_value(element_id)`, catching
    `KeyError`
  - builds `stored_state` with `pack_widget_state_value(element_id,
    metadata.value_type, metadata.serializer(stored))`, inside a `try`: a serializer
    failure means "no stored wire", so the validator runs
  - calls `widget_checks.check_client_value(encoded, metadata=metadata,
    previous=stored, stored_state=stored_state)`
  - raises `_violation_error(key, violation)` on any violation, `ambiguous_option`
    included
- `_violation_error(key: str, violation: Violation) -> AgentRequestError` uses a
  `Final` table from `ViolationKind` to `(code, message builder)`:
  - `disabled` → `disabled_widget`
  - `wrong_type` and `unreadable` → `invalid_value`, as `_not_accepted` words it today
  - item 3 adds `not_rendered` → `not_on_page`
  - items 2, 4, and 5 add their kinds → `invalid_value`, with the detail named
- Delete `_check_readable` (`:654-669`) and its call at `:385`.
- `_require_actionable` stays first, so `not_on_page`, `unsupported_element`, and
  `disabled_widget` still win where they apply.
- Run under the existing `_script_ctx` (`interaction.py:1081`). Validators are widget
  code, as deserializers already are.

**Tests in `lib/tests/streamlit/runtime/agent/widget_writes_test.py`**

- The `_check_readable` cases (`:492-496`, `_unreadable`) now go through the shared
  check and keep `invalid_value`.
- A new case: a write equal to the stored wire value never reaches the validator. Patch
  in a validator that raises.

#### Commit 1.7: Parity gate, e2e coverage, docs

**`widget_checks.log_violation`:** under `global.e2eTest`, every kind is logged at
warning level and never deduplicated, so each test sees its own refusals.

**`e2e_playwright/conftest.py`**

- `AsyncSubprocess` (`:280-376`):
  - open the capture file with `NamedTemporaryFile("w+", delete=False)`
  - add `read_output(self, start: int) -> tuple[str, int]`, which opens a **separate**
    read handle

  The child shares the write handle's offset, so `seek` on it would move the child's
  write position. The current code only seeks after the process stops.
- New autouse fixture `_fail_on_refused_widget_values(request, app_server)`:
  - It records the offset before the test.
  - After the test, it reads the new output and calls `pytest.fail(...)` if it contains
    `"Refused a client value for widget"`.
  - It is skipped in external modes and with `@pytest.mark.allow_refused_widget_values`.
- `app_server` teardown (`:603-604`) scans the remaining output once more, to catch a
  log line that landed after the last test's teardown.
- `start_app_server` keeps a module-level registry of live `AsyncSubprocess`
  instances. The fixture then also covers modules that start their own servers:
  - `st_main_layout_test.py:42-82`
  - `skills_install_callout_test.py:40-61`
  - `skills_nudge_test.py:39-59` (through `shared/skills_install_app.py:42-86`)
  - `load_testing/conftest.py:110-113`, which CI excludes anyway
- Add the marker text to `--rerun-except` in `e2e_playwright/pytest.ini:18`.
  `playwright.yml:69-74` runs with `--reruns 1`, and a rerun must not hide a refusal.
- Match on the marker text, not the level. With `developmentMode false` the log format
  is `"%(asctime)s %(message)s"`, with no level name (`config.py:499-525`).
- Register the marker in `e2e_playwright/pytest.ini` and in the conftest's
  `pytest_configure`, next to the other markers.

**New e2e tests.** Forged values cannot come from a browser; these cover what a correct
browser can produce:

- **Self-disabling button returns `True`.** Add to `e2e_playwright/st_button.py` and
  `st_button_test.py`.
- **Values survive a reconnect to a new session.**
  - A new module `e2e_playwright/widget_state_new_session.py` with `_test.py`, using
    `app_server_extra_args` →
    `["--server.disconnectedSessionTTL", "0"]`.
  - Change a text input, a selectbox, and a checkbox. Call
    `window.streamlitDebug.disconnectWebsocket()` as `websocket_reconnects_test.py:35`
    does, wait for the reconnect, and click a rerun button.
    - The frontend reruns on reconnect only in some cases (`App.tsx:1011-1040`). An
      interaction afterwards is what sends the whole map to the new session.
  - TTL 0 expires a session immediately (`ttl_cache.py:168`, `:200`). Still confirm a
    new session through `/_stcore/metrics`, which counts `connect` rather than
    `reconnect`.
  - Assert that the values are kept and a counter of `on_change` calls did not move.
- **A link naming a disabled bound widget.**
  - Add a `disabled=True` bound selectbox to `e2e_playwright/st_query_params.py`.
  - Navigate with `build_app_url(..., query="locked=b")`.
  - Expect the default to be shown and the parameter to be gone from `page.url`.

**Docs**

- `.claude/skills/understanding-streamlit-architecture/references/backend.md:167`:
  replace the disabled paragraph with the boundary check, the order of checks, and the
  URL rule.
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/session-state.md:83`:
  `disabled` is now enforced server-side, including for URL parameters. Keep
  "re-validate" for the rest until item 5.

### PR B, item 2: closed option sets

#### Commit 2.1: Option helpers

**`widget_checks.py`**

```python
def label_counts(labels: Sequence[str]) -> Counter[str]
def one_of(counts: Mapping[str, int], value: str, *, accept_new: bool = False) -> Violation | None
def items_of(
    counts: Mapping[str, int], values: Sequence[str], *,
    max_items: int | None = None, unique: bool = True, accept_new: bool = False,
) -> Violation | None
```

**`one_of`**

- A value missing from `counts` returns `not_an_option`, with detail
  `{"options": tuple(counts)}` for the agent message. With `accept_new`, any non-empty
  text passes (`value != ""`).
- `counts[value] > 1` returns `ambiguous_option`.

**`items_of`**

- `len > max_items` returns `too_many_items` with `{"max_items": n}`.
- A missing item returns `not_an_option` with
  `{"options": ..., "positions": (i, ...)}`. The positions say which items failed and
  never carry the value itself. The agent message and the `select_slider` URL repair
  both use them.
- **Duplicates.**
  - Count the occurrences of each label.
  - More than `counts[label]` (or more than one with `accept_new` and an unknown label)
    returns `duplicate_items`.
  - A repeat of a shared label, at most `counts[label]` times, returns
    `ambiguous_option` at the end. That is "Select all".
- `ambiguous_option` is reported only when nothing else fails.

**Tests:** accept and refuse for each rule, including:

- "Select all" over shared labels
- `accept_new` with `""`, which is refused
- `accept_new` with a new label repeated, which is `duplicate_items`

#### Commit 2.2: `selectbox`, `radio`, `multiselect`

**`SelectboxSerde` (`selectbox.py:82`)**

- Gains `accept_new_options: bool = False`.
- `_label_counts` is a `functools.cached_property` over `self.formatted_options`. The
  serde is a plain class, so `cached_property` works.
- `validate(self, ui_value, *, previous=None, value=None)`: `None` → `None`;
  otherwise `one_of(self._label_counts, ui_value, accept_new=self.accept_new_options)`.
- Pass `validator=serde.validate` at `:776-795`.

**`RadioSerde` (`radio.py:72`):** the same, without `accept_new`. Registered at
`:592-610`.

**`MultiSelectSerde` (`multiselect.py:93`)**

- Gains `max_selections: int | None` and `accept_new_options: bool`.
- `validate`: `items_of(..., max_items=max_selections, unique=True,
  accept_new=accept_new_options)`.
- `_check_max_selections` at `:863` stays. After the boundary it only fires for the
  author's `default` or a session-state value.
- Its message, which blames `default`, becomes accurate.

**Deserializers.** No change: `selectbox` and `radio` already pass an unknown label
through, and `multiselect` keeps the label as a string.

**URL seeding.** No change. These widgets keep using `formatted_options` and
`_sanitize_url_array` until the refactor.

**Tests**, through AppTest forged states, one parametrized table per widget:

- An unknown option is refused, no callback fires, and the previous value is kept with
  `set_value`.
- More than `max_selections` is refused and nothing raises. No existing test covers the
  client path, so this adds one. `multiselect_test.py:491`, the author default, still
  raises.
- A duplicate is refused.
- A shared `format_func` label is accepted: the browser path resolves it as today.
  `multiselect` keeps the first match (decision D10).
- "Select all" over shared labels is accepted.
- `accept_new_options` accepts new non-empty text and refuses `""` for `selectbox`.
- An option list changed in the run the click causes is checked against what the user
  saw, then reconciled.
- New-session map with a shared label (from 1.3).

#### Commit 2.3: `select_slider`, `pills` and `segmented_control`, `feedback`, `st.tabs`, `menu_button`

**`SelectSliderSerde` (`select_slider.py:82-160`)**

- Gains `formatted_options: list[str]` and `_label_counts`.
- `validate` checks membership only: `items_of(..., unique=False)`. A range may repeat a
  value. Item 4 adds the length and order checks.
- **Deserializer.** An unknown label passes through as the label instead of the default
  at `:147-152`. Sorting skips a range whose ends are not both known. The empty and
  wrong-length fallbacks at `:132-139` stay until item 4.

**`_SingleSelectButtonGroupSerde` and `_MultiSelectButtonGroupSerde`
(`button_group.py:95`, `:183`)**

- `validate` uses `items_of`:
  - single mode: `max_items=1`
  - multi mode: `unique=True`
  - `accept_new` is never set
- **Deserializers (decision D30).** Keep the stale-label recovery from
  `session_state_fallback` in both modes (`:175-176` and `:271-278`).
  - It maps a correct browser's stale echo after a relabel, such as a language switch, to
    the held value, so the value reads as unchanged.
  - Refusing it would only trip the parity gate and re-sync needlessly.
- **Deserializer, single mode.** Drop only the *default* fallback (`:177-180`). With no
  session fallback, an unknown label passes through as the label.
- **Deserializer, multi mode.**
  - Without a session fallback, keep an unknown label as a string instead of dropping it
    (`:248-252`).
  - Drop the all-stale default return (`:279-280`).
  - With a session fallback, keep the current recovery.
- Post-registration reconciliation (`:1495-1543`) stays.
- **Tests:** a language switch on a keyed and a keyless `pills` widget, single and
  multi. Assert that no `on_change` fires and nothing is refused.

**`FeedbackSerde` (`feedback.py:87-118`)**

- Gains `_labels = [str(i) for i in range(num_options)]`.
- `validate`: `""` → `None`; otherwise `one_of(...)`. Label `"+2"` and the like are
  `not_an_option`. Non-numeric text never reaches the validator: the deserializer's
  `int()` raises, and check 2 refuses it as `unreadable` (decision D7).
- **Deserializer.** Stop returning the default for an index out of range (`:116-117`).
  Return the integer. URL seeding still clears `?rating=abc` through its `except`.

**`_TabsSerde` (`layouts.py:104-114`)**

- Gains `labels: list[str]`.
- `validate`: `one_of(counts, ui_value)`. `st.tabs(["X", "X"], key=..., on_change=...)`
  does not raise; this was checked with AppTest. A shared label is therefore accepted as
  `ambiguous_option`, and the reconciliation at `layouts.py:1384-1395` picks the tab.
- The reset at `layouts.py:1384-1395` stays as reconciliation.

**`MenuButtonSerde` (`menu_button.py:66-108`)**

- `validate`: `one_of(...)` (decision D6). Duplicate labels already raise at `:383-388`.
- Keep the deserializer's `None` for an unknown label. A trigger needs no re-sync, and
  the browser path reads it as unchanged, which means no click.

**URL seeding in `session_state.py`**

New `_validate_url_value(self, metadata, value) -> tuple[Any, bool]`:

- It runs `metadata.validator(metadata.serializer(value))` and returns
  `(value_or_repaired, ok)`.
- `ambiguous_option` is fine.
- **Repair, in item 2:**
  - Only for `not_an_option` with a `positions` detail on a fixed-length
    `string_array_value`, which is `select_slider`.
  - It replaces those positions with the default's labels at the same positions, then
    deserializes and validates again.
  - Anything still violating clears the parameter.
- Call it in `_seed_widget_from_url` after `deserialized_value` (`:1927`), before the
  default-equality check at `:1936`. A repaired value that equals the default still
  clears the parameter.
- Widen the `except` at `:1996` to `Exception`. A validator or a deserializer may raise
  something else, as `int(inf)` raises `OverflowError` today.

**Tests:** forged-state tables per widget, and URL seeding:

- `?slider=a&slider=zzz` for a range `select_slider` seeds `(a, default_end)` and
  corrects the URL, as today.
- `?rating=7` clears the parameter, as today.
- `?pills=zzz` clears the parameter.
- `?tab=zzz` clears it, as `formatted_options` did before.

#### Commit 2.4: Agent API uses the option validators

**`widget_writes.py`**

- Delete `_validate_options` (`:615-651`) and its calls at `:366-371` and `:940`. The
  membership and ambiguity checks move to the validators.
- **Keep the option labels for encoding only** (decision D17).
  - The product spec lists "option labels as strings" among the agent-specific steps
    that turn JSON into the wire value.
  - **New rule in `_as_string(value, *, closed_options: bool)`:**
    - For an element with a closed option list (`state.options is not None`), a JSON
      number becomes `str(value)`, and the widget's validator decides membership.
    - For free text, including `accept_new_options` where `options` is `None`, a
      number is refused as "not a string", as today.
  - Tests depend on it:
    - `int_option_named_by_a_number`: `12` → `"12"`, accepted.
    - `number_is_not_text` (`widget_writes_test.py:405`) and
      `accept_new_number_is_not_text`: refused.
    - `decimal_label_as_a_number`: `0.1` → `"0.1"` against `"0.10"`, refused by the
      validator with an options message. Only the quoting of the candidate changes.
- `_encode_trigger`'s non-string check stays, and keeps listing the labels for
  `menu_object`.
- `_violation_error` messages:
  - **`not_an_option`** quotes the sent candidate, as today: options are not secrets,
    and the agent holds the value. It picks the candidate from
    `detail["positions"]` and lists the options with `_list_options(...,
    as_numbers=state.schema_type in {"integer", "number"})` from `detail["options"]`.
  - **`ambiguous_option`** keeps today's text.
  - **`too_many_items`** reads "at most N items, as `max_selections` says".
  - **`duplicate_items`** names the repeated option.

**`snapshot.py`**

- Keep `ElementState.options` (`:81-84`), with the same name, type, and population
  (`:373-386`). Only its comment changes: it decides how a JSON number is encoded and
  which options an error lists. Membership is the widget's validator.
  - Keeping the name avoids churn in `snapshot_test.py:197` (`mood.options` at `:260`),
    `:319` (`:348-349`), and `:562` (tabs options at `:570`).
- `_max_items` (`:466-477`) loses its `props.max_selections` fallback. Item 4 then
  removes the field altogether.
- `choices`, `options`, and `accept_new_options` **stay on the description**: the agent
  reads them. They just stop being a validation list.

**`lib/streamlit/AGENTS.md`, "Agent API element descriptions":** remove "Agent requests
are validated against that description, so a wrong field refuses a legal value: …
`options` or `choices` and `max_selections` choose membership". Keep the parts that
still hold: `action`, `value_schema`'s JSON type, and `clearable`.

**Tests in `widget_writes_test.py`:** the existing option cases keep their codes. Also:

- the message for `over_max_selections` (`:448`)
- an unchanged shared label is now **accepted**, because the wire is equal. It is
  refused today (section 7).
- `st.feedback` with a number

### PR C, item 4: bounds, shapes, formats, length

#### Commit 4.1: Bound, format, and length helpers

**`widget_checks.py`**

```python
def within(value: float, min_value: float | None, max_value: float | None) -> Violation | None
def whole_number(value: float) -> Violation | None                     # "malformed"
def finite(value: float) -> Violation | None                           # "malformed"
def item_count(values: Sequence[Any], *, allowed: Collection[int]) -> Violation | None  # "bad_shape"
def ordered(values: Sequence[Any]) -> Violation | None                 # "bad_shape"
def iso_date(text: str) -> dt.date | Violation                         # YYYY-MM-DD, fullmatch
def iso_time(text: str) -> dt.time | Violation                         # HH:MM or HH:MM:SS
def iso_datetime_minutes(text: str) -> dt.datetime | Violation         # YYYY-MM-DDTHH:MM
def hex_color(text: str) -> Violation | None                           # fullmatch #rgb / #rrggbb
def utf16_length(text: str) -> int                                     # len(text.encode("utf-16-le")) // 2
def text_length(text: str, max_chars: int | None) -> Violation | None  # 0 or None means no limit
def truncate_utf16(text: str, max_chars: int) -> str                   # never splits a surrogate pair
```

`iso_*` use explicit `re.fullmatch` patterns, then `fromisoformat`. `fromisoformat`
alone also accepts layouts the browser never sends, such as `20261029` or
`2026-10-29T10:00:00`. Python 3.11+ is fine.

**Tests**

- astral characters: `"😀"` counts 2, so `max_chars=1` refuses it
- `max_chars=0`
- `truncate_utf16` at an astral boundary
- `"#ffffff\n"` is refused
- `"#FFF"` is accepted
- `"10:00:00"` with `step=60` is accepted
- `"2026/10/29"` is refused on the client path
- fractions, NaN, and ±inf

#### Commit 4.2: `number_input`, `slider`, `pagination`

**`NumberInputSerde` (`number_input.py:73-101`)**

`validate` follows the spec sample. `required` arrives in item 5; `ui_value is None`
returns `None` until then.

- `finite`, and for `INT` `whole_number`.
- Then `within(min, max)`. The sentinels at `:810-843` are passed as is: they *are*
  the browser's limits.
- **Deserializer.** Drop the bounds fallback at `:94-99`. `int()` runs only when
  `math.isfinite(val)`, which also fixes `?n=inf` raising `OverflowError` in URL
  seeding today.
- The post-registration reset at `:917-947` stays as reconciliation.

**`SliderSerde` (`slider.py:235-305`)**

- `validate`: `item_count(allowed={1} if single_value else {2})`, `finite` per item,
  `whole_number` for the `INT` data type, `within` per item, and `ordered` for a range.
- **Deserializer.** Drop the length fallback (`:262-266`) and the bounds and finite
  reset (`:275-278`). Guard `math.isfinite` against non-numbers, so a URL string still
  raises a `TypeError` that seeding catches. Keep `int()`.
- The `StreamlitValueBelowMinError` raise at `:1279-1288` only runs when
  `value_changed`, which is programmatic. Unchanged.

**`PaginationSerde` (`pagination.py:53-71`)**

- `validate`: `whole_number`, then `within(1, num_pages)`.
- **Deserializer.** Drop the fallback at `:67-70`.

**URL seeding.** No repair. A violation clears the parameter, as the default-equality
fallback did. `?n=2.9` still seeds `2`: deserialize gives `int(2.9) = 2`, and
`validate(serializer(2))` passes.

**URL repair (D18).** `ordered` reports `Violation("bad_shape", {"order": True})`.
`_validate_url_value` repairs it by sorting the items, then validates again. So
`?s=80&s=20` seeds `(20, 80)` and the URL is corrected. Today it seeds `(80, 20)`
unchecked. A wrong item count clears the parameter.

**Tests:** forged-state tables for every bound and fraction, and URL seeding for
`?n=2.9`, `?n=1e9`, `?n=inf`, `?page=0`, and `?s=80&s=20`.

#### Commit 4.3: `date_input`, `datetime_input`, `time_input`

**`DateInputSerde` (`time_widgets.py:676-722`)**

- `validate`, per item:
  - `iso_date`, refusing the legacy `/` layout on the client path
  - within `min` and `max`
- Range: `item_count({0, 1, 2})` and `ordered`. Single: `item_count({0, 1})`.
- **Deserializer.** Drop the fallbacks at `:695-697` and `:703-706`. Unparseable text
  now raises, which seeding catches and the boundary reads as `unreadable`. Keep reading
  the legacy layout.

**`DateTimeInputSerde` (`:485-512`):** `item_count({0, 1})`, `iso_datetime_minutes`,
and `within`. Drop the fallbacks at `:501-505`.

**`TimeInputSerde` (`:515-553`):** `iso_time`, accepting `HH:MM` or `HH:MM:SS` for any
`step`. Drop the fallback at `:540-541`. Keep the seconds stripping at `:544-545`, which
is a conversion.

**URL seeding.** It validates the *re-serialized* value, so legacy `YYYY/MM/DD` and
`YYYY/MM/DD, HH:MM` links keep working: the serializer writes ISO.

**Tests:** each layout the browser sends, the legacy layouts in URLs, a 3-item range, a
reversed range, a start-only range, and bounds.

#### Commit 4.4: `color_picker`, `select_slider` shape

**`ColorPickerSerde` (`color_picker.py:68-83`)**

- `validate` uses `hex_color` with `fullmatch`.
- **Deserializer.**
  - Drop the fallback at `:81-82`.
  - Keep `_normalize_hex_color` (`:80`), a conversion.
  - Keep `""` / `None` → default (`:77-78`): that means "unset".
- Should `_HEX_COLOR_RE.match` become `fullmatch` for seeding? Yes, through `validate`.

**`SelectSliderSerde`:** `validate` adds `item_count` and `ordered` by option index.
Drop the empty and wrong-length fallbacks at `:132-139`. A wrong length passes through
as a tuple of the mapped items.

**Tests:** `"#ffffff\n"`, `"red"`, `"#abc"`, and `select_slider` with 3 items or
reversed.

#### Commit 4.5: `max_chars` on `text_input`, `text_area`, `chat_input`

- **`TextInputSerde` and `TextAreaSerde` (`text_widgets.py:68-95`)**
  - `validate` uses `text_length(ui_value, self.max_chars)`.
  - Drop the slice at `:75-76` and `:90-91` **entirely**, including for the default
    (decision D9).
- **`ChatInputSerde` (`chat.py:384-419`)**
  - `validate(ui_value: ChatInputValueProto, ...)` uses `text_length(ui_value.data,
    self.max_chars)` when `HasField("data")`.
  - Drop the slice at `:397`.
  - The chat deserializer consumes upload records, and that happens before the
    validator. The spec accepts this: a refused chat value consumes its records, as a
    disabled one does today.
- **URL seeding: the `too_long` repair.** Truncate with
  `truncate_utf16(text, detail["max_chars"])`, then validate again. `?q=abcd` for
  `max_chars=3` seeds `"abc"`.
- **Tests**
  - Forged `"abcd"` for `max_chars=3` is refused, keeps the previous value, and fires no
    callback.
  - Astral text: `"😀😀"` with `max_chars=3` is refused.
  - `max_chars=0` accepts anything.
  - A programmatic `"abcd"` stays as written, and the browser echo fires no `on_change`
    (open question 1).
  - A new-session map with programmatic over-long text falls back to the default
    (product-spec behavior change).
  - URL truncation with astral characters.
  - Chat input over `max_chars`.

#### Commit 4.6: Agent API for item 4

- **`snapshot.py`:** delete `ElementState.max_items` and `_max_items`.
- **`widget_writes.py`:**
  - delete `_check_json_type`'s `max_items` check (`:578-583`). Ranges are now
    `bad_shape` from the validator.
  - delete the module docstring paragraph at `:41-45`, and rewrite the docstring to say
    the widget's own validator decides
  - `_violation_error` messages name the bound: `out_of_range` with `min` and `max`,
    `too_long` with `max_chars`, `bad_shape` with the expected count, `malformed` with
    the expected layout
- **Tests that flip, in `widget_writes_test.py`:**
  - `fraction_to_a_whole_number_truncates` (`:411`) becomes `_Refused("whole number")`
  - `integer_past_int64_resets` (`:686-687`) becomes refused
  - `chat_past_max_chars` (`:729-730`) becomes refused
  - an out-of-range number, a reversed range, and a malformed color are refused
  - section 7 lists the rest

### PR D, item 5: `required` per field

#### Commit 5.1: Emptiness helper

**`widget_checks.py`**

```python
_ECMASCRIPT_WHITESPACE: Final = frozenset(
    "\t\n\v\f\r           "
    "       　﻿"
)
def is_empty(value: Any) -> bool        # None, [] , (), or text of only those characters
def required_change(value: Any, *, required: bool) -> Violation | None  # "empty_required"
```

**Tests**

- `"\u001c"`, `"\u0085"`, and `"﻿"` against Python's `strip()`
- `" "` is empty
- `None`, `[]`, and `()`

#### Commit 5.2: `required` on the serdes

Add `required: bool = False` to each serde listed below, set from the parameter.
`validate` checks emptiness first.

| Serde | Where | Rule |
| --- | --- | --- |
| `TextInputSerde`, `TextAreaSerde` | `text_widgets.py` | `is_empty(ui_value if ui_value is not None else self.value)` |
| `NumberInputSerde` | `number_input.py` | as in the spec sample: `ui_value is None and self.value is None and self.required` |
| `DateInputSerde` | `time_widgets.py` | `[]` is empty even with a default, and a required range with only a start is empty, as in `isRequiredEmptyDateValue` |
| `TimeInputSerde`, `DateTimeInputSerde` | `time_widgets.py` | an unset value reads as the default |
| `_SingleSelectButtonGroupSerde` | `button_group.py` | `[]` with `required` is empty, because the deserializer reads `[]` as `None` (`:158-159`) |

- `required` stays out of keyed identity. Do not add it to `compute_and_register_element_id`.
- **Docstrings.**
  - The six `.. note::` blocks:
    - `text_widgets.py:517`, `:1170`
    - `number_input.py:522`
    - `time_widgets.py:914`, `:1447`, `:2023`
  - New text: Streamlit refuses a client change that empties a required widget. An
    untouched widget still returns its empty default. Inside a form, the browser blocks
    a submit with an empty required field, and the server enforces that only after the
    form rule ships.
  - Add a similar note to `pills` and `segmented_control`, which have none.
- **Tests**, through forged states:
  - `""` and `"   "` sent to a required, filled `text_input` are refused
  - `" "` is refused too
  - `None` sent to a required, empty `number_input` is unchanged and passes
  - `None` sent to a required, filled `number_input` with a `value=None` default is
    refused
  - a start-only range for a required `date_input` is refused
  - `[]` sent to a required single `pills` is refused
  - a new-session map with an empty `required` default passes (from 1.3)
  - a key whose `required` flips from false to true keeps its empty value

#### Commit 5.3: Agent API for item 5

- **`widget_writes.py`**
  - Remove the chat comment "browser-only gates such as `required` are not enforced"
    (`:957-958`). `chat_input` has no `required`, so the comment only loses its
    `required` mention.
  - The wire comparison's empty normalization is already in 1.1, so `null` sent to an
    empty `required` `st.pills`, whose stored `None` serializes as `[]`, is a no-op.
  - `_violation_error`: `empty_required` → `invalid_value`, "… is required and cannot
    be emptied".
- **Agent spec text (`specs/2026-08-28-agent-app-interface/product-spec.md`).** These
  edits are listed in the product spec, so they are doc-only commits in items 2, 4, and
  5:
  - the "Validation only the browser performs" row
  - "Widget constraints are a separate layer"
  - "Values"
- **`lib/streamlit/.agents/skills/developing-with-streamlit/references/session-state.md:83-97`:**
  rewrite as "Streamlit enforces these server-side: … Streamlit does not enforce:
  authorization, `validate` regexes, upload content, business rules."
- **Tests:** `null` against an empty `required` widget succeeds, and `""` against a
  filled required text input is `invalid_value`.

### PR E, item 3: rendered-widget gate

#### Commit 3.1: Track rendered widgets

**`session_state.py`**

- `WStates.rendered_ids: set[str] = field(default_factory=set)`. `MutableMapping.clear`
  only clears `states`, so `rendered_ids` survives `_compact_state`, as
  `widget_metadata` does.
- `register_widget`: add `self._new_widget_state.rendered_ids.add(widget_id)` next to
  `_set_widget_metadata` (`:1627`).
- New method:

  ```python
  def prune_rendered_widgets(self, widget_ids_this_run: frozenset[str]) -> None:
      ...
  ```

  It keeps IDs that are in `widget_ids_this_run`, or whose metadata fragment is outside
  `ctx.fragment_ids_this_run`. It is the same predicate as `_is_stale_widget`, and it
  also prunes `_pending_resync`.
- Call it from `_remove_stale_widgets`.

**Script runners**

- `script_runner.py` `_on_script_finished` (`:1001`): add an
  `elif ctx.has_script_started:` branch. With `premature_stop` it calls
  `self._session_state.prune_rendered_widgets(ctx.shared.widget_ids_this_run.snapshot())`.
  States are left alone, as today.
- `local_script_runner.py:214`: the same branch. The comment there asks to keep the two
  in sync.
- `safe_session_state.py`: a locked wrapper `prune_rendered_widgets`.

**Page changes.** The page-change call at `script_runner.py:694` already goes through
`on_script_finished` → `_remove_stale_widgets` → prune. It never adds an ID.

**Tests in `session_state_test.py` and a new
`lib/tests/streamlit/runtime/scriptrunner/script_runner_rendered_ids_test.py`**

- registration adds an ID
- a full run prunes, and a fragment run prunes only its own widgets
- `st.rerun()` interruption does not prune
- `st.stop()` and an uncaught exception prune, after the script started
- a callback that raises does not prune
- **page change:** the page-change message adds no ID, a forged ID in it does not enter
  `rendered_ids`, and the previous page's widgets are refused once the new page's run
  completes

#### Commit 3.2: Check 4 and its agent mapping

- **`widget_checks.check_client_value`:** check 4 becomes active. `not_rendered` is in
  `_RACE_KINDS`, so it is logged at debug level.
- **`session_state._check_incoming_widget_states`:** pass `is_rendered=wid in
  self._new_widget_state.rendered_ids`. A refused ID is added to `_pending_resync` only
  when rendered.
- **`widget_writes._violation_error`:** `not_rendered` → `not_on_page`, with the
  `_require_actionable` message. Snapshot addressing usually answers first.
- **Existing tests that set metadata with `_set_widget_metadata` but never register**
  would be refused as `not_rendered`. Add the IDs to `rendered_ids` in their setup, or
  register the widget instead:
  - `widgets_test.py:114` `test_call_callbacks` (callbacks asserted at `:170-172`)
  - `session_state_test.py:1604`, `:1633`, `:1659`, `:1733`, the replay overlay tests
  - `session_state_test.py:3609`
    `test_on_script_will_rerun_omits_bound_widgets_on_history_navigation`
    (`plain_widget == "keep"` at `:3648`)
  - A small `_render(ss, *ids)` test helper keeps this to one line per test.
- **Tests through AppTest**
  - **Hidden branch.** `if is_admin: st.button("Delete all", on_click=...)`: a trigger
    after the branch is hidden fires nothing.
  - **Closed dialog.**
  - **Other page.**
  - **`st.stop()` before registration.** The value is kept, and a forged trigger is then
    refused.
  - **Fragment.** A value refused for a widget outside the fragment is corrected at the
    next full run.
  - **Removed after registration.** `placeholder.empty()` after registration still
    counts as rendered.
  - **Hide race.** The `run_every` race is replayed in message order in a
    session-state test.

#### Commit 3.3: Docs

- Add the gate to `backend.md`.
- Add a changelog note on the sync race.

---

## 4. Wire-field audit: what the frontend actually sends

Method: read `frontend/lib/src/WidgetStateManager.ts` and every widget's setter call.
The protobufjs encoder (`node_modules/protobufjs/src/encoder.js:93`) writes a oneof
member only when it is not `null` or `undefined`. A setter called with `null` therefore
produces an **EMPTY** `WidgetState`, holding only `id`, and `unpack_widget_state_value`
reads it as `None`. `createWidgetState` (`WidgetStateManager.ts:974-981`) builds a new
state on every write, so at most one field is set.

### Setters (`WidgetStateManager.ts`)

| Setter | Line | Field written | Notes |
| --- | --- | --- | --- |
| `submitForm` | `:422` | `trigger_value` | |
| `setChatInputValue` | `:497` | `chat_input_value` | a trigger |
| `setStringTriggerValue` | `:529` | `string_trigger_value` | |
| `setTriggerValue` | `:561` | `trigger_value`, or `json_trigger_value` with a payload | |
| `setBoolValue` | `:633` | `bool_value` | |
| `setIntValue` | `:653` | `int_value` | `null` gives EMPTY. A fraction is truncated by `LongBits`, NaN and ±inf become 0. |
| `setDoubleValue` | `:673` | `double_value` | `null` gives EMPTY |
| `setStringValue` | `:693` | `string_value` | `null` gives EMPTY |
| `setStringArrayValue` | `:704` | `string_array_value` | `[]` is still written |
| `setDoubleArrayValue` | `:745` | `double_array_value` | Drops NaN. With nothing left it writes nothing. |
| `setIntArrayValue` | `:783` | `int_array_value` | No production caller |
| `setJsonValue` | `:805` | `json_value` | |
| `setArrowValue` | `:815` | `arrow_value` | |
| `setBytesValue` | `:840` | `bytes_value` | |
| `setFileUploaderStateValue` | `:859` | `file_uploader_state_value` | |

**How messages are built**

- `createWidgetStatesMsg` (`:236-240`) sends the whole top-level map on every rerun.
- `removeInactive` (`:953-967`) prunes only after a successful run (`App.tsx:2085-2111`).
  So after a run that stopped for a rerun, raised, or failed to compile, the browser
  keeps resending states for widgets that are no longer rendered. Those are unchanged,
  so they pass check 3 before check 4.
- In-form widgets write their mount defaults into the top-level map (`:975`), because
  only `fromUser:true` writes go to the form map.
- `clear_on_submit` defaults stage in the form map with `fromUser:true`.

### Per widget

| Widget | Backend `value_type` | Field the frontend sends (file:line) | Encoding and sentinels | Mismatch |
| --- | --- | --- | --- | --- |
| button, `form_submit_button`, `download_button`, `link_button` | `trigger_value` (`button.py:1891`, `:1504`, `:1631`) | `Button.tsx:61`, `FormSubmitButton.tsx:76` → `WSM:459-461`, `DownloadButton.tsx:143`, `LinkButton.tsx:86` | `true`, deleted after flush | no |
| `menu_button` | `string_trigger_value` (`menu_button.py:433`) | `MenuButton.tsx:147` | the label | no |
| checkbox, toggle | `bool_value` (`checkbox.py:584`) | `Checkbox.tsx:216` | written on mount | no |
| radio | `string_value` (`radio.py:600`) | `Radio.tsx:136` | the label. `index=None`: EMPTY until picked | **EMPTY** |
| selectbox | `string_value` (`selectbox.py:784`) | `Selectbox.tsx:69`; `shared/Dropdown/Selectbox.tsx:470-476`, `:652-655` | the label, or raw typed text with `accept_new_options` (**not trimmed**). `index=None` or a clear: EMPTY | **EMPTY** |
| multiselect | `string_array_value` (`multiselect.py:847`) | `Multiselect.tsx:130`; select all at `:450-468` | labels, `[]` when empty. "Select all" appends the visible unselected labels, capped by `maxSelections`. New options are raw. | no |
| slider: INT, FLOAT, date, time, datetime | `double_array_value` (`slider.py:1252`) | `Slider.tsx:443` | always doubles, also for INT. Dates are UTC microseconds. 1 or 2 items. Never `int_array_value`. | no |
| `select_slider` | `string_array_value` (`select_slider.py:582`) | `Slider.tsx:440` | labels. **A bad index gives `""`** (`Slider.tsx:129-133`) | no, but see the risk |
| `number_input` INT | **`double_value`** (`number_input.py:908`) | `NumberInput/utils.ts:241` `setIntValue` → **`int_value`** | `parseInt`. Out of range is never committed. An empty field with no default: EMPTY. | **YES: `int_value` against `double_value`, plus EMPTY** |
| `number_input` FLOAT | `double_value` | `utils.ts:244` | `None` or cleared: EMPTY | **EMPTY** |
| `text_input`, `text_area` | `string_value` (`text_widgets.py:919`, `:1374`) | `TextInput.tsx:888`, `:532`; `TextArea.tsx:96` | `value=None` untouched: EMPTY, then `""` after editing | **EMPTY, then `string_value`** |
| `chat_input` | `chat_input_value` (`chat.py:1135`) | `ChatInput.tsx:699` | `{data, fileUploaderState, audioFileInfo}`. `data` may be `""`. No mount write. | no |
| `date_input` | `string_array_value` (`time_widgets.py:2318`) | `DateInput.tsx:571` | `[]`, `["YYYY-MM-DD"]`, or a range `[]` / `[start]` / `[start, end]`, sorted (`dateInputUtils.ts:426-431`). Required and incomplete stages `[]`. | no |
| `datetime_input` | `string_array_value` (`time_widgets.py:1714`) | `dateTimeInputUtils.ts:358` | `[]` or `["YYYY-MM-DDTHH:mm"]`, no seconds | no |
| `time_input` | `string_value` (`time_widgets.py:1188`) | `TimeInput.tsx:950` | `"HH:MM"`, or `"HH:MM:SS"` when `step % 60 != 0`. `None` or cleared: EMPTY | **EMPTY** |
| `color_picker` | `string_value` (`color_picker.py:386`) | `ColorPicker.tsx:67` | the picker sends lowercase `#rrggbb`. **The mount value is the backend string as is.** | no |
| `pills`, `segmented_control` | `string_array_value` (`button_group.py:1486`) | `ButtonGroup.tsx:168`; label at `:65-71` | `"${icon} ${content}".trim()`. Single mode: `[]` or `[x]` | no, but see the icon risk |
| `feedback` | `string_value` (`feedback.py:404`) | `Feedback.tsx:193` | `""` when none or cleared, also on mount, otherwise `"N"` | no (never EMPTY) |
| `pagination` | `int_value` (`pagination.py:368`) | `Pagination.tsx:234` | 1-based page | no |
| `st.tabs` | `string_value` (`layouts.py:1376`) | `Tabs.tsx:325` (user), `:219` (backend sync) | the tab label. No mount write. `formId=""` | no |
| expander, popover | `bool_value` (`layouts.py:1829`, `:2248`) | `Expander.tsx:234`, `:223`; `Popover.tsx:184`, `:198`, `:150` | no mount write | no |
| dialog `on_dismiss` | `trigger_value` (`dialog.py:223`) | `Dialog.tsx:149` | | no |
| `file_uploader`, `camera_input`, `audio_input` | `file_uploader_state_value` | `FileUploader.tsx:265`, `:288`, `:303`; `CameraInput.tsx:549`, `:573`, `:593`; `uploadFiles.ts:101` | an empty message when cleared, with the field present | no |
| `data_editor` | `string_value` (`data_editor.py:1544`) | `DataFrame/hooks/useWidgetState.ts:353` | JSON, after the first edit | no |
| dataframe selection | `string_value` (`arrow.py:1408`) | `useWidgetState.ts:479`, `:549`, `:576`, `:663` | JSON | no |
| `ButtonColumn` | `string_trigger_value` (`column_config_utils.py:578`) | `useButtonColumnInteractions.ts:142` | `{"row","label"}` | field OK; **frontend form bug** (below) |
| Plotly, Vega, Pydeck, ECharts selections | `string_value` | `PlotlyChart/utils.ts:335`, `:364`, `:428`; `useVegaLiteSelections.ts:126`, `:177`; `useDeckGl.tsx:243`; `useEChartsSelections.ts:311` | JSON | no |
| Components v1 | **`json_value`** (`custom_component.py:210`) | `componentUtils.tsx:304` (arrow), `:311` (bytes), `:318` (json) | chosen per message by `dataType` | **YES: `arrow_value` / `bytes_value`, varying per message** |
| Components v2 state, triggers | `json_value` / `json_trigger_value` (`bidi_component/main.py:504`, `:519`) | `useHandleJsContent.ts:97`, `:121` | merged state; array of events on a synthetic ID | no |

### Mismatches, and how item 1 handles them

1. **`number_input` INT.** It registers `double_value` and sends `int_value`. Check 1's
   lossless pair accepts it.
   - The browser cannot exceed ±(2^53−1), because `number_input.py:810-826` caps the
     bounds.
   - AppTest always sends `double_value` (`testing/v1/element_tree.py:2580-2585`), which
     is accepted too.
   - Today `WStates.__getitem__` hides this by overwriting `value_type`. Item 1 keeps the
     arrived field on `Value.wire_field`.
   - Optional: have INT inputs register `int_value` in a follow-up, which would also fix
     what the agent `_encode` sends. Not needed in Phase 1: the agent sending
     `double_value` is accepted.
2. **EMPTY states** from `number_input`, selectbox, radio, `text_input`, `text_area`,
   and `time_input`.
   - Check 1 accepts the EMPTY form for every widget. It is the cleared form that
     `get_serialized` also produces (`session_state.py:307-312`).
   - Check 3 then compares `deserializer(None)` with the stored value.
   - EMPTY can arrive after a non-EMPTY field for the same widget (text: EMPTY → `""` →
     text), so check 1 must not remember the previous field.
3. **Components v1** sends `arrow_value`, `bytes_value`, or `json_value` per message.
   Handled by `accepted_value_fields` on its metadata (decision D5) and by
   `Value.wire_field` in `get_serialized`.
4. **No production code sends `int_array_value`.** The slider sends doubles, also for
   INT. Check 1 still accepts `int_array_value` for `double_array_value` widgets as the
   lossless pair the spec names. It costs nothing, and AppTest or the agent might use it.

### AppTest wire fields (`lib/streamlit/testing/v1/element_tree.py`)

AppTest's `_widget_state` properties send the registered `value_type` everywhere, apart
from INT `number_input`, which sends `double_value` (`:2585`) as the registration says.
The browser sends `int_value` there. Both are accepted, so AppTest needs no change for
check 1.

| Element | Line | Field |
| --- | --- | --- |
| `Button`, `DownloadButton` | `:733`, `:774` | `trigger_value` |
| `ChatInput` | `:979`, `:992` | `chat_input_value` |
| `Checkbox`, `Toggle` | `:1031`, `:3241` | `bool_value` |
| `ColorPicker` | `:1109` | `string_value` |
| `DateInput` | `:1230` | `string_array_value`, through `serde.serialize` |
| `ButtonGroup` | `:1611` | `string_array_value` |
| `Feedback` | `:1725-1727` | `string_value`: `""` or the index |
| `AudioInput`, `CameraInput`, `FileUploader` | `:1946`, `:2170`, `:2382` | `file_uploader_state_value` |
| `MenuButton` | `:2424` | `string_trigger_value` |
| `Multiselect` | `:2490` | `string_array_value` |
| `NumberInput` | `:2585` | `double_value` |
| `Pagination` | `:2677` | `int_value` |
| `Radio`, `Selectbox` | `:2748`, `:2819` | `string_value` |
| `SelectSlider` | `:2873` | `string_array_value` |
| `Slider` | `:2933` | `double_array_value` |
| `TextArea`, `TextInput` | `:3014`, `:3065` | `string_value` |
| `TimeInput` | `:3121` | `string_value` |
| `DateTimeInput` | `:3192` | `string_array_value` |

The *values* AppTest sends are not checked today, so `set_value` with an
out-of-constraint value flips from coerced to dropped (section 7).

### Risks from the audit to pin down with tests

- **`pills` and `segmented_control` labels with an icon.**
  - The browser rebuilds the label as `` `${icon} ${content}`.trim() `` from the proto's
    split. The backend label is `format_func(option)`.
  - They differ for a label with an icon and trailing whitespace: `"🔥 Fire "` becomes
    `"🔥 Fire"` in the browser.
  - That is already broken today: the deserializer falls back, so the click does
    nothing.
  - Item 2 would refuse it at debug level. Add a unit test that rebuilds the browser's
    label from each `ButtonGroupProto.Option` and asserts the validator accepts it.
  - If the label mismatches, map the browser's form in the serde's label counts. That is
    a one-line alias, and it also fixes the old bug.
- **`select_slider` sends `""` for a bad index.** It can only happen in a race where the
  options shrank. It is refused as `not_an_option` at debug level. Fine.
- **`selectbox` with `accept_new_options` sends raw, untrimmed text.** `one_of`'s "any
  non-empty text" must mean `value != ""`, not `value.strip()`.
- **`color_picker` writes the backend's string as is on mount.** The value is unchanged,
  so it passes check 3 even when an author default is `"#FFF"`. The validator still
  accepts `#rgb` in either case.
- **`ButtonColumn` clicks inside a form.** This is a frontend bug, reasoned through but
  not run.
  - The trigger goes into the form map (`WSM:975`), and then `removeInactive` drops it.
  - Or, after a submit, it is resent until the next prune. The backend would then see a
    repeated *active* trigger.
  - That is item 8 territory and does not affect Phase 1 checks: the trigger is accepted
    or refused like any `string_trigger_value`.
  - Track it as a separate frontend issue.
- **Page change.** `getActiveWidgetStates` (`App.tsx:2381-2398`) filters the page-change
  message by element IDs only, so tabs, expander, popover, and dialog states are
  missing from it.
  - Item 3's page-change prune therefore drops those IDs from `rendered_ids`. The new
    page's run adds them again if they are still rendered.
  - A correct browser cannot send a changed value for them in that one message, so
    there is no false positive.

---

## 5. Hot-path performance

`on_script_will_rerun` runs on every rerun of every session, and the browser sends its
whole widget map each time.

### Cost per message

| Case | Today | After |
| --- | --- | --- |
| Unchanged entry, most of every message | metadata lookup; `__getitem__` deserializes and caches a `Value`; one `!=` | the same metadata lookup, deserialize, and `!=`, run once, because `_call_callbacks` reuses the result. **Added:** one `frozenset` membership test on the wire field, and one `WhichOneof` call, which today's `__getitem__` already makes. |
| Changed scalar | as above, plus the callback | + one set lookup (`rendered_ids`, item 3) and the validator: O(1) for bounds, O(len) for text length |
| Changed option widget | | + building the label `Counter` once per serde instance, O(#options). The serde is re-created every run, so this happens once per changed widget per run. |
| Changed list | | O(len(list)) |
| Entry with no metadata | `KeyError` in `__getitem__` | one set insert (`_unregistered_client_ids`), and an active-trigger test |

### Rules to keep it there

- **No `latest` dict.** Iterate `self._new_widget_state.states` after
  `set_widgets_from_proto`, which already deduplicates by ID (decision D3).
- **No second pass in `_call_callbacks`.** Path 1 and Path 2 iterate the changed IDs
  only. Today Path 2 visits *every* state (`:977-992`), so this is a small win.
- **`accepted_value_fields`** returns `metadata.accepted_value_fields or
  _DEFAULT_FIELDS[metadata.value_type]`. That is a dict lookup, with no allocation.
- **No wire form is stored.** `Value` gains one slot (`wire_field`), so memory stays
  O(1) per entry.
- **Registration builds nothing new.**
  - `validator=serde.validate` is a bound method, like the serializer and deserializer
    today.
  - The label counts are built lazily (`functools.cached_property`). The option serdes
    are plain classes with an instance `__dict__`, so it works.
  - `register_widget`'s new checks are an emptiness test plus two O(1) set memberships
    (`_unregistered_client_ids`, `_pending_resync`) and one `rendered_ids.add`.
- **The `rendered_ids` prune** is O(#rendered), and runs only where
  `_remove_stale_widgets` already loops over all states and `_old_state`.
- **Logging** formats strings only on a refusal. The debug path checks
  `_LOGGER.isEnabledFor`.

### Benchmark to add

There are **no existing session-state benchmarks**, although the spec says "next to the
existing session-state ones". Python benchmarks use `pytest-benchmark` with
`@pytest.mark.performance` (`lib/tests/conftest.py:129-166`) and run under
`make python-performance-tests` (`Makefile:207-215`). The `run-performance` label runs
them in CI (`.github/workflows/performance.yml`).

Add `lib/tests/streamlit/runtime/state/session_state_perf_test.py` in commit 1.3, with
three cases:

1. 1,000 checkbox and text widgets registered, then a `WidgetStates` with all 1,000 and
   one changed, through `on_script_will_rerun` → `on_script_finished`.
2. A 10,000-option selectbox whose value changes, which covers the lazy `Counter`
   (item 2 makes this meaningful).
3. A `data_editor`-sized `string_value` payload of about 20 MB under
   `server.maxWidgetStateSize`, unchanged. This measures the deserialize-and-compare
   path, which item 6 later changes.

Budget: no measurable regression in case 1. Run it on `develop` (with the test file
cherry-picked) and on each PR with `--benchmark-compare`.

---

## 6. Key decisions and trade-offs

### Where the spec is ambiguous, contradicts the code, or is infeasible as written

- **D2: callback order.**
  - The spec's boundary sample returns `frozenset(changed)`, and `_call_callbacks`
    iterates it. Callback order would then be arbitrary.
  - Today callbacks run in message order: `_new_widget_state` insertion order. The agent
    API even sorts its states, "so they follow the order the snapshot recorded the
    elements in" (`widget_writes.py:389-394`).
  - **Resolution:** `changed` is an ordered `tuple[str, ...]`. `rejected` stays a
    `frozenset`.
- **D3: the `latest` dict.**
  - The sample builds `{state.id: state for state in states.widgets}`. That is an extra
    dict per message.
  - `set_widgets_from_proto` already leaves exactly the last entry per ID, in first-seen
    order, in `_new_widget_state.states`.
  - **Resolution:** iterate that. Same semantics, no extra allocation.
- **D4: Components v2 Path 2 must see only changed IDs.**
  - Today Path 2 visits every state (`:977-992`).
  - If it kept doing that, a refused `json_value` would be dropped from
    `_new_widget_state`, `get()` would return `None`, and `_dispatch_json_change_callbacks`
    would diff `{}` against the old map. **Every key's callback would fire.**
  - The spec says Path 2 "sees only the entries the boundary kept". The plan makes both
    paths iterate `changed`, which is equivalent for accepted entries: an unchanged
    entry has an empty diff and no active trigger.
- **D6: `menu_button` is missing from item 2's widget list.**
  - Item 2 "deletes `_validate_options`". But `_encode_trigger` also uses it for
    `string_trigger_value` (`widget_writes.py:940`), which is `st.menu_button`.
  - **Resolution:** `MenuButtonSerde.validate` uses `one_of`. Its deserializer keeps
    mapping an unknown label to `None`. Duplicate labels already raise (`:383-388`), so
    there is no ambiguity.
- **D7: `feedback` appears in items 2 and 4.**
  - Item 2 says "Closed option sets … `feedback`". Item 4 says "`feedback`: `""` or an
    index in range".
  - The indexes *are* its options, so implement it once, in item 2. Item 4 has nothing
    left for it.
  - The `int()` raise for non-numeric text stays, and check 2 refuses that as
    `unreadable`, at warning level. A correct browser never sends it.
  - **Correction to commit 2.3:** do not make the feedback deserializer pass non-numeric
    text through.
- **D9: text defaults past `max_chars`.**
  - The tech spec drops the text serdes' slice "entirely". That also stops truncating an
    author's `value=` default: `TextInputSerde.deserialize` slices `self.value` too
    (`text_widgets.py:74-76`).
  - The product spec's contract says "widget defaults keep their current rules".
  - The code settles it: the browser shows and **echoes the full `element.default` on
    mount** (`TextInput.tsx:217`, `:874-875`).
    - If the server kept truncating the default, the echo `"abcdef"` would differ from
      the stored `"abc"`, and the validator would refuse it as `too_long`. That is a
      false positive, and the parity gate would catch it.
    - With the slice dropped, the echo is unchanged and passes.
  - **Resolution:** follow the tech spec. List it as a behavior change next to the
    session-state case: "a `value` default longer than `max_chars` is returned as
    written, as the browser shows it".
  - This also fixes `max_chars=0` returning `""` for any default today.
  - Reword the product spec's contract item 4.
- **D10: which option a shared label resolves to.**
  - The spec says `create_mappings` "resolves it to the last option with that label, as
    today". That holds for selectbox, radio, select_slider, pills, and segmented_control.
  - `MultiSelectSerde.deserialize` uses `formatted_options.index(v)`, so it picks the
    **first** (`multiselect.py:176`).
  - **Resolution:** keep each widget's current behavior ("as today"), and fix the spec
    sentence.
- **D11: log levels.**
  - The spec says debug "when a correct browser can cause it (`not_rendered`, and option
    or bound violations, which a sync race can produce)".
  - A sync race can also produce:
    - `disabled`: a `run_every` rerun disables W before the click lands
    - `too_long`: `max_chars` lowered in a race, when the key keeps the ID
    - `empty_required`: `required` flips from false to true; it is outside keyed identity
  - **Resolution:** `_RACE_KINDS = {not_rendered, disabled, not_an_option,
    too_many_items, out_of_range, too_long, empty_required}` log at debug level. The
    others are protocol or shape errors a correct browser never sends, and log at
    warning level: `wrong_type`, `unreadable`, `duplicate_items`, `bad_shape`,
    `malformed`.
- **D15: benchmarks.** "Next to the existing session-state ones": there are none
  (section 5).
- **D18: URL behavior the spec calls preserved but that changes.**
  - Today the slider and `date_input` deserializers do **not** sort a reversed range,
    and do not cap a date range at 2 items. A URL `?s=80&s=20` seeds `(80, 20)`, and
    `?d=a&d=b&d=c` seeds three dates (inventory, "pass").
  - After item 4, `validate` refuses those, so URL seeding would clear the parameter.
  - **Resolution:** the URL repair also **sorts a reversed range**, using an
    `{"order": True}` detail on `bad_shape`. That is friendlier, and it matches the
    browser and `select_slider`'s deserializer. A wrong item count clears the
    parameter. Note both in the changelog: only hand-edited links are affected.
  - `"#ffffff\n"` in a URL is now cleared too.
- **D24: the URL seeding `except`.**
  - `_seed_widget_from_url` catches only `(ValueError, TypeError, IndexError)` (`:1996`).
  - `int(inf)` in the INT `number_input` deserializer raises `OverflowError` today, so
    `?n=inf` raises in the app.
  - **Resolution:** item 4's deserializer guards `isfinite` before `int()`. Item 2 widens
    the `except` to `Exception`, because a validator may raise anything, and logs at
    debug level.
- **D37: unpacked arrays are protobuf containers.**
  - `unpack_widget_state_value` returns `RepeatedScalarContainer` for array fields
    (`common.py:135-136`), not a `list`.
  - Validators must use `len()`, iteration, and indexing only. `isinstance(x, list)` is
    false, and `==` against a list is element-wise in upb but not guaranteed.
  - The helpers take `Sequence` and convert once with `list(...)` where they count.
    Tests must use real protos, not lists.
- **Required docs (D14).**
  - The product spec says to update the docstrings that call `required` "client-side
    only" when item 5 *or* 7 lands. After item 5 the note is still half true: an
    untouched empty required field in a form can still be submitted.
  - **Resolution:** item 5 rewrites the six notes to say what the server now enforces
    and what waits for the form rule. Item 7 then removes the caveat.
- **The URL correction for a disabled bound widget (D13).**
  - The spec requires a forward message. It does not say when.
  - Sending it on every rerun would rebroadcast `page_info_changed` for parameters the
    frontend already removed. `register_widget` avoids that today with
    `discard_param_no_forward_msg`.
  - **Resolution:** correct only when the URL would have seeded: initial load or history
    navigation, with a parameter present in `get_initial_value(user_key)`.

### Design choices

- **D1: stack order 1, 2, 4, 5, 3** (section 3). The trade-off is the reordering cost
  against the spec's ranking.
- **D5: Components v1 wire fields.**
  - Use a `WidgetMetadata.accepted_value_fields` override, set only by
    `custom_component.py`.
  - The alternative is a special case keyed on `json_value`, but Components v2 also
    registers `json_value` and must not accept bytes.
- **D8: where the registration check for unregistered entries runs.**
  - It runs before `_handle_query_param_binding`. A value dropped in a new session then
    lets the URL seed on initial load, which is the shareable state.
  - It runs after the incoming-wire capture, so the drop can clear
    `incoming_serialized_value(s)`.
- **D12: the parity gate uses the existing hidden `global.e2eTest` option.** The e2e
  conftest sets it (`conftest.py:1819`), and `starlette_websocket.py:566` already uses
  it. So there is no new config option, which keeps "no kill switch" literally true.
- **D17: `ElementState.options` is reduced, not deleted.**
  - The product spec's table says to delete it. The same spec keeps "option labels as
    strings" agent-specific.
  - The labels decide whether a JSON number names an option, as for an int-option
    selectbox or `st.feedback`, or is refused for free text.
  - Deleting them would either refuse `12` for `options=[12, 24]`, or accept `5` for a
    text input.
  - **Resolution:** keep the field under the same name, so `snapshot_test.py` needs no
    churn. Use it only in `_as_string` and in error listings, and let the validator
    decide membership.
- **D19: the agent's "stored value".** It is `session_state.get_widget_value(id)`, the
  value compaction would carry into the next run's `_old_state`. Its wire form is that
  value serialized with `metadata.value_type`.
- **D20: the `rendered_ids` prune on early stop runs only when
  `ctx.has_script_started`.** A callback that raises or calls `st.stop()` sets
  `premature_stop` before anything has registered, and pruning then would empty the set.
- **D21: `SessionState.clear()`**, called on a clear-cache request, resets the new
  pending sets. It keeps `widget_metadata` and `rendered_ids`, as it already keeps
  metadata.
- **D27: AppTest drops values exactly like the browser**, as the spec says. Tests that
  assert coercion through `set_value` flip (section 7). Making `set_value` raise is a
  follow-up.
- **D29: `multiselect`'s `_check_max_selections` stays.** After the boundary, a resolved
  value over the limit can only come from the author's `default` or `st.session_state`,
  so its message, which blames `default`, becomes accurate.
- **D30: what "stop replacing" protects, and the `button_group` exception.**
  - Check 6 calls the validator with the **raw** `ui_value`. So a deserializer that
    replaces a value with the default can never let a refused value through.
  - The replacement only matters when it *equals the stored value*. Then the entry reads
    as unchanged, passes silently, and gets no log and no `set_value`. That is the gap
    the spec's open question 1 closes, and it is cosmetic, not a security hole.
  - `button_group`'s `session_state_fallback` recovery deliberately produces
    "unchanged" for a stale label after a relabel. A correct browser sends that echo
    (`button_group.py:167-174`).
  - **Resolution:** keep that recovery. Drop the plain *default* fallbacks everywhere,
    as the spec asks.
- **D31: the parity gate and sync races.**
  - The spec says to "fail on any" refusal, and also says that sync races make a
    correct browser's value refusable.
  - E2E apps with server-initiated reruns can hit those races nondeterministically,
    making the gate flaky: `run_every` fragments, a `st.rerun` from another fragment,
    and dynamic options.
  - **Resolution:** keep "fail on any", because over-strict validators are the main risk
    and their kinds overlap with race kinds.
  - Add `@pytest.mark.allow_refused_widget_values(reason=...)` for tests that race on
    purpose.
  - After the first full CI run on PR A, triage each failure: it is either a validator
    bug or a race that needs the marker. Keep the list short and reviewed.

### Lines changed per item

These are estimates from the code read for this plan. Tests dominate.

| Item | Production | Tests | Notes |
| --- | --- | --- | --- |
| 1 | ~650 | ~900 | `widget_checks.py` ~230; `session_state.py` ~+220/−70; `common.py` and `widgets.py` ~70; agent ~+50/−25; conftest ~70; docs ~40 |
| 2 | ~380 | ~550 | 7 serdes at ~25 each; deserializer changes ~40; URL validate and repair ~60; agent ~−110/+40; snapshot ~−20 |
| 3 | ~150 | ~380 | `rendered_ids` and prune ~60; script runners ~20; check 4 and the agent mapping ~15 |
| 4 | ~520 | ~700 | helpers ~150; 11 serdes at ~20 each; deserializer simplifications ~−80; URL truncation and sort repair ~50; agent ~−40 |
| 5 | ~170 | ~320 | `is_empty` ~30; 7 serdes at ~10 each; docstrings ~60 |
| **Total** | **~1,870** | **~2,850** | about 4.7k lines, split across five PRs of 0.5k to 1.6k each |

---

## 7. Test strategy

### Python unit tests

**Pure checks: `lib/tests/streamlit/runtime/state/widget_checks_test.py`**

- New, with pytest functions and `parametrize`.
- Every helper, accept and refuse.
- The edges from the inventory:
  - astral characters against `max_chars`, and `max_chars=0`
  - the ECMAScript whitespace set against `str.strip()`
  - partial and start-only date ranges
  - lossless numeric fields at ±2^53
  - fractions for every integer-valued widget
  - a `json_value` that fails `json.loads`
- **The accept cases must include every sentinel and layout the shipped frontend
  sends**, taken from section 4. The parity run catches an over-strict validator only if
  some e2e app happens to send that value:
  - EMPTY states
  - feedback `""`
  - shared labels, and "Select all"
  - `accept_new_options` with untrimmed text
  - `"HH:MM:SS"` with `step=60`
  - `YYYY-MM-DDTHH:MM`
  - lowercase and uppercase hex
  - `[]` and `[start]` date ranges
  - INT `number_input` as `int_value` and as `double_value`
  - the slider as doubles
  - Components v1 bytes and arrow
  - pills labels with icons

**Forged browser messages: `AppTest._run(widget_state=...)`**

- `lib/streamlit/testing/v1/app_test.py:625`. It sends exactly the given states, through
  the real `ScriptRunner` path into `on_script_will_rerun`.
- A shared helper in `lib/tests/streamlit/testing/forged_states.py`:

  ```python
  def forged(element_id: str, **field_value: Any) -> WidgetStates
  def forged_many(*states: WidgetState) -> WidgetStates
  ```

- Per widget, in that widget's existing `*_test.py` or in one new
  `lib/tests/streamlit/runtime/state/client_value_checks_test.py`. Prefer the new file:
  it keeps the boundary contract in one place, as a table of `(app, field,
  forged_value, expected_return, callback_fired)`.
- For every refusal, assert all four:
  1. the callback did not fire
  2. the previous value is kept, not the default, when they differ
  3. `set_value` is set on the widget proto in the next delta: read `at._tree` or the
     proto through `at.get(...)`
  4. an unchanged default passes

**Session-state scenarios: `lib/tests/streamlit/runtime/state/session_state_test.py`**

Each scenario is a `SessionState` driven directly, or through AppTest where a script is
needed:

- A widget map sent to a **new session**:
  - values are kept
  - an empty `required` default passes (item 5)
  - a shared `format_func` label passes (item 2)
  - no callback fires
  - a violating entry falls back to the default with `set_value`
  - a trigger in the map is dropped
- A message that **repeats an ID** is judged on its last entry, for callbacks and for
  replay capture.
- A value refused for a widget **outside a fragment** is corrected at the next full run
  (item 3 pending re-sync).
- `st.stop()` or an exception **before a widget registers** keeps its value. A forged
  trigger for it is then refused (item 3).
- **Programmatic text** past `max_chars` stays as written and fires no `on_change`
  (item 4).
- **The `run_every` hide race**, replayed:
  1. run 1 renders W
  2. run 2, a fragment `run_every`, hides W and prunes it
  3. a message with W's trigger is refused
- **The interrupted-registration race**, replayed:
  1. a run registers W with new options, then `st.rerun()` interrupts it
  2. an old option is sent; it is checked against the newer options and dropped
  3. the previous value is kept

**Script runner: `lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py`**,
which drives a real `ScriptRunner`:

- A page-change message adds no ID to `rendered_ids`.
- The previous page's widgets are refused once the new page's run completes.
- AppTest does not exercise this ordering.

**URL binding: `session_state_test.py` and `query_params_test.py`**

- A disabled bound widget ignores its parameter on initial load and on history
  navigation, and the parameter is corrected or removed. Assert the `page_info_changed`
  forward message.
- Items 2 and 4 keep these seeding results:
  - `?q=abcd` with `max_chars=3` → `"abc"`; with astral text, the UTF-16 count
  - `?n=2.9` → `2`
  - out of range → cleared
  - unknown option → cleared
  - unknown `select_slider` label → that position's default
  - legacy date layouts → seeded
  - reversed range → sorted (D18)
  - repaired value equal to the default → cleared

### Agent API tests

In `lib/tests/streamlit/runtime/agent/widget_writes_test.py` (harness at `:104-175`) and
`interaction_test.py`:

- **Per item, new `invalid_value` cases.**
  - item 1: wrong type and unreadable, through the shared check
  - item 2: the option messages list the options
  - item 4: the bound is named, for example `2.5` sent to an INT input, which is
    refused rather than truncated
  - item 5: `""` sent to a filled required text input
- **Deleted checks keep their behavior.** The existing `_validate_options` and
  `_check_readable` cases keep their codes and the key words of their messages.
- **Wire comparison.**
  - A value whose wire equals the stored one never reaches the validator.
  - `int_value` against `double_value` runs the validator and passes.
  - `null` sent to an empty `required` pills is a no-op.
- **Navigation.** `query_params` on a navigation request cannot set a disabled bound
  widget (item 1).

### E2E parity gate

**Implementation** (commit 1.7):

1. **Server side.** Under `global.e2eTest`, which `start_app_server` always sets
   (`conftest.py:1819`), `widget_checks.log_violation` logs **every** refusal at warning
   level, with the fixed marker `Refused a client value for widget`, and without dedup.
2. **Capturing output.**
   - The server's stdout and stderr already go to a temp file (`AsyncSubprocess.start`,
     `conftest.py:351-366`), but it is read only once, at module teardown (`:603`).
   - Switch to `NamedTemporaryFile(delete=False)`, and add `read_output(start: int) ->
     tuple[str, int]`, which reads through a **separate** handle.
   - Seeking the shared write handle would move the child's write offset, because the
     forked process shares the open file description.
3. **The fixture.** An autouse function-scoped fixture `_fail_on_refused_widget_values`
   depends on `app_server`:
   - it records the offset before the test
   - after the test it reads the new output, and on the marker calls
     `pytest.fail("... server refused a widget value a browser sent: <line>")`
   - it is skipped when `app_server` is `None` (external modes), and under
     `@pytest.mark.allow_refused_widget_values`
4. **`app_server` teardown** also greps the remainder, so a refusal logged after the
   last test's teardown still fails the module.
5. **Register the marker** in `e2e_playwright/pytest.ini`.
6. **Other server starters.** Tests that start their own server through
   `start_app_server` with per-test env do not use `app_server`. Their fixtures can call
   the same `assert_no_refused_widget_values(proc, start)` helper. List and update them
   in 1.7.

**Run locally**

- Build the frontend first, from inside `frontend/`, with `mise exec node@24 -- yarn
  build` or `make frontend-fast`.
- Then run `make run-e2e-test e2e_playwright/st_button_test.py`, and the same for the
  other touched files.
- The policy blocks a bare `uv run pytest e2e_playwright/`. The full suite runs in CI
  (`.github/workflows/playwright.yml`), where the gate is on for every test.
- To check that the gate itself works: temporarily make a validator refuse everything
  and run one e2e file. Expect the fixture to fail it. Do not commit that change.

**New e2e tests** (commit 1.7), covering only what a correct browser can produce:

- **Self-disabling button returns `True`.** In `st_button`.
- **Values survive a reconnect to a new session.** A new module with
  `--server.disconnectedSessionTTL=0`.
- **A link naming a disabled bound widget.** In `st_query_params`.
- **Re-sync** needs a refusal, which a correct browser produces only in a race. Cover it
  in unit tests (`set_value` asserted), not in e2e. If one is added later, mark it
  `allow_refused_widget_values`.

### Existing tests that will change behavior

Found by grepping and reading.

**Item 1: `lib/tests/streamlit/runtime/state/session_state_test.py`**

- **The 26 direct `ss._call_callbacks()` calls**, plus 1 in `widgets_test.py`.
  - They stage `Value`s with `set_from_value` and rely on `_call_callbacks` to find the
    changes, through helpers `_state_with_changed_widgets` (`:1257`) and
    `_call_callbacks_in_main_script` (`:1282`).
  - The new signature takes the changed IDs. Add a test helper `_changed_ids(ss) ->
    list[str]` that compares, as `_widget_changed` did, and pass it at each call site.
  - Test-only churn: about 30 lines. Do not add a production default of "compare
    everything".
- **The #16209 register-time tests (`:5860-6120`).** They inject a `Value` with
  `set_from_value` and call `register_widget` directly, which bypasses the boundary.
  - `test_discards_incoming_value_for_disabled_widget` (`:5872`),
    `test_disabled_keyless_widget_discards_incoming_value` (`:5987`), and
    `test_disabled_widget_drops_forged_value_alongside_programmatic_set` (`:5955`):
    rewrite them to send a proto through `on_script_will_rerun`. Same assertions,
    including `value_changed`.
  - `test_disabled_widget_first_run_uses_default` (`:5918`): "even if a value is already
    present (e.g. from a reconnecting client)". Rewrite as an unknown-ID proto through
    `on_script_will_rerun`, then `register_widget`. Check 5 at registration gives the
    default.
  - `test_disabled_widget_clears_incoming_serialized_value` (`:6056`): rewrite through
    the unregistered path.
  - **Flips:** `test_disabled_url_bound_widget_keeps_seeded_value` (`:6006`) and
    `test_disabled_url_bound_widget_url_wins_over_forged_value` (`:6030`).
    - Today they assert the URL seeds a disabled widget.
    - After item 1 the URL is ignored: the result is `"default"`, and `remove_param`
      sends a forward message.
- **Callback suppression tests.** `test_disabled_widget_callback_is_suppressed`
  (`:6123`), `..._multi_callback_is_suppressed` (`:6141`), and
  `test_disabled_widget_change_does_not_force_app_wide_rerun` (`:2075`) stage a changed
  disabled widget and call `_call_callbacks` directly.
  - After 1.4, `_call_callbacks` no longer checks `disabled`. Move them to the boundary:
    `_check_incoming_widget_states` refuses the entry, and it never reaches
    `_call_callbacks`.
- **Unchanged.** The AppTest tests `test_disabled_checkbox_ignores_forged_value_and_callback`
  (`:6170`) and `test_disabled_button_ignores_forged_click_and_callback` (`:6213`) keep
  their assertions.
- **`value_type` overwrite.** Any test asserting that `metadata.value_type` follows the
  incoming field. None was found by grep in `session_state_test.py`. Grep again in
  `widgets_test.py` and in `lib/tests/streamlit/components/` when implementing.

**Item 2**

- `button_group_test.py:146` `test_single_select_deserialize_unknown_value` and `:233`
  `test_multi_select_deserialize_unknown_value`: assert the default / drop. With D30,
  they flip to pass-through only when there is no session fallback.
- The session-fallback tests (`:255`, `:304`, `:331`, `:449`, `:476`, `:501`) **stay**.
- `select_slider_test.py:838`
  `test_select_slider_serde_deserialize_unknown_value_uses_default_index` and `:848`
  `..._range_with_unknown_value`: flip to label pass-through. The URL repair keeps the
  old end result, so add URL seeding tests for it.
- `feedback_test.py:108` `test_deserialize_out_of_range_index_returns_default`: flips
  to returning the integer. `:162`, an invalid session-state value, stays.
- `multiselect_test.py:491` `test_over_max_selections_initialization`: the author
  default still raises. It **stays**.
- No existing AppTest test sends more than `max_selections` through the client path.
  The raise at `multiselect.py:862` is untested for client values, so add one in 2.2.
- `multiselect_test.py:839`, `selectbox_test.py:822`, and `menu_button_test.py:320-338`
  (pass-through or no click) are **unchanged**.
- `widget_writes_test.py`:
  - **`test_json_type_check` / option tables (`:433-460`).** `not_an_option`,
    `listing_is_capped`, `feedback_lists_numbers`, and `over_max_selections` keep their
    codes. Their messages come from `_violation_error`; keep the substrings.
  - **`decimal_label_as_a_number`.** The message gains quotes (`'0.1' is not one`).
  - **`menu_unknown_option`.** The message comes from the validator detail.
  - **The shared label case.** The agent refusing a shared label stays, but an
    *unchanged* shared label (equal wire) is now accepted. Add a case for that.

**Item 4**

- `number_input_test.py:1000` `test_serde_resets_out_of_range_to_default` and `:1013`
  `test_serde_resets_non_finite_float_to_default`: flip to "deserialize returns the
  value; validate refuses it". Rewrite them as `validate` tests.
- `slider_test.py:1061`, `:1077`, `:1090`, `:1103`, which cover wrong length,
  out-of-range, and non-finite (single and range): the same rewrite.
- `slider_test.py:684` `test_should_raise_exception_when_session_state_value_out_of_range`:
  programmatic. It **stays**.
- `select_slider_test.py:827`
  `test_select_slider_serde_deserialize_wrong_length_falls_back_to_default`: rewrite.
- `date_input_test.py:1017`, `:1053`, `:1067` (invalid format, out of bounds single and
  range), `datetime_input_test.py:824`, `:854`, and `time_input_test.py:504`: rewrite as
  validate and URL tests.
- `date_input_test.py:897` and `number_input_test.py:603`: session-state value out of
  range resets. They **stay**, as reconciliation.
- `pagination_test.py:61` `test_deserialize_out_of_range_returns_default`: rewrite.
- `color_picker_test.py`: the deserialize fallback tests flip, and URL tests keep their
  results.
- `chat_test.py:1037` `test_deserialize_cuts_text_past_max_chars` and `:1045`
  `..._with_files`: flip. The deserializer no longer cuts; `validate` refuses past the
  limit, and `max_chars=0` is no limit. `chat_test.py:156` and `:625` (`max_chars`
  proto) **stay**.
- Text input and text area deserialize tests that assert truncation, and any AppTest
  `set_value("abcdef")` with `max_chars` expecting `"abc"`: flip to dropped.
  `text_input_test.py:1011` and `text_area_test.py:438` (`bind` with `max_chars`) need
  a URL truncation assertion.
- `widget_writes_test.py`:
  - `fraction_to_a_whole_number_truncates` (`:411`): flips to `_Refused("whole")`.
  - `integer_past_int64_resets` (`:686-687`): flips to `_Refused`, with `out_of_range`
    or `wrong_type` past 2^53.
  - `chat_past_max_chars` (`:729-730`): flips to `_Refused("at most 8")`.
  - `over_a_range` (`:450-454`): keeps its code, with the message from `bad_shape`.
- `session_state_test.py:5565-5700` and `:5806-5840`, the `max_array_length` and
  `_sanitize_url_array` tests: **unchanged** in Phase 1. They move with the URL-binding
  refactor.

**Item 5**

- `widget_writes_test.py:726` and `widget_writes.py:957-958`: the chat comment
  changes, and the behavior stays.
- **AppTest flips:**
  - `text_area_test.py:544` `test_text_area_required_is_exposed_in_app_test`:
    `set_value("")` after `"Foo"` (`:565-566`) is now refused, and the value stays
    `"Foo"`.
  - `datetime_input_test.py:449` `test_datetime_input_required_is_exposed_in_app_test`:
    `set_value(None)` after a value (`:470-471`) is `empty_required`, and the value
    stays.
- **Still passes, for a different reason:** `time_input_test.py:380`
  `test_required_time_input_accepts_apptest_none`. `None` to `None` is unchanged. Update
  its docstring.

**Item 3**

- Tests that forge a trigger for a widget the current run did not render and expect the
  callback, such as the hidden button in section 2's reproduction: flip. Grep
  `session_state_test.py` for `on_script_finished(` followed by a value for a stale ID.
- `script_runner_test.py`: page-change tests may need `rendered_ids` assertions.

**E2E**

- None is expected to change behavior: a correct browser is never refused.
- The parity gate itself is the check. Tests that *rely* on today's coercion through a
  URL (`?q=` past `max_chars`, out-of-range `?n=`) keep their results through the URL
  repair.
- A reversed range in a URL is now sorted (D18). Grep `st_slider_test.py`,
  `st_date_input_test.py`, and `st_select_slider_test.py` for reversed query values.

**More item 1 changes, from the test survey**

- **`script_runner_test.py:1065`, `:1111`, `:1199`** (`test_calls_widget_callbacks*`)
  patch `_call_callbacks` and assert it was called once. With the new positional
  `changed_widget_ids`, `assert_called_once()` still holds. An `assert_called_once_with()`
  needs the argument.
- **`session_state_test.py:2940` `test_widget_changed`.** Replace it with a boundary test
  of `CheckResult.changed`.
- **`WStateTests.get_serialized` (`session_state_test.py:265-306`)** keeps working,
  because `Value.wire_field` defaults to `None` and falls back to `metadata.value_type`.
  Add one case where the arrived field differs.
- **AppTest sends id-only (EMPTY) states** in many places. All of them must be accepted
  by check 1, which the plan does for every widget:
  - chat input, `element_tree.py:973-974`
  - uploaders with no files, `:1934`, `:2365`
  - menu button, `:2422`
  - `None` values of `NumberInput`, `TextInput`, `TextArea`, `TimeInput` (`:2584`,
    `:3013`, `:3064`, `:3120`) and `Radio`, `Selectbox` (`:2747`, `:2818`)
  - non-int pagination, `:2675-2680`
  - post-clear form state, `:3988-3996`
- **AppTest resends `trigger_value=False` for every button on every run**
  (`element_tree.py:730-734`). These triggers are inactive and unchanged, so check 3
  passes them.
- **The pagination id-only state test.** `element_tree_test.py:2201`
  `test_pagination_invalid_session_state_restores_default` must stay green. Its comment
  at `element_tree.py:2669-2670` becomes stale.

**More item 4 changes, from the test survey**

- `color_picker_test.py:281` `test_invalid_value_falls_back_to_default` and `:310`
  `test_double_hash_falls_back_to_default` flip to a validator refusal. `:294`
  `test_empty_string_returns_default` **stays**: `""` still means "unset".
- `datetime_input_test.py:864`, above max, flips. `:844` `..._empty_returns_default`
  **stays**.
- `select_slider_test.py:859`, which sorts ascending, **stays**: the sort is a kept
  conversion.
- `datetime_input_test.py:474` `test_datetime_input_min_max_validation` still passes,
  but only because the kept value equals the default. Strengthen it with a non-default
  previous value.

**AppTest already enforces some constraints before sending.** These are unchanged, and
they mean some forged-value tests must call `_run(widget_state=...)` directly:

- `.input()` drops text past `max_chars` (`element_tree.py:3027-3035`, `:3078-3086`).
- `Selectbox` and `Radio` raise `ValueError` for unknown labels (`:2713-2718`,
  `:2771-2779`).
- `Pagination.set_value` checks its range (`:2641-2652`).
- A disabled widget raises `AppTestError` (`:533-546`).

**Must stay green: the regression net for the URL path**

The spec keeps URL truncation and fallback, so these e2e and unit tests must *not*
change result:

- Text truncation: `st_text_input_test.py:711`, `st_text_area_test.py:469`.
- Fallback and clear:
  - `st_number_input_test.py:668`, `:691`, `:705`
  - `st_slider_test.py:431`, `:450`, `:461`, `:504`, `:514`, `:579`
  - `st_select_slider_test.py:318`, `:328`, `:396`, `:408`, `:424`
  - `st_date_input_test.py:755`, `:785`
  - `st_datetime_input_test.py:483`, `:494`
  - `st_time_input_test.py:400`
  - `st_color_picker_test.py:267`
  - `st_multiselect_test.py:919`, `:935`, `:985`
  - `st_radio_test.py:453`, `:484`
  - `st_selectbox_test.py:796`, `:825`
  - `st_tabs_test.py:609`
  - `st_toggle_test.py:289`
  - `st_checkbox_test.py:330`
- Unit: `SeedWidgetFromUrlTest` (`session_state_test.py:5186-5720`). Its case at
  `:5248`, "the deserializer fell back to the default", needs a validator-based
  rewrite. Its synthetic deserializers no longer encode the contract.
- Agent: `interaction_integration_test.py:1101`
  `test_sending_every_reported_value_back_changes_nothing`, across 25 widgets under the
  stricter wire comparison, and `:1175` `test_a_refused_write_runs_nothing`.
- AppTest dynamic bounds and options are reconciled after registration, as today:
  - `number_input_test.py:730`, `:768`, `:806`, `:840`
  - `date_input_test.py:661`, `:709`, `:801`, `:849`
  - `selectbox_test.py:458`, `:497`, `:551`
  - `multiselect_test.py:956`, `:977`, `:1004`, `:1032`
  - `select_slider_test.py:490`, `:543`
  - `session_state_test.py:2483`

**New tests with no existing counterpart:**

- an agent `query_params` navigation that sets a disabled bound widget (near
  `interaction_integration_test.py:626`, `:679`, `:697`, `:1644`)
- a disabled back/forward case in `st_query_params_history_test.py`, next to `:30`,
  `:59`, `:99`
- AppTest client values that are over `max_selections`, out of range, a reversed range,
  or a malformed date or color

---

## 8. Top risks and open items for review

1. **False positives against a correct browser.** This is the spec's main risk, and the
   one most likely to show up as user-visible drops.
   - **Over-strict validators.** Section 4 lists every sentinel and layout to accept,
     and section 7's helper tests must include each one.
   - **Label rebuilding in `pills` and `segmented_control`.** Icon plus trailing
     whitespace mismatches, as it already does today.
   - **The parity gate's own flakiness** in apps with server-initiated reruns (D31).
   - **The text default past `max_chars`.** The default *must* be returned as written,
     or the browser's mount echo is refused (D9).
2. **The spec's boundary sample orders callbacks wrongly.** It uses a `frozenset`
   (D2), and Components v2 Path 2 would fire every key's callback on a dropped value
   unless Path 2 iterates only the changed IDs (D4). Both are easy to miss if the
   sample is copied verbatim.
3. **Spec gaps resolved in this plan.** Each needs a one-line spec edit or reviewer
   sign-off:
   - D6: `menu_button` needs a validator, or `_validate_options` cannot be deleted.
   - D7: feedback appears in items 2 and 4; implement it once.
   - D10: `multiselect` resolves a shared label to the first option, not the last.
   - D11: log levels for `disabled`, `too_long`, and `empty_required` races.
   - D15: there are no existing session-state benchmarks.
   - D17: `ElementState.options` stays for encoding.
   - D18: a reversed range in a URL used to seed unsorted.
   - D30: the `button_group` stale-label recovery stays.
4. **A test-churn hotspot in `session_state_test.py`.**
   - 26 direct `_call_callbacks()` calls.
   - The #16209 register-time tests, which bypass the boundary.
   - Six tests that never register their widgets (item 3).

   It is mechanical, but it is most of PR A's test diff.
5. **Releases.** Items 1 and 3 must ship in different releases. The plan puts item 3
   last in the stack (D1). If reviewers prefer the spec's order, holding item 3 back
   needs a rebase of items 4 and 5.
6. **The URL-binding refactor** is deliberately not in Phase 1. It follows item 4 as
   its own PR, so the `formatted_options` / `max_array_length` /
   `allow_url_duplicates` tests and `_sanitize_url_array` stay untouched here.
7. **Out of scope, noticed during the audit:**
   - the `ButtonColumn`-in-form frontend bug (section 4)
   - the tabs, expander, popover, and dialog states missing from the page-change
     message (`App.tsx:2381-2398`)
   - INT `number_input` registering `double_value` while the browser sends `int_value`
   - `get_serialized` double-encoding `json_trigger_value`, because the
     `bidi_component` serializer already returns JSON text. It is harmless today.

