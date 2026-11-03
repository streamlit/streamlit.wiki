"""Compare when Material icons become visible with and without the startup font load.

Swaps each saved build into lib/streamlit/static, starts a server on a private
port, and loads the app in Chromium with the cache disabled and the network
throttled through CDP. Leaves the "preload" build in place at the end.
"""

import json
import shutil
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "lib/streamlit/static"
BUILDS = {
    "baseline": ROOT / "work-tmp/static-baseline",
    "preload": ROOT / "work-tmp/static-preload",
}
APP = ROOT / "work-tmp/icon_font_app.py"
PORT = 8937
URL = f"http://localhost:{PORT}/"
RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 5

# Bytes per second; latency is the added round-trip time in ms.
PROFILES = {
    "slow (1.6 Mbps, 150 ms)": {
        "latency": 150,
        "down": 1_600_000 / 8,
        "up": 750_000 / 8,
    },
    "fast (10 Mbps, 40 ms)": {
        "latency": 40,
        "down": 10_000_000 / 8,
        "up": 5_000_000 / 8,
    },
}

INIT_SCRIPT = """
(() => {
  window.__marks = {}
  const mark = name => { window.__marks[name] ??= performance.now() }
  document.fonts.addEventListener("loadingdone", event => {
    for (const face of event.fontfaces) {
      if (face.family.includes("Material Symbols")) mark("iconFontLoaded")
    }
  })
  new MutationObserver(() => {
    if (document.querySelector('[data-testid="stIconMaterial"]')) mark("firstIcon")
    const h1 = document.querySelector("h1")
    if (h1 && h1.textContent.includes("Home")) mark("title")
  }).observe(document, { childList: true, subtree: true })
})()
"""

COLLECT = """
() => {
  const entries = performance.getEntriesByType("resource")
  const font = entries.find(e => e.name.includes("MaterialSymbols"))
  const js = entries.filter(e => e.initiatorType === "script" || e.name.endsWith(".js"))
  const initialJsEnd = Math.max(
    ...js.filter(e => e.startTime < (window.__marks.title ?? Infinity)).map(e => e.responseEnd)
  )
  return {
    ...window.__marks,
    fontStart: font ? font.startTime : null,
    fontEnd: font ? font.responseEnd : null,
    initialJsEnd,
  }
}
"""


def swap_build(name: str) -> None:
    shutil.rmtree(STATIC)
    shutil.copytree(BUILDS[name], STATIC)


def start_server() -> subprocess.Popen:
    proc = subprocess.Popen(
        [
            str(ROOT / ".venv/bin/streamlit"),
            "run",
            str(APP),
            "--server.port",
            str(PORT),
            "--server.headless",
            "true",
            "--global.developmentMode",
            "false",
            "--browser.gatherUsageStats",
            "false",
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(100):
        try:
            with urllib.request.urlopen(f"{URL}_stcore/health", timeout=1) as r:
                if r.status == 200:
                    return proc
        except OSError:
            time.sleep(0.2)
    proc.terminate()
    raise RuntimeError("server did not start")


def measure_once(browser, profile: dict) -> dict:
    context = browser.new_context()
    page = context.new_page()
    page.add_init_script(INIT_SCRIPT)
    cdp = context.new_cdp_session(page)
    cdp.send("Network.enable")
    cdp.send("Network.setCacheDisabled", {"cacheDisabled": True})
    cdp.send(
        "Network.emulateNetworkConditions",
        {
            "offline": False,
            "latency": profile["latency"],
            "downloadThroughput": profile["down"],
            "uploadThroughput": profile["up"],
        },
    )
    page.goto(URL, wait_until="commit")
    page.wait_for_function(
        "window.__marks && window.__marks.firstIcon && window.__marks.iconFontLoaded"
        " && window.__marks.title",
        timeout=120_000,
    )
    result = page.evaluate(COLLECT)
    result["iconsVisible"] = max(result["firstIcon"], result["iconFontLoaded"])
    context.close()
    return result


def main() -> None:
    results: dict = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name in BUILDS:
            swap_build(name)
            server = start_server()
            try:
                for label, profile in PROFILES.items():
                    measure_once(browser, profile)  # warm the server, discard
                    runs = [measure_once(browser, profile) for _ in range(RUNS)]
                    results.setdefault(label, {})[name] = runs
            finally:
                server.terminate()
                server.wait()
        browser.close()

    keys = [
        "initialJsEnd",
        "title",
        "firstIcon",
        "fontStart",
        "fontEnd",
        "iconsVisible",
    ]
    for label, variants in results.items():
        print(f"\n== {label}: median ms over {RUNS} runs ==")
        print(f"{'':10}" + "".join(f"{k:>14}" for k in keys))
        for name, runs in variants.items():
            row = [statistics.median(r[k] for r in runs) for k in keys]
            print(f"{name:10}" + "".join(f"{v:>14.0f}" for v in row))
    (ROOT / "work-tmp/icon-font-timings.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
