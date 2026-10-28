# Investigation: flaky `KeyError` on imports in tests that run scripts

PR: [streamlit/streamlit#17715](https://github.com/streamlit/streamlit/pull/17715). Upstream: [coveragepy#2247](https://github.com/coveragepy/coveragepy/issues/2247).

## Symptom

Tests that start a real `Runtime` on a temporary script, such as `lib/tests/streamlit/web/server/starlette/starlette_agent_routes_test.py`, sometimes fail because the script dies on an import:

```
app.py:1 in <module>
  in _find_and_load
  in _find_and_load_unlocked
  in _load_unlocked
KeyError: 'streamlit.runtime.scriptrunner.magic_funcs'
```

The module varies. One run failed on `KeyError: 'pandas.compat._constants'`. Any module a worker imports for the first time can be hit.

## Reading the traceback

The traceback ends in `_load_unlocked` itself. CPython always trims importlib frames that end in `_call_with_frames_removed`, so an error raised inside the imported module would show that module's frames. That leaves the line after `exec_module()` returns (`module = sys.modules.pop(spec.name)` in CPython 3.13). It raises `KeyError` only if something removed the module from `sys.modules` while it was executing.

## Finding who removes it

Python-level hooks can't see a `del` on a dict, but CPython 3.12+ dict watchers can. The pytest plugin below calls `PyDict_AddWatcher` and `PyDict_Watch` through `ctypes` on `sys.modules`. It then logs the thread and Python stack of every deletion or clear, except importlib's own pop-and-re-add at the end of each import. The line number it filters on (946) is for CPython 3.13.14; adjust it for other versions.

The first instrumented run failed. The log showed:

```
thread=asyncio-portal-... event=2 key='streamlit.runtime.scriptrunner.magic_funcs'
    streamlit/runtime/app_session.py:1229 in _create_new_session_message
    streamlit/runtime/app_session.py:1816 in _populate_user_info_msg
    streamlit/runtime/metrics_util.py:366 in instance
    streamlit/runtime/metrics_util.py:318 in _get_machine_id_v3
    uuid.py:655 in getnode
    ...
    subprocess.py:817 in __init__
    coverage/control.py:452 in _should_trace
    coverage/inorout.py:353 in should_trace
    coverage/inorout.py:313 in set_matchers_depending_on_syspath
    contextlib.py:148 in __exit__
    coverage/misc.py:77 in sys_modules_saved
    coverage/misc.py:67 in restore
```

## Mechanism

1. `ScriptRunner` runs each script inside `modified_sys_path`, which inserts the script's folder into `sys.path` if it isn't there. The tests' scripts live in `tmp_path`, so every run changes `sys.path`. (`streamlit run` adds the folder once at startup through `bootstrap._fix_sys_path`, so a served app doesn't change `sys.path` per run.)
2. Since coverage.py 7.13.3, `InOrOut.should_trace()` notices that `sys.path` changed the next time any thread runs a file it hasn't traced yet. It then calls `set_matchers_depending_on_syspath()`, which looks up each `source` package inside `sys_modules_saved()`.
3. `SysModuleSaver.restore()` deletes every name added to `sys.modules` since the block started, whichever thread added it.
4. Meanwhile, the event loop thread builds the session's first `new_session` message. That reaches `uuid.getnode()` → `subprocess`, code coverage hasn't traced yet, so it runs the rebuild there. At the same moment the script thread is importing `magic_funcs`, the import that magic inserts on line 1. Coverage deletes it, and the script thread's final `sys.modules.pop()` raises `KeyError`.

With `--cov=streamlit` run from the repo root, `streamlit` is not a directory relative to the working directory, so coverage treats it as a source package (`source_pkgs=['streamlit']`). The upstream issue notes the window only opens wide when `source_pkgs` is non-empty.

## Why the fix is a no-op cleanup

`sys_modules_saved()` exists to undo the parent packages that `importlib.util.find_spec()` imports when it looks up a dotted name. On a cold interpreter, `find_spec("streamlit")` adds nothing to `sys.modules`, while `find_spec("streamlit.runtime")` imports `streamlit` and 720 other modules. With only the top-level `streamlit` as a source package, the cleanup can only ever remove modules other threads are importing. `lib/tests/conftest.py` therefore sets `coverage.inorout.sys_modules_saved = contextlib.nullcontext`.

