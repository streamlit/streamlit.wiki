"""Deterministic repro: hold server->browser frames so a finish arrives after the next request was sent.

Usage: uv run python work-tmp/bug-17265/deterministic_check.py URL [chromium|firefox|webkit]
"""

import sys

from playwright.sync_api import sync_playwright

from streamlit.proto.ForwardMsg_pb2 import ForwardMsg

held: list[bytes] = []
state = {"hold": False, "finished": 0, "ws": None}


def on_ws(ws) -> None:
    server = ws.connect_to_server()
    state["ws"] = ws

    def from_server(m: bytes) -> None:
        if ForwardMsg.FromString(m).WhichOneof("type") == "script_finished":
            state["finished"] += 1
        held.append(m) if state["hold"] else ws.send(m)

    server.on_message(from_server)


def wait_finished(page, n: int) -> None:
    while state["finished"] < n:
        page.wait_for_timeout(20)


with sync_playwright() as pw:
    page = getattr(pw, sys.argv[2] if len(sys.argv) > 2 else "chromium").launch().new_page()
    page.route_web_socket(lambda u: "_stcore/stream" in u, on_ws)
    page.goto(sys.argv[1])
    page.get_by_text("run 0").wait_for()
    wait_finished(page, 1)
    tick = page.get_by_role("button", name="tick")
    for i in (1,):
        tick.click()
        page.get_by_text(f"run {i}").wait_for()
        wait_finished(page, i + 1)
        page.wait_for_timeout(100)
    state["hold"] = True
    tick.click()  # Run 2: its finish is what would expire the table.
    wait_finished(page, 3)
    tick.click()  # Run 3 advertises the table and shows it again.
    wait_finished(page, 4)
    state["hold"] = False
    for m in held:
        state["ws"].send(m)
    page.wait_for_timeout(1500)
    print("MISS" if page.get_by_text("ForwardMsg MISS").count() else "OK", page.get_by_test_id("stMarkdown").first.inner_text())
