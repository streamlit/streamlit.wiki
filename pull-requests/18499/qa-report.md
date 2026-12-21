# QA Report: `UploadedFile.path` (GitHub #904)

## Summary
- **Date:** 2026-12-21
- **Branch:** feature/uploaded-file-path (uncommitted working tree; no library code touched)
- **Total scenarios:** 36 (31 pass/fail checks + 5 observation-only "INFO" checks)
- **Passed:** 31
- **Failed:** 0
- **Blocked:** 0 (Windows-only behavior was out of reach, see Notes)
- **INFO (behavior noted, nothing to pass or fail):** E11, E12, E13, E17, RELOAD

## Overall status
PASS. Everything documented works in a real browser: all producers, cleanup on remove and
replace, cleanup at session end and on SIGTERM/SIGINT, sanitizing, threads and fragments.
No regressions or crashes. Five low or medium observations are below. They concern how
long copies live, `hasattr` probing, and caching patterns. None blocks merging.

## Setup
- The harness starts its own production servers (`.venv/bin/streamlit run ... --global.developmentMode=false`,
  ports 8640+, built `lib/streamlit/static`). Each server has its own `TMPDIR`
  (`work-tmp/qa-uploaded-file-path/tmp/<group>/`), so the `streamlit-uploads-*` root and every
  copy could be watched on disk without noise from other sessions on this machine.
- Headless Chromium with `--use-fake-device-for-media-stream --use-fake-ui-for-media-stream`
  (camera and mic both worked).
- One QA app with sections chosen by `?s=<name>`: `test_app.py`. Harness: `qa_test.py` and
  `qa_lib.py`. Raw results: `results.json`; print them with `show.py`.
- Server logs: `server-*.log`. The only tracebacks in them are the two that were provoked on
  purpose (the `noctxui` re-raise and the `LATE|err` line).
- Unit tests for the feature still pass (`-k "path or memory or uploaded"`: 58 passed). The
  implementer's AppTest sanity script `work-tmp/uploaded_file_path_sanity.py` prints OK.

## Test results

### Passed tests
| ID | Scenario | Notes / evidence |
|----|----------|------------------|
| F1 | Single upload, read `.path` | `$TMP/streamlit-uploads-5iuzgxhi/tmp3os4_qa8/report.final.CSV`, absolute, bytes equal |
| F2 | Rerun stability (3x Rerun button + `R` key) | Same path, same inode and mtime_ns on every run (never rewritten); later reads take 0.0 ms |
| F3 | Remove file with chip X | Copy and its private dir gone right after the DELETE; root stays |
| F4 | Replace file in single uploader | Old copy dir deleted; new file gets a new dir with the right bytes |
| I1 | Re-upload the same name after removal | New dir, correct bytes |
| F5 | `accept_multiple_files=True`, two `dup.txt` with different bytes + one json | 3 distinct dirs, bytes correct; removing chip 0 deletes only that copy |
| F6 | `accept_multiple_files="directory"` with `a/data.csv`, `b/data.csv`, `a/sub/x.txt`, `root.txt` | Basenames `data.csv`/`data.csv`/`x.txt`/`root.txt`, 4 distinct dirs, contents `a-data`/`b-data` kept apart (`screenshots/f6_dir.png`) |
| F7 | `st.chat_input(accept_file="multiple")` | `.path` works in the submit run even though the record is popped; copies still exist on later reruns; a second submission makes new copies |
| F8 | `st.chat_input(accept_audio=True)` | `audio-<ts>.wav` copy, bytes equal; a second read in the same run returns the same path |
| F9 | `st.chat_input(accept_file="directory")` with `x/same.txt`, `y/same.txt` | Both `same.txt`, distinct dirs |
| F10 | `st.camera_input` (fake camera) | `.jpg` copy ok; "Clear photo" deletes the copy |
| F11 | `st.audio_input` (fake mic) | `.wav` copy ok; "Clear recording" deletes the copy (DELETE seen in network log) |
| F12 | Same file id re-PUT with new bytes (replayed the upload URL with the XSRF header) | 204; old copy deleted at once; next `.path` holds `b'REPLACED!'` |
| F13 | Session end (TTL=2s server) | All copies of the closed session (file_uploader + chat) deleted; another live session's copy untouched. **Timing:** see Observation 1 |
| F14 | Signals | SIGTERM exit 0 and SIGINT exit 0 remove the `streamlit-uploads-*` root while a session still holds a copy. SIGKILL leaves the root (expected, documented) |
| F15 | Path-only consumers | `sqlite3.connect(path)` reads rows, and its writes persist in the copy across reruns (no `-journal` left over). `pd.read_csv(path)` gives (2, 3). `PIL.Image.open(path)` gives (7, 5) PNG |
| F16 | `st.cache_data` keyed on `.path` | `misses=1` across 3 runs (path stable, so the cache hits) |
| E1 | Nothing written unless `.path` is read | `st.write(f)`, `st.help(f)`, `repr`, `str`, `==`/`hash`, `pickle.dumps`, `copy.deepcopy`, `vars`, `dir`, `st.cache_data(f)` hashing, storing in session_state, rerun: `$TMPDIR` stayed empty. `st.help` lists `path` as a "property" with its docstring and does not call it (`screenshots/e1_noread.png`) |
| E2 | 20 unsafe or odd names | All sanitized, each in a private dir directly under the root, <=128 bytes. Mapping below |
| E3 | Zero-byte file | Empty copy exists |
| E4 | 60 MB upload | First `.path` read 13.9 ms, later 0.0 ms, same inode |
| E5 | `.path` in a plain thread | `StreamlitAPIException`, `error_id=uploaded-file-path-no-script-context`, message is clear |
| E6 | 8 threads with `add_script_run_ctx` hit first access at once (Barrier) | 1 distinct path, same as the script thread's; one `threaded.bin` on disk; no empty leftover dirs. Passing the string to a plain thread works |
| E7 | `st.fragment` + 2 `parallel=True` fragments (ThreadPoolExecutor workers) | Same path in top level, fragment, fragment reruns and both parallel workers; one copy on disk |
| E8 | UploadedFile held in session_state, then removed from the widget | The widget copy is deleted. Reading `.path` on the held object afterwards makes a new copy at a new path, with correct bytes, that lives until session end. Sensible, see Observation 4 |
| E9 | Mutation | `f.write()` after `.path` leaves the copy unchanged (`b'orig'`). Appending to the copy leaves `getvalue()` unchanged. The copy keeps the disk edit across reruns (not rewritten) |
| E10 | Copy deleted externally / whole root `rmtree`'d | Next read writes a new copy (new path); the root is re-created; no exception |
| E14 | Thread with ctx reads `.path` 8 s after its session ended | `uploaded-file-path-session-ended`, and no leftover `late.txt` copy |
| E15 | Two tabs upload the same file | Different paths; removing it in tab 1 keeps tab 2's copy |
| E16 | Permissions | Root `0o700`, copy dir `0o700`, file `0o644` (inside 0700 dirs) |
| V1 | Error UI for the no-context error | Readable message in `stException` (`screenshots/v1_noctx_error.png`) |

