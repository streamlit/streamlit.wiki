# Fragment model refactor implementation plan

## Summary

The current fragment implementation stores four kinds of state behind one
`FragmentStorage` protocol:

- durable fragment callables and key-to-ID lookup;
- durable parent/child relationships;
- per-run registration and cleanup bookkeeping;
- cached wrappers for writes into containers created outside a fragment.

Those values do not share a lifecycle. The resulting API makes callers infer lifecycle
from indirect signals such as `fragment_ids_this_run`, a global registration sequence,
and the contents of a session-wide dictionary. Recent fixes have made the individual
paths work, but the model still permits contradictory decisions:

- a full-app run must replace the current page's fragment registry and therefore ignore
  key owners from the previous render;
- a fragment run must replace only the selected fragment subtrees and preserve key
  owners outside those subtrees;
- a page change must create a new key namespace even while the previous page's registry
  is still present;
- an interrupted run must not make absence look like eviction;
- frontend cleanup must use the identity of the run that finished, not whichever run
  React state most recently committed.

The proposed refactor makes the replacement boundary explicit. Each run stages fragment
registrations in a `FragmentRunLedger`; successful completion reconciles the staged
records into a durable `FragmentRegistry`. Full-app runs replace one page namespace.
Fragment runs replace only the successfully executed fragment subtrees. Records outside
the replacement boundary seed the run's key claims, which closes the fragment-only key
stealing gap without breaking conditional full runs or multipage apps.

The plan also separates trigger replay from callback dispatch and gives every top-level
lifecycle completion message an explicit run identity. Run identity fixes cleanup that is
retargeted to a later run; it does not identify overlapping revisions of one fragment root.
These changes can land independently before the storage refactor and before the later
fragment execution-token work.

## Current root causes

### 1. Fragment key uniqueness has no explicit replacement scope

`_fragment` currently calls
`SharedRunState.register_fragment_user_key(key, definition_id)`. The map is empty after
every `ScriptRunContext.reset()`.

This is correct for:

- a full-app rerun in which an `if`/`else` chooses a different fragment definition for
  the same key; and
- a page transition in which the destination page reuses a key from the source page.

It is incorrect for a fragment-only rerun. A definition executing in the selected
fragment subtree can claim a key owned by a fragment outside the rerun scope because the
outside fragment does not execute and therefore never repopulates the per-run map.
`MemoryFragmentStorage.register` then updates `_ids_by_target_key`, allowing the new
definition to become another target for the key.

The attempted durable `_definition_id_by_key` check solved that partial-run case, but
made every old record a reservation. During a full-app conditional toggle or page
switch, the old definition remained in storage until end-of-run cleanup and incorrectly
blocked its legitimate replacement.

The missing concept is not durability alone. It is the set of records that the current
run is authoritative for:

- full-app run: all records in the destination page namespace;
- fragment run: the selected roots and their existing descendants;
- unrelated fragments and pages: outside the replacement boundary.

### 2. `suppress_callbacks` controls two independent operations

`SessionState._request_full_app_rerun()` puts trigger states in `widget_states` and marks
the request `suppress_callbacks=True`. `ScriptRunner` interprets the flag as "apply
these values but do not call callbacks."

`_coalesce_widget_states` also interprets the same flag as "the older trigger is safe to
discard." If a browser request arrives before the forced full-app rerun is consumed, the
older form-submit trigger is omitted from the coalesced state. The newer request supplies
`suppress_callbacks=False`, so callbacks run, but the script body sees the submit button
as false.

Whether callbacks already ran is metadata about a set of trigger values, not about every
widget state in the final request. Coalescing can contain both fresh browser states whose
callbacks must run and replay triggers whose callbacks must not run. One request-level
boolean cannot represent that mixture.

### 3. Fragment identity is assembled twice

`_fragment.wrap` independently assembles:

- `fragment_id` from module, object name, delta path, and `additional_hash_info`; and
- `fragment_definition_id` from module, object name, and `additional_hash_info`.

