"""Per-rerun cost of a cache hit with and without the near cache.

Run with:
    uv run python work-tmp/shared_cache_prototype/benchmark.py
"""

from __future__ import annotations

import pickle
import statistics
import tempfile
import time
from typing import Any

import numpy as np
import pandas as pd
from shared_cache import DiskCacheStorage, SharedDataCache, decode_entry

_RERUNS = 30


class DictStorage:
    def __init__(self) -> None:
        self._data: dict[str, bytes] = {}

    def get(self, key: str) -> bytes | None:
        return self._data.get(key)

    def get_many(self, keys: list[str]) -> list[bytes | None]:
        return [self._data.get(key) for key in keys]

    def set(self, key: str, value: bytes, *, ttl_seconds: float | None) -> None:
        self._data[key] = value

    def add(self, key: str, value: bytes, *, ttl_seconds: float | None) -> bool:
        return self._data.setdefault(key, value) is value

    def delete(self, key: str) -> None:
        self._data.pop(key, None)


class SimulatedNetwork:
    """Adds a round trip and transfer time per call, like a Redis in the same region."""

    def __init__(self, inner: Any, *, rtt: float, bytes_per_second: float) -> None:
        self._inner = inner
        self._rtt = rtt
        self._bytes_per_second = bytes_per_second

    def _wait(self, size: int) -> None:
        time.sleep(self._rtt + size / self._bytes_per_second)

    def get(self, key: str) -> bytes | None:
        value = self._inner.get(key)
        self._wait(len(value or b""))
        return value

    def get_many(self, keys: list[str]) -> list[bytes | None]:
        values = self._inner.get_many(keys)
        self._wait(sum(len(v or b"") for v in values))
        return values

    def set(self, key: str, value: bytes, *, ttl_seconds: float | None) -> None:
        self._wait(len(value))
        self._inner.set(key, value, ttl_seconds=ttl_seconds)

    def add(self, key: str, value: bytes, *, ttl_seconds: float | None) -> bool:
        self._wait(len(value))
        return self._inner.add(key, value, ttl_seconds=ttl_seconds)

    def delete(self, key: str) -> None:
        self._wait(0)
        self._inner.delete(key)


def make_frame() -> pd.DataFrame:
    rng = np.random.default_rng(0)
    rows = 300_000
    return pd.DataFrame({name: rng.random(rows) for name in "abcd"})


def median_ms(samples: list[float]) -> float:
    return statistics.median(samples) * 1000


def hit_without_near_cache(storage: Any, key: str) -> float:
    """What a naive shared storage costs: fetch and decode on every rerun."""
    start = time.perf_counter()
    entry = decode_entry(storage.get(key))
    assert entry is not None
    pickle.loads(entry.payload)  # noqa: S301
    return time.perf_counter() - start


def run(name: str, storage: Any, frame: pd.DataFrame) -> None:
    writer = SharedDataCache(storage, namespace="bench", write_behind=False)
    writer.get_or_compute("load", "k", lambda: frame)
    _, prefix = writer._sync("load")
    key = f"{prefix}/k"

    replica = SharedDataCache(storage, namespace="bench")
    start = time.perf_counter()
    replica.get_or_compute("load", "k", lambda: frame)
    first_hit = time.perf_counter() - start

    near_samples = []
    for _ in range(_RERUNS):
        start = time.perf_counter()
        replica.get_or_compute("load", "k", lambda: frame)
        near_samples.append(time.perf_counter() - start)

    naive_samples = [hit_without_near_cache(storage, key) for _ in range(_RERUNS)]
    print(
        f"{name:<34} first hit on replica {first_hit * 1000:7.1f} ms | "
        f"rerun hit without near cache {median_ms(naive_samples):7.1f} ms | "
        f"with near cache {median_ms(near_samples):6.1f} ms"
    )


def main() -> None:
    frame = make_frame()
    size_mb = len(pickle.dumps(frame, protocol=5)) / 1e6
    memory_only = []
    payload = pickle.dumps(frame, protocol=5)
    for _ in range(_RERUNS):
        start = time.perf_counter()
        pickle.loads(payload)  # noqa: S301
        memory_only.append(time.perf_counter() - start)
    print(f"Cached value: DataFrame, {size_mb:.1f} MB pickled")
    print(
        f"{'memory only (today, unpickle per hit)':<34} rerun hit {median_ms(memory_only):6.1f} ms"
    )

    with tempfile.TemporaryDirectory() as root:
        run("local disk", DiskCacheStorage(root), frame)
    run(
        "Redis, same zone (0.5ms, 10 Gbit/s)",
        SimulatedNetwork(DictStorage(), rtt=0.0005, bytes_per_second=1.25e9),
        frame,
    )
    run(
        "Redis, 1 Gbit/s link (1ms RTT)",
        SimulatedNetwork(DictStorage(), rtt=0.001, bytes_per_second=1.25e8),
        frame,
    )


if __name__ == "__main__":
    main()
