# Implementation plan: #18407 `ensure_copy` ignored in `convert_anything_to_pandas_df`

Issue: https://github.com/streamlit/streamlit/issues/18407 (type:bug, status:confirmed,
P3, feature:st.data_editor, area:backend). No open PR addresses it.

Verdict: **fixable**. It reproduces, has a small, contained fix, and the fix covers
two related symptoms that also show up on pandas 3.

## Reproduction

Scripts (all in `work-tmp/`):

| Script | What it does |
| --- | --- |
| `bug_18407_repro.py` | Calls `convert_anything_to_pandas_df(x, ensure_copy=True)` for 40 input types, writes `result.iat[0, 0]` like `_apply_cell_edits`, and reports whether the original changed (plus `np.shares_memory`). |
| `bug_18407_apptest.py` | End to end through `st.data_editor` with AppTest: seeds `edited_rows={0: {<col>: 99}}` on a keyed editor and prints the original object and the returned value. |
| `bug_18407_chart_index_name.py` | Shows that `st.line_chart` / `st.bar_chart` rename the caller's Series index. |
| `bug_18407_index_identity.py` | Shows which inputs reuse the caller's Index object. |
| `bug_18407_copy_semantics.py` | `pd.DataFrame(x, copy=None/False/True)` behavior per pandas version. |
| `bug_18407_verify_fix.py` | Swaps in the proposed function (from `bug18407_patched/dataframe_util.py`) at runtime and re-runs both repros. |
| `bug_18407_copy_cost.py` | Measures the added `DataFrame.copy()`. |
| `bug_18407_app.py` | Manual app for reviewers (unnamed Series, 2D ndarray, `pa.array`). |
| `bug_18407_collect_output.sh` | Regenerates `bug-18407-repro-output.txt`. |

Environments: pandas 1.5.3 / numpy 1.25.0 / pyarrow 12.0.0 (the CI min-deps constraints,
`work-tmp/pd15-venv`), pandas 2.3.3 / pyarrow 26.0.1 (`work-tmp/pd2-venv`), and pandas
3.1.2 / pyarrow 23.0.1 (the repo `.venv`). Full output: `work-tmp/bug-18407-repro-output.txt`.

### `convert_anything_to_pandas_df(x, ensure_copy=True)` with the current code

"mutated" means the caller's object changed after `result.iat[0, 0] = value`.
"read-only" means the write raised `ValueError: assignment destination is read-only`.

| Input (data_editor format) | pandas 1.5.3 | pandas 2.3.3 | pandas 3.1.2 |
| --- | --- | --- | --- |
| unnamed `pd.Series` (int, float, str, bool, datetime, Int64) (PANDAS_SERIES) | mutated | mutated | ok |
| named `pd.Series` | ok | ok | ok |
| `pd.Index` (PANDAS_INDEX) | mutated | mutated | ok |
| `pd.array` Int64/Float64, `pd.Categorical` (PANDAS_ARRAY) | mutated | mutated | ok |
| 2D `np.ndarray` with 2+ columns (NUMPY_MATRIX) | mutated | mutated | ok |
| 1D and (n, 1) `np.ndarray` | ok (copied by `rename`) | ok | ok |
| `pa.Array` (PYARROW_ARRAY) | read-only | read-only | read-only |
| `pl.Series` (POLARS_SERIES) | read-only | read-only | read-only |
| `pa.ChunkedArray` (UNKNOWN, not accepted by data_editor) | read-only | read-only | read-only |
| object whose `to_pandas()` returns a stored DataFrame/Series (UNKNOWN) | mutated | mutated | ok |
| DataFrame, Styler, dicts of arrays/Series/lists, lists, tuples, deque, array.array, `pa.Table`, `pl.DataFrame`, xarray, PyCapsule | ok | ok | ok |

### `st.data_editor` end to end (AppTest, edit row 0 -> 99)

