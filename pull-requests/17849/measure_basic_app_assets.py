"""Sum the web asset bytes the basic e2e app loads, for each saved build.

Mirrors test_total_loaded_assets_size_under_threshold in basic_app_test.py, and
also reports whether the icon font was downloaded. Leaves the "preload" build in
lib/streamlit/static at the end.
"""

import shutil
import subprocess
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
APP = ROOT / "e2e_playwright/basic_app.py"
PORT = 8938
URL = f"http://localhost:{PORT}/"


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


def measure(browser) -> tuple[int, int]:
    total = 0
    font = 0
    context = browser.new_context()
    page = context.new_page()

    def on_response(response) -> None:
        nonlocal total, font
        length = response.headers.get("content-length")
        size = int(length) if length else len(response.body())
        total += size
        if "MaterialSymbols" in response.url:
            font += size

    page.on("response", on_response)
    page.goto(URL)
    page.wait_for_load_state()
    page.get_by_text("Hello world").wait_for()
    page.wait_for_timeout(1000)
    context.close()
    return total, font


def main() -> None:
    with sync_playwright() as p:
        for browser_type in (p.chromium, p.firefox, p.webkit):
            browser = browser_type.launch()
            for name, build in BUILDS.items():
                shutil.rmtree(STATIC)
                shutil.copytree(build, STATIC)
                server = start_server()
                try:
                    total, font = measure(browser)
                finally:
                    server.terminate()
                    server.wait()
                print(
                    f"{browser_type.name:9} {name:9} total {total / 1024 / 1024:.2f} MB, "
                    f"icon font {font / 1024:.0f} KB"
                )
            browser.close()


if __name__ == "__main__":
    main()
