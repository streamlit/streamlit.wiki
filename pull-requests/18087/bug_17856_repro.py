"""Repro for streamlit/streamlit#17856.

With server.fileWatcherType="none", a new session has no LocalSourcesWatcher,
but a disconnect + reconnect through WebsocketSessionManager creates one.

Run: uv run python work-tmp/bug_17856_repro.py
"""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock, patch

from streamlit import config
from streamlit.runtime.script_data import ScriptData
from streamlit.runtime.session_manager import SessionStorage
from streamlit.runtime.websocket_session_manager import WebsocketSessionManager


class _Storage(SessionStorage):
    def __init__(self) -> None:
        self._d: dict = {}

    def get(self, session_id):
        return self._d.get(session_id)

    def save(self, session_info):
        self._d[session_info.session.id] = session_info

    def delete(self, session_id):
        del self._d[session_id]

    def list(self):
        return list(self._d.values())


async def main() -> None:
    config.set_option("server.fileWatcherType", "none")

    watcher_cls = MagicMock(name="LocalSourcesWatcher")
    with (
        patch("streamlit.runtime.app_session.LocalSourcesWatcher", watcher_cls),
        patch("streamlit.runtime.app_session.ScriptRunner", MagicMock()),
    ):
        mgr = WebsocketSessionManager(
            session_storage=_Storage(),
            uploaded_file_manager=MagicMock(),
            script_cache=MagicMock(),
            message_enqueued_callback=MagicMock(),
        )

        def connect(existing: str | None = None) -> str:
            sid = mgr.connect_session(
                client=MagicMock(),
                script_data=ScriptData("/fake/script_path.py", is_hello=False),
                user_info={},
                existing_session_id=existing,
            )
            assert sid is not None
            return sid

        sid = connect()
        session = mgr.get_active_session_info(sid).session
        print(
            f"[new session]  watcher={session._local_sources_watcher!r}"
            f"  constructions={watcher_cls.call_count}"
        )

        mgr.disconnect_session(sid)
        sid2 = connect(existing=sid)
        assert sid2 == sid
        session = mgr.get_active_session_info(sid).session
        print(
            f"[reconnected]  watcher={'SET' if session._local_sources_watcher else None}"
            f"  constructions={watcher_cls.call_count}"
        )

        if session._local_sources_watcher is not None:
            print(
                "BUG REPRODUCED: watcher created on reconnect despite fileWatcherType='none'"
            )
        else:
            print("OK: no watcher on reconnect")


asyncio.run(main())
