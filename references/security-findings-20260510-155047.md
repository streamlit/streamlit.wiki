# Security Findings Report

## Summary

| # | Finding | Severity | Status | Category |
|---|---------|----------|--------|----------|
| 1 | Markdown links allow arbitrary URL schemes | Medium | pending | XSS |
| 2 | String-to-file probing bypasses shared unsafe path checks | Medium | pending | Path Traversal / SSRF |
| 3 | Upload size limit is enforced after multipart parsing | Medium | pending | Input Validation / DoS |
| 4 | MIME-based upload filters skip backend extension validation | Low | pending | Input Validation |
| 5 | Media responses can serve active same-origin content without hardening headers | Low | pending | XSS / Security Headers |
| 6 | Persistent cache files are unpickled without integrity protection | Low | pending | Deserialization |
| 7 | Upload DELETE creates storage entries for arbitrary session IDs | Medium | pending | Input Validation / DoS |
| 8 | WebSocket origin checks ignore scheme and port on fallback allowlist | Medium | pending | CSWSH / Auth Boundary |
| 9 | WebSocket origin validation can perform blocking external IP lookups per request | Medium | pending | DoS |
| 10 | Auth token cookies omit Secure even when Streamlit serves HTTPS | Low | pending | Authentication / Cookie Hardening |
| 11 | Default host postMessage allowlist is broad and source is not constrained | Medium | pending | Frontend Message Security |
| 12 | Trusted user headers lack an enforceable proxy trust boundary | Medium | pending | Authentication |
| 13 | Metrics endpoint exposes runtime metadata without authentication | Low | pending | Information Disclosure |

## Methodology

- **Static analysis**: Pattern searches with `uv run rg` for path operations, network fetches, HTML insertion, subprocess/eval, pickle/YAML, auth/session/cookie handling, file upload validation, iframe/postMessage usage, and security headers.
- **Manual review**: Code-flow review of route handlers, media/upload storage, markdown rendering, HTML/iframe rendering, component serving, authentication, cache storage, WebSocket handshake/origin handling, host postMessage handling, metrics exposure, and trusted header mapping.
- **Baseline**: `79e80374ae` in `/Users/lukasmasuch/conductor/workspaces/streamlit/mogadishu-v2` against target branch `origin/develop`.
- **Scope**: Frontend and backend code under `frontend/` and `lib/streamlit/`.

---

## Finding 1: Markdown links allow arbitrary URL schemes

### Severity
Medium - Click-triggered XSS or unsafe navigation is possible when apps render untrusted markdown. This bypasses the expectation that `unsafe_allow_html=False` keeps markdown safe from active content.

### Category
XSS

### Affected files
- `frontend/lib/src/components/shared/StreamlitMarkdown/StreamlitMarkdown.tsx:258`
- `frontend/lib/src/components/shared/StreamlitMarkdown/StreamlitMarkdown.tsx:261`
- `frontend/lib/src/components/shared/StreamlitMarkdown/StreamlitMarkdown.tsx:1234`

### Description
`StreamlitMarkdown` overrides React Markdown's URL transform with `transformLinkUri`, which returns every href unchanged. The nearby comment explicitly notes that React Markdown limits protocols by default, but Streamlit allows any URL. That means markdown links can retain schemes such as `javascript:` or arbitrary `data:` URLs even when HTML rendering is disabled.

This is especially risky for chat apps, markdown previews, dashboards backed by user content, and any app that passes end-user text to `st.markdown`, widget labels, captions, or help text.

### Proof of concept
A Streamlit app that renders user-provided markdown can produce a clickable link with an active scheme:

```python
import streamlit as st

user_markdown = "[Click me](javascript:alert(document.domain))"
st.markdown(user_markdown)
```

The link is rendered by React Markdown with the unsafe href preserved because `urlTransform={transformLinkUri}` returns it unchanged.

### Recommended fix
Restore protocol allowlisting for markdown links by default. A conservative default should allow only `http:`, `https:`, `mailto:`, `tel:`, relative URLs, and same-page anchors. If `data:` support is required for a specific Streamlit feature, gate it behind a narrowly scoped allowlist by media type and by component, not a global markdown link passthrough.

Add frontend tests asserting that `javascript:`, unsafe `data:text/html`, and other active schemes are stripped or neutralized while normal links and anchors still work.

