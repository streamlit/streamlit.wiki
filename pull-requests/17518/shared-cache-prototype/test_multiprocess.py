"""Replicas as separate OS processes sharing one directory or one Redis server."""

from __future__ import annotations

import multiprocessing
import threading
from typing import Any

import pytest
from fakeredis import TcpFakeServer
from mp_worker import cold_start, run_replica
from shared_cache import SharedDataCache

_REPLICAS = 4


@pytest.fixture(params=["disk", "redis"])
def shared_location(request: pytest.FixtureRequest, tmp_path: Any) -> Any:
    if request.param == "disk":
        yield "disk", str(tmp_path / "cache")
        return
    server = TcpFakeServer(("127.0.0.1", 0), server_type="redis")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield "redis", server.server_address
    server.shutdown()
    server.server_close()


def test_concurrent_replicas_never_see_wrong_or_torn_values(
    shared_location: Any,
) -> None:
    kind, location = shared_location
    keys = [f"k{i}" for i in range(10)]
    iterations = 400
    ctx = multiprocessing.get_context("spawn")
    with ctx.Pool(_REPLICAS) as pool:
        results = pool.starmap(
            run_replica,
            [
                (kind, location, replica_id, iterations, keys)
                for replica_id in range(_REPLICAS)
            ],
        )

    assert sum(r["wrong_values"] for r in results) == 0
    total_computes = sum(r["computes"] for r in results)
    print(
        f"\n{kind}: {total_computes} computes for {_REPLICAS * iterations} reads",
        results,
    )
    # Clears force recomputes, but most reads are served from the near cache or
    # from values that other replicas computed.
    assert total_computes < _REPLICAS * iterations / 5


def test_cold_key_is_computed_once_across_processes(shared_location: Any) -> None:
    kind, location = shared_location
    ctx = multiprocessing.get_context("spawn")
    with ctx.Manager() as manager:
        barrier = manager.Barrier(_REPLICAS)
        with ctx.Pool(_REPLICAS) as pool:
            computes = pool.starmap(cold_start, [(kind, location, barrier)] * _REPLICAS)
    assert sum(computes) == 1


class _BrokenStorage:
    def get(self, key: str) -> bytes | None:
        raise ConnectionError("storage down")

    def set(self, key: str, value: bytes, *, ttl_seconds: float | None) -> None:
        raise ConnectionError("storage down")

    def delete(self, key: str) -> None:
        raise ConnectionError("storage down")


def test_storage_outage_degrades_to_local_caching() -> None:
    calls = 0

    def load() -> str:
        nonlocal calls
        calls += 1
        return "value"

    cache = SharedDataCache(_BrokenStorage(), namespace="app", write_behind=False)
    assert cache.get_or_compute("load", "k", load) == "value"
    assert cache.get_or_compute("load", "k", load) == "value"
    assert calls == 1