| Input | pandas 1.5.3 / 2.3.3 | pandas 3.1.2 |
| --- | --- | --- |
| unnamed Series `[1, 2, 3]` | original becomes `[99, 2, 3]` | ok |
| `pd.Index`, `pd.array("Int64")` | original becomes `[99, 2, 3]` | ok |
| 2D ndarray | original becomes `[[99, 2], ...]` | ok |
| `pa.array([1, 2, 3])` | edit dropped: returns `[1, 2, 3]`, logs "Failed to apply edit 99 ... Edit ignored." | same |
| `pl.Series` | edit dropped (same warning) | same |
| named Series, 1D ndarray, DataFrame, `pa.Table`, dict of ndarrays | ok | ok |

### Built-in charts (all pandas versions)

`st.line_chart(s)` and `st.bar_chart(s)` with a Series `s` set `s.index.name` to
`'index -- streamlit-generated'` on pandas 1.5.3, 2.3.3, and 3.1.2.
`_maybe_reset_index` in `elements/lib/built_in_chart_utils.py` runs
`df.index.name = x_column` and has the comment "The caller passes a private copy, so
mutating df is safe". `pd.DataFrame(series)` reuses the Series' Index object, even
under copy-on-write.

## Root cause

`convert_anything_to_pandas_df` in `lib/streamlit/dataframe_util.py` honors
`ensure_copy` for DataFrame, Styler, polars DataFrame, xarray, PyCapsule, and
interchange inputs. These branches ignore it:

1. **Series / Index / ExtensionArray** (line 601-602): `return pd.DataFrame(data)`.
   On pandas < 3 the constructor wraps the input buffer. A named Series happens to
   be copied, because pandas routes it through its dict path. On every pandas version
   the frame reuses the Series' Index object.
2. **ndarray** (lines 607-612): `_fix_column_naming(pd.DataFrame(data))`. On pandas < 3
   it shares memory. 1D and (n, 1) arrays are copied by accident, because
   `_fix_column_naming` calls `rename`, which copies by default on pandas < 3.
3. **`to_pandas()` objects** (lines 732-733): `pd.DataFrame(data.to_pandas())` passes
   through whatever `to_pandas()` returns. `pa.Array.to_pandas()` returns a read-only
   zero-copy view of the Arrow buffer, so `_apply_cell_edits` hits the `ValueError`,
   catches it, and drops the edit with a warning. This happens on every pandas version.
4. **polars Series** (lines 618-620): `data.clone()` is a cheap reference copy in
   polars, and `to_pandas()` still returns a read-only zero-copy view. Same symptom as 3.

