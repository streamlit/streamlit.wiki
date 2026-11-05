# Implementation plan: exact tracked-command telemetry cap under concurrency

## Requirements (from task prompt)

- `len(SharedRunState._tracked_commands)` must never exceed `_MAX_TRACKED_COMMANDS` (400), even when parallel workers race.
- Keep the unlocked `tracked_commands_count < _MAX_TRACKED_COMMANDS` check in `gather_metrics` as a fast path that skips telemetry construction once the list is full.
- Keep per-command cap behavior: the counter still increments when the per-command cap is hit; the list does not grow.
- A command rejected only by the global cap must not be appended.
- Do not change `_MAX_TRACKED_COMMANDS`, `_MAX_TRACKED_PER_COMMAND`, telemetry names, payloads, or dashboard semantics.
- Independent of PR #17741 (nested-command telemetry isolation).

## Existing patterns

- `SharedRunState` (`lib/streamlit/runtime/scriptrunner_utils/shared_run_state.py`) guards all telemetry state with `_telemetry_lock`; `track_command()` already receives `max_per_command` from the caller rather than importing constants from `metrics_util` (avoids an import cycle and keeps the container policy-free).
- `test_concurrent_track_command` uses plain `threading.Thread` workers against `SharedRunState` directly.

## Files

- `lib/streamlit/runtime/scriptrunner_utils/shared_run_state.py`: add keyword-only `max_total` to `track_command()`; return early under the lock when the list is full.
- `lib/streamlit/runtime/metrics_util.py`: pass `max_total=_MAX_TRACKED_COMMANDS`.
- `lib/tests/streamlit/runtime/scriptrunner_utils/shared_run_state_test.py`: update call sites; add sequential and barrier-synchronized concurrent total-cap tests.
- `lib/tests/streamlit/runtime/scriptrunner_utils/script_run_context_test.py`: update call site.

## Key decisions

- `max_total` is required and keyword-only so no caller can silently get an unbounded list.
- A command rejected by the total cap does not update the counter. This matches the non-racing path, where the `gather_metrics` fast path skips `track_command()` entirely once the list is full, so counter values don't depend on thread timing.

## Test strategy

- Sequential: cap of 2 with 4 calls; list holds the first 2, counters reflect only accepted commands.
- Concurrent: 16 threads released by a `threading.Barrier`, 50 calls each, cap 100. Asserts list length and counter sum both equal the cap. Without the locked check, the list reaches 800, so the failure is deterministic.
- Existing `test_concurrent_track_command` keeps a generous cap.
- No E2E test: telemetry payloads are not observable from the frontend, and the race is a backend-only concurrency property.
