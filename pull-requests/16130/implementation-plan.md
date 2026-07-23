# Lazy Snowpark objects for `st.dataframe` — implementation plan

## Planning context

- Feature spec: `.context/attachments/spkC3P/pasted_text_2026-07-23_01-17-22.txt`
- Branch: `lukasmasuch/lazy-snowpark-objects`
- Base: `origin/develop` (`d1bcd4a8e3d392ddee52b3432b3fda182b255a23` at planning time)
- Current worktree at planning time: clean; the branch and `origin/develop` point to the same commit.
- Scope: backend Snowpark native adapter, resolution registration, documentation/comments, and tests. No protobuf or frontend behavior needs to change.

## 1. Feature requirements

Add native lazy loading for unevaluated Snowpark `DataFrame` and `Table` objects passed to `st.dataframe`. Instead of the current eager/capped-preview conversion (`limit(10_000).to_pandas()`), eligible Snowpark objects should remain on Snowflake and serve Arrow row chunks as the browser scrolls or sorts.

The adapter must implement the existing internal `DataframeSource` protocol:

- `row_count`: run `int(df.count())` once per source and cache it. Initialization must be thread-safe because chunk loads execute through `asyncio.to_thread`.
- `schema`: query and cache the first unsorted page (`DEFAULT_PAGE_SIZE == 1_000`) and use the resulting Arrow schema as the canonical schema for every later chunk.
- `sortable`: `True`.
- `access_mode`: `AccessMode.RANDOM_ACCESS`.
- `load_rows(offset, limit, *, sort)`: use Snowpark transformations and execution (`sort`, `limit(..., offset=...)`, `to_pandas`) to fetch only the requested rows, then convert to `pyarrow.Table` and align it with the canonical schema.
- Reuse the cached first page for an unsorted `offset == 0` request only when the cache fully covers the requested limit or contains the complete short result. An oversized initial request must issue a fresh query instead of under-returning.
- Warn once per source when `offset > 100_000`, since Snowflake must scan/skip deep offsets and may consume significant warehouse resources.

Pagination semantics:

1. Prefer a deterministic full ordering over every source column.
2. If a valid server sort is active, put that column first with the requested direction, then use every other column ascending as tie-breakers.
3. If the full ordering fails (for example, due to `GEOGRAPHY`/`GEOMETRY`), retry with only the active sort column.
4. If that also fails, or no active sort exists, execute without `ORDER BY`. The final unordered query must not be swallowed; genuine query failures need to reach the normal chunk-error path.

Resolution behavior is already generic and should apply once the new adapter is registered:

| `lazy` value | Snowpark row count | Expected behavior |
|---|---:|---|
| `False` | any | Keep the current capped-preview/eager path; do not create/use the native adapter. |
| `None` | `<= 10_000` | Keep the current capped-preview/eager path. |
| `None` | `> 10_000` | Return the Snowpark native source and render lazily. |
| `True` | `<= 1_000` | Keep eager rendering as the bounded small-data optimization. |
| `True` | `> 1_000` | Return the Snowpark native source and render lazily. |
| `None` | count unavailable | Log the existing informational fallback and use the capped-preview path. |
| `True` | count unavailable | Raise the existing `StreamlitAPIException` explaining that the row count could not be determined. |

Keep Snowpark optional: detection must continue to be string/type based through `dataframe_util.is_snowpark_data_object`, and product code must not import `snowflake.snowpark`.

Out of scope remains unchanged: materialized row-index tables, other unevaluated backends, lazy `st.data_editor`, lazy selections/Styler/search/filter/export, and protocol/frontend changes.

## 2. Current architecture and reusable patterns

### End-to-end flow already in place

```text
ArrowMixin.dataframe
  -> resolve_lazy_source(data, lazy, ...)
  -> lazy_df_adapters.try_create_native_source(data)
  -> _marshall_lazy_dataframe registers the source and embeds page 0
  -> DataframeSourceManager owns the session-scoped source
  -> frontend BackendOperationRequest asks for an offset/limit/sort chunk
  -> DataframeChunkHandler deduplicates/caps/concurrency-limits the request
  -> asyncio.to_thread(DataframeSourceManager.load_chunk)
  -> SnowparkDataframeSource.load_rows
  -> Arrow IPC response, without a script rerun
```

The render and transport layers are source-agnostic. `LazyDataframe`, `LazyDataframeCache`, `useLazyDataLoader`, and `useLazyColumnSort` already carry source id, row count, first page, offsets, and `SortSpec`; there is no Snowpark-specific protocol or React work.

