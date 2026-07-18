# Implementation Plan: Background Refresh for `st.cache_data` and `st.cache_resource`

Status: research + planning (no source code changed yet).
Based on: `specs/2026-04-08-cache-background-refresh/product-spec.md` and current `develop`
workspace code (branch `lukasmasuch/denpasar-v2`). An independent, prior implementation
exists on `feature/cache-background-refresh` — it was intentionally **not** consulted.

This is a **backend-only Python feature**. No protobuf changes, no frontend changes.

---

## 1. Feature requirements (concise)

Add `refresh_mode: Literal["foreground", "background"] = "foreground"` to both
`st.cache_data` and `st.cache_resource`.

- `"foreground"` = exact current behavior (block + recompute on TTL expiry).
- `"background"` = bounded stale-while-revalidate over two windows:
  - Fresh `[0, ttl)`: normal cache hit.
  - Stale grace `[ttl, 2*ttl)`: return stale value immediately (no block, no spinner) and
    trigger **one** background refresh per key in a shared bounded `ThreadPoolExecutor`.
    Deduplicated via the existing per-key compute lock. Skipped if a refresh is already
    running or a per-key failure cooldown is active.
  - Hard expiry at `2*ttl`: entry evicted; next call is a normal blocking foreground miss.
- Refresh success: replace value, reset both clocks. For `cache_resource`, explicitly
  release the **replaced** resource's `on_release` (internal cache only releases on
  eviction, not overwrite) via `safe_del`. Also release the freshly-produced resource for
  any discarded (orphaned / detached / validate-failed) refresh.
- Refresh failure: log warning, keep serving stale, apply per-key cooldown before retry.
- Orphaned/late refreshes (entry hard-evicted, `.clear()`ed, cache generation changed, or
  owning session ended for `scope="session"`) are discarded, never written back; for
  `cache_resource` the produced resource is released.
- Platform degradation: if thread creation is unavailable, degrade to foreground semantics
  (stale hits still returned immediately; background refresh skipped; recompute only at
  hard expiry via a blocking foreground miss).
- No `st.*` replay in background mode: cached `st.*` replay is disabled entirely; emit a
  warning (like the existing cached-widget warning) if a background-mode cached function
  issues display commands. Document in docstrings.
- Spinner only on foreground miss/refresh, never on stale serve.
- Validation:
  - `refresh_mode="background"` requires `ttl` → else `StreamlitAPIException`.
  - `refresh_mode="background"` incompatible with `persist` (disk) for `cache_data` →
    `StreamlitAPIException`.
  - For `cache_resource` `validate`: runs on every access and gates stale serving. A stale
    entry that fails `validate` is a hard miss → foreground recompute.
  - Supported for both `scope="global"` and `scope="session"`.
- Background refresh runs **without** a `ScriptRunContext` (context-free). Document that
  session-bound APIs (`st.session_state`, `st.*` display) don't resolve during refresh.
- Metrics: add explicit instrumentation to distinguish `refresh_mode="background"`.

---

## 2. Relevant existing patterns / files (with line references)

### Core cache machinery — `lib/streamlit/runtime/caching/`

- **`cache_utils.py`**
  - `TTLCACHE_TIMER = time.monotonic` (line 75) — the single, patchable timer used by all
    caches. **Reuse this exact symbol for freshness math** so time-faking tests work.
  - `OnRelease: TypeAlias = Callable[[Any], None]` (line 82); `CacheScope` (line 86).
  - `Cache(Generic[R])` (line 111): holds `_value_locks: defaultdict[str, Lock]` +
    `_value_locks_lock`; `read_result` / `write_result` (abstract, lines 118/132);
    `compute_value_lock(value_key)` (line 147) — **the per-key dedup lock**;
    `clear(key)` (line 157) → `_clear(key)` (abstract, line 169).
  - `CachedFuncInfo(Generic[P, R])` (line 175): `__init__(func, hash_funcs, show_spinner,
    show_time, scope)` (line 182); `cache_type`, `cached_message_replay_ctx`,
    `get_function_cache(function_key)` (line 204). **This is where `refresh_mode` is
    threaded through.**
  - `CachedFunc` (line 252): `__call__` (line 268) → `_get_or_create_cached_value` (line 283)
    → double-checked read then `_handle_cache_hit` (line 328, calls `replay_cached_messages`)
    or `_handle_cache_miss` (line 339, computes under `compute_value_lock`, writes result).
    **The primary orchestration edit site.**
  - `_make_value_key(...)` (line 473), `_make_function_key(...)` (line 540).

- **`ttl_cache.py`** — internal `TTLCache(MutableMapping)` (PR #16014 replacement for
  `cachetools`):
  - Uniform `ttl`, LRU by `maxsize`; **write order == expiry order** (relied on by `expire`).
  - `__contains__` (line 108): `expires is not None and timer() < expires` — no reap, no LRU
    bump. **Ideal cheap "is this key still within hard TTL" probe.**
  - `__getitem__` (line 114): bumps LRU on read; raises `KeyError` if expired (kept in place).
  - `__setitem__` (line 128): reaps expired first, then LRU-evicts to fit, sets
    `_expirations[key] = now + ttl`.
  - `expire(at_time)` (line 221) reaps expired (write-order stops at first live);
    `pop`/`popitem` (lines 196/210); `clear` (line 237, O(1), bypasses release hooks).
  - **Not thread-safe** — callers hold their own lock.

- **`ttl_cleanup_cache.py`** — `TTLCleanupCache(TTLCache)` (line 31) used by
  `cache_resource`. Adds `on_release`:
  - `popitem`/`expire`/`clear` fire `on_release` for removed values (lines 64/70/78).
  - `clear` overridden to pop-one-at-a-time so hooks fire (base `clear` is O(1) and skips).
  - `safe_del(key)` (line 88): `del` + fire `on_release` — **the documented way to remove an
    entry AND run its release hook** (plain `del`/`__delitem__` does NOT release).