### Implementation
Not implemented in this audit pass.

### Verification
- [ ] Add unit tests for blocked link protocols.
- [ ] Run targeted `StreamlitMarkdown` tests.
- [ ] Run frontend lint/types for changed files.

---

## Finding 2: String-to-file probing bypasses shared unsafe path checks

### Severity
Medium - On Windows, filesystem probes against UNC paths can trigger outbound SMB connections, enabling SSRF-like behavior or NTLM hash disclosure. Exploitability requires an app to pass attacker-controlled strings into affected APIs, which is a common pattern for user-driven media/HTML preview apps.

### Category
Path Traversal / SSRF

### Affected files
- `lib/streamlit/path_security.py:23`
- `lib/streamlit/path_security.py:44`
- `lib/streamlit/elements/html.py:117`
- `lib/streamlit/elements/html.py:183`
- `lib/streamlit/elements/iframe.py:52`
- `lib/streamlit/elements/iframe.py:356`
- `lib/streamlit/elements/iframe.py:419`
- `lib/streamlit/elements/lib/image_utils.py:261`
- `lib/streamlit/elements/lib/image_utils.py:267`
- `lib/streamlit/elements/lib/image_utils.py:290`
- `lib/streamlit/elements/media.py:593`
- `lib/streamlit/elements/media.py:834`
- `lib/streamlit/elements/lib/subtitle_utils.py:112`
- `lib/streamlit/elements/pdf.py:138`

### Description
The repository has a shared `is_unsafe_path_pattern` helper that documents a security-critical ordering requirement: reject UNC, drive-qualified, absolute, traversal, and null-byte paths before filesystem operations. Several public element APIs still call `os.path.isfile`, `Path.is_file`, or `open` directly on string inputs that may be user-derived:

- `st.html` probes `_is_file(body)` via `os.path.isfile`.
- `st.iframe` probes `Path(obj).is_file` and later opens local paths.
- `st.image`, `st.audio`, and `st.video` call `os.path.isfile` before deciding whether a string is a URL/static URL.
- Subtitle processing calls `os.path.isfile`.
- `st.pdf` opens non-URL strings directly.

On Windows, strings like `\\attacker\share\file` or `//attacker/share/file` can cause network filesystem resolution before Streamlit has a chance to classify the input as unsafe.

### Proof of concept
On a Windows deployment, an app that previews user input can be induced to probe an attacker-controlled UNC path:

```python
import streamlit as st

candidate = st.text_input("Image or path")
if candidate:
    st.image(candidate)
```

Submitting a UNC path reaches `os.path.isfile(candidate)` in `image_to_url` before any call to `is_unsafe_path_pattern`.

### Recommended fix
Add a shared helper for public API string inputs that classifies obvious URLs and raw content without filesystem access, rejects `is_unsafe_path_pattern(value)` before any path probe, and only then calls `isfile`/`open` for candidate local paths. Reuse it in `st.html`, `st.iframe`, `st.image`, `st.audio`, `st.video`, subtitle processing, and `st.pdf`.

Add unit tests with UNC paths, drive-relative paths, absolute paths, traversal, and null bytes. The tests should assert that these inputs do not call filesystem probes. Mocking `os.path.isfile`, `Path.is_file`, and `open` is sufficient on non-Windows CI.

### Implementation
Not implemented in this audit pass.

### Verification
- [ ] Add backend unit tests for unsafe path classification before filesystem calls.
- [ ] Run targeted Python tests for affected element modules.
- [ ] Run `make python-lint` and relevant type checks.

---

## Finding 3: Upload size limit is enforced after multipart parsing

### Severity
Medium - A remote client can force the server to parse and buffer oversized multipart uploads before Streamlit rejects the file. This can cause memory, disk, or worker exhaustion on deployments that expose file upload widgets.

### Category
Input Validation / Denial of Service

### Affected files
- `lib/streamlit/web/server/starlette/starlette_routes.py:671`
- `lib/streamlit/web/server/starlette/starlette_routes.py:682`
- `lib/streamlit/web/server/starlette/starlette_routes.py:692`
- `lib/streamlit/web/server/starlette/starlette_routes.py:696`

### Description
The upload route first rejects requests with an oversized `Content-Length`, but the authoritative size check happens after `await request.form()` and after `await upload.read()`. The code comment notes the current limitation: uploads are rejected only after the full upload is received/read when `Content-Length` is absent or inaccurate.

