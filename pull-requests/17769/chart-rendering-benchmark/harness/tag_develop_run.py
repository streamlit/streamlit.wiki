"""Tag a rerun on a newer build so it shows up as its own row in the analysis.

Usage: uv run python tag_develop_run.py <in.jsonl> <out.jsonl> <variant> <build>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

src, dst, variant, build = sys.argv[1:5]
rows = [json.loads(line) for line in Path(src).read_text().splitlines() if line.strip()]
with Path(dst).open("w") as f:
    for r in rows:
        if r.get("lib") == "none":
            r["variant"] = f"baseline-{build}"
        else:
            r["variant"] = variant
        r["build"] = build
        f.write(json.dumps(r) + "\n")
print(f"{len(rows)} rows -> {dst}")
