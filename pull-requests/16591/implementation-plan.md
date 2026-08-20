# Replace the required Blinker dependency

## Recommendation

Keep one small, private, shared `Signal` implementation, but do **not** copy
Blinker's general-purpose API. Streamlit has four signal owners and all four use
the same broadcast-only subset:

- register a receiver, weakly by default;
- optionally retain a receiver strongly;
- unregister the same receiver later;
- synchronously invoke every live receiver with one positional payload/sender
  plus keyword arguments; and
- ask whether a signal has any live receivers.

There is no current use of sender-specific subscriptions, async receivers,
return values from receivers, connection metadata, muting, or named signals.
A narrow shared primitive is the smallest cohesive change because weak bound
method identity and cross-thread registry access are subtle and are needed by
more than one owner. Reimplementing that logic separately in `Secrets`, config,
`ScriptRunner`, and the path watcher would create more code and more lifecycle
variants than the shared utility.

The proposed API is intentionally internal and smaller than Blinker:

```python
class Signal:
    def connect(self, receiver: Callable[..., Any], *, weak: bool = True) -> None: ...
    def disconnect(self, receiver: Callable[..., Any]) -> None: ...
    def send(self, sender: Any = None, /, **kwargs: Any) -> None: ...
    def has_receivers(self) -> bool: ...
```

`sender` is only the positional value delivered to receivers; it is not a
routing key. Keeping this calling shape means the existing owner callbacks do
not need a broad signature refactor, and the `ScriptRunner` identity check and
changed-path delivery remain explicit.

## Current usage and lifecycle requirements

| Owner | Producers and consumers | Lifetime / thread behavior | Required retention |
| --- | --- | --- | --- |
| `config._on_config_parsed` | Config parsing emits; `config.on_config_parsed` wraps several module callbacks and per-session source-change callbacks | Parsing is protected by `_config_lock`; callbacks can ask to take the same `RLock` | `weak=False` for the wrapper closure, with explicit disconnect closure |
| `Secrets.file_change_listener` | The singleton emits after reparsing; every `AppSession` and `BaseConnection` may listen | A polling watcher can emit from its worker thread while sessions/connections register, disconnect, or are garbage-collected on other threads | Default weak bound methods, so the process-long singleton cannot retain sessions/connections |
| `ScriptRunner.on_event` | ScriptRunner emits lifecycle and ForwardMsg events; AppSession and local test runners listen | Emission is synchronous on the script thread or a parallel-fragment worker; AppSession immediately uses `call_soon_threadsafe` to hop to its asyncio loop | AppSession's bound method stays weak to avoid an ownership cycle; nested test recorder functions use `weak=False` |
| `WatchedPath.on_changed` | Watchdog observer emits a changed path; one or more `EventBasedPathWatcher` callbacks listen | Listener management and observer dispatch can happen on different threads | `weak=False`; watcher ownership and `close()` explicitly govern callback lifetime |

Compatibility behavior to preserve:

- A bound method is identified by its underlying function and instance, not the
  transient method object returned by attribute access. Therefore
  `connect(obj.method)` followed by `disconnect(obj.method)` must work.
- Default weak connections use `weakref.WeakMethod` for bound methods and
  `weakref.ref` for other weak-referenceable callables. Collecting the receiver
  removes it from the registry and makes `has_receivers()` false.
- `weak=False` holds a strong reference. This is required for config wrappers,
  watcher callbacks, and nested test callbacks.
- Registering the same receiver more than once is idempotent and dispatches it
  once. Disconnect is idempotent.
- Dispatch is synchronous on the caller's thread. AppSession's existing event
  loop handoff remains outside the signal utility.
- Receiver exceptions propagate immediately, matching current behavior. There
  is no exception swallowing or aggregation.
- Receiver order is not part of the contract. A dict may provide stable
  insertion order internally, but callers and tests must not depend on it.
- A send operates on a snapshot of live receivers and does not hold the
  registry lock while executing user callbacks. Thus callbacks can connect or
  disconnect without deadlock; a concurrent disconnect may still receive the
  already in-flight notification once.

## Why not the alternatives?

### Purpose-specific listener management in each owner

