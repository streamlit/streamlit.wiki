# P1.8 — Fix cache replay `$THING` message

Queue item from [Optimizing exception handling](https://github.com/streamlit/streamlit/wiki/2026-08-08-optimizing-exception-handling): first `Not started` row whose dependencies have landed.

P0.4 ([#17016](https://github.com/streamlit/streamlit/pull/17016)) is merged. No open PR claims P1.8.

## Requirements

- Remove the literal `$THING` placeholder in `CacheReplayClosureError`.
- Name the externally created layout block clearly in the first remedy.
- Lock all three remedies with a constructor-level regression test.

## Approach

`$THING` has been in the message since the original cache-replay error (2022). Replay only has a missing DeltaGenerator id, not a user-facing container name, so this PR does not thread extra metadata. The first sentence already describes "some layout block created outside the function"; the first remedy will refer to **that layout block**.

No `error_id` (specialized type; telemetry is the class name). No skill/doc page (queue row does not ask for them). No E2E (message-only; constructor test is the requested lock).

## Files

- `lib/streamlit/runtime/caching/cache_errors.py` — replace `$THING` with `that layout block`.
- `lib/tests/streamlit/runtime/caching/cache_errors_test.py` — constructor test for `cache_data` and `cache_resource`.

## Test strategy

Construct `CacheReplayClosureError` for both cache types. Assert `$THING` is absent and each of the three remedies is present with the function name and decorator interpolated.
