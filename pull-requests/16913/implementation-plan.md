# Implementation plan: GH #6404 — KeyError during module reload

Issue: https://github.com/streamlit/streamlit/issues/6404
Branch HEAD at research time: `8acacc96ec` (still reproduces).
Decision: feasible. Do **not** disable `runner.fastReruns`. Do **not** hold a lock for the entire user script. Do **not** change `AppSession.request_rerun` if the barrier is correct.

This plan is for implementation only. No wiki edits, no commit, no push.

---

## 1. Bug summary and reproduction

### Symptom

Saving a watched local module while the app is running can raise:

```text
KeyError: 'mylib'
```

or, with a package import (`import pkg.child` while `pkg` is evicted):

```text
KeyError: 'pkg'
```

The traceback is inside CPython import, not Streamlit:

`importlib._bootstrap._load_unlocked` → `exec_module` → unguarded `sys.modules.pop(spec.name)`.

### Why it happens (current develop)

PR #14826 / #14593 moved `sys.modules` eviction off the watcher thread. `LocalSourcesWatcher.on_path_changed` only **queues** names in `_pending_evictions`. The actual `sys.modules.pop` happens later in `flush_pending_evictions()`, called from `LocalSourcesWatcher.on_script_run()` at the start of `ScriptRunner._run_script` (script thread, before user code).