This gives attackers a straightforward resource exhaustion path: send a multipart body without a trustworthy `Content-Length`, or with chunked transfer, and make the server parse the whole body before returning `413`.

### Proof of concept
A client can target a valid upload URL and send a multipart body larger than `server.maxUploadSize` without a reliable `Content-Length`. The server reaches multipart parsing before it can enforce the actual size.

### Recommended fix
Enforce upload limits while streaming the body. Options include:

- Use Starlette/python-multipart limits if available for max part size and max body size.
- Stream chunks from `request.stream()` and abort once the accumulated file bytes exceed `max_size_bytes`.
- Add a global request-body limit middleware for upload routes.

Keep the existing `Content-Length` fast path, but do not rely on it for enforcement.

### Implementation
Not implemented in this audit pass.

### Verification
- [ ] Add route tests for oversized uploads with missing or incorrect `Content-Length`.
- [ ] Add tests that the server stops reading once the configured limit is exceeded.
- [ ] Run targeted Starlette route tests.

---

## Finding 4: MIME-based upload filters skip backend extension validation

### Severity
Low - This weakens server-side validation when developers use MIME types or mix MIME types with explicit extensions. It is not a full file-upload vulnerability by itself because app developers must still validate uploaded file contents, and the public docs already describe upload type checks as best effort.

### Category
Input Validation

### Affected files
- `lib/streamlit/elements/lib/file_uploader_utils.py:118`
- `lib/streamlit/elements/lib/file_uploader_utils.py:121`
- `lib/streamlit/elements/lib/file_uploader_utils.py:137`
- `lib/streamlit/elements/lib/file_uploader_utils.py:146`

### Description
`enforce_filename_restriction` skips all backend filename validation when any allowed type contains `/`, including mixed configurations such as `type=["image/png", ".csv"]`. The browser `accept` attribute and uploaded `Content-Type` metadata are client-controlled and can be bypassed.

As a result, backend extension enforcement is lost even for explicit extension entries when a MIME type is present in the same allowlist.

### Proof of concept
For `st.file_uploader("Upload", type=["image/png", ".csv"])`, an attacker can submit a file named `payload.exe` with a spoofed MIME type. The backend sees that a MIME type exists in `allowed_types` and returns before checking the extension.

### Recommended fix
Preserve extension enforcement for explicit extension entries even when MIME entries are present. If MIME types are allowed, validate the server-observed filename extension against the union of known extensions for those MIME types where feasible, or document and expose an explicit `validate="client-only"` style behavior. At minimum, do not skip explicit extension checks in mixed allowlists.

### Implementation
Not implemented in this audit pass.

### Verification
- [ ] Add tests for mixed MIME and extension allowlists.
- [ ] Add tests for null bytes, NTFS ADS names, and uppercase extensions.
- [ ] Run targeted `file_uploader_utils` tests.

---

## Finding 5: Media responses can serve active same-origin content without hardening headers

### Severity
Low - This is a hardening gap that can become XSS when apps store attacker-controlled bytes with an active MIME type and expose the resulting `/media/...` URL. Exploitability depends on app behavior, but the media route is shared infrastructure.

### Category
XSS / Security Headers

### Affected files
- `lib/streamlit/web/server/starlette/starlette_routes.py:523`
- `lib/streamlit/web/server/starlette/starlette_routes.py:564`
- `lib/streamlit/web/server/starlette/starlette_routes.py:567`
- `frontend/lib/src/util/IFrameUtil.ts:49`
- `frontend/lib/src/util/IFrameUtil.ts:60`
- `frontend/lib/src/util/IFrameUtil.ts:63`
- `frontend/lib/src/components/elements/IFrame/IFrame.tsx:223`

### Description
The media route serves non-downloadable files with `media_file.mimetype` and no `X-Content-Type-Options: nosniff`, no restrictive `Content-Security-Policy`, and no forced attachment disposition. Some APIs let app code control or derive MIME types for stored media. If an app stores user-controlled content as `text/html`, `image/svg+xml`, or another active type, direct navigation to the `/media/...` URL can run active content on the app origin.

The risk is stronger when same-origin media is embedded through `st.iframe`, because the default iframe sandbox includes both `allow-same-origin` and `allow-scripts`.

