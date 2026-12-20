"""Deterministic thread-level repro for gh-6404 (stdlib only by default).

An importer thread is held inside a module body with a threading.Event while
the main thread evicts the module tree, the way a second ScriptRunner's
``flush_pending_evictions`` does at the start of its run. Then the importer is
released and we record what its import raised.

Scenarios:
- own: thread imports ``b6404_slow``; the tree being evicted is that module
  (CPython ``_load_unlocked`` pops it after exec -> KeyError 'b6404_slow').
- fresh_parent: ``b6404_pkg`` is already imported. The thread imports
  ``b6404_pkg.sub.leaf``; ``sub``'s body is gated and ``leaf``'s body is slow.
  Evicting ``b6404_pkg`` removes ``b6404_pkg.sub`` while the thread is still
  importing ``leaf`` (``_find_and_load_unlocked`` reads ``sys.modules[parent]``
  -> KeyError 'b6404_pkg.sub').
- after_import: the thread finished importing before the flush (control; never
  fails).

Usage (stdlib):
    python -I thread_race_repro.py [develop|lite|full|streamlit|production] [trials]
``develop``, ``lite`` and ``full`` are stdlib copies of the strategies in
prototype_fix.py (``develop`` is the pre-fix pop, on any checkout).
``streamlit`` evicts through the real
``LocalSourcesWatcher.flush_pending_evictions`` from the current checkout, and
``production`` through the prototype of the fix (run both with
``uv run python``).
"""

from __future__ import annotations

import importlib
import os
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import prototype_fix  # noqa: E402

GATE = """\
import threading
entered = threading.Event()
release = threading.Event()
"""
SLOW = """\
import b6404_gate as g
g.entered.set()
g.release.wait(5)
VALUE = 1
"""
SUB = SLOW
LEAF = """\
import time
time.sleep(0.3)
VALUE = 1
"""


def build_modules() -> Path:
    root = Path(tempfile.mkdtemp(prefix="b6404-"))
    (root / "b6404_gate.py").write_text(GATE)
    (root / "b6404_slow.py").write_text(SLOW)
    pkg = root / "b6404_pkg"
    (pkg / "sub").mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "sub" / "__init__.py").write_text(SUB)
    (pkg / "sub" / "leaf.py").write_text(LEAF)
    return root


def make_evictor(impl: str):
    if impl not in {"streamlit", "production"}:
        return prototype_fix.EVICTORS[impl]
    if impl == "production":
        prototype_fix.install("production")
    from streamlit.watcher import local_sources_watcher as lsw

    def evict(names: set[str]) -> None:
        with lsw._pending_evictions_lock:
            lsw._pending_evictions.update(names)
        lsw.LocalSourcesWatcher.flush_pending_evictions(None)  # type: ignore[arg-type]

    return evict


def reset() -> None:
    for key in list(sys.modules):
        if key.startswith(("b6404_slow", "b6404_pkg")):
            del sys.modules[key]
    importlib.invalidate_caches()


def run_trial(scenario: str, evict) -> str:
    import b6404_gate as gate

    reset()
    gate.entered.clear()
    gate.release.clear()
    result: list[str] = []

    if scenario == "own":
        target, evict_names = "b6404_slow", {"b6404_slow"}
    else:
        importlib.import_module("b6404_pkg")
        target, evict_names = "b6404_pkg.sub.leaf", {"b6404_pkg"}

    def importer() -> None:
        try:
            importlib.import_module(target)
            result.append("ok")
        except Exception as ex:
            result.append(f"{type(ex).__name__}: {ex}")

    t = threading.Thread(target=importer, daemon=True)
    if scenario == "after_import":
        gate.release.set()
        t.start()
        t.join(5)
        evict(evict_names)
        return result[0] if result else "hung"

    t.start()
    if not gate.entered.wait(5):
        return "importer never entered the module body"
    # Release the importer shortly after the flush starts, so a flush that
    # waits for in-flight imports can make progress; a flush that does not
    # wait pops immediately.
    threading.Timer(0.05, gate.release.set).start()
    evict(evict_names)
    t.join(10)
    return result[0] if result else "hung"


def main() -> None:
    impl = sys.argv[1] if len(sys.argv) > 1 else "develop"
    trials = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    root = build_modules()
    sys.path.insert(0, str(root))
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    sys.dont_write_bytecode = True
    evict = make_evictor(impl)
    print(f"python {sys.version.split()[0]} impl={impl} trials={trials}")
    for scenario in ("own", "fresh_parent", "after_import"):
        outcomes: dict[str, int] = {}
        for _ in range(trials):
            try:
                out = run_trial(scenario, evict)
            except Exception:
                out = "harness error: " + traceback.format_exc().splitlines()[-1]
            outcomes[out] = outcomes.get(out, 0) + 1
        print(f"  {scenario:13s} {outcomes}")
    if impl in {"full", "production"}:
        print("  full stats:", prototype_fix.STATS)


if __name__ == "__main__":
    start = time.monotonic()
    main()
    print(f"  took {time.monotonic() - start:.1f}s")
