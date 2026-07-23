# Lazy Snowpark objects — final independent review

## Review outcome

**Blocking findings: None.**

The adapter otherwise matches the feature specification and implementation plan:
registration remains optional-dependency-safe, count/schema/page-zero caching is
thread-safe within one source, quoted Snowflake identifiers are mapped back by
column position, full/primary/unordered query fallback preserves the specified
error semantics, later chunks are aligned to the canonical schema, and the
public/internal documentation accurately describes thresholds and limitations.
The implementation is contained to the backend adapter and documentation; it
does not introduce unnecessary protobuf or frontend changes.

## Latest resolution

### Resolved — Snowpark column/schema resolution uses the shared session lock

- `lib/streamlit/dataframe/lazy_df_adapters.py:305-309` now reads
  `self._df.columns` while holding the shared session query lock, covering the
  session-backed schema analysis used by the minimum supported Snowpark
  versions.
- That lock scope ends at line 309. `_query_chunk` builds its local ordering
  after releasing it, and `_execute_chunk` independently acquires the lock at
  lines 376-386. The non-reentrant `threading.Lock` is therefore never acquired
  recursively.
- `lib/tests/streamlit/dataframe/lazy_df_adapters_test.py:140-147,195-228`
  instruments both metadata access and row execution through the shared fake
  session counter.
- The cross-source regression at
  `lib/tests/streamlit/dataframe/lazy_df_adapters_test.py:550-565` starts with
  two cold sources, installs the barrier before either `load_rows` call, and
  performs no sequential schema prewarming. Without the metadata lock, both
  `columns` calls can meet the barrier concurrently and record
  `max_active_queries == 2`; with the fix, the first call holds the shared lock
  until its metadata access finishes, and the assertion remains 1. The test
  therefore detects the previously uncovered cross-source path.
- Lock ordering remains acyclic: metadata initialization may hold one source's
  `_lock` while taking the shared query lock, but no code holding the shared
  query lock takes a source metadata lock or the weak-registry guard. Separate
  source metadata locks cannot create a cycle because both only wait in the
  same direction on the shared query lock.

The metadata concurrency finding is fully resolved. No blocking or required
actionable finding remains.

Relevant supported-version source:

- https://github.com/snowflakedb/snowpark-python/blob/v1.17.0/src/snowflake/snowpark/dataframe.py (`DataFrame.columns` and `DataFrame.schema`)
- https://github.com/snowflakedb/snowpark-python/blob/v1.17.0/src/snowflake/snowpark/_internal/analyzer/snowflake_plan.py (`SnowflakePlan.attributes`)
- https://github.com/snowflakedb/snowpark-python/blob/v1.17.0/src/snowflake/snowpark/_internal/analyzer/schema_utils.py (`analyze_attributes` delegates to session query/metadata APIs)

## Resolved findings

### Resolved — Snowpark execution is serialized across sources sharing a session

- `lib/streamlit/dataframe/lazy_df_adapters.py:47-73` now maintains a guarded
  `WeakKeyDictionary` from the public Snowpark session object to its query lock.
  The check-and-create operation is atomic under
  `_SNOWPARK_SESSION_LOCKS_GUARD`, so concurrent adapter construction cannot
  produce different locks for the same session.
- `lib/streamlit/dataframe/lazy_df_adapters.py:204-226,371-386` assigns that
  shared lock to every source and uses it for both `count()` and the
  `sort`/`limit`/`to_pandas` portion of chunk execution. Dataframes from
  independent sessions retain independent locks. Column/schema resolution now
  uses the same lock as documented above.
- The weak-key registry is lifecycle-friendly: the stored lock value does not
  reference its session key, and the adapter's dataframe is the only expected
  strong ownership path. An independent GC probe confirmed that registry
  entries disappear after the dataframes/sessions are released.
- Missing, unhashable, or non-weak-referenceable session objects safely use the
  process-wide fallback lock (`lib/streamlit/dataframe/lazy_df_adapters.py:59-73`).
  This is conservative—unusual implementations lose parallelism but cannot
  bypass serialization—and the fallback retains no session objects. Independent
  probes covered all three fallback cases.
- The implementation remains optional-dependency-safe: it uses only `getattr`,
  `weakref.WeakKeyDictionary`, and `threading`; it does not import Snowpark.
- Lock ordering is deadlock-free within the reviewed code. Registry lookup
  releases the global guard during construction, before any metadata/query work.
  Metadata initialization takes the per-source `_lock` and then the shared query
  lock; normal chunk execution takes only the shared query lock. No path takes a
  metadata lock or registry guard while holding the query lock.
- `lib/tests/streamlit/dataframe/lazy_df_adapters_test.py:550-565` constructs two
  dataframe/source instances over one `_FakeSnowparkSession`, overlaps their
  requests with a barrier, and verifies `max_active_queries == 1`. The original
  same-source regression remains at lines 534-547. Static inspection confirms
  that `row_count` and `_execute_chunk` use the same assigned lock; the fake now
  directly instruments metadata and row execution, though not `count()`.

