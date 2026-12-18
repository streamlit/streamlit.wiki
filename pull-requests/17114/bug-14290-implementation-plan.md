# Bug #14290: implementation plan (Phase 1)

Issue: https://github.com/streamlit/streamlit/issues/14290, "Regression in
`st.login()` / `st.logout()` Behavior Since Streamlit 1.53". Labels: P3,
`status:confirmed`, `status:needs-product-approval`.

## TL;DR

- **Reproduces on develop** (`e2e2bb2513`, 1.68.0). Orphaned chunk cookies are
  never cleared when a later login writes fewer chunks. This affects both
  `_streamlit_user_<n>` and `_streamlit_user_tokens_<n>`. The default config
  stores the access token, and every login that chunks logs
  `Split cookie ... into N chunks` at INFO.
- **The fix already exists in open PR #17114** ("[fix] Keep OIDC auth cookies
  under header limits", by lukasmasuch, closes #16569). It is AI-approved, its
  CI was green (42 pass) at its last push on 2026-09-28, and it merges cleanly
  into develop today (`git merge-tree` reports no conflicts). Since the PR's
  merge base, develop changed only an import line in `auth_util.py` and nothing
  in `starlette_auth_routes.py`. I loaded the PR's two library files over
  develop and ran the same repro. With them, orphaned chunks are cleared for
  both cookie families, and the default config no longer stores the access
  token. #15420 does not cover this, and neither does anything merged since.
  A reporter of #16569 (LarsK1) asked for an ETA on 2026-11-16.
- **Recommendation: do not open a new PR.** Finish #17114 instead:
  1. Merge develop into it.
  2. Lower the per-login `Split cookie` log from INFO to DEBUG. #17114 keeps it
     at INFO.
  3. Add `Closes #14290` next to `Closes #16569`.
  4. Close #14331 as superseded, because #17114 contains the same
     `get_tokens_to_store()`.

  A fallback narrow PR is described below, for the case where #17114 is blocked
  on its access-token opt-in.
