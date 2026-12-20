"""Headless end-to-end repro for gh-6404 against a real ``streamlit run`` server.

Copies ``app/`` to /tmp/bug-6404-app (outside hidden folders, so the watcher
watches the helper modules), starts the server, opens websocket sessions, and
rewrites ``slowlib/__init__.py`` repeatedly while the sessions run.

Scenarios:
- single: 1 idle session, server.runOnSave=true, edits every 0.05-0.4 s
  (the original stress test from the issue).
- multi: 3 idle sessions, server.runOnSave=true, same edit timing.
- cross: 2 sessions that keep rerunning (a user interacting: send a rerun,
  wait for it to finish, repeat), server.runOnSave=false, an edit every
  0.1-0.5 s. Session 0 imports the helpers; session 1 opens ``?mode=light``,
  a page that imports nothing. A session's run start evicts the modules the
  other session may be importing at that moment.

Reports per scenario:
- ui_errors: exception elements the browser received (only the current
  runner's messages reach the browser).
- app log lines: ok / error (stale=False means the current runner failed,
  stale=True means a fastRerun-replaced runner failed; its UI is dropped but
  the traceback still goes to the console).
- console KeyError tracebacks in the server log.

Usage (from the repo root, with this folder at <repro>):
    uv run python <repro>/measure.py <scenario> [variant=develop]
        [edits=40] [port=8641] [watcher=auto]
variant: develop runs the checkout as is (no patch). lite | full | production
swap in a prototype flush from prototype_fix.py.
"""

from __future__ import annotations

import asyncio
import os
import random
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import websockets

from streamlit.proto.BackMsg_pb2 import BackMsg
from streamlit.proto.ForwardMsg_pb2 import ForwardMsg

HERE = Path(__file__).resolve().parent
APP_SRC = HERE / "app"
APP = Path("/tmp/bug-6404-app")
LOG = Path("/tmp/bug-6404-run.log")
SERVER_LOG = Path("/tmp/bug-6404-server.log")
SLOWLIB = APP / "slowlib" / "__init__.py"

SCENARIOS = {
    # session query strings, interacting, runOnSave, edit gap range (s)
    "single": ([""], False, True, (0.05, 0.4)),
    "multi": (["", "", ""], False, True, (0.05, 0.4)),
    "cross": (["", "mode=light"], True, False, (0.1, 0.5)),
}


def slowlib_source(i: int) -> str:
    # The length changes with i, so a same-second rewrite still busts caches.
    return f'import time\n\ntime.sleep(0.2)\nVALUE = "v{i}"\n' + "#" * (i % 7) + "\n"


class Session:
    def __init__(self, idx: int, port: int, interacting: bool, query: str) -> None:
        self.idx = idx
        self.query = query
        self.port = port
        self.interacting = interacting
        self.ui_errors: Counter[str] = Counter()
        self.finished = 0
        self.stop = False

    async def run(self) -> None:
        async with websockets.connect(
            f"ws://localhost:{self.port}/_stcore/stream",
            subprotocols=["streamlit"],
            max_size=None,
        ) as ws:
            finished_event = asyncio.Event()
            reader = asyncio.create_task(self._read(ws, finished_event))
            await self._rerun(ws)
            try:
                while not self.stop:
                    if self.interacting:
                        try:
                            await asyncio.wait_for(finished_event.wait(), 10)
                        except TimeoutError:
                            pass
                        finished_event.clear()
                        await asyncio.sleep(random.uniform(0.0, 0.05))
                        await self._rerun(ws)
                    else:
                        await asyncio.sleep(0.1)
            finally:
                reader.cancel()

    async def _rerun(self, ws) -> None:
        msg = BackMsg()
        msg.rerun_script.query_string = self.query
        await ws.send(msg.SerializeToString())

    async def _read(self, ws, finished_event: asyncio.Event) -> None:
        try:
            while True:
                data = await ws.recv()
                fm = ForwardMsg.FromString(data)
                kind = fm.WhichOneof("type")
                if kind == "script_finished":
                    self.finished += 1
                    finished_event.set()
                elif (
                    kind == "delta"
                    and fm.delta.WhichOneof("type") == "new_element"
                    and fm.delta.new_element.WhichOneof("type") == "exception"
                ):
                    exc = fm.delta.new_element.exception
                    self.ui_errors[f"{exc.type}: {exc.message}"] += 1
        except Exception:
            pass


