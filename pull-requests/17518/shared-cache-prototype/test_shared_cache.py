"""Multi-replica scenarios for the shared cache prototype.

Run with:
    uv run --with fakeredis --with redis pytest work-tmp/shared_cache_prototype -q -p no:cacheprovider
"""

from __future__ import annotations

import pickle
import threading
import time
from collections import Counter
from typing import Any

import fakeredis
import pytest
from shared_cache import (
    DiskCacheStorage,
    Entry,
    RedisCacheStorage,
    SharedDataCache,
    encode_entry,
)


class Clock:
    def __init__(self, start: float = 1_000_000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class Source:
    """A data source that returns a new version on every compute."""

    def __init__(self) -> None:
        self.calls = 0
        self._lock = threading.Lock()

    def __call__(self) -> str:
        with self._lock:
            self.calls += 1
            return f"v{self.calls}"


class Record:
    pass


class CountingStorage:
    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.calls: Counter[str] = Counter()

    def get(self, key: str) -> bytes | None:
        self.calls["get"] += 1
        return self.inner.get(key)

    def get_many(self, keys: list[str]) -> list[bytes | None]:
        self.calls["get_many"] += 1
        return self.inner.get_many(keys)

    def set(self, key: str, value: bytes, *, ttl_seconds: float | None) -> None:
        self.calls["set"] += 1
        self.inner.set(key, value, ttl_seconds=ttl_seconds)

    def add(self, key: str, value: bytes, *, ttl_seconds: float | None) -> bool:
        self.calls["add"] += 1
        return self.inner.add(key, value, ttl_seconds=ttl_seconds)

    def delete(self, key: str) -> None:
        self.calls["delete"] += 1
        self.inner.delete(key)

    def delete_prefix(self, prefix: str) -> None:
        self.inner.delete_prefix(prefix)


class MinimalStorage:
    """Only the three required methods: no leases, no batching, no cleanup."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner

    def get(self, key: str) -> bytes | None:
        return self.inner.get(key)

    def set(self, key: str, value: bytes, *, ttl_seconds: float | None) -> None:
        self.inner.set(key, value, ttl_seconds=ttl_seconds)

    def delete(self, key: str) -> None:
        self.inner.delete(key)


@pytest.fixture(params=["disk", "redis"])
def make_storage(request: pytest.FixtureRequest, tmp_path: Any) -> Any:
    """Return a factory; each call is a new handle on the same shared data."""
    if request.param == "disk":
        return lambda: DiskCacheStorage(tmp_path / "cache")
    server = fakeredis.FakeServer()
    return lambda: RedisCacheStorage(fakeredis.FakeRedis(server=server))


def replica(storage: Any, **kwargs: Any) -> SharedDataCache:
    return SharedDataCache(storage, namespace="app", **kwargs)


def test_value_computed_on_one_replica_is_reused_by_another(make_storage: Any) -> None:
    source = Source()
    a, b = replica(make_storage()), replica(make_storage())

    assert a.get_or_compute("load", "k", source) == "v1"
    a.flush()
    assert b.get_or_compute("load", "k", source) == "v1"

    assert source.calls == 1
    assert b.stats.shared_hits == 1


def test_hot_keys_do_no_storage_io_between_syncs(make_storage: Any) -> None:
    source = Source()
    mono = Clock()
    storage = CountingStorage(make_storage())
    a = replica(make_storage())
    b = replica(storage, sync_interval=1.0, monotonic_clock=mono)

    a.get_or_compute("load", "k", source)
    a.flush()
    b.get_or_compute("load", "k", source)
    calls_after_first_read = storage.calls.copy()

    for _ in range(1_000):
        assert b.get_or_compute("load", "k", source) == "v1"
    assert storage.calls == calls_after_first_read

    mono.advance(1.0)
    b.get_or_compute("load", "k", source)
    new_calls = storage.calls - calls_after_first_read
    # One batched metadata read per function per sync interval, no value fetch.
    assert new_calls == Counter({"get_many": 1})


def test_function_clear_reaches_other_replicas_within_sync_interval(
    make_storage: Any,
) -> None:
    source = Source()
    mono_b = Clock()
    a = replica(make_storage())
    b = replica(make_storage(), sync_interval=1.0, monotonic_clock=mono_b)
    a.get_or_compute("load", "k", source)
    a.flush()
    assert b.get_or_compute("load", "k", source) == "v1"

    a.clear_function("load")
    assert a.get_or_compute("load", "k", source) == "v2"
    a.flush()

    # Bounded staleness: B may serve the old value until its next sync.
    assert b.get_or_compute("load", "k", source) == "v1"
    mono_b.advance(1.0)
    # B picks up A's new value from the shared storage instead of recomputing.
    assert b.get_or_compute("load", "k", source) == "v2"
    assert source.calls == 2


def test_key_clear_drops_only_near_copies_on_other_replicas(make_storage: Any) -> None:
    load_k1, load_k2 = Source(), Source()
    mono_b = Clock()
    a = replica(make_storage())
    b = replica(make_storage(), sync_interval=1.0, monotonic_clock=mono_b)
    a.get_or_compute("load", "k1", load_k1)
    a.get_or_compute("load", "k2", load_k2)
    a.flush()
    b.get_or_compute("load", "k1", load_k1)
    b.get_or_compute("load", "k2", load_k2)

    a.clear_key("load", "k1")
    mono_b.advance(1.0)

    assert b.get_or_compute("load", "k1", load_k1) == "v2"
    # k2 was not cleared: B fetches it again from storage but doesn't recompute.
    shared_hits_before = b.stats.shared_hits
    assert b.get_or_compute("load", "k2", load_k2) == "v1"
    assert b.stats.shared_hits == shared_hits_before + 1
    assert (load_k1.calls, load_k2.calls) == (2, 1)


def test_clear_all_reaches_other_replicas(make_storage: Any) -> None:
    source = Source()
    mono_b = Clock()
    a = replica(make_storage())
    b = replica(make_storage(), sync_interval=1.0, monotonic_clock=mono_b)
    a.get_or_compute("load", "k", source)
    a.flush()
    b.get_or_compute("load", "k", source)

    a.clear_all()
    mono_b.advance(1.0)

    assert b.get_or_compute("load", "k", source) == "v2"


def test_ttl_is_measured_from_the_original_write_on_every_replica(
    make_storage: Any,
) -> None:
    source = Source()
    wall = Clock()
    a = replica(make_storage(), wall_clock=wall)
    b = replica(make_storage(), wall_clock=wall)
    a.get_or_compute("load", "k", source, ttl=60)
    a.flush()

    wall.advance(50)
    assert b.get_or_compute("load", "k", source, ttl=60) == "v1"

    # B loaded the entry 50s after it was written, but it still expires at 60s.
    wall.advance(11)
    assert b.get_or_compute("load", "k", source, ttl=60) == "v2"


def test_cold_key_is_computed_once_across_replicas(make_storage: Any) -> None:
    calls = Counter[str]()
    lock = threading.Lock()

    def slow_load() -> str:
        with lock:
            calls["load"] += 1
        time.sleep(0.3)
        return "value"

    replicas = [replica(make_storage()) for _ in range(4)]
    barrier = threading.Barrier(len(replicas))
    results: list[str] = []

    def run(cache: SharedDataCache) -> None:
        barrier.wait()
        results.append(cache.get_or_compute("load", "k", slow_load))

    threads = [threading.Thread(target=run, args=(r,)) for r in replicas]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert results == ["value"] * 4
    assert calls["load"] == 1


def test_storage_without_leases_is_still_correct(make_storage: Any) -> None:
    calls = Counter[str]()
    lock = threading.Lock()

    def slow_load() -> str:
        with lock:
            calls["load"] += 1
        time.sleep(0.2)
        return "value"

    replicas = [replica(MinimalStorage(make_storage())) for _ in range(4)]
    barrier = threading.Barrier(len(replicas))
    results: list[str] = []

    def run(cache: SharedDataCache) -> None:
        barrier.wait()
        results.append(cache.get_or_compute("load", "k", slow_load))

    threads = [threading.Thread(target=run, args=(r,)) for r in replicas]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert results == ["value"] * 4
    # Without set-if-absent every replica may compute a cold key once.
    assert 1 <= calls["load"] <= 4


def test_corrupt_and_unreadable_entries_are_recomputed(make_storage: Any) -> None:
    source = Source()
    storage = make_storage()
    cache = replica(storage)
    _, prefix = cache._sync("load")

    storage.set(f"{prefix}/torn", b"not an envelope", ttl_seconds=None)
    # Simulates a value pickled by an app version whose class no longer exists.
    unpicklable = pickle.dumps(Record()).replace(b"Record", b"Gone__")
    entry = Entry(time.time(), float("inf"), unpicklable)
    storage.set(f"{prefix}/old-class", encode_entry(entry), ttl_seconds=None)

    assert cache.get_or_compute("load", "torn", source) == "v1"
    assert cache.get_or_compute("load", "old-class", source) == "v2"
    assert cache.stats.discarded_entries == 2


def test_evicted_metadata_never_brings_back_cleared_entries(make_storage: Any) -> None:
    source = Source()
    storage = make_storage()
    a = replica(storage)
    a.get_or_compute("load", "k", source)
    a.flush()
    a.clear_function("load")

    # The backend evicts the epoch key (for example Redis under memory pressure).
    storage.delete(a._meta_keys("load")[1])

    b = replica(make_storage())
    assert b.get_or_compute("load", "k", source) == "v2"


def test_background_refresh_runs_once_across_replicas(make_storage: Any) -> None:
    source = Source()
    wall = Clock()
    replicas = [replica(make_storage(), wall_clock=wall) for _ in range(3)]
    for cache in replicas:
        cache.get_or_compute("load", "k", source, ttl=10, refresh_mode="background")
        cache.flush()
    assert source.calls == 1

    wall.advance(12)
    for cache in replicas:
        # Stale values are returned immediately while one replica refreshes.
        assert (
            cache.get_or_compute("load", "k", source, ttl=10, refresh_mode="background")
            == "v1"
        )
    for cache in replicas:
        cache.flush()
    assert source.calls == 2

    time.sleep(1.05)  # Past the per-key refresh cooldown.
    for cache in replicas:
        cache.get_or_compute("load", "k", source, ttl=10, refresh_mode="background")
        cache.flush()
    # Replicas that didn't refresh adopt the refreshed entry instead of computing.
    for cache in replicas:
        assert (
            cache.get_or_compute("load", "k", source, ttl=10, refresh_mode="background")
            == "v2"
        )
    assert source.calls == 2


def test_large_values_stay_in_the_near_cache(make_storage: Any) -> None:
    calls = Counter[str]()

    def load_large() -> bytes:
        calls["load"] += 1
        return b"x" * 10_000

    a = replica(make_storage(), max_shared_value_size=1_000)
    b = replica(make_storage(), max_shared_value_size=1_000)
    a.get_or_compute("load", "k", load_large)
    a.flush()
    b.get_or_compute("load", "k", load_large)
    assert calls["load"] == 2
