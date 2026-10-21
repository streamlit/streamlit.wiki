# AppTest P4.3: seedable `st.user` / `st.context`

- Queue ID: **P4.3** (Wave 4, first feature-shaped row)
- Finding: **C11** (`st.context.timezone` / `.url` are `None`; `st.user` email is hardcoded `test@example.com`)
- Wiki: https://github.com/streamlit/streamlit/wiki/2026-07-22-app-testing-fixes
- Product spec (app testing toolkit, section 2, "Client context"): `st.context` and `st.user` are seedable with the fields `interact` accepts: `timezone`, `locale`, and an identity.

## Root cause

- `LocalScriptRunner.__init__` passes a literal `user_info={"email": "test@example.com"}` to `ScriptRunner` on every run. A test can't change it.
- `LocalScriptRunner.run` builds `RerunData` without `context_info`, so every `st.context` field the browser sends (`timezone`, `timezone_offset`, `locale`, `url`, `is_embedded`, `theme`) reads as `None`.

Production already threads both values through the script run: `ScriptRunner._user_info` becomes `ScriptRunContext.user_info`, and `RerunData.context_info` becomes `ScriptRunContext.context_info`. Internal `st.rerun()` / `st.switch_page()` copy `ctx.context_info` forward. AppTest only needs to supply them.

## Smallest production change

Copy the `AppTest.secrets` / `AppTest.query_params` pattern: plain dict attributes that the test sets before `.run()`.

1. `AppTest.user: dict[str, Any]`, defaulting to `{"email": "test@example.com"}` (unchanged default, so no break).
   - `_run` passes a copy to `LocalScriptRunner(user_info=...)`.
   - After the run, `at.user` is set to that dict, so `st.logout()` (which calls `ctx.user_info.clear()`) leaves `at.user == {}` and the next run is logged out, as it is in a browser after logout starts a new session.
2. `AppTest.context: dict[str, Any]`, default `{}`. Keys are the `st.context` properties that come from the browser's `ContextInfo`: `timezone`, `timezone_offset`, `locale`, `url`, `is_embedded`, `theme` (`"light"` / `"dark"`, read back as `st.context.theme.type`).
   - `_run` converts it to a `ContextInfo` proto (`theme` maps to `color_scheme`) and `LocalScriptRunner.run(..., context_info=...)` puts it on `RerunData`.
   - A `None` value leaves the field unset (reads as `None`, like a client that didn't send it).
   - Unknown keys (`headers`, `cookies`, `ip_address`, typos) and wrong value types raise `AppTestError` naming the key and listing supported keys (fail loud).
   - An empty dict passes `None`, matching today's behavior.
3. `LocalScriptRunner.__init__` gets `user_info: UserInfoType | None = None` (defaults to the legacy dict); `LocalScriptRunner.run` gets `context_info: ContextInfo | None = None`.
4. Document both attributes in the `AppTest` class docstring and add a short paragraph to the bundled app-author skill (`developing-with-streamlit/references/testing.md`).

## Neighbor to copy

`AppTest.secrets` (dict attribute, swapped in for the run, read back afterwards) and `AppTest.query_params` (dict attribute, encoded onto `RerunData`).

## Files

- `lib/streamlit/testing/v1/app_test.py`
- `lib/streamlit/testing/v1/local_script_runner.py`
- `lib/tests/streamlit/testing/app_test_test.py`
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/testing.md`

## Tests (regression first)

- Default `st.user` stays `{"email": "test@example.com"}`; default `st.context` fields stay `None`.
- Seeded `at.user` is what `st.user` reads (`email`, `name`, `is_logged_in`, `tokens`).
- `st.logout()` clears `at.user`, and the next run reads the logged-out user.
- Seeded `at.context` is what `st.context` reads for all six keys, and it survives an internal `st.rerun()`.
- `None` value leaves a field unset.
- Unknown key and wrong value type raise `AppTestError`.

## Out of scope

- `st.context.headers` / `cookies` / `ip_address` (served by the session client, not `ContextInfo`; `ip_address` currently returns a `MagicMock` under AppTest, which is a separate fidelity fix).
- Deriving `timezone_offset` from `timezone` the way the agent API does. Tests set both when the app reads both.
- Simulating `st.login()` / OAuth flows, and making `at.secrets["auth"]` visible to `get_secrets_auth_section()`.
- Wave 5 features (semantic queries, snapshot, capability registry, cache isolation, scoped reruns).

## Size

About 80 production lines, 150 test lines, 15 doc lines. Well under the 300-line estimate; no split.

## Verification

```bash
uv run pytest lib/tests/streamlit/testing/
uv run pytest lib/tests/streamlit/user_info_test.py lib/tests/streamlit/runtime/context_test.py
make check
```
