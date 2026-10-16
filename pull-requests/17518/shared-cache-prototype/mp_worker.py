"""Replica processes for the multi-process tests."""

from __future__ import annotations

import hashlib
import time
from typing import Any

from shared_cache import DiskCacheStorage, RedisCacheStorage, SharedDataCache


def expected_value(key: str) -> bytes:
    # 256 KB, so a torn read or a mixed-up key would be detected.
    return hashlib.sha256(key.encode()).digest() * 8192


def _storage(kind: str, location: Any) -> Any:
    if kind == "disk":
        return DiskCacheStorage(location)
    import redis

    host, port = location
    return RedisCacheStorage(redis.Redis(host=host, port=port))


def run_replica(
    kind: str, location: Any, replica_id: int, iterations: int, keys: list[str]
) -> dict[str, Any]:
    cache = SharedDataCache(
        _storage(kind, location), namespace="app", sync_interval=0.05
    )
    computes = 0
    wrong_values = 0

    for i in range(iterations):
        key = keys[(i * 7 + replica_id) % len(keys)]

        def compute(key: str = key) -> bytes:
            nonlocal computes
            computes += 1
            return expected_value(key)

        if cache.get_or_compute("load", key, compute) != expected_value(key):
            wrong_values += 1
        if replica_id == 0 and i and i % 100 == 0:
            cache.clear_function("load")
        if replica_id == 1 and i % 37 == 0:
            cache.clear_key("load", key)

    cache.flush()
    return {
        "computes": computes,
        "wrong_values": wrong_values,
        "storage_errors": cache.stats.storage_errors,
    }


def cold_start(kind: str, location: Any, barrier: Any) -> int:
    cache = SharedDataCache(_storage(kind, location), namespace="cold")
    computes = 0

    def slow_load() -> bytes:
        nonlocal computes
        computes += 1
        time.sleep(0.5)
        return b"value"

    barrier.wait()
    assert cache.get_or_compute("load", "k", slow_load) == b"value"
    cache.flush()
    return computes
