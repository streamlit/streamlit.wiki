# QA Report: Keep OIDC auth cookies under header limits (PR #17114)

## Summary

- **Date:** 2026-12-18
- **Branch:** `lukasmasuch/implementing-bug-fix-v2` (HEAD `6434a4bc3b`)
- **Issues:** #16569 (login hangs with large IdP tokens), #14290 (1.53 login regressions; logout account picker out of scope)
- **Total scenarios:** 33 in Chromium (F1–F17, E1–E12, and the develop-nightly baselines B1–B4), plus 10 of them repeated in Firefox and 10 in WebKit, plus a 4-version websockets matrix
- **Passed:** 31 of the 33 Chromium scenarios (for B1–B4, "pass" means the nightly showed the expected pre-fix behavior), and all 20 Firefox/WebKit reruns
- **Failed:** 1 in the websockets matrix (websockets 12 with `WEBSOCKETS_MAX_LINE_LENGTH` set)
- **Residual risk / by design:** 2 (E8: cookies from other apps on the same host; E4: users already stuck on an older version)
- **Blocked:** 0

## Overall status

**PASS, with one Medium issue.** Each of the 8 requested scenarios works as described, in Chromium, Firefox and WebKit. The develop nightly (`streamlit-nightly==1.68.1.dev20261217`) shows the original bug on the same inputs: the app sticks on the loading skeleton because the WebSocket handshake gets 431. The branch connects every time. One gap: on websockets 12.x, which `lib/pyproject.toml` still allows, setting `WEBSOCKETS_MAX_LINE_LENGTH` brings the hang back. The new warnings tell users to set exactly that variable.

## Setup

- Mock IdP: `qa/qa_oidc_server.py` is a copy of `e2e_playwright/shared/oidc_mock_server.py`. `/_qa/config` sets the group count, the group style (Entra-like random GUIDs, compressible `authentik-group-NNN`, or non-ASCII), a JWT or opaque access token, and IdP failure. It also records whether each `/logout` request carried an `id_token_hint`.
- App: `qa/qa_app.py` is `e2e_playwright/auth.py` plus the Cookie header length that the server saw on the WebSocket handshake (`st.context.headers`), the auth cookie names, the group count and the token keys and lengths.
- Servers ran the branch with the built frontend: `.venv/bin/streamlit run ... --global.developmentMode=false`, default `logger.level` (info), and a message format that shows the log level.

| Server | Port | Config |
|---|---|---|
| S1 | 8791 | `expose_tokens = ["id", "access"]` |
| S2 | 8792 | no `expose_tokens` (default config) |
| S3 | 8793 | `["id", "access"]` + `WEBSOCKETS_MAX_LINE_LENGTH=16384` |
| S4 | 8794 | `expose_tokens = "id"` + `logger.level=debug` |
| S5 | 8796 | `["id", "access"]` + `server.baseUrlPath=qa` |
| N1 | 8795 | develop nightly `1.68.1.dev20261217`, `["id", "access"]` |

- Evidence collected for every step:
  - The browser cookie jar, decoded with the cookie secret. This shows `json`, `z:` or `chunks-N` and the stored token keys.
  - The Cookie line length: `"Cookie: " + header + CRLF`. The websockets library rejects a line longer than 8192 bytes.
  - The WebSocket handshake status, from CDP.
  - Browser console 431/400 errors.
  - The callback's Set-Cookie headers.
  - The server log slice for each scenario.
- Harness: `qa/qa_harness.py [IDs]` with `QA_BROWSER=firefox|webkit`. `qa/summarize.py` prints the results, and the raw JSON is in `qa/results/<ID>[_browser].json`. Server logs are in `qa/logs/`; the first full run is kept in `qa/logs/run1/`.
- Another session edited the product files in the working tree during QA: `auth_util.py` and `starlette_auth_routes.py` from 12:52:55, `user_info.py` and tests later. Those edits change warning wording and docstrings, plus one behavior-neutral condition. Everything except E10, E11, E12 and the websockets matrix ran before 12:52:55, so on exact HEAD. Results on the edited tree match HEAD except for the warning text. The edited `_get_cookie_header_limit` is unchanged, so Issue 1 still applies.

