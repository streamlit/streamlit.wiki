"""Compare cold-load metrics of the same configs between two builds.

Usage: uv run python compare_builds.py <before.jsonl> <after.jsonl>
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path


def load(path: str) -> dict[tuple, list[dict]]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for line in Path(path).read_text().splitlines():
        r = json.loads(line)
        if r.get("status") == "ok":
            groups[r["lib"], r["type"], r["n"]].append(r)
    return groups


def med(rows: list[dict], key) -> float:
    return statistics.median(key(r) for r in rows)


def chunk_mb(r: dict) -> float:
    return sum(x[4] or 0 for x in r.get("resources") or []) / 1e6


before, after = load(sys.argv[1]), load(sys.argv[2])
print("| Config | lazy JS (MB) | present (ms) | settled (ms) | long tasks (ms) |")
print("|---|---:|---:|---:|---:|")
for key in sorted(set(before) & set(after)):
    b, a = before[key], after[key]
    cells = []
    for fn, fmt in (
        (chunk_mb, "{:.2f}"),
        (lambda r: r["t_present"], "{:.0f}"),
        (lambda r: r["t_settled"], "{:.0f}"),
        (lambda r: r["load_lt_total_ms"], "{:.0f}"),
    ):
        cells.append(f"{fmt.format(med(b, fn))} → {fmt.format(med(a, fn))}")
    lib, chart_type, n = key
    print(f"| {lib} {chart_type} {n:,} | " + " | ".join(cells) + " |")