`git log`/`blame`: the ndarray branch has never honored `ensure_copy` (6979fd69b2,
#9028). The Series/Index/EA branch came from the type-check refactors (c93304eb7e
#9033, 9490e07cd0 2024-08). The `to_pandas()` branch has been unchanged since
9490e07cd0. Nothing suggests the omissions were intentional, and `data_editor.py`,
`built_in_chart_utils.py`, `lazy_df_source.py`, and `convert_anything_to_list` all rely
on the documented contract ("If True, make sure to always return a copy of the data").

### Why not `pd.DataFrame(data, copy=ensure_copy)`

See section 5 of the output file:

- `pd.DataFrame(ExtensionArray, copy=True)` does **not** copy masked arrays
  (`Int64`) or `Categorical` on pandas 1.5.3 and 2.3.3, nor `DatetimeArray` on 1.5.3.
  The original is still mutated.
- An explicit `copy=False` on pandas 3 makes ndarray and ExtensionArray inputs share
  memory, where the default (`None`) copies them. So `copy=ensure_copy` would change
  `ensure_copy=False` callers (`st.dataframe`, `st.table`) on pandas 3.
- `DataFrame.copy()` (deep) copies every block type and gives the frame a new Index
  object. It works for every input on every tested pandas version.

## Proposed change

One file: `lib/streamlit/dataframe_util.py`, function `convert_anything_to_pandas_df`.
Apply the pattern the function already uses for PyCapsule and interchange inputs,
`data_df.copy() if ensure_copy else data_df`, in the four branches above.
The ready-made diff is `work-tmp/bug-18407-proposed.patch`. It applies with
`git apply work-tmp/bug-18407-proposed.patch`.

```python
    # pd.DataFrame() shares memory with Series, Index, ExtensionArray, and
    # ndarray inputs on pandas < 3, and it reuses a Series' Index object. Copy
    # the constructed frame because `copy=True` skips some ExtensionArrays.
    if isinstance(data, (pd.Series, pd.Index, pd.api.extensions.ExtensionArray)):
        data_df = pd.DataFrame(data)
        return data_df.copy() if ensure_copy else data_df

    ...

    if isinstance(data, np.ndarray):
        if len(data.shape) == 0:
            return pd.DataFrame([])
        data_df = _fix_column_naming(pd.DataFrame(data))
        return data_df.copy() if ensure_copy else data_df

    ...

    if is_polars_series(data):
        # Series.to_pandas() can return a read-only zero-copy view of the
        # Arrow buffer, so a clone of the Polars Series is not enough.
        data_df = cast("pd.DataFrame", data.to_pandas().to_frame())
        return data_df.copy() if ensure_copy else data_df

    ...

    if has_callable_attr(data, "to_pandas"):
        # to_pandas() may return a stored object or a read-only zero-copy view
        # of Arrow memory (for example, pyarrow.Array).
        data_df = pd.DataFrame(data.to_pandas())
        return data_df.copy() if ensure_copy else data_df
```

The polars Series `clone()` is replaced, not kept: the deep pandas copy already makes
the result independent of the polars buffers. The polars DataFrame branch stays as it
is (its `to_pandas()` result is writable and owns its data, as the repro shows).
Its existing test `test_convert_polars_dataframe_to_pandas_with_ensure_copy` asserts
`clone()` and keeps passing.

Branches left unchanged on purpose:

- Final `pd.DataFrame(data)` fallback (dicts of arrays/Series, lists): the values are
  already copied on pandas 1.5.3, 2.3.3, and 3.1.2. A `.copy()` there would copy
  every dict input twice.
- Lazy and remote sources (dask, modin, pyspark, snowpark, duckdb, DB-API) return
  freshly computed frames.

### Verification of the proposed change

`bug_18407_verify_fix.py` (section 6 of the output file) shows, on all three pandas
versions: no input mutates its original; `pa.Array` and `pl.Series` edits are applied;
the AppTest table shows every original unchanged and every returned value contains the
edit. The chart check (section 3) shows the Series index name stays `None`.

Existing tests run against the patched function through a throwaway pytest plugin
(`PYTHONPATH=work-tmp uv run pytest -p bug18407_pytest_plugin ...`):

- `dataframe_util_test.py`, `data_editor_test.py`, `arrow_dataframe_test.py`,
  `vega_charts_test.py`, and `built_in_chart_utils_test.py` on pandas 3.1.2 (repo venv):
  1495 passed, 22 skipped.
- `dataframe_util_test.py`, `data_editor_test.py`, and `built_in_chart_utils_test.py`
  on pandas 2.3.3: all pass.
- The same files on pandas 1.5.3: all pass except
  `test_convert_anything_to_arrow_bytes_polars_series[pandas_fallback]`, which fails
  the same way without the patch. That failure comes from polars 0.20 in the
  throwaway venv; CI's min-deps job does not install polars.
- The benchmark test errors in the throwaway venvs only because pytest-benchmark is
  missing.

### Cost

The change adds one O(n) copy in two cases: ndarray and ExtensionArray inputs on
pandas 3, where the constructor already copies, and `pa.Table` inputs, where
`to_pandas()` already returns a fresh frame. Measured on 1M rows x 5 float64 columns:
about 0.8-0.9 ms. For comparison, `pa.Table.from_pandas` on the same frame takes
about 2.5 ms, and data_editor and the charts run it anyway. Avoiding the copy would
need pandas-version or type-specific branches, which is not worth it.

## Test strategy

### Unit tests: `lib/tests/streamlit/dataframe_util_test.py`

Add a standalone, parametrized pytest function next to the existing `ensure_copy`
tests (for example after `test_convert_anything_to_pandas_df_ensure_copy`, at module
level rather than in the `unittest.TestCase` class), with a numpydoc docstring and type
annotations:

```python
@pytest.mark.parametrize(
    ("factory", "snapshot"),
    [
        (lambda: pd.Series([1, 2, 3]), list),
        (lambda: pd.Index([1, 2, 3]), list),
        (lambda: pd.array([1, 2, 3], dtype="Int64"), list),
        (lambda: np.array([[1, 2], [3, 4], [5, 6]]), lambda a: a.tolist()),
        (lambda: pa.array([1, 2, 3]), lambda a: a.to_pylist()),
    ],
    ids=["series", "index", "extension_array", "ndarray_2d", "pyarrow_array"],
)
def test_convert_anything_to_pandas_df_ensure_copy_does_not_share_data(...) -> None:
    """With ensure_copy=True, writing to the result leaves the input unchanged."""
    original = factory()
    before = snapshot(original)
    df = dataframe_util.convert_anything_to_pandas_df(original, ensure_copy=True)
    df.iat[0, 0] = 99  # Mirrors data_editor's _apply_cell_edits; must not raise.
    assert snapshot(original) == before
```

Add one Series case that covers pandas 3 too: set `df.index.name = "renamed"` on the
result and assert `series.index.name is None`. It can be its own small test, or an
extra assertion on the Series case only.

Which CI jobs fail without the fix:

- `py-unit-tests` (locked pandas 3.x): the `pyarrow_array` case (read-only error) and
  the Series index-name assertion.
- `py-min-deps-test` (pandas 1.5.3, numpy 1.25, pyarrow 12): every case, the
  memory-sharing ones included. Verified in `work-tmp/pd15-venv`.

Polars (integration only): extend
`test_convert_polars_with_ensure_copy_and_lazyframe_limit_message` (already
`@pytest.mark.require_integration`, imports polars inside the test). After `out2`, write
`out2.iat[0, 0] = 99` and assert `ser.to_list() == [10, 20]`. Before the fix this
raises `ValueError` (read-only) on every pandas version. The existing fake-based
`test_convert_polars_series_to_pandas` keeps passing.

### data_editor test: `lib/tests/streamlit/elements/data_editor_test.py`

Add one regression test to `DataEditorTest` (a `DeltaGeneratorTestCase`; use
`@parameterized.expand`). It covers the user-visible contract: the edit is returned and
the input is untouched. It also guards against a future refactor that drops
`ensure_copy`. Follow the existing `register_widget` patch pattern used by
`test_returns_dataframe_without_deleted_rows`:

```python
@parameterized.expand(
    [
        ("series", lambda: pd.Series([1, 2, 3]), list),
        ("ndarray_2d", lambda: np.array([[1, 2], [3, 4]]), lambda a: a[:, 0].tolist()),
        ("pyarrow_array", lambda: pa.array([1, 2, 3]), lambda a: a.to_pylist()),
    ]
)
def test_edits_are_returned_without_modifying_input(self, _name, factory, first_column):
    """Cell edits show up in the return value and leave the input data unchanged."""
    with patch(
        "streamlit.elements.widgets.data_editor.register_widget",
        MagicMock(return_value=RegisterWidgetResult(
            {"edited_rows": {0: {"0": 99}}, "added_rows": [], "deleted_rows": []}, False
        )),
    ):
        data = factory()
        before = first_column(data)
        returned = st.data_editor(data)
    assert first_column(returned)[0] == 99
    assert first_column(data) == before
```

The editor column is `"0"` for all three inputs: `_fix_column_headers` stringifies
the default column name `0`. On pandas 3 the `pyarrow_array` case fails before the
fix (the edit is dropped). On pandas 1.5.3 all three fail. Keep it to these three
cases. The full input-type matrix lives in the dataframe_util test.

### Drafts already validated

`work-tmp/bug_18407_draft_tests_test.py` holds runnable drafts of the tests above
(5-case parametrized conversion test, Series index-name test, 3-case data_editor test).
Move them into the two test files listed above. Results:

| Environment | Current code | With `bug-18407-proposed.patch` |
| --- | --- | --- |
| pandas 3.1.2 (repo venv) | 3 failed (`pyarrow_array` x2, Series index name), 6 passed | 9 passed |
| pandas 1.5.3 (`work-tmp/pd15-venv`) | 9 failed | 9 passed |

### Optional chart test

The chart symptom is covered at the unit level by the index-name assertion above. A
chart-level test (`st.line_chart(s)` leaves `s.index.name` unchanged) in
`lib/tests/streamlit/elements/vega_charts_test.py` would be a cheap extra, but is not
required.

### E2E: not needed

This is a backend-only data-copy bug. The frontend and protobufs do not change, and
everything a user sees (the returned value, the caller's object, the dropped edits)
is visible from Python. The unit and data_editor tests above check it directly. An E2E
test would only exercise the same `_apply_dataframe_edits` path through a browser,
and could not show the pandas < 3 case, because e2e CI runs the locked pandas 3.

### Typing tests / AppTest support

No public API or parameter changes, so no typing-test or AppTest changes.

### Checks to run

- `uv run pytest lib/tests/streamlit/dataframe_util_test.py lib/tests/streamlit/elements/data_editor_test.py lib/tests/streamlit/elements/lib/built_in_chart_utils_test.py lib/tests/streamlit/elements/vega_charts_test.py`
- To check the min-deps behavior locally, run the new tests with
  `work-tmp/pd15-venv` (pandas 1.5.3; pytest, coverage, pytest-cov, parameterized,
  hypothesis, testfixtures, and requests-mock are already installed there):
  `PYTHONPATH=lib work-tmp/pd15-venv/bin/python -m pytest -o addopts="" -p no:cacheprovider <test ids>`.
  Confirm they fail without the fix and pass with it.
- `make check` (note: fresh worktree protos were generated with grpcio-tools 1.78.0).

## QA

Not warranted: backend-only, no UI or API surface change, and fully covered by unit
tests. `work-tmp/bug_18407_app.py` is there for any reviewer who wants to see it by
hand (run it with `work-tmp/pd2-venv/bin/streamlit run work-tmp/bug_18407_app.py`).

## Out of scope / follow-ups (not in this PR)

- A dict of Series passed to a built-in chart (`st.line_chart({"a": s})`) still renames
  `s.index.name`. The final `pd.DataFrame(dict)` fallback reuses the Index object (2+
  Series on pandas < 3, 1 Series on pandas 3), and `_maybe_reset_index` assigns
  `df.index.name`. If wanted, a one-line chart-side fix is
  `df.index = df.index.rename(x_column)`. This is low impact.
- dask DataFrames built with `from_pandas` could, on pandas < 3, return `head()` views
  of the source frame. This is theoretical, and dask is not installed in CI.
- Unrelated: in the pandas 1.5.3 venv, the PyCapsule producer case fails with
  `StreamlitDataframeConversionError`, because pyarrow 12 has no PyCapsule support
  (that path needs pyarrow >= 15). This is existing behavior.

## PR notes

- Title suggestion: `[fix] Honor ensure_copy for Series, ndarray, and Arrow-backed inputs in data conversion`
  (or keep it focused: `[fix] st.data_editor edits no longer write back into Series and ndarray inputs`).
- Labels: `change:bugfix`, `impact:users`. Closes #18407.
- The reporter offered to open a PR, but streamlit no longer accepts fork PRs, so
  implement it in-house.
