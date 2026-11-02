"""Build --config-list files from existing results.

Usage::

    uv run python make_config_list.py continue <raw.jsonl...> > cont.json
    uv run python make_config_list.py ok <raw.jsonl...> > ok.json

``continue``: rep-1 configs not attempted yet (skipping keys whose failure is a
known ceiling), plus one retry of the other failed sizes and everything above
them. ``ok``: every config with at least one successful load.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness

# Failures that are clearly inherent (main thread pegged for the whole 120 s,
# confirmed separately), so they are not retried.
KNOWN_CEILINGS = {("scatter", "echarts", "default"), ("bar", "plotly", "default")}


def main() -> None:
    mode, paths = sys.argv[1], sys.argv[2:]
    rows = [
        json.loads(line)
        for p in paths
        for line in Path(p).read_text().splitlines()
        if line.strip()
    ]
    attempted = {
        (r["type"], r["lib"], r["variant"], r["n"])
        for r in rows
        if r["status"] != "skipped"
    }
    ok = {
        (r["type"], r["lib"], r["variant"], r["n"]) for r in rows if r["status"] == "ok"
    }
    if mode == "ok":
        print(json.dumps(sorted(ok)))
        return
    failed_keys: dict[tuple, int] = {}
    for r in rows:
        k = (r["type"], r["lib"], r["variant"])
        if r["status"] not in ("ok", "skipped") and r["lib"] != "none":
            failed_keys[k] = min(failed_keys.get(k, r["n"]), r["n"])
    out = []
    for c in harness.build_configs(
        ["line", "scatter", "bar"], ["plotly", "echarts", "altair"], None, None
    ):
        k = (c["type"], c["lib"], c["variant"])
        full = (*k, c["n"])
        if k in KNOWN_CEILINGS and c["n"] >= failed_keys.get(k, 10**12):
            continue
        if k in failed_keys and c["n"] >= failed_keys[k]:
            if full not in ok:
                out.append(full)
            continue
        if full not in attempted:
            out.append(full)
    print(json.dumps(out))


if __name__ == "__main__":
    main()
