"""Print the combined gzip -9 size of the Vega stack's minified dist files."""

import gzip
import sys
from pathlib import Path

node_modules = Path(sys.argv[1])
total = 0
for rel in (
    "vega/build/vega.min.js",
    "vega-lite/build/vega-lite.min.js",
    "vega-embed/build/vega-embed.min.js",
):
    path = node_modules / rel
    if not path.exists():
        print(f"missing {rel}")
        continue
    size = len(gzip.compress(path.read_bytes(), compresslevel=9))
    total += size
    print(f"{rel:40} {size / 1024:6.0f} KiB")
print(f"{'total':40} {total / 1024:6.0f} KiB")
