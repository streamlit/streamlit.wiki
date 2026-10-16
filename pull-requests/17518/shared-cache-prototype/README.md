# Shared cache storage prototype

Prototype and checks behind the spec in
[#17518](https://github.com/streamlit/streamlit/pull/17518)
(`specs/2026-10-16-cache-data-storage/`). The code is a standalone model of the design,
not integrated with Streamlit's `DataCache`.

## Files

| File | What it is |
|---|---|
| `shared_cache.py` | `SharedDataCache` (per-replica in-memory copies, wall-clock entry envelope, token-based invalidation, leases, background writes, failure handling), `DiskCacheStorage`, and `RedisCacheStorage`. |
| `test_shared_cache.py` | Multi-replica scenarios with replicas as separate cache instances, each run against a shared directory and against fakeredis. |
| `test_multiprocess.py`, `mp_worker.py` | 4 replicas as separate OS processes sharing one directory or one fakeredis TCP server. |
| `benchmark.py` | Cost per cached call on each rerun, with and without in-memory copies, for a 9.6 MB DataFrame. |
| `persist_session_scope_check.py` | Shows that `persist="disk"` with `scope="session"` leaks entries between sessions, and that one session ending deletes every session's entries. |
| `cross_process_key_check.py` | Prints cache keys for several argument types. Run it with different `PYTHONHASHSEED` values: `set` and `frozenset` of strings change, everything else is stable. |
| `cross_app_key_check.py` | Shows that two apps in different folders with the same cached function get the same function key. |

## Running

From the Streamlit repo root, with this folder copied to `work-tmp/shared_cache_prototype/`:

```bash
cd work-tmp/shared_cache_prototype
uv run --with fakeredis --with redis pytest test_shared_cache.py test_multiprocess.py -q -p no:cacheprovider --rootdir .
uv run python benchmark.py
```

`uv run --with` installs `fakeredis` and `redis` only for that command and doesn't change
`uv.lock`. The three check scripts import Streamlit internals, so run them from the repo
root, for example:

```bash
for seed in 1 2 3; do PYTHONHASHSEED=$seed uv run python work-tmp/shared_cache_prototype/cross_process_key_check.py; done
```

## Results (2026-10-16, Apple Silicon laptop)

- All 29 tests passed.
- Multi-process: 4 processes did 1,600 reads of 256 KB values with function and per-key
  clears mixed in. There were zero wrong or torn values, and 52 computes in total, close
  to the minimum the clears force. A cold key requested by 4 processes at once was
  computed once, on both backends.
- Benchmark, cost per cached call on each rerun for a 9.6 MB value:

| Storage | Without in-memory copies | With them |
|---|---|---|
| Memory only (today) | 2.1 ms | – |
| Local disk | 2.7 ms | 1.3 ms |
| Redis, simulated 0.5 ms round trip and 10 Gbit/s | 12 ms | 1.2 ms |
| Redis, simulated 1 ms round trip and 1 Gbit/s | 85 ms | 1.8 ms |

Not covered by the prototype: lease renewal, the disk sweep, and a real Redis server.
fakeredis stands in for Redis, and the Redis benchmark rows use simulated network delays.
