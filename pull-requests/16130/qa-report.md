# Lazy Snowpark objects — independent QA report

## Findings

No remaining functional findings in the updated diff.

## Resolved findings

### Resolved — Quoted Snowflake identifier sorting

The adapter now maps the canonical Arrow schema name back to the normalized
Snowpark identifier by column position before building primary and tie-breaker
orderings (`lib/streamlit/dataframe/lazy_df_adapters.py:283-317`). This is safe
for the public path because `load_rows` resolves and caches the canonical schema
before `_query_chunk` (`lib/streamlit/dataframe/lazy_df_adapters.py:236-265`),
and Snowpark `to_pandas()` preserves source column order.

Parameterized regression coverage includes quoted lowercase, spaced, and
embedded-quote identifiers
(`lib/tests/streamlit/dataframe/lazy_df_adapters_test.py:328-353`). Independent
real-package local-mode probes now return `[3, 2, 1]` for descending sorts in
all three cases:

```text
df.columns=['"lower"', 'VALUE']; Arrow=['lower', 'VALUE']; result=[3, 2, 1]
df.columns=['"id with space"', 'VALUE']; Arrow=['id with space', 'VALUE']; result=[3, 2, 1]
df.columns=['"embedded""quote"', 'VALUE']; Arrow=['embedded"quote', 'VALUE']; result=[3, 2, 1]
```

### Resolved — Per-source Snowpark query serialization

A dedicated `_query_lock` now serializes `count()`, Snowpark query-plan
construction, and `to_pandas()` execution for each source
(`lib/streamlit/dataframe/lazy_df_adapters.py:188-200,345-361`). Sources retain
independent locks, so unrelated dataframes can still query concurrently.

The lock ordering is consistent and has no reverse-acquisition path:

- Metadata initialization takes `_lock`, then `_query_lock`.
- Normal chunk execution takes only `_query_lock`.
- The deep-offset warning takes and releases `_lock` before query execution.

Therefore a count can wait behind an active chunk while holding `_lock`, but the
chunk never needs `_lock` to finish and release `_query_lock`. The added
chunk-versus-chunk regression test confirms a maximum of one active query
(`lib/tests/streamlit/dataframe/lazy_df_adapters_test.py:512-525`). An independent
count-versus-chunk interleaving probe completed under timeouts with
`max_active_queries == 1`, confirming serialization without deadlock.

## Requirement verification

- **Registration and optional-dependency safety:** Pass. Snowpark registration
  follows Polars and production code imports no Snowpark modules
  (`lib/streamlit/dataframe/lazy_df_adapters.py:45-53,175-192,345-361`). Real
  Snowpark `DataFrame` and `Table` objects were both detected in local mode.
- **Row count and concurrency:** Pass. `count()` is converted and cached per
  source, metadata initialization remains double-checked, and all Snowpark
  execution is serialized by the per-source query lock
  (`lib/streamlit/dataframe/lazy_df_adapters.py:188-217,345-361`).
- **Schema and first-page cache:** Pass. Schema derives from the unsorted
  1,000-row page under the lock, page zero is sliced/reused only when fully
  covered or known complete, and oversized initial requests re-query
  (`lib/streamlit/dataframe/lazy_df_adapters.py:203-217,236-253`).
- **Pagination and sorting:** Pass. Default all-column ordering,
  active-column-first tie-breaking, range clamping, LIMIT/OFFSET behavior, and
  quoted identifier mapping are covered and independently probed.
- **Ordering fallback and errors:** Pass in mocked coverage. Full ordering
  degrades to primary-only and then unordered, with the final unordered call
  outside the catch so its failure surfaces
  (`lib/streamlit/dataframe/lazy_df_adapters.py:319-343`).
- **Schema consistency:** Pass. Fresh chunks use the shared canonical-schema
  alignment helper (`lib/streamlit/dataframe/lazy_df_adapters.py:265`); cache and
  reordered/type-cast cases are covered.
- **Deep-offset behavior:** Pass. The threshold is strictly greater than
  100,000 and warning state is protected by the source lock
  (`lib/streamlit/dataframe/lazy_df_adapters.py:255-263`). The existing manager
  still short-circuits provably out-of-bounds offsets before `load_rows`.
- **Resolution thresholds and errors:** Pass. Tests cover auto lazy only above
  10,000, forced lazy only above 1,000, automatic fallback on count failure,
  forced-mode API error, and `lazy=False` adapter bypass
  (`lib/tests/streamlit/dataframe/lazy_df_source_test.py:439-519`).
- **Documentation and scope:** Pass. Public `lazy` docs mention Snowpark in auto
  and forced modes (`lib/streamlit/elements/arrow.py:838-853`); internal comments
  were updated. There are no protobuf, frontend, or dependency-file changes.

## Validation run

- `uv run pytest lib/tests/streamlit/dataframe/lazy_df_adapters_test.py lib/tests/streamlit/dataframe/lazy_df_source_test.py lib/tests/streamlit/runtime/dataframe_source_manager_test.py`: **86 passed, 5 skipped**.
- `make python-lint`: **passed**.
- `make python-types`: **passed** (ty and mypy).
- `git diff --check origin/develop`: **passed**.
- Actual-package local-mode probes: plain identifiers, empty dataframes, `Table`
  creation/loading, and quoted-identifier descending sorts passed.
- Independent count-versus-chunk lock probe: completed without timeout and
  reported `max_active_queries == 1`.

Untestable environment gaps: no `SNOWFLAKE_ACCOUNT` or `SNOWFLAKE_PASSWORD` was
available, so real warehouse SQL generation/execution, GEOGRAPHY/GEOMETRY
fallback, warehouse failures, deep-offset cost, and SiS behavior were not
validated. The change adds no credential-gated Snowflake integration test.

## External test recommendation

- Recommend external_test: Yes
- Triggered categories: 9. SiS and Snowflake runtime dependencies
- Evidence:
  - `lib/streamlit/dataframe/lazy_df_adapters.py`: The adapter depends directly on Snowpark identifier normalization, Session concurrency, generated `ORDER BY` + `LIMIT/OFFSET`, pandas conversion, warehouse availability, and query-time ordering errors.
  - `lib/tests/streamlit/dataframe/lazy_df_adapters_test.py`: Mocked fluent-API tests do not validate generated SQL, real Snowflake type behavior, SiS session behavior, or real warehouse execution.
- Suggested external_test focus areas:
  - In a hosted/SiS app, render more than 10,000 Snowpark rows, scroll beyond the old cap, and verify no script rerun.
  - Sort ascending and descending across multiple pages using ordinary and quoted/case-sensitive identifiers, and verify order and non-overlap.
  - Exercise a relation containing an unorderable type so full-order fallback is validated against a real warehouse.
  - Confirm that serialized overlapping chunk requests behave correctly on the minimum supported Snowpark/server versions.
- Confidence: High
- Assumptions and gaps: No Snowflake credentials or hosted SiS fixture were available. Local Snowpark mode validated the public API and identifier mapping but cannot prove real server SQL/error/concurrency behavior.
