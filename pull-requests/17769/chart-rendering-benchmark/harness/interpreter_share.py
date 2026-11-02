"""Share of Vega self time spent in vega-interpreter, from a .cpuprofile.

The interpreter (DU node table + OU entry point) lives on line 12 of the
Vega chunk; its column range is found by locating `function OU(` and the
start of the node table in the bundle.
"""

from __future__ import annotations

import json
import sys
from collections import Counter

profile = json.load(open(sys.argv[1]))
bundle_lines = open(sys.argv[2]).read().split("\n")
line = bundle_lines[12]
end = line.index("function OU(") + 400
start = line.rfind("Literal:", 0, end)
start = line.rfind("{", 0, start) - 2000 if start > 0 else end - 6000
nodes = {n["id"]: n for n in profile["nodes"]}
self_us: Counter = Counter()
for sample, dt in zip(profile["samples"], profile["timeDeltas"][1:] + [0]):
    self_us[sample] += dt
vega = interp = 0
for nid, us in self_us.items():
    cf = nodes[nid]["callFrame"]
    if "styled-components.BAVNnJMq" not in cf["url"]:
        continue
    vega += us
    if cf["lineNumber"] == 12 and start <= cf["columnNumber"] <= end:
        interp += us
print(
    f"vega self {vega / 1000:.0f} ms, interpreter {interp / 1000:.0f} ms ({interp / vega:.0%}), columns {start}-{end}"
)
