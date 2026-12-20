# QA Report: configurable OIDC logout parameters (`logout_params`)

## Summary
- **Date:** 2026-12-20
- **Branch:** `feature/auth-logout-params-config` (HEAD `b203edee26` = `origin/develop`, feature uncommitted)
- **Code under test:** product files last modified 12:39–12:46, and they did not change during QA (13:00–13:10). Every run used the same code.
- **Total tests:** 46 browser scenarios + 4 in-process check groups + branch unit tests + branch e2e
- **Passed:** 46/46 browser scenarios; 0 failures in-process; unit tests 230 passed; `make run-e2e-test auth_test.py` 5 passed (Chromium)
- **Failed:** 0
- **Blocked:** 0

## Overall status
**PASS.** Every spec rule and example behaves as specified in a real login/logout flow
against a mock OIDC provider. There are no functional bugs. The findings are three
low-severity doc and message wording issues, plus some informational notes (see "Issues found").

## How it was tested
- `work-tmp/qa/auth-logout-params/qa_oidc_server.py`: a tunable mock IdP adapted from
  `e2e_playwright/shared/oidc_mock_server.py`. Each provider gets its own `/s/<provider>/`
  path, so its claims and `end_session_endpoint` (including a pre-set query string, or
  none at all) can be configured. The ID token audience is the `client_id` sent to
  `/auth`, so each provider has a distinct client id. Every `/logout` request's raw query
  string is recorded.
- `work-tmp/qa/auth-logout-params/qa_test.py`: starts one Streamlit server per secrets
  layout with `--global.developmentMode=false`, free ports, and the log format with levels.
  Server A runs at `--logger.level=debug`. Logins and logouts are real Chromium flows, with a
  fresh context per scenario. Evidence per scenario: the provider-side raw query, the
  `/auth/logout` 302 `Location`, the auth cookies left in the jar, the final URL, and new
  server log lines. Results are in `work-tmp/qa/auth-logout-params/run/results.json`. Logs
  and secrets for each server are in `run/`.
- `work-tmp/qa/auth-logout-params/inprocess_checks.py`: compares develop's
  `build_logout_url` (`git show HEAD:`) with the branch's, parses the docstrings with
  docutils, checks the TOML examples, and covers a few extra edge cases.
- `work-tmp/qa/auth-logout-params/render_docstrings.py`: renders the docstrings to HTML and
  takes screenshots.

## Test results

### Passed tests: defaults, placement, spec examples
| ID | Scenario | Evidence (provider-side query) |
|----|----------|--------------------------------|
| F1 | No `logout_params` anywhere | `client_id=cid-testprovider&post_logout_redirect_uri=http%3A%2F%2Flocalhost%3A57005%2Foauth2callback&id_token_hint=eyJ...`: three keys in the same order as develop, no new log lines. D3: develop vs branch `build_logout_url` gives identical output for 42 combinations of endpoint, ID token, and redirect URI, with `logout_params=None` and `{}`. |
| F2 | `[auth]`-direct provider, `logout_params = { logout_hint = "{login_hint}" }` | defaults + `logout_hint=LH-QAMARK-lh` |
| F3 | Named provider without own table, `[auth]` table `{ federated = true, fbhint = "{email}" }` | defaults + `federated=true` + `fbhint=<email>` |
| F4 | Provider `logout_params = {}` next to the `[auth]` table | defaults only; the fallback is disabled |
| F5 | Cognito example, inline table | `client_id=cid-cognito&logout_uri=<redirect_uri>` only |
| F6 | Cognito, docstring form `[auth.x.logout_params]` sub-table | same as F5 |
| F7 | Entra example, `login_hint` claim present | defaults + `logout_hint=LH-QAMARK-lh`, no warnings |
| F8 | Entra example, claim absent | defaults only. One warning: `Skipped logout parameter "logout_hint" because these fields are missing for the current user: "login_hint". ...` |
| F12 | Provider without `end_session_endpoint`, table `{ logout_hint = "{absent}" }` | provider not visited; `/auth/logout` 302 to `/`; cookies cleared; info log `No end_session_endpoint found for provider noendsession`; table never evaluated (no skip warning) |
| F13 | Override `client_id` and `post_logout_redirect_uri` | both replaced |
| F14 | Spec custom example (`returnTo`, `federated`) | `client_id`, `returnTo=<redirect_uri>`, `federated=true` |
| F17a/b | `[auth]`-direct provider plus a named provider without its own table | both send `logout_hint`: the `[auth]` table also serves as the named provider's fallback (by spec) |
| D2 | All 5 TOML blocks in the spec and the one in the `st.logout` docstring | all parse, and each gives the documented URL (Entra, Cognito, multi-provider microsoft/cognito, custom) |