### Proof of concept
An app that passes attacker-controlled bytes and MIME type to a media-capable API can expose a same-origin media URL. A viewer who opens that URL directly receives the app-controlled MIME type from the shared media route.

### Recommended fix
Add hardening headers to media responses:

- `X-Content-Type-Options: nosniff` for all media.
- A restrictive CSP for served media, especially for non-downloadable files.
- Consider forcing attachment or blocking active MIME types for generic media storage unless an API explicitly needs active rendering.

For `st.iframe`, consider a stricter sandbox for same-origin `/media/` URLs that are not trusted local HTML.

### Implementation
Not implemented in this audit pass.

### Verification
- [ ] Add media route tests for headers on media, range responses, and downloadable responses.
- [ ] Add iframe/media regression tests for same-origin media URLs.
- [ ] Run targeted route and iframe tests.

---

## Finding 6: Persistent cache files are unpickled without integrity protection

### Severity
Low - This requires local filesystem or shared-volume write access to Streamlit's cache directory. In those environments, malicious cache files can cause code execution on the next cache hit because Python pickle is executable by design.

### Category
Deserialization

### Affected files
- `lib/streamlit/runtime/caching/storage/local_disk_cache_storage.py:143`
- `lib/streamlit/runtime/caching/storage/local_disk_cache_storage.py:146`
- `lib/streamlit/runtime/caching/cache_data_api.py:746`
- `lib/streamlit/runtime/caching/cache_data_api.py:747`

### Description
`st.cache_data(persist="disk")` reads persisted cache bytes from disk and passes them to `pickle.loads` without an authenticity or integrity check. The cache directory is local user state, so this is not remotely exploitable in a normal single-user deployment. It is still a risk in shared home directories, writable container volumes, compromised sidecars, or deployments where multiple users share the same Unix account or cache path.

### Proof of concept
An attacker with write access to the cache path can place a malicious `.memo` file matching a function/value key. On the next cache hit, `pickle.loads` executes pickle opcodes before Streamlit can validate the result type.

### Recommended fix
Document the trust boundary prominently for `persist="disk"` and consider signing persisted cache entries with a per-installation secret. If signing is too heavy, at least verify ownership/permissions of the cache directory and reject group/world-writable cache files before loading.

### Implementation
Not implemented in this audit pass.

### Verification
- [ ] Add tests for rejecting tampered or unsigned persistent cache entries if signing is implemented.
- [ ] Add permission checks for unsafe cache directory modes if supported.
- [ ] Run targeted cache storage tests.

---

## Finding 7: Upload DELETE creates storage entries for arbitrary session IDs

### Severity
Medium - A remote client can create unbounded empty per-session dictionaries in the uploaded-file manager. XSRF protects browsers from cross-site requests, but it is not authentication and does not stop direct clients from generating matching cookie/header pairs.

### Category
Input Validation / Denial of Service

### Affected files
- `lib/streamlit/web/server/starlette/starlette_routes.py:716`
- `lib/streamlit/web/server/starlette/starlette_routes.py:719`
- `lib/streamlit/web/server/starlette/starlette_routes.py:721`
- `lib/streamlit/web/server/starlette/starlette_routes.py:724`
- `lib/streamlit/runtime/memory_uploaded_file_manager.py:39`
- `lib/streamlit/runtime/memory_uploaded_file_manager.py:99`
- `lib/streamlit/runtime/memory_uploaded_file_manager.py:101`

### Description
The upload PUT route validates that `session_id` is active before storing a file. The DELETE route does not perform the same active-session check. It calls `upload_mgr.remove_file(session_id, file_id)` for any supplied path parameters.

`MemoryUploadedFileManager.file_storage` is a `defaultdict(dict)`, and `remove_file` accesses `self.file_storage[session_id]`. That read creates an empty dictionary for every previously unseen session ID. An attacker can repeatedly call `DELETE /_stcore/upload_file/<random-session>/<random-file>` and grow `file_storage` without uploading data or knowing a real session ID.

The path security middleware explicitly skips the upload prefix because the route treats `session_id` and `file_id` as opaque keys, so this allocation path is not filtered by path validation.

### Proof of concept
A direct client can issue many DELETE requests with distinct `session_id` values:

```text
DELETE /_stcore/upload_file/00000001/missing
DELETE /_stcore/upload_file/00000002/missing
DELETE /_stcore/upload_file/00000003/missing
...
```

Each request reaches `remove_file`, and the `defaultdict` creates a new empty bucket for the attacker-controlled session ID.

### Recommended fix
Mirror the PUT route's active-session validation in `_upload_delete` before calling the upload manager. Also change `remove_file` to avoid `defaultdict` mutation on deletion:

```python
session_storage = self.file_storage.get(session_id)
if session_storage is not None:
    session_storage.pop(file_id, None)
```

Add route tests that invalid session IDs are rejected for DELETE and unit tests that removing a file for an unknown session does not grow `file_storage`.

### Implementation
Not implemented in this audit pass.

### Verification
- [ ] Add tests for DELETE with inactive session IDs.
- [ ] Add tests that `remove_file` does not create empty sessions.
- [ ] Run targeted Starlette upload-route and uploaded-file-manager tests.

---

## Finding 8: WebSocket origin checks ignore scheme and port on fallback allowlist

### Severity
Medium - Cross-site WebSocket hijacking defenses should compare full origins, not only hostnames. Same-host/different-port pages are cross-origin in browsers but can still pass this fallback check.

### Category
CSWSH / Authentication Boundary

### Affected files
- `lib/streamlit/web/server/starlette/starlette_websocket.py:132`
- `lib/streamlit/web/server/starlette/starlette_websocket.py:137`
- `lib/streamlit/web/server/starlette/starlette_websocket.py:141`
- `lib/streamlit/web/server/starlette/starlette_websocket.py:408`
- `lib/streamlit/web/server/starlette/starlette_websocket.py:412`
- `lib/streamlit/web/server/starlette/starlette_websocket.py:449`
- `lib/streamlit/web/server/server_util.py:72`
- `lib/streamlit/web/server/server_util.py:74`
- `lib/streamlit/web/server/server_util.py:101`

### Description
The WebSocket handler first allows exact same-origin requests by comparing `urlparse(origin).netloc` with the request `Host`. For cross-origin requests, it delegates to `is_url_from_allowed_origins`.

`is_url_from_allowed_origins` extracts only the hostname from the supplied origin and compares it to hostnames from the implicit allowlist and `server.corsAllowedOrigins`. This drops the URL scheme and port. For example, if the Streamlit app is served from `https://example.com:8501`, a page from `http://example.com:3000` has a different browser origin, but the fallback hostname comparison can still allow the WebSocket.

When XSRF protection is enabled, an invalid or missing XSRF token prevents auth-cookie parsing, but it does not reject the WebSocket. The handler still calls `runtime.connect_session` with empty cookie-derived user info.

### Proof of concept
With CORS enabled and a Streamlit app reachable as `https://example.com:8501`, a page hosted on `http://example.com:3000` can initiate:

```text
Origin: http://example.com:3000
Host: example.com:8501
```

`origin_host != host`, so the exact same-origin check fails. The fallback then compares only `example.com` to allowed hostnames and can accept the connection.

### Recommended fix
Use full origin comparison for WebSocket origin validation, including scheme, hostname, and effective port. Keep development-mode localhost exceptions explicit and narrow. For allowlist entries, parse and compare complete origins unless a documented wildcard origin pattern is intentionally configured.

Also consider rejecting WebSocket handshakes when XSRF protection is enabled and the XSRF token is invalid, instead of only dropping auth-cookie parsing.

### Implementation
Not implemented in this audit pass.

### Verification
- [ ] Add tests that same hostname with different port is rejected unless explicitly allowlisted.
- [ ] Add tests that same hostname with different scheme is rejected unless explicitly allowlisted.
- [ ] Add tests for invalid XSRF behavior on WebSocket handshakes.

---

## Finding 9: WebSocket origin validation can perform blocking external IP lookups per request

### Severity
Medium - A remote client can trigger synchronous outbound HTTP calls on the WebSocket handshake path. In environments where outbound access to the IP-check service is blocked or slow, repeated disallowed-origin handshakes can block the event loop and degrade availability.

### Category
Denial of Service

