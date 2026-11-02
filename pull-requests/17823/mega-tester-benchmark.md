# Mega tester app: impact of removing the per-instance `__module__` rewrite (#17801)

Machine: Apple M4 Pro, macOS. GIL build: CPython 3.13.13 (repo `.venv`). Free-threaded build:
CPython 3.14.8t with `PYTHON_GIL=0` (`ft-venv`, `uv pip install -e lib`). Both builds run the
main checkout's `lib`.

"Patched" is today's `DeltaGenerator.__init__` with only the rewrite loop removed, swapped in at
process start (`serve.py`, `bench_mega.py`). Baseline and patched alternate in fresh processes.

The free-threaded venv lacks some optional packages, so the app creates 239 `DeltaGenerator`s per
run there versus 243 on the GIL build. Compare variants within a build, not across builds.

## Real server (`run_server_rounds.py`)

`streamlit run e2e_playwright/mega_tester_app.py` with N concurrent WebSocket sessions
(`load_client.py`). Each session repeatedly sends a rerun and waits for `script_finished`.
Latency is per rerun, measured by the client. GIL build: 4 rounds. Free-threaded build: 2 rounds.

| Build | Sessions | Baseline p50 | Patched p50 | Baseline reruns/s | Patched reruns/s |
|---|---|---|---|---|---|
| GIL | 1 | 191 ms | 188 ms | 5.26 | 5.38 |
| GIL | 4 | 729 ms | 722 ms | 5.43 | 5.50 |
| GIL | 8 | 1,499 ms | 1,460 ms | 5.26 | 5.36 |
| Free-threaded | 1 | 254 ms | 110 ms | 3.93 | 9.09 |
| Free-threaded | 4 | 23,054 ms | 256 ms | 0.17 | 15.81 |
| Free-threaded | 8 | 32,076 ms | 441 ms | 0.24 | 16.46 |

## Script execution only, one session (`run_rounds.py`, AppTest)

Time spent in `exec_func_with_error_handling`, which excludes AppTest's tree parsing. GIL build,
12 rounds × 10 runs: 146.6 ms → 142.6 ms per run (−2.7%).

Concurrent AppTest instances in one process are not usable: each run sets up and tears down
the global Runtime.
