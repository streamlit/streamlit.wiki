# Agent API live validation — issues.streamlit.app (2026-11-04)

About 125 HTTP calls to `https://issues.streamlit.app/~/+/_stcore/agent/interact`, plus malformed-input probes against a local develop server with `server.baseUrlPath = "~/+"`. This was triaged together with four agent evaluations over MCP (ChatGPT ×2, Claude ×2).

## Works as specified

- **Base path:** creating a session over `/~/+/` works. `data.url` (`../../media/<id>`) resolves under the prefix and serves `application/vnd.apache.arrow.stream`. A trailing-slash request gets a relative `308 ../interact`.
- **Errors:** about 30 malformed or wrong requests each got a precise error saying what to do next. They covered bad JSON, a BOM, UTF-16, NaN, deep nesting, lone surrogates, an empty or listed trigger, wrong types, unknown keys, sessions and pages, a Python path as `page`, `widget_state` on a creating call, a stale key (`not_on_page`), and a bad timezone.
- **Widget values:** out-of-range numbers and malformed dates reset to the default, fractions are truncated, off-step values are accepted, and reversed date ranges are kept. All of this is the documented v1 contract, which #17782 changes.
- **Timeouts and concurrency:** `wait_timed_out` chains collected runs of up to about 3 minutes. A second request during a run gets `session_busy`.
- **Parallel fragments:** `@st.fragment(parallel=True)` settles before the snapshot returns (checked locally).
- **Deep links:** `query_params` on a creating call opens the linked issue.

## Findings that changed the docs (#17880)

- **Silently dropped value:** a batch that sets a date range and the "Show top" slider re-keys the slider (`max_value` 488 → 19), and the slider's value is dropped with a `200`. The MCP description now says so, and spec follow-up #11 proposes reporting it.
- **`support` and `fragment` unexplained:** MCP clients have no output schema. Both are now explained in the `interact` description.
- **Stuck session:** GitHub stats ran for more than 7.5 minutes on a cold cache (a git clone plus git-fame). The session answered every other request with `session_busy`. Spec #4 now puts replacing a stuck run first.

## Snapshot size by page (bytes)

| Page | Total | Table previews | Options | `pages` |
| --- | --: | --: | --: | --: |
| Issue explorer, `?issue=gh-16069` | 155,323 | — | 143,068 | 1,834 |
| Load testing | 117,028 | 61,800 | 154 | 1,834 |
| Frontend bundle analysis | 81,717 | 54,020 | 56 | 1,834 |
| Playwright test stats | 59,076 | 42,598 | 56 | 1,834 |
| AI workflow usage | 52,388 | 32,173 | 126 | 1,834 |
| Open issues | 43,905 | 35,476 | 3,273 | 1,834 |
| Wheel size | 32,779 | 25,729 | 56 | 1,834 |
| Community PRs | 31,258 | 5,452 | 12,568 | 1,834 |

Previews dominate most pages, which is why spec #9 now ranks the preview byte budget and a lower default row count first. Apps can already set `server.agentPreviewRows`.

## Not Streamlit issues

- **Community Cloud proxy:** a POST with an `Origin` header gets a proxy-made `500` with no `Server: uvicorn` header. Locally the same request is `403 origin_not_allowed`.
- **st-issues app bugs:**
  - `issue_explorer.py` caches the first query params in session state, so later `query_params` are ignored.
  - The "Show top" slider raises with equal bounds when "Closed by" matches one closer.
  - "Reactions" includes comments.
  - The spec renderer and wiki badges link `#N` references to the wrong issues.
- **ChatGPT's error envelope:** ChatGPT wraps `isError: true` results as `INVALID_ARGUMENT` with its own `structuredContent`. The server sends text only.
- **Unexplained restart:** the app restarted once during testing, at about 21:16 UTC. No request that reached it in that window was unusual, and the cause is unknown.
