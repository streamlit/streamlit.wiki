# Implementation plan: configurable OIDC logout parameters (`logout_params`)

Spec: `specs/2026-05-18-auth-logout-config/product-spec.md` (merged in #15234; this branch
carries an uncommitted update that adds per-provider placement, warnings, and login-time
validation). Prior art: unmerged PR #16297 (`refs/remotes/pr16297/head`), which implements
the old spec version. Plan against current `develop`; don't cherry-pick, because
`auth_util.py` changed a lot in #17114.

This is shared auth code (`auth_util.py` plus the Starlette auth routes), not an element.
There are no proto, frontend, `st.*` signature, AppTest, or typing-test changes.

## 1. Requirements (from the spec)

1. **Config.** `logout_params` is a table of query params. It can go in `[auth]` or in an
   `[auth.<provider>]` section.
   - A provider configured directly under `[auth]` (provider `"default"`) uses
     `[auth].logout_params`.
   - A named provider uses its own `logout_params`. If it has none, it falls back to
     `[auth].logout_params`.
   - The provider table **replaces** the `[auth]` table; the two are never merged. An
     empty provider table (`logout_params = {}`) therefore turns the fallback off.
2. **Merge on top of the defaults.** The defaults are `client_id`,
   `post_logout_redirect_uri`, and `id_token_hint` (only when an ID token is available).
   - A non-empty value adds the param or overrides it.
   - `""` removes the param. This also removes a param already in the
     `end_session_endpoint` query string.
   - Params that aren't listed keep their values. Values are URL-encoded and order doesn't
     matter.
3. **Templates.**
   - A `{field}` placeholder is a plain name matching `[A-Za-z_][A-Za-z0-9_]*`. Values are
     never passed to `str.format`, and any other brace text is sent as-is.
   - Text and placeholders can be mixed in one value.
   - The namespace holds the computed values (`post_logout_redirect_uri`, `client_id`,
     `id_token_hint`), which take precedence, plus the user's claims as `st.user` shows
     them.
   - Strings and numbers are inserted as text, and booleans as `true`/`false`. A claim
     that is absent, empty, a list, or a table counts as missing.
   - If any referenced field is missing, the **entry is skipped** and a **warning** names
     the param and the field. A same-named default keeps its value, and no empty value is
     sent.
4. **Validation.**
   - The value must be a table whose values are strings. TOML numbers and booleans are
     accepted and converted to text (booleans lowercase). Nested tables and arrays are
     invalid.
   - `st.login()` validates the table that applies to the chosen provider, inside
     `validate_auth_credentials(provider)`. It raises `StreamlitAuthError`, naming
     `logout_params` and the expected shape.
   - If the table is invalid at logout, Streamlit logs an error, clears the cookies, and
     redirects to the app base without visiting the provider. This is the existing
     `_get_provider_logout_url` → `None` fallback.
5. An absent or empty `logout_params` behaves exactly as today, and `st.logout()` keeps its
   API.

## 2. Existing code and patterns (file:line on this branch)

### `lib/streamlit/auth_util.py`

- `_LOGGER` (33) and `StreamlitAuthError` are already imported (29). `re` (19) and
  `Mapping` (22) are imported too.
- `get_secrets_auth_section()` (100-106) returns the `[auth]` `AttrDict`, or an empty
  `AttrDict`.
- `get_expose_tokens_config()` (109-131) is the pattern for an `[auth]` key read globally
  and validated with `StreamlitAuthError`.
- `build_logout_url(end_session_endpoint, client_id, post_logout_redirect_uri, id_token=None)`
  (224-264):
  - It builds the defaults and merges `{**existing_endpoint_params, **defaults}`.
  - It imports `parse_qsl` inside the function.
- `generate_default_provider_section(auth_section)` (437-454) copies only the client keys
  and `expose_tokens`. It doesn't need `logout_params`; see the decisions in section 5.
- `validate_auth_credentials(provider)` (715-787) does three things:
  - It reads `auth_section = secrets_singleton.get("auth")`.
  - It looks up the provider with `auth_section.get(provider)`, falling back to the
    generated default section when `provider == "default"`. An explicit `[auth.default]`
    section is therefore honored.
  - It checks the required keys last, at 774-787. Error style: double-quoted key names,
    and the location given as `` `.streamlit/secrets.toml` ``.
- `AttrDict` (`lib/streamlit/runtime/secrets.py:120`) is a `Mapping`. `__getitem__` wraps
  nested mappings in `AttrDict`, so values from `.items()` are `str`, `bool`, `int`,
  `float`, `list`, `AttrDict`, or a TOML datetime.

### `lib/streamlit/web/server/starlette/starlette_auth_routes.py`

- Imports from `auth_util` are at 26-38.
- `_looks_like_provider_section` (105-115).
- `_AuthlibConfig` (141-173): `get()` returns top-level keys directly. For other keys it
  splits on the **first** `_` and looks the result up in `_provider_sections`.
