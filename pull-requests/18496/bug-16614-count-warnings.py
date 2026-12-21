"""Count Vega "Infinite extent" console warnings per repro case (#16614).

Usage (with `make debug work-tmp/bug-16614-repro.py` running):
    uv run python work-tmp/bug-16614-count-warnings.py http://localhost:3001
    uv run python work-tmp/bug-16614-count-warnings.py http://localhost:3001 --only=line_chart

Loads ``work-tmp/bug-16614-repro.py`` once per ``?case=...`` and prints the
number of "Infinite extent" warnings per case and the fields they name:

- static cases: warnings logged while the page loads;
- ``hover``: extra warnings from three hover-in/hover-out cycles;
- ``swap``: warnings per rerun that changes the chart data;
- ``fragment``: warnings from a ``run_every=1`` fragment over ~5 s;
- ``dataframe_stats``: warnings when the column statistics histogram opens;
- ``e2e:<app>``: warnings while an existing e2e app page loads.

Expected after the fix: 0 everywhere except the intentionally empty charts
(``empty_*`` cases, ``swap B->empty``, and the empty charts in the e2e apps).
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

from playwright.sync_api import ConsoleMessage, Page, sync_playwright

# Reuse the e2e helper that clicks a dataframe column header menu icon.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from typing import TYPE_CHECKING

from e2e_playwright.shared.dataframe_utils import open_column_menu

if TYPE_CHECKING:
    from collections.abc import Callable

STATIC_CASES = [
    "altair_bar",
    "altair_line",
    "altair_interactive",
    "altair_selection",
    "altair_interval_selection",
    "vega_lite",
    "vega_lite_inline",
    "line_chart",
    "bar_chart",
    "area_chart",
    "scatter_chart",
    "metric_line",
    "metric_bar",
    "metric_area",
    "empty_bar_chart",
    "empty_line_chart_cols",
    "empty_altair",
]
HOVER_CASES = {
    "line_chart": "[data-testid='stVegaLiteChart']",
    "altair_interactive": "[data-testid='stVegaLiteChart']",
    "metric_line": "[data-testid='stMetricChart']",
    "metric_bar": "[data-testid='stMetricChart']",
    "metric_area": "[data-testid='stMetricChart']",
}
E2E_APPS = [
    "st_vega_charts_width",
    "st_vega_lite_chart",
    "st_altair_chart",
    "st_line_chart",
    "st_metric",
]
MARKER = "Infinite extent"


class Recorder:
    """Collects "Infinite extent" console warnings from a page."""

    def __init__(self, page: Page) -> None:
        self.fields: list[str] = []
        self._page = page
        self._handler: Callable[[ConsoleMessage], None] = self._on_console
        page.on("console", self._handler)

    def _on_console(self, msg: ConsoleMessage) -> None:
        if MARKER in msg.text:
            field = msg.text.split("for field", 1)[-1].split(":", 1)[0].strip()
            self.fields.append(field)

    def mark(self) -> int:
        return len(self.fields)

    def since(self, start: int) -> str:
        fields = self.fields[start:]
        return f"infinite_extent={len(fields):3d}  fields={sorted(Counter(fields).items())}"

    def close(self) -> None:
        self._page.remove_listener("console", self._handler)


TOTAL: Counter[str] = Counter()


def report(label: str, rec: Recorder, start: int) -> None:
    TOTAL["warnings"] += len(rec.fields) - start
    print(f"{label:34s} {rec.since(start)}", flush=True)


def wait_for_app(page: Page) -> None:
    page.wait_for_selector(
        "[data-testid='stApp'][data-test-script-state='notRunning']", timeout=60000
    )
    # Vega renders asynchronously after the script run finishes.
    page.wait_for_timeout(1500)


def load(page: Page, base_url: str, case: str) -> Recorder:
    rec = Recorder(page)
    page.goto(f"{base_url}/?case={case}")
    wait_for_app(page)
    return rec


def run_static(page: Page, base_url: str, case: str) -> None:
    rec = load(page, base_url, case)
    report(case, rec, 0)
    if case in HOVER_CASES:
        box = page.locator(HOVER_CASES[case]).first.bounding_box()
        assert box is not None
        start = rec.mark()
        for _ in range(3):
            for frac in (0.2, 0.5, 0.8):
                page.mouse.move(
                    box["x"] + box["width"] * frac, box["y"] + box["height"] / 2
                )
                page.wait_for_timeout(100)
            page.mouse.move(5, 5)
            page.wait_for_timeout(300)
        report(f"  {case} hover in/out x3", rec, start)
    rec.close()


def run_dataframe_stats(page: Page, base_url: str) -> None:
    rec = load(page, base_url, "dataframe_stats")
    start = rec.mark()
    open_column_menu(page.get_by_test_id("stDataFrame").first, 1, "small")
    page.get_by_test_id("stDataFrameColumnMenu").get_by_text("Statistics").hover()
    page.get_by_test_id("stDataFrameStatisticsChart").locator("svg").first.wait_for()
    page.wait_for_timeout(1000)
    report("dataframe_stats (histogram open)", rec, start)
    rec.close()


def run_swap(page: Page, base_url: str) -> None:
    rec = load(page, base_url, "swap")
    report("swap initial (altair+line+metric)", rec, 0)
    for label in ["A->B same shape", "B->empty", "empty->data", "data->data"]:
        start = rec.mark()
        page.get_by_role("button", name="Next step").click()
        page.wait_for_timeout(300)
        wait_for_app(page)
        report(f"  swap {label}", rec, start)
    rec.close()


def run_fragment(page: Page, base_url: str) -> None:
    rec = load(page, base_url, "fragment")
    report("fragment initial (metric+line+altair)", rec, 0)
    start = rec.mark()
    page.wait_for_timeout(5000)
    ticks = page.locator("text=/tick=\\d+/").first.inner_text()
    report(f"  fragment next ~5s ({ticks})", rec, start)
    rec.close()


def run_e2e_app(page: Page, base_url: str, app: str) -> None:
    rec = load(page, base_url, f"e2e:{app}")
    page.wait_for_timeout(2000)
    report(f"e2e:{app}", rec, 0)
    rec.close()


def main() -> None:
    base_url = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:3001"
    only = {a.split("=", 1)[1] for a in sys.argv if a.startswith("--only=")}

    def wanted(name: str) -> bool:
        return not only or name in only

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 1600})
        for case in STATIC_CASES:
            if wanted(case):
                run_static(page, base_url, case)
        if wanted("dataframe_stats"):
            run_dataframe_stats(page, base_url)
        if wanted("swap"):
            run_swap(page, base_url)
        if wanted("fragment"):
            run_fragment(page, base_url)
        for app in E2E_APPS:
            if wanted(f"e2e:{app}"):
                run_e2e_app(page, base_url, app)
        browser.close()
    print(f"TOTAL infinite_extent warnings: {TOTAL['warnings']}")


if __name__ == "__main__":
    main()
