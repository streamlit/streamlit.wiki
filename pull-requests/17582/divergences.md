# PR 3 divergences from the stack plan and prototype

Verified against `specs/2026-08-28-agent-app-interface/product-spec.md` and the PR 3
section of `implementation-plan.md`. QA (`work-tmp/qa-agent-interact/report.md`):
226 of 227 checks passed; the failure (an immediate retry after a disconnect got
`session_busy` for up to 1 s) is fixed by detecting disconnects from the ASGI
`http.disconnect` message instead of polling every second.

## Additions beyond the plan

- `Runtime.mark_session_nonresumable`, applied to every agent session, so a WebSocket
  reconnect naming an agent session's internal id gets a fresh session instead of
  taking it over. `close_session` already discards the id.
- `handle_backmsg_exception` without a runner re-arms the settle countdown, so the
  error it enqueues reaches the snapshot.
- One run-timeout deadline per request covers both the wait for a build still running
  and the settle wait (the prototype could wait up to twice the timeout).
- `ThreadState` is seeded in the snapshot worker, so a `format_func` that calls an
  `st.*` command reports its label instead of `null`.

## Left out of PR 3, as planned

- `widget_state` / `trigger` (refused as unknown fields), fragment-held hook,
  `ElementState` checks: PR 4.
- `data` block, `server.agentPreviewRows`, `data.url` rebasing: PR 5.
- OpenAPI document, schema route, `Link` header, `index.html` hint, visible flag: PR 6.
- MCP endpoint, audit log, usage metrics: follow-ups.

## Spec behavior QA asked about

- `query_params: {}` keeps a bound widget's value and drops its parameter: specified
  in "The snapshot" (a widget keeps its value for the session; a parameter equal to the
  default is ignored).

## Not covered by E2E, and where instead

- An edit applying on the next interaction: `interaction_integration_test.py` (the
  E2E harness disables the file watcher and shares the script across workers).
- `server.baseUrlPath`: route unit test, plus the external-marked E2E tests run against
  a local server under `--server.baseUrlPath base`.
- A path-stripping proxy and a real SiS caller's-rights token: external runs only.
