"""Print gzip -9 sizes of the built chart chunks."""

import gzip
import sys
from pathlib import Path

js_dir = Path(sys.argv[1])
prefixes = (
    "DeckGlJsonChart.",
    "GraphVizChart.",
    "MermaidChart.",
    "mermaid.core.",
    "mermaid-parser.core.",
    "flowDiagram",
    "EChartsChart.",
    "PlotlyChart.",
    "ArrowVegaLiteChart.",
)
for path in sorted(js_dir.glob("*.js")):
    if path.name.startswith(prefixes):
        raw = path.read_bytes()
        gz = len(gzip.compress(raw, compresslevel=9))
        print(f"{path.name:45} {gz / 1024:8.0f} KiB gz {len(raw) / 1024:8.0f} KiB raw")