### Passed tests: templating and merge rules
| ID | Scenario | Evidence |
|----|----------|----------|
| F9 | Claims named `client_id`, `post_logout_redirect_uri`, `id_token_hint` (with marker values) | `{client_id}` resolved to `cid-precedence`, `{post_logout_redirect_uri}` to the real redirect URI, and `{id_token_hint}` to the real ID token. No claim marker reached the URL. |
| E3 | No stored ID token (tokens cookie removed after login); a claim named `id_token_hint` exists | `hint` skipped with a warning naming `"id_token_hint"`; no `id_token_hint` param; the claim value is never used |
| E13 | Realistic no-token case: `WEBSOCKETS_MAX_LINE_LENGTH=1700`, so the login logs "No tokens are stored..." | `client_id` + `post_logout_redirect_uri` only; `hint` and `id_token_hint = "{id_token_hint}"` both skipped with warnings |
| F10 | `user-{sub}-end`, `{name}/{email}`, `{sub}{sub}` | substituted in place |
| F11 | Config `true`, `false`, `42`, `1.5`, `-3`, `1e100` and claims `true`, `false`, `7`, `0.25`, `0` | `fed=true&off=false&n=42&fl=1.5&neg=-3&big=1e%2B100&cf=true&cff=false&cn=7&cr=0.25&cz=0` |
| E4 | Claims `""`, `["..."]`, `{...}`, `null`, absent; `client_id = "{absent}"`; `f = "pre-{absent}-{lst}-{absent}"` | all 7 entries skipped, `client_id` default kept, `ok=fine` sent. 7 warnings; `f` lists `"absent", "lst"` once each, in order. No claim values in the warnings. |
| E5 | `{0.__class__}`, `{a.b}`, `{a[0]}`, `{email!r}`, `{email:>10}`, `{`, `}`, `{}`, `{ email }`, `%(email)s`, `{1abc}`, `{email.__class__.__mro__}`, `{__import__('os')}`, `{émail}` | all sent literally, e.g. `a=%7B0.__class__%7D`, `p=%7B__import__%28%27os%27%29%7D`. `${email}` becomes `$` + email, because `{email}` inside it is a plain placeholder (spec-consistent; see I-4). |
| E6 | `{{email}}`, `{{x}}`, `{{`, `}}` | `b={qamark-email@example.com}` (the inner placeholder substitutes); `bx` skipped with a warning for `"x"`; lone `{{` and `}}` are literal |
| E7 | Claim `Jöhn & Döe=1?#/+ %20 ✓ "q" <x>`; value `a b&c=d/é?#+%;`; key `"weird key&="` | `hint=J%C3%B6hn+%26+D%C3%B6e%3D1%3F%23%2F%2B+%2520+%E2%9C%93+%22q%22+%3Cx%3E`, `weird+key%26%3D=v+w`; everything round-trips exactly, with no raw `&`, `#`, space, or non-ASCII |
| E8 | Endpoint `/logout?keep=1&drop=1&tenant=t1&client_id=endpoint-cid&post_logout_redirect_uri=...`; table `{ drop = "", tenant = "{absent}", post_logout_redirect_uri = "" }` | `keep=1&tenant=t1&client_id=cid-endpointquery&id_token_hint=...`: `drop` is removed from the endpoint query, and `post_logout_redirect_uri` is removed from both the defaults and the endpoint. The skipped `tenant` keeps the endpoint value, with a warning. |
| E9 | Remove all three defaults | provider got an empty query (bare URL) |
| E10 | Claims `"{email}"` and `"{client_id}"` used via `{evil}` / `{evil2}` | sent as literal `{email}` / `{client_id}`, never re-expanded |
| F15 | `{is_logged_in}`, `{provider}`, `{origin}` | `a=true`, `b=cookieclaims`; `c` skipped with a warning for `"origin"` (matches `st.user`) |
| F16 | `post_logout_redirect_uri = "{post_logout_redirect_uri}?from=logout"` | extends the default value |
| E11 | Provider table `{ client_id = "", client_secret = "x", server_metadata_url = "http://bogus.invalid/x" }` | login works (Authlib registration unaffected); logout sends `client_secret`/`server_metadata_url` as plain params and drops `client_id` |
| E12 | Same kind of keys in an `[auth]`-direct table (top-level dict that `_AuthlibConfig` detects as a "provider section") | login works with the real client; logout is Cognito-style |