- **New finding (out of scope, report it):** Streamlit's own server rejects the
  WebSocket handshake with **431** once the `Cookie` header line exceeds about
  8 KB, even with no proxy in front. Plain HTTP requests still pass. The app
  then sits at the loading screen, and the server logs nothing. This is the
  likely cause of the "hangs on the loading page forever" reports (#14290
  comment by maximpavliv, and #16569). It is a third-party default, and users
  can raise it with the `WEBSOCKETS_MAX_LINE_LENGTH` environment variable
  (verified below). That belongs in a docs note.

## Repro

All scripts and their output are in `work-tmp/bug-14290/`. Run them from the
repo root. The worktree needed Python protos first (gitignored):
`uv run --no-project --with grpcio-tools==1.78.0 python -m grpc_tools.protoc --proto_path=proto --python_out=lib --plugin=protoc-gen-mypy=.venv/bin/protoc-gen-mypy --mypy_out=lib proto/streamlit/proto/*.proto`.

### 1. Orphaned chunks, default token cookie, and log level (TestClient, real routes)

`uv run python work-tmp/bug-14290/repro_orphaned_chunks.py`. The output is
`repro_output_develop.txt`.

The script uses the real `create_auth_routes("")`, `SessionMiddleware` and the
itsdangerous signer, plus a `/echo` route that reports the Cookie header the
server receives. Only `_create_oauth_client` (the token exchange),
`_get_provider_by_state` and `_get_origin_from_secrets` are patched, the same
way the unit tests patch them. Every login in a scenario uses the same cookie
jar.

Observed on develop:

```
Scenario A: 400 groups -> 1 group
  after login 1: 12 auth cookies, Cookie header 21506 B
  after login 2: 12 auth cookies, Cookie header 21710 B   <- grows
    orphaned identity chunks: _streamlit_user_1 .. _streamlit_user_10
    cookies deleted by login 2 response: []
  control: after /auth/logout -> 0 cookies (logout already clears all siblings)
Scenario A2: 90 groups -> 1 group
  after login 1: 5 cookies, 5133 B;  after login 2: 5 cookies, 5336 B
    orphaned identity chunks: _streamlit_user_1 .. _3
Scenario B: ~10 KB of tokens -> ~600 B of tokens
  after login 1: 6 cookies, 10825 B; after login 2: 6 cookies, 11516 B
    orphaned tokens chunks: _streamlit_user_tokens_1 .. _4
Scenario C: default config, get_expose_tokens_config() == []
    _streamlit_user_tokens payload: {'id_token': 1500, 'access_token': 2400}
    tokens cookie(s) in Cookie header: 4262 B (main + 2 chunks)
    INFO: Split cookie '_streamlit_user_tokens' into 2 chunks   <- the reporter's log line
```

The WebSocket-side reader (`starlette_websocket._get_signed_cookie_with_chunks`)
still decodes the correct current payload when orphans are present. The bug
only inflates the header. Reads stay correct.

The same repro with PR #17114's `auth_util.py` and `starlette_auth_routes.py`
swapped in (`uv run python work-tmp/bug-14290/run_repro_with_pr17114.py
[--expose-access]`; the worktree is not modified):

```
A2: after login 2 -> 1 cookie, 270 B, no orphans
B : after login 2 -> 2 cookies, 628 B (955 B with expose access), no orphans
C : payload {'id_token': 1500}, single cookie, 1647 B, no split
A : the 400-group login now fails fast. The callback logs a warning and
    redirects without auth cookies, instead of writing 21 KB of cookies.
```

One caveat: scenario A's first login is too large for #17114's guard, so it
never reaches the orphan state there. A2 covers identity-chunk cleanup instead.

### 2. Streamlit's own server: Cookie header limit on the WebSocket handshake

1. Start the server:
   `uv run streamlit run work-tmp/bug-14290/app.py --server.headless true --global.developmentMode=false --server.port 8597`.
2. Run `uv run python work-tmp/bug-14290/probe_ws_cookie_limit.py 8597`. The
   output is `probe_output_develop.txt`.

```
Cookie line   8188 B | HTTP GET: 200 OK | WS upgrade: 101 Switching Protocols
Cookie line   8208 B | HTTP GET: 200 OK | WS upgrade: 431 Request Header Fields Too Large
Cookie line  21508 B | HTTP GET: 200 OK | WS upgrade: 431 Request Header Fields Too Large
```

The server log shows nothing for the 431s. Restarting the server with
`env WEBSOCKETS_MAX_LINE_LENGTH=65536 ...` raises the limit: everything up to
33 KB returns 101 (`probe_output_envvar.txt`).

This happens because `starlette_server.py:256` passes `"ws": "auto"` to
uvicorn. Uvicorn then uses `WebSocketsSansIOProtocol`, which parses the
handshake with `websockets.http11`, where
`MAX_LINE_LENGTH = int(os.environ.get("WEBSOCKETS_MAX_LINE_LENGTH", "8192"))`.
The HTTP path (httptools) has no such limit. So the OAuth callback succeeds and
the page loads, but the app never connects.

## Root causes (develop)

1. **Surplus chunks are never deleted on re-login.**
   - `lib/streamlit/web/server/starlette/starlette_auth_routes.py:164-192`:
     `_set_auth_cookie` writes the new cookie family but does not delete
     numbered siblings in the request that the new write does not overwrite.
   - `lib/streamlit/auth_util.py:547-557`: `_set_split_cookie` writes the main
     cookie as `chunks-N` plus `_1.._N`. Writes that do not chunk
     (`auth_util.py:472-473`) overwrite only the main cookie.
   - The only sibling scan, `_clear_single_auth_cookie_and_chunks`
     (`starlette_auth_routes.py:273-293`), runs on logout
     (`starlette_auth_routes.py:555`), after a failed token exchange (`:606`),
     and through `_clear_invalid_auth_cookies` (`:315-325`). That last path
     fires only when signature validation fails. Orphans carry a valid
     signature, so they survive. #15420 (`45257cad10`) added exactly this
     invalid/legacy cleanup. `test_login_preserves_chunk_cookies_for_valid_cookie`
     preserves siblings of a valid cookie on `/auth/login` by design.
   - `get_cookie_with_chunks` (`auth_util.py:569-614`) reads only `_1.._N`, so
     the surplus cookies are dead weight. They stay for their own 30-day
     Max-Age (`starlette_server_config.py:34`) and are sent on every request,
     including the WebSocket upgrade.
   - The bug came with chunking itself, in #12044 (`4d13e8348b`, first released
     in 1.53.0). `starlette_auth_routes.py` is unchanged since 1.61.1.
     `auth_util.py` differs only by `timezone.utc` → `UTC`. The commenter's
     claim holds in substance.
2. **The default config persists the access token.**
   `starlette_auth_routes.py:617` stores
   `{k: token[k] for k in ["id_token", "access_token"] if k in token}` no matter
   what `expose_tokens` says. `starlette_websocket.py:486-500` then filters
   what reaches `st.user.tokens`. Nothing internal reads the access token. The
   ID token is used for `id_token_hint` on logout
   (`starlette_auth_routes.py:493-501`). Refresh tokens are not stored.