E2 name mapping (original name, then copy name):

| Original | Copy |
|---|---|
| `résumé 2024 – 日本語.csv` | unchanged (31 bytes) |
| `my file (1).txt`, `  spaced  .txt`, `.env`, `noext` | unchanged |
| `..` / `COM1` | `upload` |
| `CON.txt` / `lpt9.log` | `upload.txt` / `upload.log` |
| `con.tar.gz` | `upload.gz` (`.tar` is dropped, see Observation 5) |
| `a:b.txt` / `tab\there.txt` | `a_b.txt` / `tab_here.txt` |
| `a?b*c<d>e\|f"g.txt` | `a_b_c_d_e_f%22g.txt` (Chrome itself turns `"` into `%22`) |
| `back\slash\name.txt` | `name.txt` |
| `trailing dot.` | `trailing dot` |
| `x`*300 + `.csv` | 124 x + `.csv` = 128 bytes |
| 40 emoji + `.png` | 31 emoji + `.png` = 128 bytes (no split code point) |
| 100 `é` + `.csv` | 62 `é` + `.csv` = 128 bytes |
| 70 `Ω` (no extension) | 64 `Ω` = 128 bytes |
| `file.verylongextension12345` | unchanged (suffix >16 chars counts as part of the stem) |

### Failed tests
None.

### Blocked tests
None. Windows-specific behavior (reserved names actually reserved, path length, deleting a
file a library still holds open) could not be run on macOS. The sanitized names look right
for Windows.

## Issues found
No functional bugs. Observations, in order of how much they matter:

### Observation 1: Copies of a closed tab stay on disk until something else reaps the session (Medium, follows existing session retention)
- **Test ID:** F13, RELOAD
- **Description:** "Session end" for a closed or reloaded tab is lazy. The disconnected
  session sits in a `TTLCache` that only removes expired entries on a later write, which
  happens when another session disconnects. After that, `AppSession.__del__` → `shutdown()`
  → `remove_session_files` deletes the copies. Nothing reaps on a timer.
- **Observed (TTL=2 s):** copies existed right after close, still existed 6 s after close
  (well past TTL) and after another live session reran, and were deleted only after a third
  tab connected and disconnected (7.1 s after close). A page reload starts a new session
  (`sid` changes), so the old session's copy stays until it is reaped the same way.
- **Impact:** with the default `server.disconnectedSessionTTL=120`, a quiet server keeps
  every closed tab's copies in temp until the next disconnect at least 120 s later, or until
  the process exits. The in-memory records already behave this way, but copies now also use
  temp disk, which can be tmpfs, RAM-backed, in containers.
