# Echo guest-to-host messages to the same window

## Summary of requirements (issue #16644)

`HostCommunicationManager.sendMessageToHost` currently posts only to
`window.parent`. In the in-iframe embed topology (host preamble in the app
frame; `window.parent` is a third-party page), the host never sees guest
messages. `GUEST_READY` is the only exception (`openHostCommunication` also
posts it to the app's own window). Everything else, notably `METRICS_EVENT`
(`viewReport` / `updateReport` / `pageProfile`), is dropped.

The host-to-guest path already trusts same-window self-posts so an in-iframe
preamble can deliver `SET_AUTH_TOKEN` when there is no trusted parent. The
gap is one-directional.

`sendMessageToSameOriginHost` has the same parent-only limitation (used for
`REDIRECT_TO_URL`).

## Existing patterns

- `openHostCommunication` same-window `GUEST_READY` post (PR #14790)
- `receiveHostMessage` trusts `event.source === window` when embedded, but
  still requires `event.isTrusted`, direct parent-or-self source, and
  `allowedOrigins` (PRs #15800, #16327)
- `UPDATE_HASH` exists in **both** `IGuestToHostMessage` and
  `IHostToGuestMessage`. An untagged echo would be executed as a host
  command when the app origin is allow-listed (required for in-iframe
  `SET_AUTH_TOKEN`).

## Files to modify

- `frontend/lib/src/hostComm/HostCommunicationManager.tsx`
- `frontend/lib/src/hostComm/HostCommunicationManager.test.tsx`

No proto, backend, or public `st.` API changes. Unit tests cover this
iframe-boundary protocol; no new e2e script (existing
`mega_tester_app_test.py` host-message helper is host→guest only).

## Implementation steps

1. Move the same-window dispatch into a shared helper used by both
   `sendMessageToHost` and `sendMessageToSameOriginHost`.
2. Tag the echo with `isGuestToHostEcho: true` and post with
   `window.location.origin` (not `"*"`).
3. Delete the now-redundant `GUEST_READY`-only block in
   `openHostCommunication`.
4. In `receiveHostMessage`, ignore **self-posts** that carry
   `isGuestToHostEcho === true`. Do **not** ignore the flag on parent
   messages (the flag is not a host-command kill switch).
5. Do not weaken `isTrusted`, source, or `allowedOrigins` checks.

## Security decisions

- Echo only when `window !== window.parent` (avoid duplicate delivery at
  top-level, where `window.parent === window`).
- Echo `targetOrigin` is the app origin, not `"*"`.
- Ignore the echo flag only for `event.source === window`. A parent host
  command that happens to include the field is still processed. A child
  iframe cannot spoof `event.source === window`.
- Require `isGuestToHostEcho === true` (strict), so random truthy values
  do not trigger the ignore path.
- Same-window scripts already have full same-origin access; trusting a
  genuine self-post grants no extra privilege. Child frames remain unable
  to inject host commands.
- Do not treat the flag as authentication; existing trust/origin/source
  guards stay in place for real host commands.

## Test strategy

Frontend unit tests in `HostCommunicationManager.test.tsx`:

- Embedded: `sendMessageToHost` posts to parent (`"*"`) **and** to
  `window` (app origin) with `isGuestToHostEcho: true` for non-GUEST_READY
  types (e.g. `SET_PAGE_TITLE` / `METRICS_EVENT`).
- Top-level: no extra same-window echo.
- Parent payload is untagged.
- `sendMessageToSameOriginHost` also echoes when embedded.
- Tagged `UPDATE_HASH` self-post does **not** set `location.hash`.
- Untagged `UPDATE_HASH` self-post (in-iframe host command) **does**.
- Tagged `UPDATE_HASH` from the parent is still processed.
- Echoes do not debug-log; dropped non-echo self-posts still do.
- Existing trust/origin/source tests remain green.