This looks simpler at an individual call site, and `config.on_config_parsed`
and the watcher already expose purpose-specific methods. Across the repository,
however, it would require at least three callback collections plus a separate
`ScriptRunner` callback/delegate path. Weak bound-method handling would still be
needed for the process-long secrets singleton and for the AppSession/ScriptRunner
ownership relationship, while strong and explicitly removable callbacks would
still be needed for config and watched paths. It also expands a dependency
removal into a larger lifecycle refactor with more owner-specific tests.

Passing one callback into `ScriptRunner` is reasonable in isolation, but it is
not enough to eliminate observer behavior elsewhere, and it complicates the
local runner/test recorder use case. This can be reconsidered later if
ScriptRunner events become a typed event channel, but it should not be coupled
to the Blinker removal.

### Stdlib primitives or a simple queue

The standard library has the building blocks (`weakref.ref`,
`weakref.WeakMethod`, and `threading.RLock`) but no synchronous multicast
observer abstraction. `threading.Event` carries state rather than payloads and
does not invoke subscribers. `queue.SimpleQueue` and `asyncio.Queue` introduce
asynchronous, usually single-consumer delivery and would change exception,
ordering, and event-loop behavior. `asyncio.Event` is loop-bound and cannot
serve watchdog and script worker threads. A `weakref.WeakSet` is insufficient
because a freshly accessed bound-method object is ephemeral; it must be wrapped
with `WeakMethod` and matched using stable bound-method identity.

## Assessment of PR 15839's prototype

The prototype correctly recognizes the most important compatibility detail:
weak bound methods need `WeakMethod`, and disconnect needs a stable
`(function, instance)` identity. Its basic dispatch and exception propagation
also match Blinker.

It nevertheless copies substantially more of Blinker than Streamlit uses:

- `ANY`, sender-specific routing, `_by_sender`, `_by_receiver`, weak sender
  cleanup, and the reserved sender id are unused. The reserved `0` id also has
  an acknowledged collision with integer sender `0`.
- `receivers_for`, the public-ish `receivers` mapping, per-receiver return-value
  pairs, and instance `doc` mutation are unused.
- Its implementation mirrors private Blinker bookkeeping whose details changed
  even across Streamlit's supported range (for example, duplicate `connect`
  handling differs between Blinker 1.5 and 1.9). Exact private implementation
  parity is not a useful compatibility goal for Streamlit's internal call sites.
- There is no lock around connect, disconnect, weakref cleanup, receiver
  inspection, or dispatch snapshot creation. Current signals cross watchdog,
  runtime, script, fragment-worker, and garbage-collection threads. Blinker
  does not promise the stronger thread semantics Streamlit should define for
  its own replacement.
- The prototype tests emphasize unused sender routing and return values. They
  do not cover duplicate registration, exception propagation, callback
  mutation/reentrancy, a concurrent disconnect during dispatch, or owner-level
  lifecycle regressions.

## Implementation pattern

Add `lib/streamlit/signal_util.py` with only the API above.

- Store receivers in a dict keyed by `id(callable)`, except bound methods use
  `(id(method.__func__), id(method.__self__))`. This preserves identity across
  repeated attribute access and deduplicates registration.
- Store either the callable itself (`weak=False`) or a weak reference. Use
  `inspect.ismethod` to select `weakref.WeakMethod`; this is exactly the callable
  shape used by the weak Streamlit registrations.
- Have weakref cleanup remove the receiver under the signal's `RLock`. Prefer a
  weak reference back to the `Signal` in the cleanup closure so the cleanup
  callback does not itself create a `Signal -> weakref -> callback -> Signal`
  cycle. Skip or harmlessly no-op cleanup during interpreter finalization.
- Guard all registry reads and mutations with a per-signal `threading.RLock`.
  Resolve weak references and copy the live callables while holding the lock,
  then release it before invoking any callback.
- Prune dead weak references both from the weakref callback and defensively
  while taking the send/`has_receivers` snapshot.
- Do not add sender filtering, async wrappers, return collection, decorator
  helpers, public receiver bookkeeping, or mute/context-manager APIs.

## Files to change

- Add `lib/streamlit/signal_util.py`.
- Add `lib/tests/streamlit/signal_util_test.py`.
- Replace imports in:
  - `lib/streamlit/config.py`
  - `lib/streamlit/runtime/secrets.py`
  - `lib/streamlit/runtime/scriptrunner/script_runner.py`
  - `lib/streamlit/watcher/event_based_path_watcher.py`
