# Implementation plan: preserve queued trigger events

## Scope

Source of truth: [GitHub issue #17215](https://github.com/streamlit/streamlit/issues/17215).

The fix must:

1. Preserve an active `json_trigger_value` from an older queued rerun when a
   later widget update is coalesced into it.
2. Apply the same carry-forward rule to `string_trigger_value`, while preserving
   existing `trigger_value` and `chat_input_value` behavior.
3. Retain every same-component CCv2 event in arrival order: older-request
   events before newer-request events.
4. Keep newer-state precedence for persistent widgets, changed value types, and
   active non-JSON trigger collisions.
5. Tolerate malformed or unexpected JSON payloads without crashing rerun
   handling or dropping valid neighboring events.
6. Cover the backend merge at unit level and the frontend-clear/backend-queue
   path with deterministic E2E coverage.

## Architecture and existing patterns

`AppSession.request_rerun` forwards fragment reruns to the active
`ScriptRunner`. Widget-triggered fragment reruns do not preempt a running
script, so later interactions can reach `ScriptRequests` while another rerun is
pending.

`_coalesce_widget_states` starts from the newer browser state. Before this
change, it carried forward only active `trigger_value` and `chat_input_value`.
The frontend deletes trigger state immediately after sending it, so a later
message cannot resend an omitted `json_trigger_value` or
`string_trigger_value`.

`script_requests.py` already defines `_TRIGGER_PROTO_FIELDS` with all four
trigger fields and `_has_active_trigger_value` with the correct activity rules.
The fresh widget-state merge should reuse these definitions. Replay-trigger
coalescing remains unchanged because replay callbacks have already run.

CCv2 serializes events as a JSON array. Its deserializer already treats arrays
as ordered events, wraps valid non-list values as single entries, and preserves
invalid JSON as an opaque string entry. Coalescing should mirror this policy.

## Files

1. `lib/streamlit/runtime/scriptrunner_utils/script_requests.py`
   - Generalize active-trigger carry-forward.
   - Normalize and concatenate same-ID CCv2 payloads.
2. `lib/tests/streamlit/runtime/scriptrunner_utils/script_requests_test.py`
   - Cover every trigger field and collision policy.
3. `e2e_playwright/st_fragment_queue.py`
   - Add a fragment-hosted CCv2 trigger and observable synchronization markers.
4. `e2e_playwright/st_fragment_queue_test.py`
   - Exercise separately flushed requests while a slow fragment is running.
5. `.claude/skills/understanding-streamlit-architecture/references/communication.md`
   - Document transient trigger coalescing semantics.

## Implementation

Build the merged widget-state dictionary from the newer request. For each older
state:

1. Ignore inactive or non-trigger values.
2. Carry the old trigger forward if the newer request has no state for its ID.
3. Keep the newer state if its value type differs.
4. Replace an inactive newer trigger with the active older trigger.
5. If both active values are `json_trigger_value`, normalize each to a list and
   concatenate older before newer.
6. Keep the newer value for active non-JSON collisions.

For JSON payloads:

- Parse with `json.loads`.
- Preserve a parsed list as-is.
- Wrap any other valid value in a one-item list.
- Wrap invalid JSON as its raw string.
- Copy the newer protobuf and assign the serialized combined list, leaving both
  inputs unchanged.

## Tests

Backend tests cover:

- All four active trigger types surviving an unrelated newer widget update.
- Active older triggers replacing inactive newer values.
- Active newer non-JSON triggers remaining authoritative.
- Changed value types remaining authoritative.
- Inactive older triggers not being resurrected.
- Old-before-new array ordering.
- Valid singleton, malformed, scalar, mixed, and nested JSON values.
- Input protobuf immutability.

The E2E test:

1. Starts a slow fragment and waits for its visible running marker.
2. Fires a CCv2 trigger.
3. Waits for a DOM marker scheduled after the frontend trigger flush, proving
   the next interaction produces a separate message.
4. Sends later fragment widget interactions while the first rerun is queued.
5. Verifies both the ordinary button trigger and CCv2 trigger are delivered.

## Verification

```bash
uv run pytest lib/tests/streamlit/runtime/scriptrunner_utils/script_requests_test.py
uv run pytest lib/tests/streamlit/runtime/state/widgets_test.py
make run-e2e-test st_fragment_queue_test.py
E2E_CHECK=true make check
```
