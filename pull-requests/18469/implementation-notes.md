# Implementation notes: configurable OIDC logout parameters (`logout_params`)

Branch `feature/auth-logout-params-config`, uncommitted. Spec:
`specs/2026-05-18-auth-logout-config/product-spec.md` (not edited in this phase; `($23)`
kept). Plan: [`implementation-plan.md`](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/18469/implementation-plan.md).
Helper scripts under `work-tmp/` are local and not uploaded.

## What was implemented

| File | Change |
|---|---|
| `lib/streamlit/auth_util.py` | New `get_logout_params(auth_section, provider)` plus private `_to_query_text`, `_invalid_logout_params_error`, `_resolve_logout_param_template`, `_LOGOUT_PARAM_PLACEHOLDER_RE`. `build_logout_url()` takes keyword-only `logout_params` and `user_claims`. `validate_auth_credentials()` calls `get_logout_params()` last. `parse_qsl` import moved to module level. |
| `lib/streamlit/web/server/starlette/starlette_auth_routes.py` | `_get_provider_logout_url()` resolves the table right before `build_logout_url()`. An invalid table logs an error and returns `None`, which falls back to clear cookies + redirect home. Claims = identity cookie minus `origin`. No change to `_create_oauth_client` (no pop). |
| `lib/streamlit/user_info.py` | `st.logout`: paragraph, three bullets, and a TOML example (Entra inline table, Cognito sub-table) after the existing note. `st.login`: "four shared settings", a `logout_params` bullet linking to `st.logout`, and the `provider` sentence now says named providers use the shared `[auth]` settings and ignore its other values. |
| `lib/streamlit/.agents/skills/developing-with-streamlit/references/authentication.md` | One short paragraph in "Multiple named providers". |
| `lib/tests/streamlit/auth_util_test.py` | `test_get_logout_params` (8 cases), `test_get_logout_params_rejects_invalid_table` (5), `test_resolve_logout_param_template` (6), `test_build_logout_url_with_logout_params` (9, exact query dicts), `test_build_logout_url_warns_on_skipped_entry`, `invalid_provider_logout_params` case in `test_validate_auth_credentials_errors`, `test_validate_auth_credentials_accepts_logout_params`. |
| `lib/tests/streamlit/web/server/starlette/starlette_auth_routes_test.py` | `TestGetProviderLogoutUrl.test_applies_provider_logout_params`, `test_returns_none_and_logs_error_for_invalid_logout_params` (plus shared `_patch_logout_lookup` helper), `TestCreateOAuthClientConfig.test_logout_params_do_not_affect_client_registration` (regression guard for not popping). |
| `lib/tests/streamlit/user_info_test.py` | `test_login_raises_for_invalid_logout_params` (also asserts nothing was enqueued). Extracted `_DEFAULT_AUTH_SECTION` from `_DEFAULT_AUTH_SECRETS`. |
| `e2e_playwright/auth_test.py` | Shared secrets template gains `[auth].logout_params = { federated = "true" }` and `[auth.testprovider].logout_params = { logout_hint = "{email}", id_token_hint = "" }`. `test_logout_with_end_session_endpoint` captures the provider `/logout` request with `expect_request` and asserts the query. No new test function or module; mock server unchanged. |

## Behavior (as built)

- Resolution: a provider's own `logout_params` (key present, even `{}`) replaces `[auth]`'s; otherwise `[auth]`'s applies. Only the applicable table is validated.
- Validation: must be a table; values must be str, int, float, or bool (bools become `true`/`false`). Arrays, nested tables, and TOML dates raise `StreamlitAuthError`. The message names the section and key, never the value, for example: ``Invalid "logout_params" in the [auth.testprovider] section of `.streamlit/secrets.toml`: the value of "logout_hint" is not a string, number, or boolean. Expected a table that maps query parameter names to strings, for example: logout_params = { logout_hint = "{login_hint}" }``
- Templates: single-pass regex `\{([A-Za-z_][A-Za-z0-9_]*)\}`; never `str.format`. Computed values shadow claims; `{id_token_hint}` is missing when no ID token is stored. Missing = absent, `None`, empty, list, or table.
- Merge: `""` (checked before templating) removes the param, including one already in the endpoint query. A skipped entry keeps same-named defaults and endpoint values, and logs one warning per entry listing every missing field once: `Skipped logout parameter "logout_hint" because these fields are missing for the current user: "login_hint". A field is missing when it is absent or its value is empty, a list, or a table. Check which claims your identity provider includes in the ID token.`
- Logout with an invalid table: `Logging out without redirecting to the identity provider. <StreamlitAuthError message>` at error level, then the existing base redirect.

## Divergences from the plan (none from the spec)

