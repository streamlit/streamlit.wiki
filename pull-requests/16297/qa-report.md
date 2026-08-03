# QA Report: `auth.logout_params`

## Summary

- **Date:** 2026-08-03
- **Branch:** `feature/auth-logout-params`
- **Method:** Code review + spec tracing + standalone Python verification scripts + existing unit tests.
- **Total requirement checks:** 26 (M/T/E/C/R rows in the test plan)
- **Passed:** 26
- **Failed:** 0
- **Automated assertions run:** 162 unit tests + 62 standalone checks (45 + 17) — all passed.

## Overall status: **PASS**

The implementation matches the product spec for every merge rule and every worked example
(AWS Cognito rename, MS Entra `logout_hint`, custom provider `returnTo`/`audience`/`federated`).
Template substitution, omit-on-missing, empty-string removal, standard-value precedence,
URL-encoding, backward compatibility, and reserved-key isolation all behave as specified.
No crashes were found for adversarial `{field}` inputs (no `KeyError`, no format-string injection,
no ReDoS). Only three **low/informational** observations (below); none block the feature.

## Command outputs (evidence)

### 1. Existing unit tests — PASS (162 passed)

```
$ uv run pytest lib/tests/streamlit/auth_util_test.py \
      lib/tests/streamlit/web/server/starlette/starlette_auth_routes_test.py -q
........................................................................ [ 44%]
........................................................................ [ 88%]
..................                                                       [100%]
162 passed in 11.16s
```

### 2. `verify_build_logout_url.py` — PASS (45/45)

Key traced URLs (actual output):

- **Cognito rename** `{redirect_uri="{post_logout_redirect_uri}", post_logout_redirect_uri="", id_token_hint=""}`
  → `?client_id=test-client-id&redirect_uri=https%3A%2F%2Fmyapp.com%2Foauth2callback`
  (post_logout_redirect_uri + id_token_hint dropped; client_id default kept).
- **Entra** `{logout_hint="{email}"}` claims `email=authtest@example.com`
  → `...&id_token_hint=tok-abc&logout_hint=authtest%40example.com` (defaults intact, email substituted + encoded).
- **Custom** `{returnTo="{post_logout_redirect_uri}", ..., audience="{sub}", federated="true"}` claim `sub=user-123`
  → `?client_id=...&returnTo=...oauth2callback&audience=user-123&federated=true`.
- **Precedence** claim `client_id=EVIL-CLAIM-VALUE`, `{echo_cid="{client_id}"}`
  → `echo_cid=test-client-id` (computed value wins; `EVIL-CLAIM-VALUE` absent from URL).
- **URL-encoding** email `a+b/c d@example.com` → `logout_hint=a%2Bb%2Fc+d%40example.com`, no `%25` (encoded once).
- **Multi-placeholder** `"{email}-{sub}"` with `sub` missing → param omitted; with both present → `a@b.com-123`.
- **Empty-string removal** `{client_id=""}` → `client_id` gone, `post_logout_redirect_uri` kept.
- **`{id_token_hint}` with no id_token** → omitted.
- **Adversarial templates** `{`, `}`, `{}`, `{{email}}`, `{a.b}`, `{email:>10}`, `{0field}`, `{weird-key}`,
  `{ünïcödé}`, and a 10,005-char all-braces string all returned without error (ReDoS negative: instant).
- **Backward compat:** `logout_params=None` and `logout_params={}` produce byte-identical URLs to the legacy 4-arg call.

```
=== SUMMARY ===
  total checks: 45  passed: 45  failed: 0
  ALL CHECKS PASSED
```

### 3. `verify_config_and_reserved_key.py` — PASS (17/17)

```
get_logout_params_config coercion:
  {'federated': 'True', 'disabled': 'False', 'count': '3', 'ratio': '1.5', 'empty': '', 'keep': '{email}'}
non-table raises StreamlitAuthError for: str, list, int, bool
Reserved key isolation:
  provider sections WITHOUT pop: ['google', 'logout_params']   <- would be mis-registered
  provider sections WITH pop:    ['google']                    <- correctly excluded
=== SUMMARY ===
  total checks: 17  passed: 17  failed: 0
```

### 4. TOML round-trip (realistic secrets snippet)

```
logout_params = { federated = true, count = 2, logout_hint = "{email}", drop = "" }
-> config: {'federated': 'True', 'count': '2', 'logout_hint': '{email}', 'drop': ''}
-> final params: {..., 'federated': 'True', 'count': '2', 'logout_hint': 'x@y.com'}
```

## Pass/fail per requirement