- **`cache_resource_api.py`**
  - `ResourceCaches(StatsProvider)` (line 91): `_function_caches: dict[session_id|None,
    dict[func_key, ResourceCache]]`; `get_cache(...)` (line 103) resolves scope→`session_id`
    (line 130, `None` for global), recreates cache when `ttl_seconds`/`max_entries`/
    `validate` change (lines 144-163); `clear_session` (line 165); `clear_all` (line 177).
  - `CachedResourceFuncInfo(CachedFuncInfo)` (line 236): stores `max_entries`, `ttl`,
    `validate`, `on_release` (defaults to `_no_op_release`, line 87); `get_function_cache`
    (line 276).
  - `CacheResourceAPI` (line 288): `__call__` overloads (lines 309-350) + `_decorator`
    (line 353) with the **user-facing docstring** (lines 366-593); `scope` validated
    (line 596).
  - `ResourceCache(Cache[R])` (line 638): `_mem_cache: TTLCleanupCache[str, CachedResult[R]]`
    (line 661, `timer=cache_utils.TTLCACHE_TIMER`), `_mem_cache_lock`; `read_result` (line
    678) runs `validate` (line 689, plain `del` + `CacheKeyNotFoundError` on fail);
    `write_result` (line 696, `@gather_metrics("_cache_resource_object")`); `_clear` (line
    705).

- **`cache_data_api.py`**
  - `CachedDataFuncInfo(CachedFuncInfo)` (line 93): stores `persist`, `max_entries`, `ttl`;
    `validate_params` (line 147) → `DataCaches.validate_cache_params` (line 316, called at
    decoration).
  - `DataCaches(StatsProvider)` (line 162): `get_cache(...)` (line 174) resolves scope,
    recreates on param change and **closes old storage** (lines 211-231); builds
    `CacheStorageContext` (line 351) with `ttl_seconds` and calls
    `cache_storage_manager.create(...)`.
  - `CacheDataAPI` (line 390): `_decorator` (line 454) with **user-facing docstring**
    (lines 466-645); parses `persist` bool→`"disk"` (lines 648-661); validates `scope`
    (line 663).
  - `DataCache(Cache[R])` (line 704): wraps a `CacheStorage`; `read_result` (line 734)
    `pickle.loads` → `CachedResult`; `write_result` (line 757,
    `@gather_metrics("_cache_data_object")`) `pickle.dumps(CachedResult(...))`; `_clear`
    (line 771).

- **`cached_message_replay.py`**
  - `CachedResult(Generic[R])` (line 77): `value`, `messages: list[MsgData]`, `main_id`,
    `sidebar_id`. **Stored in resource cache directly and pickled in data cache.**
  - `CachedMessageReplayContext(threading.local)` (line 120): `calling_cached_function`
    (line 138) pushes a message stack + sets `in_cached_function=True`; captures messages in
    `_most_recent_messages` (line 156).
  - `replay_cached_messages(...)` (line 244): re-enqueues captured messages on cache hit.

- **`storage/in_memory_cache_storage_wrapper.py`** — `InMemoryCacheStorageWrapper` (line 36):
  front `TTLCache[str, bytes]` (line 70, `ttl = context.ttl_seconds`,
  `timer=cache_utils.TTLCACHE_TIMER`) over a persist storage. **This TTL is the effective
  in-memory eviction window for `cache_data`.**
- **`storage/cache_storage_protocol.py`** — `CacheStorageContext` (line 77) carries
  `ttl_seconds` / `max_entries` / `persist`.
- **`storage/local_disk_cache_storage.py`** — disk persist; `check_context` warns that TTL is
  ignored for `persist="disk"` (line 105).
- **`storage/dummy_cache_storage.py`** — `MemoryCacheStorageManager` (line 27) →
  `InMemoryCacheStorageWrapper` over `DummyCacheStorage` (always-miss). **This is what unit
  tests use** (no disk).
- **`__init__.py`** — public singletons `cache_data`/`cache_resource` (lines 99-100);
  `clear_session_data_cache` / `clear_session_resource_cache` exports.

### Supporting mechanisms

- **`elements/lib/policies.py`** — `CachedWidgetWarning(StreamlitAPIWarning)` (line 98) and
  `check_cache_replay_rules()` (line 111): raises the warning via `st.exception(...)` when
  `in_cached_function.get()` is True and a widget is used. **Template for the
  background-mode display-command warning.**
- **`runtime/scriptrunner_utils/script_run_context.py`** — `in_cached_function` ContextVar
  (line 69); `get_script_run_ctx(suppress_warning=)` (line 422); `enqueue_message` (line 451)
  raises `NoSessionContext` if no ctx; `add_script_run_ctx` (line 328).
- **`cursor.py`** — `get_container_cursor(root)` returns `None` when `ctx is None` (lines
  44-50). **Consequence:** in a context-free background thread, `st._main._cursor` is `None`,
  so `DeltaGenerator._enqueue` sets `msg_was_enqueued=False` and never calls
  `enqueue_message` (delta_generator.py lines 566-571). **st.* display commands are no-ops
  during background refresh — they will NOT crash it.** (A throttled "bare mode" log line may
  appear.)
- **`runtime/metrics_util.py`** — `gather_metrics(name, func)` (line 494): tracks a command
  when there's a ctx with `gather_usage_stats`. `_get_arg_metadata` (line 358) records only
  `val:{bool}` and `len:{sized}` — **string values like `"background"`/`"foreground"` are not
  captured (same length, no `val:`), hence explicit instrumentation is required.** Nested
  tracked commands are suppressed via `command_tracking_deactivated` (lines 557-580); the
  decorator body `_decorator` runs under that suppression.
- **`runtime/app_session.py`** — `clear_session_caches` (line 276) → `caching.clear_session_*`
  on disconnect/shutdown (lines 329, 764). **This is the session-end signal** that must mark
  session-scoped caches detached so in-flight refreshes are discarded.

### Time-faking in tests (already established)