### Existing patterns to follow

- `lib/streamlit/dataframe/lazy_df_adapters.py`
  - `try_create_native_source` is the only native-adapter registry.
  - `PolarsLazyFrameSource` demonstrates optional-dependency-safe `Any` typing, lazily cached row count/schema, and a lock around first initialization.
  - `_align_to_schema` is the shared safeguard for field order/type drift between chunks.
- `lib/streamlit/dataframe/lazy_df_source.py`
  - `DataframeSource` defines the exact protocol and specifies that unknown sort columns are ignored.
  - `_get_native_row_count` owns count-failure behavior.
  - The native-resolution branch already implements the 10,000-row auto threshold and 1,000-row forced threshold.
- `lib/streamlit/elements/arrow.py`
  - `_marshall_lazy_dataframe` resolves metadata and page 0 before registration. Calling `load_rows(0, DEFAULT_PAGE_SIZE)` will reuse the Snowpark schema probe/first-page cache.
  - If any first-page work fails, no source is retained.
- `lib/streamlit/runtime/dataframe_source_manager.py`
  - Validates session ownership, caps limits at `MAX_CHUNK_ROWS == 10_000`, and short-circuits `offset >= row_count` with a schema-only Arrow table. Therefore the adapter does not issue provably out-of-bounds deep-offset queries.
- `lib/streamlit/runtime/dataframe_chunk_handler.py`
  - Runs blocking source work in worker threads, allows at most four concurrent requests per source, and coalesces identical in-flight requests. This is why source property initialization and one-shot state must be thread-safe.
  - Converts unexpected Snowflake errors into the existing generic frontend chunk error after logging server-side details.
- `lib/streamlit/dataframe_util.py`
  - `is_snowpark_data_object` recognizes both Snowpark `DataFrame` and `Table` without importing Snowpark.
  - The current fallback is `data.limit(_MAX_UNEVALUATED_DF_ROWS).to_pandas()` and remains the behavior for `lazy=False`, small auto/forced results, AppTest, and failed `lazy=None` row-count resolution.

### Relevant history

- The adapter and mocked tests existed immediately before commit `2ef11ab754` (`Defer Snowpark lazy dataframe adapter to a follow-up`). Its parent version can be inspected with:
  - `git show 2ef11ab754^:lib/streamlit/dataframe/lazy_df_adapters.py`
  - `git show 2ef11ab754^:lib/tests/streamlit/dataframe/lazy_df_adapters_test.py`
- Reversing the relevant parts of `git show 2ef11ab754` restores the intended adapter, documentation wording, comments, and fake-based tests without reviving unrelated MultiIndex changes made by the same commit.
- Commit `e7a567be14` added the important bounded first-page reuse rule: reuse is valid only when `limit <= cached.num_rows` or `cached.num_rows < DEFAULT_PAGE_SIZE`.
- The current file names and APIs still match that final prototype, so it can be lifted largely as-is. Improve the warning flag to be truly one-shot under concurrent worker threads and test the emitted log, not only the private boolean.

### Snowpark public API validation

The current official Snowpark Python documentation confirms the exact dependency-free calls used by the prototype:

- `DataFrame.count()` executes the query and returns the total row count.
- `DataFrame.columns` returns a list of Snowflake identifier strings.
- `DataFrame.sort(*cols, ascending=[...])` accepts string column names and a per-column list of booleans.
- `DataFrame.limit(n, offset=m)` creates a LIMIT/OFFSET transformation.
- `DataFrame.to_pandas()` executes the transformed query and returns a pandas dataframe.

References:

- https://docs.snowflake.com/en/developer-guide/snowpark/reference/python/latest/snowpark/api/snowflake.snowpark.DataFrame.count
- https://docs.snowflake.com/en/developer-guide/snowpark/reference/python/latest/snowpark/api/snowflake.snowpark.DataFrame.columns
- https://docs.snowflake.com/en/developer-guide/snowpark/reference/python/latest/snowpark/api/snowflake.snowpark.DataFrame.sort
- https://docs.snowflake.com/en/developer-guide/snowpark/reference/python/latest/snowpark/api/snowflake.snowpark.DataFrame.limit
- https://docs.snowflake.com/en/developer-guide/snowpark/reference/python/latest/snowpark/api/snowflake.snowpark.DataFrame.to_pandas

## 3. Exact files to modify

### Product code and public documentation

