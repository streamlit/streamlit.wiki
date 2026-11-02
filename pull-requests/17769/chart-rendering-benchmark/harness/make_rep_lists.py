"""Split the passing configs into rep-2 leftovers and the rep-3 list.

Configs that took close to a minute or more per load in rep 1 are not
repeated: at that point the chart is unusable, and one run documents it.
"""

from __future__ import annotations

import json
from pathlib import Path

R = Path(__file__).resolve().parent / "results"
ok = [tuple(c) for c in json.loads((R / "ok.json").read_text())]
slow = {
    ("scatter", "plotly", "svg", 1_000_000),
    ("scatter", "plotly", "svg", 2_000_000),
    ("bar", "plotly", "default", 100_000),
}
done2 = {
    (r["type"], r["lib"], r["variant"], r["n"])
    for r in map(json.loads, (R / "raw_reps23.jsonl").read_text().splitlines())
    if r.get("rep") == 2
}
keep = [c for c in ok if c not in slow]
rem2 = [c for c in keep if c not in done2]
(R / "rep2_remaining.json").write_text(json.dumps(rem2))
(R / "rep3.json").write_text(json.dumps(keep))
print(len(done2), "done in rep 2;", len(rem2), "remaining; rep 3:", len(keep))
