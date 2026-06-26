# Background Refresh for `st.cache_data` / `st.cache_resource` — Implementation Plan

Spec: https://raw.githubusercontent.com/streamlit/streamlit/8568b2f1be36ae530bd253059757d70e4bebb1c0/specs/2026-04-08-cache-background-refresh/product-spec.md

## Feature summary

Add `refresh_type: Literal["foreground", "background"] = "foreground"` to both
`st.cache_data` and `st.cache_resource`.

- `foreground` (default): current behavior — TTL expiry → cache miss → block, recompute, return.
- `background`: TTL expiry → return the stale value immediately, schedule a single
  deduplicated background refresh per key. On success replace the entry; on failure log a
  warning and evict the stale entry (next call becomes a foreground miss surfacing the error).

Constraints:
- `background` requires `ttl`; incompatible with `persist` on `cache_data`.
- Per-process deduplication (one refresh per key at a time).
- Bounded shared `ThreadPoolExecutor` (default 4 workers, config `runner.cacheRefreshMaxWorkers`).
- No spinner on stale return; `show_spinner` only applies to foreground execution.
- No `st.*` replay in background (run without a `ScriptRunContext`; write empty messages).
- SiS/thread-restricted: synchronous foreground fallback.
- Parameter auto-tracked by `gather_metrics` (kwargs captured automatically).

No frontend / proto changes.

## Crux: keeping stale entries available

`cachetools.TTLCache` auto-hides expired entries (via `__contains__`/`__getitem__`), so the
existing storage cannot serve a stale value. Solution: a new `StaleAwareCache` (LRU, no
auto-TTL-eviction) that tracks per-entry `expires_at` and exposes `get_with_status() ->
(value, is_stale)`. Used **only** when `refresh_type="background"` so foreground behavior is
byte-for-byte unchanged.

- `cache_resource`: `ResourceCache._mem_cache` becomes `StaleAwareCache` (with `on_release`)
  for background, else `TTLCleanupCache` (unchanged).
- `cache_data`: `InMemoryCacheStorageWrapper._mem_cache` becomes `StaleAwareCache` for
  background, else `TTLCache` (unchanged). Staleness surfaced through new
  `CacheStorage.get_with_status()`.

## Read-path hook

`CachedFunc._get_or_create_cached_value` (`cache_utils.py`): replace the single
`read_result` fast path with `cache.read_result_with_status(value_key) -> CacheReadResult`:
- `HIT` → replay + return value (unchanged behavior).
- `STALE` → schedule background refresh (deduped, no spinner) + return stale value.
- `MISS` → existing spinner + `_handle_cache_miss` path (unchanged).

`Cache.read_result_with_status` default impl maps `read_result` → HIT/MISS (never STALE).
`DataCache` / `ResourceCache` override to detect STALE only when `_is_background`.

Background worker (`CachedFunc._run_background_refresh`): runs without `ScriptRunContext`,
under `compute_value_lock` to coordinate with foreground misses:
```
try:
    with cache.compute_value_lock(value_key):
        new_value = info.func(*args, **kwargs)
        cache.write_result(value_key, new_value, [])   # empty messages, no replay
except Exception:
    _LOGGER.warning(..., exc_info=True)
    cache.clear(key=value_key)                          # evict stale entry
```
`st._main._id` / `st.sidebar._id` are `str(id(self))` — safe from any thread.

## New module: `background_refresh.py`

`_BackgroundRefreshCoordinator`:
- Lazy singleton `ThreadPoolExecutor(max_workers=config runner.cacheRefreshMaxWorkers or 4)`.
- `_in_flight: set` guarded by a lock for dedup keyed by `(id(cache), value_key)`.
- `schedule(key, fn)`: dedup; submit; on `RuntimeError` (threads unavailable) set a flag and
  run synchronously thereafter (SiS fallback). `_run` clears in-flight in `finally`.
- `shutdown()` for test teardown.
- Module-level `schedule_background_refresh(key, fn)` helper (lazy-imported in `cache_utils`
  so it is easily patchable in tests and avoids import cycles).

## Files to modify

- `cache_utils.py`: `RefreshType` alias; `CacheEntryStatus` enum + `CacheReadResult`;
  `Cache.read_result_with_status` default; `CachedFuncInfo.refresh_type`; hook +
  `_schedule_background_refresh` + `_run_background_refresh`.
- `cache_data_api.py`: API overloads/docstring; `CachedDataFuncInfo.refresh_type`;
  `DataCaches.get_cache` identity + plumbing; `CacheStorageContext` refresh_type;
  `DataCache` (`_is_background`, `read_result_with_status`, `_deserialize_entry` refactor);
  validation (`background` requires ttl, rejects persist).
- `cache_resource_api.py`: API overloads/docstring; `CachedResourceFuncInfo.refresh_type`;
  `ResourceCaches.get_cache` identity + plumbing; `ResourceCache` (mem cache choice,
  `read_result_with_status`); validation (`background` requires ttl).
- `storage/cache_storage_protocol.py`: `CacheStorageContext.refresh_type`;
  `CacheStorage.get_with_status` default method.
- `storage/in_memory_cache_storage_wrapper.py`: stale-aware mem cache + `get_with_status`.
- `config.py`: `runner.cacheRefreshMaxWorkers`.

## Files to create

- `lib/streamlit/runtime/caching/stale_aware_cache.py`
- `lib/streamlit/runtime/caching/background_refresh.py`
- Tests: `stale_aware_cache_test.py`, `background_refresh_test.py`,
  `cache_background_refresh_test.py` (end-to-end behavior), extend
  `cache_data_api_test.py` / `cache_resource_api_test.py` validation, typing in
  `cache_types.py`, e2e `e2e_playwright/st_cache_data_background_refresh*.py`.

## Test strategy

- `stale_aware_cache_test.py`: fresh/stale/miss boundary, LRU eviction + on_release, clear.
- `background_refresh_test.py`: dedup (concurrent schedules → single run), in-flight cleanup,
  sync fallback when submit raises RuntimeError.
- `cache_background_refresh_test.py`: parametrized cache_data/cache_resource with patched
  synchronous scheduler + patched `TTLCACHE_TIMER`:
  - stale hit returns old value, function recomputed once, next call fresh;
  - no spinner on stale hit (forward msg queue empty);
  - failed refresh logs warning + evicts (next call recomputes/raises);
  - one real-threaded end-to-end test (poll until refreshed).
- Validation tests: `background` without ttl raises; `cache_data` `background`+persist raises;
  invalid `refresh_type` raises.
- Typing tests: `refresh_type="background"` overload resolves.
- e2e: slow function, assert stale value served instantly after expiry (use displayed
  execution counter, not timing).
