# Implementation plan: rerun reason in PageProfile telemetry

## Requirements

- Record on every `PageProfile` why the run started, from a small fixed set:
  first load, widget interaction, `st.rerun()`, navigation (incl.
  `st.switch_page` and back/forward), timed fragment rerun, query-param
  change, file change / Rerun menu, unknown fallback. Add, merge, or drop
  reasons where the code shows a distinction.
- Document what is recorded when rerun requests are coalesced.
- For widget-interaction runs, record the triggering element type using the
  names passed to `compute_and_register_element_id`. Find the changed widget in
  `SessionState._call_callbacks`, store the type on `WidgetMetadata`, and
  document the several-widgets rule (prefer the triggering widget, else
  `"multiple"`). Leave it empty for other runs.
- Fields follow the `server_mode` style and reach the browser metrics event.
- Telemetry stays anonymous: no keys, labels, page names, query strings, or
  component names. Respect `browser.gatherUsageStats`. Don't change behavior or
  existing fields.
- No measurable rerun overhead with many widgets.

## Existing patterns

- `RerunData` (frozen dataclass) carries per-request data. `ScriptRequests`
  merges requests that arrive while a rerun is pending.
- `AppSession.request_rerun` turns a `rerun_script` BackMsg's `ClientState`
  into `RerunData`. `is_auto_rerun` marks `run_every` reruns, and
  `is_history_navigation` marks back/forward.
- `ScriptRunner._run_script` resets the `ScriptRunContext` per run and builds
  the page profile with `create_page_profile_message` (`metrics_util.py`).
- `SessionState._call_callbacks` already visits every changed widget before the
  script body runs.
- `MetricsEvent.proto` mirrors `PageProfile` fields for the browser event (see
  `server_mode`, `agent_api_usage`).

## Design

1. `RerunReason` enum in `script_requests.py`, declared in precedence order.
   `combine()` keeps the higher-precedence reason. `RerunData.reason` defaults
   to `UNKNOWN`. Coalescing in `ScriptRequests` uses `combine()`.
2. Requesters set the reason:
   - `AppSession.request_rerun` infers it from `ClientState`: history
     navigation, then `is_auto_rerun`, else `manual_rerun`.
   - The file watcher passes `file_change`.
   - `st.rerun()` and a callback's rerun pass `st_rerun`.
   - `st.switch_page` passes `navigation`.
3. `ScriptRunner._rerun_reason_at_run_start` refines it before query params are
   repopulated:
   - an empty session page hash means `initial_load`;
   - a page change or `page_name` means `navigation`;
   - an incoming query string that differs from the session's query params
     means `query_params_change`, via `QueryParams.matches_query_string`.
4. `_call_callbacks` collects the metadata of changed, enabled widgets in its
   existing loop and sets `ctx.rerun_element_type` before callbacks run.
   `create_page_profile_message` combines the reason with `widget_interaction`
   when an element type was recorded.
5. `register_widget` takes a required `element_type`, and every widget passes
   the same literal it uses for its element id. Custom components pass the
   generic `component_instance` / `bidi_component`.
6. Proto: `PageProfile.rerun_reason = 16` and `rerun_element_type = 17`, with
   the rules documented; mirrored as `MetricsEvent` fields 50 and 51.

## Trade-offs

- A single precedence order covers both coalescing and "one run matches
  several reasons". It's simple to document and analyze, at the cost of hiding
  lower-precedence causes.
- A required `element_type` argument forces every future widget to supply one.
  This is a small API cost for internal callers, but no widget can silently
  report an empty type.
- Reconnect reruns can't be told apart from other browser requests without a
  protocol change, so they count as `manual_rerun`.

## Test strategy

- Unit tests: `RerunReason.combine` and coalescing (`script_requests_test`),
  reason inference in `AppSession`, run-start refinement (`script_runner_test`),
  `matches_query_string`, `_rerun_element_type` and `_call_callbacks`
  recording, and page profile field population (`metrics_util_test`).
- Integration through `AppTest` with the real page-profile message: slider, form
  submit, dataframe selection, chart selection, custom component v1,
  `st.rerun`, query-param changes, and `switch_page`.
- Frontend: `MetricsEvent.toJSON()` carries both fields.
- Manual: a multipage app served from a production build, with the tracking
  POSTs captured.
- Overhead: an `AppTest` benchmark with 900 widgets, compared against `develop`.
