# Implementation Plan: `auth.logout_params` config for OIDC RP-Initiated Logout

Spec: `specs/2026-05-18-auth-logout-config/product-spec.md`

## 1. Feature summary (from spec)

Add a single `logout_params` key under `[auth]` in `secrets.toml`. It is a `dict[str, str]`
(TOML inline table) of query parameters that are **merged on top of** the params Streamlit
builds by default when redirecting to the OIDC provider's `end_session_endpoint` (RP-Initiated
Logout). This lets users fix providers that deviate from the OIDC spec (AWS Cognito wants
`redirect_uri` instead of `post_logout_redirect_uri`; MS Entra may need a `logout_hint`).

Default param set Streamlit computes today (in `build_logout_url`):
- `client_id`
- `post_logout_redirect_uri`
- `id_token_hint` (only when an ID token is available)

Merge rules applied by `logout_params`:
- **Add/override** — a key with a non-empty value sets that query param. Values support
  `{field}` template substitution.
- **Remove** — a key mapped to `""` (empty string) drops that param from the URL.
- **Untouched** — params not named in `logout_params` keep their defaults.

Template substitution (`{field}`) resolves from a single namespace containing:
- Standard computed values: `{post_logout_redirect_uri}`, `{client_id}`, `{id_token_hint}`.
- The current user's claims (same data as `st.user`, e.g. `{email}`, `{name}`, `{sub}`,
  `{login_hint}`).

Rules:
- If a referenced field is **missing** (or resolves empty), the whole param is **omitted
  silently** — no error, no empty value sent.
- Values with **no** `{}` placeholder are sent as-is (e.g. `federated = "true"`).
- Resolved values are URL-encoded; param order is not significant.

Backward compatibility: default is `{}` → **identical behavior to today**. No change to the
`st.logout()` API signature. Backend-only: **no proto, no frontend changes**.

### Example configs (from spec)

```toml
# AWS Cognito (rename post_logout_redirect_uri -> redirect_uri, drop id_token_hint)
[auth]
logout_params = { redirect_uri = "{post_logout_redirect_uri}", post_logout_redirect_uri = "", id_token_hint = "" }

# MS Entra (experimental)
[auth]
logout_params = { logout_hint = "{email}" }

# Custom provider
[auth]
logout_params = { returnTo = "{post_logout_redirect_uri}", post_logout_redirect_uri = "", id_token_hint = "", audience = "{sub}", federated = "true" }
```

---

## 2. Relevant existing patterns (file paths, line numbers, excerpts)

### 2.1 `build_logout_url()` — `lib/streamlit/auth_util.py:201-241`

This is the function to modify. It currently hardcodes the three params.

```201:241:lib/streamlit/auth_util.py
def build_logout_url(
    end_session_endpoint: str,
    client_id: str,
    post_logout_redirect_uri: str,
    id_token: str | None = None,
) -> str:
    ...
    from urllib.parse import parse_qsl

    logout_params: dict[str, str] = {
        "client_id": client_id,
        "post_logout_redirect_uri": post_logout_redirect_uri,
    }

    if id_token:
        logout_params["id_token_hint"] = id_token

    # Per OIDC spec, end_session_endpoint should be a clean URL without query params,
    # but we handle existing params defensively for non-standard providers.
    parsed = urlparse(end_session_endpoint)
    existing_params = dict(parse_qsl(parsed.query))
    merged_params = {**existing_params, **logout_params}
    new_query = urlencode(merged_params)
    return parsed._replace(query=new_query).geturl()
```

Key facts:
- Only two callers exist: the logout handler and the unit tests (grep of `build_logout_url`
  returns only `lib/streamlit/auth_util.py`, `lib/streamlit/web/server/starlette/starlette_auth_routes.py`,
  and the two test files).
- `existing_params` from the endpoint query are preserved, with the computed params taking
  precedence (`{**existing_params, **logout_params}`). This precedence must be kept.