`lib/tests/streamlit/runtime/caching/common_cache_test.py::CommonCacheTTLTest`
patches `streamlit.runtime.caching.cache_utils.TTLCACHE_TIMER` with a `Mock` and sets
`timer_patch.return_value = <seconds>` (lines ~863-980). The cache is created lazily on first
call **inside** the patched context, so the mock timer is captured by the underlying
`TTLCache`. **All background-refresh timing tests use this same mechanism.**

`ttl_cleanup_cache_test.py` shows `on_release`/`safe_del` assertions with a `fake_timer`.

---

## 3. Design

### 3.1 The core idea: hard-eviction TTL = `2*ttl`, freshness tracked in the entry

The internal `TTLCache` has a single uniform TTL. We keep the existing eviction/LRU
guarantees by making the **cache's TTL equal to the hard-eviction bound**:

| mode         | underlying TTLCache `ttl` | freshness window |
|--------------|---------------------------|------------------|
| foreground   | `ttl_seconds` (unchanged) | n/a              |
| background   | `2 * ttl_seconds`         | `ttl_seconds`    |

Freshness within the hard window is derived from a per-entry **`stored_at`** monotonic
timestamp captured at write time (using `TTLCACHE_TIMER`). On read:

```
age = TTLCACHE_TIMER() - stored_at
is_stale = (age >= fresh_ttl_seconds)        # only meaningful in background mode
```

- Entry absent from the underlying cache ⇒ past `2*ttl` (or never present) ⇒ **hard miss**
  (`CacheKeyNotFoundError`) ⇒ foreground compute.
- Entry present & `age < ttl` ⇒ **fresh hit**.
- Entry present & `ttl <= age < 2*ttl` ⇒ **stale hit** ⇒ serve immediately + trigger refresh.

This exactly matches the spec's `[0,ttl) / [ttl,2ttl) / >=2ttl` windows and reuses the
existing eviction/LRU/`max_entries`/`on_release` machinery untouched. It confirms the spec's
"store with a 2*ttl eviction TTL and track a separate freshness timestamp in the entry"
approach.

**Where `stored_at` lives:** add an optional field to `CachedResult`
(`cached_message_replay.py`):

```python
@dataclass
class CachedResult(Generic[R]):
    value: R
    messages: list[MsgData]
    main_id: str
    sidebar_id: str
    stored_at: float | None = None   # monotonic write time (TTLCACHE_TIMER); background mode
```

Rationale for putting it on `CachedResult` (vs. a parallel dict):
- `cache_resource` stores `CachedResult` directly in the `TTLCleanupCache`; a parallel
  freshness dict would need to be evicted in lockstep with `on_release` (extra plumbing).
- `cache_data` stores a **pickled** `CachedResult`; the freshness timestamp must survive the
  pickle round-trip, and the in-memory `TTLCache[str, bytes]` layer has no per-key metadata
  slot. Baking `stored_at` into the pickled entry is the least-plumbing option and keeps the
  generic `CacheStorage` protocol untouched.
- Backward compatibility: default `None`; read via `getattr(result, "stored_at", None)` and
  treat `None` as "always fresh" (foreground never consults it). Background mode + `persist`
  is disallowed, so we never unpickle a pre-existing on-disk entry that lacks the field in a
  background cache.

> Alternative considered: add `TTLCache.get_age(key)` / expose `_expirations`. Rejected — it
> would require threading a new accessor through the `CacheStorage` protocol (which is
> deliberately storage-agnostic) for `cache_data`. `stored_at` in the entry is simpler and
> uniform across both cache types.

### 3.2 `RefreshMode` type + threading it through

Add to `cache_utils.py`:

```python
RefreshMode: TypeAlias = Literal["foreground", "background"]
```

- `CachedFuncInfo.__init__` gains `refresh_mode: RefreshMode = "foreground"` and stores it.
- `CachedDataFuncInfo` / `CachedResourceFuncInfo` accept and forward `refresh_mode`.
- Both concrete caches (`DataCache`, `ResourceCache`) are constructed with:
  `refresh_mode`, `fresh_ttl_seconds` (the user ttl), and the effective hard TTL
  (`2*ttl` for background, else `ttl`). The `*Caches.get_cache(...)` managers compute the
  effective TTL and must include `refresh_mode` in the "recreate cache if params changed"
  comparison (so switching modes across reruns rebuilds the cache).

### 3.3 Reading with staleness — new `Cache` method

Add a small value object + method to `cache_utils.py` (keeps `read_result` unchanged so the
existing double-checked read and direct unit tests are unaffected):

```python
@dataclass
class CacheReadResult(Generic[R]):
    result: CachedResult[R]
    is_stale: bool

class Cache(Generic[R]):
    # ...
    def read_result_and_freshness(self, value_key: str) -> CacheReadResult[R]:
        """Read a hit within the *hard* TTL and report staleness.
        Raises CacheKeyNotFoundError past the hard window (or on validate-fail for
        cache_resource). Default: foreground behavior (never stale)."""
        return CacheReadResult(self.read_result(value_key), is_stale=False)
```

- Base implementation delegates to `read_result` and reports `is_stale=False` — correct for
  foreground and any non-background cache.
- `ResourceCache` overrides it: under `_mem_cache_lock`, probe presence
  (`value_key in self._mem_cache`), run `validate` if configured (validate-fail ⇒ discard the
  stale entry and raise `CacheKeyNotFoundError` ⇒ foreground recompute — matches spec), then
  compute `is_stale` from `stored_at` + `fresh_ttl_seconds` (only when
  `refresh_mode=="background"`; otherwise `False`).
- `DataCache` overrides it: `read_result` already unpickles `CachedResult`; compute `is_stale`
  from its `stored_at` when `refresh_mode=="background"`.

### 3.4 `CachedFunc.__call__` / `_get_or_create_cached_value` changes

Current happy path (`_get_or_create_cached_value`, lines 288-326):

```python
cache = self._info.get_function_cache(self._function_key)
value_key = _make_value_key(...)
with contextlib.suppress(CacheKeyNotFoundError):
    cached_result = cache.read_result(value_key)
    return self._handle_cache_hit(cached_result)
# spinner + _handle_cache_miss(...)
```

