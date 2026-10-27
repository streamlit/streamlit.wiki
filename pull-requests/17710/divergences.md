# PR 6: divergences and decisions

Against the product spec (`specs/2026-08-28-agent-app-interface/product-spec.md`) and the
stack plan's PR 6 section.

## Decisions the spec or plan left open

- **Disabled document is minimal.** With the API off, `openapi.json` keeps `info` (the
  disabled notice, `x-streamlit-agent-api: disabled`, no version), `servers`, and both paths,
  but the interact operation documents only its `403`, and only the `Error` and `Page`
  schemas remain. The prototype served the full document with a different description. The
  success criterion says the route "only reports that the API is disabled".
- **Session limits are validated at config load.** `agentWaitTimeout`, `agentSessionTTL`,
  and `agentMaxSessions` must be whole numbers >= 1; `agentPreviewRows` >= 0 (develop treats
  0 as "no preview rows"). The PR 3 plan called for this check; develop did not have it.
  A config-load `RuntimeError`, like `_check_metrics_user_attributes`.
- **The schema route answers every method.** GET and HEAD serve the document; anything else
  is an empty 405 with `Allow: GET, HEAD`, so the static files mount never answers there.
- **`Link: <openapi.json>; rel="service-desc"`** is on every response from both routes,
  the schema route included.
- **Agent routes appended to a page path return 404**, not the app's HTML (added to
  `_RESERVED_STATIC_PATH_SUFFIXES`). Found by QA: an agent following the `<noscript>` text
  from a page URL would otherwise get the empty shell with a 200.
- **`{"session_id": null}` is `invalid_request`.** Before, it created a new session, which
  the spec rules out ("never a silent fresh start") and the document's `string` type
  contradicted. Found by QA.

## Known deviation kept

- **`servers` and literal path concatenation.** The spec's relative server (`../..` plus one
  `..` per base path segment) resolves to a URL ending in `/`, so a client that concatenates
  it with a documented path (`/_stcore/agent/interact`) literally gets `//_stcore/...`, which
  Streamlit refuses with 400. The `servers` description says how to join. Swagger-client
  works; openapi-client-axios refuses relative server URLs. Changing it would be a spec
  change (e.g. `servers: "../agent"` with short paths).

## Prose corrected against develop's behavior

- `st.map` reports its Deck.gl `spec` (the prototype said it has none).
- `clearable` documented on nodes.
- `read_only_in_v1` -> `action_unsupported`; `run_timed_out` -> `wait_timed_out`;
  `agentRunTimeout` -> `agentWaitTimeout`.
- A dialog's keys mixed with others are refused with `cross_dialog_batch` (the prototype
  said the rerun closes the dialog unread).
- After a timed-out run finishes, a different request runs, and the timed-out result is
  discarded.
- A compile error leaves only the error in `main` and no `actions`.
- A trigger never reports a `value` (its payload resets when its run finishes).
- A bound query parameter its widget cannot take is dropped, leaving the widget as it was
  (new test `test_a_bound_parameter_its_widget_cannot_take_is_dropped`).

## Not in this repo

User-facing docs pages (protocol reference, coverage matrix, authoring guide, verification
guidance, deployment page) belong in the docs.streamlit.io repo. This PR updates the config
descriptions (the docs' config reference is generated from them), the embedded skill's
`testing.md`, `lib/streamlit/AGENTS.md`, and the architecture skill.