- `_create_oauth_client(provider)` (425-465) calls `auth_section.to_dict()` and then
  `oauth.register(provider)`.
- `_get_provider_logout_url(request)` (543-603) works in this order:
  1. It reads the identity cookie with `json.loads` into `user_info` and reads
     `provider = user_info.get("provider")`.
  2. It calls `_create_oauth_client` and `load_server_metadata()`, then checks
     `end_session_endpoint` and `get_validated_redirect_uri()`.
  3. It reads `id_token` from the tokens cookie, which may hold only the ID token or
     nothing (#17114).
  4. It calls `build_logout_url`.
  5. An outer `except Exception` logs a **warning** and returns `None`.
- `_auth_logout` (628-644) redirects to the provider URL if there is one, otherwise to the
  base. It always clears the cookies.
- The identity cookie payload is
  `dict(userinfo, origin=origin, is_logged_in=True, provider=provider)` (704).

### `starlette_websocket.py`

- `_parse_decoded_user_cookie` (212-239) is what `st.user` sees. It **drops `origin`** and
  keeps `is_logged_in`, `provider`, and all claims.

### `lib/streamlit/user_info.py`

- `login()` (58-310): its docstring lists the shared settings at 76-88. At 140-143 it says
  a named provider "ignor[es] any other values in the `[auth]` dictionary", which
  `logout_params` now contradicts, as `expose_tokens` already does. It calls
  `validate_auth_credentials(provider)` at 307.
- `logout()` (313-374): its docstring has a `.. Note::` at 328-331 about
  `end_session_endpoint` and a legacy `>>>` example at 333-354.

### Authlib (installed 1.9.11)

- `authlib/integrations/base_client/registry.py` reads only `OAUTH_CLIENT_PARAMS`
  (`client_id`, `client_secret`, `server_metadata_url`, `client_kwargs`, and so on).
  `_config_client` is what applies them.
- `starlette_client/integration.py:71-81` `load_config` looks each one up as
  `f"{name}_{k}".upper()`.
- **Verified empirically** with `work-tmp/check_authlib_logout_params.py`:
  - With `logout_params = {client_id = ""}` at the top level and inside `[auth.testprovider]`,
    `_provider_sections` contains a `logout_params` entry.
  - That entry can't be reached: `LOGOUT_CLIENT_ID` and `LOGOUT_PARAMS_CLIENT_ID` both
    resolve to `None`.
  - The registered client still has `client_id == "real-cid"` and unchanged
    `client_kwargs`.

### Tests and e2e

- `lib/tests/streamlit/auth_util_test.py`:
  - `test_build_logout_url` (847-895) and `test_build_logout_url_preserves_existing_query`
    (897-907) use parametrize with must_contain/must_not_contain.
  - The `validate_auth_credentials` tests (1282-1462) build a
    `MagicMock(load_if_toml_exists=..., get=MagicMock(return_value=AttrDict({...})))` and
    patch `streamlit.auth_util.secrets_singleton`.
- `lib/tests/streamlit/web/server/starlette/starlette_auth_routes_test.py`:
  - `TestAuthlibConfig` (255).
  - `TestCreateOAuthClientConfig` (318-404) uses real Authlib and monkeypatches
    `get_secrets_auth_section` and `get_redirect_uri`.
  - `TestGetProviderLogoutUrl` (1562-1778) monkeypatches `_get_cookie_value_from_request`,
    `_create_oauth_client` (a `MockClient` with `load_server_metadata`), and
    `get_validated_redirect_uri`, then runs `asyncio.run(...)`. `parse_qs` and `urlparse`
    are already imported.
  - `TestLogoutWithProviderRedirect` (1781-1825) covers the `None` → base redirect.
  - `lib/tests/conftest.py:51` mocks `HOME`, so existing tests see no real secrets file.
- `lib/tests/streamlit/user_info_test.py`: `SECRETS_MOCK` (45-62) uses plain dicts, so the
  new helper must accept any `Mapping`. `UserInfoAuthTest` (155-265) tests the `st.login`
  error paths.
- `e2e_playwright/auth_test.py`:
  - `AUTH_SECRETS_TEMPLATE` (36-46) is filled with `.format()`, so literal braces must be
    doubled.
  - The module-scoped fixtures are `oidc_server_port`, `fake_oidc_server`, and
    `prepare_secrets_file`.
  - The helper `_click_and_wait_for_oauth_redirect`.
  - `test_logout_with_end_session_endpoint` (204-227) checks only logged-out state today.
- `e2e_playwright/shared/oidc_mock_server.py`:
  - The `/logout` handler (169-184) redirects to `post_logout_redirect_uri`.
  - The token claims (123-132) are `sub`, `name`, and `email=authtest@example.com`. There
    is no `login_hint`.
- `frontend/app/src/App.tsx:1350-1357`: `authRedirect` sets `window.location.href`, so
  logout is a top-level navigation through 302s that the browser follows:
  `/auth/logout` → provider `/logout?...` → `/oauth2callback` → `/`. Playwright emits a
  `request` event for each redirect hop.

### Errors, logging, and skills

- `StreamlitAuthError` (`errors.py:112`) is a `StreamlitAPIException` subclass. Every auth
  error site raises it without `error_id`, and the `errors_test.py` inventory only demands
  `error_id` on bare `StreamlitAPIException`, so **no `error_id` is needed**.
- Logging rules (`lib/streamlit/AGENTS.md`, "Logging"): log-only for "works but the
  developer should know" (the skipped entry → warning); error for the degraded fallback.
  `stack_info` isn't needed because the call site is an HTTP handler, not user code.
- Bundled skill `lib/streamlit/.agents/skills/developing-with-streamlit/references/authentication.md`
  is 159 lines and has a "Multiple named providers" section with `[auth.microsoft]`.
  `_META_SKILL_DIGESTS` in `web/skills.py` covers only `.agents/meta-skill/`, so editing
  this reference doesn't touch the digests.

## 3. Files to change

| File | Change |
|---|---|
| `lib/streamlit/auth_util.py` | New `get_logout_params()` plus private helpers; extend `build_logout_url()`; validate in `validate_auth_credentials()` |
| `lib/streamlit/web/server/starlette/starlette_auth_routes.py` | `_get_provider_logout_url`: resolve the table per provider, pass the table and claims, log an error and fall back when invalid |
| `lib/streamlit/user_info.py` | Docstrings: a `logout_params` paragraph and TOML example on `st.logout`; a shared-settings bullet and a sentence fix on `st.login` |
| `lib/streamlit/.agents/skills/developing-with-streamlit/references/authentication.md` | One sentence in "Multiple named providers" |
| `lib/tests/streamlit/auth_util_test.py` | Resolution/validation, template, merge, warning, and `validate_auth_credentials` tests |
| `lib/tests/streamlit/web/server/starlette/starlette_auth_routes_test.py` | Logout URL with a per-provider table; invalid table → `None` plus an error log; Authlib registration unaffected |
| `lib/tests/streamlit/user_info_test.py` | `st.login()` raises for an invalid `[auth].logout_params` |
| `e2e_playwright/auth_test.py` | Add `logout_params` to the shared secrets template; extend the existing logout test (no new test function, no new module) |
| `specs/2026-05-18-auth-logout-config/product-spec.md` | Already modified. Fix the stray `($23)` token and commit it with the implementation |

Not changed:

- `_create_oauth_client`: no `pop`; see section 5.
- `generate_default_provider_section`.
- `e2e_playwright/shared/oidc_mock_server.py`. Only touch it if the fallback in section 6
  is needed.
- Protos, frontend, typing tests (`lib/tests/streamlit/typing/auth_types.py` doesn't
  change because no signature changes), and AppTest.

## 4. Implementation steps

### Step 1: `auth_util.py`, resolve and validate the applicable table

Add the following after `get_expose_tokens_config`:

```python
_LOGOUT_PARAMS_KEY: Final = "logout_params"


def _to_query_text(value: object) -> str | None:
    """Return the query text for a scalar, or ``None`` for anything else.

    Booleans become ``true``/``false``; strings and numbers use ``str()``.
    """
    if isinstance(value, bool):  # Check bool before int (bool is an int subclass).
        return "true" if value else "false"
    if isinstance(value, (str, int, float)):
        return str(value)
    return None


def get_logout_params(auth_section: Mapping[str, Any], provider: str) -> dict[str, str]:
    """Return the validated ``logout_params`` table that applies to ``provider``.

    A provider section's own ``logout_params`` replaces the one in ``[auth]``;
    the tables are not merged. Numbers and booleans are converted to text.

    Raises
    ------
    StreamlitAuthError
        If the applicable ``logout_params`` is not a table of strings, numbers,
        or booleans.
    """
```

Body:

1. Read `provider_section = auth_section.get(provider)`.
2. If `isinstance(provider_section, Mapping) and _LOGOUT_PARAMS_KEY in provider_section`,
   use `(provider_section[_LOGOUT_PARAMS_KEY], f"[auth.{provider}]")`. Otherwise use
   `(auth_section.get(_LOGOUT_PARAMS_KEY), "[auth]")`.
3. Return `{}` when the table is `None`.
4. Raise if it isn't a `Mapping`.
5. For each `(key, value)`, convert the value with `_to_query_text` and raise when it
   returns `None`. This rejects arrays, nested tables, and TOML datetimes.
6. Return a `dict[str, str]`. `""` stays `""`, which means "remove".

Error messages name the section and the key, **never the value**, and end with the
expected shape. Proposed wording:

- Not a table: `Invalid "logout_params" in the [auth.cognito] section of
  `.streamlit/secrets.toml`. It must be a table that maps query parameter names to
  strings, for example: logout_params = { logout_hint = "{login_hint}" }`
- Bad value: `Invalid "logout_params" in the [auth.cognito] section of
  `.streamlit/secrets.toml`: the value of "scopes" must be a string, number, or boolean,
  not an array or table. For example: logout_params = { logout_hint = "{login_hint}" }`

Keep the example text out of f-strings, or double its braces. Use one small private
builder such as `_invalid_logout_params_error(section_name, detail) -> StreamlitAuthError`
so both raise sites share the wording.

### Step 2: `auth_util.py`, call it at login

At the end of `validate_auth_credentials(provider)`, after the required-keys check, add:

```python
    # Surface an invalid logout_params table at login instead of at logout.
    get_logout_params(auth_section, provider)
```

`auth_section` is the `secrets_singleton.get("auth")` value already read in that function.
It may be a plain dict in tests, which is fine.

### Step 3: `auth_util.py`, templates and merge in `build_logout_url`

```python
_LOGOUT_PARAM_PLACEHOLDER_RE: Final = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _resolve_logout_param_template(
    value: str, namespace: Mapping[str, Any]
) -> tuple[str, list[str]]:
    """Substitute ``{field}`` placeholders in a logout param value.

    Returns the substituted value and the names of referenced fields that are
    missing (absent, empty, or not a string, number, or boolean). Text that
    isn't a placeholder, including other braces, is kept as-is, and
    substituted text is never expanded again.
    """
```

- Use `_LOGOUT_PARAM_PLACEHOLDER_RE.sub(replace, value)`. Inside `replace`, compute
  `text = _to_query_text(namespace.get(field))`. If `not text`, append the field to
  `missing` and return `""`.
- Use an explicit ASCII character class rather than `\w`, which would also match Unicode
  letters.
- `re.sub` makes a single pass, so a claim value such as `"{client_id}"` is inserted
  literally.

New signature, with the keyword-only additions after the existing positional parameters:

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

Body:

1. `params` holds the defaults, as today.
2. Build the namespace. Computed values shadow claims, and `id_token_hint` maps to `""`
   when there's no token, so a same-named claim can't leak in:

   ```python
   namespace = {
       **(user_claims or {}),
       "client_id": client_id,
       "post_logout_redirect_uri": post_logout_redirect_uri,
       "id_token_hint": id_token or "",
   }
   ```

3. Set `removed: set[str] = set()`.
4. For each `key, raw in (logout_params or {}).items()`:
   - If `raw == ""`, call `params.pop(key, None)`, then `removed.add(key)` and continue.
     Check the **raw** value before resolving the template.
   - Otherwise call `value, missing = _resolve_logout_param_template(raw, namespace)`.
   - If `missing`, log the warning shown below and continue. Don't pop, so a same-named
     default or endpoint value stays.
   - Otherwise set `params[key] = value`.
5. Build `existing = {k: v for k, v in parse_qsl(parsed.query) if k not in removed}`, then
   urlencode `{**existing, **params}`. This keeps today's override order.
6. Update the docstring to describe `logout_params` and `user_claims`. Optionally move the
   `parse_qsl` import to module level next to `urlencode, urlparse`.

Warning. It names the param and the fields only, **never claim values, tokens, or the
URL**:

```python
_LOGGER.warning(
    'Skipped logout parameter "%s" because these fields are missing for the '
    "current user: %s. Fields that are absent, empty, lists, or tables count "
    "as missing.",
    key,
    ", ".join(f'"{field}"' for field in missing),
)
```

List every missing field, not just the first; the list costs nothing to build.

### Step 4: `starlette_auth_routes.py`, `_get_provider_logout_url`

- Import `get_logout_params` from `auth_util`.
- After reading the ID token, just before `build_logout_url`, add:

  ```python
          try:
              logout_params = get_logout_params(get_secrets_auth_section(), provider)
          except StreamlitAuthError as ex:
              _LOGGER.error(
                  "Logging out without visiting the identity provider: %s", ex
              )
              return None

          return build_logout_url(
              end_session_endpoint=end_session_endpoint,
              client_id=client.client_id,
              post_logout_redirect_uri=redirect_uri,
              id_token=id_token,
              logout_params=logout_params,
              # Match st.user, which doesn't expose the cookie's origin.
              user_claims={k: v for k, v in user_info.items() if k != "origin"},
          )
  ```

  The explicit `except` is needed because the outer `except Exception` only logs a
  **warning**, and the spec asks for an error.
- `_auth_logout` already clears the cookies and redirects to the base when the result is
  `None`, so nothing else changes.
- Resolving the table after the metadata and redirect checks keeps the change local. It
  also means an invalid table doesn't log an error for a provider without
  `end_session_endpoint`, which never uses the table.

### Step 5: docstrings in `user_info.py`

Keep these concise and follow the Numpydoc and RST rules in `lib/streamlit/AGENTS.md`.

`st.logout`: after the existing `.. Note::`, add a paragraph plus bullets:

> Streamlit sends ``client_id``, ``post_logout_redirect_uri``, and, when available,
> ``id_token_hint`` to the provider's ``end_session_endpoint``. If your provider expects
> different parameters, add a ``logout_params`` table to its section in ``secrets.toml``.
> A named provider without its own ``logout_params`` uses the one in ``[auth]``.
>
> - A non-empty value adds the query parameter or replaces its default.
> - An empty string (``""``) removes the parameter.
> - ``{field}`` inserts a default value, such as ``{post_logout_redirect_uri}``, or a
>   claim from ``st.user``. If a field is missing, Streamlit skips the parameter and logs
>   a warning.

Then add a short TOML `.. code-block:: toml` with `:filename: .streamlit/secrets.toml`
showing Microsoft Entra (`logout_hint = "{login_hint}"`, which needs the `login_hint`
optional claim) and Cognito (`logout_uri = "{post_logout_redirect_uri}"`,
`post_logout_redirect_uri = ""`, `id_token_hint = ""`).

- Use the `[auth.cognito.logout_params]` sub-table form for Cognito. The inline-table line
  is exactly 120 characters at docstring indent, which is the ruff E501 limit.
- Decide whether the example lives in the description or as an "Example 2" under a
  renamed "Examples" section. The second option means converting the legacy `>>>`
  example to `.. code-block::`. Prefer the description to keep the diff small.

`st.login`:

- Add an optional-settings bullet after `expose_tokens`: "``logout_params`` is an
  optional table of query parameters for the provider's logout endpoint. A provider's
  own ``logout_params`` replaces this one. For more information, see ``st.logout``."
- Fix the `provider` sentence at 140-143 so it doesn't say every other `[auth]` value is
  ignored. For example: "Streamlit uses the shared settings from the ``[auth]``
  dictionary and ignores its other values."
- Adjust "three shared settings" to match.

### Step 6: skill reference (one sentence)

In `references/authentication.md`, "Multiple named providers", after the
underscores/OIDC line, add:

> If a provider's logout misbehaves (Microsoft Entra shows an account picker, AWS Cognito
> expects `logout_uri`), set `logout_params` in its section to change the query parameters
> `st.logout()` sends. See the `st.logout` reference.

