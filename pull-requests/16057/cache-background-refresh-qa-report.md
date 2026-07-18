# QA Report: Background refresh for `st.cache_data` / `st.cache_resource`

## Summary

- **Date:** 2026-07-17
- **Branch:** `lukasmasuch/denpasar-v2`
- **Feature:** `refresh_mode: Literal["foreground", "background"] = "foreground"` on
  `st.cache_data` and `st.cache_resource`
- **Method:** Live-app QA via `make debug` + Playwright (Chromium), short `ttl` (4s) so the
  stale-while-revalidate windows are observable in real time.
- **Total checks:** 17
- **Passed:** 17
- **Failed:** 0
- **Blocked:** 0

## Overall status

**PASS** — Every behavior from the product spec and task brief was verified through the running
app UI and backend logs. No bugs or spec deviations were found. One benign, already-documented
log line is noted as a low-severity observation.

## Environment / artifacts

- Test app: `work-tmp/qa-denpasar-v2/test_app.py`
- Playwright script: `work-tmp/qa-denpasar-v2/qa_test.py`
- Test plan: `work-tmp/qa-denpasar-v2/test-plan.md`
- Raw results: `work-tmp/qa-denpasar-v2/qa_results.txt`
- Screenshots: `work-tmp/qa-denpasar-v2/*.png`
- Debug backend log: `work-tmp/debug/20260717-202447-test_app.py-14094/backend.log`

The app exercises a background `cache_data` fn with an `st.markdown` inside (display + warning),
a "slow" background `cache_data` fn (0.8s compute, to observe blocking vs non-blocking via rerun
duration), a background `cache_resource` counter, and a default (foreground) `cache_data` fn with
a display command. A shared cross-rerun counter (a foreground `cache_resource`) records real
executions so reruns reveal hit vs recompute vs refresh. A "Reset caches" button gives a cold
start (global caches are shared across sessions).

## Test results

### Passed tests