- Uses `urllib.parse.urlencode` / `urlparse`. Note the local variable is currently *named*
  `logout_params`, which collides with the new config concept — rename the local to
  `default_params` when implementing.

### 2.2 Logout flow (public API → handler)

**Public API `st.logout()` — `lib/streamlit/user_info.py:311-367`.** It does NOT build the URL.
It clears server-side user info and enqueues an `auth_redirect` ForwardMsg pointing the browser
at the `/auth/logout` endpoint:

```354:367:lib/streamlit/user_info.py
    context = _get_script_run_ctx()
    if context is not None:
        context.user_info.clear()
        session_id = context.session_id

        if runtime.exists():
            instance = runtime.get_instance()
            instance.clear_user_info_for_session(session_id)

        base_path = config.get_option("server.baseUrlPath")

        fwd_msg = ForwardMsg()
        fwd_msg.auth_redirect.url = make_url_path(base_path, AUTH_LOGOUT_ENDPOINT)
        context.enqueue(fwd_msg)
```

`AUTH_LOGOUT_ENDPOINT = "/auth/logout"` (`lib/streamlit/user_info.py:53`). **No changes needed
here** — `st.logout()` signature and behavior are untouched.

**Web server route — `lib/streamlit/web/server/starlette/starlette_auth_routes.py`.**
- Route registration: `create_auth_routes()` at lines 628-648; `logout` handler bound at
  line 636-637 / 644.
- `_auth_logout()` at **lines 540-556**: calls `_get_provider_logout_url(request)`, redirects
  there if non-None (else redirects to base), then clears cookies.
- `_get_provider_logout_url()` at **lines 455-515**: the function that actually calls
  `build_logout_url`. This is where `logout_params` + user claims must be gathered and passed
  through.

```455:515:lib/streamlit/web/server/starlette/starlette_auth_routes.py
async def _get_provider_logout_url(request: Request) -> str | None:
    ...
    cookie_value = _get_cookie_value_from_request(request, USER_COOKIE_NAME)
    if not cookie_value:
        return None
    try:
        user_info = json.loads(cookie_value)         # <-- user claims available here
        provider = user_info.get("provider")
        if not provider:
            return None
        client, _ = _create_oauth_client(provider)
        metadata = await client.load_server_metadata()
        end_session_endpoint = metadata.get("end_session_endpoint")
        if not end_session_endpoint:
            ...
            return None
        redirect_uri = get_validated_redirect_uri()  # <-- post_logout_redirect_uri
        if redirect_uri is None:
            ...
            return None
        id_token: str | None = None
        tokens_cookie_value = _get_cookie_value_from_request(request, TOKENS_COOKIE_NAME)
        if tokens_cookie_value:
            try:
                tokens = json.loads(tokens_cookie_value)
                id_token = tokens.get("id_token")     # <-- id_token_hint source
            except (json.JSONDecodeError, TypeError):
                ...
                return None
        return build_logout_url(
            end_session_endpoint=end_session_endpoint,
            client_id=client.client_id,
            post_logout_redirect_uri=redirect_uri,
            id_token=id_token,
        )
    except Exception as e:
        _LOGGER.warning("Failed to get provider logout URL: %s", e)
        return None
```

Everything needed for template substitution is already in scope here:
- **User claims** = `user_info` (the decoded `USER_COOKIE_NAME` cookie JSON). Written in
  `_auth_callback` at line 616: `cookie_value = dict(user, origin=origin, is_logged_in=True,
  provider=provider)`. So it contains the OIDC id-token claims (email, name, sub, login_hint if
  the provider sends it, …) **plus** `origin`, `is_logged_in`, `provider`. This is exactly the
  same data surfaced by `st.user` (`st.user` adds `is_logged_in` too).
- **`client_id`** = `client.client_id`.
- **`post_logout_redirect_uri`** = `redirect_uri` (validated, must end with `/oauth2callback`).
- **`id_token_hint`** = `id_token` from the `TOKENS_COOKIE_NAME` cookie.

### 2.3 `[auth]` secrets parsing