- Error and warning wording differs slightly from the plan's proposal (colon form, shared builder; the warning explains "missing" and adds a fix hint).
- `_LOGGER.error` in the route carries `# noqa: TRY400`, matching existing call sites (`config.py`, `bootstrap.py`, `starlette_server.py`); a traceback adds nothing for a config error.
- A field referenced twice is listed once in the warning.
- Test consolidation: the plan's T-A3 (inapplicable invalid table) is a case of `test_get_logout_params`; the no-re-expansion case lives in the template test. Added `plain_dict_section` and `value_is_date` cases.
- `st.login` docstring drops "must" from "which you must specify in an `[auth]` dictionary", because `expose_tokens` and `logout_params` are optional and `logout_params` can also live in a provider section. Added a `|st.logout|_` link substitution.
- `st.logout` docstring also mentions Cognito's allowed sign-out URL requirement (from the spec's Cognito example).
- The plan's step to "fix the stray `($23)`" was not done, per the phase instructions (it is the principle-citation convention).
- E2E needed no mock-server recorder: `expect_request` caught the redirect hop on Chromium, Firefox, and WebKit (3 repeated runs, 9/9 passes).

## Test commands and results

| Command | Result |
|---|---|
| `uv run pytest lib/tests/streamlit/auth_util_test.py lib/tests/streamlit/web/server/starlette/starlette_auth_routes_test.py lib/tests/streamlit/user_info_test.py -q` | 230 passed |
| `uv run pytest lib/tests/streamlit/web/server/starlette -q -k auth` | 87 passed |
| `uv run pytest lib/tests/streamlit/errors_test.py lib/tests/streamlit/web/skills_test.py -q` | 330 passed |
| `uv run pytest lib/tests -q -k "auth or login or logout or user_info or docstring"` | 288 passed |
| Coverage of `auth_util` + `starlette_auth_routes` from their test files | New code 100% covered (4 uncovered `auth_util` lines are pre-existing) |
| `make run-e2e-test auth_test.py` (Chromium) | 5 passed |
| `PYTEST_ADDOPTS="--browser firefox --browser webkit -k test_logout_with_end_session_endpoint" make run-e2e-test auth_test.py` | 2 passed |
| `work-tmp/repeat_logout_e2e.sh` (3 runs x 3 browsers) | 9/9 passed |
| `uv run ruff check <changed files>`, `uv run ruff format --check .` | Pass (1502 files formatted) |
| `env MYPYPATH=lib uv run mypy e2e_playwright/auth_test.py` | Pass |
| `make python-types` | Pass (ty all checks passed; mypy 1052 files) |
| `make check` | All checks passed |

`uv run ty check` run directly on the test files reports 5 diagnostics on untouched,
pre-existing lines (`user_info_test.py` 109/118/141/352, `starlette_auth_routes_test.py`
1177); the project-configured `make python-types` passes.

## Manual verification

`work-tmp/manual_logout_params_check.py` starts `e2e_playwright/shared/oidc_mock_server.py`
and, per scenario, `streamlit run e2e_playwright/auth.py` with its own secrets file, then
logs in and out with Playwright (Chromium). Observed provider logout URLs (ID token
truncated):

| Scenario | Observed |
|---|---|
| Default (no `logout_params`) | `/logout?client_id=test-client-id&post_logout_redirect_uri=http%3A%2F%2Flocalhost%3A52894%2Foauth2callback&id_token_hint=eyJ0eXAi...` |
| Cognito rename in `[auth.testprovider]` | `/logout?client_id=test-client-id&logout_uri=http%3A%2F%2Flocalhost%3A52950%2Foauth2callback` |
| Entra-style `logout_hint = "{email}"` in `[auth]` (named-provider fallback) | `/logout?client_id=test-client-id&post_logout_redirect_uri=...&id_token_hint=eyJ0eXAi...&logout_hint=authtest%40example.com` |
| Missing claim `logout_hint = "{login_hint}", federated = true` | `/logout?client_id=test-client-id&post_logout_redirect_uri=...&id_token_hint=eyJ0eXAi...&federated=true`; server log: `Skipped logout parameter "logout_hint" because these fields are missing for the current user: "login_hint". ...` |
| Invalid table (`logout_hint = ["secret-a", "secret-b"]`) at login | No navigation; `st.exception` shows the `StreamlitAuthError` naming `[auth.testprovider]` and `"logout_hint"`, without the values |
| Invalid table at logout (server restarted with invalid secrets after login) | No provider request; landed on the app root showing "NOT LOGGED IN"; auth cookies cleared; server log: `Logging out without redirecting to the identity provider. Invalid "logout_params" in the [auth.testprovider] section ...` |

No server log contained the email claim, the ID token, or the invalid values. All
processes were stopped and the temp directory removed.

## Open issues and follow-ups

- `{login_hint}` with a present claim isn't exercised end-to-end, because the mock server
  doesn't issue `login_hint`; unit test `test_applies_provider_logout_params` covers it
  through the real route code, and e2e/manual cover the `{email}` claim path.
- The warning's fix hint ("Check which claims your identity provider includes in the ID
  token") is slightly off when the missing field is `{id_token_hint}` (no stored token).
  Rare; left as is.
- Docs repo: document `logout_params` on the auth concept page (spec checklist item).
- Telemetry for `logout_params` presence: deferred, as in the plan.
- PR bookkeeping: supersedes #16297 (close it with a pointer), closes #14601, "Related to
  #14290" (only the `logout_hint` part); mention the spec update in the PR description.