### Affected files
- `lib/streamlit/web/server/starlette/starlette_websocket.py:389`
- `lib/streamlit/web/server/starlette/starlette_websocket.py:391`
- `lib/streamlit/web/server/server_util.py:78`
- `lib/streamlit/web/server/server_util.py:87`
- `lib/streamlit/web/server/server_util.py:96`
- `lib/streamlit/net_util.py:34`
- `lib/streamlit/net_util.py:45`
- `lib/streamlit/net_util.py:52`
- `lib/streamlit/net_util.py:55`
- `lib/streamlit/net_util.py:64`
- `lib/streamlit/net_util.py:98`
- `lib/streamlit/net_util.py:102`

### Description
`_is_origin_allowed` calls `is_url_from_allowed_origins` during the WebSocket handshake. That function includes `net_util.get_external_ip` in its allowed-domain list. `get_external_ip` performs blocking `requests.get` calls to `checkip.amazonaws.com` with a one-second timeout for HTTP and then HTTPS.

Successful external IP discovery is cached, but failures are stored as `None`, which is indistinguishable from the initial uncomputed state. On hosts where outbound access fails, each WebSocket handshake with a non-matching origin can repeat the blocking external IP discovery path.

Because this happens inside async WebSocket handling, blocking calls can stall other server work on the same event loop.

### Proof of concept
In a deployment where outbound access to `checkip.amazonaws.com` is blocked, repeatedly open WebSocket handshakes with disallowed origins:

```text
GET /_stcore/stream
Origin: https://not-allowed.example
```

Each handshake can synchronously wait on HTTP and HTTPS external IP discovery before rejecting the request.

### Recommended fix
Do not perform blocking network I/O during request validation. Compute external IP during startup in a background-safe path, cache failures with a sentinel and TTL, or remove external IP auto-allowlisting from security-sensitive request handling. Prefer explicit `browser.serverAddress` or `server.corsAllowedOrigins` configuration for non-local deployments.

### Implementation
Not implemented in this audit pass.

### Verification
- [ ] Add tests that failed external IP discovery is cached or skipped on repeated origin checks.
- [ ] Add tests that WebSocket origin checks do not call blocking network functions.
- [ ] Run targeted `server_util` and `starlette_websocket` tests.

---

## Finding 10: Auth token cookies omit Secure even when Streamlit serves HTTPS

### Severity
Low - This is a cookie hardening gap. Exploitability depends on an HTTPS deployment also having an HTTP path on the same host or a network position capable of inducing cleartext requests.

### Category
Authentication / Cookie Hardening

### Affected files
- `lib/streamlit/web/server/starlette/starlette_auth_routes.py:164`
- `lib/streamlit/web/server/starlette/starlette_auth_routes.py:172`
- `lib/streamlit/web/server/starlette/starlette_auth_routes.py:179`
- `lib/streamlit/web/server/starlette/starlette_auth_routes.py:182`
- `lib/streamlit/web/server/starlette/starlette_auth_routes.py:183`
- `lib/streamlit/web/server/starlette/starlette_routes.py:283`
- `lib/streamlit/web/server/starlette/starlette_routes.py:289`

### Description
Authentication cookies store signed user information and OAuth token data in `_streamlit_user` and `_streamlit_user_tokens`. They are set with `HttpOnly` and `SameSite=Lax`, but `_set_single_cookie` deliberately omits the `Secure` attribute even when `server.sslCertFile` is configured.

The XSRF cookie path already adds `Secure` when SSL is configured, so auth cookies are weaker than the XSRF cookie in the same server mode.

Without `Secure`, browsers may send the auth cookies over cleartext HTTP requests to the same host if an HTTP endpoint exists or if a user is coerced into an HTTP navigation before HSTS is established.

### Proof of concept
In an HTTPS Streamlit deployment with authentication enabled, inspect the OAuth callback response. The `_streamlit_user` and `_streamlit_user_tokens` `Set-Cookie` headers include `HttpOnly` and `SameSite=Lax` but no `Secure` attribute.

### Recommended fix
Set `secure=bool(config.get_option("server.sslCertFile"))` on auth cookies, matching the XSRF cookie behavior. If Safari compatibility still requires an exception, gate it behind a narrowly documented compatibility setting and default to `Secure` for HTTPS.

### Implementation
Not implemented in this audit pass.

### Verification
- [ ] Add auth route tests that cookies include `Secure` when SSL is configured.
- [ ] Verify chunked auth cookies all carry the same security attributes.
- [ ] Run targeted auth route tests.

---