New path:

```python
cache = self._info.get_function_cache(self._function_key)
value_key = _make_value_key(...)
try:
    read = cache.read_result_and_freshness(value_key)
    if read.is_stale:                      # background mode, [ttl, 2*ttl)
        self._maybe_trigger_background_refresh(cache, value_key, func_args, func_kwargs)
    return self._handle_cache_hit(read.result)   # no replay in background mode (see 3.7)
except CacheKeyNotFoundError:
    pass
# foreground miss: spinner + _handle_cache_miss(...)   (unchanged)
```

- Fresh hit: identical to today (background mode just skips replay in `_handle_cache_hit`).
- Stale hit: return stale value immediately, no spinner, trigger a (deduped) refresh.
- Hard miss (`>= 2*ttl` or validate-fail): unchanged blocking foreground compute.
- The double-checked read inside `_handle_cache_miss` (line 373) stays `read_result` — after
  acquiring the compute lock we just want the freshest hit; staleness handling there is
  unnecessary (if present it's fresh-enough to return).

### 3.5 Background refresh executor (shared, bounded)

New module: **`lib/streamlit/runtime/caching/cache_background_refresh.py`** — a process-wide
manager (single instance), so a mass-expiry event can't spawn unbounded threads.

```python
_MAX_WORKERS: Final = 4          # recommended default; small, bounded (see rationale)
_FAILURE_COOLDOWN_SECONDS: Final = 60.0

class _BackgroundRefreshManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._executor: ThreadPoolExecutor | None = None
        self._slots = threading.Semaphore(_MAX_WORKERS)   # skip-when-full, no queueing
        self._threads_unavailable = False                 # platform degradation latch

    def submit(self, task: Callable[[], None]) -> bool:
        """Try to run `task` on the pool. Return True if scheduled, False if skipped
        (pool saturated or thread creation unavailable)."""
        if self._threads_unavailable:
            return False
        if not self._slots.acquire(blocking=False):
            return False                                  # all workers busy -> skip
        try:
            executor = self._ensure_executor()
            def _runner() -> None:
                try:
                    task()
                finally:
                    self._slots.release()
            executor.submit(_runner)                      # may raise RuntimeError
            return True
        except RuntimeError:                              # can't start new thread
            self._slots.release()
            self._threads_unavailable = True
            _LOGGER.warning("Background cache refresh unavailable on this runtime; "
                            "falling back to foreground refresh at hard expiry.")
            return False
        except Exception:
            self._slots.release()
            return False
```

Key points:
- **Bounded concurrency without queueing:** `Semaphore(_MAX_WORKERS)` gates submission;
  when all workers are busy `submit` returns `False` and the caller skips (stale still
  served; re-triggered on next access). This satisfies "skip rather than build a backlog".
  (Using a plain `ThreadPoolExecutor` alone would queue unboundedly.)
- **Pool size rationale:** default `4`. Background refreshes are I/O-bound (DB/API/model),
  concurrency should be small and predictable; SiS/Cloud restrict thread counts. Keep it a
  private module constant (spec defers the exact number to the tech spec). Optionally allow a
  config override later — not needed for MVP.
- **Graceful degradation:** `ThreadPoolExecutor` starts worker threads lazily inside
  `submit`; a restricted runtime raises `RuntimeError("can't start new thread")`. We catch it,
  latch `_threads_unavailable=True`, and permanently degrade to foreground-at-hard-expiry.
  Stale hits still return immediately (the trigger just no-ops).
- Lazy `_ensure_executor()` (double-checked under `_lock`) — no threads created until the
  first background refresh is actually needed.
- A module-level singleton `_background_refresh_manager` + a `reset()`/shutdown helper for
  tests.

**Dedup + cooldown + trigger** live on `CachedFunc` (it owns args + the cache):

```python
def _maybe_trigger_background_refresh(self, cache, value_key, func_args, func_kwargs):
    # Cooldown: skip if a recent failure's per-key cooldown is still active.
    if cache.in_refresh_cooldown(value_key):          # now < cooldown_until
        return
    # Dedup: the per-key compute lock. Non-blocking acquire in the script thread.
    lock = cache.compute_value_lock(value_key)
    if not lock.acquire(blocking=False):
        return                                        # a compute/refresh already in flight
    # Record adoption metric once (see 3.9).
    self._record_background_refresh_metric_once()
    scheduled = _background_refresh_manager.submit(
        lambda: self._run_background_refresh(cache, value_key, func_args, func_kwargs, lock)
    )
    if not scheduled:
        lock.release()                                # degraded / saturated -> keep serving stale
```

- The **per-key `compute_value_lock`** doubles as the "refresh in flight" flag: a
  non-blocking acquire that fails means either a foreground compute or another background
  refresh already holds it → skip (one refresh per key). The lock is **handed to the worker**,
  which releases it in a `finally` (a `threading.Lock` may be released by a different thread).
- If the executor can't schedule (saturated/degraded), we release the lock immediately and
  keep serving stale.

**The worker** (`CachedFunc._run_background_refresh`, runs context-free, no ctx attached):

```python
def _run_background_refresh(self, cache, value_key, func_args, func_kwargs, lock):
    try:
        # Context-free compute. NO calling_cached_function() wrapper: we don't capture or
        # replay messages in background mode, and st.* calls no-op without a ctx (cursor is
        # None -> _enqueue is a no-op).
        new_value = self._info.func(*func_args, **func_kwargs)
        cache.write_background_refresh_result(value_key, new_value)   # validity checks inside
    except Exception as ex:
        cache.mark_refresh_failed(value_key)          # set per-key cooldown
        _LOGGER.warning("Background refresh failed for %s(...): %s",
                        getattr(self._info.func, "__qualname__", "?"), ex)
    finally:
        lock.release()
```

- Never raises to the caller; failure logs a warning, sets cooldown, keeps stale entry.
- On success, `write_background_refresh_result` does the atomic validity-checked write-back
  (see 3.6). It must NOT throw for orphaned cases — it discards instead.

**Cooldown storage:** a small per-cache dict `value_key -> cooldown_until` guarded by a lock,
with helper methods on the cache (`in_refresh_cooldown`, `mark_refresh_failed`,
`clear_refresh_cooldown` on success). Living on the cache object means cooldowns reset if the
cache is recreated (acceptable).

### 3.6 Orphaned / late refresh discarding + resource release

`write_background_refresh_result(value_key, new_value)` on each cache does the checks **under
the cache's write lock**, in this order, discarding (not writing) if any fails:

1. **Cache detached** — `cache._active is False`. The managers set `_active=False` when a
   cache is removed/replaced:
   - `DataCaches.get_cache` on param change before creating the replacement (lines 220-231).
   - `ResourceCaches.get_cache` on param change (analogous).
   - `clear_session(session_id)` (session end / disconnect) for every cache of that session.
   - `clear_all()` for every cache.
   This covers **`scope="session"` session-end** (no ctx needed in the worker — we just read a
   boolean) and **global param-change recreation**.
2. **Generation changed** — `cache._generation != expected_generation`. `expected_generation`
   is captured at trigger time. `Cache._clear(key=None)` (whole-cache `.clear()`) increments
   `_generation`. This guards the ABA case where the cache was fully cleared and possibly
   repopulated during the refresh. (Per-key `clear(key)` does **not** bump generation — it's
   covered by the presence check below, so unrelated keys aren't falsely discarded.)
3. **Entry absent (hard-evicted / LRU-evicted / per-key cleared)** — probe presence
   (`value_key in self._mem_cache` for resource; `storage.get`-not-raising for data). If the
   entry is gone (past `2*ttl`, evicted under `max_entries`, or `clear(key)`ed) → discard so
   the next access is a normal blocking miss.

If all checks pass → write back with a **fresh `stored_at`** (resets both clocks):
- **`cache_resource`:** `self._mem_cache.safe_del(value_key)` first (fires the **replaced**
  resource's `on_release`), then `self._mem_cache[value_key] = CachedResult(new_value, [], ...,
  stored_at=now)`. Both ops under `_mem_cache_lock` → atomic replace-with-release.
- **`cache_data`:** re-pickle `CachedResult(new_value, [], main_id, sidebar_id,
  stored_at=now)` and `storage.set(value_key, pickled)` (no release concept for data).

On **discard** for `cache_resource`: call the user `on_release(new_value)` so a resource
produced by an orphaned/detached refresh doesn't leak. (`ResourceCache` keeps a reference to
the raw user `on_release` for this; the `TTLCleanupCache` hook wraps it for eviction.) For
`cache_data`, discard is a no-op (drop the value).

On **success**: `clear_refresh_cooldown(value_key)`.

`main_id`/`sidebar_id` for the background-written `CachedResult`: background mode never
replays, and the worker has no ctx, so store empty-safe defaults (`st._main._id` may be read
without a ctx since it's just `str(id(...))` of the module-global DGs — fine). These IDs are
only consumed by `replay_cached_messages`, which we skip in background mode.

### 3.7 No `st.*` replay in background mode + warning

- **Disable replay on hits:** `_handle_cache_hit` checks
  `self._info.refresh_mode == "background"` and skips `replay_cached_messages`
  (the stored `messages` are empty anyway; skipping is explicit and cheap).
- **Don't store messages (background mode):** in `_handle_cache_miss`, after computing, when
  `refresh_mode=="background"`, pass `messages=[]` to `write_result` regardless of what was
  captured.
- **Warn on display commands (foreground miss path only):** still wrap the foreground miss
  compute in `calling_cached_function(...)` (so widget usage still warns as today and messages
  are captured). After compute, if `refresh_mode=="background"` **and**
  `cached_message_replay_ctx._most_recent_messages` is non-empty → emit a new warning
  analogous to `CachedWidgetWarning`:
  - Add `CachedStFunctionInBackgroundModeWarning(StreamlitAPIWarning)` (in
    `cache_errors.py`, or alongside `CachedWidgetWarning` in `policies.py`). Message: display
    output isn't replayed on cache hits when `refresh_mode="background"`; move display calls
    outside the cached function or use `refresh_mode="foreground"`.
  - Emit via `st.exception(warning)` (same channel as `check_cache_replay_rules`), so it shows
    a stack trace pointing at the user's function. This runs during the real miss (has a ctx).
- **Background refresh (worker):** runs context-free with no `calling_cached_function`
  wrapper; `st.*` display commands no-op (cursor is `None`), so nothing to capture, replay, or
  warn about there. Documented as a caveat.

### 3.8 Spinner

No change to spinner logic needed. The stale-hit path returns from
`_get_or_create_cached_value` **before** reaching the spinner block (which only wraps
`_handle_cache_miss`). Foreground miss and (implicitly) the blocking recompute at hard expiry
keep the spinner. Background refresh (worker) never shows a spinner (no ctx). This satisfies
"no spinner on stale serve".

### 3.9 Metrics instrumentation

`gather_metrics` records arg **names/types**, not string values, and suppresses nested
tracked commands (so a marker call inside the already-tracked `_decorator` would be dropped).
Approach: a dedicated tracked no-op marker, invoked from `CachedFunc` at **call time** (which
is not itself a tracked command, so the marker is recorded as a top-level command):

```python
# cache_data_api.py
@gather_metrics("cache_data_background_refresh")
def _record_cache_data_background_refresh() -> None: ...

# cache_resource_api.py
@gather_metrics("cache_resource_background_refresh")
def _record_cache_resource_background_refresh() -> None: ...
```

- `CachedFunc._record_background_refresh_metric_once()` calls the appropriate marker the first
  time a background-mode function serves a stale entry / triggers a refresh (guarded by a
  per-`CachedFunc` boolean so it fires at most once per decorated function per process),
  giving an "adoption + active usage" signal. This runs in the script thread (has a ctx) so
  `gather_metrics` records it.
- Marker selection uses `self._info.cache_type` to pick data vs. resource.
- Rationale for call-time (not decoration-time): decoration runs under
  `command_tracking_deactivated`, so a decoration-time marker would be suppressed.

### 3.10 Validation + exact error messages

`refresh_mode` validation happens in the decorator, before wrapping. Add a shared validator
(e.g. in `cache_utils.py`) or inline in each `_decorator`.

- **Invalid `refresh_mode` value** (both APIs), mirroring the existing `scope` check
  (cache_data_api.py line 663):
  > `Unsupported refresh_mode option '{refresh_mode}'. Valid values are 'foreground' or 'background'.`
- **Background requires ttl** (both APIs; check after `ttl` is known):
  > `The 'refresh_mode="background"' option requires a 'ttl' value. Background refresh only makes sense when cache entries can expire. Set a 'ttl' (e.g. ttl="1h") or use refresh_mode="foreground".`
- **Background incompatible with persist** (`cache_data` only; check after `persist` parsed to
  `"disk"`/`None`):
  > `The 'refresh_mode="background"' option is not compatible with 'persist' caching. Persisted (disk) caches do not support TTL-based expiration, which background refresh requires. Use persist=None (the default) with refresh_mode="background", or use refresh_mode="foreground".`

All raise `streamlit.errors.StreamlitAPIException` (imported in both api modules).
`ttl=0` should also be treated as "no ttl" for the background requirement (0 makes no sense);
validate `ttl is None or ttl == 0` after `time_to_seconds` where practical — but keep it
simple: require a non-None, positive `ttl`. Note `time_to_seconds(ttl, coerce_none_to_inf=
False)` returns `None` for `None` — the natural check.

### 3.11 Docstring additions (both decorators)

Add a `refresh_mode` parameter entry to `cache_data._decorator` (cache_data_api.py ~line 505,
after `ttl`) and `cache_resource._decorator` (cache_resource_api.py ~line 410, after `ttl`),
NumPy style with a bullet per Literal value:

> `refresh_mode : "foreground" or "background"`
> How to refresh an entry once its `ttl` expires. This can be one of the following:
> - `"foreground"` (default): When the `ttl` expires, the next access blocks and
>   recomputes the value before returning it (current behavior).
> - `"background"`: Enables bounded stale-while-revalidate. For up to one extra `ttl`
>   after expiry, the stale value is returned immediately (no blocking) while a single
>   refresh runs in a background thread. After `2 * ttl` the entry is evicted and the
>   next access blocks and recomputes. Requires `ttl`.
>
> Plus a `.. note::` covering: background refresh runs without a script context, so the
> cached function must be **context-free** (`st.session_state` and other session-bound APIs
> don't resolve; pass needed values as explicit arguments); `st.*` display output is **not**
> replayed on cache hits in background mode (a warning is shown if display commands are used);
> for `cache_data`, `refresh_mode="background"` is incompatible with `persist`.

Follow the existing docstring/RST conventions (double backticks for literals, blank line after
directives). Keep foreground the documented default.

---

## 4. Files to create / modify

### Create
- `lib/streamlit/runtime/caching/cache_background_refresh.py` — `_BackgroundRefreshManager`
  (shared bounded executor + saturation/degradation), module singleton + test `reset()`.
- `lib/tests/streamlit/runtime/caching/cache_background_refresh_test.py` — executor unit tests.
- `e2e_playwright/st_cache_background_refresh.py` + `..._test.py` — e2e coverage.

### Modify (backend)
- `lib/streamlit/runtime/caching/cache_utils.py`:
  - `RefreshMode` type; `CacheReadResult` dataclass.
  - `CachedFuncInfo`: add `refresh_mode`.
  - `Cache`: `read_result_and_freshness` (default impl); `_generation` (+ bump in `_clear`
    whole-clear); `_active` flag; cooldown helpers (`in_refresh_cooldown`,
    `mark_refresh_failed`, `clear_refresh_cooldown`); abstract/overridable
    `write_background_refresh_result`.
  - `CachedFunc`: staleness branch in `_get_or_create_cached_value`;
    `_maybe_trigger_background_refresh`, `_run_background_refresh`,
    `_record_background_refresh_metric_once`; skip replay + drop messages in background mode
    within `_handle_cache_hit`/`_handle_cache_miss`; shared `refresh_mode` validator.
- `lib/streamlit/runtime/caching/cached_message_replay.py`: add `stored_at` to `CachedResult`.
- `lib/streamlit/runtime/caching/cache_resource_api.py`:
  - `CacheResourceAPI.__call__` overloads + `_decorator`: add `refresh_mode` param, validation,
    docstring; pass to `CachedResourceFuncInfo`.
  - `CachedResourceFuncInfo`: store/forward `refresh_mode`; compute effective TTL.
  - `ResourceCaches.get_cache`: accept `refresh_mode`, compute hard TTL (`2*ttl`), include
    `refresh_mode` in recreate comparison, set `_active=False` on replace/session-clear/
    clear-all, pass `session_id`/`refresh_mode`/`fresh_ttl` to `ResourceCache`.
  - `ResourceCache`: build `TTLCleanupCache` with hard TTL; store raw `on_release`,
    `refresh_mode`, `fresh_ttl_seconds`; override `read_result_and_freshness` (validate gates
    stale serve; compute staleness); implement `write_background_refresh_result` (safe_del old
    + set new, or release-and-discard); set `stored_at` in `write_result`; bump `_generation`
    in `_clear`.
  - `_record_cache_resource_background_refresh` tracked marker.
- `lib/streamlit/runtime/caching/cache_data_api.py`:
  - `CacheDataAPI.__call__` overloads + `_decorator`: add `refresh_mode`, validation
    (background requires ttl; incompatible with persist), docstring; pass to
    `CachedDataFuncInfo`.
  - `CachedDataFuncInfo`: store/forward `refresh_mode`; extend `validate_params` if needed.
  - `DataCaches.get_cache`: accept `refresh_mode`, compute hard TTL for the
    `CacheStorageContext.ttl_seconds` (`2*ttl` for background), include `refresh_mode` in
    recreate comparison, set `_active=False` on replace/session-clear/clear-all, pass
    `session_id`/`refresh_mode`/`fresh_ttl` to `DataCache`.
  - `DataCache`: store `refresh_mode`/`fresh_ttl_seconds`; override
    `read_result_and_freshness`; implement `write_background_refresh_result`; set `stored_at`
    in `write_result`; bump `_generation` in `_clear`.
  - `_record_cache_data_background_refresh` tracked marker.
- `lib/streamlit/elements/lib/policies.py` **or** `cache_errors.py`:
  `CachedStFunctionInBackgroundModeWarning(StreamlitAPIWarning)`.

### Proto / frontend
- **None.** No protobuf, no frontend, no `st.__init__.py` changes (the decorators already
  exist; only new keyword params). Confirmed backend-only.

---

## 5. Test strategy

### Python unit tests

Reuse the established time-fake: `@patch("streamlit.runtime.caching.cache_utils.TTLCACHE_TIMER")`
+ `timer_patch.return_value = <seconds>`. Make background refreshes **deterministic** by
patching the executor to run tasks synchronously (recommended), e.g. patch
`_background_refresh_manager.submit` to invoke the task inline and return `True`, or inject a
same-thread executor via the manager's `reset()`. This avoids sleeps/joins and flakiness.
(Also keep a couple of real-thread tests that wait on completion via
`wait_until`-style polling for a value change, to exercise the actual thread path.)

New/updated files:

- `lib/tests/streamlit/runtime/caching/common_cache_test.py` — add a `CommonCacheBackgroundRefreshTest`
  (parametrized over `cache_data`/`cache_resource`) covering shared behavior:
  - Fresh window `[0,ttl)`: hit, no recompute, no refresh triggered.
  - Stale window `[ttl,2ttl)`: returns **old** value immediately; a background refresh runs;
    after it completes, next access returns the **new** value and both clocks reset.
  - Dedup: many concurrent stale accesses ⇒ compute runs exactly once (assert call count).
  - Hard expiry `>=2ttl`: blocking foreground recompute (new value, no stale serve).
  - Failure: refresh raises ⇒ stale value keeps being served, warning logged, cooldown
    prevents immediate re-trigger; after cooldown, retry occurs.
  - Orphan discard: trigger refresh, `.clear()` (or hard-evict past 2ttl) before it writes ⇒
    result discarded, next access is a foreground miss.
  - No spinner on stale serve (`forward_msg_queue` empty on the stale-hit rerun).
  - No `st.*` replay on hit + warning emitted (patch `st.exception`) when a background-mode
    cached function issues display commands; assert replay does NOT re-enqueue on hit.
  - Cache recreated when `refresh_mode` changes across reruns.

- `lib/tests/streamlit/runtime/caching/cache_data_api_test.py`:
  - `refresh_mode="background"` without `ttl` raises `StreamlitAPIException` (assert message).
  - `refresh_mode="background"` with `persist="disk"` / `persist=True` raises (assert message).
  - Invalid `refresh_mode` value raises (assert message).
  - Background hard TTL = `2*ttl`: with faked timer, entry served stale in `[ttl,2ttl)` and
    absent (`CacheKeyNotFoundError` / foreground miss) at `2*ttl`.
  - `stored_at` round-trips through pickle (freshness correct after unpickle).

- `lib/tests/streamlit/runtime/caching/cache_resource_api_test.py`:
  - `refresh_mode="background"` without `ttl` raises (assert message); invalid value raises.
  - **Replaced-resource release:** on successful background refresh, the previous resource's
    `on_release` fires exactly once (extends `test_on_release_fires` pattern).
  - **Orphan-produced resource release:** an orphaned refresh's freshly-produced resource is
    released via `on_release` (discarded, not written).
  - **validate gates stale serve:** stale entry that fails `validate` ⇒ foreground recompute
    (no stale serve, no background refresh); stale entry that passes `validate` ⇒ stale serve
    + refresh.
  - Session scope: session-scoped background cache serves stale + refreshes; refresh
    completing after `clear_session(session_id)` is discarded (and resource released).

- `lib/tests/streamlit/runtime/caching/cache_background_refresh_test.py` (new):
  - Saturation: with `_MAX_WORKERS` busy, `submit` returns `False` (skip, no queue growth).
  - Degradation: patch executor/thread start to raise `RuntimeError` ⇒ `submit` returns
    `False`, `_threads_unavailable` latched, subsequent submits skip without raising.
  - Semaphore released after task completes (success and failure paths).

- `lib/tests/streamlit/typing/cache_types.py`: add `assert_type` calls with
  `refresh_mode="background"` (+`ttl`) on both decorators to lock in the public signature.

### E2E tests (Playwright)

- `e2e_playwright/st_cache_background_refresh.py` (app) + `st_cache_background_refresh_test.py`:
  - A `@st.cache_data(ttl=..., refresh_mode="background")` function whose output includes a
    monotonically increasing counter/timestamp so reruns reveal fresh vs. stale vs.
    refreshed. Use a short `ttl` and a rerun button so the test can: (1) see the first
    (blocking) value, (2) after ttl, see the **same** value instantly (stale serve, no
    spinner), (3) after the background refresh + a rerun, see the **updated** value.
  - A background-mode cached function that calls `st.write(...)` inside ⇒ assert the
    display-command **warning** appears (exception element) and that the output is **not**
    replayed on a subsequent hit (the "must NOT happen" negative check).
  - Assert **no spinner** appears on the stale-serve rerun (negative check).
  - Keep it a single aggregated scenario (e2e is expensive). Deterministic timing via short
    `ttl` + explicit reruns; prefer `wait_until` over fixed timeouts. Snapshots optional
    (behavior is text-driven).

Deterministic time in unit tests is via the faked `TTLCACHE_TIMER`; e2e uses short real ttls +
`wait_until` polling for the value to change (avoid `wait_for_timeout`).

---

## 6. Implementation steps (dependency order)

1. **Types + entry field:** add `RefreshMode` + `CacheReadResult` to `cache_utils.py`; add
   `stored_at` to `CachedResult`.
2. **`Cache` base plumbing:** `refresh_mode` on `CachedFuncInfo`; `_active`, `_generation`
   (+ bump on whole-clear), cooldown helpers, default `read_result_and_freshness`, abstract
   `write_background_refresh_result` on `Cache`.
3. **Executor module:** `cache_background_refresh.py` (bounded pool, semaphore, degradation)
   + unit tests.
4. **`CachedFunc` orchestration:** staleness branch, trigger/dedup/cooldown,
   context-free worker, skip-replay + drop-messages in background mode, metric marker,
   shared `refresh_mode` validator.
5. **`cache_resource` wiring:** `_decorator` param/validation/docstring →
   `CachedResourceFuncInfo` → `ResourceCaches.get_cache` (hard TTL, recreate compare,
   `_active`) → `ResourceCache` (hard-TTL cache, staleness read w/ validate gate,
   `write_background_refresh_result` with `safe_del`/release-on-discard, `stored_at`,
   generation bump); resource metric marker + warning class.
6. **`cache_data` wiring:** `_decorator` param/validation (ttl-required, persist-incompatible)/
   docstring → `CachedDataFuncInfo` → `DataCaches.get_cache` (hard TTL into
   `CacheStorageContext`, recreate compare, `_active`) → `DataCache` (staleness read,
   `write_background_refresh_result`, `stored_at`, generation bump); data metric marker.
7. **Tests:** unit (common + per-api + executor + typing), then e2e app + test.
8. **Validate:** `make check` (format, lint, types, unit tests on changed files); then
   `make run-e2e-test e2e_playwright/st_cache_background_refresh_test.py`. Run
   `uv run pytest lib/tests/streamlit/runtime/caching/` for the full caching suite.

---

## 7. Key decisions & trade-offs

- **Hard TTL = `2*ttl` + `stored_at` freshness** (vs. dual-TTL in `TTLCache`): reuses all
  eviction/LRU/`on_release` machinery untouched; minimal, storage-agnostic. Cost: one extra
  field on `CachedResult` and a per-read subtraction.
- **`stored_at` on `CachedResult`** (vs. parallel freshness dict / new `TTLCache` accessor):
  survives pickle for `cache_data`; no lockstep-eviction bookkeeping; no `CacheStorage`
  protocol change. Cost: mild coupling of a bookkeeping field into a shared dataclass
  (mitigated with a default + `getattr`).
- **Per-key `compute_value_lock` as the in-flight flag** (non-blocking acquire, released by
  the worker): zero new per-key locking primitives, and it correctly serializes a
  hard-expiry foreground miss against an in-progress refresh (dedup across the boundary).
  Cost: at the exact `2*ttl` boundary, a foreground caller may block on a doomed in-flight
  refresh before recomputing — an edge case, no worse than today's blocking behavior, and the
  discard rule keeps correctness. Note this in the tech spec.
- **Semaphore-gated bounded pool, skip-when-full** (vs. unbounded `ThreadPoolExecutor`
  queue): prevents a hidden backlog of possibly-never-needed refreshes during mass expiry;
  matches spec. Cost: under sustained saturation some stale keys just keep serving stale until
  a worker frees up (acceptable; re-triggered on next access).
- **Context-free worker relying on `st.*` no-op without ctx**: verified via
  `cursor.get_container_cursor` returning `None` (⇒ `_enqueue` no-ops, no `NoSessionContext`).
  Simple and matches the "context-free" contract. Cost: a throttled bare-mode log line may
  appear if a function does display work; acceptable and documented.
- **Generation bump on whole-clear only** (not per-key clear): avoids falsely discarding
  refreshes for unrelated keys while still guarding the clear-then-repopulate ABA; per-key
  clear is covered by the presence check.
- **Metric at first stale-serve (call-time)** (vs. decoration-time): decoration runs under
  `command_tracking_deactivated`, so a decoration-time marker would be dropped; call-time
  marker (once per function) yields a real adoption/usage signal.
- **Warn-and-degrade for `st.*` in background mode** (vs. hard error): matches spec and
  Streamlit's existing handling; `st.*` usage is only reliably detectable at first compute, so
  raising would fail late/non-deterministically and break the "just add a param" migration.

---

## 8. Open questions / ambiguities

1. **Pool size + cooldown duration:** proposed `_MAX_WORKERS=4`,
   `_FAILURE_COOLDOWN_SECONDS=60`. Should either be configurable via `config.toml`
   (e.g. `[runner] backgroundRefreshMaxWorkers`)? MVP: private constants; revisit if needed.
2. **Lazy reclamation of never-again-requested stale entries:** the spec mentions an optional
   "lightweight periodic sweep" to bound the worst case where an untouched entry lingers past
   `2*ttl` until the next cache op. Recommend deferring (out of MVP) — rely on the existing
   lazy reap on next write/`expire()`/size-query. Flag for tech-spec decision.
3. **Cooldown scope:** per-key on the cache object (resets when the cache is recreated). Is
   process-global-per-key preferred so param-unrelated recreations don't reset cooldowns?
   Per-cache is simpler; recommend it for MVP.
4. **`ttl=0` / tiny ttl in background mode:** treat `ttl<=0`/`None` as "no ttl" ⇒ validation
   error. Confirm exact boundary handling (`time_to_seconds` returns `None` for `None`).
5. **Metric semantics:** "adoption" (configured) vs. "activity" (actually served stale).
   Plan records at first stale-serve (activity+adoption). Confirm this matches the telemetry
   team's intent; if pure adoption is required, we'd need a non-suppressed decoration-time
   hook.
6. **Interaction with legacy `@st.cache`:** out of scope (legacy API); no `refresh_mode`.
7. **`show_spinner` semantics at hard expiry:** the blocking recompute at `2*ttl` shows the
   spinner (it's a foreground miss). Confirm that's the desired UX (spec implies yes:
   "recompute only at hard expiry via blocking foreground").