This passes the "earn placement" rule in `.agents/skills/AGENTS.md`. The feature is new,
so it's missing from model training data. Entra is a common enterprise provider, and the
mention fits an existing section without a new subsection. No digest update is needed.

### Step 7: tests and e2e

Add the tests and the e2e change in section 6. Then run the verification in section 7.

## 5. Decisions and trade-offs

- **One resolver for login and logout.** `get_logout_params(auth_section, provider)` is a
  pure function on a `Mapping`.
  - It mirrors `validate_auth_credentials`'s provider lookup (`auth_section.get(provider)`),
    so `[auth.default]` also works. The usual flat default provider has no `default` key
    and falls back to `[auth]`.
  - Login validates exactly what logout will use.
  - It doesn't validate inapplicable tables. For example, an invalid `[auth]` table isn't
    an error when every provider has its own table, which is consistent with the spec.
- **Replacement is decided by key presence, not truthiness.** `logout_params = {}` in a
  provider section suppresses the `[auth]` fallback ("replaces entirely").
- **No `pop` from the Authlib config**, and `_create_oauth_client` stays unchanged.
  - #16297 popped `[auth].logout_params`, on the reasoning that a table containing
    `client_id` would be registered as an Authlib provider. That doesn't happen: Authlib
    only registers the explicitly named provider and reads `OAUTH_CLIENT_PARAMS` through
    `{NAME}_{PARAM}` keys.
  - `_AuthlibConfig.get` splits on the first `_`, so an entry named `logout_params` can
    never be reached. Provider names can't contain `_`, so no provider is named
    `logout_params`.
  - Provider-level `logout_params` isn't in `OAUTH_CLIENT_PARAMS`, so Authlib ignores it,
    just as it ignores `expose_tokens`.
  - A regression test pins this behavior instead (T-R3).
