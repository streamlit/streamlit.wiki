# Planned page-profile telemetry additions

## Why

A performance baseline built from today's `PageProfile` telemetry scores deployed apps over the last 28 days. Each app is scored on its 75th-percentile run, against thresholds adapted from Core Web Vitals:

- 57% of apps have good first loads and 30% poor.
- Only 10% have good same-page reruns.
- Results vary widely by hosting platform.

User code dominates the time in slow runs. But the current data can't say why, and it can't say what users actually wait for. The timings start when the script starts and end when the browser handles the `PageProfile` message. "User code" also lumps caching, query waits and platform costs together.

There are five planned additions, each a separate draft PR in streamlit/streamlit. Each one answers a question the baseline can't.

## 1. Rerun reason

- **Question:** which reruns are user interactions? Interaction latency needs its own thresholds, and today it's mixed with `st.rerun()`, timed fragments and file changes.
- **Fields:** one value from a fixed set per run: first load, widget interaction, `st.rerun()`, page navigation, timed fragment, query-parameter change, file change or "Rerun" menu action, and unknown. Reasons may be merged or split where the code shows a real distinction. A documented rule covers coalesced rerun requests.
- **Triggering element type:** for widget interactions, the element type of the widget that triggered the run (for example `slider`, `vega_lite_chart` or `dataframe`), so chart-selection latency can be scored on its own. When several widgets changed (a form submit, or coalesced requests), the triggering widget is preferred, otherwise "multiple". Custom components record only the generic component type.
- **Where it's set:** backend, from `RerunData` and the BackMsg handling. The triggering widget comes from the change check that already runs before each rerun, so it adds no extra pass; the element type is kept with each widget's metadata.

## 2. Cache stats

- **Question:** is the slow work outside the cache, were caches cold (and was the process new), or are hits themselves slow?
- **Fields:** per-run totals, separately for `cache_data` and `cache_resource`:
  - calls, hits, misses and stale values served;
  - time computing on misses;
  - time waiting on another caller's computation of the same key;
  - overhead time (hashing arguments, reading results and replaying cached elements, as one total).

  There's also one per-run field: server uptime at the start of the run.
- **Design points:**
  - **No double counting.** User code minus the cache times must be the time spent outside the cache. Cached calls inside tracked commands (such as `cache_resource` inside `st.connection`) are excluded, and so are tracked commands inside cached functions. Only the outermost of nested cached calls adds to the times.
  - **Waits.** A caller that waits on the compute lock and then gets someone else's result counts as a hit, but its wait is recorded separately.
  - **Thread safety.** Totals are accumulated without a shared lock on the hit path, for example per thread and combined when the run's profile is built. This avoids bringing back the hit contention fixed in [#17877](https://github.com/streamlit/streamlit/pull/17877).
- **Limit:** uptime separates "cold because the process is new" from "cold in a long-running process." It can't tell an expired `ttl` from evictions or per-user arguments.
- **Related benchmark:** a performance-suite benchmark measures how hit cost splits and scales with result size. That cost is fixed for a given input, so it isn't recorded as telemetry.

## 3. Browser render timing

- **Question:** what do users actually wait for, on first loads and after interactions?
- **Milestones:**
  - App shell ready and connected (first loads only).
  - First meaningful content: the first app element painted, not Streamlit's own UI or skeletons.
  - Script finished, as today.
  - Fully loaded.

  First loads are measured from navigation start, and reruns from when the rerun request is sent.
- **Visibility rule:** only elements the user can see count toward "fully loaded." That means elements in the viewport, the sidebar only when it's open, and nothing in collapsed expanders, unselected tabs or closed popovers. A viewport-size bucket is recorded so device mix doesn't look like a platform difference.
- **After the script finishes:** three per-run totals for loading element code, drawing (charts and the dataframe grid) and fetching media. On-demand content (lazy dataframe rows, opening tabs and expanders) is timed separately and never counts toward fully loaded.
- **Loading states:** the loading-screen mode, and whether an app-authored indicator (`st.spinner`, `st.status`, `st.progress`) was visible and for how long. Blank and skeleton time are derived from the milestones rather than recorded.
- **Flags:** the page was hidden (background tab), the run was superseded by a newer one, or an element timed out before reporting ready.
- **Scope:** skipped entirely for apps served from local or private addresses. Fixed per-element draw costs are measured by Playwright performance tests instead.
- **Open design decisions, left to a design note in the PR:**
  - how to report milestones that land after `PageProfile` is sent;
  - how asynchronous elements report "ready";
  - the exact definition of "first meaningful content."

  It may be split into stacked PRs, starting with the milestones and the visibility rule.

## 4. CPU time

- **Question:** is slow user code computing or waiting on queries, APIs and locks? And would free-threaded Python help?
- **Fields:** measured with `thread_time()` and `process_time()` over the same spans as the existing wall-clock times:
  - CPU time of the script thread;
  - CPU time inside tracked commands, so user-code CPU time can be derived the same way as wall time;
  - process CPU time, which includes NumPy, Polars and DuckDB thread pools and other sessions on a shared server;
  - CPU time of parallel fragment workers.
- **Limit:** waiting on the GIL counts as waiting, so this can't show GIL contention.

## 5. Data size

- **Question:** do some platforms' apps send more data, and how does transfer time grow with payload size? Are large dataframes and charts a pattern in slow apps?
- **Fields:**
  - bytes and messages received for the run (browser side, from data the browser already has);
  - Arrow bytes, rows and the largest single payload across dataframes, tables, editors and charts (server side, where the size is already known);
  - bytes and messages served as references to messages the browser already has, so payload size can be told apart from bytes actually sent.
- **Rule:** no extra serialization pass to get a size.
- **Limit:** WebSocket compression means bytes on the network can be smaller than the recorded sizes.

## Rules for all five

- **Anonymous:** counts, durations, flags and buckets only. No names, keys, labels, URLs or content.
- **Opt-out respected:** all of them follow `browser.gatherUsageStats`.
- **No behavior changes:** existing fields and how command telemetry is collected stay as they are.
- **Small overhead:** each PR measures and reports its overhead. The cache-hit path and rendering get the closest look.
- **Independent PRs:** each can merge on its own; conflicts in `PageProfile.proto` get resolved as they come.

## Getting the data into analysis

- **Ingestion:** the metrics webhook stores a new top-level event key only after that key is enabled in the ingestion connector. Events sent before then are lost unless backfilled, so keys should be enabled as soon as the field names are final.
- **Transforms:** the downstream models list their columns by name, so each new field has to be added through every layer. The existing `isFragmentRun` field needs the same fix.
- **Proposal:** group each addition's fields under one top-level key in the event, as `browserInfo` already does. That means one connector key and one column at each layer per addition.
- **Timing:** data arrives only after a release, once apps upgrade, and after the pipeline work.

## What this still won't show

- Time before the script starts: container or server start, a hosting platform's own loader, and page load beyond what the render milestones cover.
- Lag that never reaches the server, such as zooming a chart or scrolling a dataframe. The performance suite is a better fit for that.
- Why a query is slow (the warehouse, the network or resource limits). That needs platform-side logs.
