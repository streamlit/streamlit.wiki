"""gh-6404 repro app: import watched helper modules that take a while to import.

https://github.com/streamlit/streamlit/issues/6404

Expected: saving ``slowlib/__init__.py`` while the app runs never makes an
import fail. Actual (develop, 1.68.0): reruns can fail inside importlib with
``KeyError: 'slowlib'`` or ``KeyError: 'slowpkg.sub'`` because another
script thread removes the module from ``sys.modules`` while this run is still
importing it.

The app must live outside hidden folders (the default
``server.folderWatchBlacklist`` contains ``**/.*``), e.g. /tmp/bug-6404-app.
Set ``BUG6404_LOG`` to a file path to get one line per run.
"""

import os

import streamlit as st
from streamlit.runtime.scriptrunner_utils.script_requests import ScriptRequestType
from streamlit.runtime.scriptrunner_utils.script_run_context import get_script_run_ctx

_LOG = os.environ.get("BUG6404_LOG")


def _run_info() -> str:
    ctx = get_script_run_ctx()
    if ctx is None:
        return "session=? stale=?"
    # A runner replaced by a fastRerun has a pending STOP request; its output
    # never reaches the browser.
    stale = ctx.script_requests._state == ScriptRequestType.STOP
    return f"session={ctx.session_id[:8]} stale={stale}"


def _log(line: str) -> None:
    if _LOG:
        with open(_LOG, "a") as f:
            f.write(line + "\n")


if st.query_params.get("mode") == "light":
    # A page that doesn't use the helpers, like another page of a multipage
    # app. Its run start still evicts the helper modules after a change.
    _log(f"light {_run_info()}")
    st.write("light page")
    st.stop()

try:
    import slowlib
    from slowpkg.sub import leaf
except Exception as ex:
    _log(f"error {_run_info()} {type(ex).__name__}: {ex}")
    raise

_log(f"ok {_run_info()} value={slowlib.VALUE}")
st.write(f"slowlib.VALUE={slowlib.VALUE} leaf.VALUE={leaf.VALUE}")
