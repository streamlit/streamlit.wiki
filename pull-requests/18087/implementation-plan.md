# Bug 17856: `register_file_watchers()` on reconnect ignores `server.fileWatcherType = "none"`

Issue: https://github.com/streamlit/streamlit/issues/17856 (confirmed by maintainers on 1.66.1 and `develop`).
Related: #8738 (original `__init__` gate), #17855 (companion perf request, out of scope), #16306 (prod mode, out of scope).

## Repro (confirmed on current develop, 8ac67e5b52)

Script: `work-tmp/bug_17856_repro.py`, log: `work-tmp/bug-17856-repro.log`.
Run: `uv run python work-tmp/bug_17856_repro.py`

It uses the real `WebsocketSessionManager` and `AppSession` with `server.fileWatcherType="none"`. Only the `LocalSourcesWatcher` class is mocked, to count constructions.

```
[new session]  watcher=None  constructions=0
[reconnected]  watcher=SET  constructions=1
BUG REPRODUCED: watcher created on reconnect despite fileWatcherType='none'
```

A real-browser repro (`make debug` + closing and reopening the websocket) was not run. The failing state is fully determined by the session-manager logic above, and the issue reporters and maintainers already confirmed it that way. The unit-level repro is sufficient.

## Root cause

`lib/streamlit/runtime/app_session.py`
- `AppSession.__init__` (~L257) gates the call: `if config.get_option("server.fileWatcherType") != "none": self.register_file_watchers()`.
- `register_file_watchers()` (~L328) has no gate. It lazily creates `LocalSourcesWatcher` if `_local_sources_watcher is None`. It also registers the config-parsed listener (`config.on_config_parsed(..., force_connect=True)`) and connects the secrets file-change listener.
- `disconnect_file_watchers()` (~L353) resets `_local_sources_watcher`, `_stop_config_listener` and `_stop_pages_listener` to `None`.

`lib/streamlit/runtime/websocket_session_manager.py`
- `connect_session` reconnect path (~L298) calls `existing_session.register_file_watchers()` unconditionally. Only `__init__` was gated by #8738.

Consequences when watching is disabled:
1. Disconnect then reconnect creates a `LocalSourcesWatcher` (a new one on each later reconnect).
2. `_handle_scriptrunner_event_on_main_thread` (~L1129-1131 and ~L1153) checks `if self._local_sources_watcher:`, so it now calls `update_watched_modules()` and `update_watched_pages()` on every rerun. That is the per-module scan #8738 removed.
3. The config and secrets listeners are connected, although a fresh session would skip them.

`register_file_watchers` has exactly two callers: `AppSession.__init__` and the reconnect path above.

## Fix (maintainer-suggested, small)

Move the gate into `register_file_watchers()` so both callers are covered.

`lib/streamlit/runtime/app_session.py`
- In `register_file_watchers()`, return early at the top when `config.get_option("server.fileWatcherType") == "none"`.
- In `__init__`, call `self.register_file_watchers()` unconditionally and remove the inline `if`.
- Update the docstring. It currently says the method is "called automatically on AppSession construction"; add that it is a no-op when file watching is disabled.

No change is needed in `websocket_session_manager.py`. `disconnect_file_watchers()` is already safe with `None` values. The `_stop_config_listener` and `_stop_pages_listener` guards exist, and `secrets_singleton.file_change_listener.disconnect` of a handler that was never connected is already what happens today for sessions created with "none".

Verified: `Signal.disconnect` (`lib/streamlit/signal_util.py`) pops with a default, so disconnecting a never-connected handler is safe. `disconnect_file_watchers()` is therefore safe on a session that never registered watchers.

## Test strategy

Python unit tests only. The change is internal runtime logic with no frontend, proto or public API surface, so no e2e, typing or AppTest changes and no frontend tests.

In `lib/tests/streamlit/runtime/app_session_test.py`, next to `test_no_local_sources_watcher_if_file_watching_disabled` (~L729):
1. `test_register_file_watchers_noop_if_file_watching_disabled`. With `@patch_config_options({"server.fileWatcherType": "none"})`, create a session and call `register_file_watchers()` explicitly (the reconnect scenario). Assert that `_local_sources_watcher` is still `None`, `config.on_config_parsed` is not called, and `secrets_singleton.file_change_listener.connect` is not called. These are the anti-regression negatives.
2. Existing tests stay valid: `test_registers_file_watchers`, `test_recreates_local_sources_watcher_if_none`, `test_disconnect_file_watchers`, `test_no_local_sources_watcher_if_file_watching_disabled`.

In `lib/tests/streamlit/runtime/websocket_session_manager_test.py`: the existing reconnect tests mock `register_file_watchers` entirely, so they cannot see this bug. Add one test, `test_reconnect_does_not_create_local_sources_watcher_if_file_watching_disabled`:
- Use `patch_config_options({"server.fileWatcherType": "none"})` and do not patch `AppSession.register_file_watchers`.
- Patch `streamlit.runtime.app_session.LocalSourcesWatcher` with a `MagicMock` and assert it is never called across connect, disconnect and reconnect.
- Assert `session._local_sources_watcher is None` after reconnect.
- The class-level patches in that file (`LocalSourcesWatcher`, `ScriptRunner`, `get_running_loop`) can be reused. Mind the class-level `LocalSourcesWatcher` `new=MagicMock()` patch; override it inside the test.

Verify the new tests fail without the fix, then pass with it:
`uv run pytest lib/tests/streamlit/runtime/app_session_test.py lib/tests/streamlit/runtime/websocket_session_manager_test.py`

Then run `make check`.

## QA

Not warranted. The fix is a one-line config guard in backend runtime code, and the deterministic unit tests above cover both the reconnect and `__init__` paths. No UI, protocol or public API behavior changes, and the default (`auto` / `watchdog` / `poll`) path is unchanged. Full-flow reconnect behavior is already exercised by the existing session-manager tests with mocked watchers.

## Early exit

None. The bug is reproducible and fixable in this repo.
