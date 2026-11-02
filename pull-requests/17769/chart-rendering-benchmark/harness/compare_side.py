"""Compare a side experiment (e.g. --ax or the aria variants) with main-run medians.

Usage::

    uv run python compare_side.py ax <side.jsonl> <main.jsonl...>
    uv run python compare_side.py variants <side.jsonl>
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path


def load(paths: list[str]) -> list[dict]:
    return [
        json.loads(line)
        for p in paths
        for line in Path(p).read_text().splitlines()
        if line.strip()
    ]


def med(rows: list[dict], key: str) -> float | None:
    vals = [
        r[key]
        for r in rows
        if r.get("status") == "ok" and isinstance(r.get(key), (int, float))
    ]
    return statistics.median(vals) if vals else None


def fmt(v: float | None) -> str:
    if v is None:
        return "–"
    return f"{v / 1000:.1f} s" if v >= 1000 else f"{v:.0f}"


def group(rows: list[dict]) -> dict[tuple, list[dict]]:
    g: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        g[r["type"], r["lib"], r["variant"], r["n"]].append(r)
    return g


def main() -> None:
    mode = sys.argv[1]
    side = group(load([sys.argv[2]]))
    if mode == "ax":
        main_rows = group(load(sys.argv[3:]))
        print(
            "| Chart | Library / variant | rows | settled, AX off | settled, AX on | ratio | long tasks AX off → on |"
        )
        print("|---|---|---:|---:|---:|---:|---:|")
        for key in sorted(side, key=lambda k: (k[0], k[1], k[2], k[3])):
            off = med(main_rows.get(key, []), "t_settled")
            on = med(side[key], "t_settled")
            st = side[key][0]["status"]
            lt_off = med(main_rows.get(key, []), "load_lt_total_ms")
            lt_on = med(side[key], "load_lt_total_ms")
            ratio = f"{on / off:.1f}×" if on and off else st
            print(
                f"| {key[0]} | {key[1]} {key[2]} | {key[3]:,} | {fmt(off)} | {fmt(on) if on else st} | {ratio} | "
                f"{fmt(lt_off)} → {fmt(lt_on)} |"
            )
    else:
        print(
            "| Chart | rows | default (SVG) | noaria (SVG) | canvas | canvas_noaria |"
        )
        print("|---|---:|---:|---:|---:|---:|")
        keys = sorted({(k[0], k[3]) for k in side})
        for chart_type, n in keys:
            cells = []
            for v in ("default", "noaria", "canvas", "canvas_noaria"):
                rows = side.get((chart_type, "altair", v, n), [])
                cells.append(
                    f"{fmt(med(rows, 't_settled'))} / {fmt(med(rows, 'load_lt_total_ms'))}"
                )
            print(f"| {chart_type} | {n:,} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