- **Expected vs actual:** the docstring says the copy is deleted "when the session ends".
  That holds, but users will likely read it as "when the tab closes".
- **Suggestion:** document it ("removed some time after the session disconnects"), or reap
  expired sessions periodically. That second option is broader than this PR.

### Observation 2: `hasattr(f, "path")` / `getattr(f, "path", None)` off the script thread now raise (Low to Medium, already in the plan as an accepted risk)
- **Test ID:** E13, plus `probe_libs.py` (run with `uv run --with fsspec`)
- **Steps:** pass an `UploadedFile` to a plain worker thread that probes
  `hasattr(obj, "path")`, for example `fsspec.utils.stringify_path(f)`.
- **Expected (before this branch):** `False`, and the library falls back to file-like handling.
- **Actual:** `StreamlitAPIException: UploadedFile.path can only be read while the script runs...`
  is raised from `hasattr` and from `getattr(..., None)`, because neither catches it (only
  `AttributeError`). On the script thread, the same probes quietly write a copy, and
  `inspect.getmembers(f)` writes one too (E13: `probe2.txt` copy created).
- **Verified:** fsspec `stringify_path`: plain thread raises; ctx thread returns the copy
  path. `pd.read_csv(f)` is not affected on either thread. polars and duckdb were not
  checked, because the free-threaded 3.14t venv has no wheels for them.
- **Suggestion (optional):** raise the no-context error as a class that subclasses both
  `StreamlitAPIException` and `AttributeError`. Probes would then see "no attribute" off the
  thread, and the error would read the same when accessed directly. Otherwise, mention the
  probe behavior in the PR body, as the plan already says.

### Observation 3: A `st.cache_data` function that returns `.path` shares one session's path with others (Low, documentation)
- **Test ID:** E17
- **Steps:** `@st.cache_data def cached_path(file): return file.path`. Upload the same
  name and bytes in tabs A and B, then remove the file in A and rerun B.
- **Actual:** UploadedFile hashing uses name, position and bytes, so B gets A's path
  (`own=False`). After A removes the file, B's cached path no longer exists (`exists=False`).
  `st.cache_resource` holding `sqlite3.connect(f.path)` would share the same way.
- **Expected:** this is the documented "don't share between sessions" case, but caching
  shares the path without the user seeing it.
- **Suggestion:** add one sentence to the `path` docstring, such as "Don't return `path`
  from cached functions; cache what you load from it." Separately, caching keyed on the
  path (F16) only hits within a session, because each session's path differs.

### Observation 4: Copies that no widget owns live until session end (Low, as designed)
- **Test IDs:** E8, E11, F7
- `st.form(clear_on_submit=True)`: the chip clears, but the frontend sends no DELETE, so
  the record and the copy remain until session end. That is pre-existing for the record
  (`onFormCleared` never deletes); the copy is new.
- Reading `.path` on a session_state-held file after removing it from the widget writes a
  new copy that only session end removes.
- Each `chat_input` submission's copies also stay until session end, so a long chat session
  with attachments keeps adding to temp disk.
- All of this matches the docstring. Observation 1 makes the effective lifetime longer.

### Observation 5: Reserved-name fallback drops inner extensions (Low, cosmetic)
- **Test ID:** E2. `con.tar.gz` → `upload.gz` (`upload.tar.gz` would keep the format
  hint). Only reserved Windows stems are affected. Probably not worth more code.

## Recommendations
1. Document how long copies live after a tab closes (Observation 1), or file a follow-up for
   periodic reaping of expired disconnected sessions.
2. Decide whether off-thread probing should look like a missing attribute (an
   `AttributeError` subclass); otherwise keep it as a PR-body risk (Observation 2).
3. Add a short caching caveat to the `path` docstring (Observation 3).
4. Optional: the e2e test could also check that the copy is gone after the chip is deleted.
   Here it was deterministic: the copy was gone within one DELETE round trip in every run
   (F3, F4, F5, F10, F11). Polling the server-side path from the test would need an app hook.

## Notes
- No library code was modified and nothing was committed. All servers the harness started
  were stopped (no listeners on 8640-8679). The QA temp dirs, including the 60 MB file and
  the SIGKILL leftover root, were deleted afterwards.
- Not covered in the browser: the `uploaded-file-path-unsupported` path for custom managers
  (unit-tested only), telemetry for `uploaded_file.path` (unit-tested; `gather_metrics` on
  the property did not break `st.help` introspection), Windows, tmpfs or full-disk errors,
  and a DELETE racing a long-running read in the same run (the plan acknowledges this).
- The `Clear recording` toolbar button in `st.audio_input` sits under the widget label for
  Playwright pointer clicks ("stWidgetLabel intercepts pointer events"). The harness used
  focus + Enter instead. This is a test-automation quirk, not related to this feature.