- **`generate_default_provider_section` stays unchanged.** Resolution reads `[auth]`
  directly, and Authlib doesn't need the key.
- **Claims namespace = identity cookie minus `origin`.** This matches what `st.user` shows
  (`_parse_decoded_user_cookie` drops `origin`). `is_logged_in` (rendered `true`) and
  `provider` stay because `st.user` has them. The cost is one dict comprehension.
- **Value conversion goes through one helper.** `_to_query_text` serves both the config
  values (where `""` is allowed and means remove) and the claims (where `""` counts as
  missing). `bool` is checked before `int`. Floats use `str()`. TOML datetimes are
  rejected at validation.
- **Template engine.**
  - A regex substitutes in a single pass. Substituted text is never expanded again, and
    `str.format` is never used.
  - Format-string syntax (`{0.__class__}`, `{email!r}`, `{email:>9}`, `{weird-key}`) is
    sent literally, URL-encoded.
  - There is no brace-escape syntax: `{{email}}` becomes `{value}`. This follows from the
    spec's rule that only plain-name placeholders are special, so no extra code is
    needed.
- **Removal is checked on the raw value before resolving the template.** A template can't
  resolve to `""` anyway, because empty claims count as missing.
- **Skips leave the endpoint and default values alone.** A skipped entry doesn't add its
  key to `removed`, so a value already in the endpoint's query string also survives.