### Passed tests: validation and failures
| ID | Scenario | Evidence |
|----|----------|----------|
| V1–V12 | `st.login()` with an invalid applicable table: string, `""`, int, top-level array, array of tables, array value, nested inline table, nested sub-table, date, datetime, local time, invalid `[auth]` fallback | Each shows `StreamlitAuthError: Invalid "logout_params" in the [auth.<p>] section of .streamlit/secrets.toml: <it is not a table / the value of "hint" is not a string, number, or boolean>. Expected ... logout_params = { logout_hint = "{login_hint}" }` (V10 names `[auth] section` and `"fb"`). No values appear in the message or the server log (checked for `INVALIDVAL`, `2031`, `04:05:06`, `31337`). The provider is never contacted and the URL stays on the app. Screenshots: `shots/V2-arr-login-error.png`, `shots/V10-fallbackbad-login-error.png`. |
| V13 | Valid own table next to an invalid `[auth]` table | login and logout work, `okparam=1`, no errors |
| V14 | Provider table edited to an invalid one after login (live, via the secrets poll watcher) | provider not visited; `ERROR ... Logging out without redirecting to the identity provider. Invalid "logout_params" in the [auth.edita] section ... the value of "x" ...`; 302 to `/`; no auth cookies left; "NOT LOGGED IN" at the app root (`shots/V14-edita-local-logout.png`) |
| V15 | `[auth]` fallback edited to an invalid one after login | same as V14, naming `[auth] section` and `"y"` |
| V16 | Edited to another valid table after login | the new value (`x=after`) is used, so the table is read at logout time |
| S1 | Leak scan of every server log (Server A at debug level) for email, name, sub, and `login_hint` markers, list/table claim markers, same-named claim markers, `eyJ` (JWT), the access token, the cookie secret, `INVALIDVAL`, special-character claims | zero hits |

### Passed tests: docs
| ID | Scenario | Evidence |
|----|----------|----------|
| D1 | `st.login` / `st.logout` docstrings parsed with docutils (custom `code-block`/`output` directives) | 0 RST warnings, same as develop. The `\|st.logout\|_` link has a target. Rendered screenshots: `shots/docstring-logout.png` and `shots/docstring-login.png`. They read well: the bullets, the inline table and the sub-table TOML example all display correctly. |
| — | Skill reference `references/authentication.md` | one accurate paragraph; points to the `st.logout` reference |

### Failed tests
None.

### Blocked tests
None. Not re-run: Firefox/WebKit (the feature is backend only; the implementer's notes
record 9/9 e2e passes across 3 browsers).

## Issues found

### I-1: `st.logout` docstring under-specifies a few rules users will hit by trial and error
- **Severity:** Low (docs)
- **Test IDs:** E4, E6, V1–V15
- **Description:** "If a field is missing, Streamlit skips the parameter and logs a warning"
  could be read as "the parameter isn't sent". In fact a same-named default is kept (E4:
  `client_id = "{absent}"` still sends the default `client_id`; `id_token_hint = "{x}"`
  still sends the token). The docstring also doesn't mention three things:
  - Placeholders are plain names only, and there is no escape for literal braces: `{{email}}` becomes `{value}` (E6).
  - `st.login()` raises for an invalid table.
  - An invalid table at logout makes Streamlit log out locally only, without visiting the provider.
- **Steps to reproduce:** set `[auth.p] logout_params = { client_id = "{nope}" }`, log in, log out. Then read the docstring.
- **Expected:** the docstring says a same-named default keeps its value.
- **Actual:** "skips the parameter" leaves this ambiguous.
- **Suggestion:** change the bullet to "...Streamlit skips that entry, keeps any default with the same name, and logs a warning." Optionally add one sentence that `st.login()` rejects an invalid table.

### I-2: In-app error example renders as prose; message says "strings" only
- **Severity:** Low (cosmetic)
- **Test IDs:** V1–V12
- **Description:** The `StreamlitAuthError` text is rendered as Markdown in the app. The
  example `logout_params = { logout_hint = "{login_hint}" }` isn't in backticks, so it
  wraps as prose and breaks between `"` and `{login_hint}"` (`shots/V2-arr-login-error.png`).
  In the same message, `` `.streamlit/secrets.toml` `` is in backticks and renders as code.
  The message also says "maps query parameter names to strings", but numbers and booleans
  are accepted.
