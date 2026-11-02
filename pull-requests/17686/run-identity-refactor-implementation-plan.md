# Unify run identity in ForwardMsg metadata: implementation plan

## Summary

A *run* is one top-level backend execution: a full-app run or one fragment rerun batch
(the ordered fragment roots that one `ScriptRunner` loop iteration executes together).
The frontend and the agent API need to know which run a message belongs to so they can
prune stale content.

This refactor does three things:

- `ScriptRunner` creates one immutable `RunDescriptor` per run.
- The descriptor's identity travels in `ForwardMsg.metadata.run` instead of the
  `NewSession` body.
- The `NewSession` identity fields are removed.

## Motivation

The goal is more reliable stale-element cleanup: the finish message should say which run
and which fragments finished, so cleanup does not depend on whichever run the frontend
saw start most recently. To support that cleanly, run identity should live in one place,
`ForwardMsg.metadata`, with one builder on the backend and one reader on each side. Today
`AppSession` generates the ID while building `new_session` and stores it in the
`NewSession` body alongside session setup data. This PR moves `new_session` onto the
shared metadata identity, so the finish message can carry the same identity later.

## Contract

- **Lifecycle messages carry identity in metadata.** A *lifecycle message* marks a run's
  start or end. In this PR, the only one is `new_session`. Its `metadata.run` holds the
  identity of the `RunDescriptor` that `ScriptRunner` created for the run. The message
  body never carries run identity.
- **Deltas follow stream order.** Deltas carry no identity on the wire. A delta belongs to
  the most recent `new_session` that precedes it. This already holds, and this PR
  documents it in the proto and the frontend:
  - **Backend.** `ForwardMsgQueue.clear(retain_lifecycle_msgs=True)` always retains
    `new_session`, and fragment-run clears keep other deltas in place. A delta therefore
    never moves past the next run's `new_session`.
  - **Frontend.** `App.handleDeltaMsg` tags each delta with `prevState.scriptRunId` in a
    functional `setState`. React applies queued updaters in order.
- **One reader per language, no fallback.** The backend reads identity through
  `RunDescriptor.from_metadata`, and the frontend reads it through `getRunIdentity`.

Metadata does not affect caching. `populate_hash_if_needed` in
`lib/streamlit/runtime/forward_msg_cache.py` clears `metadata` before hashing:

```python
metadata = msg.metadata
msg.ClearField("metadata")
serialized_msg = msg.SerializeToString(deterministic=True)
msg.hash = util.calc_hash(serialized_msg)
msg.metadata.CopyFrom(metadata)
```

`new_session` is enqueued by `AppSession`, not by `ScriptRunContext.enqueue`, so it is not
hashed today. A test still pins the exclusion.

## Proto changes

### `ForwardMsg.proto`

```proto
// Identity of one top-level backend execution: a full-app run or one fragment rerun batch.
message RunIdentity {
  string script_run_id = 1;
  // Fragment roots selected for this execution. Empty means a full-app run.
  repeated string fragment_ids = 2;
}

message ForwardMsgMetadata {
  // Existing fields 1, 2, 4, and 5 unchanged; 3 stays reserved.

  // Set on new_session. Deltas carry no run identity: a delta belongs to the
  // most recent new_session before it.
  RunIdentity run = 6;
}
```

### `NewSession.proto`

Remove `script_run_id = 2` and `fragment_ids_this_run = 10` without a deprecation period:

```proto
message NewSession {
  // Run identity is in ForwardMsg.metadata.run, not in this message.
  ...
  reserved 2, 5, 10;
  reserved "script_run_id", "fragment_ids_this_run";
}
```

When adding the reserved lines:

- Merge the existing `reserved 5;` into the new number list.
- Put the names on their own line. Proto3 does not allow numbers and names in one
  `reserved` statement.