- In the event-based watcher, replace
  `on_changed.has_receivers_for(ANY)` with `on_changed.has_receivers()` and
  remove the `ANY` import. Other production connect/send/disconnect calls can
  retain their current shapes.
- Update `lib/tests/streamlit/runtime/secrets_test.py` to import the internal
  `Signal` rather than Blinker. Existing mocks and assignment checks should
  otherwise remain meaningful.
- Remove Blinker from `lib/pyproject.toml`.
- Regenerate `uv.lock`; do not hand-edit it.
- Regenerate `scripts/assets/min-constraints-gen.txt` with
  `make update-min-deps` so the `blinker==1.5.0` line disappears.
- Update the execution-flow wording in
  `specs/2026-03-05-parallel-fragments/tech-spec.md` from "blinker signal" to
  "internal signal" (or equivalent), since it describes the current
  synchronous forwarding path.

The current lock graph shows Blinker is required only by Streamlit itself
(`uv tree --invert --package blinker` has no other parent), so regenerating the
lock should remove the Blinker package block entirely rather than retain it as a
transitive development dependency.

## Ordered implementation steps

1. Add the narrow, locked internal `Signal` and its focused unit tests. Establish
   snapshot and weak-lifetime semantics in the utility before migrating owners.
2. Switch the four production imports and the secrets test import. Change only
   the watcher's receiver-presence check; avoid refactoring event payloads or
   owner lifecycle APIs in this dependency-removal change.
3. Run the utility test and the owner-focused tests listed below. Fix any
   behavioral mismatch before changing dependency metadata, so failures remain
   attributable to the implementation.
4. Remove the `lib/pyproject.toml` requirement and run `uv lock`.
5. Run `make update-min-deps` and verify no source, manifest, generated
   constraints, or lockfile reference to `blinker` remains. Adjust the parallel
   fragments spec wording.
6. Run `uv lock --check`, the focused test set, then `make check` for all changed
   Python and packaging files.

## Focused tests

New `signal_util_test.py` coverage:

- no receivers is a no-op;
- default `None` sender and explicit positional payload/kwargs are forwarded;
- two receivers are each called once, without asserting order;
- duplicate connect is idempotent and disconnect is idempotent;
- a freshly accessed bound method disconnects the original registration;
- a weak bound receiver disappears after GC and `has_receivers()` reports only
  live receivers;
- `weak=False` retains a nested function after its defining scope exits;
- receiver exceptions propagate and stop that send;
- a receiver can disconnect itself (and connect another receiver) without a
  deadlock, with snapshot changes taking effect on the next send;
- a deterministic two-thread test blocks inside a receiver while another
  thread connects/disconnects, proving callbacks execute outside the registry
  lock. Avoid timing-only stress assertions.

Run the existing owner tests together:

```bash
uv run pytest \
  lib/tests/streamlit/signal_util_test.py \
  lib/tests/streamlit/config_test.py \
  lib/tests/streamlit/runtime/secrets_test.py \
  lib/tests/streamlit/connections/base_connection_test.py \
  lib/tests/streamlit/runtime/app_session_test.py \
  lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py \
  lib/tests/streamlit/watcher/event_based_path_watcher_test.py
```

In particular, retain the existing AppSession listener-ref cleanup test, the
multiple-watchers-on-one-path test, the watcher-management race test, and the
ScriptRunner forwarding tests; these validate integration behavior beyond the
utility tests.

Dependency checks:

```bash
uv lock --check
rg -n "blinker" lib pyproject.toml uv.lock scripts specs
```

The `rg` command should return no current implementation/dependency references
after the historical spec wording is updated.

## E2E and external-test assessment

No new E2E test is warranted. This change does not alter protobufs, browser
behavior, routing, WebSockets, embedding, auth, or public `st.*` APIs. The
important risks are synchronous callback delivery, receiver lifetime, and
cross-thread registration, all of which are faster and more deterministically
covered by the utility and existing owner unit tests. `make check` plus lock and
minimum-constraint validation is proportionate. A manual app smoke test that
edits a watched source/config/secrets file is optional, not a substitute for
the focused lifecycle tests.