- **Logging levels.** A skipped entry logs a warning (the command works, but the
  developer should know). An invalid table at logout logs an error. Neither shows UI.
- **No secrets in the logs.**
  - The warning contains only the param key and field names, both from config.
  - The error contains the `StreamlitAuthError` text, which names the section and key
    but never the value.
  - Nothing logs claim values, tokens, or the final logout URL, which can contain the ID
    token.
- **Public helper name.** `get_logout_params` is used across modules. The template and
  conversion helpers are module-private (`_` prefix).
- **Backward compatibility.** The new `build_logout_url` parameters are keyword-only with
  `None` defaults, so existing callers and tests don't change.

## 6. Test strategy

Run new unit tests with `uv run pytest <file> -k <name>` from the repo root. Prefer
asserting the **parsed query dict**,
`dict(parse_qsl(urlparse(url).query, keep_blank_values=True))`, over substring checks.

### `lib/tests/streamlit/auth_util_test.py` (pytest functions with parametrize and docstrings)

- **T-A1 `test_get_logout_params`**, parametrized over `(auth_section, provider, expected)`
  with `AttrDict` inputs:
  - `not_configured` → `{}`.
  - `default_provider_uses_auth_table`: a flat `[auth]` with a table, provider
    `"default"`.
  - `named_provider_falls_back_to_auth_table`: `[auth.okta]` has no table, so the
    `[auth]` table applies.
  - `provider_table_replaces_auth_table`: `[auth]` has `{federated="true"}` and
    `[auth.cognito]` has `{logout_uri=...}`. The result equals only the provider table,
    with no `federated`.
  - `empty_provider_table_disables_fallback`: `[auth.cognito] logout_params = {}` → `{}`.
  - `scalars_become_text`: `{federated=True, legacy=False, max_age=3, ratio=1.5,
    id_token_hint=""}` → `{"true", "false", "3", "1.5", ""}`.