That fixed pickle-identity (#14593) and watcher-thread mutation. The remaining race is:

1. Watcher thread: `on_path_changed` queues watched module names (does not pop).
2. `AppSession.request_rerun` with `runner.fastReruns=True` (default) calls `ScriptRunner.request_stop()` on the current runner **without joining**, then immediately `_create_scriptrunner()`.
3. New runner thread: `_run_script` → `on_script_run()` → `flush_pending_evictions()` → `sys.modules.pop(...)`.
4. Old runner thread is still inside `exec()` at `import mylib`. Imports are **not** Streamlit yield points, so `request_stop()` is not observed until the import returns.
5. CPython `_load_unlocked` does `exec_module` then `sys.modules.pop(spec.name)` with no `KeyError` guard → crash. Nested imports can KeyError on the parent package.

`sys.modules` is **process-global**. The same overlap exists across `AppSession`s (multiple browser tabs) that share one Python process: session B can flush while session A is mid-import.

### Reproduction (already on disk; still red today)

From repo root:

```bash
cd /Users/lukasmasuch/conductor/workspaces/streamlit/minsk-v3
GH6404_TRIALS=40 uv run python work-tmp/debug/gh6404/stress_flush_during_import.py
GH6404_TRIALS=20 uv run python work-tmp/debug/gh6404/stress_scriptrunner_overlap.py
```

Results at research time: 40/40 and 20/20 KeyErrors.

- `stress_flush_during_import.py`: designed race — one thread `importlib.import_module`s a sleeping helper; the test thread calls `flush_pending_evictions()`.
- `stress_scriptrunner_overlap.py`: two real `ScriptRunner`s sharing one `LocalSourcesWatcher`; old runner is inside `import mylib` (0.15s sleep in `mylib.py`); new runner flushes at `on_script_run`.

Helpers: `work-tmp/debug/gh6404/{app.py,mylib.py,pkg/}`.

### What is *not* the bug

- Watcher-thread `sys.modules` mutation (already deferred).
- `fastReruns` itself (keep it).
- Need to join the old runner in `request_rerun` (would defeat fast reruns).

---

## 2. Root cause

Process-global `sys.modules` is mutated (`flush_pending_evictions`) while another ScriptRunner thread is inside CPython import (`exec()` of user code). Imports are not yield points, so `request_stop()` cannot interrupt them.

`_set_execing_flag` already marks “inside user `exec()`” per runner, but nothing process-wide prevents a *different* thread from popping `sys.modules` during that window.

---

## 3. Chosen fix

**Process-wide exec barrier (refcount + `threading.Condition`).**

- Increment when a runner **enters** `_set_execing_flag`.
- Decrement (and `notify_all`) when it **exits**.
- `flush_pending_evictions()` waits until the count is `0`, then pops. Hold the condition lock across the wait **and** the pop so a new `exec()` cannot start mid-eviction.

### Why this shape

| Approach | Rejected because |
|---|---|
| Hold a lock for the entire user script | Serializes tabs; two sessions could not `exec()` concurrently. |
| Disable / gate `fastReruns` | Changes default UX; not needed if flush waits. |
| Join old runner in `request_rerun` | Defeats fast reruns. |
| Per-watcher barrier | Misses cross-`AppSession` races (`sys.modules` is shared). |
| Flush after the new run’s user code | Breaks #14593 pickle identity (new run must see a stable, already-evicted `sys.modules` before it imports / pickles). |

The condition lock is held only for count updates and for “wait + pop”. It is **not** held during user `exec()`. Tabs still run concurrently. Only the *start* of a flush (i.e. a new run’s pre-exec eviction) waits until every in-flight `exec()` finishes.

`on_script_run` / flush already run **before** `_set_execing_flag` in `_run_script`. That order is load-bearing:

1. New runner flushes (may wait for old runners to leave exec).
2. New runner then enters `_set_execing_flag` (increments count).
3. New runner’s user code (including imports) sees the evicted `sys.modules`.

If increment happened before flush on the same thread, flush would deadlock waiting for itself.

### Residual limitation (accept)

A script that never leaves `exec()` and never hits a Streamlit yield (`while True: pass`, or a multi-minute import) keeps the count > 0. A flush in any session waits until that exec ends. That is the same class of “unstobbable” run fastReruns already cannot interrupt. Do **not** add a production timeout that then pops anyway — that reintroduces the KeyError. v1: wait until 0.

### Optional belt-and-suspenders (do **not** do this as the only fix)

Swallow `KeyError` on a runner that already has STOP requested, treating it like `StopException`. Only consider this if a residual CPython-internal race remains after the barrier. Not part of the minimal correct fix.

### `app_session.py`

No change, if the barrier is process-wide and hooked from `_set_execing_flag` + flush.

---

## 4. Relevant existing patterns

Read these before coding; match them.

### Flush is deferred to the script-run boundary

`lib/streamlit/watcher/local_sources_watcher.py`

- `on_path_changed` (lines ~127–182): queues names under `_pending_evictions_lock`; fires callbacks; does **not** pop.
- `on_script_run` (184–191): script-thread hook; calls `flush_pending_evictions()`.
- `flush_pending_evictions` (193–214): swap out the pending set, expand to child prefixes (`f"{name}."`), `sys.modules.pop(name, None)`.

Keep that contract. Only add “wait for exec count == 0, then pop while holding the barrier.”

### Exec window is `_set_execing_flag`

`lib/streamlit/runtime/scriptrunner/script_runner.py`

- `_run_script` calls `self._local_sources_watcher.on_script_run()` at the top of each loop iteration (**before** compile / `exec`). See ~604–605.
- User code runs in `code_to_exec` under `modified_sys_path(...)` + `self._set_execing_flag()` (~773–776).
- `_set_execing_flag` (~566–578) is a `@contextmanager`, forbids nesting, sets `self._execing`.

Hook the process-wide increment/decrement **inside** `_set_execing_flag` so every runner (including those with `local_sources_watcher is None`) participates. Cross-tab flush on session B must see session A’s exec.

`ScriptRunner` currently TYPE_CHECKING-imports `LocalSourcesWatcher` only (~75). A runtime import of the watcher **module** (not the class) is fine: `local_sources_watcher.py` does not import `script_runner`. Prefer `from streamlit.watcher import local_sources_watcher` (lib AGENTS.md: import the module, not a single function).

### Fast rerun overlap (do not change)

`lib/streamlit/runtime/app_session.py` `request_rerun` (~565–587): `fastReruns and not fragment` → `request_stop()`, drop `_scriptrunner`, `_create_scriptrunner`. Covered by `test_fast_rerun` in `lib/tests/streamlit/runtime/app_session_test.py`.

### Tests to keep green

- `lib/tests/streamlit/watcher/local_sources_watcher_test.py` — deferred eviction, second flush no-op, PEP 420 children, concurrent `on_path_changed`, pickle between change and flush.
- `lib/tests/streamlit/runtime/caching/gh14593_pickle_sys_modules_test.py` — pickle identity vs rebound `sys.modules`.
- `lib/tests/streamlit/runtime/app_session_test.py` :: `test_fast_rerun`.
- `lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py` :: `test_set_execing_flag_disallows_nested_calls`.

### Test style (`lib/tests/AGENTS.md`)

- New tests: standalone `def test_*`, fully annotated, numpydoc docstring.
- Imports at module top unless the test is specifically about import behavior (the sleeping helper **must** be imported via `importlib` inside the test, after `sys.modules.pop`, or collection will exec the sleep).
- `MagicMock` for fake path watchers (`WatchedModule(MagicMock(), "modname")`) — already the pattern in `local_sources_watcher_test.py`.
- `TestScriptRunner` in `script_runner_test.py` is the ScriptRunner harness: Runtime mock in `setUp`, `start()` / `join()`, `forward_msg_queue` for exception elements.

### Condition-variable pattern in-tree

`lib/streamlit/runtime/parallel_coordinator.py` uses `threading.Condition(threading.Lock())`. Same idea: wait/notify, do not hold the lock across user work.

---

## 5. Files to create or modify

### Production (modify)

| File | Change |
|---|---|
| `lib/streamlit/watcher/local_sources_watcher.py` | Add process-wide barrier (module-level condition + count + context manager). Wait-then-pop inside `flush_pending_evictions`. Update `flush_pending_evictions` / `on_script_run` docstrings. |
| `lib/streamlit/runtime/scriptrunner/script_runner.py` | Enter/exit the barrier inside `_set_execing_flag`. Always, not only when a watcher is present. |

### Production (do not touch unless a cycle forces it)

| File | Why leave it |
|---|---|
| `lib/streamlit/runtime/app_session.py` | Fast-rerun overlap stays; barrier handles it. |
| New production module | Smallest fix keeps the barrier next to flush. Only extract `script_exec_barrier.py` if a circular import appears (it should not). |

### Tests (modify)

| File | Change |
|---|---|
| `lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py` | Optional `local_sources_watcher=` on `TestScriptRunner.__init__` (forward to `super().__init__`). Add pytest-style overlap tests at the bottom (file already mixes unittest + pytest). |

### Tests (create)

| File | Why |
|---|---|
| `lib/tests/streamlit/watcher/sys_modules_eviction_race_test.py` | New pytest-style file for designed races (flush vs import, two watchers). Keeps the large unittest class untouched. |
| `lib/tests/streamlit/watcher/test_data/import_sleep_gate.py` | Tiny side channel: `started: threading.Event`, `sleep_s: float`, `reset()`. No sleep on import. |
| `lib/tests/streamlit/watcher/test_data/import_sleep_module.py` | On import: `import_sleep_gate.started.set(); time.sleep(import_sleep_gate.sleep_s)`. |
| `lib/tests/streamlit/watcher/test_data/import_sleep_pkg/__init__.py` | Same signal+sleep (parent-package KeyError case). |
| `lib/tests/streamlit/watcher/test_data/import_sleep_pkg/child.py` | Empty/`x = 1` so `import import_sleep_pkg.child` execs the parent first. |
| `lib/tests/streamlit/runtime/scriptrunner/test_data/gh6404_import_sleep_app.py` | `import import_sleep_module` (or a relative helper — see step 6). Script `TestScriptRunner` will exec. |

Do **not** add e2e Playwright tests (see §7).

### Debug harness (optional, not required for the product)

`work-tmp/debug/gh6404/stress_flush_during_import.py` calls `flush_pending_evictions()` while a raw `importlib` thread runs **without** entering the barrier. After the fix it will **still** KeyError unless the importer is wrapped in `script_execution()`. `stress_scriptrunner_overlap.py` uses real runners and is the post-fix oracle for that folder. Do not treat the unwrapped flush script as a regression signal unless you update it.

---

## 6. Implementation steps

### Step 1 — Process-wide barrier in `local_sources_watcher.py`

Add next to the existing module-level `_LOGGER` (private names for module-internal state; public context manager because `script_runner` uses it):

```python
_SCRIPT_EXEC_LOCK = threading.Condition()
_script_exec_count = 0


@contextmanager
def script_execution() -> Generator[None, None, None]:
    """Register that a ScriptRunner thread is inside user ``exec()``.

    ``flush_pending_evictions`` waits until no thread is in this context
    so ``sys.modules`` is not popped during CPython import.
    """
    global _script_exec_count
    with _SCRIPT_EXEC_LOCK:
        _script_exec_count += 1
    try:
        yield
    finally:
        with _SCRIPT_EXEC_LOCK:
            _script_exec_count -= 1
            if _script_exec_count == 0:
                _SCRIPT_EXEC_LOCK.notify_all()
```

Need `from contextlib import contextmanager` and `Generator` in the runtime typing imports (file already has `from __future__ import annotations` and `TYPE_CHECKING` `Callable`; add `Generator` to the TYPE_CHECKING or runtime typing import).

**Invariant (document in the `flush_pending_evictions` docstring):** never call flush from a thread that currently holds `script_execution()`. Production already satisfies this (`on_script_run` is before `_set_execing_flag`; the `_run_script` `while True` loop only re-enters `on_script_run` after the previous `_set_execing_flag` `finally`). Violating it deadlocks.

### Step 2 — Flush waits, then pops under the same lock

Rewrite `flush_pending_evictions` approximately as:

```python
def flush_pending_evictions(self) -> None:
    with self._pending_evictions_lock:
        pending = self._pending_evictions
        self._pending_evictions = set()

    if not pending:
        return

    prefixes = tuple(f"{name}." for name in pending)

    with _SCRIPT_EXEC_LOCK:
        while _script_exec_count > 0:
            _SCRIPT_EXEC_LOCK.wait()
        all_to_evict = set(pending)
        for key in list(sys.modules.keys()):
            if key.startswith(prefixes):
                all_to_evict.add(key)
        for name in all_to_evict:
            sys.modules.pop(name, None)
```

Details:

- Empty pending → return immediately (existing tests: second flush is a no-op; do not wait).
- Compute child-prefix expansion **after** the wait, while holding the lock, so `sys.modules` is stable (no concurrent import).
- Hold the lock through the pops so `script_execution()` cannot increment and start an import mid-pop.
- Keep `pop(name, None)` (never raise if already gone).
- Do not change `on_path_changed` queueing or the `_pending_evictions_lock`.

Update the method docstring: watcher thread still never mutates `sys.modules`; flush additionally waits until no ScriptRunner is inside user `exec()`.

### Step 3 — `_set_execing_flag` always takes the barrier

In `script_runner.py`:

```python
from streamlit.watcher import local_sources_watcher
```

(at module level, with the other runtime imports — not inside TYPE_CHECKING).

```python
@contextmanager
def _set_execing_flag(self) -> Generator[None, None, None]:
    if self._execing:
        raise RuntimeError("Nested set_execing_flag call")
    self._execing = True
    try:
        with local_sources_watcher.script_execution():
            yield
    finally:
        self._execing = False
```

`script_execution` is inside the `try` so a failure to increment cannot leave `_execing` stuck True; decrement runs before `_execing = False`. Nested-call guard stays first (existing test).

Do **not** gate this on `self._local_sources_watcher is not None`.

### Step 4 — `TestScriptRunner` accepts a watcher

In `lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py`, add an optional argument and pass it through:

```python
def __init__(
    self,
    script_name: str,
    initial_rerun_data: RerunData | None = None,
    event_loop: asyncio.AbstractEventLoop | None = None,
    local_sources_watcher: LocalSourcesWatcher | None = None,
) -> None:
    ...
    super().__init__(
        ...
        event_loop=event_loop,
        local_sources_watcher=local_sources_watcher,
    )
```

Import `LocalSourcesWatcher` at the top of the test file (or `TYPE_CHECKING` + quote). Existing callers stay valid.

### Step 5 — Sleep-on-import test helpers

`import_sleep_gate.py`:

```python
from __future__ import annotations
import threading

started = threading.Event()
sleep_s = 0.1

def reset(sleep: float = 0.1) -> None:
    global sleep_s
    sleep_s = sleep
    started.clear()
```

`import_sleep_module.py` and `import_sleep_pkg/__init__.py`: set `started`, then `time.sleep(sleep_s)`. Do **not** import these at the top of any test module.

Between trials: `sys.modules.pop("tests.streamlit.watcher.test_data.import_sleep_module", None)` (and `import_sleep_pkg`, `import_sleep_pkg.child`), `importlib.invalidate_caches()`, `import_sleep_gate.reset()`.

Use the fully-qualified package name Streamlit tests already use (`tests.streamlit.watcher.test_data...`). For the ScriptRunner app script, prepend that test_data directory (or the repo `lib/tests` parent already on `sys.path`) so `import import_sleep_module` resolves — **or** have the app script import the fully-qualified name. Prefer putting `gh6404_import_sleep_app.py` next to other `script_runner` test scripts and importing the fully-qualified helper so `sys.path` tricks stay out of the app.

Suggested app body:

```python
import tests.streamlit.watcher.test_data.import_sleep_module  # noqa: F401
```

`TestScriptRunner("gh6404_import_sleep_app.py")` then execs it.

### Step 6 — Do not implement optional KeyError swallow

Skip unless Step 7 races still fail after the barrier.

---

## 7. Test strategy

This is a **process-level race**. Unit + designed thread interleavings are the right layer.

### E2E: skip (explicit)

Do **not** add Playwright / `e2e_playwright/` coverage. The failure is a CPython `sys.modules` race between two backend threads during `import`. It is not user-visible UI, has no widget/interaction surface, and cannot be driven reliably through the browser (file-watcher + fastRerun + mid-import timing). `e2e_playwright/AGENTS.md` is for full-stack / visual behavior; this bug never reaches that stack when reproduced correctly.

### Phase 4 QA: no

Localized backend race. No user-visible UI, widget, or interaction change. Fast reruns, file-watch callbacks, and session lifecycle stay the same; only flush may wait a few milliseconds (or until the overlapping `exec()` ends).

### Unit / designed-race tests (required)

New file `lib/tests/streamlit/watcher/sys_modules_eviction_race_test.py`. Autouse fixture that asserts `_script_exec_count == 0` before and after each test so a leak fails fast instead of hanging `Condition.wait`.

Use `MagicMock()` for `WatchedModule.watcher`. Register the sleeping module path on the watcher the same way existing tests do (`lsw._watched_modules[realpath] = WatchedModule(...)`). Seed `sys.modules[name]` before `on_path_changed` so the name is queued (watcher only queues names currently in `sys.modules`), then pop the placeholder before the real import — same as `work-tmp/debug/gh6404/stress_flush_during_import.py`.

#### 7.1 Barrier bookkeeping

- `test_script_execution_increments_and_decrements_count` — count is 1 inside the context, 0 after; two nested *threads* (not nested contexts on one thread) can both be in `script_execution` (count 2).
- `test_flush_is_immediate_when_no_script_is_execing` — queue + flush pops without blocking (existing behavior).
- `test_flush_waits_until_script_execution_exits` — thread A holds `script_execution()` and blocks on an `Event`; thread B calls `flush_pending_evictions()`; assert B is still alive / module still present until A releases; then B finishes and the module is gone.

#### 7.2 Repro scenario: flush during import (the #6404 KeyError)

- `test_flush_during_import_does_not_keyerror` — thread A: `with script_execution(): importlib.import_module(<sleep module>)`. Main: wait on `import_sleep_gate.started`, then `on_path_changed` + `flush_pending_evictions()`. Join A with a timeout (~2s). Assert no exception on A, and after both finish the name is not in `sys.modules` (flush ran after import completed).
- `test_flush_parent_during_nested_import_does_not_keyerror` — same, but import `import_sleep_pkg.child` and queue eviction of `import_sleep_pkg`. This is the issue-comment package KeyError.

These two are the designed equivalent of `stress_flush_during_import.py`, with the production contract (importer is inside `script_execution()`).

#### 7.3 Two watchers / two sessions (shared `sys.modules`)

- `test_flush_on_one_watcher_waits_for_exec_registered_by_another` — watcher A + watcher B, different `PagesManager`s. Thread holds `script_execution()` and imports the sleep module “owned” by A. Watcher B queues/flushes the same name (or a dummy name also in `sys.modules`). Assert B’s flush waits until the exec context exits and the import does not KeyError. Proves the barrier is process-wide, not per-`LocalSourcesWatcher`.

#### 7.4 Two ScriptRunners sharing one watcher (fastRerun overlap)

In `script_runner_test.py` (pytest-style, not inside the `TestCase` class). Mirror `work-tmp/debug/gh6404/stress_scriptrunner_overlap.py` but use `TestScriptRunner`:

1. `Runtime._instance` mock with `MediaFileManager` / `clear_session_refs` / `dataframe_source_mgr` — copy the existing `ScriptRunnerTest.setUp` (or a small local helper). Clear `_instance` in a `finally`.
2. Build one `LocalSourcesWatcher(PagesManager(app_path))`. Register the sleep-module file as a `WatchedModule` with `MagicMock()` watcher.
3. `old = TestScriptRunner("gh6404_import_sleep_app.py", local_sources_watcher=watcher)`.
4. `old.start()`; wait for `import_sleep_gate.started` (timeout ~3s).
5. Seed `sys.modules` + `watcher.on_path_changed(sleep_module_path)` to queue eviction.
6. `new = TestScriptRunner("gh6404_import_sleep_app.py", local_sources_watcher=watcher)` with its own event loop if needed (`TestScriptRunner` creates one if omitted). `new.start()`.
7. `old.join()` / `new.join()` with a wall-clock timeout (fail the test if exceeded).
8. Assert `old.script_thread_exceptions` and `new.script_thread_exceptions` are empty.
9. Assert no exception element whose message contains `KeyError` (scan `forward_msg_queue` deltas the way the debug harness does, or reuse `elements()` / `WhichOneof("type") == "exception"`).

Optional sibling test: two watchers, two `TestScriptRunner`s, same sleep module — cross-session variant of 7.4. One high-signal test is enough if 7.3 already covers two watchers at the flush API.

#### 7.5 Existing tests (must stay green)

```bash
uv run pytest \
  lib/tests/streamlit/watcher/local_sources_watcher_test.py \
  lib/tests/streamlit/watcher/sys_modules_eviction_race_test.py \
  lib/tests/streamlit/runtime/caching/gh14593_pickle_sys_modules_test.py \
  lib/tests/streamlit/runtime/app_session_test.py -k test_fast_rerun \
  lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py
```

Then the new file + overlap tests specifically:

```bash
uv run pytest \
  lib/tests/streamlit/watcher/sys_modules_eviction_race_test.py \
  lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py -k gh6404
```

#### 7.6 Post-fix verification of the debug harness

```bash
GH6404_TRIALS=20 uv run python work-tmp/debug/gh6404/stress_scriptrunner_overlap.py
```

Expect **0** exception hits (exit code of that script is inverted today: `0` means it *found* KeyErrors). Either invert the script’s exit code when touching it, or just read the printed `TOTAL exception hits: 0`.

`stress_flush_during_import.py` is **not** a valid post-fix oracle unless the importer thread is wrapped in `script_execution()`.

### How the fix is verified (acceptance)

1. Designed unit races (7.2–7.4) pass; they failed as the debug scripts do on current develop.
2. Flush still happens **before** the new run’s user `exec()` (7.2 asserts the module is gone after both threads finish; #14593 pickle tests still pass).
3. `test_fast_rerun` still shows stop + immediate create; no join added.
4. Two `script_execution()` contexts can overlap (tabs are not serialized).
5. Nested `_set_execing_flag` still raises.

---

## 8. Implementation notes and pitfalls

- **Deadlock:** flush from inside `script_execution()` on the same thread. Do not move `on_script_run` under `_set_execing_flag`. Do not increment the count at the start of `_run_script`.
- **Forgot to increment when watcher is None:** cross-tab flush would race again. Always increment in `_set_execing_flag`.
- **Release the condition lock before pop:** another runner can enter exec and import; pop then KeyErrors. Hold the lock through pop.
- **Expand prefixes before wait:** children created during the wait would be missed. Expand after wait.
- **Leaked count hangs CI:** autouse assert on `_script_exec_count`; `script_execution` uses `try/finally`.
- **Collection-time import of the sleep module:** hangs pytest collection. Only `importlib.import_module` inside tests, after `reset()`.
- **Free-threaded CPython (PEP 703):** the condition + lock is the synchronization; do not use a bare unsynchronized integer.
- **Do not** change `on_path_changed` back to eager `sys.modules.pop`.
- **Do not** add `st.warning` / UI for this.

---

## 9. Out of scope

- Disabling or changing the default of `runner.fastReruns`.
- Joining the old `ScriptRunner` in `AppSession.request_rerun`.
- Holding any lock across user `exec()`.
- E2E / Playwright.
- Phase 4 QA.
- Wiki / docs.
- Optional STOP-requested `KeyError` swallow (unless the barrier tests still flake).
- Updating `work-tmp/debug/gh6404/` (optional; only `stress_scriptrunner_overlap.py` is meaningful after the fix).