## Test results

Abbreviations: "line" is the Cookie line length in bytes; "WS" is the WebSocket handshake status.

### Passed tests

| ID | Scenario (requested #) | Evidence |
|----|----------|-------|
| F1 | Normal login/logout, S1 (#1, #7) | Login: 2 auth cookies, both plain JSON; tokens cookie keys `access_token`, `id_token`; `TOKEN_KEYS=access,id`; WS 101; line 1296. Logout: 0 auth cookies; IdP `/logout` got `id_token_hint` (704 B). `qa/f1_logged_in.png`, `qa/f1_logged_out.png` |
| F2 | Default config, S2 (#1) | `st.user.tokens` empty; tokens cookie holds only `id_token` (no access token stored); logout still sends `id_token_hint`. `qa/f2_default_config.png` |
| F3 | `expose_tokens = "id"`, S4 (#1) | `TOKEN_KEYS=id`; tokens cookie `['id_token']` only |
| F4 | 700 compressible groups + JWT access, S1 (#2) | Logged in, `GROUP_COUNT=700`, `TOKEN_KEYS=access,id` (each token about 22 KB). Only 2 auth cookies: identity 2570 B, tokens cookie 3686 B with a `z:` payload. Line 6340, WS 101, no console errors. Firefox line 6406, WebKit 6446, both connected. `qa/f4_large_tokens.png` |
| F5 | 100 GUID groups, default config, S2 (#3) | Identity 3399 B; tokens cookie deleted; WS 101; line 3481. One warning, ending "Cookie '_streamlit_user_tokens' needs 5063 bytes ..., but only 4279 bytes are available". Logout without `id_token_hint`, as the warning says. `qa/f5_guid100_default.png` |
| F6 | 100 GUID groups + JWT access, S1 (#3) | WS 101, line 3482, logged in, `TOKEN_KEYS=-`. Logs "access token isn't stored" (5614 vs 4278 B) and then "No tokens are stored" (5065 vs 4278 B). `qa/f6_guid100_expose.png` |
| F7 | 80 GUID groups + JWT access, S1 (#3) | Falls back to the ID token only (`TOKEN_KEYS=id`); tokens cookie is `chunks-2` with `z:` chunks; line 7327; WS 101; one warning (4947 vs 4876 B). Also passes in Firefox and WebKit. `qa/f7_guid80_id_only.png` |
| F8 | 400 GUID groups, S1 (#4) | Callback redirects to `/`; `NOT LOGGED IN`; 0 auth cookies (callback deletes `_streamlit_user`, `_streamlit_user_tokens` and `_streamlit_session`); WS 101; reload works. Exactly one WARNING line and no traceback: "Login with provider 'testprovider' failed: Cookie '_streamlit_user' needs 12387 bytes of the Cookie request header, but only 7680 bytes are available. Reduce the claims ... (WEBSOCKETS_MAX_LINE_LENGTH)." Same result in Firefox and WebKit. `qa/f8_oversized_identity.png` |
| F9 | Logged in, then re-login with 250 groups, S1 (#4) | The previous valid session is cleared (0 auth cookies), `NOT LOGGED IN`, one warning (7915 vs 7680 B). `qa/f9_relogin_oversized.png` |
| F10 | 150 groups (identity chunked) then 0 groups, same browser, S1 (#5) | First login: `_streamlit_user` (`chunks-2`) + `_1` + `_2`, line 5166. Second login: the callback deletes `_streamlit_user_1` and `_2`; jar holds only `_streamlit_user` and `_streamlit_user_tokens`; line 1303. Firefox and WebKit identical. `qa/f10_relogin_small.png` |
| F11 | Both families chunked on the 16 KiB budget, then small, then large, then logout, S3 (#5, #7) | 6 auth cookies (line 12975) become 2 (line 1301) after the small re-login: `_streamlit_user_1/2` and `_streamlit_user_tokens_1/2` deleted. Logout after the second large login leaves 0 auth cookies. Firefox and WebKit identical. `qa/f11_both_chunked.png`, `qa/f11_logout.png` |
| F12 | Leftover chunks injected to mimic a pre-fix version (`_streamlit_user_1..3`, `_streamlit_user_tokens_1..2`) (#5) | Re-login deletes all 5 numeric chunks. The non-numeric `_streamlit_user_extra` is kept, as intended |
| F13 | `WEBSOCKETS_MAX_LINE_LENGTH=16384`, S3 (#6) | The F6 input (100 GUID + JWT), which drops both tokens on S1, keeps both here (`TOKEN_KEYS=access,id`). Line **9236**, above 8192, and WS 101. With 200 groups: ID token only, line 15949, WS 101. Firefox and WebKit identical. `qa/f13_envvar_16k.png` |
| F14 | Logout after a chunked identity, S1 (#7) | Identity `chunks-2`, then logout leaves 0 auth cookies |
| F15 | Log level (#8) | 0 "Split cookie" lines on S1, S2, S3 and S5 at the default info level, although S1 split cookies several times (F10, F14, F16, E8). S4 at debug logs `DEBUG streamlit.auth_util: Split cookie '_streamlit_user' into 2 chunks`. The nightly logs it at INFO ("into 16 chunks", "into 6 chunks", ...) |
| F16 | Chunked re-login (150 then 160 groups), S1 | The same response deletes and re-sets `_streamlit_user_1/2`; the new values survive (decoded, `GROUP_COUNT=160` after reload) in Chromium, Firefox and WebKit |
| F17 | Both families chunked re-login, S3 | Same as F16 for all 4 chunk cookies, in all three engines |
| E1 | Pre-fix uncompressed chunked cookie (`chunks-2` + raw JSON chunks) | Still decoded: logged in, `GROUP_COUNT=250`, tokens readable. All three engines. `qa/e1_legacy_chunked_cookie.png` |
| E2 | Validly signed but corrupt `z:` payload | `NOT LOGGED IN`, one WARNING "Failed to decompress payload for cookie '_streamlit_user'", no traceback. The next login overwrites the cookie and works |
| E3 | IdP returns `error=access_denied` | Redirect home, logged out. ERROR "Error during authentication: access_denied", the same as before the branch |
| E5 | `server.baseUrlPath=qa` | Chunks at `/qa` are removed on re-login (deletions at `/qa` and the legacy root path) and on logout |
| E6 | `WEBSOCKETS_MAX_LINE_LENGTH=1000` / `abc` | `1000`: the identity still fits (budget 488 B), both token fallbacks log warnings, the app connects. `abc`: the server fails to start inside `websockets.http11` (`int('abc')`), before any Streamlit code runs. This is third-party behavior, not branch-specific |
| E7 | About 700 B of unrelated cookies + F7-sized login | Connects (line 7986) |
| E9 | Login left pending in another tab (`_streamlit_session` 615 B) | The other tab's callback deletes `_streamlit_session`; the line stays 7430; WS 101 |
| E10 | Logout with a compressed, chunked tokens cookie (F7 setup) | IdP gets `id_token_hint` (4987 B), so logout decompresses and joins the chunks correctly |
| E11 | 300 non-ASCII groups (`Gruppe-Ünïcødé-299-東京-🚀`) + JWT, S3 | Round-trips intact: `LAST_GROUP` shows the exact string. `qa/e11_unicode_claims.png` |
| E12 | Small login with tokens, then a login that drops tokens | The old tokens cookie is deleted; `st.user.tokens` is empty and holds no stale access token |
| B1 | Nightly: small login and logout | Works, as a baseline |
| B2 | Nightly: F4 input | **Stuck on the skeleton**: 18 auth cookies, line 12660, 9 handshake attempts all fail with 431, INFO "Split cookie ... into 16 chunks". `qa/b2_nightly_large_tokens.png` |
| B3 | Nightly: F6 input | **Stuck**: 7 auth cookies, line 14062, 431. `qa/b3_nightly_guid100.png` |
| B4 | Nightly: F8 input | **Stuck**: 17 auth cookies, line 31407, 431. The branch instead fails the login cleanly |

### Failed tests

| ID | Scenario | Issue | Screenshot |
|----|----------|-------|------------|
| WS | `WEBSOCKETS_MAX_LINE_LENGTH=16384` on websockets 12.0 | Streamlit writes cookies for a 15.8 KB budget, but websockets 12 ignores the variable and rejects lines over 8192 with HTTP 400. The app hangs on the loading skeleton | `qa/ws12_0_login_16k.png` |

### Residual risk (by design, documented)

| ID | Scenario | Observation | Screenshot |
|----|----------|-------------|------------|
| E8 | Login with 225 groups (identity only, 7.4 KB) + 1 KB of unrelated cookies on the host | Without the extra cookies: line 7445, connects. With them: line 8493, 431, stuck, and the server logs nothing | `qa/e8_foreign_cookies_stuck.png` |
| E4 | Upgrade path: 10 orphaned chunk cookies of about 900 B each, left by an older version | Stuck (431). Re-login on the branch cannot help because the app never connects, so the login button never renders. Visiting `/auth/logout` clears them and the app loads | `qa/e4_stuck_with_orphans.png` |

## Issues found

### Issue 1: `WEBSOCKETS_MAX_LINE_LENGTH` is trusted on websockets 12.x, which ignores it

- **Severity:** Medium. The trigger is narrow, but the failure is the exact silent hang this PR fixes, and the new warnings tell users to set this variable.
- **Test ID:** WS (`qa/ws_version_check.py`, results in `qa/results/WS_versions.json`)
- **Description:** `_get_cookie_header_limit()` reads `int(os.environ.get("WEBSOCKETS_MAX_LINE_LENGTH", "8192"))` whatever the websockets version. `lib/pyproject.toml` allows `websockets>=12.0.0,<18`. websockets 12.0 hardcodes `MAX_LINE = 8192` in both `websockets.http11` and `websockets.legacy.http`, and has no `MAX_LINE_LENGTH` or env support. Handshake probes with the variable set to 16384:

  | websockets | 8100 B | 8300 B | 12000 B | 16300 B | 16500 B | Browser login (line about 9.2 KB) |
  |---|---|---|---|---|---|---|
  | 12.0 | 101 | **400** | **400** | **400** | 400 | **stuck**, console "Unexpected response code: 400" |
  | 13.1 | 101 | 101 | 101 | 101 | 400 | connects, tokens id+access |
  | 16.0 | 101 | 101 | 101 | 101 | 400 | connects |
  | 17.4 (locked) | 101 | 101 | 101 | 101 | 431 | connects |

- **Steps to reproduce:**
  1. Start the mock IdP: `uv run python work-tmp/bug-14290/qa/qa_oidc_server.py --port 9791`.
  2. Start the branch server on websockets 12: `env WEBSOCKETS_MAX_LINE_LENGTH=16384 uv run --with websockets==12.0 streamlit run work-tmp/bug-14290/qa/qa_app.py --global.developmentMode=false --server.port 8799 --secrets.files work-tmp/bug-14290/qa/secrets_WS12_0.toml`.
  3. Configure the IdP: `curl 'http://localhost:9791/_qa/config?groups=100&access=jwt'`.
  4. Open the app and click TEST LOGIN.
- **Expected:** The app connects, as it does on websockets 13 and later, or Streamlit keeps the 8192 budget because the variable has no effect.
- **Actual:** The auth cookies total about 9.2 KB. The handshake gets 400 on every retry, the app stays on the skeleton, and the server logs nothing.
- **Suggested fix:** Read the limit from websockets itself: `getattr(websockets.http11, "MAX_LINE_LENGTH", 8192)`, where websockets 13+ already applies the env var. Alternatively, raise the floor to `websockets>=13`. The in-progress working-tree edit only adds "websockets 13+" to the warning text.

### Issue 2 (residual, Low): the 512 B reserve is fixed, so other cookies on the host can still cause the hang

- **Severity:** Low (by design, but silent).
- **Test ID:** E8
- **Description:** The auth cookies may use 7680 B. That leaves about 430 B of real slack for everything else on the host after `Cookie: `, CRLF, `_streamlit_xsrf` and the separators. Analytics cookies, a corporate SSO or proxy cookie, or another app on the same host plus port-agnostic `localhost` easily exceed that. The result is the original symptom with no server log line.
- **Steps to reproduce:**
  1. Start the S1 setup.
  2. Add a 1 KB cookie for `localhost`.
  3. Log in with 225 GUID groups.
- **Expected:** The app connects, or Streamlit logs why it cannot.
- **Actual:** Line 8493, 431, stuck.
- **Suggestion (optional):** The `/oauth2callback` request carries the other cookies on the host. The callback could subtract their measured size from the budget, using the larger of the measured size and the 512 B reserve. At minimum, document the reserve.

### Issue 3 (pre-existing, Low): users already stuck on an older version stay stuck after upgrading

- **Severity:** Low (upgrade path; affects release notes and docs).
- **Test ID:** E4
- **Description:** The leftover-chunk cleanup runs only in the login callback. A browser that already holds more than 8 KB of auth cookies from 1.53–1.68 never connects, so it cannot trigger `st.login`. The user must visit `<app>/auth/logout`, which clears every chunk (verified), or clear their cookies.
- **Suggestion:** Add a line to the release notes and the `st.login` troubleshooting docs: "If the app hangs on the loading screen after login, open `/auth/logout` once."

### Issue 4 (UX nits, Low)

- When neither token fits, one login logs two warnings: "The access token isn't stored ..." and then "No tokens are stored ...". F6, F10, F14 and E5 all show this. The second supersedes the first; logging only the final outcome would be cleaner.
- A failed oversized login (F8) gives the end user no feedback: the login button bounces back to the logged-out page. Only the server log explains why. This is by design, but worth a docs note.
- On HEAD the remedy text names `WEBSOCKETS_MAX_LINE_LENGTH` without saying that it is an environment variable. The working-tree rewording keeps that.

## Notes

- **Pre-existing, out of scope:** every RP-initiated logout logs `WARNING ... Missing provider for OAuth callback; this often indicates a stale or replayed callback`. The IdP redirects back to `/oauth2callback` without `state`. The nightly does the same (B1). It is log noise in the spirit of #14290's INFO complaint.
- **Response headers:** the callback's Set-Cookie headers now total at most about 7.7 KB at the default budget (E8: 7697 B), against 13.5–32 KB on develop (B2: 13520 B, B4: 32173 B). They still exceed nginx's 4 KiB `proxy_buffer_size` default on some platforms, which is the pre-existing proxy concern from the plan.
- **Code comment:** the constant comment says "each login still pending in another tab adds about 1 KB". In E9 the pending `_streamlit_session` (615 B) was deleted by the other tab's callback, so it did not add to the header.
- **itsdangerous compression:** `URLSafeTimedSerializer` already zlib-compresses each signed value. Identity cookies under 4 KiB stay plain JSON even for 700 groups (F4: 2570 B). Streamlit's own `z:` compression matters for the chunked case, as the docstring says.
- **Not run:** the repo's Python unit tests and `e2e_playwright/auth_test.py`. CI runs them, and the other session was editing them during QA.
- All QA servers (ports 8791–8799, 9791) were stopped. No tracked files were modified by QA. The tracked files that show as modified were edited by another session.

## Artifacts

All in `work-tmp/bug-14290/qa/`:

- `test-plan.md`
- `qa_app.py`, `qa_oidc_server.py`, `qa_harness.py`, `summarize.py`, `e6_check.py`, `ws_version_check.py`, `calc_sizes.py`
- `results/*.json`, `logs/` (`logs/run1/` keeps the first full run)
- `*.png` screenshots; the `_firefox` and `_webkit` suffixes mark engine reruns
