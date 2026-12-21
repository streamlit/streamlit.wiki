# Implementation plan: `UploadedFile.path` (GitHub #904)

File and line references are against `develop` at `89be6bbc0d`.

## Adjustments by the parent session (take precedence over the sections below)

- **Embedded skill:** do NOT add a BAD/GOOD pair to `best-practices.md` (the bundled skill was just slimmed in #18437/#18447). Instead extend the `st.file_uploader` row in `lib/streamlit/.agents/skills/developing-with-streamlit/references/api-reference.md` (around line 73) with one short sentence, e.g. "Each returned file has a `path` attribute for libraries that only accept file paths." Check `lib/streamlit/.agents/skills/AGENTS.md` first.
- **Open questions resolved:** (1) copy holds the object's contents at first `.path` access; (2) clear error without a script-run context; (3) custom managers get `uploaded-file-path-unsupported`; (6) keep `gather_metrics("uploaded_file.path")`.
- **Proportionality:** keep the sanitizer and `get_file_path` compact and readable. Comments explain why, not history. Don't add abstractions beyond what's listed.
- **Known accepted risk (PR body, not code):** `fsspec.utils.stringify_path` probes `hasattr(obj, "path")`, so it now returns the copy's path for an `UploadedFile` (and raises off the script thread). pandas, pyarrow and polars don't probe `path`.

## 1. Requirements

Add a read-only property `UploadedFile.path -> str` to `streamlit.runtime.uploaded_file_manager.UploadedFile`. It returns the absolute path of a copy of the upload on the server's disk, for libraries that only take paths (pyvista, YOLO, haystack, pywin32, PDF tools, `sqlite3`).

- **Lazy:** nothing is written until `.path` is first read.
- **Stable:** every rerun creates a new `UploadedFile`, so the copy is keyed by `(session_id, file_id)` and owned by `MemoryUploadedFileManager`. A second read (same or later rerun) must not rewrite the file.
- **Location:** a private root from `tempfile.mkdtemp(prefix="streamlit-uploads-")` (0o700). The copy keeps the sanitized original base name and extension.
- **Cleanup:** on `remove_file`, on `add_file` with an existing `file_id`, on `remove_session_files` (session end), and the whole root at process exit. A hard kill leaves files for the OS temp cleaner (documented).
- **Producers:** `st.file_uploader`, `st.camera_input`, `st.audio_input`, `st.chat_input` (files and audio). Backend only: no proto or frontend changes.
- **Out of scope:** disk-backed upload storage, client-side paths, server-side file browsing.

## 2. Existing code that shapes the design

- `UploadedFile` (`lib/streamlit/runtime/uploaded_file_manager.py:61-121`): `BytesIO` subclass. `__init__` (L100) sets `file_id`, `name`, `type`, `size`, `_file_urls`. `__eq__`/`__hash__` use `file_id` (L112-118). `__repr__` is `util.repr_` (L120). Docstring Attributes at L79-97; the `name` entry (L81-87) warns against using `name` as a disk path.
- `UploadedFileManager` Protocol (L124+): `get_files`, `remove_session_files`, optional `get_upload_urls`. `add_file`/`remove_file` are not on it.
- `MemoryUploadedFileManager` (`lib/streamlit/runtime/memory_uploaded_file_manager.py`): `file_storage: defaultdict[session_id, dict[file_id, rec]]` + one `threading.Lock`. `get_files` (L50) and `remove_file` (L120) use `.get`; only `add_file` (L94) creates session entries; `remove_session_files` (L81) pops them.
- Producers: `file_uploader._get_upload_files` (`elements/widgets/file_uploader.py:75-105`) builds a new `UploadedFile` at L101; `camera_input.py:90` and `audio_input.py:85` reuse it. `chat._pop_upload_files` (`chat.py:271-310`) and `_pop_audio_file` (L313-381) build the object (L297, L353) and immediately `remove_file` (L305, L376), guarded by `isinstance(ctx.uploaded_file_mgr, MemoryUploadedFileManager)` — so chat records leave the manager before user code runs, and that guard is the precedent for Memory-only behavior.
- Session end: `AppSession.shutdown` (`runtime/app_session.py:518`) calls `remove_session_files` (L528) before `request_script_stop()`, so a script may still run briefly after files are removed. `AppSession.__del__` (L306) also calls `shutdown()`. Runtime stop closes every session (`runtime.py:877`).
- Managers are created in `Server.__init__` (`web/server/server.py:62`) and `App._create_runtime` (`web/server/starlette/starlette_app.py:933`).
- Upload route (`web/server/starlette/starlette_routes.py:865-1030`): `file_id` comes from the URL path and is not validated. **Never use `file_id` or `session_id` as a path segment.**
- AppTest: `LocalScriptRunner` creates a new `MemoryUploadedFileManager("/mock/upload")` each run (`testing/v1/local_script_runner.py:93`), `session_id="test session id"`. `AppTest._run` sets `Runtime._instance = MagicMock(spec=Runtime)`, so only `ctx.uploaded_file_mgr` is real.
- Must not trigger the property: `util.repr_` (iterates `__dict__`), `hashing.py:650-657` (name, tell, getvalue), BytesIO pickling (`(getvalue(), tell(), __dict__)`), `st.help`/`st.write` (show property docstrings without calling), agent JSON encoding (falls back to repr).
- Patterns: property metrics `@property @gather_metrics("card.header_extras")` (`elements/lib/card_container.py:47-48`, test `card_test.py:207`); `tests/exception_capturing_thread.call_on_threads(..., attach_script_run_ctx=False)`; `tests/testutil.create_mock_script_run_ctx`; fixture `emscripten_without_threads` (`lib/tests/conftest.py:162`).
- Parallel fragments run on `ThreadPoolExecutor` workers with ctx attached, so two threads may read `.path` of the same file concurrently.

## 3. Design

```
UploadedFile.path  (property, no new instance state)
  ctx = get_script_run_ctx(suppress_warning=True)      -> raise if None
  mgr = ctx.uploaded_file_mgr                          -> raise if not MemoryUploadedFileManager
  mgr.get_file_path(ctx.session_id, self.file_id, name=self.name, data=self.getvalue())
                                                       -> raise if None (session unknown/ended)

MemoryUploadedFileManager
  _file_copies: dict[session_id, dict[file_id, abs_path]]   (guarded by self._lock)
  _file_copy_root: str | None                               (lazy mkdtemp, atexit rmtree)
  layout: <root>/<mkdtemp per copy>/<_safe_file_name(name)>
  cleanup hooks in add_file / remove_file / remove_session_files
```

Layout uses a random per-copy directory instead of `<session_id>/<file_id>`: `file_id` is client-controlled (`..\..` escapes on Windows), and per-session dirs would race session cleanup. The session→copies mapping lives in memory, so session end still deletes exactly that session's copies.

## 4. Decisions

1. **Pickle safety:** property adds nothing to `__dict__`; `__init__` unchanged; no manager/lock/callable stored. Unpickled copy (same `file_id`) resolves to the same path in the same session.
2. **Finding the manager:** `get_script_run_ctx(suppress_warning=True)` → `ctx.uploaded_file_mgr`, `ctx.session_id`. Works on the script thread, parallel-fragment workers, `add_script_run_ctx` threads, AppTest. No ctx → `StreamlitAPIException(error_id="uploaded-file-path-no-script-context")` telling users to read `.path` on the script thread and pass the string on. Non-Memory manager → `error_id="uploaded-file-path-unsupported"` suggesting writing `getvalue()` to an app-controlled file. Import `MemoryUploadedFileManager` inside the property (import cycle). Module-level imports of `get_script_run_ctx`, `StreamlitAPIException`, `gather_metrics` should be fine — verify with a fresh-interpreter import.
3. **Bytes source:** write `self.getvalue()` / `self.name` (needed for chat, whose records are popped). `get_file_path` only works while `session_id in self.file_storage` (created by `add_file`, survives `remove_file`, removed by `remove_session_files`); checked before writing and again when registering, so nothing outlives the session. A copy written during shutdown is deleted and `.path` raises `error_id="uploaded-file-path-session-ended"`.
4. **Thread safety:** no file I/O under `self._lock` (except one-time root `mkdtemp`/`isdir`). Sequence: (a) lock: check session, read known path; (b) no lock: if known path is a file, return it; (c) write copy into a new `mkdtemp(dir=root)` with `open(path, "xb")`; (d) lock: register unless another thread published first (then return theirs and delete ours). Deletions (`rmtree` of one small dir, `ignore_errors=True`) run outside the lock and never raise.
5. **Mutation:** the copy holds the object's name and contents at first `.path` read in the session; later writes to either side don't affect the other. Document.
6. **Emscripten:** no threads started (`tempfile`, `os`, `shutil`, `atexit`). Add an `emscripten_without_threads` test.
7. **Shutdown:** no changes to `runtime.py`/`server.py`/`starlette_app.py`. Graceful stop closes sessions → copies deleted. Root removed via `atexit.register(shutil.rmtree, root, ignore_errors=True)` when created (holds only the path string). Re-create the root if it disappeared (tmp cleaners on long-running servers). Hard kill leaves `streamlit-uploads-*` for the OS (code comment + PR body).
8. **Accidental triggering:** none of repr/hash/pickle/AppTest/session-state/st.help/agent encoding read it. Tests assert repr/pickle/hash create no root. Do NOT add `__fspath__` (would change `pd.read_csv(uploaded_file)` behavior).
9. **Agent API:** no change (not a command parameter; the path is never sent to the browser).
10. **Docs:** `UploadedFile` Attributes: add `path` entry, tweak `name` entry; `st.file_uploader` Returns: one sentence; skill: one sentence (see Adjustments).

Telemetry: `@property` + `@gather_metrics("uploaded_file.path")`.

## 5. Files to change

### `lib/streamlit/runtime/memory_uploaded_file_manager.py` (main change)

New imports: `atexit`, `os`, `re`, `shutil`, `tempfile`, `Final`. Module-private helpers (sketch; keep compact):

```python
_COPY_ROOT_PREFIX: Final = "streamlit-uploads-"
_FALLBACK_FILE_STEM: Final = "upload"
# Keeps copies under Windows' 260-character path limit once the temp directory is prepended.
_MAX_FILE_NAME_LENGTH: Final = 128
_MAX_SUFFIX_LENGTH: Final = 16
_PATH_SEPARATORS: Final = re.compile(r"[/\\]")
# ASCII control characters and characters Windows forbids in file names.
_UNSAFE_FILE_NAME_CHARS: Final = re.compile(r'[\x00-\x1f\x7f<>:"|?*]')
_WINDOWS_RESERVED_NAMES: Final = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)

def _safe_file_name(name: str) -> str:
    """Return the last segment of an upload's name as a file name valid on every OS."""
    base = _PATH_SEPARATORS.split(name)[-1]
    base = _UNSAFE_FILE_NAME_CHARS.sub("_", base).rstrip(" .")  # "", ".", ".." -> ""
    stem, suffix = os.path.splitext(base)
    if len(suffix) > _MAX_SUFFIX_LENGTH:
        stem, suffix = base, ""
    if not stem or stem.split(".")[0].strip().upper() in _WINDOWS_RESERVED_NAMES:
        stem = _FALLBACK_FILE_STEM
    return stem[: _MAX_FILE_NAME_LENGTH - len(suffix)] + suffix

def _write_file_copy(root: str, name: str, data: bytes) -> str:
    """Write data into a new private directory under root and return the file's path."""
    copy_dir = tempfile.mkdtemp(dir=root)
    path = os.path.join(copy_dir, _safe_file_name(name))
    try:
        with open(path, "xb") as file:
            file.write(data)
    except BaseException:
        shutil.rmtree(copy_dir, ignore_errors=True)
        raise
    return path

def _remove_file_copy(path: str) -> None:
    """Delete a copy together with its private directory (also removes sidecar files, e.g. SQLite journals)."""
    shutil.rmtree(os.path.dirname(path), ignore_errors=True)
```

`MemoryUploadedFileManager` changes:
- `__init__`: `self._file_copies: dict[str, dict[str, str]] = {}`, `self._file_copy_root: str | None = None`.
- `_get_file_copy_root()`: under lock, (re)create root with `mkdtemp(prefix=_COPY_ROOT_PREFIX)` if `None` or not a dir; `atexit.register(shutil.rmtree, root, ignore_errors=True)`. Comment: runtime shutdown, atexit, hard kills.
- `get_file_path(self, session_id, file_id, *, name, data) -> str | None`:

```python
with self._lock:
    if session_id not in self.file_storage:
        return None
    known_path = self._file_copies.get(session_id, {}).get(file_id)
if known_path is not None and os.path.isfile(known_path):
    return known_path

new_path = _write_file_copy(self._get_file_copy_root(), name, data)  # no lock held

with self._lock:
    if session_id not in self.file_storage:          # session ended while writing
        stale_path, result = new_path, None
    else:
        session_copies = self._file_copies.setdefault(session_id, {})
        current_path = session_copies.get(file_id)
        if current_path not in (None, known_path):    # another thread published first
            stale_path, result = new_path, current_path
        else:                                         # first copy, or replace a deleted one
            session_copies[file_id] = new_path
            stale_path, result = known_path, new_path
if stale_path is not None:
    _remove_file_copy(stale_path)
return result
```
  Numpydoc docstring: first call writes, later calls reuse, a missing copy is rewritten, returns `None` for unknown/ended session, safe from any thread.
- `add_file`: in lock, pop the copy for `file.file_id`; delete after the lock (regardless of an old record).
- `remove_file`: pop the copy in the lock; restructure the early `return` so deletion after the lock always runs.
- `remove_session_files`: pop the session's copies in the lock; delete each after.
- Class docstring: mention disk copies. `get_stats` unchanged.

### `lib/streamlit/runtime/uploaded_file_manager.py`

Imports: `StreamlitAPIException`, `gather_metrics`, `get_script_run_ctx`. Property:

```python
@property
@gather_metrics("uploaded_file.path")
def path(self) -> str:
    """The absolute path to a copy of the file on the server's disk."""
    # Imported here because memory_uploaded_file_manager imports this module.
    from streamlit.runtime.memory_uploaded_file_manager import MemoryUploadedFileManager
    ctx = get_script_run_ctx(suppress_warning=True)
    if ctx is None: raise StreamlitAPIException(..., error_id="uploaded-file-path-no-script-context")
    mgr = ctx.uploaded_file_mgr
    if not isinstance(mgr, MemoryUploadedFileManager):
        raise StreamlitAPIException(..., error_id="uploaded-file-path-unsupported")
    path = mgr.get_file_path(ctx.session_id, self.file_id, name=self.name, data=self.getvalue())
    if path is None: raise StreamlitAPIException(..., error_id="uploaded-file-path-session-ended")
    return path
```

Docstring: `name` entry's last sentence → "…; use ``path`` or choose an app-controlled destination instead." New entry after `size`:

```
path : str
    The absolute path to a copy of the file on the server's disk, for
    libraries that only accept file paths. This is a server-side path, not
    the user's original file location, which browsers don't share.

    Streamlit writes the copy to a temporary directory the first time you
    read ``path`` in a session and returns the same path afterwards,
    including on reruns. The copy keeps the file name and extension from
    ``name``. For directory uploads, only the last segment of ``name`` is
    used, and characters that aren't valid in file names are replaced.

    The copy holds this object's contents from when ``path`` was first
    read; later changes to either one don't affect the other. Streamlit
    deletes the copy when the user removes the file from the widget or when
    the session ends, so don't store the path beyond that or share it
    between sessions. Read ``path`` from the script thread; you can pass
    the returned string to other threads.
```

### `lib/streamlit/elements/widgets/file_uploader.py` (Returns section, ~L459-462)
Append: "To pass a file to a library that only accepts file paths, use its ``path`` attribute."

### Skill: see Adjustments (one sentence in `api-reference.md`).

### Not changed
Protos, frontend, `runtime.py`, `server.py`, `starlette_app.py`, `app_session.py`, `chat.py`, `camera_input.py`, `audio_input.py`, AppTest sources, `agent_spec`, `hashing.py`, `emscripten_test.py`.

## 6. Steps

1. Manager helpers/state/`get_file_path`/cleanup + `lib/tests/streamlit/runtime/memory_uploaded_file_manager_test.py`.
2. `UploadedFile.path` + docs + tests in `uploaded_file_manager_test.py`.
3. Typing: `assert_type(uploaded_file.path, str)` in `lib/tests/streamlit/typing/typing_namespace_types.py` near L43-45.
4. Widget + AppTest tests.
5. `file_uploader` Returns sentence.
6. Skill one-liner.
7. Checks: fresh-interpreter imports of both modules (`uv run python -I -c "import streamlit.runtime.uploaded_file_manager"` and the memory manager); pytest on touched tests + `errors_test.py`, `emscripten_test.py`, `typing_test.py`, `runtime/app_session_test.py`; `make python-types`, `make python-lint`.
8. E2E: append case; `make run-e2e-test st_file_uploader_test.py`.
9. `make check`.

## 7. Tests

All fixtures monkeypatch `tempfile.tempdir` to `tmp_path`.

### 7.1 New `lib/tests/streamlit/runtime/memory_uploaded_file_manager_test.py`
- `test_adding_files_does_not_write_to_disk`
- `test_get_file_path_writes_copy_with_original_name` (absolute, under `streamlit-uploads-*`, basename `mesh.final.STL`, bytes match, stats unchanged)
- `test_get_file_path_returns_same_path_without_rewriting`
- `test_get_file_path_rewrites_copy_deleted_from_disk`
- `test_get_file_path_sanitizes_file_names` (parametrized): `"photos/2024/a.jpg"`→`"a.jpg"`, `"C:\\Users\\me\\data.csv"`→`"data.csv"`, `"../../etc/passwd"`→`"passwd"`, `".."`→`"upload"`, `""`→`"upload"`, `"folder/"`→`"upload"`, `"bad:name?.txt"`→`"bad_name_.txt"`, `"nul\x00byte.txt"`→`"nul_byte.txt"`, `"CON.txt"`→`"upload.txt"`, `"trailing dot."`→`"trailing dot"`; each parent dir is a direct child of the root.
- `test_get_file_path_truncates_long_names_keeping_extension`
- `test_get_file_path_ignores_file_id_for_location` (`"..\\..\\escape"`, `"../escape"` stay inside root)
- `test_get_file_path_returns_none_for_unknown_session` (no root created)
- `test_get_file_path_works_after_record_was_removed` (chat flow; deleted by `remove_session_files`)
- `test_remove_file_deletes_copy`
- `test_add_file_with_same_id_deletes_copy` (next call returns new bytes)
- `test_remove_session_files_deletes_only_that_sessions_copies`
- `test_copy_written_while_session_ends_is_discarded`
- `test_concurrent_first_access_publishes_one_copy` (Barrier + `call_on_threads`)
- `test_copy_root_is_private_and_removed_at_exit` (atexit recorded; 0o700 except Windows)
- `test_copy_root_is_recreated_after_external_removal`
- `test_get_file_path_does_not_start_threads(emscripten_without_threads)`

### 7.2 Append to `lib/tests/streamlit/runtime/uploaded_file_manager_test.py`
Fixture attaching `create_mock_script_run_ctx()` and restoring the previous ctx.
- `test_path_is_stable_across_uploaded_file_instances`
- `test_path_reflects_contents_at_first_access`
- `test_repr_pickle_and_hash_do_not_write_a_copy` (then unpickled `.path` equals original's)
- `test_path_raises_without_script_run_context`
- `test_path_raises_for_unsupported_file_manager`
- `test_path_raises_after_session_ended`

### 7.3 Widget-level
- `lib/tests/streamlit/elements/file_uploader_test.py`: `test_uploaded_file_path_is_stable_across_reruns`; `test_usage_metrics_track_uploaded_file_path` (like `card_test.py:207`).
- `lib/tests/streamlit/elements/chat_test.py`: `test_pop_upload_files_path_works_after_record_is_removed`.

### 7.4 AppTest (`lib/tests/streamlit/testing/element_tree_test.py`, near `test_file_uploader_*` ~L2523)
- `test_file_uploader_path`; `test_chat_input_file_path`. Don't assert stability across AppTest runs (new manager per run).

### 7.5 E2E
`e2e_playwright/st_file_uploader.py`: `from pathlib import Path` at top; append at the very end:

```python
# --- UploadedFile.path ---
path_file = st.file_uploader("Path file uploader", key="path_file")
if path_file is not None:
    copy_path = Path(path_file.path)
    st.write("Path name:", copy_path.name)
    st.write("Path matches upload:", copy_path.read_bytes() == path_file.getvalue())
    first_path = st.session_state.setdefault("first_copy_path", str(copy_path))
    st.write("Path stable across reruns:", first_path == str(copy_path))
```

`e2e_playwright/st_file_uploader_test.py`: bump `NUM_FILE_UPLOADERS` 22→23 (L37; used L125, L869, L1004). New `test_uploaded_file_path(app)`: upload `report.final.CSV` via `get_element_by_key(app, "path_file")`, `expect_prefixed_markdown` for the three lines, `rerun_app(app)`, still stable, no `stException`. No snapshots; no deletion check (DELETE races the rerun).

## 8. Risks / open questions (for the PR body)
- Users threads without ctx get an error (alternative: store session id + `Runtime.instance()` fallback).
- Custom managers (e.g. SiS) get `uploaded-file-path-unsupported` unless they subclass `MemoryUploadedFileManager`.
- AppTest: new manager per run → `.path` differs between `at.run()` calls.
- Disk usage: copies use temp disk (tmpfs in some containers), follows `TMPDIR`.
- `hasattr(obj, "path")` probes (fsspec `stringify_path`) now see the property.
- A browser DELETE removes the copy immediately; a library reading it in the same run may fail once before the rerun.
- Windows: deleting a copy a library still holds open fails silently; removed at exit or by the OS.
- Cross-session sharing of `UploadedFile`/paths is not supported (docstring says so).