3. **Log noise.** `auth_util.py:559-563` logs `Split cookie '%s' into %d chunks`
   at INFO on every login that chunks. `logger.level` defaults to `"info"` in
   non-dev installs (`config.py:499-508`), so production consoles show it. The
   line just above (`:461`) already logs the same event at DEBUG.
4. **Header-size ceilings, outside Streamlit's control apart from what it
   writes.** These are nginx ingress defaults
   (`large_client_header_buffers`, `proxy_buffer_size`) and the websockets
   8192-byte header line limit (finding 2 above).

Minor, while there: the `_get_signed_cookie_with_chunks` docstring at
`starlette_websocket.py:250` names the chunks `_streamlit_user__1` (double
underscore). The real names are `_streamlit_user_1`.

## Scope

### In (via #17114, recommended)

- Clear surplus `_streamlit_user_<n>` and `_streamlit_user_tokens_<n>` siblings
  whenever the callback writes fresh auth cookies. #17114 already does this, in
  `_set_auth_cookie` + `_clear_cookie_chunk_siblings`.
- Lower `Split cookie ...` from INFO to DEBUG in `auth_util.py`. This is the
  one-line addition to #17114.
- Store the access token only when `expose_tokens` includes `"access"`. #17114
  already does this.
- Link #14290 from #17114 (`Closes #14290`), and close #14331.

### Out

- **Part 2 (the logout account picker on Entra).** It works as designed for
  RP-initiated logout. The merged spec `specs/2026-05-18-auth-logout-config/`
  and open feature PR #16297 (`[auth].logout_params`) cover it; draft #14868
  is older. Do not duplicate them.
