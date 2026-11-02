"""Compare Altair update cost: full re-embed vs. swapping data into the view.

Altair charts name each dataset by a content hash, so new data changes the
spec and the frontend rebuilds the Vega view. The `vldata_shape*` variants pass
the frame as `st.vega_lite_chart` data (stable spec) and change its row count,
so the frontend swaps the data into the existing view instead.
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

rows = [
    json.loads(line)
    for p in sys.argv[1:]
    for line in Path(p).read_text().splitlines()
    if line.strip()
]
upd: dict[tuple, list[float]] = defaultdict(list)
lt: dict[tuple, list[float]] = defaultdict(list)
for r in rows:
    if r.get("status") == "ok" and r.get("update_status") == "ok":
        key = (r["type"], r["variant"], r["n"])
        upd[key].append(r["upd_settled_ms"])
        lt[key].append(r["upd_lt_total_ms"])


def cell(key: tuple) -> str:
    if key not in upd:
        return "–"
    u, t = statistics.median(upd[key]), statistics.median(lt[key])
    return f"{u / 1000:.2f} s / {t / 1000:.2f} s"


print(
    "| Chart | rows | Re-embed, SVG | Data swap, SVG | Re-embed, canvas | Data swap, canvas |"
)
print("|---|---:|---:|---:|---:|---:|")
for chart_type in ("line", "scatter", "bar"):
    for n in (10_000, 100_000, 500_000):
        print(
            f"| {chart_type} | {n:,} | {cell((chart_type, 'default', n))} | {cell((chart_type, 'vldata_shape', n))} | "
            f"{cell((chart_type, 'canvas', n))} | {cell((chart_type, 'vldata_shape_canvas', n))} |"
        )