- **Steps to reproduce:** `[auth.p] logout_params = { hint = ["a"] }`, then call `st.login("p")`.
- **Suggestion:** wrap `_LOGOUT_PARAMS_EXAMPLE` in backticks in `_invalid_logout_params_error`, and optionally say "strings, numbers, or booleans".

### I-3: Skip warning blames ID-token claims when `{id_token_hint}` is missing
- **Severity:** Low (wording; already listed in the implementation notes)
- **Test IDs:** E3, E13
- **Description:** When no ID token is stored (the Cookie budget dropped it, or the tokens
  cookie is missing), the warning ends with "Check which claims your identity provider
  includes in the ID token." That advice is misleading: `id_token_hint` isn't a claim, and
  the cause is the tokens cookie. In E13, the login already logged "No tokens are stored
  for this login...", which helps.
- **Steps to reproduce:** set `logout_params = { id_token_hint = "{id_token_hint}" }`. Start
  with `WEBSOCKETS_MAX_LINE_LENGTH=1700`, log in, log out.
- **Suggestion:** give `{id_token_hint}` (and the other computed names) their own hint, or drop the claim hint when only computed fields are missing.

### I-4 (informational / open question): `{{name}}` and `${name}` are not escapes
- **Test IDs:** E5, E6
- **Description:** The QA brief lists `{{x}}` as "sent literally". As implemented, and as the
  spec words it ("a placeholder is a plain name"), `{{email}}` contains the placeholder
  `{email}` and becomes `{alice@example.com}`. `{{x}}` with `x` missing is skipped with a
  warning. `${email}` becomes `$alice@example.com`. Only braces that don't form a plain name
  (`{0.__class__}`, `{a.b}`, `{email!r}`, `{}`, `{{`) are literal. No value can send the
  literal text `{email}`.
- **Impact:** This is spec-conformant and safe, since nothing is ever evaluated. It matters
  only if a provider needs literal `{name}` text, which is unlikely.
- **Decision needed:** keep it as is, or document "no escaping".

### I-5 (informational): smaller observations
- **Number formatting:** numbers use Python `str()`: `1e100` → `1e+100`, `0.0` → `0.0`, `inf`/`nan` → `inf`/`nan`, hex `0x1F` → `31`. This is unlikely to matter.
- **Mixed setup:** when the default provider is configured directly in `[auth]`, its table is also the fallback for named providers without their own (F17b). This is by spec; `logout_params = {}` on the named provider opts out.
- **No `end_session_endpoint`:** with an invalid table at logout and a provider that has no `end_session_endpoint`, no error is logged. The endpoint check returns first and only the info log appears. The outcome (local logout) is identical. This was established by reading the code and the F12 flow.
- **Plain params:** table keys such as `client_secret` are sent as ordinary query params (E11). That is the author's config and is not a leak path Streamlit adds.

### Pre-existing (not caused by this branch)
- **Warning after every provider logout:** every RP-initiated logout that returns to
  `/oauth2callback` (the default `post_logout_redirect_uri`, and Cognito's `logout_uri`) logs
  `WARNING ... Missing provider for OAuth callback; this often indicates a stale or replayed
  callback`. This showed up in F1, where the default config is identical to develop.
  The callback route is untouched by the diff. It is noise for developers reading logs
  after normal logouts.

## Recommendations
- Apply the one-sentence docstring fix (I-1) and wrap the error example in backticks (I-2). Both are cheap.
- Optionally refine the `{id_token_hint}` warning (I-3).
- Decide whether to document "no brace escaping" (I-4). No code change is needed.
- Consider a follow-up to silence or soften the post-logout callback warning (pre-existing).

## Notes
- **Environment:** Chromium (Playwright 1.64.1), Authlib 1.9.11, free ports, built frontend.
  All servers, mock IdPs and browsers I started were stopped (`pgrep` found none left).
  No product code was modified and nothing was committed.
- **Artifacts:** everything is in `work-tmp/qa/auth-logout-params/` (local only; the scripts, logs, and screenshots referenced in this report are not uploaded):
  - Scripts: `test_app.py`, `qa_oidc_server.py`, `qa_test.py`, `inprocess_checks.py`, `render_docstrings.py`
  - Test plan: `test-plan.md`
  - Results and logs: `run/results.json`, `qa_run.log`, `e2e-auth.log`
  - Screenshots: `shots/`
  - Develop baselines: `develop_*.py` (from `git show HEAD:`)
- **Harness corrections:** two expectations in my harness were wrong on the first run and were fixed before the final run:
  - a URL comparison bug made V1–V12 look like failures;
  - E5 expected `${email}` to be literal.

  The final run is 46/46.
