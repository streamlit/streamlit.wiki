# Spec verification for #16644

Issue: https://github.com/streamlit/streamlit/issues/16644

## Requirements

| Requirement | Status |
|---|---|
| Same-window dispatch for all guest-to-host messages, not only GUEST_READY | Met (`postMessageToParentAndEcho`) |
| Remove redundant GUEST_READY block in `openHostCommunication` | Met |
| Tag echoes with `isGuestToHostEcho` | Met (`IS_GUEST_TO_HOST_ECHO`) |
| `receiveHostMessage` drops tagged echoes | Met, **only for self-posts** (stricter than the issue snippet, which dropped the flag globally) |
| Keep posting to `window.parent` with `"*"` | Met |
| Echo `targetOrigin` is `window.location.origin` | Met |
| Echo only when `window !== window.parent` | Met |
| `sendMessageToSameOriginHost` also echoes | Met (issue called this out; not in the sample snippet) |

## Intentional divergence

The issue's sample ignores any message with `isGuestToHostEcho`, regardless of source. This implementation ignores the marker **only** when `event.source === window`, so a parent-frame host command cannot be dropped by including the field. Child iframes still cannot spoof `event.source === window`.

Existing `isTrusted` / parent-or-self / `allowedOrigins` checks are unchanged.

## QA

Protocol behavior is covered by `HostCommunicationManager.test.tsx` (57 tests). The Snowflake in-iframe embed topology cannot be reproduced in local `make debug`; unit tests simulate `window !== window.parent` and trusted self-posts.
