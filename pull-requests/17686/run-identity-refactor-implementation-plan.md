# Unify run identity in ForwardMsg metadata: implementation plan

## Summary

A *run* is one top-level backend execution: either a full-app run or one fragment
rerun batch (the ordered fragment roots that one `ScriptRunner` loop iteration executes
together). The frontend and the agent API both need to know which run a message belongs
to so they can prune stale content when that run finishes.

This refactor gives each run one immutable identity, created once by `ScriptRunner` as a
`RunDescriptor`, and carries it in exactly one place on the wire: `ForwardMsg.metadata.run`.
Every *lifecycle message* (a message that marks a run's start or end) carries it there.
In this PR that is `new_session`. The next PR,
[#17686](https://github.com/streamlit/streamlit/pull/17686), adds it to `script_finished` so
frontend cleanup is pinned to the run that finished rather than whichever run React state
last committed.
Deltas carry no identity on the wire. A delta belongs to the most recent `new_session`
that precedes it in the message stream, and this invariant is documented in the proto and
the frontend.

The refactor lands before #17686 and takes over #17686's descriptor creation and
start-event wiring. It also removes the identity fields from `NewSession` without a
deprecation period, pending confirmation that nothing outside this repo reads them.

This plan amends PR 3 and PR 6 of the
[fragment model refactor implementation plan](https://issues.streamlit.app/agent_wiki_explorer?file=references/2026-10-27-fragment-model-refactor-implementation-plan.md).

## Why run identity needs one home

Once #17686 lands, run identity uses three different conventions:

```python
# Start (develop): identity in the NewSession body.
msg.new_session.script_run_id = _generate_scriptrun_id()
msg.new_session.fragment_ids_this_run.extend(fragment_ids_this_run)

# Finish (#17686): identity in flat ForwardMsgMetadata fields.
msg.metadata.script_run_id = run_descriptor.script_run_id
msg.metadata.fragment_ids_this_run.extend(run_descriptor.fragment_ids_this_run)

# Deltas: no identity. Each reader attributes them to the latest start it has seen.
```

#17686 already shows the cost of having more than one convention:

- **Two builders that can disagree.** `AppSession._create_new_session_message` accepts both
  a fragment list and a descriptor. When no descriptor is passed, it falls back to
  generating its own run ID, so start and finish can name different runs.
- **Two run-ID generators.** `_generate_scriptrun_id` in `app_session.py` and
  `generate_scriptrun_id` in `scriptrunner_utils/run_descriptor.py` both exist. The first
  is still used for the synthetic run that `handle_backmsg_exception` emits to show an
  error from a failed browser request.
- **A third reader on a different convention.** The agent API's message buffer
  (`AgentSessionClient._write` in `lib/streamlit/runtime/agent/interaction.py`) reads only
  `NewSession` and attributes each finish to the most recent start. It processes messages
  synchronously, so it does not have the browser's race, in which a finish's cleanup ran
  with a later run's identity because React had not yet applied the finish's update.
  However, it stays on the start-only convention after #17686 moves the browser to
  finish-attributed identity.

The fragment model plan later adds fragment *execution tokens*: per-revision identities for
fragment output once fragment reruns can overlap. If start and finish identity are not
unified first, tokens would become a fourth convention.

## Proposed contract

### Lifecycle messages carry identity in metadata

- `ScriptRunner` creates one `RunDescriptor` per loop iteration. No other code creates a run
  ID, except the synthetic run in `handle_backmsg_exception`, which calls the same factory.
- Every lifecycle message for that run carries the descriptor's identity in
  `ForwardMsg.metadata.run`. The identity is identical on start and finish.
- The message body never carries run identity. `NewSession` loses its identity fields.
- Readers decode identity through one shared helper per language and never fall back to
  another source.

Metadata is the right home because it is already per-message data that is not part of the
message's content. `populate_hash_if_needed` in `lib/streamlit/runtime/forward_msg_cache.py`
clears `metadata` before serializing the message for its hash, so identity never affects
caching:

```python
metadata = msg.metadata
msg.ClearField("metadata")
serialized_msg = msg.SerializeToString(deterministic=True)
msg.hash = util.calc_hash(serialized_msg)
msg.metadata.CopyFrom(metadata)
```

Lifecycle messages are enqueued by `AppSession`, not `ScriptRunContext.enqueue`, so today
they are not hashed at all. The test plan adds a test that pins the exclusion anyway.

### Deltas inherit identity from stream order

A delta belongs to the most recent `new_session` that precedes it. This already holds on
both sides; the refactor only documents it:

- **Backend.** `ForwardMsgQueue.clear(retain_lifecycle_msgs=True)` always retains
  `new_session`, and fragment-run clears retain other fragments' deltas in their original
  position. A retained delta therefore never moves past the next run's `new_session`.
- **Frontend.** `App.handleDeltaMsg` tags each delta with `prevState.scriptRunId` inside a
  functional `setState`. React applies queued updaters in order, so the tag is the run of
  the last `new_session` handled before that delta.

Per-delta identity is left to the execution-token work.

### Proto shape

```proto
// Identity of one top-level backend execution: a full-app run or one fragment rerun batch.
message RunIdentity {
  string script_run_id = 1;
  // Fragment roots selected for this execution. Empty means a full-app run.
  repeated string fragment_ids = 2;
}

message ForwardMsgMetadata {
  // Existing fields 1, 2, 4, and 5 unchanged; 3 stays reserved.

  // Set on new_session and script_finished. Identical on both for one run.
  // Deltas carry no run identity: a delta belongs to the most recent
  // new_session before it.
  RunIdentity run = 6;

  // Set on script_finished only (added by #17718).
  RunDelivery delivery = 7;
}

// How a finished run's output reached the client.
message RunDelivery {
  // Subset of run.fragment_ids whose output was discarded before delivery
  // because those fragments rerun next. Empty means all output was delivered.
  repeated string dropped_fragment_ids = 1;
}
```

This PR adds `RunIdentity` and `run = 6`. `RunDelivery` and `delivery = 7` are shown for
context. They are added by [#17718](https://github.com/streamlit/streamlit/pull/17718),
which keeps a completed fragment run's finish when a later rerun clears the queue and
reports which fragments' output the clear dropped.

The recommended `RunDelivery` sub-message keeps "who the run was" separate from "what
happened to its output". Under this shape, the queue never writes into `RunIdentity`, and
start and finish identities stay equal and directly comparable. Alternatives considered:

- **Dropped IDs inside `RunIdentity`.** Rejected. Identity would become mutable after the
  run, start/finish equality would break, and the field would always be empty on
  `new_session`.
- **A flat `repeated string dropped_fragment_ids = 7` on `ForwardMsgMetadata`.** An
  acceptable minimal option. Its relationship to `run.fragment_ids` would exist only in a
  comment.

The choice between `RunDelivery` and the flat field is an open question for Nico, the
reviewer of #17686 (see [Open questions](#open-questions)).

### `NewSession` no longer carries identity

Remove `script_run_id = 2` and `fragment_ids_this_run = 10` with no deprecation period:

```proto
message NewSession {
  // Run identity is in ForwardMsg.metadata.run, not in this message.
  ...
  reserved 2, 5, 10;
  reserved "script_run_id", "fragment_ids_this_run";
}
```

`NewSession` already has `reserved 5;`. Merge it into the new number list instead of
adding a second numeric `reserved` line. Proto3 does not allow numbers and names in one
`reserved` statement, so the names need their own line.

Removal assumes that nothing outside this repo reads these fields; see
[External readers](#external-readers-to-confirm-before-merge).

## Changes by file and module

Labels: *new* is added code, *change* modifies existing code (on `develop` or taken over
from #17686), and *unchanged* is called out where a reader might expect a change.

### `proto/streamlit/proto/ForwardMsg.proto` — change

- *New:* `RunIdentity` message and `ForwardMsgMetadata.run = 6`, with the comments from the
  proto shape above, including the delta invariant.
- *Unchanged:* the `ForwardMsgMetadata` header comment. It already states that metadata is
  not hashed or cached.

### `proto/streamlit/proto/NewSession.proto` — change

Remove fields 2 and 10 and add the reserved lines shown above. Add a one-line comment on
`NewSession` pointing to `ForwardMsg.metadata.run`. The file's header note says these
types "are used by some external services". That note is why the external-reader check
blocks merge.

Run `make protobuf` to regenerate the Python and frontend bindings.

### `lib/streamlit/runtime/scriptrunner_utils/run_descriptor.py` — new (taken from #17686)

`RunDescriptor` is a frozen dataclass with `script_run_id` and the run's fragment IDs.
`RunDescriptor.create(fragment_ids)` is the only constructor callers use. This module owns
the only run-ID generator, made private:

```python
def _generate_scriptrun_id() -> str:
    """Randomly generate a unique ID for a script execution."""
    return str(uuid.uuid4())
```

Add the shared backend decoder next to it:

```python
@classmethod
def from_metadata(cls, metadata: ForwardMsgMetadata) -> RunDescriptor | None:
    """Run identity attached to a lifecycle message, or None when absent."""
```

Rename the dataclass's fragment field to match whichever proto name is chosen (see open
questions). Export `RunDescriptor` from `streamlit.runtime.scriptrunner`, as #17686 does.

### `lib/streamlit/runtime/scriptrunner/script_runner.py` — change

In `_run_script`, create the descriptor after `fragment_ids_this_run` is ordered and pass it
on `SCRIPT_STARTED`:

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

Update the event-payload comment above `self.on_event = Signal()`. Terminal events stay
descriptor-free until #17686.

*Unchanged:* the separate `fragment_ids_this_run` event argument. `AppSession._clear_queue`
uses it, as does `LocalScriptRunner`'s queue simulation in
`lib/streamlit/testing/v1/local_script_runner.py`. That code distinguishes `None` (full run)
from a list, which the descriptor's tuple does not. Both values come from the same list in
the same loop iteration, so they cannot disagree.

### `lib/streamlit/runtime/app_session.py` — change

- Remove the module-level `_generate_scriptrun_id`.
- Add `run_descriptor: RunDescriptor | None = None` to `_on_scriptrunner_event` and
  `_handle_scriptrunner_event_on_event_loop` (the same signature #17686 uses). On
  `SCRIPT_STARTED`, raise the same defensive `RuntimeError` used for a missing
  `page_script_hash` if it is missing.
- Change the builder signature to require the descriptor and drop the fragment-list
  argument and the fallback ID:

  ```python
  def _create_new_session_message(
      self,
      page_script_hash: str,
      run_descriptor: RunDescriptor,
      pages: dict[PageHash, PageInfo] | None = None,
  ) -> ForwardMsg:
  ```

- Add one writer that #17686 reuses for `script_finished`:

  ```python
  def _set_run_identity(msg: ForwardMsg, run_descriptor: RunDescriptor) -> None:
      """Attach the identity of the run that a lifecycle message belongs to."""
      msg.metadata.run.script_run_id = run_descriptor.script_run_id
      msg.metadata.run.fragment_ids.extend(run_descriptor.fragment_ids)
  ```

- In `handle_backmsg_exception`, pass `run_descriptor=RunDescriptor.create()` on the
  synthetic `SCRIPT_STARTED`. The surrounding stop events are #17686's concern.

### `lib/streamlit/runtime/forward_msg_queue.py` — unchanged

`clear` retains `new_session`, and metadata travels with the message, so the queue needs
no change in this PR.

### `lib/streamlit/runtime/agent/interaction.py` — change

In `AgentSessionClient._write`, read start identity through the shared decoder instead of
the `NewSession` body:

```python
if msg_type == "new_session":
    run = RunDescriptor.from_metadata(msg.metadata)
    ...
```

The agent client runs in the same process as the backend, so identity is always present.
*Unchanged:* `_drop_stale_deltas` and its finish-time logic. Making stale-delta dropping
use the identity on `script_finished` changes behavior and is a separate follow-up.

### `frontend/app/src/` run-identity reader — new

Add one reader, used by `handleNewSession` here and by #17686's finish handling:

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

It has no fallback to `NewSession`. The generated proto class is also called
`RunIdentity`, so import one of them under an alias. A small module under
`frontend/app/src/util/` or a module-level function in `App.tsx` are both fine.

### `frontend/app/src/App.tsx` — change

- **Dispatch.** Pass `msgProto.metadata as ForwardMsgMetadata` into `handleNewSession`, as
  the `delta` and `logo` handlers already do.
- **`handleNewSession`.** Take `scriptRunId` and `fragmentIdsThisRun` from
  `getRunIdentity(metadata)` instead of destructuring them from `newSessionProto`.
- **Missing identity.** A `new_session` without `metadata.run` is a protocol error. It can
  only come from an outdated backend or a replayed old stream. Log an error and continue
  with a placeholder identity (`generateUID()` and no fragment IDs) so the app still
  renders. Do not use `INITIAL_SCRIPT_RUN_ID` as the placeholder: `render` reports that ID
  as `data-test-script-state="initial"`, which E2E helpers read as "no run yet". Cleanup for
  that run is skipped because its finish also lacks identity, which #17686 handles. Do not
  refuse to render.
- **`handleDeltaMsg`.** Behavior is unchanged. Add a comment stating the stream-order
  invariant.
- *Unchanged:* `State.scriptRunId` and `State.fragmentIdsThisRun`. They describe the current
  run for rendering staleness and keep being read by `Block`, `Tabs`, `ElementNodeRenderer`,
  `ChatInput`, and `ScriptRunContext`. Grouping them into `currentRun: RunIdentity` is an
  open question.

Finish handling is not in this PR. #17686 and #17718 add one finish helper that combines
`run` and `delivery` into the cleanup scope, and nothing else subtracts dropped IDs.

## Test plan

### Backend

- `app_session_test.py`: the `new_session` message's `metadata.run` equals the descriptor
  passed on `SCRIPT_STARTED`, for full-app runs, fragment runs, and the synthetic
  `handle_backmsg_exception` run. Replace the tests that patch
  `streamlit.runtime.app_session._generate_scriptrun_id` (`test_enqueue_new_session_message`,
  `test_new_session_message_includes_fragment_ids`, `test_handle_backmsg_exception`) with
  tests that pass or patch a descriptor.
- `app_session_test.py`: `SCRIPT_STARTED` without a descriptor raises.
- `script_runner_test.py`: `SCRIPT_STARTED` carries a descriptor whose fragment IDs match
  the ordered `fragment_ids_this_run`, and each loop iteration gets a new descriptor.
- `forward_msg_cache_test.py`: two otherwise-identical messages with different
  `metadata.run` hash equally, alongside the existing `test_delta_metadata`.
- `interaction_test.py`: change the `_new_session` helper to set `metadata.run`, and change
  the assertion that reads `new_session.script_run_id` to read metadata. Existing
  stale-delta tests must pass unchanged.
- Proto removal is covered by the type checkers. Any remaining reader of
  `new_session.script_run_id` or `new_session.fragment_ids_this_run` fails `make python-types`.

### Frontend

- `getRunIdentity` returns the metadata identity, and returns `undefined` when `run` or its
  `scriptRunId` is missing.
- `handleNewSession` uses metadata identity for rendering state and transient-node cleanup.
- A `new_session` without metadata logs an error, renders its deltas under a placeholder
  run ID, and does not throw.
- `frontend/app/src/App.test.tsx`: remove `scriptRunId` and `fragmentIdsThisRun` from
  `NEW_SESSION_JSON` and from the tests that override them. Send them as metadata instead,
  through a small `sendNewSession` helper.
- Take #17718's `sendForwardMessage` change into this PR. That change builds a real
  `ForwardMsgMetadata` from `ForwardMsgMetadata.$Properties` instead of assigning a partial
  object.
- `frontend/app/src/util/AppNavigation.test.ts`: drop the two fields from its `NewSession`
  builder.
- *Unaffected:* most other test mentions of `scriptRunId` and `fragmentIdsThisRun`. They
  set React state, context, or node fields, not `NewSession`. This includes
  `frontend/app/src/StreamlitLib.test.tsx`, whose harness keeps its own `scriptRunId` state.

### Validation

Run `make protobuf`, then the focused pytest and Vitest files above, `make check`, and
the fragment E2E files (`st_fragment_run_every_test.py` and the other `st_fragment*`
tests) through `make run-e2e-test <filename>`.

## External readers to confirm before merge

Laura will confirm before merge that nothing outside this repo reads `NewSession.script_run_id`
or `NewSession.fragment_ids_this_run`. Check:

- Snowflake / Streamlit in Snowflake runtime code that inspects ForwardMsgs.
- Embedding hosts: anything that receives run state through host communication. Nothing in
  `frontend/lib/src/hostComm` forwards these fields today.
- Recorded and replayed ForwardMsg streams, such as `ForwardMsgList` recordings loaded by
  `frontend/connection/src/StaticConnection.tsx`.
- Internal ForwardMsg decoders, such as debug tooling and agent API clients.

If a reader exists, restore a temporary fallback in `getRunIdentity` that reads the
`NewSession` fields until that reader migrates. In that case, keep fields 2 and 10 instead
of reserving them.

## PR sequence

The refactor lands first, and the existing stack rebases onto it:

1. **Refactor PR (new): unify run identity in ForwardMsg metadata.** Contains everything in
   [Changes by file and module](#changes-by-file-and-module):
   - `RunIdentity`, `metadata.run`, and the removal of the `NewSession` identity fields;
   - `RunDescriptor` with its private generator, created in `ScriptRunner` and passed on
     `SCRIPT_STARTED`;
   - the required-descriptor builder and `_set_run_identity` for `new_session`;
   - the shared decoder in `interaction.py`, and `getRunIdentity` with the
     `handleNewSession` change in the frontend;
   - the stream-order invariant comments and the tests above.

   The PR description must state the contract and name #17686 as its next consumer, so
   the PR does not read as churn.
2. **[#17686](https://github.com/streamlit/streamlit/pull/17686), "Pin stale-element cleanup
   to the run that finished" (shrinks).** Passes the descriptor on terminal events and calls
   `_set_run_identity` on `script_finished`. Changes frontend finish handling to read
   identity through `getRunIdentity`, and skips cleanup when a finish lacks identity. It
   keeps its message-cache aging fix, which reads the `hasReceivedNewSession` guard when the
   finish arrives instead of after React commits. It no longer adds the flat metadata
   fields 6 and 7. It is approved today and needs a lighter re-review.
3. **[#17718](https://github.com/streamlit/streamlit/pull/17718), "Don't relabel a completed
   fragment run as finished early".** Keeps a fragment run's successful finish when a later
   rerun clears the queue, and lets `ClearStaleNodeVisitor` preserve fragments whose output
   was dropped. After the rebase, it writes dropped IDs to `metadata.delivery` (or the flat
   field 7) and reads them relative to `metadata.run.fragment_ids`. Its `sendForwardMessage`
   test-helper change has moved to the refactor PR.
4. **[#17719](https://github.com/streamlit/streamlit/pull/17719), "Deliver a replaced
   runner's finish if its run completed".** Unchanged except for the rebase. It fixes
   [#16708](https://github.com/streamlit/streamlit/issues/16708), where hiding a nested
   `run_every` fragment leaves frozen stale content, and adds the E2E coverage.

This order has costs:

- An approved PR (#17686) needs re-review.
- The whole stack needs rebasing.
- The #16708 fix moves from three PRs deep to four.

The benefit is that #17686 never ships a third identity convention that this refactor
would immediately replace.

## Amendments to the fragment model refactor plan

- **PR 3 (attribute lifecycle completion to a run)** becomes this refactor plus #17686,
  #17718, and #17719. Its `ForwardMsgMetadata` sketch, with flat `script_run_id` and
  `fragment_ids_this_run` fields, is replaced by `metadata.run` (and `metadata.delivery`).
  Its `app_session.py` note is satisfied by the required-descriptor builder.
- **PR 6 (remove compatibility adapters)** does not need to retire or reserve
  `NewSession.script_run_id` or `NewSession.fragment_ids_this_run`, because this refactor
  removes and reserves them.

## Risks

- **An external reader of the removed fields breaks silently.** It would see an empty run
  ID and no fragment IDs. The external-reader check mitigates this, and so does the
  fallback described above.
- **Version skew between frontend and backend.** Bundled deployments ship both together,
  so only separately hosted frontends are affected.
  - A new frontend with an old backend takes the placeholder path. Deltas render, but
    cleanup is skipped. Fragment reruns are treated as full-app starts, which also clears
    auto-rerun timers.
  - An old frontend with a new backend sees every run as a full-app run with an empty run
    ID. Every node then carries the same ID, so stale content is never pruned, and
    fragment reruns also clear auto-rerun timers.
- **Replayed old streams** take the placeholder path. They render correctly, but stale
  nodes from earlier runs in the recording are not pruned.
- **Stack churn.** Rebasing three PRs risks merge mistakes in `App.tsx`, `app_session.py`,
  and `App.test.tsx`, which all three touch. Rerun each PR's focused tests after its rebase.

## Open questions

- **External readers.** Laura is confirming before merge (see the checklist above).
- **`RunDelivery` or a flat field.** Should dropped fragment IDs go in a `RunDelivery`
  sub-message (recommended) or a flat field 7? This is for Nico to decide.
- **Naming.** Should the metadata field be `run` or `run_identity`? Should the fragment
  field be `fragment_ids` or `fragment_ids_this_run`? The `RunDescriptor` field follows
  whichever is chosen.
- **`currentRun` state.** Should `scriptRunId` and `fragmentIdsThisRun` in `App` state be
  grouped into `currentRun: RunIdentity` now or later? Grouping them touches `Block`,
  `Tabs`, `ElementNodeRenderer`, `ChatInput`, and `ScriptRunContext`.

## Out of scope

- Per-delta run identity and fragment execution tokens.
- Renaming or splitting `NewSession`. It mixes session setup (config, theme, pages,
  `initialize`) with the start of a run. Untangling that is a separate design.
- Changing `interaction.py` to make stale-delta decisions from finish identity.