1. `lib/streamlit/dataframe/lazy_df_adapters.py` — substantive implementation.
   - Restore the module-docstring bullet describing Snowpark offset mode.
   - Register `dataframe_util.is_snowpark_data_object(data)` after the Polars check.
   - Add `SnowparkDataframeSource` with cached count/schema/first page, deterministic ordering and fallback helpers, schema alignment, clamped offset/limit, and thread-safe deep-offset warning state.
2. `lib/streamlit/elements/arrow.py` — docstring only.
   - In the public `lazy=None` documentation, name Snowpark dataframes alongside Polars `LazyFrame` as unevaluated objects that become lazy above 10,000 rows.
   - In the `lazy=True` documentation, name Snowpark as a native-access example.
3. `lib/streamlit/dataframe/lazy_df_source.py` — comments/docstrings only.
   - Update `_try_create_native_source` and the numbered native-resolution comment to enumerate Polars `LazyFrame` and Snowpark `DataFrame`/`Table`.
   - Do not change the generic resolution logic or thresholds.
4. `lib/streamlit/runtime/dataframe_source_manager.py` — comment only.
   - Restore Snowpark as the concrete example explaining why out-of-bounds deep offsets are short-circuited.

### Tests

5. `lib/tests/streamlit/dataframe/lazy_df_adapters_test.py` — substantive mocked unit coverage and optional real integration coverage.
   - Restore/add a lightweight fake implementing `columns`, `count`, `sort`, `limit(n, offset=...)`, and `to_pandas`, with shared call recording and configurable ordering failures.
   - Add adapter behavior, fallback, cache, warning, detection, and concurrency tests listed below.
   - If the credential-gated integration test is included, reuse `tests.testutil.create_snowpark_session` and the repository's existing `SNOWFLAKE_ACCOUNT`/`SNOWFLAKE_PASSWORD` skip pattern.
6. `lib/tests/streamlit/dataframe/lazy_df_source_test.py` — focused resolution coverage.
   - Reuse the existing monkeypatched `_try_create_native_source` pattern to identify a Snowpark-shaped native source and explicitly verify the auto/forced thresholds plus count-failure fallback/raise behavior.
   - Avoid duplicating the full adapter fake here; a minimal configurable protocol stub is enough because adapter construction/query behavior belongs in `lazy_df_adapters_test.py`.

### Files intentionally not modified

- No `.proto` or generated protobuf files: the existing lazy dataframe messages are backend-source agnostic.
- No frontend TypeScript or Playwright files for the default suite: the existing lazy dataframe frontend/E2E tests already validate rendering, scroll loading, sorting, and no-rerun transport independent of source type.
- No `dataframe_util.py` changes: Snowpark detection and capped-preview conversion already exist.
- No dependency/lockfile changes: Snowpark remains an optional/integration dependency.
- No shared `lib/tests/streamlit/data_mocks/snowpark_mocks.py` change: the adapter test fake needs a richer fluent API and is best kept local to the adapter tests.

## 4. Ordered implementation steps

1. Restore the registry and class skeleton in `lazy_df_adapters.py` from the pre-`2ef11ab754` prototype, retaining optional imports and `Any` typing.
2. Implement thread-safe lazy metadata:
   - Initialize `_row_count`, `_schema`, `_initial_table`, `_warned_deep_offset`, and `_lock`.
   - Double-check inside the lock before calling `count()` or querying page 0.
   - Keep caches per source only; a new source on a rerun should recount because the underlying query result may have changed.
3. Implement `_execute_chunk`:
   - Apply `sort(*ordered, ascending=ascending)` only when an ordering list is non-empty.
   - Clamp offset and limit to non-negative values.
   - Apply `limit(limit, offset=offset)`, call `to_pandas`, and convert with `pa.Table.from_pandas(..., preserve_index=False)`.
4. Implement `_query_chunk` ordering:
   - Normalize `self._df.columns` to strings.
   - For a known active sort column, build full ordering `[active, *others]` with directions `[not descending, True, ...]` and primary-only fallback `[active]`.
   - For no/unknown active sort, build all-column ascending ordering and no primary fallback.
   - Catch/log the full-order execution failure, then catch/log primary-only failure if applicable, and finally run unordered outside a catch.
5. Implement `schema` and `load_rows`:
   - Schema initialization queries the unsorted page 0 through `_query_chunk` and stores both the table and schema under the lock.
   - `load_rows` resolves schema first, reuses/slices the first-page cache only when it fully covers the request, otherwise queries and calls `_align_to_schema`.
   - Guard the warning flag with the lock so concurrent deep requests cannot log more than once. Do not hold the lock during the Snowflake chunk query.