The session-lock identity, lifecycle, optional-dependency boundary, fallback,
metadata coverage, and acquisition order are sound.

Snowflake references used to validate the supported-version risk:

- https://docs.snowflake.com/en/release-notes/clients-drivers/snowpark-python-2024#version-1-24-0-2024-10-28
- https://docs.snowflake.com/en/developer-guide/snowpark/reference/python/1.17.0/snowpark/api/snowflake.snowpark.DataFrame.session

## Non-blocking observations

- `lib/streamlit/dataframe/lazy_df_adapters.py:350-369` retries the full
  ordering on every chunk even after the source has already demonstrated that
  an all-column `ORDER BY` is unsupported. For a relation containing
  `GEOGRAPHY`/`GEOMETRY`, every unsorted page incurs a failed remote attempt
  before the unordered fallback; a valid primary sort likewise incurs a failed
  full-order attempt before every page. This is consistent with the written
  fallback specification, so it is not a correctness blocker, but it can add
  repeated latency and warning stack traces. Caching a proven ordering
  limitation is potentially useful follow-up work, provided transient query
  errors are not mistaken for permanent ordering incompatibility.
- The identifier mapping at
  `lib/streamlit/dataframe/lazy_df_adapters.py:309-343` is appropriately based
  on the canonical Arrow schema and maps back to Snowpark's exact normalized
  identifier by position. The quoted-lowercase, spaced, and embedded-quote
  regression cases at
  `lib/tests/streamlit/dataframe/lazy_df_adapters_test.py:350-375` cover the
  previously reported failure mode.
- The `_lock` then `_query_lock` acquisition order at
  `lib/streamlit/dataframe/lazy_df_adapters.py:220-241` has no reverse path in
  this class. Normal chunk execution only takes the query lock, and the
  deep-offset warning releases `_lock` before querying, so no intra-source
  deadlock was found.
- There is no credential-gated real-Snowflake test in the diff. The mocked suite
  provides good deterministic unit coverage but cannot validate generated SQL,
  real warehouse ordering failures, actual identifier behavior across the
  minimum supported Snowpark versions, or SiS session behavior. This omission
  is not itself blocking because the feature spec classifies integration
  coverage as optional, but the external test below is recommended.

## Validation

- Read the full feature spec, implementation plan, updated QA report, and diff
  against `origin/develop`.
- Ran:
  `uv run pytest lib/tests/streamlit/dataframe/lazy_df_adapters_test.py lib/tests/streamlit/dataframe/lazy_df_source_test.py lib/tests/streamlit/runtime/dataframe_source_manager_test.py`
- Result after the metadata-lock fix: **87 passed, 5 skipped**. The skipped tests
  include optional integration coverage; no Snowflake credentials/package were
  available in this environment.
- Independent lock probes passed for same-session identity, different-session
  independence, weak-registry cleanup after garbage collection, and fallback
  behavior for missing, unhashable, and non-weak-referenceable sessions.
- `git diff --check origin/develop` passes.

## Actionability summary

- **Required before merge:** None; no blocking or required actionable findings
  remain.
- **Actionable test follow-up:** add real Snowflake/SiS external coverage for
  pagination, sort identifiers, fallback behavior, and overlapping sources.
- **Optional optimization:** remember a proven per-source ordering limitation
  to avoid retrying the same invalid full `ORDER BY` on every page. This should
  not block the current feature once the session-lock issue is fixed.

## External test recommendation

- Recommend external_test: Yes
- Triggered categories: 9. SiS and Snowflake runtime dependencies
- Evidence:
  - `lib/streamlit/dataframe/lazy_df_adapters.py`: The adapter directly relies on Snowpark session concurrency, normalized identifiers, generated `ORDER BY` + `LIMIT/OFFSET`, pandas conversion, warehouse availability, and query-time ordering failures.
  - `lib/tests/streamlit/dataframe/lazy_df_adapters_test.py`: Mocked fluent-API tests validate shared-session serialization structurally but do not validate generated SQL, real Snowflake types and identifiers, real Snowpark session behavior, SiS runtime behavior, or warehouse execution.
- Suggested external_test focus areas:
  - In a hosted/SiS app with one configured Snowpark session, render two results larger than 10,000 rows and issue overlapping scroll/sort requests, verifying correct chunks and no script reruns.
  - Sort ascending and descending across multiple pages using ordinary and quoted/case-sensitive identifiers, checking ordering and non-overlap through a real Snowflake backend.
  - Exercise a relation containing an unorderable type so full-order and primary/unordered fallback behavior is validated against a real warehouse.
  - Run on the minimum supported Snowpark/server configuration, or explicitly enable and disable thread-safe sessions, to verify serialization compatibility.
- Confidence: High
- Assumptions and gaps: No Snowflake credentials, Snowpark package, or hosted SiS fixture were available in this workspace. Session-lock identity, lifecycle, fallback, and concurrency were verified with the unit fake and independent probes, but real Snowpark behavior still requires external validation.
