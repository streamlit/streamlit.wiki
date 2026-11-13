# Spec verification: page-profile cache stats

Spec: the internal task prompt for this change (requirements summarized in the table below).
PR: https://github.com/streamlit/streamlit/pull/18017

| Requirement | Status | Where |
|---|---|---|
| Per-run totals for cache_data and cache_resource: calls, hits, misses, stale values, compute on misses, wait on another caller, overhead (hash + read + replay) | Met | `CacheTypeUsage` in `PageProfile.proto`; `cache_call_timer.py`; `cache_run_stats.py` |
| Server uptime at run start | Met | `CacheUsage.server_uptime_seconds`; `metrics_util.mark_server_started` / `get_server_uptime_seconds` |
| Cached calls inside tracked commands excluded | Met | `start_call` returns the no-op timer when `command_tracking_deactivated` |
| Miss compute excludes tracked commands inside the cached function | Met | `record_tracked_command_time` + `CacheCallTimer.finish` |
| Only outermost nested call adds times; counts documented | Met (outer only for counts and times) | `in_cached_function` check; proto comment |
| Waiter that finds the value = hit, wait in wait_time not overhead | Met (sync and async) | `_handle_cache_miss`, `_handle_cache_miss_async` |
| Decide/document no-run calls, parallel workers, concurrent waiters | Met | proto comments; module docstring of `cache_call_timer.py` |
| No shared lock on hit path | Met | `threading.local` per-thread accumulators; lock only for first registration per thread per run |
| Proto message in style of `server_mode`, `make protobuf`, reaches browser metrics event | Met | `MetricsEvent.cache_usage = 50`; `MetricsManager.test.ts` |
| Unit tests for all listed cases | Met | `cache_call_timer_test.py`, `cache_run_stats_test.py`, `metrics_util_test.py`, `shared_run_state_test.py` |
| Hit overhead measured single-threaded and with parallel fragments | Met (~+1.2 µs both) | PR description |
| Real page-profile check, user code minus cache times never negative | Met, with divergence below | PR description |
| Anonymous: counts and durations only | Met | |
| No change to caching behavior, existing PageProfile fields, command telemetry collection; respects gatherUsageStats | Met (`track_command` now also returns whether it appended; callers unchanged otherwise) | |
| Independent of rerun-reason PR | Met | |
| Downstream ingestion follow-up called out in PR | Met | PR description |

## Divergences

- `make debug` hard-codes `--browser.gatherUsageStats=false`, so no `PageProfile` is sent there. The real-app check ran with `uv run streamlit run <app> --global.developmentMode=false --browser.gatherUsageStats=true` against the built frontend.
- Commands past the per-command tracking cap (25) aren't listed in the profile, so their time stays in user code. Cached calls inside such a command are still excluded (slight under-attribution, no double counting), and when such a command runs inside a cached function its time stays in that call's compute time.
