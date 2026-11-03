"""Static-import closure of the chart chunks in a production build.

Usage: uv run python work-tmp/chart-perf/bundle_closure.py [js_dir]

For each entry chunk (EChartsChart, ArrowVegaLiteChart) prints the total size of
the chunks it loads eagerly (static `import ... from "./x.js"` edges only), and
whether `DataFrame.*.js` / `ReadOnlyGrid.*.js` is part of that closure.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

JS_DIR = Path(sys.argv[1] if len(sys.argv) > 1 else "lib/streamlit/static/static/js")
# Static imports only: `import{..}from"./x.js"` and bare `import"./x.js"`.
STATIC_IMPORT = re.compile(r'import(?:[^"\'();]*?from)?\s*"\./([A-Za-z0-9_.\-]+\.js)"')
ENTRIES = ["EChartsChart", "ArrowVegaLiteChart"]


def static_deps(name: str) -> set[str]:
    text = (JS_DIR / name).read_text(encoding="utf-8")
    # Only the module header holds static imports; dynamic imports go through
    # `__vite__mapDeps`/`import("./x.js")` which this pattern doesn't match.
    return set(STATIC_IMPORT.findall(text))


def closure(entry: str) -> set[str]:
    seen: set[str] = set()
    stack = [entry]
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        stack.extend(static_deps(cur) - seen)
    return seen


def find(prefix: str) -> list[str]:
    return sorted(p.name for p in JS_DIR.glob(f"{prefix}.*.js"))


def app_entry() -> str:
    html = (JS_DIR.parent.parent / "index.html").read_text(encoding="utf-8")
    match = re.search(r'src="\./static/js/([^"]+\.js)"', html)
    assert match, "no entry script in index.html"
    return match.group(1)


def main() -> None:
    base = closure(app_entry())
    print(f"app entry {app_entry()}: {sum((JS_DIR / d).stat().st_size for d in base) / 1e6:.2f} MB eager")
    for prefix in ["DataFrame", "ReadOnlyGrid"]:
        files = find(prefix)
        sizes = ", ".join(
            f"{f} ({(JS_DIR / f).stat().st_size / 1e3:.0f} kB)" for f in files
        )
        print(f"{prefix} chunks: {sizes or 'none'}")
    for entry_prefix in ENTRIES:
        for entry in find(entry_prefix):
            deps = closure(entry)
            total = sum((JS_DIR / d).stat().st_size for d in deps)
            direct = static_deps(entry)
            heavy = [
                d for d in deps if d.split(".")[0] in {"DataFrame", "ReadOnlyGrid"}
            ]
            importers = sorted(
                d for d in deps if any(h in static_deps(d) for h in heavy)
            )
            extra = deps - base
            extra_total = sum((JS_DIR / d).stat().st_size for d in extra)
            print(f"\n{entry}: {len(deps)} chunks, {total / 1e6:.2f} MB eager closure")
            print(f"  beyond app entry: {len(extra)} chunks, {extra_total / 1e6:.2f} MB")
            print(f"  DataFrame/ReadOnlyGrid in closure: {sorted(heavy) or 'no'}")
            if importers:
                print(f"  imported statically by: {importers}")
            print(f"  direct static deps of entry: {len(direct)}")
            biggest = sorted(extra, key=lambda d: -(JS_DIR / d).stat().st_size)[:8]
            print(
                "  largest: "
                + ", ".join(
                    f"{d} {(JS_DIR / d).stat().st_size / 1e3:.0f}k" for d in biggest
                )
            )


if __name__ == "__main__":
    main()
