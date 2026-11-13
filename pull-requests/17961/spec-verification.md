# Spec verification: rerun reason in PageProfile telemetry

| Requirement | Status | Where |
|---|---|---|
| Reason for every run, from a fixed set | Met: 9 values | `RerunReason`, `PageProfile.rerun_reason` |
| Coalescing rule documented in the proto | Met: highest precedence wins | `PageProfile.proto` field 16 comment |
| Element type for widget runs, found in `_call_callbacks` | Met | `SessionState._call_callbacks`, `_rerun_element_type` |
| Element type stored on `WidgetMetadata` | Met | `WidgetMetadata.element_type` |
| Several-widgets rule documented | Met: shared type, else trigger widgets' shared type, else `"multiple"` | `PageProfile.proto` field 17 comment |
| Empty for non-widget runs | Met | `create_page_profile_message` |
| Fields in the `server_mode` style, reaching the browser metrics event | Met | `PageProfile.proto`, `MetricsEvent.proto` |
| Anonymous values only, generic type for custom components | Met | element type literals only |
| Respects `browser.gatherUsageStats` | Met: unchanged gate in `ScriptRunner` | |
| No behavior change, existing fields unchanged | Met | |
| Tests for each reason and coalescing | Met | see the implementation plan |
| Element types for slider, chart selection, dataframe selection, form submit, custom component | Met | `page_profile_rerun_reason_test.py` |
| No measurable rerun overhead | Met: within noise at 900 widgets | PR description |
| Check in a running multipage app | Met, with a divergence (below) | |

## Divergences

- **Reason set.** Kept all starting reasons. "File change or Rerun menu" is
  split into `file_change` and `manual_rerun`, because the code tells them apart
  (the file watcher versus a browser request). The R shortcut, a host-requested
  rerun, and a reconnect rerun also count as `manual_rerun`.
- **`MetricsEvent` fields.** The browser builds its event from a separate
  `MetricsEvent` proto, so the fields were added there too (50 and 51). Without
  them they would be dropped from the event. They need data-team sign-off.
- **Manual check environment.** `make debug` passes
  `--browser.gatherUsageStats=false`, and its browser-log forwarding drops large
  `pageProfile` messages. The check therefore ran against a production frontend
  build served by `streamlit run` with usage stats on, and captured the real
  tracking POSTs.
- **Interrupted runs (existing behavior).** When a new request interrupts a
  full-app run, the server clears queued messages as the next run starts, so the
  interrupted run's page profile is usually lost. This affects runs that end in
  `st.rerun()` / `st.switch_page()` (depending on timing) and rapid
  interactions. Events therefore count delivered runs, not interactions, and
  `"multiple"` will be rare in real data.

## QA follow-ups

The QA run is summarized in the PR description.

- **Same-page `st.page_link` with `query_params`.** The frontend doesn't update
  the URL for a same-page link (existing behavior), so the next browser-sent
  run resets the server's query params from the URL. That run is recorded as
  `query_params_change`. From the app's point of view `st.query_params` does
  change on that run. Fixing it means syncing the URL in the frontend, which is
  a behavior change, so it is documented as a limitation instead.
- **Same-page `st.switch_page`.** It is recorded as `navigation`. The proto now
  says that any `st.switch_page` call counts as navigation.
