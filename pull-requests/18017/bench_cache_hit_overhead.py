"""Measure the overhead the page-profile cache timing adds to a cache hit."""

from __future__ import annotations

import statistics
import threading
import time
from unittest.mock import MagicMock

import streamlit as st
from streamlit import logger
from streamlit.runtime import Runtime
from streamlit.runtime.caching import cache_call_timer
from streamlit.runtime.caching.cache_type import CacheType
from streamlit.runtime.caching.cache_utils import _make_value_key
from streamlit.runtime.caching.storage.dummy_cache_storage import (
    MemoryCacheStorageManager,
)
from streamlit.runtime.parallel_coordinator import ParallelFragmentCoordinator
from streamlit.runtime.scriptrunner_utils.script_run_context_attr import (
    SCRIPT_RUN_CONTEXT_ATTR_NAME,
)
from tests.testutil import create_mock_script_run_ctx

logger.set_log_level("info")

N = 50_000
REPEATS = 7
WORKERS = 8

mock_runtime = MagicMock(spec=Runtime)
mock_runtime.cache_storage_manager = MemoryCacheStorageManager()
Runtime._instance = mock_runtime
ctx = create_mock_script_run_ctx()
setattr(threading.current_thread(), SCRIPT_RUN_CONTEXT_ATTR_NAME, ctx)


@st.cache_resource(show_spinner=False)
def resource(x: int) -> int:
    return x


@st.cache_data(show_spinner=False)
def data(x: int) -> int:
    return x


import pandas as pd

SMALL_DF = pd.DataFrame({"a": range(1000), "b": ["x"] * 1000})
ARG_DF = pd.DataFrame({"a": range(10_000), "b": ["y"] * 10_000})


@st.cache_data(show_spinner=False)
def query(sql: str, limit: int) -> pd.DataFrame:
    return SMALL_DF


@st.cache_data(show_spinner=False)
def summarize(df: pd.DataFrame) -> int:
    return len(df)


real_start_call = cache_call_timer.start_call


def set_mode(mode: str) -> None:
    if mode == "no timing (develop)":
        cache_call_timer.start_call = lambda _t: cache_call_timer._NOT_RECORDED
        ctx.gather_usage_stats = True
    elif mode == "usage stats off":
        cache_call_timer.start_call = real_start_call
        ctx.gather_usage_stats = False
    else:
        cache_call_timer.start_call = real_start_call
        ctx.gather_usage_stats = True


def hit_loop(func, n: int) -> None:
    for _ in range(n):
        func(1)


def single_thread(func) -> float:
    func(1)
    samples = []
    for _ in range(REPEATS):
        ctx.shared.reset()
        start = time.perf_counter()
        hit_loop(func, N)
        samples.append((time.perf_counter() - start) / N)
    return statistics.median(samples) * 1e6


def parallel(func) -> float:
    func(1)
    samples = []
    for _ in range(REPEATS):
        ctx.shared.reset()
        coordinator = ParallelFragmentCoordinator(
            yield_check=lambda: None, max_workers=WORKERS
        )
        barrier = threading.Barrier(WORKERS + 1)

        def worker() -> None:
            barrier.wait()
            hit_loop(func, N // WORKERS)

        for _ in range(WORKERS):
            coordinator.submit(worker, ctx)
        barrier.wait()
        start = time.perf_counter()
        coordinator.join()
        samples.append((time.perf_counter() - start) / N)
    return statistics.median(samples) * 1e6


def hash_only() -> float:
    start = time.perf_counter()
    for _ in range(N):
        _make_value_key(CacheType.DATA, data.__wrapped__, (1,), {}, None)
    return (time.perf_counter() - start) / N * 1e6


print(f"Argument hashing alone (one int arg): {hash_only():.2f} us")
for label, func in (("cache_resource", resource), ("cache_data", data)):
    for scenario, runner in (
        ("single thread", single_thread),
        (f"{WORKERS} workers", parallel),
    ):
        results = {}
        for mode in ("no timing (develop)", "usage stats off", "recording"):
            set_mode(mode)
            results[mode] = runner(func)
        base = results["no timing (develop)"]
        print(
            f"{label:15s} {scenario:14s} "
            + "  ".join(f"{m}: {v:.2f} us" for m, v in results.items())
            + f"  -> recording adds {results['recording'] - base:+.2f} us/hit"
        )

SQL = "SELECT * FROM orders WHERE region = 'EMEA' ORDER BY created_at DESC"
for label, call in (
    ("cache_data(str, int) -> 1k-row df", lambda: query(SQL, 100)),
    ("cache_data(10k-row df arg)", lambda: summarize(ARG_DF)),
):
    call()
    results = {}
    for mode in ("no timing (develop)", "recording"):
        set_mode(mode)
        samples = []
        for _ in range(REPEATS):
            ctx.shared.reset()
            start = time.perf_counter()
            for _ in range(2000):
                call()
            samples.append((time.perf_counter() - start) / 2000 * 1e6)
        results[mode] = statistics.median(samples)
    base = results["no timing (develop)"]
    print(
        f"{label:36s} develop: {base:.2f} us  recording: {results['recording']:.2f} us"
        f"  -> {results['recording'] - base:+.2f} us/hit"
    )
set_mode("recording")