- **T-A2 `test_get_logout_params_rejects_invalid_table`**, parametrized:
  - `table_is_string` and `table_is_array` at `[auth]` for the default provider.
  - `value_is_array` and `value_is_nested_table` in `[auth.cognito]`.

  Assert that `StreamlitAuthError` is raised, that the message contains `logout_params`
  and the section name (`[auth]` or `[auth.cognito]`), and, for value errors, the key
  name. Add one negative check: the offending value (for example `"secret-like"` inside
  the array) is **not** in the message.
- **T-A3 `test_get_logout_params_ignores_inapplicable_invalid_table`**: `[auth]`'s table is
  invalid, but `[auth.cognito]` has a valid table. The call returns the provider table
  and doesn't raise.
- **T-A4 `test_resolve_logout_param_template`**, parametrized over
  `(value, namespace, expected_text, expected_missing)`:
  - A literal without braces.
  - `user-{sub}`, and several fields.
  - A bool `True` → `"true"` and `False` → `"false"`.
  - An int `0` → `"0"`, which must not count as missing, and a float.
  - An empty string, `None`, or an absent claim → missing.
  - A list or dict claim → missing.
  - Two missing fields → both listed in order.
  - Injection literals: `{0.__class__}`, `{email.__class__}`, `{email!r}`, `{email:>20}`,
    `{weird-key}`, and `{}` are kept verbatim, with no missing fields.
  - No re-expansion: `{name}` with `name="{client_id}"` → `"{client_id}"`.