6. Register Snowpark after Polars in `try_create_native_source` and update adapter enumeration comments/docstrings.
7. Update the public `st.dataframe(..., lazy=...)` docstring and the manager's deep-offset comment.
8. Restore and strengthen the fake-based adapter tests.
9. Add focused resolution tests while leaving `resolve_lazy_source` unchanged unless a test exposes a real integration defect.
10. Add the credential-gated Python integration test if the PR is expected to exercise the repository's existing Snowflake-enabled integration CI. Treat inability to run it locally as a skip, not as a reason to weaken the unit suite.
11. Run targeted tests and full changed-file validation. No `make protobuf`, frontend build, or local browser E2E run should be necessary for this adapter-only change.

## 5. Key decisions and trade-offs

### Offset mode versus materialization

Use `ORDER BY` plus `LIMIT/OFFSET`, as specified. It has no temporary-table lifecycle and minimal Snowpark-specific code, but deep offsets can rescan/skip many rows. `RANDOM_ACCESS` remains accurate as a capability statement (arbitrary ranges can be requested), not a performance guarantee.

### Determinism versus type compatibility

Ordering by all columns provides a total order for non-identical rows and prevents page overlap/gaps caused by arbitrary result order. All-column ordering is more expensive and not legal for every Snowflake type, so the adapter deliberately degrades to primary-only and then unordered execution. Logging each degradation preserves observability. Identical rows are interchangeable; changes to the underlying relation between requests can still change pagination and are not solved by this adapter.

### Schema from actual result data

Derive Arrow schema from a real first-page `to_pandas()` result rather than translating Snowpark `StructType`. This reuses the exact pandas-to-Arrow conversion used by every chunk, avoids importing Snowpark types, and makes the first query double as the initial browser payload. The cost is one page query even for schema discovery.

### Cache boundaries

Cache count, schema, and page 0 only inside one registered source. Do not cache whole sorted result sets or counts across script reruns. The source manager already replaces the source on rerun/coordinate reuse, avoiding stale Snowflake snapshots and cleanup complexity.

### Optional dependency boundary

Do not use `snowflake.snowpark.functions.col` or other Snowpark imports. Public fluent methods on the detected object are enough and preserve Streamlit's install behavior without the Snowflake extra.

### Error semantics

Only ordering errors are candidates for graceful retry. The final unordered `limit(...).to_pandas()` call must surface failures (credentials, warehouse, invalid SQL, connectivity) to the generic chunk handler. Likewise, count failures retain the existing distinction between auto fallback (`lazy=None`) and explicit-request error (`lazy=True`).

### Warning semantics

The spec promises a one-shot warning per source. Because worker-thread loads can be concurrent, setting/checking `_warned_deep_offset` should be protected by the source lock. Use `caplog` to assert one warning over repeated calls, instead of testing only private state.

## 6. Test strategy

### Mocked unit tests — required, no Snowflake account

In `lazy_df_adapters_test.py`, cover:

1. `row_count` delegates to `count()`, coerces to `int`, caches the result, and a newly constructed source recounts.
2. Concurrent first `row_count` reads execute `count()` once.
3. `schema` is derived from page 0, exposes expected fields, caches the page, and reports `sortable=True`/`RANDOM_ACCESS`.
4. `load_rows(offset, limit)` sends the requested `limit`/`offset` and returns the expected Arrow row range.
5. Unsorted paging orders by every column ascending.
6. Active ascending/descending sort puts the requested column first and uses all remaining columns as ascending tie-breakers.
7. An unknown sort column is ignored and falls back to the normal all-column ascending order.
8. If a non-primary column is unorderable, full ordering fails and the active sort column alone succeeds.
9. If full and primary ordering both fail, the unordered final attempt succeeds; if that final query itself fails, the error propagates.
10. The schema probe succeeds through unordered fallback when every column is unorderable.
11. Page-0 cache reuse issues no second query for the normal initial page and returns only the requested slice.
12. A page-0 request larger than a full cached page issues a fresh query, while a short cached dataset is recognized as complete.
13. Later chunks are passed through `_align_to_schema` so column order/types match the canonical schema where possible.
14. Deep offsets emit exactly one warning per source and normal/out-of-bounds behavior remains owned by the manager.
15. `try_create_native_source` returns `SnowparkDataframeSource` when `is_snowpark_data_object` is true, still prioritizes Polars correctly, and returns `None` for unsupported objects.

In `lazy_df_source_test.py`, cover or explicitly parameterize:

- `lazy=None` returns the Snowpark-shaped native source above 10,000 and returns `None` at 10,000.
- `lazy=True` returns it above 1,000 and returns `None` at 1,000.
- A throwing/unknown Snowpark row count returns `None` for `lazy=None` and raises the existing `StreamlitAPIException` for `lazy=True`.
- `lazy=False` bypasses native-source creation.

Several generic native-source tests already prove the threshold and unknown-count implementation. Prefer parameterizing/reusing them rather than cloning assertions; the new Snowpark naming should make the intended coverage explicit.

### Real Snowflake Python integration — credential gated

Recommended test location: `lib/tests/streamlit/dataframe/lazy_df_adapters_test.py` (or a narrowly named adjacent integration test module if separation is clearer).

- Mark `pytest.mark.require_integration`.
- Skip unless both `SNOWFLAKE_ACCOUNT` and `SNOWFLAKE_PASSWORD` are present, matching `test_verify_snowpark_integration` in `dataframe_util_test.py`.
- Reuse `create_snowpark_session()`.
- Build a small deterministic Snowpark relation, instantiate `SnowparkDataframeSource` directly, and assert count/schema, two non-overlapping offset pages, descending active sort, and `Table`/cached-result compatibility.
- Keep it small to avoid unnecessary credits; threshold behavior belongs in mocked resolution tests and does not require 10,001 real rows.

The repository's `python-integration-tests` workflow already installs `snowflake-snowpark-python` and forwards the two credentials, so no workflow or dependency changes are needed.

### Browser E2E

No new default/local Playwright test is needed: there is no frontend/protocol change, and `e2e_playwright/st_dataframe_lazy_test.py` already covers initial render, scroll chunking without rerun, and server-side sorting for the generic source contract.

The external-risk assessment does recommend a hosted test because the new behavior depends on real Snowflake/SiS execution. If a preconfigured external app is available, validate a Snowpark result larger than 10,000 rows through initial render, scrolling beyond the old preview cap, and header sorting, while confirming the app run counter does not increase. This is a hosted test-fixture requirement, not a reason to add a fake Snowpark browser app to the local suite.

### Validation commands

Run from the repository root:

```bash
uv run pytest lib/tests/streamlit/dataframe/lazy_df_adapters_test.py
uv run pytest lib/tests/streamlit/dataframe/lazy_df_source_test.py
uv run pytest lib/tests/streamlit/runtime/dataframe_source_manager_test.py
make python-lint
make python-types
make check
```

When integration dependencies/credentials are available, also run the targeted integration test with the repository's integration environment. Do not run `uv run pytest` directly on `e2e_playwright`; if a hosted/local E2E is later added, use `make run-e2e-test <filename>` per repository policy.

## 7. External test recommendation

- Recommend external_test: Yes
- Triggered categories: 9. SiS and Snowflake runtime dependencies
- Evidence:
  - `lib/streamlit/dataframe/lazy_df_adapters.py`: the planned adapter directly depends on Snowpark query execution, column identifier behavior, sort semantics, LIMIT/OFFSET, pandas conversion, session credentials, and warehouse availability.
  - `lib/tests/streamlit/dataframe/lazy_df_adapters_test.py`: mocked fluent-API tests cannot fully prove behavior of real Snowflake types, generated SQL, query-time ordering failures, or a SiS-hosted session.
- Suggested external_test focus areas:
  - In an externally hosted/SiS app with a configured Snowpark session, render more than 10,000 rows and scroll beyond the former preview limit without causing a script rerun.
  - Sort a column and fetch multiple pages, checking ordering and non-overlap through the real Snowflake backend; include an unorderable type where a stable fixture is feasible.
- Confidence: High
- Assumptions and gaps: The branch has no implementation diff yet, so evidence is based on the specified changes and exact pre-removal prototype. The current generic external Playwright harness does not provision a Snowflake session/table; a hosted fixture is needed. Credential-gated Python integration is the immediately actionable real-backend coverage.

## 8. Completion criteria

- Snowpark `DataFrame` and `Table` detection produces `SnowparkDataframeSource` without importing Snowpark.
- All protocol properties and chunk behavior match the spec, including deterministic ordering/fallbacks, schema alignment, first-page reuse, and a thread-safe one-shot deep-offset warning.
- The existing generic resolution path yields the documented 10,000/1,000 thresholds and count-failure semantics.
- Public/internal docs accurately enumerate Snowpark support.
- Targeted unit tests, Python lint, Python types, and changed-file checks pass.
- No protobuf/frontend/dependency artifacts change.
- Any omitted real Snowflake or hosted external test is explicitly recorded as an environment-dependent gap, with the mocked tests remaining sufficient for deterministic local CI coverage.
