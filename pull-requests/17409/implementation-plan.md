# Sandboxed iframe cookie SecurityError (issue 17402)

Issue: https://github.com/streamlit/streamlit/issues/17402

`getCookie` throws `SecurityError` in an iframe sandboxed without `allow-same-origin`, so the WebSocket never opens and the embed stays blank.

Phase 1 claims were checked against current `develop` (`d862db3a12`). They hold. Do not implement on `lukasmasuch/h6mf9`.

## Bug summary and reproduction notes

A host page can embed Streamlit in `<iframe sandbox="allow-scripts">` (no `allow-same-origin`). That document has an opaque origin (`location.origin` is the string `"null"`).

Confirmed in the browser (Phase 1) and still true in source:

- `document.cookie` read and write throw `SecurityError`. `localStorage` throws the same way. `new URL(location.origin)` throws `TypeError`. `location.href` itself stays a real URL.
- The same app with `sandbox="allow-scripts allow-same-origin"` renders.
- An opaque iframe without `Access-Control-Allow-Origin` never runs the module bundle. Static assets from `create_streamlit_static_handler` set `Cache-Control` only. They do not set ACAO. API routes that call `_set_cors_headers` are a different path.
- With ACAO injected, the page errors and stays empty. No WebSocket. Stack: `getCookie` → `WebsocketConnection.getSessionTokens` → `connectToWebSocket`.
- Wrapping the served bundle's cookie helpers in try/catch makes the frame show `hello from streamlit`.
- A throwing `document.cookie` makes both `getCookie` and `setCookie` throw (`work-tmp/debug/issue-17402/cookie-guard.test.ts`).

Temporary repro (do not delete): `work-tmp/debug/issue-17402/`.

- App: `app.py` writes `hello from streamlit`.
- Host/Playwright: `repro_sandbox.py`. Streamlit on `STREAMLIT_APP_URL` (default `http://127.0.0.1:8599`) with CORS off, XSRF off, and usage stats off. The script serves the host on port 8598.
- Success case today only when the script both injects ACAO and patches the bundle (`opaque-cors-and-cookie-guard`). After the fix, `opaque-with-cors-header` (ACAO, no bundle patch) must render and open `/_stcore/stream`.

## Root cause

`getCookie` in `frontend/utils/src/browser/index.ts` reads `document.cookie` with no try/catch.

`WebsocketConnection.getSessionTokens` always calls `getCookie("_streamlit_xsrf")` after `claimHostAuthToken()`, then returns:

`hostAuthToken ?? xsrfCookie ?? "PLACEHOLDER_AUTH_TOKEN"`

`connectToWebSocket` awaits that before `new WebSocket`. Entering `CONNECTING` calls `connectToWebSocket()` as a floating promise (`WebsocketConnection.tsx` around the `CONNECTING` case), so the rejection never becomes a fatal-error dialog. The frame stays blank.

On this tree the WebSocket handler does not require that subprotocol token to accept the socket. `Origin: null` is a separate question and is not part of this fix (see out of scope).

## Relevant existing patterns

`localStorageAvailable()` in the same browser util already try/catches storage access and returns `false`. Cookie access should fail the same way: treat the store as unavailable.

`getSessionTokens` already falls through to `"PLACEHOLDER_AUTH_TOKEN"` when both the host token and the cookie are missing. A guarded `getCookie` that returns `undefined` uses that path. Do not change the `??` order.

`MetricsManager.getAnonymousId` already skips `localStorage` when `localStorageAvailable()` is false. It still calls `getCookie` and `setCookie` for `ajs_anonymous_id`. Guarding both helpers covers that call. No MetricsManager change.

`App.tsx` constructs `DefaultStreamlitEndpoints` with `csrfEnabled: true` even when the server XSRF flag is off. `csrfRequest` calls `getCookie("_streamlit_xsrf")` and, only when the value is present, sets `X-Xsrftoken` and `withCredentials`. After `getCookie` returns `undefined`, that header is omitted. Same as a missing cookie.

## Axios (`withXSRFToken`) — leave it out

Locked axios is `1.20.0` (`frontend/yarn.lock`, `axios@npm:^1.20.0`). `node_modules` is not installed here; this was checked against the `v1.20.0` tag.

