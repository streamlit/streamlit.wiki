# Spec verification: live update mode for `st.text_input`

Spec: `specs/2026-08-03-text-input-live-update/product-spec.md`  
Date: 2026-08-26

## Requirements checklist

| Requirement | Status | Notes |
| --- | --- | --- |
| `live: str \| bool = False` keyword-only on `st.text_input` | Met | Overloads + public + `_text_input` |
| `False` / omitted: commit on blur, Enter, search-clear | Met | Frontend `liveEnabled` false; existing paths unchanged |
| `True` → 300ms debounce | Met | `_DEFAULT_LIVE_DELAY_MS = 300`; proto `live_delay_ms = 300` |
| Duration strings (`"300ms"`, `"0.5s"`) | Met | `time_to_seconds` |
| Zero-length (`"0ms"`, `"0s"`, `"0"`) commits every accepted change | Met | Proto 0; frontend synchronous commit of event value |
| Bare int/float and `timedelta` raise `StreamlitAPIException` | Met | `is True`/`is False` before `isinstance(..., int)` |
| Negative duration strings raise `StreamlitAPIException` | Met | Explicit `seconds < 0` after parse |
| Unparseable strings raise `StreamlitBadTimeStringError` | Met | `time_to_seconds` |
| Debounce (reset on each accepted change), not throttle | Met | `useDebouncedCallback` |
| Timer starts only on accepted user-originated changes | Met | `handleAcceptedChange` after max_chars gate; proto `setValue` does not schedule |
| Search-clear is immediate commit, not a timer start | Met | `cancelLiveCommit` then commit `""` |
| Blur / Enter flush pending timer immediately | Met | Cancel then `tryCommitOutsideForm` |
| IME: suspend during composition; restart on `compositionend` | Met | `isComposingRef` + composition handlers |
| Rerun scope unchanged (app / fragment / dialog) | Met | Existing `fragmentId` / form paths |
| Running / stale UI unchanged | Met | Out of scope to special-case |
| Focus & caret preserved across live rerun | Met | Stable `element.id`; no `focus()`/`selectionStart`; e2e asserts still focused |
| Stale rerun must not overwrite newer dirty/focused edits | Met | `shouldApplyIncomingValue` in `useBasicWidgetState` |
| Hide "Press Enter to apply" when live && !form | Met | `allowEnterToSubmit = dirty && !isLive` outside forms |
| Character-count instructions still show | Met | `maxLength={maxChars}` unchanged |
| Form: live silent no-op | Met | `liveEnabled = isLive && !inForm`; proto still set |
| `on_change` callable runs on live commits | Met | Same widget commit path |
| `on_change="ignore"` takes precedence | Met | Existing `ignoreRerun` → `triggerRerun: false` |
| `max_chars` gates timer | Met | `additionalAction` after early return |
| Password: no special case | Met | Unit test |
| `validate` gates live commits; empty bypasses | Met | `validateBeforeCommit`; frontend + e2e |
| `bind="query-params"` uses existing replaceState | Met | Live commits are `fromUser: true`; no extra history push |
| Identity-neutral omitted/`False` | Met | Field omitted from hash; Python tests |
| Non-default live hashed as normalized ms | Met | `True` and `"300ms"` share ID |
| Keyed widgets: live not in `key_as_main_identity` | Met | |
| Docstring updated | Met | |
| Bundled skills: fragment + warn short delays; prefer native over keyup | Met | |
| `st.text_area` not implemented | Met (out of scope) | |
| `timedelta` values not accepted | Met (out of scope) | |

## Documented divergences

See `work-tmp/tianjin-v5-implementation-notes.md`:

1. Frontend unset `liveDelayMs` is protobufjs `null`, not `undefined`. Gate is `notNullOrUndefined`.
2. Query-param bind + history-length e2e not added (existing bind tests + `fromUser: true` replaceState).
3. `time_to_seconds(live)` default overload after str guard.

None of these change user-facing spec behavior.

## Residual risk

- Optional bind+live history-length e2e not present (low; mechanism is shared).
- IME covered in Vitest, not e2e (plan).
