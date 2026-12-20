# PR #18473: KeyError from importlib during hot reload

Artifacts for [PR #18473](https://github.com/streamlit/streamlit/pull/18473), which fixes [#6404](https://github.com/streamlit/streamlit/issues/6404). When a script run started, it removed changed modules from `sys.modules` even while another thread was still importing them, and importlib then raised `KeyError: '<module>'`. With the fix, the flush waits for those in-flight imports first.

The plan was written before the implementation. The PR diff is the source of truth for the final code.

## Files

| Path | What it is |
| --- | --- |
| [implementation-plan.md](implementation-plan.md) | Research and plan: repro results, root cause (two overlap paths), fix options compared with the earlier PR #16913, test strategy, and risks. |
| `repro/app/` | Repro app. `streamlit_app.py` imports `slowlib` and `slowpkg.sub.leaf`, which take 0.15–0.35 s to import, and logs one line per run (`ok`/`error`, plus `stale=` for runs already replaced by a fastRerun). `?mode=light` is a page that imports nothing. |
| `repro/measure.py` | Headless end-to-end harness. It copies the app to `/tmp/bug-6404-app`, starts `streamlit run`, opens websocket sessions, rewrites `slowlib/__init__.py` 40 times, and reports the exception elements sent to the browser, the app's run log, and `KeyError` tracebacks in the server console. |
| `repro/run_server.py` | Server launcher used by `measure.py`. It can swap in a prototype flush (`lite`, `full`, `production`). `develop` runs the checkout as is. |
| `repro/prototype_fix.py` | Prototype eviction strategies (`lite`, `full`, `production`) used for A/B runs in the plan. Imported by `run_server.py` and `thread_race_repro.py`. |
| `repro/thread_race_repro.py` | Deterministic thread-level repro with no server. An importer thread is held inside a module body while another thread evicts it. `develop` is a stdlib copy of the pre-fix pop that works on any checkout, and `streamlit` uses the real `flush_pending_evictions` from the current checkout. |
| `results/results.txt` | Before: `single`, `multi`, and `cross` on develop, two rounds each, interleaved with runs of the earlier `full` prototype (`variant=full`). |
| `results/results-cross-develop.txt` | Before: four more `cross` rounds on develop (three with watchdog, one with the poll watcher), with the per-module `KeyError` breakdown. |
| `results/after-*.txt` | After: the same scenarios on the PR branch (`single`, `multi`, five `cross` rounds with watchdog, one `cross` round with the poll watcher). |

## Run the repro

Clone the wiki into the gitignored `agent-wiki/` folder of a Streamlit checkout, then run from the repo root. Check out `develop` for the before numbers and the PR branch for the after numbers. The `develop` argument means "no patch".

```bash
git clone https://github.com/streamlit/streamlit.wiki.git agent-wiki

# End to end against a real server (about 25 s per run)
uv run python agent-wiki/pull-requests/18473/repro/measure.py single develop
uv run python agent-wiki/pull-requests/18473/repro/measure.py multi develop
uv run python agent-wiki/pull-requests/18473/repro/measure.py cross develop
uv run python agent-wiki/pull-requests/18473/repro/measure.py cross develop 40 8641 poll

# Thread level, no server: the real flush from this checkout, then the pre-fix pop
uv run python agent-wiki/pull-requests/18473/repro/thread_race_repro.py streamlit 10
uv run python agent-wiki/pull-requests/18473/repro/thread_race_repro.py develop 10
```

Notes:

- The watched app must be outside hidden folders. The default `server.folderWatchBlacklist` contains `**/.*`, so nothing under a path such as `.claude/worktrees/...` is watched and the bug can't trigger. `measure.py` copies the app to `/tmp/bug-6404-app` for this reason. To try it by hand, copy `repro/app/` there too and run `uv run streamlit run /tmp/bug-6404-app/streamlit_app.py --server.runOnSave true`, then save `slowlib/__init__.py` several times a second.
- `measure.py` writes logs to `/tmp/bug-6404-run.log` and `/tmp/bug-6404-server*.log`, and uses port 8641 by default (fourth argument).
- The race depends on timing: the next save's flush has to land while the previous save's re-import is still running. Counts vary between rounds, and saves 0.4 s or more apart rarely trigger it.
- Measured on Python 3.13 (macOS). The plan lists the thread-level checks on 3.11–3.15 and free-threaded 3.14t.

## Before and after

40 edits per end-to-end run.

| Scenario | Setup | Before (develop) | After (this PR) |
| --- | --- | --- | --- |
| `single` (the issue's stress test) | 1 idle tab, `runOnSave=true`, edits 0.05–0.4 s apart | 37/41 and 34/41 runs fail with `KeyError`, console only (the failing runs were already replaced by a fastRerun) | 0/36 |
| `multi` | 3 idle tabs, `runOnSave=true` | 36/123 and 27/123 runs, console only | 0/108 |
| `cross` | Tab A reruns repeatedly and imports the helpers; tab B reruns repeatedly on a page that imports nothing; `runOnSave=false`; edits 0.1–0.5 s apart | 19–27 `KeyError`s shown in the browser per round (23, 21, 27, 26, 26 with watchdog; 19 with the poll watcher) | 0 in 5 watchdog rounds and 1 poll round |
| `thread_race_repro.py`, 10 trials | Importer held inside the evicted module (`own`) or inside a submodule of the evicted package (`fresh_parent`) | `KeyError: 'b6404_slow'` and `KeyError: 'b6404_pkg.sub'` in 10/10 | ok in 10/10 |

After the fix, every session's last run shows the latest value (`v40`), so saving still reloads the module.
