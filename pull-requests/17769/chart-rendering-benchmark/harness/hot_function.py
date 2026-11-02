"""Print the source around the hottest self-time function of a .cpuprofile.

Usage: uv run python hot_function.py <profile.cpuprofile> <bundle.js> [function-name]
"""

from __future__ import annotations

import json
import sys
from collections import Counter

profile = json.load(open(sys.argv[1]))
bundle = open(sys.argv[2]).read().split("\n")
wanted = sys.argv[3] if len(sys.argv) > 3 else None
nodes = {n["id"]: n for n in profile["nodes"]}
parent = {c: n["id"] for n in profile["nodes"] for c in n.get("children", [])}
self_us: Counter = Counter()
for sample, dt in zip(profile["samples"], profile["timeDeltas"][1:] + [0]):
    self_us[sample] += dt
candidates = [
    nid
    for nid in self_us
    if nodes[nid]["callFrame"]["url"]
    and (wanted is None or nodes[nid]["callFrame"]["functionName"] == wanted)
]
best = max(candidates, key=lambda i: self_us[i])
cf = nodes[best]["callFrame"]
print(cf, f"{self_us[best] / 1000:.0f} ms")
chain, cur = [], best
for _ in range(14):
    cur = parent.get(cur)
    if cur is None:
        break
    c = nodes[cur]["callFrame"]
    chain.append(
        f"{c['functionName'] or '(anon)'}@{c['lineNumber']}:{c['columnNumber']}"
    )
print("callers:", " <- ".join(chain))
line = bundle[cf["lineNumber"]]
col = cf["columnNumber"]
print(line[max(0, col - 150) : col + 900])