## Finding 11: Default host postMessage allowlist is broad and source is not constrained

### Severity
Medium - Host messages can stop/rerun apps, clear cache, set external auth tokens, modify upload client configuration, and alter query params. Accepting these messages based only on a broad wildcard origin list increases clickjacking and confused-deputy risk.

### Category
Frontend Message Security

### Affected files
- `lib/streamlit/config.py:649`
- `lib/streamlit/config.py:656`
- `lib/streamlit/config.py:668`
- `lib/streamlit/config.py:671`
- `lib/streamlit/config.py:674`
- `lib/streamlit/config.py:676`
- `lib/streamlit/web/server/starlette/starlette_routes.py:456`
- `lib/streamlit/web/server/starlette/starlette_routes.py:466`
- `frontend/lib/src/hostComm/HostCommunicationManager.tsx:147`
- `frontend/lib/src/hostComm/HostCommunicationManager.tsx:152`
- `frontend/lib/src/hostComm/HostCommunicationManager.tsx:174`
- `frontend/lib/src/hostComm/HostCommunicationManager.tsx:180`
- `frontend/lib/src/hostComm/HostCommunicationManager.tsx:187`
- `frontend/lib/src/hostComm/HostCommunicationManager.tsx:196`
- `frontend/lib/src/hostComm/HostCommunicationManager.tsx:198`

### Description
`client.allowedOrigins` defaults to a broad set of Community Cloud wildcard origins, including `https://*.streamlit.app`, `https://*.streamlit.run`, and legacy domains. The host-config endpoint returns this list by default, and the frontend opens host communication whenever `allowedOrigins` is non-empty.

`HostCommunicationManager.receiveHostMessage` validates `event.origin` against the allowlist and the message version, but it does not require `event.source === window.parent` or otherwise bind the trusted host to the actual embedding frame. Outbound guest-to-host messages use target origin `"*"`.

For normal Community Cloud embedding, a platform-controlled parent may be expected. For self-hosted apps or multi-tenant wildcard domains, the default creates a broad trust relationship: any allowed-origin page that can get a window reference to the app can send privileged host messages.

### Proof of concept
A page hosted at an allowed wildcard origin can frame or open a Streamlit app and send:

```javascript
victimWindow.postMessage({
  stCommVersion: 1,
  type: "UPDATE_FROM_QUERY_PARAMS",
  queryParams: "forced=value"
}, "https://victim.example")
```

If the sender origin matches the default allowlist, the app processes the message and reruns with attacker-supplied query parameters.

### Recommended fix
Default self-hosted apps to an empty host-message allowlist unless an embedding platform explicitly supplies host config. Require host messages to come from `window.parent` when the app is framed, and consider binding the first accepted parent source/origin pair for the app lifecycle.

For multi-tenant wildcard origins, prefer a platform-provided, app-specific host-config endpoint over global wildcard defaults.

### Implementation
Not implemented in this audit pass.

### Verification
- [ ] Add frontend tests that messages from allowed-origin non-parent windows are ignored.
- [ ] Add tests for empty default host communication on self-hosted apps if defaults change.
- [ ] Add tests that guest-to-host messages target a known origin once the host is bound.

---

## Finding 12: Trusted user headers lack an enforceable proxy trust boundary

### Severity
Medium - If `server.trustedUserHeaders` is enabled on a directly reachable server or behind a proxy that does not strip client-supplied headers, clients can spoof identity fields in `st.user`.

### Category
Authentication

### Affected files
- `lib/streamlit/config.py:1069`
- `lib/streamlit/config.py:1071`
- `lib/streamlit/config.py:1073`
- `lib/streamlit/config.py:1083`
- `lib/streamlit/web/server/starlette/starlette_websocket.py:91`
- `lib/streamlit/web/server/starlette/starlette_websocket.py:94`
- `lib/streamlit/web/server/starlette/starlette_websocket.py:98`
- `lib/streamlit/web/server/starlette/starlette_websocket.py:100`
- `lib/streamlit/web/server/starlette/starlette_websocket.py:445`
- `lib/streamlit/web/server/starlette/starlette_websocket.py:447`

### Description
`server.trustedUserHeaders` maps request headers into `st.user` during WebSocket connection setup. The implementation reads the configured header names directly from the WebSocket handshake and writes the first value into `user_info`. These values also override auth-cookie-derived user information.