async def main() -> None:
    scenario = sys.argv[1]
    variant = sys.argv[2] if len(sys.argv) > 2 else "develop"
    edits = int(sys.argv[3]) if len(sys.argv) > 3 else 40
    port = int(sys.argv[4]) if len(sys.argv) > 4 else 8641
    watcher = sys.argv[5] if len(sys.argv) > 5 else "auto"
    queries, interacting, run_on_save, gap = SCENARIOS[scenario]
    n_sessions = len(queries)

    shutil.rmtree(APP, ignore_errors=True)
    shutil.copytree(APP_SRC, APP, ignore=shutil.ignore_patterns("__pycache__"))
    SLOWLIB.write_text(slowlib_source(0))
    LOG.write_text("")
    env = {
        **os.environ,
        "BUG6404_LOG": str(LOG),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    server = subprocess.Popen(
        [
            sys.executable,
            str(HERE / "run_server.py"),
            variant,
            "run",
            str(APP / "streamlit_app.py"),
            "--server.port",
            str(port),
            "--server.headless",
            "true",
            "--server.runOnSave",
            str(run_on_save).lower(),
            "--server.enableXsrfProtection",
            "false",
            "--server.enableCORS",
            "false",
            "--browser.gatherUsageStats",
            "false",
            "--global.developmentMode",
            "false",
            "--logger.enableRich",
            "false",
            "--server.fileWatcherType",
            watcher,
        ],
        env=env,
        stdout=SERVER_LOG.open("w"),
        stderr=subprocess.STDOUT,
    )
    sessions = [Session(i, port, interacting, q) for i, q in enumerate(queries)]
    try:
        await asyncio.sleep(4)
        tasks = [asyncio.create_task(s.run()) for s in sessions]
        await asyncio.sleep(3)
        start = time.monotonic()
        for i in range(1, edits + 1):
            SLOWLIB.write_text(slowlib_source(i))
            await asyncio.sleep(random.uniform(*gap))
        await asyncio.sleep(3)
        duration = time.monotonic() - start
        for s in sessions:
            s.stop = True
        await asyncio.sleep(0.5)
        for t in tasks:
            t.cancel()
    finally:
        server.terminate()
        server.wait()

    lines = LOG.read_text().splitlines()
    ok = sum(1 for line in lines if line.startswith("ok"))
    errors = [line for line in lines if line.startswith("error")]
    current_errors = [e for e in errors if "stale=False" in e]
    stale_errors = [e for e in errors if "stale=True" in e]
    server_log = SERVER_LOG.read_text()
    console_keyerrors = len(re.findall(r"^KeyError: ", server_log, re.MULTILINE))
    console_other = Counter(
        m
        for m in re.findall(r"^(\w+(?:Error|Exception)\b.*)$", server_log, re.MULTILINE)
        if not m.startswith("KeyError")
    )
    keep = Path(f"/tmp/bug-6404-server-{scenario}-{variant}-{int(time.time())}.log")
    shutil.copy(SERVER_LOG, keep)
    ui_total = sum(sum(s.ui_errors.values()) for s in sessions)
    finished_total = sum(s.finished for s in sessions)

    print(
        f"scenario={scenario} variant={variant} edits={edits} watcher={watcher} "
        f"sessions={n_sessions} duration={duration:.0f}s"
    )
    print(
        f"  runs logged={len(lines)} ok={ok} errors={len(errors)} "
        f"(current runner={len(current_errors)}, stale runner={len(stale_errors)})"
    )
    print(f"  browser: script_finished={finished_total} exception elements={ui_total}")
    print(f"  console KeyError tracebacks={console_keyerrors}")
    if console_other:
        print(f"  other console errors: {dict(console_other)} (log kept at {keep})")
    for e, n in Counter(re.sub(r"session=\w+ ", "", e) for e in errors).items():
        print(f"    {n:4d} x {e}")
    for s in sessions:
        if s.ui_errors:
            print(f"  session {s.idx} UI errors: {dict(s.ui_errors)}")
    last_values = [line for line in lines if line.startswith("ok")][-n_sessions:]
    print("  last ok lines:", [re.sub(r"session=\w+ ", "", v) for v in last_values])
    if "[prototype_fix]" in server_log:
        print("  ", server_log.splitlines()[0])


asyncio.run(main())