The intended relationship is that every call-site ID has exactly one definition ID, and
all call sites of one definition share it. That relationship is encoded only by two
near-duplicate f-strings. Adding an identity component to one expression but not the
other can silently change key uniqueness or key-to-ID behavior.

### 4. frontend cleanup reads mutable identity after the run finishes

`NewSession` carries `script_run_id` and `fragment_ids_this_run`, but
`ForwardMsg.script_finished` carries only an enum. `App.handleScriptFinished` schedules a
functional `setState` update and reads `scriptRunId` and `fragmentIdsThisRun` from the
state visible when that update executes.

If a later `NewSession` is processed before React flushes the updater, cleanup is applied
using the later run's identity. For issue
[#16708](https://github.com/streamlit/streamlit/issues/16708), a successfully completed
outer-fragment run evicts a nested `run_every` child, but cleanup executes as an
unrelated fragment run. The timer is cancelled by `stop_auto_rerun`; the stale render
tree is never pruned, leaving frozen content.

Handler-entry state is not a safe substitute because multiple websocket messages can be
processed before any React commit. The server must attach identity to the completion
event itself.

### 5. `FragmentStorage` exposes mechanisms instead of lifecycle operations

The protocol includes callable lookup, target resolution, ancestry queries, a global
registration cursor, stale-descendant removal, wrapper caching, and several forms of
cleanup. `ScriptRunner` composes these primitives:

1. read a global registration sequence;
2. execute one fragment;
3. ask which IDs were registered later;
4. remove descendants absent from that set;
5. emit timer cancellations.

This works only because fragment-only execution is currently sequential. The API does
not state which run or fragment execution owns a registration, and `finally` treats
normal completion, handled user errors, `st.stop()`, and `st.rerun()` as equivalent.
In particular, a child not reached before an early rerun is reported as evicted even
though the next run may recreate it.

Wrapper methods have a separate lifetime again. They are cleared before a full run,
retained after it, selectively reset during fragment runs, and invalidated by the scope
that created the outside container. Keeping them on `FragmentStorage` obscures both the
fragment registry contract and the wrapper contract.

## Related issue findings

### #10719: nested periodic fragments produce duplicate element IDs

This issue shared the graph/queue concern, not fragment user-key uniqueness. Coalescing
could queue a parent and child. The parent executed the child inline, after which the
queue executed the child again and registered its widgets twice. PR
[#16314](https://github.com/streamlit/streamlit/pull/16314) fixed the symptom by tracking
executed ancestors and skipping queued descendants.

The fix should be preserved, but ancestry ordering and execution suppression belong in
the durable fragment graph plus the run ledger, not on a generic callable store.

### #16721: reduce duplicate element ID errors

This open proposal is adjacent but has a different compatibility surface. It proposes
including stable container context in automatically generated element IDs. Fragment
identity can eventually supply one such stable context, but changing widget/element IDs
would reset state for existing apps and should not be bundled into this refactor.

This plan should expose a canonical fragment call-site identity that later work can
consume. It should not change element ID generation.

### #16281: `st.status` outside a fragment corrupts the element tree

The failure came from the outside-container wrapper boundary. `StatusContainer` predicted
its delta path from the parent cursor before `_block()` inserted the implicit fragment
wrapper, then re-emitted itself at the wrapper's path. PR
[#16316](https://github.com/streamlit/streamlit/pull/16316) fixed path capture.

This is not a registry or key-lifecycle bug. It does show why wrapper redirection should
be its own abstraction with an invariant that stored paths are the actual emitted paths,
not paths predicted by callers.

### #12514: nested fragments in a shared container disappear

During a parent fragment rerun, an inline nested fragment restored declaration-time
cursor and DG-stack snapshots as if it were a queued top-level rerun. Sibling calls then
used detached cursors, computed the same fragment ID, and overwrote one another. PR
[#16171](https://github.com/streamlit/streamlit/pull/16171) fixed this by distinguishing a
queued top-level execution from an inline nested call.

This shares the broader root cause: `fragment_ids_this_run` was used as a proxy for an
execution mode. The run ledger should expose the current execution root and execution
kind directly, preserving the existing queued-versus-inline behavior.

### #16708: hidden nested periodic fragment leaves stale content

This is directly addressed by run-attributed completion messages. The abandoned PR
[#16705](https://github.com/streamlit/streamlit/pull/16705) also identified an important
constraint: removing an evicted node immediately on `stop_auto_rerun` can shift absolute
delta paths for later siblings. Once completion cleanup is pinned to the correct run,
the existing `ClearStaleNodeVisitor` can prune after the authoritative parent run has
rewritten its slots. `stop_auto_rerun` should remain a timer signal, not become a second
render-tree cleanup mechanism.

## Proposed model

### Lifecycle boundaries

Use these explicit lifetimes:

- `FragmentIdentity`: immutable calculation local to a decorated function call.
- `FragmentRunLedger`: one script run, shared safely by the main and parallel fragment
  workers.
- `FragmentRegistry`: one app session, partitioned by page render namespace.
- `OutsideContainerWrapperStore`: one app session, with explicit full-run and
  fragment-scope invalidation.
- `RunDescriptor`: one top-level backend execution and one matching frontend
  start/finish pair.
- `FragmentExecutionToken` (future work): one authoritative revision of a fragment
  replacement root within a run generation.

`RunDescriptor` owns whole-run lifecycle attribution. It is sufficient for the current
sequential execution model and fixes cleanup that reads mutable identity after a later run
starts. It is not an output-freshness capability: when fragment revisions can overlap within
one run generation, every delta, registry commit, timer update, and fragment-scoped cleanup
also needs the producing root revision's execution token. A newer token can invalidate an
older root revision without invalidating the surrounding run.

A durable fragment record contains:

```python
@dataclass(frozen=True)
class FragmentRecord:
    """A fragment callable and the metadata needed between reruns."""

    fragment_id: str
    definition_id: str
    page_script_hash: str
    user_key: str | None
    parent_fragment_id: str | None
    callable: Fragment
```

`page_script_hash` is a registry namespace, not a new component of
`fragment_id`. This avoids changing existing fragment, widget, and auto-rerun identity.
The namespace should be the selected page represented by `ctx.page_script_hash`; a full
render of that page is the replacement unit even when MPAv2 also executes the main
navigation script.

### Run ledger and reconciliation

At `ScriptRunContext.reset`, create a ledger with the run kind and page:

```python
@dataclass
class FragmentRunLedger:
    """Tracks fragment registrations owned by one script run."""

    page_script_hash: str
    replacement_roots: frozenset[str] | None
    registrations: dict[str, FragmentRecord] = field(default_factory=dict)
    key_claims: dict[str, str] = field(default_factory=dict)

    @property
    def is_full_app_run(self) -> bool:
        """Whether this run replaces the page's complete fragment registry."""
        return self.replacement_roots is None
```

Before a fragment run starts, seed `key_claims` from durable records outside the
replacement closure. The closure is each queued root plus its known descendants. A key
maps to a definition ID, so another call site of the same definition remains valid.

Before a full-app run starts, do not seed claims from the durable registry. Definitions
rendered in this run still claim keys against each other, but records from the previous
render cannot block replacements. A page change naturally gets the same behavior and
commits only to the destination page namespace.

Registration becomes one operation:

```python
def register(self, record: FragmentRecord) -> None:
    """Stage a fragment record and claim its user key for this run.

    Durable records outside this run's replacement boundary have already
    seeded ``key_claims`` and therefore remain protected.
    """
    if record.user_key is not None:
        owner = self.key_claims.setdefault(record.user_key, record.definition_id)
        if owner != record.definition_id:
            raise StreamlitDuplicateElementKey(record.user_key)
    self.registrations[record.fragment_id] = record
```

On successful full-app completion, atomically replace the destination page's records
with the ledger's registrations. On successful execution of a fragment root, atomically
replace only that root's prior descendant set with records attributed to that execution.
Return an immutable reconciliation result:

```python
@dataclass(frozen=True)
class FragmentReconciliation:
    """Changes made durable after an authoritative fragment execution."""

    evicted_fragment_ids: frozenset[str]


result = fragment_registry.commit_fragment_execution(
    page_script_hash=ctx.page_script_hash,
    root_fragment_id=fragment_id,
    registrations=ctx.shared.fragment_run.registrations_for(fragment_id),
)
```

The root record itself is retained because a standalone fragment rerun executes its
stored callable rather than redecorating the root. Newly registered descendants replace
the old descendant set.

This plan can use ledger root-execution scope as the attribution handle while fragment
executions remain sequential. The registry commit API must not make completion timing itself
the source of authority. The execution-token follow-up will add an expected root revision to
the same commit boundary so an obsolete execution cannot reconcile after its replacement has
started.

Do not commit a fragment execution that exits through `RerunException` or
`StopException`; absence is not authoritative in an interrupted execution. Preserve the
current behavior for a handled user exception only if the wrapper emitted the exception
element and the runner treats the fragment pass as successfully completed. Encode that
choice as an explicit completion disposition rather than relying on `finally`.

This removes `registration_sequence`, `ids_registered_after`, and
`clear_stale_descendants`. It also makes the #10719 rule explicit:

```python
for fragment_id in fragment_registry.order_for_execution(requested_ids):
    if run_ledger.was_rendered_by_executed_ancestor(fragment_id):
        continue
    run_ledger.begin_root_execution(fragment_id)
    # Lookup and execution follow.
```

`begin_root_execution` establishes the attribution context used when nested fragments
register. Inline nested calls remain inline; only queue-driven calls restore their
declaration snapshots.

### Protocol separation

Replace the broad `FragmentStorage` protocol with the following internal boundaries.
They may remain in `runtime/fragment.py` initially to keep the first refactor mechanical;
move them to focused modules after behavior is covered.

`FragmentRegistry` owns durable `FragmentRecord` instances, including the callable,
target resolution, page partitioning, ancestry, execution ordering, and reconciliation.
These values form one durable graph and must update atomically. Its protocol should
describe lifecycle operations instead of exposing maps and registration cursors:

```python
class FragmentRegistry(Protocol):
    """Stores the last committed fragment graph for an app session."""

    def lookup(self, fragment_id: str) -> Fragment: ...
    def resolve_target(
        self, target: str | Sequence[str], *, page_script_hash: str
    ) -> list[str]: ...
    def start_run(
        self,
        *,
        page_script_hash: str,
        replacement_roots: frozenset[str] | None,
    ) -> FragmentRunLedger: ...
    def commit(self, ledger: FragmentRunLedger) -> FragmentReconciliation: ...
```

`FragmentRunLedger` owns per-run key claims, registrations, seen IDs, executed roots, and
registration attribution. It replaces fragment-specific fields and methods currently
spread across `SharedRunState` and `FragmentStorage`.

`OutsideContainerWrapperStore` owns wrapper lookup and invalidation:

```python
class OutsideContainerWrapperStore(Protocol):
    """Caches implicit wrappers used for fragment writes outside their scope."""

    def begin_full_app_run(self) -> None:
        """Discard wrappers whose source containers will be recreated."""
        ...

    def prepare_fragment(self, fragment_id: str) -> list[OutsideContainerWrapper]:
        """Invalidate creator-owned wrappers and return reusable writer wrappers."""
        ...
```

Keep one lock per component. `FragmentRegistry` must update records and indexes under one
lock or through one immutable snapshot so `resolve_target`, ancestry queries, and
callable lookup cannot observe different generations.

## Changes by file and module

### `lib/streamlit/runtime/fragment.py`

1. Add `FragmentIdentity` and `_make_fragment_identity`.
2. Have `_fragment.wrap` calculate canonical identity once.
3. Construct a `FragmentRecord` and register it through the current run ledger.
4. Replace `ctx.shared.new_fragment_ids.check_and_add` with ledger registration.
5. Move wrapper methods out of the fragment registry implementation.
6. Retain `_reset_outside_wrappers` as a helper over
   `OutsideContainerWrapperStore.prepare_fragment`.

Before:

```python
fragment_id = calc_hash(
    f"{module}.{name}{delta_path}{additional_hash_info}"
)
fragment_definition_id = f"{module}.{name}{additional_hash_info}"
```

After:

```python
@dataclass(frozen=True)
class FragmentIdentity:
    """Stable identities for one fragment definition and call site."""

    definition_id: str
    fragment_id: str


def _make_fragment_identity(
    func: Callable[..., Any],
    *,
    delta_path: str,
    additional_hash_info: str,
) -> FragmentIdentity:
    """Build related fragment identities from one canonical definition token."""
    definition_id = (
        f"{func.__module__}.{get_object_name(func)}{additional_hash_info}"
    )
    return FragmentIdentity(
        definition_id=definition_id,
        fragment_id=calc_hash(f"{definition_id}{delta_path}"),
    )
```

Preserve the current ID bytes exactly; add golden tests before moving the code.

### `lib/streamlit/runtime/fragment_registry.py` (new)

Add `FragmentRecord`, `FragmentRegistry`, `MemoryFragmentRegistry`, page-partitioned
target indexes, ancestry operations, and atomic full/partial reconciliation.

`resolve_target` must require the current page namespace:

```python
def resolve_target(
    self,
    target: str | Sequence[str],
    *,
    page_script_hash: str,
) -> list[str]:
    """Resolve user keys only within the currently rendered page."""
```

Keep stable call-site ordering within each key. Preserve the behavior that one definition
called from several sites resolves to all those IDs.

### `lib/streamlit/runtime/scriptrunner_utils/shared_run_state.py`

Replace `_fragment_user_keys_this_run` and the standalone `new_fragment_ids` set with a
`FragmentRunLedger`. `SharedRunState.reset` should receive the ledger created for this
run instead of blindly clearing fragment state.

Keep widget, form, and telemetry sets unchanged; they are genuinely per-run.

### `lib/streamlit/runtime/scriptrunner_utils/script_run_context.py`

Create the ledger during `reset` after the page and requested fragment roots are known.
Store an explicit execution context (queued root versus inline nested call) rather than
requiring `_fragment` to infer it from queue membership and `ThreadState.fragment_id`.

The public behavior from #12514 must remain: declaration cursor snapshots are restored
only for queue-driven top-level fragment execution.

### `lib/streamlit/runtime/scriptrunner/script_runner.py`

1. Ask the registry for ordered executable roots.
2. Establish a ledger root-execution scope around each queued callable.
3. Commit each completed root and emit `stop_auto_rerun` for the returned evictions.
4. Abort reconciliation for `RerunException` and `StopException`.
5. Commit a full-app ledger only after the full body and parallel coordinator finish.
6. Pass a `RunDescriptor` on both start and terminal events.

This replaces sequence-based cleanup and the separate `executed_fragment_ids` set.

### `lib/streamlit/commands/execution_control.py`

Pass `ctx.page_script_hash` to target resolution. No public `st.rerun` signature or
validation changes are needed.

### `lib/streamlit/runtime/outside_container_wrapper.py`

Extend this module with `OutsideContainerWrapperStore` and its memory implementation.
The store owns wrapper records and documents two invariants:

- stored creation paths come from the actual emitted block path; and
- invalidation is based on both the writing fragment and the scope that created the
  outside container.

### `lib/streamlit/delta_generator.py`

Depend on `ctx.outside_container_wrapper_store`, not `ctx.fragment_storage`, when
redirecting outside writes. Keep the current actual-path allocation and
`creating_fragment_id` behavior that protects the #16281 fix.

### `lib/streamlit/runtime/scriptrunner_utils/script_requests.py`

Remove `suppress_callbacks` and add replay state that is never merged into fresh callback
input:

```python
@dataclass(frozen=True)
class RerunData:
    """Data attached to a rerun request."""

    widget_states: WidgetStates | None = None
    # Trigger values whose callbacks already ran but whose values must still be
    # visible to the next script body.
    replay_trigger_states: WidgetStates | None = None
```

`_coalesce_widget_states` always preserves active triggers from older fresh browser
states. Add `_coalesce_replay_trigger_states` that unions trigger values independently
and validates that the proto contains only trigger value types.

Before:

```python
coalesced_states = _coalesce_widget_states(
    old.widget_states,
    new.widget_states,
    old_suppress_callbacks=old.suppress_callbacks,
)
```

After:

```python
coalesced_states = _coalesce_widget_states(
    old.widget_states,
    new.widget_states,
)
replay_trigger_states = _coalesce_replay_trigger_states(
    old.replay_trigger_states,
    new.replay_trigger_states,
)
```

The coalesced request may now correctly contain fresh widget states requiring callbacks
and replay trigger states that must bypass callbacks.

### `lib/streamlit/runtime/state/session_state.py`

Change `on_script_will_rerun` to apply fresh state, dispatch its callbacks, and then
overlay replay triggers for the script body:

```python
def on_script_will_rerun(
    self,
    latest_widget_states: WidgetStatesProto | None,
    *,
    replay_trigger_states: WidgetStatesProto | None = None,
) -> None:
    """Apply an interaction and expose already-dispatched triggers to the body."""
    self._reset_triggers()
    self._compact_state()

    if latest_widget_states is not None:
        self.set_widgets_from_proto(latest_widget_states)
        self._dispatch_callbacks_for(latest_widget_states)

    # Replay values are state input only. Their callbacks were dispatched by
    # the interaction that created the forced rerun.
    if replay_trigger_states is not None:
        self.set_widgets_from_proto(replay_trigger_states)
```

`_request_full_app_rerun` puts `_filter_trigger_widget_states(...)` in
`replay_trigger_states` and leaves `widget_states=None`.

If callback dispatch queues a preempting rerun, carry the replay states into that request
before yielding so they are not stranded between callback dispatch and body execution.

### `lib/streamlit/runtime/state/safe_session_state.py`

Mirror the new optional arguments and remove `suppress_callbacks`.

### `proto/streamlit/proto/ForwardMsg.proto`

Keep the existing `script_finished` enum field for wire compatibility. Add run identity
to `ForwardMsgMetadata`:

```protobuf
message ForwardMsgMetadata {
  // Existing fields omitted.

  // Identifies the backend execution that produced a lifecycle message.
  string script_run_id = 5;

  // Fragment roots selected for that execution. Empty means a full-app run.
  repeated string fragment_ids_this_run = 6;
}
```

Populate these fields on `script_finished` messages. Do not replace field 6 in the
`ForwardMsg` oneof with a message: changing that field from an enum varint to a
length-delimited message would be wire-incompatible.

These fields identify the top-level run that finished; they do not identify which revision
of a fragment root produced a delta or scoped lifecycle event. This run-attributed completion
work should land first and continue to own whole-run cleanup. Before overlapping fragment
revisions ship, a separate execution-token protocol must stamp fragment deltas and narrow
fragment start/finish/cancel events so backend queues and the frontend can reject obsolete
root revisions.

### `lib/streamlit/runtime/app_session.py`

Move run-ID creation to the start of the runner execution or create it when handling
`SCRIPT_STARTED`, then retain the resulting immutable descriptor for the matching finish
event. `_create_new_session_message` must use the supplied ID instead of generating a
second one.

Populate finish metadata from the descriptor carried by the runner event, not from
mutable AppSession "current run" state. Queue retention in `forward_msg_queue.py` may
change a finish status to `FINISHED_EARLY_FOR_RERUN`, but must preserve the descriptor.

### `frontend/app/src/App.tsx`

Pass finish metadata into the handler and capture it before scheduling React state:

```typescript
interface FinishedRun {
  scriptRunId: string
  fragmentIds: string[]
}

handleScriptFinished(
  status: ForwardMsg.ScriptFinishedStatus,
  finishedRun: FinishedRun
): void {
  // Cleanup is pinned to the run named by the server. React batching cannot
  // retarget it to a later NewSession.
  this.setState(({ elements }) => ({
    elements: elements.clearStaleNodes(
      finishedRun.scriptRunId,
      finishedRun.fragmentIds
    ),
  }))
}
```

Use `finishedRun.fragmentIds` for `scriptRunFinishedFragmentIds`, message-cache aging,
and any other finish-time behavior. State fields describing the currently running
session remain useful for rendering but must not identify the completed run.

### `frontend/lib/src/render-tree/`

No new eviction visitor is required. Keep `ClearStaleNodeVisitor` and
`AppRoot.clearStaleNodes`; invoke them with the completed run descriptor. Add a
regression test proving that cleanup for run A remains scoped to A after run B starts.

Run-scoped cleanup must also leave an extension point for token-owned nodes. Once fragment
revisions can outlive or overlap the main body, finishing run A or an older root revision
must not remove output committed by a newer authoritative token.

## Test plan

### Fragment identity and key lifecycle unit tests

Add tests in `lib/tests/streamlit/runtime/fragment_test.py` and the new registry/ledger
test modules:

- golden current `fragment_id` values for representative top-level, nested, and
  `additional_hash_info` calls;
- definition identity is shared by multiple call sites while call-site IDs differ;
- two definitions with one key in the same full run raise;
- one definition at multiple call sites does not raise and resolves to all IDs;
- a full rerun can switch `if`/`else` definitions that share a key;
- page B can claim a key still present in page A's durable partition;
- target resolution sees only the current page;
- a fragment-only rerun cannot claim a key owned by an unrelated live fragment;
- a fragment-only rerun can replace a key owner within its own replaced subtree;
- a parent rerun protects unrelated roots but replaces stale descendants;
- `RerunException` and `StopException` do not evict descendants or cancel timers;
- a successfully completed parent run evicts an unseen child and returns its ID;
- queued ancestor/descendant coalescing preserves all #10719 cases, including an evicted
  ancestor and an ancestor that renders an error;
- queued top-level and inline nested execution preserve the #12514 cursor behavior;
- parallel full-run registrations claim keys atomically.

### Rerun coalescing unit tests

In `script_requests_test.py`:

- old fresh button/chat triggers survive coalescing with a newer interaction;
- replay form-submit triggers survive coalescing with a newer browser interaction;
- replay triggers remain separate from fresh states;
- a fresh trigger with the same ID takes callback precedence without making the body
  value false;
- scalar widget values still use newest-wins semantics;
- multiple replay sets union deterministically;
- replay proto validation rejects non-trigger values in internal tests.

In `session_state_test.py`:

- replay values are visible to the body but callbacks do not run again;
- fresh states in the same request do dispatch callbacks;
- callback mutations to non-trigger session state are not overwritten;
- a preempting callback rerun carries pending replay triggers forward.

Add or extend the form-submit E2E scenario so a browser interaction is deliberately sent
while the forced full-app rerun is pending. Assert the submit button returns true in the
body exactly once and both callbacks have the expected counts.

### Backend lifecycle and frontend tests

Backend tests:

- `SCRIPT_STARTED` and every terminal event carry the same `RunDescriptor`;
- generated `NewSession.script_run_id` matches finish metadata;
- retained/rewritten finish messages preserve run metadata;
- back-to-back runs enqueue start A, finish A, start B, finish B with distinct matching
  IDs and fragment lists.

Frontend tests:

- `handleScriptFinished` uses message metadata even when component state describes a
  later run;
- finish A clears only A's stale fragment subtree after start B has been handled;
- finish-time widget cleanup and message-cache aging use A's fragment IDs;
- full-app cleanup still removes all stale nodes;
- interrupted runs still skip stale-node cleanup;
- `stop_auto_rerun` cancels timers without directly mutating render-tree slots.

E2E:

- retain the existing hidden nested `run_every` coverage from #16708 and run it under
  load/repeated toggles to prove the race is removed;
- retain nested periodic coverage for #10719;
- retain shared-container nested fragment coverage for #12514;
- retain outside-container `st.status` coverage for #16281.

### Validation

For each PR, run focused unit tests and `make check`. Proto/frontend PRs must also run
`make protobuf`, focused Vitest files, and the relevant fragment E2E files through
`make run-e2e-test <filename>`.

## Migration and compatibility

- No public API signature changes are proposed.
- Preserve the exact existing fragment ID calculation in the identity helper. Changing
  it would reset fragment-owned widget state and auto-rerun timers during upgrade.
- Registry page partitioning is internal. Reusing a key on pages that never render
  together remains supported.
- Conditional replacement on a full run remains supported.
- A fragment-only attempt to reuse an unrelated live fragment's key begins raising the
  documented duplicate-key error; this closes a correctness hole rather than changing a
  supported behavior.
- Adding metadata fields is protobuf wire-compatible. Old readers ignore them. The
  bundled frontend and backend should still be deployed together because an old
  frontend cannot benefit from run-attributed cleanup.
- Run metadata remains valid after execution tokens are introduced: it answers which
  top-level run finished, while the token answers which root revision produced fragment
  output or scoped cleanup. Token metadata is a separate follow-up compatibility design.
- Keep the existing `script_finished` enum field and field number. Do not reuse or change
  its wire type.
- Splitting the internal `FragmentStorage` protocol can be staged behind compatibility
  adapters for test utilities and custom runtime code. It is not a public supported
  extension point, so no deprecation cycle is required.
- Do not change automatic element IDs as part of this work. #16721 requires separate
  product and migration analysis.

## Suggested PR split

### PR 1: Separate replay triggers from callback dispatch — **landed**

Files: `script_requests.py`, `session_state.py`, `safe_session_state.py`,
`script_runner.py`, and focused tests/E2E.

This is independent of fragment storage and fixes the deterministic form-submit trigger
loss immediately. It landed in
[PR #16765](https://github.com/streamlit/streamlit/pull/16765).

### PR 2: Centralize fragment identity calculation

Files: `fragment.py` and identity golden tests.

This is a behavior-preserving, low-risk prerequisite for durable fragment records.

### PR 3: Attribute lifecycle completion to a run

Files: `ForwardMsg.proto`, generated protobufs, `script_runner.py`, `app_session.py`,
`forward_msg_queue.py`, `App.tsx`, and frontend/backend tests.

This fixes #16708 without adding a second render-tree cleanup path. It deliberately
establishes whole-run attribution only; it does not authorize overlapping fragment
revisions or replace the later execution-token protocol.

### PR 4: Introduce registry records and the per-run ledger

Files: new `fragment_registry.py`, `fragment.py`, `shared_run_state.py`,
`script_run_context.py`, `script_runner.py`, `execution_control.py`, and tests.

First keep wrapper storage behind an adapter so this PR can focus on key ownership,
transactional reconciliation, page partitioning, ancestry, and execution attribution.
Delete registration-sequence APIs in this PR.

### PR 5: Extract outside-container wrapper storage

Files: `outside_container_wrapper.py`, `fragment.py`, `delta_generator.py`, context
wiring, and wrapper regression tests.

This is mechanical after the registry split and preserves the fixes for #16281 and
outside-container writes.

### PR 6: Remove compatibility adapters and consolidate lifecycle tests

Delete the old `FragmentStorage` facade, update test utilities, and add the final
cross-layer stress scenario covering nested periodic fragments, page switches, keyed
reruns, and rapid coalescing.

PR 1 has landed. PRs 2 and 3 can proceed independently from `develop`; neither waits for
the mailbox, execution-token, or session-owned execution-manager designs. PR 4 should build
on PR 2. PR 5 should follow PR 4. PR 6 is cleanup only after all behavior in this plan has
shipped.

The later execution-token work depends on PR 3's run-attributed lifecycle foundation and
PR 4's explicit root/replacement-scope reconciliation boundary. Session-owned overlapping
fragment execution additionally depends on the mailbox and token designs. Those downstream
dependencies do not block executing PRs 2–5 with today's sequential fragment scheduling.

## Out of scope

- changing public fragment or rerun APIs;
- changing widget or element ID generation for #16721;
- serializing fragment closures outside memory;
- redesigning general render-tree delta paths;
- immediate render-tree mutation in response to `stop_auto_rerun`.
- defining fragment execution-token wire fields or frontend root-revision rejection;
- introducing overlapping fragment revisions or session-owned fragment task lifetime.