`withXSRFToken` is a real request option. `lib/helpers/resolveConfig.js` adds axios's own XSRF header only when `withXSRFToken === true`, or when `withXSRFToken == null` and the URL is same-origin. `false` skips `cookies.read`, which is the `document.cookie` read. Defaults are cookie `XSRF-TOKEN` and header `X-XSRF-TOKEN`, not Streamlit's `_streamlit_xsrf` / `X-Xsrftoken`. `platform.origin` is `window.location.href`, so the same-origin helper still loads in an opaque frame (`new URL(location.href)` works; `new URL(location.origin)` does not). A same-origin upload then hits `document.cookie` and throws.

Passing `withXSRFToken: false` from `csrfRequest` would stop that later throw. It would not strip a header Streamlit already set. It would disable axios's default same-origin `XSRF-TOKEN` → `X-XSRF-TOKEN` injection on every upload and delete, including when cookies are readable. Existing `csrfRequest` tests assert the exact config object passed to `axios.request`. That is a behavior change outside the blank-frame bug.

The handshake does not use axios. Guarding `getCookie` is enough for `csrfRequest`'s own read. Leave `DefaultStreamlitEndpoints.ts` unchanged.

Follow-up, not this PR: upload/delete in an opaque frame can still throw inside axios. Even then, the frame cannot store `_streamlit_xsrf`, so double-submit upload still needs `server.enableXsrfProtection=false`.

## Files to create or modify

Modify:

- `frontend/utils/src/browser/index.ts` — `getCookie`
- `frontend/utils/src/browser/index.test.ts`
- `frontend/lib/src/util/utils.ts` — `setCookie`
- `frontend/lib/src/util/utils.test.ts`
- `frontend/connection/src/WebsocketConnection.test.tsx` — call-site lock only
- `frontend/connection/src/DefaultStreamlitEndpoints.test.ts` — call-site lock only

Do not modify `WebsocketConnection.tsx`, `DefaultStreamlitEndpoints.ts`, `MetricsManager.ts`, `App.tsx`, protobufs, or the server.

No new product files. No e2e files.

## Implementation steps

1. From this commit, create `fix/sandboxed-iframe-cookie-access` (see branch section). Do the edits there.
2. `getCookie`: try the existing `document.cookie` match. On any throw, return `undefined`. Keep the current regex and the successful return. JSDoc should say a sandboxed document without `allow-same-origin` throws `SecurityError` on cookie access, and that is a missing cookie. Catch every exception, matching `localStorageAvailable`, so a storage failure cannot reject the connecting promise.
3. `setCookie`: keep the expiration string. Wrap only the `document.cookie = ...` write in try/catch and swallow. JSDoc the same reason. Successful writes stay the same.
4. Do not change `getSessionTokens`. A missing cookie must still become the placeholder, and a host auth token must still win.
5. Add the tests below. Do not add `withXSRFToken`.

## Test strategy

Unit tests are the regression lock. Spy `document.cookie` the way `MetricsManager.test.ts` and `work-tmp/debug/issue-17402/cookie-guard.test.ts` already do (`vi.spyOn(document, "cookie", "get"|"set")`). Throw a `DOMException` named `SecurityError`.

`frontend/utils/src/browser/index.test.ts`, inside `describe("getCookie")`:

- `returns undefined when reading document.cookie throws` — getter throws, `getCookie("_streamlit_xsrf")` returns `undefined` and does not throw.
- Keep `get existing cookie`, `get missing cookie`, and the front/middle/end lookups.

`frontend/lib/src/util/utils.test.ts`, inside `describe("setCookie")`:

- `swallows a SecurityError when document.cookie cannot be written` — setter throws, `setCookie("ajs_anonymous_id", "abc")` does not throw.
- Keep `set new cookie`, `update existing cookie`, and `remove cookie`.

`frontend/connection/src/WebsocketConnection.test.tsx`, inside `describe("WebsocketConnection auth token handling")`, same `connectToWebSocket` setup as the placeholder test:

- `uses the placeholder auth token when document.cookie throws` — getter throws, `claimHostAuthToken` stays unset, `WebSocket` is called with `["streamlit", "PLACEHOLDER_AUTH_TOKEN"]`.
- `prefers the host auth token when document.cookie throws` — getter throws, `claimHostAuthToken` resolves `"iAmAnAuthToken"`, protocols are `["streamlit", "iAmAnAuthToken"]`. This locks the existing precedence.

`frontend/connection/src/DefaultStreamlitEndpoints.test.ts`, inside `describe("csrfRequest()")`:

- `omits the XSRF header when document.cookie throws` — `csrfEnabled: true`, getter throws, `axios.request` resolves, and the config is `{ url }` only (no `X-Xsrftoken`, no `withCredentials`).
- Keep `sets token when csrfEnabled: true` and `omits token when csrfEnabled: false`.

No `MetricsManager` test. `getAnonymousId` is the only `setCookie` caller, and `localStorageAvailable` already covers storage.

Run from `frontend/`:

```bash
yarn test utils/src/browser/index.test.ts lib/src/util/utils.test.ts connection/src/WebsocketConnection.test.tsx connection/src/DefaultStreamlitEndpoints.test.ts
```

### E2E — do not add

`e2e_playwright/conftest.py` `iframed_app` hardcodes `sandbox="allow-modals allow-popups allow-same-origin allow-scripts allow-downloads"`. `IframedPageAttrs.html_content` can replace that HTML, but the fixture only rewrites the index response (CSP). It does not add ACAO, and `open_app` waits for `stAppViewContainer` before returning.

The opaque frame never executes `getCookie` until module scripts load. Those scripts are `type="module"` / `crossorigin`. The static handler does not send ACAO, so the e2e server cannot reach the cookie line unless the test injects that header on every asset. The WebSocket `Origin` is `null`. Default `server.enableCORS=true` does not treat `null` as localhost, so the socket would still be rejected unless the test also runs with CORS disabled (Phase 1 did). That is a new server config plus a route-injection harness, which is the existing `repro_sandbox.py`, not a small addition to `iframed_app`.

Skip e2e. The unit tests above cover the throw that blocks the handshake.

### Browser verification

Rebuild the frontend (`make frontend-fast`) so the served bundle contains the guards. Restart Streamlit the way Phase 1 did: `work-tmp/debug/issue-17402/app.py`, CORS off, XSRF off, usage stats off, port 8599. Run `uv run python work-tmp/debug/issue-17402/repro_sandbox.py`.

Expect:

- `opaque-with-cors-header` (`add_cors` true, no bundle patch): `rendered_hello` true and `ws_attempted` true. No `SecurityError` from `getCookie`.
- `same-origin-sandbox`: still renders.
- `opaque-no-cors-header`: still fails to load modules. That is the missing ACAO header, not this fix.

## Whether Phase 4 QA is warranted

Yes, as a short opaque-iframe browser check only. The user-visible failure is a blank embed, so confirm the frame shows `hello from streamlit` and a WebSocket opens, using the repro above. This is a localized frontend guard. Do not run a broad visual or widget QA pass.

## Branch name recommendation

`wiki/pull-requests.md` requires `{type}/{brief-description}` in kebab-case (`fix/...`, 3–8 words, no issue number). Phase 3 of the bug-fix skill creates that branch when the work starts from `develop`.

This checkout is `lukasmasuch/h6mf9` at the same commit as `origin/develop` (`d862db3a12`). That name is a conductor workspace branch, not a PR branch. Phase 3 should still create a new branch from this commit before editing product code:

`fix/sandboxed-iframe-cookie-access`

Do not create the branch in the planning step.

## Out of scope

- CORS headers on static assets, and Local Network Access. This fix does not make an opaque iframe load without ACAO.
- Open PR #16476 (reject `Origin: null` unless a matching token is present). It is not merged. Do not implement it.
- PR #16477 and any change to `hostAuthToken ?? xsrfCookie ?? "PLACEHOLDER_AUTH_TOKEN"`.
- Issue #9397 (closed, unreproduced cross-site upload / SameSite).
- `withXSRFToken: false` and any other axios config change. See the axios section.
- Making file upload or delete succeed in an opaque frame. The frame cannot store `_streamlit_xsrf`.
