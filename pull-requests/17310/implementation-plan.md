# Logout must not resume the previous session

SNOW-4134214. Implemented on `fix/logout-session-not-resumable`.

The shipped behavior matches the steps below, with two additions from review:

- A session that is already only in storage is closed on the event loop. `close_session` mutates session storage and is not safe on the script thread. `clear_user_info` has already marked the session non-resumable, so a reconnect cannot adopt it before that close runs.
- `disconnect_session` re-reads `is_resumable()` after leaving the active map. If logout flipped the flag after the first read, the saved entry is deleted and the session is shut down.

Do not change `user_info.logout()`'s docstring. Do not prune widget metadata. Do not touch other tabs' sessions.

## Bug summary and reproduction notes

`st.logout()` clears `AppSession._user_info` in place to `{}`. Resume uses `matches_user_info()`, which is full dict equality. A reconnect with no auth cookie also presents `user_info={}`. Equality succeeds, so the old `AppSession` and its `SessionState` are reused.

Research script `work-tmp/repro_logout_session_resume.py` (not in the tree now; results below are from that run):

- After `clear_user_info`, session still active: `connect_session(id, user_info={})` reuses the same `AppSession` and `SessionState` via the "already connected" handoff, and the original client is disconnected.
- After `clear_user_info` then `disconnect_session`: `connect_session(id, user_info={})` reuses the object saved in session storage.
- These already behave correctly and must stay that way: anonymous `{}` reconnect, same-user reconnect, and a different user presenting someone else's id (active session left untouched; stored session left in storage).

`st.logout()` (`lib/streamlit/user_info.py` 356-369) clears `context.user_info`, calls `Runtime.clear_user_info_for_session`, then enqueues `auth_redirect` to `/auth/logout`. The docstring (line 320) already says logout creates a new session. That contract is what is broken.

## Root cause

`AppSession.clear_user_info` (`lib/streamlit/runtime/app_session.py` 598-600) only does `self._user_info.clear()`. `matches_user_info` (602-613) returns `self._user_info == user_info`. After logout both sides are `{}`.

`_user_info` is assigned in `__init__` at line 265 and is the same dict later passed into `ScriptRunner` (`_create_scriptrunner`, line 634) and stored on `ScriptRunContext` (`lib/streamlit/runtime/scriptrunner/script_runner.py` 261 and 419). `logout()`'s `context.user_info.clear()` and `clear_user_info()` clear that one dict. `st.user` reads it. Do not put a sentinel key in it.

`WebsocketSessionManager.connect_session` (`lib/streamlit/runtime/websocket_session_manager.py`):

- Still active and `matches_user_info` (148-159): `disconnect_session`, then the storage-restore path below reattaches the same session. This is the handoff that must not run for a logged-out session. It tears down the original client.
- Still active and not a match (160-171): set `existing_session_id = None`, leave the original session and client in `_active_session_info_by_id`. This is the branch a logged-out active session must hit.
- Stored and not a match (173-188): set `session_info = None` and do not adopt the stored object. A logged-out stored session must hit this branch if it is still in storage.
- Match on a stored session (190-207): increment `_reconnect_count` and return the old id.

`disconnect_session` (238-262) always `save()`s into `SessionStorage`. `MemorySessionStorage` keeps that object until TTL (default 120 seconds, `lib/streamlit/runtime/memory_session_storage.py` 40-44). A tombstone that only fails `matches_user_info` leaves `SessionState` in storage until TTL. Skip `save()` for a non-resumable session.

`Runtime.clear_user_info_for_session` (`lib/streamlit/runtime/runtime.py` 312-321) calls `get_session_info`, which checks the active map and then storage (`websocket_session_manager.py` 370-374). The auth redirect is delivered only while the session stays active: the flush loop (`runtime.py` 714-728) flushes `list_active_sessions()` and writes to that entry's client.

`shutdown()` (`app_session.py` 376-399) is idempotent once `_state == SHUTDOWN_REQUESTED` (guard at 382). `request_rerun` discards work after that (518-520). Do not call `shutdown`, `close_session`, or `disconnect_session` from `logout()` or `AppSession.clear_user_info()`.

## Relevant existing patterns