- **T-A5 `test_build_logout_url_with_logout_params`**, parametrized. Each case asserts the
  exact query dict:
  - `cognito_rename`: removals listed **before** the reference →
    `{client_id, logout_uri=<redirect>}` with an ID token present. The result has no
    `post_logout_redirect_uri` and no `id_token_hint`.
  - `entra_logout_hint_from_claim`: `{logout_hint="{login_hint}"}` → the defaults plus
    `logout_hint`.
  - `static_param` (`federated="true"`) and `override_default` (`client_id="other"`).
  - `remove_default` (`client_id=""`).
  - `skipped_entry_keeps_same_named_default`: `{client_id="{tenant}"}` → `client_id` is
    unchanged.
  - `skipped_new_entry_not_added`: `{audience="{tenant}"}` → no `audience`.
  - `computed_values_shadow_claims`: `{x="{client_id}"}` with the claim
    `client_id="evil"` → `x` is the real client id.
  - `id_token_hint_without_token_is_missing`: `{logout_hint="{id_token_hint}"}` with the
    claim `id_token_hint="leaked"` and no token → no `logout_hint`, and `"leaked"` isn't
    in the URL.
  - `removal_clears_endpoint_param`: the endpoint has `?id_token_hint=stale&keep=1` and
    the table has `{id_token_hint=""}` → `keep=1` stays.
  - `skipped_entry_keeps_endpoint_param`: the endpoint has `?audience=api` and the table
    has `{audience="{tenant}"}` → `audience=api`.
  - `format_string_sent_literally`: `{x="{0.__class__}{email!r}"}` → the decoded `x`
    equals the raw string.
- **T-A6 `test_build_logout_url_warns_on_skipped_entry`**:
  - Use `patch.object(auth_util._LOGGER, "warning")`, as the existing tests do at
    `auth_util_test.py:954`. `caplog` doesn't work here because Streamlit loggers set
    `propagate = False` (`logger.py:131`).
  - Setup: `{logout_hint="{email}-{tenant}-{groups}", federated="true"}` with the claims
    `email="user@example.com"` and `groups=["a"]`.
  - Expected: exactly **one** warning call. Its formatted args name `logout_hint`,
    `tenant`, and `groups`, and don't contain `user@example.com`.
  - `federated` is sent. The single-warning assertion doubles as the "resolved entries
    don't warn" negative.
- **T-A7**: add one `pytest.param(..., id="invalid_provider_logout_params")` to
  `test_validate_auth_credentials_errors`. It's a complete `[auth.google]` whose
  `logout_params` contains an array value, with `expected_substring="logout_params"`.
  Also add `test_validate_auth_credentials_accepts_logout_params`: valid tables at both
  levels don't raise.

### `lib/tests/streamlit/web/server/starlette/starlette_auth_routes_test.py`

- **T-R1 `TestGetProviderLogoutUrl.test_applies_provider_logout_params`**:
  - The cookie mock returns the identity
    `{"provider": "testprovider", "email": ..., "login_hint": "hint-123", "origin": "http://localhost:8501"}`
    and the tokens `{"id_token": "test-id-token"}`.
  - Monkeypatch `starlette_auth_routes.get_secrets_auth_section` to an `AttrDict` where:
    - `[auth]` has `logout_params={"federated": "true"}`;
    - `testprovider` has
      `logout_params={"logout_hint": "{login_hint}", "id_token_hint": "", "app_origin": "{origin}"}`.
  - Reuse `MockClient` and `get_validated_redirect_uri`.
  - Assert the query dict is exactly
    `{client_id, post_logout_redirect_uri, logout_hint="hint-123"}`. That means no
    `federated` (replacement), no `id_token_hint` (removal), and no `app_origin`, because
    `origin` isn't a `st.user` field.
- **T-R2 `test_returns_none_and_logs_error_for_invalid_logout_params`**: the same setup,
  but `testprovider.logout_params={"hint": ["a"]}`. The result is `None`, and
  `patch.object(starlette_auth_routes._LOGGER, "error")` is called once with a message
  that mentions `logout_params`. Follow the existing `patch.object(..._LOGGER, "warning")`
  pattern at `starlette_auth_routes_test.py:566`. Also assert the `_LOGGER.warning` mock
  is **not** called, so the error doesn't fall through to the generic `except Exception`
  warning. The existing
  `TestLogoutWithProviderRedirect.test_logout_redirects_to_base_when_no_end_session`
  already covers the `None` → base-redirect and cookie-clearing path.
- **T-R3 `TestCreateOAuthClientConfig.test_logout_params_do_not_affect_client_registration`**:
  real Authlib, with `to_dict()` returning
  `{"logout_params": {"client_id": ""}, "google": {..., "logout_params": {"client_id": ""}}}`.
  Assert `client.client_id == "cid"` and the default `client_kwargs`. This is the
  regression guard for not popping.

The existing `TestGetProviderLogoutUrl` tests don't patch secrets. With `HOME` mocked they
read an empty `[auth]` and get `{}`, so their URLs are unchanged.

### `lib/tests/streamlit/user_info_test.py`

- **T-U1 `test_login_raises_for_invalid_logout_params`**: patch `auth_util.secrets_singleton`
  with a flat default-provider config plus `"logout_params": "not-a-table"`. Assert that
  `st.login()` raises `StreamlitAuthError`, that the message contains `logout_params` and
  `[auth]`, and that no `auth_redirect` message was enqueued (the negative check). Model
  it on `UserInfoLoginDefaultsTest` (463+).

### E2E: fold into `e2e_playwright/auth_test.py`, with no new module or test function