- `get_secrets_auth_section()` — `lib/streamlit/auth_util.py:99-105` returns the `[auth]` section
  as an `AttrDict` (or empty `AttrDict`).
- `get_expose_tokens_config()` — `lib/streamlit/auth_util.py:108-130` is the closest existing
  pattern for reading a **reserved scalar/list key** under `[auth]` and validating it. The new
  `logout_params` reader should mirror this style (read from `get_secrets_auth_section()`,
  normalize/validate types, return a plain dict).
- `AttrDict` — `lib/streamlit/runtime/secrets.py:197-241`. A nested TOML table is returned as an
  `AttrDict`; `AttrDict.to_dict()` (line 240) deep-copies to a plain dict. `.get("logout_params")`
  returns an `AttrDict` when present (Mapping mixin → `__getitem__` wraps values).
- How provider sections are recognized (relevant to "don't treat `logout_params` as a provider"):
  `_looks_like_provider_section()` — `starlette_auth_routes.py:74-84`:

```74:84:lib/streamlit/web/server/starlette/starlette_auth_routes.py
def _looks_like_provider_section(value: dict[str, Any]) -> bool:
    provider_keys = {
        "client_id",
        "client_secret",
        "server_metadata_url",
        "authorize_url",
        "api_base_url",
        "request_token_url",
    }
    return any(key in value for key in provider_keys)
```

  `_AuthlibConfig.__init__` (`starlette_auth_routes.py:118-125`) builds `self._provider_sections`
  from every nested dict that `_looks_like_provider_section` accepts. `_create_oauth_client`
  (lines 337-377) passes `config = auth_section.to_dict()` (line 355) into `_AuthlibConfig`. There
  is **no provider auto-discovery** — login always requires an explicit provider name (`"default"`
  or a named one), and `validate_auth_credentials(provider)` (`auth_util.py:617-689`) only
  validates the requested provider. So `logout_params` will not be treated as a provider **unless**
  a user puts a provider-looking key (e.g. `client_id`) inside `logout_params`. See decision 4.3.

### 2.4 How user claims / id_token are accessed at logout time

Already covered in 2.2: the claims come from the decoded `USER_COOKIE_NAME` cookie (`user_info`),
and the id_token from the decoded `TOKENS_COOKIE_NAME` cookie. Cookie names are defined in
`lib/streamlit/web/server/starlette/starlette_server_config.py` (`USER_COOKIE_NAME`,
`TOKENS_COOKIE_NAME`). No session/runtime access is required — everything is in the two signed
cookies on the logout request, so it works even though `st.logout()` already cleared the
in-memory `context.user_info` before the browser hits `/auth/logout`.

---

## 3. Files to create / modify

### Modify (backend)
1. **`lib/streamlit/auth_util.py`**
   - Add `get_logout_params_config()` (reads + validates `[auth].logout_params`).
   - Add a private template-resolution helper `_resolve_logout_param_template()` (or similar).
   - Extend `build_logout_url()` to accept `logout_params` + `user_claims` and apply merge/template
     rules. Rename the internal `logout_params` local to `default_params`.
2. **`lib/streamlit/web/server/starlette/starlette_auth_routes.py`**
   - In `_get_provider_logout_url()`, read `get_logout_params_config()` and pass it plus
     `user_claims=user_info` into `build_logout_url(...)`.
   - Import `get_logout_params_config` from `streamlit.auth_util`.
   - In `_create_oauth_client()`, defensively drop `logout_params` from the config dict before
     constructing `_AuthlibConfig` (decision 4.3).

### Modify (tests)
3. **`lib/tests/streamlit/auth_util_test.py`** — unit tests for `get_logout_params_config`,
   template resolution, and the extended `build_logout_url`.
4. **`lib/tests/streamlit/web/server/starlette/starlette_auth_routes_test.py`** — tests that
   `_get_provider_logout_url` wires `logout_params` + user claims through, and that
   `_create_oauth_client` ignores `logout_params`.