- **Header-size limits in general.** Claim values account for 98% of the
  header (commenter's measurement). Streamlit can only stop writing what it
  does not need, compress, and fail loudly, and #17114 does all three. Raising
  the websockets limit from inside Streamlit would mean patching a third-party
  module global (`websockets.http11.MAX_LINE_LENGTH`) or setting the environment
  variable before import. That needs a product or maintainer decision, so leave
  it out.
- **Docs, in the separate repo.** Add a short troubleshooting note for
  `st.login`:
  - Large claims (for example Entra groups) and tokens are stored in cookies,
    and are chunked above 4 KB.
  - Reverse proxies must accept large request and response headers. List the
    nginx ingress annotations from the issue thread.
  - Streamlit's built-in server accepts Cookie headers up to 8 KB on the
    WebSocket connection by default. Raise that with
    `WEBSOCKETS_MAX_LINE_LENGTH`.
  - Fewer claims (group filtering, groups overage) is the real fix.
  - After shrinking claims, users need one fresh login, or must clear cookies
    on versions without the orphan fix.
- **#13773** (multiple replicas, in-memory auth cache) is unrelated.

## Verdict on #14331

- **Premise: still true on develop.** The default config writes the access
  token into `_streamlit_user_tokens` (`starlette_auth_routes.py:617`).
  Scenario C shows the result: about 2.4 KB of an Entra-sized 4.3 KB token
  cookie, which is enough on its own to make the token cookie chunk and log the
  reporter's exact line.
- **The spec does not settle it.**
  `specs/2025-11-19-auth-oidc-tokens/product-spec.md` says "By default, no
  tokens are exposed" and treats tokens as an opt-in. Its goals also say
  "make them available for internal flows like logout", which justifies the ID
  token but not the access token, since no internal flow uses the access
  token. The cookie table does not say whether tokens are stored when they are
  not exposed.
- **On velochy's objection.** Future refresh support (spec PR #16210) would
  need the refresh token only for apps that expose access tokens. Not storing
  an unused bearer credential is a size win and a least-privilege win: the
  cookie is signed, not encrypted, so the access token is readable by anything
  that logs Cookie headers. It does not bound the header, though. The identity
  cookie alone can exceed limits.
- **What to do: drop #14331 as a separate PR.** It is stale: it edits the
  deleted Tornado `oauth_authlib_routes.py` and imports `clear_cookie_and_chunks`,
  which no longer exists. #17114 contains the same `get_tokens_to_store()` on
  current code. Decide the opt-in there.
- **Do not put the opt-in in a separate #14290 fix.** The issue carries
  `status:needs-product-approval`, and velochy objected. If a maintainer
  rejects the opt-in, take the fallback below.
- **The orphan cleanup is a prerequisite for any size reduction.** Without it,
  users who already hold a chunked token cookie would keep the old chunks after
  the token cookie shrinks. A shrink from chunked to a single cookie can even
  grow the header, as Scenario A shows (21506 → 21710 B).

## Files to change

### Recommended: finish #17114 (branch `lukasmasuch/implementing-bug-fix-v2`)

- Merge `origin/develop`. It merges cleanly. The PR's
  `timezone.utc` usages already became `UTC` on develop, and develop's change
  wins because the PR does not touch those lines.
- `lib/streamlit/auth_util.py`: in `_set_split_cookie`, change
  `_LOGGER.info("Split cookie '%s' into %d chunks", ...)` to `_LOGGER.debug`.
  Optionally fold it into the existing DEBUG line.
- Test in `lib/tests/streamlit/auth_util_test.py`. Wrap a chunking
  `set_cookie_with_chunks` call in
  `assertNoLogs("streamlit.auth_util", level="INFO")` (or use `caplog` at
  INFO) and assert that no `Split cookie` record is at INFO or above. It fails
  on develop.
- Optional one-liner: fix the `_streamlit_user__1` docstring typo in
  `starlette_websocket.py:250`.
- PR description: add `Closes #14290`, and a sentence on the leftover-chunk
  cleanup and the log level.

### Fallback: narrow PR from develop, only if #17114 cannot land as is

Keep it to the parts nobody disputes, so #17114 can rebase onto it.

- `lib/streamlit/web/server/starlette/starlette_auth_routes.py`:
  - Extract the numeric-sibling scan from `_clear_single_auth_cookie_and_chunks`
    into `_clear_cookie_chunk_siblings(response, request, cookie_name)`. Use
    #17114's name and shape.
  - Give `_set_auth_cookie` a keyword-only `request: Request`. Before writing,
    call `_clear_cookie_chunk_siblings` for both `USER_COOKIE_NAME` and
    `TOKENS_COOKIE_NAME`.
  - Pass `request=request` from `_auth_callback`.
  - In the same response, delete-then-set works: browsers apply Set-Cookie
    headers in order, and #15420's invalid-cookie path already relies on this.
    An alternative is to record the names `set_single_cookie` writes and
    delete only the leftover siblings. That keeps the callback response smaller
    (each extra deletion costs about 90 B of Set-Cookie, which counts against
    `proxy_buffer_size`), but it diverges from #17114. Prefer matching #17114.
- `lib/streamlit/auth_util.py`: change the log level from INFO to DEBUG, as
  above.
- `lib/tests/streamlit/web/server/starlette/starlette_auth_routes_test.py`:
  update the direct `_set_auth_cookie(...)` call in
  `TestAuthCookieFlags.test_set_auth_cookie_uses_full_cookie_attribute_size`
  so it passes a `Request`.

## Test strategy

These tests use the existing helpers (`_build_app`, `_has_auth_cookie_deletion`,
the `_DummyClient` patching pattern, `patch_config_options({"server.cookieSecret": ...})`).
Each one must fail on develop.

- **Identity chunks.** Do a callback in a `TestClient` whose jar already holds
  a valid signed `_streamlit_user=chunks-3` plus `_streamlit_user_1.._3`, with
  a small `userinfo`. Assert `_has_auth_cookie_deletion` for `_1.._3`, and that
  the final jar holds only `_streamlit_user` and `_streamlit_user_tokens`.
  On develop, nothing is deleted.
- **Token chunks.** Do the same for `_streamlit_user_tokens_<n>`, including a
  case where the new token cookie does not chunk.
- **Negative case.** Assert that `_streamlit_user_tokens` and its chunks are
  not deleted when the user-cookie siblings are cleared.
  `test_clearing_user_cookie_preserves_tokens_cookie` covers the helper; keep a
  route-level assertion that the tokens cookie is rewritten, not just deleted.
- **Log level.** Assert no INFO record for `Split cookie`, as described above.
- **Already in #17114:** `test_set_auth_cookie_clears_leftover_user_and_token_chunks`,
  `test_auth_callback_omits_access_token_by_default`, compression and
  fail-fast tests, and the large-token e2e. Add the route-level callback
  variant above if it is missing. The AI review noted that no test drives the
  callback route for leftover chunks.
- Run: `uv run pytest lib/tests/streamlit/web/server/starlette/starlette_auth_routes_test.py lib/tests/streamlit/auth_util_test.py`.
  140 tests pass on develop today.

**E2E: no new test for the orphan cleanup.** The bug sits in cookie handling
on the server and has no UI-visible effect until a header limit is crossed.
Reproducing it needs the mock IdP to issue different claim sizes on two
consecutive logins, plus a limit to cross. The route-level unit tests already
drive the real routes, signer, and cookie jar, so an E2E test adds runtime
without adding signal. #17114's `test_login_successful_with_large_oidc_tokens`
already covers the user-visible large-token login path.

**QA: not warranted.** The change is backend-only cookie handling, covered by
route-level tests.

An external test may be worth it for #17114 as a whole: an 8 KB-capped proxy
plus a re-login with shrinking claims. The PR's AI review suggested this.
