"""Candidate eviction strategies for gh-6404, stdlib only.

Each ``evict_*`` function removes ``names`` and every ``sys.modules`` key under
them (``name.``-prefixed children), like ``flush_pending_evictions`` on develop.

- ``evict_develop``: what develop does today, pop immediately.
- ``evict_lite``: pop each key while holding that key's CPython module lock,
  deepest names first.
- ``evict_full``: wait (bounded, by polling) until no other thread owns the
  module lock of any name in the evicted tree, including children that are
  not in ``sys.modules`` yet, then pop the whole tree while holding the global
  import lock so no new import can take a module lock in between.

``install(variant)`` swaps the chosen strategy into Streamlit's
``LocalSourcesWatcher.flush_pending_evictions`` (used by the server launcher).
"""

from __future__ import annotations

import _imp
import sys
import threading
import time
import weakref
from importlib import _bootstrap

POLL_INTERVAL_SECONDS = 0.005
MAX_WAIT_SECONDS = 10.0

# Stats for the measurement scripts.
STATS = {"flushes": 0, "waited": 0, "timed_out": 0, "max_wait": 0.0}


def _tree_keys(names: set[str]) -> list[str]:
    prefixes = tuple(f"{n}." for n in names)
    return [k for k in list(sys.modules) if k in names or k.startswith(prefixes)]


def evict_develop(names: set[str]) -> None:
    for key in _tree_keys(names):
        sys.modules.pop(key, None)


def evict_lite(names: set[str]) -> None:
    keys = sorted(_tree_keys(names), key=lambda k: k.count("."), reverse=True)
    for key in keys:
        with _bootstrap._ModuleLockManager(key):
            sys.modules.pop(key, None)


def _imports_in_progress(
    names: set[str], seen_unowned: weakref.WeakSet | None = None
) -> list[str]:
    """Names in the evicted tree whose module lock another thread owns.

    With ``seen_unowned``, a live lock nobody owns also counts the first time
    it is seen: its importer may have fetched it but not acquired it yet.

    Must be called while holding ``_imp``'s global import lock, which guards
    ``_module_locks``.
    """
    prefixes = tuple(f"{n}." for n in names)
    me = threading.get_ident()
    busy = []
    for name, ref in list(_bootstrap._module_locks.items()):
        if name not in names and not name.startswith(prefixes):
            continue
        lock = ref()
        if lock is None:
            continue
        owner = getattr(lock, "owner", None)
        if owner == me:
            continue
        if owner is not None:
            busy.append(name)
        elif seen_unowned is not None and lock not in seen_unowned:
            seen_unowned.add(lock)
            busy.append(name)
    return busy


def evict_full(names: set[str]) -> None:
    STATS["flushes"] += 1
    start = time.monotonic()
    deadline = start + MAX_WAIT_SECONDS
    waited = False
    while True:
        evicted = []
        _imp.acquire_lock()
        try:
            busy = _imports_in_progress(names)
            timed_out = bool(busy) and time.monotonic() >= deadline
            if not busy or timed_out:
                # Keep references until after the import lock is released, so
                # no module is deallocated (running arbitrary __del__ code)
                # while this thread holds it.
                evicted = [sys.modules.pop(k, None) for k in _tree_keys(names)]
                break
        finally:
            _imp.release_lock()
        waited = True
        time.sleep(POLL_INTERVAL_SECONDS)
    del evicted
    elapsed = time.monotonic() - start
    if waited:
        STATS["waited"] += 1
        STATS["max_wait"] = max(STATS["max_wait"], elapsed)
    if timed_out:
        STATS["timed_out"] += 1


EVICTORS = {"develop": evict_develop, "lite": evict_lite, "full": evict_full}


def _evict_unless_importing(
    names: set[str], *, force: bool, seen_unowned: weakref.WeakSet | None = None
) -> bool:
    """Production-shaped eviction step: one check-and-pop, no waiting.

    Returns False (removing nothing) while another thread imports a module in
    the tree, unless ``force``.
    """
    evicted = []
    _imp.acquire_lock()
    try:
        if _imports_in_progress(names, seen_unowned) and not force:
            return False
        evicted = [sys.modules.pop(k, None) for k in _tree_keys(names)]
    finally:
        _imp.release_lock()
    del evicted
    return True


def make_production_flush(lsw):
    """The flush proposed in the plan: poll with the queue lock released between
    attempts, clear the queue in the same critical section as the pops, and
    evict anyway after a timeout.
    """

    def flush_pending_evictions(self: object) -> None:
        STATS["flushes"] += 1
        start = time.monotonic()
        deadline = start + MAX_WAIT_SECONDS
        waited = False
        seen_unowned: weakref.WeakSet = weakref.WeakSet()
        while True:
            with lsw._pending_evictions_lock:
                if not lsw._pending_evictions:
                    break
                force = time.monotonic() >= deadline
                if _evict_unless_importing(
                    lsw._pending_evictions, force=force, seen_unowned=seen_unowned
                ):
                    lsw._pending_evictions.clear()
                    if force:
                        STATS["timed_out"] += 1
                    break
            waited = True
            time.sleep(POLL_INTERVAL_SECONDS)
        if waited:
            STATS["waited"] += 1
            elapsed = time.monotonic() - start
            STATS["max_wait"] = max(STATS["max_wait"], elapsed)
            print(f"[prototype_fix] flush waited {elapsed:.3f}s", file=sys.stderr)

    return flush_pending_evictions


def install(variant: str) -> None:
    """Patch Streamlit's flush to use one of the strategies above."""
    if variant == "develop":
        return
    from streamlit.watcher import local_sources_watcher as lsw

    if variant == "production":
        lsw.LocalSourcesWatcher.flush_pending_evictions = make_production_flush(lsw)  # type: ignore[method-assign]
        print(f"[prototype_fix] installed {variant!r} eviction", file=sys.stderr)
        return

    evict = EVICTORS[variant]

    def flush_pending_evictions(self: object) -> None:
        with lsw._pending_evictions_lock:
            if not lsw._pending_evictions:
                return
            names = set(lsw._pending_evictions)
            lsw._pending_evictions.clear()
            evict(names)

    lsw.LocalSourcesWatcher.flush_pending_evictions = flush_pending_evictions  # type: ignore[method-assign]
    print(f"[prototype_fix] installed {variant!r} eviction", file=sys.stderr)