| ID | Behavior (spec item) | Evidence | Screenshot |
|----|----------------------|----------|------------|
| F1 | Initial call is a blocking miss; display renders live; `CachedStFunctionInBackgroundModeWarning` shown once (#1) | `data_bg=1`, `DISPLAY_data_bg` visible, exactly 1 warning | `f1_initial_miss.png` |
| F2 | Fresh-window rerun returns same value instantly; cached display NOT replayed (#2) | `data_bg=1` (stable), `DISPLAY_data_bg` absent | `f2_fresh_hit.png` |
| I2 | No new warning on a fresh hit (#2) | `CachedStFunctionInBackgroundModeWarning` count = 0 on hit | `f2_fresh_hit.png` |
| F3 | Stale window serves OLD value immediately with NO spinner (#3) | after ttl: `data_bg/slow/resource = 1` (old), `stSpinner` = 0, no display replay | `f3_stale_serve.png` |
| I1 | Stale serve is non-blocking (#3, spinner behavior) | stale-serve rerun took **0.34s** vs slow fn compute of 0.8s → returned without blocking | `f3_stale_serve.png` |
| F4 | A background refresh runs; a later rerun shows the UPDATED value (#3) | after refresh: `data_bg=2`, `slow_bg=2`; display still not replayed | `f4_after_refresh.png` |
| F5 | `st.cache_resource` background: stale-serve then background refresh (#6) | `resource_bg`: served `1` while stale, refreshed to `2` | `f4_after_refresh.png` |
| E1 | Hard expiry (`>= 2*ttl`): next access BLOCKS and recomputes foreground (#4) | after 8.8s idle: rerun took **1.15s** (blocking), `slow_bg=2` & `data_bg=2` returned in the same run; display re-rendered live | `e1_hard_expiry.png` |
| E2 | Errors surface on the foreground compute path (#4) | raising cached fn → `ValueError` surfaced as `stException` on the blocking miss | `e2_error_surfacing.png` |
| F6 | Foreground mode (default) replays cached `st.*` output on hits (#7) | `data_fg=1` stable, `DISPLAY_data_fg` replayed on the hit rerun | `f2_fresh_hit.png` |
| F7 | Foreground mode TTL expiry blocks + recomputes (#7) | `data_fg` recomputed to `2` after ttl | `f3_stale_serve.png` |
| V1 | `@st.cache_data(refresh_mode="background")` without `ttl` → `StreamlitAPIException` (#5) | correct message (see below) | `validation.png` |
| V2 | `@st.cache_data(ttl="1h", persist="disk", refresh_mode="background")` → error (#5) | correct message | `validation.png` |
| V3 | `@st.cache_data(ttl="1h", refresh_mode="invalid")` → error (#5) | correct message | `validation.png` |
| V4 | `@st.cache_resource(refresh_mode="background")` without `ttl` → error (#5) | correct message | `validation.png` |
| V5 | `@st.cache_resource(ttl="1h", refresh_mode="invalid")` → error (#5) | correct message | `validation.png` |
| V6 | `@st.cache_data(ttl="1h", persist=True, refresh_mode="background")` → error (#5) | correct message | `validation.png` |

### Failed tests

None.

### Blocked tests

None.

## Key behavioral evidence

**Background vs foreground display replay (F2 / F6)** — the single clearest confirmation. On a
cache *hit* rerun, the background-mode function's `DISPLAY_data_bg` is gone (not replayed) and the
warning is cleared, while the foreground-mode function's `DISPLAY_data_fg` IS replayed. See
`f2_fresh_hit.png`.

**Non-blocking stale serve vs blocking hard expiry (I1 / E1)** — the "slow" cached function
sleeps 0.8s on real compute:
- Stale-window rerun completed in **0.34s** → the stale value was returned immediately without
  running the function (non-blocking, no spinner).
- Hard-expiry rerun (after `>= 2*ttl` idle) completed in **1.15s** → the function ran on the
  script thread (blocking foreground recompute) and returned the fresh value in the same run.

**Context-free background refresh (confirmed in backend log)** — the refresh executes on a
dedicated bounded-pool thread named `CacheBackgroundRefresh_0`, without a `ScriptRunContext`.
`st.*` display commands inside the function no-op during the refresh (they do not crash it), and
the value still refreshes correctly. This matches the spec's "context-free refresh / no `st.*`
replay in background mode" contract.

**Deduplication / bounded pool (supporting evidence)** — multiple functions went stale
simultaneously and the stale window was re-run several times while a refresh was in flight, yet
each key's execution counter advanced by exactly one (`1 → 2`, never more), and only a single
`CacheBackgroundRefresh` worker thread appeared. Consistent with one refresh per key at a time.

**Clock reset on success (supporting evidence)** — after a successful background refresh the value
stayed at `2` across subsequent reruns (no further increments), i.e. the entry became fresh again
and stopped triggering refreshes — matching "both clocks reset on success".

## Validation messages (verbatim, all clear & actionable)

- **No ttl (V1/V4):** `The 'refresh_mode="background"' option requires a 'ttl' value. Background
  refresh only makes sense when cache entries can expire. Set a 'ttl' (e.g. ttl="1h") or use
  refresh_mode="foreground".`
- **persist incompatible (V2/V6):** `The 'refresh_mode="background"' option is not compatible with
  'persist' caching. Persisted (disk) caches do not support TTL-based expiration, which background
  refresh requires. Use persist=None (the default) with refresh_mode="background", or use
  refresh_mode="foreground".`
- **Invalid value (V3/V5):** `Unsupported refresh_mode option 'invalid'. Valid values are
  'foreground' or 'background'.`

The `CachedStFunctionInBackgroundModeWarning` message is likewise clear: it names the function,
explains that cached display output is not replayed on hits in background mode, and gives two
concrete fixes (move display outside the function, or use `refresh_mode="foreground"`).

## Issues found

No functional bugs or spec deviations.

### Observation 1: benign "missing ScriptRunContext" log line during background refresh

- **Severity:** Low (not a bug — explicitly anticipated in the spec/implementation plan)
- **Description:** When a background-mode cached function that issues `st.*` display commands is
  refreshed on the background thread, the backend logs
  `WARNING ... Thread 'CacheBackgroundRefresh_0': missing ScriptRunContext! This warning can be
  ignored when running in bare mode.` (observed 3× for one refresh cycle of the display function).
- **Assessment:** This is the documented "throttled bare-mode log line" — the refresh runs
  context-free, so `st.*` calls no-op and Streamlit emits its standard bare-mode warning. The
  refresh still succeeds and the value updates correctly. It is consistent with existing Streamlit
  behavior for non-script threads. No user-facing impact.
- **Recommendation (optional):** For apps whose background-cached functions legitimately call
  `st.*`, this log could become noisy. Consider (a future, non-blocking enhancement) suppressing
  the bare-mode `ScriptRunContext` warning specifically on `CacheBackgroundRefresh` threads, since
  the no-op is intended there. Not required for this feature.

## Recommendations

- Ship as-is. All spec behaviors validated end-to-end.
- (Nice-to-have) Optionally quiet the bare-mode `ScriptRunContext` warning on background-refresh
  threads (see Observation 1).

## Notes

- The existing e2e test (`e2e_playwright/st_cache_background_refresh.py` + `_test.py`) covers the
  primary background `cache_data` stale-while-revalidate scenario; this QA additionally exercised
  `cache_resource` background mode, hard-expiry blocking/recompute + error surfacing, foreground
  replay/expiry regression, non-blocking timing, and all validation paths through the live UI.
- Documented behavior not treated as a bug: reading `st.session_state` inside a background-mode
  cached function does not resolve to the originating session (context-free refresh). Not tested
  as a defect per the task brief.
- Global-scope caches are shared across sessions; the QA app exposes a "Reset caches" button so
  each scenario starts from a deterministic cold state.