- Identity is full-dict equality, not an email field. Production cookie `user_info` is built in `lib/streamlit/web/server/starlette/starlette_websocket.py` `_parse_decoded_user_cookie` (237-241) from the cookie written in `starlette_auth_routes.py` (616): `is_logged_in`, OIDC claims, `provider`, optional `tokens`. Header values from `_gather_user_info` override. Unit tests do not need that full shape. Existing identity tests use `{"email": "alice@example.com"}`. Equality is the whole dict, so any non-empty owner dict cleared to `{}` reproduces the bug. Use `{"email": "alice@example.com"}` in new tests.
- Active mismatch: `test_connect_session_ignores_active_reconnect_on_identity_mismatch` (`websocket_session_manager_test.py` 173-223). Asserts a new id, original `ActiveSessionInfo` and client unchanged, `request_script_stop` / `disconnect_file_watchers` not called, id absent from storage, `_connect_count == 2`, `_reconnect_count == 0`, and the "Ignoring reconnect..." warning.
- Stored mismatch: `test_identity_mismatch_on_stored_reconnect_creates_new_session` (920-948). Bob gets a new id; Alice's stored session stays in storage. Do not weaken this. Logout is the only path that deletes.
- Anonymous `{}` resume (helper `connect_session` turns `user_info=None` into `{}`, lines 68-81): `test_connect_session_reconnects_if_already_connected` (127-158, still active) and `test_disconnect_and_reconnect_session` (245-280, stored). These are the anonymous regressions. Do not duplicate them.
- Same logged-in user, metrics only: `test_enabled_records_full_lifecycle` (809-826) reconnects `{"email": "alice@example.com"}` and expects a reconnect event. It does not assert session id or `SessionState` identity. Add an explicit id/`SessionState` test.
- `AppSession` tests build sessions with `_create_test_session` (`app_session_test.py` 88-114), `user_info={"email": "test@example.com"}`. `test_clear_user_info_empties_user_info` is at 3357-3364.
- `Runtime` unit tests use `MockSessionManager` (`runtime_test_case.py` 49-115), which has no storage tier. `is_active_session` is true whenever that mock still holds the session. Existing `test_clear_user_info_for_session_calls_session` (718-731) and `test_clear_user_info_for_session_unknown_session_is_noop` (733-737) must keep passing. Do not teach `MockSessionManager` about storage.
- `SessionState` is created at `app_session.py` 264 and exposed as `session.session_state` (644-646). Compare with `is`.
- `close_session` on a stored id (`websocket_session_manager.py` 289-297) deletes from storage and calls `shutdown()` without incrementing `_disconnect_count` (that increment is only in the active branch, 274-282). `MemorySessionStorage.delete` and `MockSessionStorage.delete` `del` the key and raise if it is missing. Only delete after `get()` succeeds. `close_session` already does that.

## Files to create or modify

Modify:

- `lib/streamlit/runtime/app_session.py`
- `lib/streamlit/runtime/websocket_session_manager.py`
- `lib/streamlit/runtime/runtime.py`
- `lib/tests/streamlit/runtime/app_session_test.py`
- `lib/tests/streamlit/runtime/websocket_session_manager_test.py`
- `lib/tests/streamlit/runtime/runtime_test.py`

Do not modify `lib/streamlit/user_info.py` except the call-order change in the implementation steps (no docstring edit). No protobuf, frontend, widget-metadata, or e2e files.

## Implementation steps

1. From this clean `lukasmasuch/odfv8` HEAD (same commit as `origin/develop`), create `fix/logout-session-not-resumable` before editing. See Branch.

2. In `AppSession.__init__`, next to `self._user_info = user_info` (line 265), set `self._resumable = True`.

3. Add `is_resumable(self) -> bool` returning `self._resumable`.

4. `clear_user_info`: set `self._resumable = False`, then `self._user_info.clear()`. Nothing else. No `shutdown`, no storage, no disconnect. Idempotent if called twice.

5. `matches_user_info`: if `not self._resumable`, return `False` before the equality check. Update its docstring: a session cleared by logout matches no reconnect identity, including `{}`. Resumable sessions keep full-dict equality.

6. Do not add a new branch in `connect_session`. `matches_user_info() is False` must fall through the existing mismatch arms:
   - Active (160-171): `existing_session_id = None`. Do not call `disconnect_session`. Original client stays on the original `ActiveSessionInfo`.
   - Stored (185-188): `session_info = None`. Do not adopt it.
   The active-match arm (148-159) calls `disconnect_session` and then restores from storage. If a logged-out session still matched `{}`, that arm would disconnect the original client and, with skip-save, also fail to restore. The flag must keep logged-out sessions out of that arm.