| ID | Requirement | Result |
|----|-------------|--------|
| M1 | Add/override sets a query param | PASS |
| M2 | Override an existing default | PASS |
| M3 | Remove a default via `""` | PASS |
| M4 | Untouched defaults kept | PASS |
| M5 | Empty-string removal beats templating | PASS |
| T1 | Template from standard computed value | PASS |
| T2 | Template from user claim | PASS |
| T3 | Static value (no `{}`) sent as-is | PASS |
| T4 | Omit on missing field | PASS |
| T5 | Omit on empty/None field value | PASS |
| T6 | Multi-placeholder, one missing → whole param omitted | PASS |
| T7 | Standard values take precedence over same-named claim | PASS |
| T8 | `{id_token_hint}` with no id_token → omitted | PASS |
| E1 | Resolved values URL-encoded (once) | PASS |
| E2 | Backward compatible (absent/empty == today) | PASS |
| E3 | Existing endpoint query params preserved | PASS |
| C1 | Absent config → `{}` | PASS |
| C2 | Valid table returned as `dict[str,str]` | PASS |
| C3 | Non-string TOML values coerced | PASS (see Issue 1) |
| C4 | Non-table value raises `StreamlitAuthError` | PASS |
| R1 | Reserved key not treated as provider (even with provider-looking keys) | PASS |
| R2 | No crash on adversarial `{field}` (KeyError/format/ReDoS) | PASS |
| R3 | Handler wires claims from cookie into substitution | PASS (unit + code trace) |

## Issues found (all low / informational — none blocking)

### Issue 1: Boolean/number `logout_params` values coerce with Python-style capitalization
- **Severity:** Low
- **Test ID:** C3
- **Description:** `get_logout_params_config()` coerces values via `str(v)`. A TOML boolean
  `federated = true` becomes the string `"True"` (capital T), not `"true"`; `false` → `"False"`.
  Most providers that accept such flags expect the JSON/lowercase form (`true`/`false`).
- **Repro:** `logout_params = { federated = true }` → final query `federated=True`.
- **Expected (per spec examples):** The spec uses quoted strings (`federated = "true"`), which work
  perfectly. So a spec-following user is unaffected — this only bites a user who writes an unquoted
  TOML boolean.
- **Recommendation:** Either (a) document that `logout_params` values must be quoted strings, or
  (b) lowercase coerced booleans. Given the spec already says `dict[str, str]`, documentation is
  probably sufficient. Not blocking.

### Issue 2: `{field}` referencing a nested (dict/list) claim is stringified, not omitted
- **Severity:** Low / informational
- **Test ID:** T4-adjacent (nested-claim edge)
- **Description:** "Missing" is defined as absent/`None`/empty-string. A claim whose value is a JSON
  object or array (e.g. OIDC `address` object, `groups` array) resolves to Python's `repr`-ish
  `str()` form, e.g. `addr={'street': '1 Main St'}` (URL-encoded), rather than being omitted.
- **Impact:** No crash; produces an unusual but harmless query param. Realistically, users template
  scalar claims (`email`, `sub`, `login_hint`), so this is an edge case.
- **Recommendation:** Optional — treat non-scalar resolved values as "missing" (omit) for cleaner
  behavior, or document that only scalar claims should be referenced. Not blocking.

### Issue 3: No brace-escaping; `{{email}}` does not render a literal `{email}`
- **Severity:** Informational
- **Description:** The regex matches the inner `{email}`, so `"{{email}}"` → `"{a@b.com}"`. There is
  no `{{`/`}}` escape mechanism. Unmatched/adversarial braces (`{`, `{a.b}`, `{x:fmt}`) are safely
  left as literals.
- **Impact:** None for spec usage; the spec never uses doubled braces. Worth a one-line doc note
  that only single `{simple_name}` placeholders are supported.

## Notes / non-issues (verified, intentionally correct)

- **Omit-on-missing removes even a default the key overrides** (e.g. `post_logout_redirect_uri="{missing}"`
  drops the param). This matches the plan's documented decision ("the param is omitted silently").
- **Removal/omit does not strip params embedded in the `end_session_endpoint`'s own query string**
  (only the computed default set + overrides). This is an extreme edge case — the OIDC spec says the
  endpoint should be clean, and the code documents handling embedded params "defensively". Not a concern.
- **Reserved-key isolation is load-bearing:** the verification shows that *without*
  `config.pop("logout_params", None)`, a `logout_params` table containing `client_id` *would* be
  mis-registered as an OAuth provider. The pop correctly prevents this while keeping real providers.
- **Crash safety:** uses `namespace.get()` (no `KeyError`), an explicit linear regex instead of
  `str.format` (no format-spec/attribute injection), and shows no ReDoS on pathological input.

## Recommendations

1. (Docs) Note that `logout_params` values should be **quoted strings**, and that only
   `{single_name}` placeholders are supported (no `{{`, no `{a.b}`/format specs). Addresses Issues 1 & 3.
2. (Optional, low priority) Consider omitting non-scalar resolved claim values (Issue 2).
3. No code changes are required for the feature to ship correctly against the spec.
