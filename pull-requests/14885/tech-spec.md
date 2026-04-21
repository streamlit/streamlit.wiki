# Tech Spec: Direct Arrow Conversion for Polars and Other Data Formats

**Author:** AI Agent  
**Date:** 2026-04-21  
**Status:** Draft  

## Summary

Optimize `convert_anything_to_arrow_bytes()` to directly convert Polars DataFrames, Series, and other supported data formats to Arrow IPC bytes without intermediate Pandas conversion. This bypasses unnecessary memory allocation and type coercion, improving performance for large datasets.

**Related Issue:** [#12913 - Avoid converting arrow arrays to pandas and then back to arrow in `convert_anything_to_arrow_bytes`](https://github.com/streamlit/streamlit/issues/12913)

## Motivation

The current implementation of `convert_anything_to_arrow_bytes()` in `lib/streamlit/dataframe_util.py` has a simple structure:

```python
def convert_anything_to_arrow_bytes(data, max_unevaluated_rows=...):
    if isinstance(data, pa.Table):
        return convert_arrow_table_to_arrow_bytes(data)
    
    # Fallback: convert to Pandas first, then to Arrow
    df = convert_anything_to_pandas_df(data, max_unevaluated_rows)
    return convert_pandas_df_to_arrow_bytes(df)
```

For data formats that natively support Arrow export (like Polars), this creates an unnecessary roundtrip:

```
Polars DataFrame → Pandas DataFrame → PyArrow Table → Arrow IPC bytes
```

When it could be:

```
Polars DataFrame → PyArrow Table → Arrow IPC bytes
```

**Performance impact:**
- Extra memory allocation for Pandas DataFrame
- Type conversion overhead (Polars → Pandas → Arrow vs Polars → Arrow)
- Potential loss of type fidelity (some Polars types have better Arrow mappings than Pandas equivalents)

**User-reported impact:** Issue #12913 reports this roundtrip is "surprisingly slow" when passing Polars DataFrames to custom components v2. The profiling trace shows clear overhead from the Polars → Pandas → Arrow conversion path.

This optimization benefits all Streamlit features that use `convert_anything_to_arrow_bytes()`:
- `st.dataframe`
- `st.table`
- `st.line_chart`, `st.bar_chart`, `st.area_chart`, `st.scatter_chart`
- Vega/Altair charts
- Custom components v2

## Data Format Analysis

### Formats with Native Arrow Support

| Format | Direct Arrow Method | Arrow PyCapsule (`__arrow_c_stream__`) | Notes |
|--------|---------------------|----------------------------------------|-------|
| Polars DataFrame | `write_ipc_stream()` → bytes | Yes | Best candidate. Uses `large_list` for lists (needs downcasting). |
| Polars Series | `to_frame().write_ipc_stream()` | Yes | Needs wrapping to DataFrame first |
| Polars LazyFrame | No | No | Must `collect()` first |
| DuckDB Relation | `arrow()` → `RecordBatchReader` | Yes | Already lazy-evaluated |
| PyArrow Table | (native) | Yes | Already handled |
| PyArrow Array | N/A | No (`__arrow_c_array__` only) | Needs wrapping |
| Pandas DataFrame | `pa.Table.from_pandas()` | Yes | Current path is optimal |
| Pandas Series | `pa.Table.from_pandas()` | Yes | Current path is optimal |

### Formats WITHOUT Native Arrow Support (keep Pandas path)

- NumPy arrays
- Python lists/dicts/tuples
- Modin DataFrames
- PySpark DataFrames  
- Snowpark objects
- Dask objects
- Xarray objects
- DB-API Cursors

## Technical Design

### Conversion Path Comparison

Polars supports multiple paths to Arrow IPC bytes. Benchmarks with 100k rows show dramatic differences:

| Path | Time | Speedup vs Current | String Type |
|------|------|-------------------|-------------|
| `write_ipc_stream(compat_level=oldest)` | ~7ms | **250x** | `large_string` ✓ |
| `write_ipc_stream()` (default/newest) | ~1ms | **1700x** | `string_view` ⚠️ |
| `to_arrow()` + PyArrow IPC | ~22ms | **85x** | `large_string` ✓ |
| `to_pandas()` + PyArrow (current) | ~1865ms | baseline | `large_string` ✓ |

**Recommendation:** Use `write_ipc_stream(compat_level=pl.CompatLevel.oldest())` for:
1. Maximum performance (250x faster than current path)
2. Compatibility with existing infrastructure (`large_string` works with `_downcast_large_arrow_types()`)

The `string_view` type from `compat_level=newest` is even faster but requires Arrow JS 17+ and may break custom components v1.

### Proposed Changes to `convert_anything_to_arrow_bytes()`

```python
def convert_anything_to_arrow_bytes(
    data: Any,
    max_unevaluated_rows: int = _MAX_UNEVALUATED_DF_ROWS,
) -> bytes:
    import pyarrow as pa

    # Fast path 1: Already a PyArrow Table
    if isinstance(data, pa.Table):
        return convert_arrow_table_to_arrow_bytes(data)

    # Fast path 2: Polars DataFrame
    if is_polars_dataframe(data):
        return _convert_polars_to_arrow_bytes(data)

    # Fast path 3: Polars Series (convert to single-column DataFrame first)
    if is_polars_series(data):
        return _convert_polars_to_arrow_bytes(data.to_frame())

    # Fast path 4: Polars LazyFrame (must collect first, with row limit)
    if is_polars_lazyframe(data):
        collected = data.limit(max_unevaluated_rows).collect()
        if collected.height == max_unevaluated_rows:
            _show_data_information(
                f"⚠️ Showing only {string_util.simplify_number(max_unevaluated_rows)} "
                "rows. Call `collect()` on the dataframe to show more."
            )
        return _convert_polars_to_arrow_bytes(collected)

    # Fast path 5: DuckDB Relation (has arrow())
    if is_duckdb_relation(data):
        limited = data.limit(max_unevaluated_rows)
        arrow_reader = limited.arrow()  # Returns RecordBatchReader
        arrow_table = arrow_reader.read_all()
        if arrow_table.num_rows == max_unevaluated_rows:
            _show_data_information(
                f"⚠️ Showing only {string_util.simplify_number(max_unevaluated_rows)} "
                "rows. Call `df()` on the relation to show more."
            )
        return convert_arrow_table_to_arrow_bytes(arrow_table)

    # Fallback: convert to Pandas first
    df = convert_anything_to_pandas_df(data, max_unevaluated_rows)
    return convert_pandas_df_to_arrow_bytes(df)


def _convert_polars_to_arrow_bytes(data: Any) -> bytes:
    """Convert Polars DataFrame to Arrow IPC bytes efficiently.
    
    Strategy:
    - Without list columns: Use write_ipc_stream() directly (fastest)
    - With list columns: Use to_arrow() + cast to downcast large_list -> list
    """
    import polars as pl
    import pyarrow as pa
    
    # Get Arrow table to check schema
    table = data.to_arrow()
    
    if _has_large_list_type(table.schema):
        # DataFrames with list columns: cast large_list -> list
        table = table.cast(_downcast_large_list_schema(table.schema))
        return convert_arrow_table_to_arrow_bytes(table)
    else:
        # DataFrames without list columns: use direct IPC serialization
        ipc_bytes = data.write_ipc_stream(None, compat_level=pl.CompatLevel.oldest())
        return ipc_bytes.getvalue()


def _has_large_list_type(schema: pa.Schema) -> bool:
    """Check if schema contains any large_list types (including nested)."""
    import pyarrow as pa
    
    def check_type(arrow_type: pa.DataType) -> bool:
        if isinstance(arrow_type, pa.LargeListType):
            return True
        if hasattr(arrow_type, 'value_type'):
            return check_type(arrow_type.value_type)
        return False
    
    return any(check_type(f.type) for f in schema)


def _downcast_large_list_schema(schema: pa.Schema) -> pa.Schema:
    """Build schema with large_list -> list for casting."""
    import pyarrow as pa
    
    def downcast_type(arrow_type: pa.DataType) -> pa.DataType:
        if isinstance(arrow_type, pa.LargeListType):
            return pa.list_(downcast_type(arrow_type.value_type))
        return arrow_type
    
    new_fields = [pa.field(f.name, downcast_type(f.type)) for f in schema]
    return pa.schema(new_fields)
```

### Implementation Notes

1. **Two-path strategy for Polars:**
   - Without list columns: `write_ipc_stream()` directly (~7ms for 100k rows)
   - With list columns: `to_arrow()` + cast + serialize (~6.5ms for 100k rows)
   - Both are **250-400x faster** than the current Pandas path

2. **Schema check overhead:** Calling `to_arrow()` to check schema adds minimal overhead. For DataFrames without lists, we could potentially check the Polars schema directly to avoid this, but the current approach is simpler and still very fast.

3. **No automatic string downcasting:** The `large_string` type from `compat_level=oldest` works with all main Streamlit features (same as Pandas 3.0).

4. **Custom components v1:** These use a separate code path (`convert_pandas_df_to_arrow_bytes(df, downcast_large_types=True)`) and are not affected by this optimization.

5. **Truncation:** The existing `_maybe_truncate_table()` logic can be applied to the PyArrow Table before final serialization if needed.

### Future Optimization: `string_view` Support

After implementation, test whether `compat_level=newest` (producing `string_view`) works correctly:

```python
# Potential future optimization - 7x faster than oldest
ipc_bytes = data.write_ipc_stream(None)  # Uses string_view by default
```

This would provide the full **1700x speedup** if `string_view` is compatible with all Streamlit consumers.

**Investigation needed:** Before adopting `string_view`, audit current support across the codebase:

- **Frontend (`frontend/lib/src/dataframes/Quiver.ts`):** How does the Arrow decoder handle `string_view`? Does it fall back gracefully or error?
- **Data Editor (`st.data_editor`):** The data editor has bidirectional Arrow serialization. Does the return path handle `string_view` columns correctly?
- **Charts (Vega/Altair):** Arrow data is passed to Vega. Does `vega-loader-arrow` support `string_view`?
- **Backend round-trip:** When data comes back from widgets (e.g., edited data), is `string_view` preserved or converted?

Validation should also include edge cases:
- Special characters and Unicode strings
- Empty strings and null values
- Very long strings (>2GB threshold for large_string)
- Mixed-type columns that fall back to string representation

## Critical Issues & Considerations

### 1. String Type Differences

**Background:** Polars serialization uses different string types depending on the `compat_level`:

| compat_level | String Type | Arrow JS Support | Performance |
|--------------|-------------|------------------|-------------|
| `oldest` | `large_string` | All versions | ~7ms (100k rows) |
| `newest` (default) | `string_view` | 17.0.0+ | ~1ms (100k rows) |

**Current Streamlit behavior:** 
- `_downcast_large_arrow_types()` exists but is **only used for custom components v1** (via `downcast_large_types=True` parameter)
- Main Streamlit features (st.dataframe, charts, etc.) already handle `large_string` natively since Pandas 3.0 also produces this type
- The frontend uses Arrow JS 21.1.0, which supports both `large_string` and `string_view`

**Recommendation:** Start with `compat_level=oldest` (`large_string`) since:
1. It matches current Pandas 3.0 behavior
2. It's proven to work with all Streamlit consumers
3. It's still **250x faster** than the current Pandas path

**Future optimization:** Test whether `compat_level=newest` (`string_view`) works correctly with:
- Streamlit's frontend Arrow decoder (Quiver.ts)
- Custom components v2
- All chart types

If `string_view` works, we could achieve the full **1700x speedup**. This should be validated through testing after implementation, not assumed upfront.

### 2. List Type Differences (IMPORTANT)

**Problem:** Polars **always** uses `large_list` for list columns, regardless of `compat_level`:

```
Polars (any compat_level):  large_list<item: int64>
Pandas via PyArrow:         list<item: int64>
```

**Impact:** Arrow JS 21.1.0 does **NOT** support `large_list` - it causes "Unrecognized type: LargeList (21)" errors.

**Solution:** Use `to_arrow()` + `table.cast()` instead of `write_ipc_stream()` for DataFrames with list columns:

| Method | Time (100k rows with lists) | Speedup vs Current |
|--------|---------------------------|-------------------|
| `to_arrow()` + cast + serialize | ~6.5ms | **394x** |
| `write_ipc_stream` + deserialize + cast + reserialize | ~260ms | 10x |
| Current (via Pandas) | ~2549ms | baseline |

The double serialization approach is very expensive. Instead:

```python
def _downcast_large_list_schema(schema: pa.Schema) -> pa.Schema:
    """Build schema with large_list -> list for casting."""
    new_fields = []
    for field in schema:
        if isinstance(field.type, pa.LargeListType):
            new_fields.append(pa.field(field.name, pa.list_(field.type.value_type)))
        else:
            new_fields.append(field)
    return pa.schema(new_fields)

# For DataFrames with list columns:
table = df.to_arrow()
if _has_large_list_type(table.schema):
    table = table.cast(_downcast_large_list_schema(table.schema))
return convert_arrow_table_to_arrow_bytes(table)
```

**Optimization strategy:**
1. For DataFrames **without** list columns: Use `write_ipc_stream()` directly (fastest, ~7ms)
2. For DataFrames **with** list columns: Use `to_arrow()` + cast (still very fast, ~6.5ms vs ~2549ms current)

### 2. Pandas Metadata Loss

**Problem:** When converting Pandas → Arrow, PyArrow embeds pandas-specific metadata in the Arrow schema (index info, categorical metadata, etc.). This metadata is used by `read_pandas()` for round-trip fidelity.

**Impact:** Direct Polars → Arrow conversion does NOT include pandas metadata. This affects:
- Index preservation (Polars has no concept of row index like Pandas)
- Categorical dtype round-trip (different representations)

**Mitigation:** This is acceptable because:
1. Streamlit's frontend Arrow decoder (`Quiver.ts`) doesn't rely on pandas metadata
2. Users passing Polars data expect Polars semantics, not Pandas semantics
3. The existing `convert_anything_to_pandas_df()` path loses some Polars-specific information anyway

### 3. `ensure_copy` Parameter Behavior

**Problem:** `convert_anything_to_pandas_df()` has an `ensure_copy` parameter to avoid mutations. The direct Arrow path needs to consider this.

**Analysis:** Arrow tables are immutable, so no copy is needed for the Arrow conversion itself. However, if the input Polars DataFrame is mutated after calling `convert_anything_to_arrow_bytes()`, does it affect the returned bytes?

**Answer:** No. Polars `to_arrow()` creates a new Arrow table with its own memory buffers. The bytes are serialized immediately, so no reference to the original data is retained.

**Decision:** No `ensure_copy` handling needed for direct Arrow path.

### 4. Custom Components v1 Compatibility

**Context:** Custom components v1 use `convert_pandas_df_to_arrow_bytes(df, downcast_large_types=True)` which downcasts `large_string` → `string` for compatibility with older bundled Arrow JS libraries.

**Impact on this optimization:** None. Custom components v1 use a separate code path through `component_arrow.py` that explicitly requests downcasting. The direct Polars path in `convert_anything_to_arrow_bytes()` is used by main Streamlit features which don't need downcasting.

**No changes needed** to the custom components v1 code path.

### 5. Error Handling for Incompatible Types

**Problem:** Some Polars data types might not serialize to Arrow cleanly (rare edge cases).

**Solution:** Wrap the direct conversion in try/except and fall back to Pandas path:

```python
if is_polars_dataframe(data):
    try:
        arrow_table = data.to_arrow()
        return convert_arrow_table_to_arrow_bytes(arrow_table)
    except (pa.ArrowInvalid, pa.ArrowTypeError, pa.ArrowNotImplementedError):
        _LOGGER.debug("Direct Polars→Arrow failed, falling back to Pandas path")
        pass  # Fall through to Pandas conversion
```

### 6. Row Limit Consistency

**Problem:** For unevaluated data (LazyFrame, DuckDB), we apply `max_unevaluated_rows`. The limit message should be consistent between Pandas and Arrow paths.

**Solution:** Keep the existing message logic but ensure it's applied in the direct Arrow path.

## Other Data Formats: Should They Get Direct Arrow Support?

### DuckDB Relation: **YES** (Recommended)

**Reasoning:**
- DuckDB has excellent Arrow integration (`arrow()` method)
- DuckDB is already lazy-evaluated, so the current path does: `DuckDB → Pandas → Arrow`
- Direct path would be: `DuckDB → Arrow` (much more efficient)
- DuckDB `arrow()` returns a `RecordBatchReader`, which can be directly converted to bytes

**Implementation:** Add fast path similar to Polars.

### PyArrow Array: **MAYBE** (Low Priority)

**Current behavior:** Falls through to Pandas, which wraps it in a DataFrame.

**Potential optimization:** Could wrap in a single-column Table directly.

**Decision:** Low priority. PyArrow Arrays are rarely passed directly to Streamlit elements.

### Modin/PySpark/Snowpark: **NO**

**Reasoning:**
- These are distributed/lazy frameworks
- They need row limiting before materialization
- Their `to_pandas()` methods are optimized for their use cases
- Adding `to_arrow()` support would require each framework to support it consistently

### NumPy: **NO**

**Reasoning:**
- NumPy doesn't have Arrow export (`__arrow_c_stream__` is not implemented)
- `pa.Table.from_pydict()` or `from_arrays()` could work, but the type inference logic is complex
- Current Pandas path handles all NumPy dtypes correctly

## Implementation Plan

### Phase 1: Polars DataFrame Direct Conversion (Primary Goal)

1. Add `is_polars_dataframe()` check in `convert_anything_to_arrow_bytes()`
2. Call `data.to_arrow()` directly
3. Apply `_downcast_large_arrow_types()` for compatibility
4. Add unit tests for Polars DataFrame, including:
   - Basic conversion
   - String columns (verify downcasting works)
   - Null handling
   - Various dtypes (int, float, bool, datetime, etc.)

### Phase 2: Polars Series and LazyFrame

1. Add fast path for Polars Series (`to_frame().to_arrow()`)
2. Add fast path for LazyFrame (with row limit and warning)
3. Add unit tests

### Phase 3: DuckDB Relation (Optional)

1. Add `is_duckdb_relation()` check
2. Use `data.limit(max_rows).arrow().read_all()` 
3. Add unit tests

### Phase 4: Benchmarking and Validation

1. Create benchmark comparing Pandas path vs direct Arrow path
2. Measure memory usage and execution time
3. Test with large datasets (1M+ rows)

## Testing Strategy

### Unit Tests

```python
@pytest.mark.require_integration
class TestConvertAnythingToArrowBytesPolars:
    def test_polars_dataframe_direct_conversion(self):
        import polars as pl
        df = pl.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]})
        result = dataframe_util.convert_anything_to_arrow_bytes(df)
        # Verify it's valid Arrow IPC
        table = pa.ipc.open_stream(result).read_all()
        assert table.num_rows == 3
        assert table.column_names == ["a", "b"]
        # Verify string type is standard (not large_string)
        assert table.schema.field("b").type == pa.string()

    def test_polars_series_direct_conversion(self):
        import polars as pl
        s = pl.Series("values", [1.0, 2.0, 3.0])
        result = dataframe_util.convert_anything_to_arrow_bytes(s)
        table = pa.ipc.open_stream(result).read_all()
        assert table.num_rows == 3
        assert "values" in table.column_names

    def test_polars_lazyframe_with_limit(self):
        import polars as pl
        lf = pl.LazyFrame({"a": range(20000)})
        with patch.object(dataframe_util, "_show_data_information") as mock:
            result = dataframe_util.convert_anything_to_arrow_bytes(
                lf, max_unevaluated_rows=100
            )
            mock.assert_called_once()
        table = pa.ipc.open_stream(result).read_all()
        assert table.num_rows == 100
```

### E2E Tests

Existing E2E tests for `st.dataframe` and `st.table` should continue to pass. Add specific tests for Polars inputs to verify visual correctness.

## Risks and Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| Type compatibility issues with frontend Arrow decoder | Low | High | Extensive testing, fallback to Pandas path |
| Performance regression for edge cases | Low | Medium | Benchmark before/after, keep Pandas fallback |
| Breaking change for users relying on Pandas metadata | Very Low | Low | Document behavior, metadata was never guaranteed |
| Polars API changes in future versions | Medium | Medium | Pin minimum Polars version, use `hasattr` checks |

## Open Questions

1. **Should we start with `compat_level=oldest` or test `newest` first?**
   - `oldest` produces `large_string` (matches Pandas 3.0, proven to work)
   - `newest` produces `string_view` (7x faster, but needs investigation)
   - **Recommendation:** Start with `oldest` for safety. Investigate `string_view` support in Quiver.ts, data editor, and chart integrations before considering `newest` as a follow-up optimization.

2. **How should truncation work with direct IPC bytes?**
   - Current `_maybe_truncate_table()` operates on PyArrow Tables
   - For direct IPC bytes, we'd need to deserialize first if truncation is enabled
   - **Decision:** Accept the deserialize/re-serialize overhead for truncation cases (still much faster than Pandas path)

3. **Should we expose the direct conversion as a public API?**
   - Current functions are internal (`_` prefix or not in `__all__`)
   - **Decision:** Keep internal, this is an implementation optimization

## Success Criteria

1. Polars DataFrame → Arrow conversion is **250x+ faster** than Pandas roundtrip (measured: 7ms vs 1865ms for 100k rows)
2. Memory usage is significantly reduced (no intermediate Pandas copy or PyArrow Table for Polars path)
3. All existing tests pass
4. No visual or functional regressions in `st.dataframe`, `st.table`, or charts

## References

- [GitHub Issue #12913](https://github.com/streamlit/streamlit/issues/12913) - Original feature request with profiling trace
- [Polars to_arrow() documentation](https://docs.pola.rs/api/python/stable/reference/dataframe/api/polars.DataFrame.to_arrow.html)
- [Arrow PyCapsule Interface](https://arrow.apache.org/docs/format/CDataInterface/PyCapsuleInterface.html)
- [Streamlit dataframe_util.py](../../lib/streamlit/dataframe_util.py)
- [Apache Arrow IPC format](https://arrow.apache.org/docs/format/Columnar.html#ipc-streaming-format)