7. In `disconnect_session` (238-262), keep `request_script_stop`, `disconnect_file_watchers`, and `clear_session_caches` for every active session. Then:
   - If `session.is_resumable()`: `save(SessionInfo(...))` as today.
   - Else: do not `save()`. After `del` from `_active_session_info_by_id`, call `session.shutdown()`.
   - Keep the metrics block (`_disconnect_count`, duration, `_record_cached_user_event` disconnect) for both arms. Do not return before the empty-active-map `script_cache.clear()` (260-262).
   `shutdown()` repeats stop/watcher/cache cleanup; that is safe (watchers are already `None`; `shutdown` no-ops after `SHUTDOWN_REQUESTED`). Anonymous and still-authenticated sessions stay on the `save()` arm because only `clear_user_info` clears the flag.

8. Stored session marked after it was already saved. Logout normally runs on the script thread while the session is active (`disconnect_session` calls `request_script_stop`, but the script can still be inside `st.logout`). The required cases are logout-while-active, then either a new `connect_session` or a later `disconnect_session`. Not logout-after-storage.

   `clear_user_info_for_session` can still reach storage: `get_session_info` falls through to storage, and the script thread can interleave with `disconnect_session` after `context.user_info.clear()` and before the flag is set. Storage holds the live `AppSession`, so a later flag flip makes `matches_user_info` return `False`, but the object remains until TTL unless something deletes it.

   In `Runtime.clear_user_info_for_session`, after `session.clear_user_info()`:
   - If `is_active_session(session_id)`: return. Leave it active so the flush loop can still send `auth_redirect`.
   - If not active: `close_session(session_id)`. That deletes the stored entry and `shutdown()`s it, and does not bump `_disconnect_count` again. No-op when storage does not have the id.
   Do not call `disconnect_session` here (it no-ops once the session is inactive, and on an active session it would drop the live socket).

9. In `logout()` only, call `clear_user_info_for_session` before `context.user_info.clear()`, then still call `context.user_info.clear()`, then enqueue `auth_redirect` as today. Same dict, so `st.user` is empty for the rest of the run either way. Setting the flag first closes the window where a concurrent `disconnect_session` saves a resumable session whose dict is already `{}`. If `runtime.exists()` is false, the context clear still runs. Do not change the docstring.

## Test strategy

### Unit

`test_clear_user_info_empties_user_info`: keep the `{}` assertion. Also assert `matches_user_info({})` is `False` and `matches_user_info({"email": "other@example.com"})` is `False`. Assert `is_resumable()` is `False`. Before `clear_user_info`, assert `matches_user_info({"email": "test@example.com"})` is `True` so the flag does not make every session non-resumable.

New tests on `WebsocketSessionManagerTests`. Copy its class patches (`get_running_loop`, `LocalSourcesWatcher`, `ScriptRunner`) and, for any test that disconnects, the method patches from `test_disconnect_and_reconnect_session` (`disconnect_file_watchers`, `request_script_stop`, `register_file_watchers`). Use the `connect_session` helper. Owner dict: `{"email": "alice@example.com"}`.

1. `test_logged_out_active_session_is_not_resumed` (requirements 1 and 3; one test, the session is still active in both). Connect with Alice's `user_info` and `original_client`. `clear_user_info()`. `connect_session(existing_session_id=that id, user_info={}, client=new_client)`. Assert new id, `_reconnect_count == 0`, new `session.session_state is not` the old one. Then the same original-client assertions as `test_connect_session_ignores_active_reconnect_on_identity_mismatch`: original id still in `_active_session_info_by_id`, same `ActiveSessionInfo`, `client is original_client`, `request_script_stop` and `disconnect_file_watchers` not called, storage `get` is `None`, `_connect_count == 2`, warning text `"Ignoring reconnect to active session id %s: user identity mismatch. Connecting to a new session instead."`. Also enqueue a `ForwardMsg` via `original_session._enqueue_forward_msg` and assert `flush_browser_queue()` returns it, and `original_session._state` is not `SHUTDOWN_REQUESTED`. That is the "original connection can still enqueue/send" check. Do not assert `request_script_stop` was never patched on the new session.

2. `test_logged_out_session_is_dropped_on_disconnect`. Same owner, `clear_user_info()`, then `disconnect_session`. Assert id not in the active map and storage `get` is `None`, `_disconnect_count == 1`, and `_state` is `SHUTDOWN_REQUESTED`. Then `connect_session(existing_session_id=old id, user_info={})` returns a new id whose `session_state` is not the old one, and `_reconnect_count` stays `0`. Do not assert `request_script_stop` call count (prelude plus `shutdown` both call it).