Two alternatives were rejected:

- **The import lock from coveragepy#2250:** it narrows the window but doesn't close it. `_find_spec` releases the import lock before `_load_unlocked` runs `sys.modules[spec.name] = module`, so a thread in that gap still registers its module inside the block.
- **Capping coverage below 7.13.3:** 7.13.2 (2026-01-25) predates Python 3.15, which CI runs.

## Evidence

Apple Silicon, Python 3.13.14, coverage 7.17.0. The command: `uv run pytest lib/tests/streamlit/web/server/starlette/starlette_agent_routes_test.py -n 4 -q -p no:cacheprovider`.

| Setup | Failed runs |
|---|---|
| `develop` | 4 of 30 (plus 1 of 1 instrumented) |
| `develop`, `--no-cov` | 0 of 30 |
| PR branch | 0 of 40 (plus 0 of 10 instrumented, with no coverage-driven deletions) |
| PR branch, `interaction_integration_test.py -n 8` | 0 of 20 |

## Watcher plugin

Save it as `sysmod_watch.py` in a folder on `PYTHONPATH`. Then run pytest with `-p sysmod_watch`, and set `SYSMOD_WATCH_LOG` to choose the log file. Each xdist worker loads the plugin too.

```python
"""Pytest plugin: record who removes or clears entries in ``sys.modules``."""

from __future__ import annotations

import atexit
import ctypes
import os
import sys
import threading
import traceback

_DELETED = 2
_CLEARED = 4
_CLONED = 3

_CALLBACK_TYPE = ctypes.CFUNCTYPE(
    ctypes.c_int, ctypes.c_int, ctypes.py_object, ctypes.c_void_p, ctypes.c_void_p
)

_log_path = os.environ.get("SYSMOD_WATCH_LOG", "/tmp/sysmod_watch.log")
_in_callback = threading.local()


def _describe(frame) -> list[str]:
    return [
        f"    {f.filename}:{f.lineno} in {f.name}"
        for f in traceback.extract_stack(frame, limit=25)
    ]


def _callback(event, _dict, key_ptr, _new_value_ptr):
    if event not in (_DELETED, _CLEARED, _CLONED):
        return 0
    if getattr(_in_callback, "active", False):
        return 0
    _in_callback.active = True
    try:
        if sys.is_finalizing():
            return 0
        try:
            frame = sys._getframe(1)
        except ValueError:
            frame = None
        # The import system pops each module and re-adds it right away.
        if (
            event == _DELETED
            and frame is not None
            and frame.f_code.co_name == "_load_unlocked"
        ):
            # Line 946 is the normal `sys.modules.pop(spec.name)` in
            # CPython 3.13.14; the error path's `del` is on another line.
            if frame.f_lineno == 946:
                return 0
        key = ctypes.cast(key_ptr, ctypes.py_object).value if key_ptr else None
        lines = [
            f"pid={os.getpid()} thread={threading.current_thread().name} "
            f"event={event} key={key!r}",
            *(_describe(frame) if frame is not None else ["    <no Python frame>"]),
        ]
        with open(_log_path, "a") as f:
            f.write("\n".join(lines) + "\n\n")
    except BaseException as ex:
        try:
            with open(_log_path, "a") as f:
                f.write(f"callback error: {ex!r}\n")
        except BaseException:
            pass
    finally:
        _in_callback.active = False
    return 0


_c_callback = _CALLBACK_TYPE(_callback)


def pytest_configure(config) -> None:
    add = ctypes.pythonapi.PyDict_AddWatcher
    add.restype = ctypes.c_int
    add.argtypes = [_CALLBACK_TYPE]
    watcher_id = add(_c_callback)
    watch = ctypes.pythonapi.PyDict_Watch
    watch.restype = ctypes.c_int
    watch.argtypes = [ctypes.c_int, ctypes.py_object]
    watch(watcher_id, sys.modules)
    # Without this, the watcher fires while sys.modules is torn down at exit
    # and the interpreter crashes.
    unwatch = ctypes.pythonapi.PyDict_Unwatch
    unwatch.restype = ctypes.c_int
    unwatch.argtypes = [ctypes.c_int, ctypes.py_object]
    atexit.register(unwatch, watcher_id, sys.modules)
```