Change the shared `AUTH_SECRETS_TEMPLATE` (doubled braces because of `.format()`):

```toml
[auth]
redirect_uri = "{redirect_uri}"
cookie_secret = "your_cookie_secret_here"
expose_tokens = ["id", "access"]
# Replaced by the provider's own table below, so it is never sent.
logout_params = {{ federated = "true" }}

[auth.testprovider]
client_id = "test-client-id"
client_secret = "test-client-secret"
server_metadata_url = "{server_metadata_url}"
logout_params = {{ logout_hint = "{{email}}", id_token_hint = "" }}
```

Extend `test_logout_with_end_session_endpoint` with the `oidc_server_port` fixture. Wrap
the logout click as follows:

```python
provider_logout_url = f"http://localhost:{oidc_server_port}/logout?"
with app.expect_request(lambda r: r.url.startswith(provider_logout_url)) as logout_request:
    _click_and_wait_for_oauth_redirect(app, "TEST LOGOUT", app_base_url)
logout_query = parse_qs(urlparse(logout_request.value.url).query)
```

Then assert:

- `logout_query["logout_hint"] == ["authtest@example.com"]` (claim substitution through a
  provider-level table);
- `client_id` and `post_logout_redirect_uri` are present (untouched defaults);
- `"id_token_hint" not in logout_query`, which is meaningful because `expose_tokens`
  stores the ID token, so the default would include it (removal);
- `"federated" not in logout_query` (provider table replaces `[auth]`);
- the existing "NOT LOGGED IN" and "no YOU ARE LOGGED IN" checks.

This covers per-provider placement, replacement, templating, removal, and defaults in one
existing browser run, at zero extra test cost. The other `auth_test.py` tests are
unaffected: login validation passes, and the mock still receives
`post_logout_redirect_uri`.

**Fallback if `expect_request` proves flaky on a browser:** reuse #16297's mock-server
recorder. It records the last `/logout` query in `LAST_LOGOUT_INFO` and serves it at
`GET /logout-info` (about 14 lines in `oidc_mock_server.py`), and the test reads it with
`app.request.get(...)`.

Run with `make run-e2e-test auth_test.py`. No snapshots are involved.

## 7. Verification

- The Python protos are already generated in this worktree (with grpcio-tools 1.78.0 and
  mypy stubs). For frontend make targets, put node 24 from mise first on `PATH`.
- `uv run pytest lib/tests/streamlit/auth_util_test.py lib/tests/streamlit/web/server/starlette/starlette_auth_routes_test.py lib/tests/streamlit/user_info_test.py lib/tests/streamlit/errors_test.py`
- `make python-lint python-types`, then `make check`. Also run
  `uv run ruff format --check .`, because CI formats code in Markdown files.
- `make run-e2e-test auth_test.py`
- Optional manual check: `make debug` with an app and the mock OIDC server
  (`uv run python e2e_playwright/shared/oidc_mock_server.py --port 9999 --success`) and a
  secrets file with `logout_params`. Confirm the console warning for a `{missing}` field
  and the error plus base redirect for an invalid table changed after login.

## 8. Risks and open questions

1. **Spec typo.** "not at logout ($23)" in "Validation and failures" looks like a stray
   token. Fix it in the spec commit.
2. **Docstring scope.** The `st.login` sentence ("ignoring any other values in `[auth]`")
   is already inaccurate for `expose_tokens` and becomes more so. The plan fixes it
   minimally. The docs team may prefer documenting `logout_params` only on `st.logout`
   and in the streamlit/docs auth concept page (the spec's "Auth docs" item), which lives
   in a separate repo or follow-up.
3. **`origin` exclusion.** The plan excludes `origin` from the namespace to match `st.user`
   exactly. Including it would be harmless but would contradict the spec wording. Keep
   the exclusion unless reviewers object.
4. **E2E request capture.** `page.expect_request` should see the redirect hop (Playwright
   emits a `request` event per redirect, and `st.logout` navigates through
   `window.location.href`). This hasn't been run yet; the fallback is described in
   section 6.
5. **Shared e2e template.** Adding `logout_params` to the template that all `auth_test.py`
   tests share means the plain-defaults logout (with `id_token_hint`) is no longer
   exercised end-to-end. That case was never asserted in e2e, and unit tests cover it.
6. **PR bookkeeping.**
   - This PR supersedes #16297; close it with a pointer.
   - It closes #14601 (Cognito).
   - It only addresses the `logout_hint` part of #14290 (Entra). The "disable the
     redirect" request there is out of scope, so use "Related to #14290".
   - Commit the updated spec in the same PR. Per the earlier experience with #17755, a
     merged spec extended in the implementation PR passes AI review; mention the spec
     update in the PR description.
7. **Deferred: telemetry for `logout_params` presence**, which the spec checklist marks as
   "could track". Leave it out.