3. `test_clear_user_info_on_stored_session_drops_it`. Connect as Alice, `disconnect_session` while still resumable (storage `get` is not `None`). Then `clear_user_info()` on that stored session and, because `is_active_session` is false, `close_session(session_id)` — the same two calls `Runtime.clear_user_info_for_session` will make. Assert `get_session_info` is `None`. `connect_session(existing_session_id=old id, user_info={})` returns a new id. This is the already-stored path, not a substitute for test 2.

4. Anonymous regression: do not add a test. `test_connect_session_reconnects_if_already_connected` and `test_disconnect_and_reconnect_session` already resume `{}`.

5. `test_same_logged_in_user_reconnects_to_same_session`. Connect and disconnect with `{"email": "alice@example.com"}` (no `clear_user_info`). Reconnect with that same dict and the old id. Assert same id and `session_state is` the original. Use the disconnect patches. `test_enabled_records_full_lifecycle` stays as the metrics regression; do not weaken it.

6. Do not edit `test_connect_session_ignores_active_reconnect_on_identity_mismatch` or `test_identity_mismatch_on_stored_reconnect_creates_new_session`.

Runtime: add `test_clear_user_info_for_stored_session_drops_it` in a new `IsolatedAsyncioTestCase` in `runtime_test.py`, not on `RuntimeTest`. `RuntimeTestCase.asyncSetUp` installs `MockSessionManager` and a `Runtime` singleton, which cannot represent storage. This new class must set `Runtime._instance = None` in setup and teardown. Build `RuntimeConfig` with `session_manager_class=WebsocketSessionManager` and a real `MemorySessionStorage`. Patch `streamlit.runtime.app_session.LocalSourcesWatcher` the way the manager tests do. `await runtime.start()` so `get_running_loop` is real. Connect with Alice's email, `disconnect_session`, assert `get_session_info` is not `None`, `clear_user_info_for_session`, assert `get_session_info` is `None`, then `connect_session(..., user_info={}, existing_session_id=old)` returns a new id. Existing clear-user-info runtime tests stay as they are (active session, patched `clear_user_info`).

`test_user_logout` (`user_info_test.py` 266-272) only checks the `auth_redirect` URL. It must still pass. No new logout test required there.

Run:

```
uv run pytest lib/tests/streamlit/runtime/app_session_test.py \
  lib/tests/streamlit/runtime/websocket_session_manager_test.py \
  lib/tests/streamlit/runtime/runtime_test.py \
  lib/tests/streamlit/user_info_test.py -q
```

### E2E

Skip. No UI path resends the old session id after `auth_redirect` navigation. A Playwright logout would not show `SessionState` reuse. The unit tests above are the repro.

## Phase 4 QA

NO. Backend session identity only. No browser QA pass.

## Branch

`wiki/pull-requests.md` (lines 9-24): `{type}/{brief-description}` in kebab-case, type `fix`, no ticket number in the name. Create `fix/logout-session-not-resumable` from this HEAD before editing. The tree is clean and even with `origin/develop`, but the current branch is the conductor branch `lukasmasuch/odfv8`, not `develop`. The implementer may stay on the conductor branch if the finalizing step retargets. The recommended branch name is `fix/logout-session-not-resumable`.

## Risks

- Routing the logged-out id through the active-match arm (148-159) disconnects the original client. Skip-save then also drops state, so the live tab cannot flush `auth_redirect`. `matches_user_info` must be `False` first; do not special-case `{}` inside that arm.
- `shutdown()` at `clear_user_info` time sets `SHUTDOWN_REQUESTED` and stops the script before `auth_redirect` is enqueued. The flush loop only sees active sessions. Shutdown belongs in `disconnect_session` / stored `close_session` only.
- `clear_user_info_for_session` is documented thread-safe and runs on the script thread. `close_session` is not. Call it only when `is_active_session` is already false. A reconnect that wins the race and adopts the stored session before the flag is set becomes active; the `is_active_session` guard must not `close_session` that live socket. Step 9 (flag before clearing the dict) shrinks that window. The next disconnect still drops it because the flag is set.
- `close_session` on a stored id records a per-user close event only if labels are still cached. `disconnect_session` already popped them, so this does not double-count `_disconnect_count`.
- Other tabs are other `AppSession`s. Only `context.session_id` is marked. Do not scan `list_sessions()`.
- A reconnect that still presents the pre-logout cookie must also fail. The flag rejects every dict, not only `{}`.
- `shutdown()` on disconnect removes that session's uploaded files and, when a `Runtime` exists, media and dataframe refs (`app_session.py` 386-392). That is intended once the socket is gone. It must not happen while the socket is still active.
- Do not clear `_user_info` by replacing the dict. `ScriptRunContext` holds the same object; `st.user` would keep the old mapping.