There is no server-side check that the request came from a trusted reverse proxy, no signed header format, and no built-in list of proxy IPs. Browser clients cannot set arbitrary WebSocket headers, but direct WebSocket clients can, and misconfigured reverse proxies often forward spoofed `X-User-*` headers unless explicitly stripped.

### Proof of concept
If an app configures:

```toml
[server]
trustedUserHeaders = '{"X-User-Email": "email"}'
```

a direct WebSocket client can connect with:

```text
X-User-Email: admin@example.com
```

The value is copied into `st.user["email"]` without proving that it came from a trusted identity proxy.

### Recommended fix
Make the trust boundary enforceable. Options include requiring a configured trusted proxy CIDR list, accepting these headers only behind an explicit server mode, requiring a signed identity header, or at minimum documenting a hard warning that deployments must strip inbound client copies of these headers before setting trusted values.

Also consider making trusted headers additive only when no auth-cookie user is present, or requiring explicit precedence configuration before overriding OIDC-derived identity.

### Implementation
Not implemented in this audit pass.

### Verification
- [ ] Add tests for trusted-header behavior with a configured trusted proxy boundary if implemented.
- [ ] Add tests that untrusted direct clients cannot populate `st.user`.
- [ ] Add tests for auth-cookie precedence if override behavior changes.

---

## Finding 13: Metrics endpoint exposes runtime metadata without authentication

### Severity
Low - The data is mostly operational metadata, but it can reveal active-session counts, session event counts, cache sizes, media/upload memory usage, and cached function display names to unauthenticated network clients.

### Category
Information Disclosure

### Affected files
- `lib/streamlit/web/server/starlette/starlette_app.py:131`
- `lib/streamlit/web/server/starlette/starlette_routes.py:410`
- `lib/streamlit/web/server/starlette/starlette_routes.py:415`
- `lib/streamlit/web/server/starlette/starlette_routes.py:417`
- `lib/streamlit/web/server/starlette/starlette_routes.py:423`
- `lib/streamlit/runtime/stats.py:108`
- `lib/streamlit/runtime/websocket_session_manager.py:250`
- `lib/streamlit/runtime/websocket_session_manager.py:300`
- `lib/streamlit/runtime/state/session_state.py:1256`
- `lib/streamlit/runtime/state/session_state.py:1262`
- `lib/streamlit/runtime/caching/storage/in_memory_cache_storage_wrapper.py:119`
- `lib/streamlit/runtime/caching/storage/in_memory_cache_storage_wrapper.py:126`

### Description
The Starlette app always registers the metrics route. `/_stcore/metrics` returns OpenMetrics text or protobuf data from all registered stats providers and does not require authentication or a metrics-specific enable flag.

The returned data can include active session count, session connect/reconnect/disconnect counts, total session duration, memory size of session state, media/uploaded-file storage, and cache entries grouped by category and function display name.

CORS limits browser reads from untrusted origins, but it does not prevent direct network clients from fetching the endpoint.

### Proof of concept
Any network client that can reach the Streamlit server can request:

```text
GET /_stcore/metrics
GET /_stcore/metrics?families=active_sessions
GET /_stcore/metrics?families=cache_memory_bytes
```

and receive operational metadata without an app-level authorization check.

### Recommended fix
Gate metrics behind an explicit opt-in setting, bind it to localhost by default, or support an authentication token/header for metrics scraping. If the endpoint remains always on, reduce detail by default and avoid returning cache display names unless explicitly enabled.

### Implementation
Not implemented in this audit pass.

### Verification
- [ ] Add tests that metrics are disabled by default if gated.
- [ ] Add tests for authenticated/localhost-only metrics access if implemented.
- [ ] Add regression tests that existing monitoring integrations can still opt in.

---

## Notable controls observed

- Component and app-static serving routes use `build_safe_abspath` and the shared `is_unsafe_path_pattern` checks before resolving request-controlled paths.
- `PathSecurityMiddleware` provides defense-in-depth for unsafe HTTP path patterns before route handlers.
- `st.html` defaults to DOMPurify sanitization, and the JavaScript-enabled path is explicit via `unsafe_allow_javascript=True`.
- Auth cookies are signed and set `HttpOnly` and `SameSite=Lax`.
- File uploads validate XSRF tokens when XSRF protection is enabled.
