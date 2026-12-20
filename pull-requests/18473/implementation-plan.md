# gh-6404: KeyError from importlib during hot reload — implementation plan

> **Note:** This is the plan written before implementing [PR #18473](https://github.com/streamlit/streamlit/pull/18473). The final code differs in details: for example, the unit tests block the importer with a meta-path loader instead of gated module files, the helpers have other names (`_modules_being_imported`), and the timeout warning is worded differently. The PR diff is the source of truth. Paths under `work-tmp/bug-6404/` below correspond to `repro/` and `results/` in this folder (see [README.md](README.md)). The `research/` scripts, shell batch scripts, and prototype-only result files it mentions were not uploaded.

Issue: https://github.com/streamlit/streamlit/issues/6404 (related: #1430, #4595, #14593, #17981, #17985; prior attempt: open PR #16913)
Base: `develop` at `b203edee26` (Streamlit 1.68.0), Python 3.13 venv; thread-level checks also on 3.11, 3.12, 3.14, 3.15 and free-threaded 3.14t.

**Verdict: still reproducible on develop, through two paths. Fix it in `flush_pending_evictions` by waiting for in-flight imports of the evicted modules (using CPython's own per-module import locks), not for whole scripts.**

---

## 1. Reproduction

All files are in `work-tmp/bug-6404/`. The watched app is copied to `/tmp/bug-6404-app/` at run time, because the default `server.folderWatchBlacklist` (`**/.*`) matches the `.claude` component of the worktree path and nothing under it would be watched.

| File | Purpose |
| --- | --- |
| `app/streamlit_app.py`, `app/slowlib/__init__.py`, `app/slowpkg/{__init__,sub/__init__,sub/leaf}.py` | Repro app. Helpers take 0.15–0.35 s to import and make no `st.*` calls. Logs one line per run with `stale=` (whether the runner was already replaced by a fastRerun). `?mode=light` is a page that imports nothing. |
| `measure.py` | Headless end-to-end harness: starts `streamlit run` (via `run_server.py`), opens websocket sessions, rewrites `slowlib/__init__.py` 40 times, and reports browser-visible exception elements, app log lines, and console `KeyError` tracebacks. |
| `run_server.py`, `prototype_fix.py` | Launch the server with an optional monkeypatched flush (`develop`, `lite`, `full`, `production`) for A/B runs. |
| `thread_race_repro.py`, `run_all_pythons.sh` | Deterministic thread-level repro (stdlib only, or via the real Streamlit flush with `streamlit`/`production`). The basis for the regression tests. |
| `run_matrix.sh`, `run_repeat.sh`, `results*.txt` | Batch runs and their output. |
| `research/window_stress.py` | Adversarial stress of the check-then-pop window (fresh child imports in a tight loop against back-to-back flushes). |
| `research/lock_lifetime_check.py` | Shows whether `_module_locks` entries outlive their import (they do on 3.15 after a failed import whose exception is kept). |
| `research/edge_checks.py` | Prototype checks: unowned live lock, import that never finishes (timeout), lock held by the flushing thread. |
| `research/check_import_internals.py` | Prints which private importlib helpers exist on a given Python. |

Run from the repo root:

```bash
uv run python work-tmp/bug-6404/measure.py single|multi|cross [develop|lite|full|production] [edits] [port] [watcher]
uv run python work-tmp/bug-6404/thread_race_repro.py streamlit 10    # real develop flush
uv run python work-tmp/bug-6404/thread_race_repro.py production 10   # proposed flush
sh work-tmp/bug-6404/run_all_pythons.sh                             # stdlib variants on 3.11-3.15
```

### End-to-end results on develop (40 edits per run)

| Scenario | Setup | Runs failing with `KeyError` | Shown in browser | Console tracebacks |
| --- | --- | --- | --- | --- |
| `single` (the issue's stress test) | 1 idle tab, `runOnSave=true`, edits every 0.05–0.4 s | 32/41, 37/41, 34/41 (all `stale=True`) | 0 | same as failing runs |
| `multi` | 3 idle tabs, `runOnSave=true` | 38/123, 36/123, 27/123 (all stale) | 0 | same |
| `cross` | tab A reruns repeatedly and imports the helpers; tab B reruns repeatedly on a page that imports nothing; `runOnSave=false`; edits every 0.1–0.5 s | watchdog: 152 of 983 heavy runs over 6 rounds (15.5%, per round 14–19%); poll watcher: 19/176 (11%); all `stale=False` | **every one** | same |

Errors seen: `KeyError: 'slowlib'`, `KeyError: 'slowpkg.sub'`, `KeyError: 'slowpkg.sub.leaf'`, the same family as the issue (`'mylib'`, `'core.external'`). With gaps of 0.4–0.9 s between edits, `cross` showed 0 errors. The race needs the next edit's flush to land while the previous edit's re-import is still running, so it shows up with rapid saves or slow-importing helpers.

With the proposed fix (`production` prototype with the first-sighting rule, `results-cross-production-hardened.txt`): 0 `KeyError`s, 0 browser exceptions, and 0 console errors of any kind in every run (14 `cross` runs, 13 with watchdog and 1 with the poll watcher; 2 `multi`; 1 `single`; about 2,500 helper-importing runs in all). Every session ends on the latest value (`v40`), so reloading still picks up the edit. An earlier owner-only version of the prototype had 0 `KeyError`s in 13 `cross` runs. One of those runs showed a single non-`KeyError` browser exception element that I couldn't attribute, because full console capture wasn't on yet. It didn't recur in any later run with capture on, but rerun `cross` a few times after implementing and check `other console errors` in the output.

### Thread-level results (`thread_race_repro.py`; develop/lite/full identical on 3.11.6, 3.12.13, 3.13.14, 3.14.11, 3.15.3; develop/full also on free-threaded 3.14.6t; `streamlit` and `production` run the real flush on 3.13)

| Scenario | develop | lite (per-module lock) | full / production |
| --- | --- | --- | --- |
| `own`: thread is executing the evicted module's body | `KeyError: 'b6404_slow'` 100% | ok | ok |
| `fresh_parent`: package already imported, thread importing `pkg.sub.leaf` fresh | `KeyError: 'b6404_pkg.sub'` 100% | `KeyError: 'b6404_pkg.sub'` 100% | ok |
| `after_import` (control) | ok | ok | ok |

---

## 2. Root cause

`sys.modules` is process-wide. A file change queues every watched module name (`lib/streamlit/watcher/local_sources_watcher.py:185-191`, `_queue_evictions` at `:437`). The next script run in **any** session pops them at its start (`ScriptRunner._run_script` → `on_script_run()` at `lib/streamlit/runtime/scriptrunner/script_runner.py:670` → `flush_pending_evictions` at `local_sources_watcher.py:205-228`, pop at `:228`). The flush doesn't check whether another thread is in the middle of importing one of those modules. CPython's import system assumes nobody removes a module it is loading:

- `_load_unlocked`: `sys.modules[name] = module`, `exec_module(module)`, then an unguarded `module = sys.modules.pop(spec.name)` → `KeyError: 'mylib'` if the entry vanished (CPython 3.13 `importlib/_bootstrap.py:946`).
- `_find_and_load_unlocked(child)`: reads `parent_module = sys.modules[parent]` before finding the child's spec and again after loading it (`_bootstrap.py:1314`, `:1337`) → `KeyError: 'core.external'` if the parent was evicted while the child loaded. The importing thread holds the **child's** module lock here, not the parent's.

#14826 moved eviction off the watcher thread, and #17981/#17985 made the queue process-wide and queue each change once. That removed the same-thread and "requeue after reimport" races, but two overlap paths remain:

1. **fastRerun overlap in one session (console noise).** `AppSession.request_rerun` with `runner.fastReruns=true` calls `request_stop()` on the current runner and immediately starts a new one (`lib/streamlit/runtime/app_session.py:719-741`). Imports are not yield points, so the old runner keeps importing while the new runner's flush pops the module. The old runner's `KeyError` never reaches the browser, because `AppSession` drops events from a non-current runner (`app_session.py:1087`). But `exec_func_with_error_handling` → `handle_user_script_exception` (`lib/streamlit/runtime/scriptrunner/exec_code.py:166`, `lib/streamlit/error_util.py:187-210`) still prints the full traceback to the console and calls a configured `st.App(on_script_error=...)` handler. This is exactly the console traceback in the issue's "Current Behavior". In the stress test, most reruns produced one.
2. **Cross-session overlap (user-visible).** Session B's run start flushes while session A's *current* runner is importing a watched module. A shows `KeyError` in the browser and keeps it until its next rerun. With `runOnSave=true` everywhere this is rare, since A is usually replaced right after by its own file-change rerun (as #17985 measured), but it happens whenever A doesn't rerun for that change: `runOnSave` off or "Always rerun" not toggled in that tab, or another tab on a different page of a multipage app. The same applies to threads that are not script threads and import user modules, such as `st.cache_*(refresh_mode="background")` workers (`lib/streamlit/runtime/caching/cache_background_refresh.py`), parallel-fragment workers, and user-started threads.

Other hypotheses checked:

- The only other `sys.modules` mutation in `lib/streamlit` is `sys.modules["__main__"] = module` (`script_runner.py:848`). It never triggers an importlib `KeyError`, because CPython doesn't load or pop `__main__` during imports. Overlapping runs can make pickling of main-script classes in the older run resolve against the newer run's module. That is the pre-existing #14593-style split-identity concern, out of scope.
- AppTest (`LocalScriptRunner`) has no watcher and never flushes. Page switching and `st.navigation` exec page scripts; they don't import them. Cache hashing only reads `sys.modules`.
- The issue's `AttributeError: module 'mylib' has no attribute 'f'` variant didn't reproduce on develop (it came from the old watcher-thread eviction).

---

## 3. Fix options

| Option | Fixes path 1 | Fixes path 2 | Waits for | Downsides |
| --- | --- | --- | --- | --- |
| **(a-full) Wait for in-flight imports of the evicted tree via CPython module locks (recommended)** | yes | yes, for any thread | Only other threads' in-flight imports of modules being evicted (or their submodules) | Reads private importlib state (`_module_locks`, `_ModuleLock.owner`) and the global import lock (`_imp.acquire_lock`). Stable since 3.3 and present on 3.11–3.15 + 3.14t; guarded with a fallback and a unit test. |
| (a-lite) Pop each name while holding its own `_ModuleLockManager`, deepest first | yes for the module itself | partly | Same | Misses parent reads while a child loads (measured: `KeyError: 'slowpkg.sub'` still in 8/156 browser runs in `cross`, 100% in the thread repro). Acquiring module locks from the flusher also risks `_DeadlockError` interactions. |
| (b) Narrow barrier: new runner waits for its own stopped runner | yes | no | The whole stale script, up to its next yield point | Doesn't fix the user-visible path. A computation without `st.*` calls delays your own reload. |
| (c) #16913 process-wide barrier (no flush while any ScriptRunner is inside `exec()`) | yes | yes for ScriptRunner threads; not for background cache refresh or user threads | Every in-flight script in every session | One session's long or runaway script (a slow query, model training, `time.sleep`, a loop without `st.*` calls) blocks every session's save-to-reload, including your own fastRerun. The reviewers flagged waiter starvation. Its only extra coverage is cross-session split module identity, which is a separate, non-crashing pre-existing issue. |
| (d) Suppress `KeyError` from stale runners | console only | no | – | Hides the symptom of path 1 only. |
| (e) Skip modules whose `__spec__._initializing` is set | partly | partly | – | The module stays loaded with code read before the save, so the new run imports stale code. Parent reads stay broken. |

**Why (a-full) is better than #16913's barrier.** The bug is "a module is removed while the import system is between two lookups of it". CPython already marks exactly that window with its per-module import lock: a thread holds lock `N` from the start of `_find_and_load(N)` until it returns, which covers `_load_unlocked`'s pop and both parent reads for child `N`. Waiting on those locks is the smallest synchronization that is actually correct. It costs nothing extra in the common case. A new run that imports the module would wait on the same lock anyway, since CPython serializes imports of one module. A barrier that also waits for unrelated script code is broader than the race and creates cross-session stalls. A barrier isn't needed on top: the only thing it adds is preventing split identity in another session's in-flight run, which doesn't produce this `KeyError`.

### Design details (verified by the `production` prototype)

- `flush_pending_evictions` loops. Each iteration takes `_pending_evictions_lock`, returns if the set is empty, and otherwise tries one check-and-evict step. If another thread is importing a module in the evicted tree, it releases the lock, sleeps `_IMPORT_WAIT_POLL_SECONDS` (0.01), and tries again. The set is cleared in the same critical section as the pops, so #17981's guarantee holds: a concurrent flush that finds the set empty cannot return before the removal finishes. Releasing the lock between polls means the watcher thread's `_queue_evictions` and other sessions' run starts never block on it for long. Concurrent flushers see the same pending names and wait too, which is required: otherwise they would import the module that is about to be evicted.
- Check-and-evict step, all under `_imp.acquire_lock()` / `_imp.release_lock()`, the global import lock that guards `importlib._bootstrap._module_locks` and that every new import must take (in `_get_module_lock`) before it can take a module lock:
  - Scan `importlib._bootstrap._module_locks` (name → weakref to `_ModuleLock`) for names in the tree (`name in names or name.startswith(prefixes)`). The scan includes children that are not in `sys.modules` yet, because a thread in `_find_spec(child)` already owns the child's lock. That is the case per-module locking misses.
  - An import is in progress if the lock's `owner` is set and isn't the current thread, **or** the lock is alive, unowned, and seen for the first time in this flush call (track them in a per-call `weakref.WeakSet`). The second rule covers an importer that fetched the lock in `_get_module_lock` but hasn't called `acquire()` yet. That window is outside the global import lock, and the importer checks `parent in sys.modules` right after acquiring. Two measurements set this rule (`research/window_stress.py`, an adversarial loop of fresh child imports against back-to-back flushes):
    - Owner-only on free-threaded 3.14t still leaked `KeyError: 'wspkg'`, in 46 of 5,175 and 99 of 7,869 flushes (about 1%). With the GIL it leaked nothing in 2,428 flushes on 3.13. With the first-sighting rule: 0 in 19,661 flushes on 3.14t, and 0 on 3.13 and 3.15.
    - "Alive means busy" can't work: on 3.15 a failed import's lock stays alive while its exception is retained (`research/lock_lifetime_check.py`; 3.11–3.14 and 3.14t free it), so such a flush would wait for the full timeout. The first-sighting rule costs at most one poll per such lock (`research/edge_checks.py`: 6 ms).
  - If nothing is in progress (or the deadline passed), pop every `sys.modules` key in the tree. Keep the popped modules in a local list until after the import lock is released, so no module is deallocated (running `__del__`) while it's held.
  - The flusher never *acquires* a module lock, it only reads `owner`, so it can't take part in a CPython `_DeadlockError` cycle and never blocks an importer for longer than the scan.
- Deadline: `_IMPORT_WAIT_TIMEOUT_SECONDS` (proposal: 30 s) from the first busy check. After it, evict anyway and `_LOGGER.warning` once, naming the modules. That is today's behavior, as a fallback for an import that never finishes (for example, a watched module whose top-level code blocks). `research/edge_checks.py` confirms it with a 0.2 s timeout: the flush returned after 0.206 s, and the stuck importer then got today's `KeyError`. Expected waits are the remaining import time of a module that is already loading. The prototype's maximum in the stress runs was about 0.37 s. The timeout value is a judgment call. A run that imports the stuck module itself blocks on CPython's lock anyway, so the timeout mainly keeps other pages and sessions usable.
- Fallback: if `_module_locks` is missing (a future CPython or another implementation), treat it as "no import in progress", which is today's behavior. A unit test asserts the internals exist on every CI Python, so a CPython change fails loudly instead of silently regressing.
- Cost on the hot path: unchanged when nothing is pending (one lock and an emptiness check per run). When names are pending and nothing is importing, it adds one global import lock acquire and a scan of `_module_locks`. That registry holds in-flight imports, plus on 3.15 the locks of failed imports whose exceptions are still referenced.
- Emscripten/Pyodide: no new thread is started. Without threads nothing else can own a module lock, so the flush never sleeps.

---

## 4. Files to change

- `lib/streamlit/watcher/local_sources_watcher.py`
  - `import _imp`, `import importlib`, `import time`. `PLC2701` (private import) is already ignored repo-wide. typeshed ships `_imp.pyi`. Read `_module_locks` with `getattr` so mypy/ty don't need a stub for it.
  - New constants `_IMPORT_WAIT_TIMEOUT_SECONDS: Final = 30.0` and `_IMPORT_WAIT_POLL_SECONDS: Final = 0.01`, with a comment explaining why the flush waits.
  - Rewrite `flush_pending_evictions` as described above. Update its docstring and `on_script_run`'s: it waits for other threads' in-flight imports of the modules (not for their scripts), up to the timeout.
  - New module-private helpers, for example `_evict_unless_importing(names, *, force, seen_unowned) -> bool` and `_imports_in_progress(names, seen_unowned) -> list[str]`, with comments pointing at the CPython windows (`_load_unlocked` pop, `_find_and_load_unlocked` parent reads, the fetch-before-acquire gap). `work-tmp/bug-6404/prototype_fix.py` (`make_production_flush`, `_evict_unless_importing`, `_imports_in_progress`) is a working reference implementation to port, minus its stats counters and prints.
- `lib/tests/streamlit/watcher/local_sources_watcher_test.py`: new tests (below). The existing `test_flush_holds_lock_until_modules_are_removed` must keep passing, since pops still happen under `_pending_evictions_lock`. It patches `local_sources_watcher.sys` with a namespace that only has `modules`, so the new code must only touch `sys.modules` through `sys`.
- No changes to `script_runner.py`, `app_session.py`, protos, frontend, or config. Optionally add a sentence on eviction timing to `.claude/skills/understanding-streamlit-architecture/references/backend.md`; nothing there describes eviction today.

Estimated diff: about 60 lines of production code and 180 lines of tests.

---

## 5. Test strategy

Python unit tests in `local_sources_watcher_test.py`, written as pytest functions with `tmp_path` + `monkeypatch.syspath_prepend`. The slow modules are written at test time with unique names (for example `_st_import_race_gate`, `_st_import_race_slow`, `_st_import_race_pkg`), so pytest collection never imports a blocking module (a pitfall #16913 hit). An autouse fixture clears `_pending_evictions`, `_queued_evictions_by_path` and the test modules from `sys.modules`. Each test puts the names into `_pending_evictions` directly and calls `flush_pending_evictions()`, so the hidden-path watcher limitation doesn't apply. The importer thread is gated with a `threading.Event` in the gate module, and a `threading.Timer(0.05, gate.release.set)` releases it while the flush is running. On develop the flush pops within microseconds, before the release, so each test fails deterministically. With the fix, the outcome doesn't depend on timing.

1. `test_flush_waits_for_another_thread_importing_an_evicted_module`: thread imports the gated module. Flush, then join the importer with a timeout. Assert the import returned the module without raising and the module is gone from `sys.modules` (evicted after its import finished). develop: `KeyError: '_st_import_race_slow'`.
2. `test_flush_waits_for_a_submodule_import_under_an_evicted_package`: package imported first. Thread imports `pkg.sub.leaf` with `sub` and `leaf` each gated (two timers, 0.05 s and 0.1 s). Evict `{pkg}`. Assert ok and the whole tree is evicted. develop and the lite variant: `KeyError: '..._pkg.sub'`. This guards the parent-read path.
3. `test_flush_does_not_wait_for_imports_of_other_modules`: a gated import of an unrelated module stays blocked; flushing another name returns promptly (run the flush in a thread and join with a 2 s timeout) and evicts it.
4. `test_flush_evicts_after_waiting_too_long_for_an_import`: patch `_IMPORT_WAIT_TIMEOUT_SECONDS` to 0.05 with the gate held. The flush returns, evicts, and logs one warning naming the module (`patch.object(local_sources_watcher, "_LOGGER")`). Release the gate in a `finally`.
5. `test_flush_does_not_wait_for_imports_on_its_own_thread`: hold `importlib._bootstrap._ModuleLockManager(name)` on the test thread and flush. It returns immediately (covers the owner == current-thread branch).
6. `test_flush_is_not_blocked_by_a_module_lock_nobody_holds`: keep a reference to `importlib._bootstrap._get_module_lock(name)` without acquiring it (this is what 3.15 leaves behind after a failed import whose exception is kept), then flush. The flush defers at most one poll and then evicts; assert it returns well before the timeout. This guards against an "alive lock means busy" implementation.
7. `test_import_lock_internals_used_by_the_flush_exist`: `importlib._bootstrap._module_locks` is a dict, `_imp.acquire_lock`/`release_lock` exist, and `importlib._bootstrap._ModuleLock("x").owner is None`. This fails on a CPython that changes them, instead of the fix silently falling back.

Optional integration test: two `TestScriptRunner`s sharing one `LocalSourcesWatcher` in `lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py`, the fastRerun overlap from #16913's test 7.4. It adds little over test 1, since the mechanism is the same thread-vs-flush race, and it needs the `Runtime` mock scaffolding, so skip it unless review asks.

Existing suites to rerun:

```bash
uv run pytest lib/tests/streamlit/watcher/local_sources_watcher_test.py \
  lib/tests/streamlit/runtime/caching/gh14593_pickle_sys_modules_test.py \
  lib/tests/streamlit/runtime/app_session_test.py \
  lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py
```

(Baseline on unmodified develop in this worktree: 13 failed, 36 passed. All 13 fail because test-data paths under `.claude/worktrees` match the `**/.*` blacklist, for example `assert set() == {'.../test_data/dummy_module2.py'}`. They are not regressions. Compare the failure list before and after the change, or run the suite from a checkout outside a hidden folder or in CI.)

Manual end-to-end check after implementing (no prototype patch): `uv run python work-tmp/bug-6404/measure.py cross develop` (here "develop" means the unpatched checkout, which then contains the fix) and the same for `single`. Expect 0 errors, 0 browser exceptions, 0 console tracebacks, and last value `v40`.

E2E (Playwright): not feasible or useful. This is a backend thread race that needs real overlapping imports. The headless harness above is the right level.

QA: not warranted beyond the headless harness. There is no UI or API change, and the only behavior change is that a run start may wait for another thread's in-flight import of a module it is about to reload. Worth a sentence in the PR description.

---

## 6. Risks and residuals

- **Private CPython internals.** `_imp.acquire_lock` was public as `imp.acquire_lock` until 3.12 ("should be used by import hooks to ensure thread-safety"). `_module_locks` and `_ModuleLock.owner` are private but unchanged since 3.3 and present on 3.11–3.15 and free-threaded 3.14t (checked locally). The fallback plus test 7 contain the risk. Lock *lifetime* already differs between versions: 3.15 keeps a failed import's lock alive, so the check must look at `owner` plus the first-sighting rule, never at "alive" alone (test 6).
- **An import that never finishes.** The timeout bounds the wait, and a warning explains the fallback. A run that itself imports that module would block on CPython's lock anyway.
- **Not covered (pre-existing, not this bug).** Another session's in-flight run can still end up with two versions of a module: imported before a flush and again after it. That can show up as `isinstance` mismatches or pickle "not the same object" errors, not importlib `KeyError`. There are also microsecond windows that hold no module lock, such as C `PyImport_Import` looking up `sys.modules` right after `__import__` (pickle `find_class`), or `importlib.util.find_spec`'s check-then-read. Only a "no eviction while any run is in flight" barrier would close these, with the downsides above. Treat any such report as a separate issue.
- **Relationship to #16913.** Close it in favor of the new PR, linking this plan. Its tests (parent-package eviction, two watchers) are useful inspiration for tests 1 and 2.