### Create (E2E)
5. **`e2e_playwright/auth_logout_params.py`** — small app script (can be near-identical to
   `e2e_playwright/auth.py`).
6. **`e2e_playwright/auth_logout_params_test.py`** — E2E test with its own module-scoped secrets
   template containing `logout_params`.
7. **`e2e_playwright/shared/oidc_mock_server.py`** — minor enhancement to `/logout` so rename
   scenarios still complete the redirect (accept `redirect_uri` as a fallback target) and, if
   desired for assertions, echo received params. (Optional if E2E uses request interception
   instead; see section 6.)

### No changes required
- **Proto**: none.
- **Frontend**: none.
- **`st.logout()` / `user_info.py`**: signature and behavior unchanged.
- **Config schema**: there is no formal `[auth]` key schema/allowlist in the repo (keys are read
  ad-hoc; `validate_auth_credentials` only checks required keys exist and does not reject extra
  keys), so nothing to update to "allow" `logout_params`. User-facing docs live in
  docs.streamlit.io (out of this repo).

---

## 4. Key decisions & trade-offs

### 4.1 Where the merge/template logic lives
Put it in `build_logout_url()` in `auth_util.py` (as the spec states: "`build_logout_url()` reads
`logout_params`, resolves templates, and applies the merge rules"). But **read** the config and
claims in the handler (`_get_provider_logout_url`) and pass them in as arguments, keeping
`build_logout_url` a pure function (easy to unit test, no secrets/cookie coupling).

Proposed signature:

```python
def build_logout_url(
    end_session_endpoint: str,
    client_id: str,
    post_logout_redirect_uri: str,
    id_token: str | None = None,
    *,
    logout_params: Mapping[str, str] | None = None,
    user_claims: Mapping[str, Any] | None = None,
) -> str:
```

Making the new params keyword-only (`*`) is safe: existing callers pass positionally only the
first four, and the existing unit tests build kwargs (`test_build_logout_url`). Defaults keep 100%
backward compatibility.

### 4.2 Template substitution — doing it safely
Do **not** use `str.format`/`format_map` directly on user-provided values — it exposes format-spec
mini-language (`{x:...}`), attribute/index access (`{x.y}`, `{x[0]}`), and brace-escaping
surprises. Instead use an explicit regex that only accepts simple field names:

```python
import re
_LOGOUT_PARAM_FIELD_RE: Final = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")

def _resolve_logout_param_template(
    value: str, namespace: Mapping[str, Any]
) -> str | None:
    """Return the resolved value, or None if any referenced field is missing/empty.

    Values without a ``{field}`` placeholder are returned unchanged.
    """
    if "{" not in value:
        return value  # no placeholder -> as-is (e.g. "true")

    missing = False

    def _replace(match: re.Match[str]) -> str:
        nonlocal missing
        field = match.group(1)
        resolved = namespace.get(field)
        if resolved is None or resolved == "":
            missing = True
            return ""
        return str(resolved)

    result = _LOGOUT_PARAM_FIELD_RE.sub(_replace, value)
    return None if missing else result
```

Trade-off notes:
- Fields not matching the `{name}` pattern (e.g. a literal `{` with no closing brace, or
  `{weird-key}`) are left untouched by the regex; the surrounding literal is sent as-is. This is
  acceptable and avoids crashes. Document that only `{simple_name}` placeholders are supported.
- "Missing" is defined as **absent OR `None` OR empty string** in the namespace. This satisfies
  "no empty value sent to the provider" (spec) and makes `{id_token_hint}` naturally disappear
  when no ID token exists.
- URL-encoding is handled downstream by `urlencode` on the final dict (as today), so resolved
  values with special chars are encoded exactly once.

### 4.3 Merge algorithm (including empty-string removal + omit-on-missing)

```python
# Inside build_logout_url, after computing the endpoint + defaults:
default_params: dict[str, str] = {
    "client_id": client_id,
    "post_logout_redirect_uri": post_logout_redirect_uri,
}
if id_token:
    default_params["id_token_hint"] = id_token

# Single namespace: user claims first, then standard computed values take precedence.
namespace: dict[str, Any] = dict(user_claims or {})
namespace["client_id"] = client_id
namespace["post_logout_redirect_uri"] = post_logout_redirect_uri
if id_token:
    namespace["id_token_hint"] = id_token

resolved_params = dict(default_params)
for key, raw_value in (logout_params or {}).items():
    if raw_value == "":
        resolved_params.pop(key, None)          # removal rule
        continue
    resolved = _resolve_logout_param_template(str(raw_value), namespace)
    if resolved is None or resolved == "":
        resolved_params.pop(key, None)          # omit-on-missing (also drops a default it named)
        continue
    resolved_params[key] = resolved             # add / override

parsed = urlparse(end_session_endpoint)
existing_params = dict(parse_qsl(parsed.query))
merged_params = {**existing_params, **resolved_params}   # keep existing precedence behavior
new_query = urlencode(merged_params)
return parsed._replace(query=new_query).geturl()
```

Decisions:
- **Standard computed values take precedence over user claims in the namespace.** So
  `{client_id}` always resolves to the OAuth client id even in the unlikely event a claim named
  `client_id` exists. (Reverse ordering is defensible too, but computed-wins is the least
  surprising for the spec's "standard values Streamlit computes".)
- **Omit-on-missing removes even a default param the key overrides.** e.g.
  `post_logout_redirect_uri = "{does_not_exist}"` → the param is dropped entirely. This is the
  literal reading of "the param is omitted silently".
- Empty-string removal is checked **before** template resolution, so `"" ` unambiguously means
  remove (never treated as a template).

### 4.4 Reading & validating the config — `get_logout_params_config()`
Mirror `get_expose_tokens_config()`:

```python
def get_logout_params_config() -> dict[str, str]:
    """Read [auth].logout_params from secrets.toml as a flat dict[str, str].

    Returns {} when unset. Non-string values are coerced to str; a non-table
    value raises StreamlitAuthError.
    """
    auth_section = get_secrets_auth_section()
    raw = auth_section.get("logout_params")
    if raw is None:
        return {}
    if isinstance(raw, AttrDict):
        raw = raw.to_dict()
    if not isinstance(raw, Mapping):
        raise StreamlitAuthError(
            "Invalid auth.logout_params configuration. It must be a table of "
            "string query parameters, e.g. logout_params = { logout_hint = \"{email}\" }."
        )
    return {str(k): "" if v is None else str(v) for k, v in raw.items()}
```

Decision: be lenient on value types (coerce to str) but strict that the whole thing is a table.
This matches the tolerant style used elsewhere in auth config while still failing fast on gross
misconfiguration (spec principle 23). Empty table → `{}` → today's behavior.

### 4.5 Reserving `logout_params` so it is not treated as a provider
As analyzed in 2.3, `logout_params` is generally safe because provider lookup is explicit and
`_looks_like_provider_section` only matches provider-shaped tables. The one real edge case is a
`logout_params` table that contains a provider key like `client_id`. To be robust and future-proof,
in `_create_oauth_client()` drop the reserved key before constructing the Authlib config:

```python
config = auth_section.to_dict()
config.pop("logout_params", None)   # reserved [auth] key, not a provider
```

Trade-off: this is a tiny, defensive line. Alternative (rejected): teach `_AuthlibConfig` to skip a
hardcoded set of reserved keys — more invasive and duplicates knowledge already implied by the
provider-shape heuristic. Popping at the single call site is simplest.

### 4.6 Metrics (optional, spec "Could track…")
Optionally record presence of `auth.logout_params` (boolean) via existing metrics plumbing. Out of
scope for the core change; call out but do not block.

---

## 5. Implementation steps (in order)

1. **`auth_util.py`**: add `_LOGOUT_PARAM_FIELD_RE` and `_resolve_logout_param_template()`.
   Ensure `Mapping` and `re` are imported (both already imported at top of file).
2. **`auth_util.py`**: add `get_logout_params_config()` next to `get_expose_tokens_config()`.
3. **`auth_util.py`**: extend `build_logout_url()` — add keyword-only `logout_params` and
   `user_claims`, rename local `logout_params` → `default_params`, implement namespace + merge
   (section 4.3). Keep `existing_params` precedence.
4. **`starlette_auth_routes.py`**: import `get_logout_params_config`; in `_get_provider_logout_url`,
   after computing `id_token`, call
   `build_logout_url(..., logout_params=get_logout_params_config(), user_claims=user_info)`.
5. **`starlette_auth_routes.py`**: in `_create_oauth_client`, `config.pop("logout_params", None)`
   after `config = auth_section.to_dict()`.
6. **Unit tests** (sections 6.1–6.2).
7. **E2E test + app + mock-server tweak** (section 6.3).
8. Run `make check` (format, lint, types, unit tests on changed files); then
   `make run-e2e-test auth_logout_params_test.py`.

---

## 6. Test strategy

### 6.1 `lib/tests/streamlit/auth_util_test.py`
Add focused, parametrized tests (pytest-style, per repo test guide):

- **`get_logout_params_config`**
  - Returns `{}` when `[auth]` missing / `logout_params` absent (monkeypatch
    `auth_util.get_secrets_auth_section`).
  - Returns the dict for a valid table.
  - Coerces non-string values (e.g. `federated = true` → `"true"`); `None` → `""`.
  - Raises `StreamlitAuthError` when `logout_params` is a scalar/list (not a table).
- **`_resolve_logout_param_template`** (unit)
  - No placeholder → returned unchanged (`"true"`, `"https://x/y"`).
  - Single field present → substituted (`"{email}"` → `"a@b.com"`).
  - Mixed literal + field (`"prefix-{sub}"`).
  - Missing field → `None` (omit). Empty/None field value → `None`.
  - Non-matching braces left as-is (e.g. `"{weird-key}"`, unmatched `"{"`).
- **`build_logout_url` merge behavior** (extend existing parametrized test or add new one)
  - Default (no `logout_params`) unchanged — reuse existing assertions (backward compat).
  - **Rename (Cognito)**: `{redirect_uri="{post_logout_redirect_uri}", post_logout_redirect_uri="",
    id_token_hint=""}` → URL contains `redirect_uri=<encoded redirect>`, and does NOT contain
    `post_logout_redirect_uri=` or `id_token_hint=`.
  - **Add from claim (Entra)**: `{logout_hint="{email}"}` with `user_claims={"email": "a@b.com"}`
    → contains `logout_hint=a%40b.com`; defaults still present.
  - **Static param**: `{federated="true"}` → contains `federated=true`.
  - **Override client_id / remove client_id** (`client_id=""`).
  - **Omit-on-missing**: `{audience="{sub}"}` with no `sub` claim → no `audience=` in URL.
  - **`id_token_hint` template when no id_token** → omitted.
  - Confirm `existing` query params on the endpoint are still preserved.

### 6.2 `lib/tests/streamlit/web/server/starlette/starlette_auth_routes_test.py`
Follow the existing `TestGetProviderLogoutUrl` pattern (MagicMock request, monkeypatch
`_get_cookie_value_from_request`, `_create_oauth_client`, `get_validated_redirect_uri`):

- New test: user cookie has claims (`{"provider":"testprovider","email":"a@b.com","sub":"123"}`),
  configure `logout_params` by monkeypatching `starlette_auth_routes.get_logout_params_config`
  (or via `secrets_singleton`) → assert resulting URL renames/adds/removes params and substitutes
  `{email}`/`{sub}` from the cookie claims.
- New test: `_create_oauth_client` does not register `logout_params` as a provider — configure an
  `[auth]` with `logout_params` and assert client creation succeeds / no `logout_params` provider
  is registered (or assert `logout_params` key is absent from the config handed to Authlib). A unit
  test asserting `config.pop` happened (e.g. via a spy on `_AuthlibConfig`) is acceptable.
- Keep existing tests green (default behavior path where `get_logout_params_config()` returns `{}`).

### 6.3 E2E (`e2e_playwright/`)
Model on `auth_test.py` (module-scoped `fake_oidc_server`, `prepare_secrets_file`,
`app_server_extra_args`, `_click_and_wait_for_oauth_redirect`). Create a dedicated module so its
secrets template can include `logout_params` without affecting `auth_test.py`.

- **App** `auth_logout_params.py`: same login/logout buttons as `auth.py`.
- **Secrets template**: same as `AUTH_SECRETS_TEMPLATE` plus a `logout_params` line. Use an
  **add** scenario that keeps the flow completable, e.g.
  `logout_params = { logout_hint = "{email}", id_token_hint = "" }` (adds `logout_hint`, drops
  `id_token_hint`, keeps `post_logout_redirect_uri` so the mock server still redirects back).
- **Assertion of params**: use Playwright request interception to capture the top-level navigation
  to the provider's `/logout?...` and assert the query string:
  - contains `logout_hint=authtest%40example.com` (template substituted from the `email` claim),
  - does NOT contain `id_token_hint=` (removed),
  - still contains `post_logout_redirect_uri=` (untouched default).
  Then assert the app returns to logged-out state ("NOT LOGGED IN"), and that "YOU ARE LOGGED IN"
  is not attached (high-signal negative).
- **Mock server tweak** (`shared/oidc_mock_server.py` `/logout`, lines 162-177): to also cover a
  **rename** scenario (Cognito: `post_logout_redirect_uri` removed, `redirect_uri` added) in E2E,
  make `/logout` fall back to `redirect_uri` when `post_logout_redirect_uri` is absent so the
  redirect chain still completes. If only the add-scenario is tested, this tweak is optional.
  Keep changes minimal and backward-compatible with the existing `auth_test.py` logout test.

Note (repo policy): run E2E via `make run-e2e-test auth_logout_params_test.py` (never
`uv run pytest` on `e2e_playwright/`).

---

## 7. Quick reference — most important locations for the next phase

| What | File | Lines |
|------|------|-------|
| `build_logout_url()` (modify) | `lib/streamlit/auth_util.py` | **201–241** |
| `get_expose_tokens_config()` (pattern to mirror) | `lib/streamlit/auth_util.py` | 108–130 |
| `get_secrets_auth_section()` | `lib/streamlit/auth_util.py` | 99–105 |
| Logout handler `_get_provider_logout_url()` (wire config+claims) | `lib/streamlit/web/server/starlette/starlette_auth_routes.py` | **455–515** (call site 506–511) |
| `_auth_logout()` route handler | `lib/streamlit/web/server/starlette/starlette_auth_routes.py` | 540–556 |
| `_create_oauth_client()` (pop reserved key) | `lib/streamlit/web/server/starlette/starlette_auth_routes.py` | 337–377 (config at 355) |
| `_looks_like_provider_section()` / `_AuthlibConfig` | `lib/streamlit/web/server/starlette/starlette_auth_routes.py` | 74–142 |
| Where user_info cookie is written (claim namespace source) | `lib/streamlit/web/server/starlette/starlette_auth_routes.py` | 616–617 |
| `st.logout()` public API (no change) | `lib/streamlit/user_info.py` | 311–367 |
| `AttrDict` / `.to_dict()` | `lib/streamlit/runtime/secrets.py` | 197–241 |
| Existing `build_logout_url` unit tests | `lib/tests/streamlit/auth_util_test.py` | 640–700 |
| Existing logout handler tests | `lib/tests/streamlit/web/server/starlette/starlette_auth_routes_test.py` | 1142–1406 |
| E2E auth test + app | `e2e_playwright/auth_test.py`, `e2e_playwright/auth.py` | whole files |
| OIDC mock server `/logout` | `e2e_playwright/shared/oidc_mock_server.py` | 162–177 |
