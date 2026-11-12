# runOnSave module-eviction race: headless repro

This repro measures how often reruns from #17985 crash or split module identity. It opens N websocket sessions against a real `streamlit run` server with `server.runOnSave=true`, then rewrites `helpers/values.py` 20 times, 1.2 s apart. Every session's watcher reports each edit, so every session reruns. The app logs one line per run.

- `error KeyError: 'helpers.values'` (or `'helpers'`): another session evicted the module while this run was importing it.
- `same_obj=False`: the module was evicted between the two imports in one run.

## Results

| Watcher | Sessions | Before #17985 (crashed + split runs) | After |
| --- | --- | --- | --- |
| watchdog | 5 | 18 + 0 of 105 | 0 + 0 of 105 (two runs) |
| watchdog | 8 | not measured | 0 + 0 of 128 |
| poll | 5 | 7 + 3 of 105 | 0 + 0 of 105 |

## Setup

The app must sit outside any hidden folder. The default `server.folderWatchBlacklist` contains `**/.*`, so an app under `.claude/worktrees/...` never has its helper modules watched. The script uses `/tmp/st-race`:

```
/tmp/st-race/app/streamlit_app.py
/tmp/st-race/app/helpers/__init__.py   # empty
/tmp/st-race/app/helpers/values.py     # rewritten by the script
```

Run it from the repo root (it needs the generated Python protos):

```bash
uv run python measure.py [port=8611] [sessions=3] [edits=20] [watcher=auto|poll|watchdog]
```

The output is `runs=… errors=… split=…`, the distinct error lines, and the last line of each session, which should show the final value. The server log is written to `/tmp/st-race/server.log`.

## `app/streamlit_app.py`

```python
import os
import time

import streamlit as st

LOG = os.environ["RACE_LOG"]
try:
    from helpers import values

    time.sleep(0.05)
    import helpers.values as values2

    status = f"ok value={values.VALUE} same_obj={values is values2}"
except Exception as ex:
    status = f"error {type(ex).__name__}: {ex}"
with open(LOG, "a") as f:
    f.write(status + "\n")
st.write(status)
```

## `measure.py`

```python
"""Open N websocket sessions with runOnSave and edit helpers/values.py repeatedly."""

import asyncio
import os
import pathlib
import subprocess
import sys

import websockets

from streamlit.proto.BackMsg_pb2 import BackMsg

HERE = pathlib.Path("/tmp/st-race")
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8611
SESSIONS = int(sys.argv[2]) if len(sys.argv) > 2 else 3
EDITS = int(sys.argv[3]) if len(sys.argv) > 3 else 20
LOG = HERE / "race.log"
VALUES = HERE / "app/helpers/values.py"


def values_source(i: int) -> str:
    return f'import time\n\ntime.sleep(0.02)\nVALUE = "v{i}"\n'


async def session() -> None:
    async with websockets.connect(
        f"ws://localhost:{PORT}/_stcore/stream",
        subprotocols=["streamlit"],
        max_size=None,
    ) as ws:
        msg = BackMsg()
        msg.rerun_script.query_string = ""
        await ws.send(msg.SerializeToString())
        try:
            while True:
                await ws.recv()
        except Exception:
            pass


async def main() -> None:
    LOG.write_text("")
    VALUES.write_text(values_source(0))
    env = {**os.environ, "RACE_LOG": str(LOG), "PYTHONDONTWRITEBYTECODE": "1"}
    server = subprocess.Popen(
        [
            sys.executable, "-m", "streamlit", "run", str(HERE / "app/streamlit_app.py"),
            "--server.port", str(PORT),
            "--server.headless", "true",
            "--server.runOnSave", "true",
            "--server.enableXsrfProtection", "false",
            "--server.enableCORS", "false",
            "--browser.gatherUsageStats", "false",
            "--global.developmentMode", "false",
            "--server.fileWatcherType", sys.argv[4] if len(sys.argv) > 4 else "auto",
        ],
        env=env,
        stdout=open(HERE / "server.log", "w"),
        stderr=subprocess.STDOUT,
    )
    try:
        await asyncio.sleep(4)
        tasks = [asyncio.create_task(session()) for _ in range(SESSIONS)]
        await asyncio.sleep(3)
        for i in range(1, EDITS + 1):
            VALUES.write_text(values_source(i))
            await asyncio.sleep(1.2)
        await asyncio.sleep(2)
        for t in tasks:
            t.cancel()
    finally:
        server.terminate()
        server.wait()
    lines = LOG.read_text().splitlines()
    errors = [l for l in lines if l.startswith("error")]
    split = [l for l in lines if "same_obj=False" in l]
    print(f"runs={len(lines)} errors={len(errors)} split={len(split)}")
    for e in sorted(set(errors)):
        print("  ", e)
    print("last:", lines[-SESSIONS:])


asyncio.run(main())
```