The file's header says these types "are used by some external services", so removal is
blocked on the [external-reader check](#external-readers-to-confirm-before-merge).

Run `make protobuf` to regenerate the bindings.

## Backend changes

### `lib/streamlit/runtime/scriptrunner_utils/run_descriptor.py` — new

`RunDescriptor` is a frozen dataclass with `script_run_id` and the run's fragment IDs.
It has two class methods:

- `RunDescriptor.create(fragment_ids=None)` is the only constructor callers use.
- `RunDescriptor.from_metadata(metadata) -> RunDescriptor | None` is the shared decoder.

The module owns the only run-ID generator, a private `_generate_scriptrun_id()` that
returns `str(uuid.uuid4())`. Export `RunDescriptor` from `streamlit.runtime.scriptrunner`.

### `lib/streamlit/runtime/scriptrunner/script_runner.py` — change

In `_run_script`, create the descriptor once `fragment_ids_this_run` has been ordered, and
send it on `SCRIPT_STARTED`:

```python
run_descriptor = RunDescriptor.create(fragment_ids_this_run)
self.on_event.send(
    self,
    event=ScriptRunnerEvent.SCRIPT_STARTED,
    page_script_hash=page_script_hash,
    fragment_ids_this_run=fragment_ids_this_run,
    pages=self._pages_manager.get_pages(),
    run_descriptor=run_descriptor,
)
```

Update the event-payload comment above `self.on_event = Signal()`.

Keep the separate `fragment_ids_this_run` argument. `AppSession._clear_queue` and
`LocalScriptRunner` (in `lib/streamlit/testing/v1/local_script_runner.py`) use it to tell
`None` (a full run) apart from a list, which the descriptor's tuple cannot do. Both values
come from the same list, so they cannot disagree.

### `lib/streamlit/runtime/app_session.py` — change

- Remove the module-level `_generate_scriptrun_id`.
- Add `run_descriptor: RunDescriptor | None = None` to `_on_scriptrunner_event` and
  `_handle_scriptrunner_event_on_event_loop`. If `SCRIPT_STARTED` arrives without a
  descriptor, raise the same defensive `RuntimeError` used for a missing
  `page_script_hash`.
- Make the builder require the descriptor, and drop its fragment-list argument:

  ```python
  def _create_new_session_message(
      self,
      page_script_hash: str,
      run_descriptor: RunDescriptor,
      pages: dict[PageHash, PageInfo] | None = None,
  ) -> ForwardMsg:
  ```

- Write identity through a single helper, so other lifecycle messages can reuse it:

  ```python
  def _set_run_identity(msg: ForwardMsg, run_descriptor: RunDescriptor) -> None:
      """Attach the identity of the run that a lifecycle message belongs to."""
      msg.metadata.run.script_run_id = run_descriptor.script_run_id
      msg.metadata.run.fragment_ids.extend(run_descriptor.fragment_ids)
  ```

- In `handle_backmsg_exception`, pass `run_descriptor=RunDescriptor.create()` on the
  synthetic `SCRIPT_STARTED`. This is the run that `AppSession` emits to show an error from
  a failed browser request.

`forward_msg_queue.py` is unchanged.

### `lib/streamlit/runtime/agent/interaction.py` — change

In `AgentSessionClient._write`, read the start identity from
`RunDescriptor.from_metadata(msg.metadata)` instead of the `NewSession` body. The agent
client runs in the backend process, so the identity is always present. `_drop_stale_deltas`
is unchanged.

## Frontend changes

### Run-identity reader — new

Add the reader as a small module under `frontend/app/src/util/` or as a module-level
function in `App.tsx`:

```typescript
export interface RunIdentity {
  scriptRunId: string
  /** Fragment roots selected for this run. Empty means a full-app run. */
  fragmentIds: string[]
}

/** Run identity attached to a lifecycle message, or undefined when absent. */
export function getRunIdentity(
  metadata?: ForwardMsgMetadata | null
): RunIdentity | undefined
```

The reader has no fallback to `NewSession`. The generated proto class is also named
`RunIdentity`, so import one of the two under an alias.

### `frontend/app/src/App.tsx` — change

- **Dispatch.** Pass `msgProto.metadata as ForwardMsgMetadata` into `handleNewSession`.
  The `delta` and `logo` handlers already do this.
- **`handleNewSession`.** Take `scriptRunId` and `fragmentIdsThisRun` from
  `getRunIdentity(metadata)` instead of reading them from `newSessionProto`.
- **Missing identity.** A `new_session` without `metadata.run` can only come from an
  outdated backend or a replayed old stream. Handle it as follows:
  - Log an error, and keep rendering instead of refusing.
  - Use a placeholder identity: `generateUID()` with no fragment IDs.
  - Do not use `INITIAL_SCRIPT_RUN_ID` as the placeholder. `render` reports that ID as
    `data-test-script-state="initial"`, which E2E helpers read as "no run yet".
- **`handleDeltaMsg`.** No behavior change. Add a comment that states the stream-order
  invariant.
- **Unchanged.** `State.scriptRunId` and `State.fragmentIdsThisRun` stay as they are. They
  are the current run's identity for rendering staleness, and `Block`, `Tabs`,
  `ElementNodeRenderer`, `ChatInput`, and `ScriptRunContext` read them.

## Test plan

### Backend

- `app_session_test.py`:
  - `new_session`'s `metadata.run` equals the descriptor sent on `SCRIPT_STARTED`. Cover
    full-app runs, fragment runs, and the `handle_backmsg_exception` run.
  - `SCRIPT_STARTED` without a descriptor raises.
  - Rewrite the tests that patch `streamlit.runtime.app_session._generate_scriptrun_id`:
    `test_enqueue_new_session_message`, `test_new_session_message_includes_fragment_ids`,
    and `test_handle_backmsg_exception`.
- `script_runner_test.py`: `SCRIPT_STARTED` carries a descriptor whose fragment IDs match
  the ordered list. Each loop iteration gets a new descriptor.
- `forward_msg_cache_test.py`: messages that differ only in `metadata.run` hash equally.
  Put this next to `test_delta_metadata`.
- `interaction_test.py`:
  - Make the `_new_session` helper set `metadata.run`.
  - Update the assertion that reads `new_session.script_run_id`.
  - The existing stale-delta tests should pass unchanged.
- `make python-types` catches any remaining reader of the removed fields.

### Frontend

- `getRunIdentity` returns the metadata identity. It returns `undefined` when `run` or
  `scriptRunId` is missing.
- `handleNewSession` uses the metadata identity for rendering state and transient-node
  cleanup.
- A `new_session` without metadata logs an error and renders its deltas under a
  placeholder ID.
- `frontend/app/src/App.test.tsx`:
  - Remove `scriptRunId` and `fragmentIdsThisRun` from `NEW_SESSION_JSON` and from the
    tests that override them. Send them as metadata through a `sendNewSession` helper.
  - Make `sendForwardMessage` build a real `ForwardMsgMetadata` from
    `ForwardMsgMetadata.$Properties`.
- `frontend/app/src/util/AppNavigation.test.ts`: drop the two fields from its `NewSession`
  builder.
- No change is needed in other tests that mention `scriptRunId` or `fragmentIdsThisRun`.
  They set React state, context, or node fields. This includes
  `frontend/app/src/StreamlitLib.test.tsx`.

### Validation

1. Run `make protobuf`.
2. Run the focused pytest and Vitest files listed above.
3. Run `make check`.
4. Run the `st_fragment*` E2E tests with `make run-e2e-test <filename>`.

## External readers to confirm before merge

Before merge, Laura will confirm that nothing outside this repo reads
`NewSession.script_run_id` or `NewSession.fragment_ids_this_run`. Places to check:

- Snowflake / Streamlit in Snowflake runtime code that inspects ForwardMsgs.
- Embedding hosts. Nothing in `frontend/lib/src/hostComm` forwards these fields today.
- Recorded or replayed streams, such as the `ForwardMsgList` recordings that
  `frontend/connection/src/StaticConnection.tsx` loads.
- Internal ForwardMsg decoders, such as debug tooling and agent API clients.

If a reader exists:

- Keep fields 2 and 10 instead of reserving them.
- Add a temporary `NewSession` fallback to `getRunIdentity` until that reader migrates.

## Risks

- **An external reader of the removed fields breaks silently.** It would see an empty run
  ID and no fragment IDs. The check above covers this.
- **Version skew.** This only affects frontends hosted separately from their backend,
  because bundled deployments ship both together.
  - **New frontend, old backend.** The frontend takes the placeholder path for every run.
    Fragment reruns are treated as full-app runs: they clear auto-rerun timers, and their
    finish cleanup prunes content outside the fragment.
  - **Old frontend, new backend.** Every run arrives with an empty run ID and no fragment
    IDs. Stale content is never pruned, and fragment reruns clear auto-rerun timers.
- **Replayed old streams** behave like an old backend.

## Open questions

- **External readers.** Laura is confirming these before merge.
- **Naming.** Should the field be called `run` or `run_identity`? Should the repeated
  field be `fragment_ids` or `fragment_ids_this_run`? The `RunDescriptor` field name
  follows whichever is chosen.
- **`currentRun` state.** Should `scriptRunId` and `fragmentIdsThisRun` be grouped into
  `currentRun: RunIdentity` now or later? Grouping them touches `Block`, `Tabs`,
  `ElementNodeRenderer`, `ChatInput`, and `ScriptRunContext`.

## Out of scope

- Per-delta run identity.
- Run identity on `script_finished`.
- Renaming or splitting `NewSession`, which mixes session setup with run start.
- Changing how `interaction.py` decides which deltas are stale.
