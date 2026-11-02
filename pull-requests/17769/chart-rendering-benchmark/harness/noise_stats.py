"""Load-average and repetition-spread statistics for the main run."""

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
ok = [r for r in rows if r["status"] == "ok"]
loads = sorted(r["loadavg"][0] for r in rows if r.get("loadavg"))
print(
    f"load1 over {len(loads)} loads: median {statistics.median(loads):.1f}, p10 {loads[len(loads) // 10]:.1f}, "
    f"p90 {loads[len(loads) * 9 // 10]:.1f}, max {loads[-1]:.1f}"
)
groups: dict[tuple, list[float]] = defaultdict(list)
for r in ok:
    groups[r["type"], r["lib"], r["variant"], r["n"]].append(r["t_settled"])
spreads = sorted(
    (
        (max(v) / min(v), k, [round(x) for x in v])
        for k, v in groups.items()
        if len(v) >= 3
    ),
    reverse=True,
)
print(
    f"configs with 3 ok reps: {len(spreads)}; max/min > 1.25: {sum(s[0] > 1.25 for s in spreads)}; "
    f"> 1.5: {sum(s[0] > 1.5 for s in spreads)}; median max/min {statistics.median(s[0] for s in spreads):.2f}"
)
for s in spreads[:12]:
    print(f"  {s[0]:.2f} {s[1]} {s[2]}")
statuses: dict[str, int] = defaultdict(int)
for r in rows:
    statuses[r["status"]] += 1
print("loads:", len(rows), dict(statuses))
print(
    f"load-gate waiting: {sum(r.get('load_gate_wait_s') or 0 for r in rows) / 60:.0f} min"
)
