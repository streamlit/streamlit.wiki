# Arrow type display: proposed fixes for st.dataframe and st.table

Status: proposal, 2026-10-27. Scope: wrong or failing display of Arrow column types in `st.dataframe`, `st.data_editor`, and `st.table`, for data from pandas, polars, and pyarrow.

The findings come from a sweep of 116 column types: pandas 3.1.0, polars 2.0.0, pyarrow 23.0.1, rendered in both commands, with the Arrow bytes also decoded in Node with ArrowJS 21.2.0. Repro snippets marked "verified" were rerun with the #17684 fixes applied. Duration/timedelta is out of scope; a separate PR handles it.

## Already fixed (#17684)

- Negative decimals with fewer digits than the scale (`-0.05` showed `-0.5`).
- `decimal256` values (precision above 38) showed wrong numbers (closes #5864).
- `pandas.period` / `pandas.interval` columns without pandas metadata showed ordinals and struct JSON.
- Categorical periods, intervals, dates, datetimes, and times showed raw category values.
- `time32` in `st.table`, dict items in list columns, and `inf` / `-inf` in number columns.

## Summary

| # | Proposed PR | Area | Size | Impact |
|---|---|---|---|---|
| 1 | Backend conversion fallbacks | backend | S, ~150 LOC | Whole command fails today |
| 2 | Remove `st.table`'s pandas round-trip; fix union columns | backend + frontend | S, ~80 LOC | Command fails today; also a performance win |
| 3 | polars `Date` in `st.dataframe` | backend | S–M, ~100 LOC | Common polars type shown wrong |
| 4 | Format list items with their element type | frontend | S–M, ~80 LOC | Lists of datetimes show epoch ms |
| 5 | Tz-aware categoricals | backend | M, ~80 LOC | Timezone lost |
| 6 | Rare Arrow types | frontend | S each, ~150 LOC | Raw values for rare types |
| 7 | Formatted categories keep raw cell values | backend + frontend | M, ~120 LOC | Editing crashes the script; copy and sort use raw values |
| 8 | Decimal values in Vega-Lite charts | frontend | S, ~30 LOC | Charts plot unscaled integers |
| 9 | polars `Object` columns sent as pointers | backend | S, ~30 LOC | Memory addresses shown instead of the objects |

Suggested order: 1, 2 and 7 first (they fix hard failures), then 8, 9, 3 and 4, then 5 and 6. Land 9 before 3, which would expose `st.dataframe` to it.

## 1. Backend conversion fallbacks

All four inputs below make the command raise or crash instead of showing the data.

**Repro (verified):**

```python
import pandas as pd
import polars as pl
import pyarrow as pa
import streamlit as st

# 1a. StreamlitDataframeConversionError: "Could not convert Period('2020-01', 'M')"
st.dataframe(pd.DataFrame({"p": pd.Categorical([pd.Period("2020-01", "M"), pd.Period("2020-02", "M")])}))
# 1b. TypeError: Sparse pandas data (column v) not supported.
st.dataframe(pd.DataFrame({"v": pd.arrays.SparseArray([0, 1, 0])}))
# 1c. ArrowInvalid: Invalid or unsupported format string: '_pli128'
st.dataframe(pl.DataFrame({"v": pl.Series([2**100], dtype=pl.Int128)}))
# 1d. Serializes fine, then the browser crashes: Unrecognized type: "ListView" (25) / "RunEndEncoded" (22)
st.dataframe(pa.table({"v": pa.array([[1], [2, 3]], pa.list_view(pa.int64()))}))
st.dataframe(pa.table({"v": pa.RunEndEncodedArray.from_arrays([2, 3], [1, 2])}))
```

**Root causes and fixes:**

| Case | Root cause | Proposed fix |
|---|---|---|
| 1a. Categorical of `Period` | pyarrow can't infer an Arrow type for `Period` categories. `determine_arrow_column_fix` (`lib/streamlit/dataframe_util.py:1188`) has no branch for them. | Convert the categories to the `pandas.period` extension type (`categories.array`). Fall back to strings. #17684 already formats dictionary-encoded `pandas.period` correctly. |
| 1b. Sparse columns | pyarrow raises `TypeError`, which `get_arrow_conversion_errors` (`dataframe_util.py:917`) doesn't include, so no fallback runs. There's already a TODO in `e2e_playwright/shared/data_mocks.py` (`UNSUPPORTED_TYPES_DF`). | Densify sparse columns before the conversion: `df[col].sparse.to_dense()`. |
| 1c. polars `Int128` | polars 2.0 exports `Int128` with a polars-only C-data format that pyarrow 23 rejects, at every `compat_level`. The `to_pandas()` path fails the same way. | Cast `Int128` / `UInt128` columns to `pl.String` before the export. `pl.Decimal(38, 0)` doesn't fit: `Int128` needs 39 digits. |
| 1d. `list_view`, `large_list_view`, `run_end_encoded` | ArrowJS 21.2.0 can't decode these types. The backend sends them unchanged. | Extend the existing `large_list` downcast in `convert_arrow_table_to_arrow_bytes` (`dataframe_util.py:900`): cast list views to `list`, and decode run-end-encoded arrays with `pyarrow.compute.run_end_decode`. Check that pyarrow 23 supports the `list_view` → `list` cast. |

**Tests:** Python unit tests per case in `lib/tests/streamlit/dataframe_util_test.py`. One E2E column per case in the `pyarrow.Table` section of `st_dataframe_column_types`, or in `UNSUPPORTED_TYPES_DF`.

## 2. Remove `st.table`'s pandas round-trip; fix union columns

**Repro (verified):**

```python
import pandas as pd
import pyarrow as pa
import streamlit as st

union = pa.UnionArray.from_dense(
    pa.array([0, 1], pa.int8()), pa.array([0, 0], pa.int32()), [pa.array([5]), pa.array(["x"])]
)
st.table(pa.table({"v": union}))      # ArrowNotImplementedError: No known equivalent Pandas block
st.dataframe(pa.table({"v": union}))  # Browser: RangeError: start offset of Int32Array should be a multiple of 4
# TypeError: unhashable type: 'dict'. Needs two or more categories; one category works.
st.table(pa.table({"v": pa.array(pd.cut([0.5, 1.5], bins=[0, 1, 2]))}))
```

**Backend (`st.table`):**
- **Cause:** `_compute_hide_index` (`lib/streamlit/elements/table.py:93`, conversion at `:127`) converts every non-pandas input, `pa.Table` and polars included, to pandas only to check for a RangeIndex.
  - That's a full copy of large Arrow and polars tables.
  - It also fails whenever pyarrow can't convert a column back to pandas: unions, and dictionary-encoded `pandas.interval` with two or more categories.
- **Fix:** skip the conversion for `pa.Table` and polars inputs, which never have a RangeIndex.

**Frontend (`st.dataframe`):**
- **Cause:** ArrowJS views the union's type-ID buffer as an `Int32Array`. The Arrow bytes sit inside the protobuf message at an arbitrary offset, and decoding fails unless that offset is 4-byte aligned. Verified in Node: offsets 0, 4, and 8 decode; 1 and 2 fail.
- **Fix:** in `parseArrowIpcBytes` (`frontend/lib/src/dataframes/arrowParseUtils.ts:368`), copy the bytes only when `byteOffset % 8 !== 0`.
- **Risk:** this is a hot path, so measure the copy cost on a large table. The same applies anywhere else `tableFromIPC` gets protobuf bytes.
- **Upstream:** the alignment assumption could be reported to apache/arrow-js (not filed yet).

**Also check:** `convert_arrow_bytes_to_pandas_df` reportedly raises `TypeError: Expected int index` for a `pd.cut` column with pyarrow 23 (unverified). Check whether AppTest or `st.data_editor` returns hit it.

**Tests:** Python unit test that `st.table` doesn't convert `pa.Table` / polars input to pandas. Frontend unit test that parses IPC bytes at an odd offset. E2E column with a union.

## 3. polars `Date` in `st.dataframe`

**Repro:** `st.dataframe(pl.DataFrame({"d": [datetime.date(2024, 1, 2)]}))`
- **Shows:** `2024-01-02 00:00:00` (a datetime column). `st.table` shows `2024-01-02`.
- **Cause:** `st.dataframe` converts polars through pandas (`lib/streamlit/elements/arrow.py:1232`), which turns `Date` into `datetime64[ms]`. `st.table` uses polars' own Arrow export (`dataframe_util.py:1045`) and is correct.
- **Fix:** serialize polars inputs with `to_arrow()` in `st.dataframe` and treat them like the `pa.Table` branch. This also skips a pandas copy.
- **Risks:**
  - `st.data_editor` still needs pandas; keep its path as it is.
  - The range-index check and selection handling use the pandas frame today, so they need Arrow equivalents.
  - Check `compat_level` so polars doesn't send view types. ArrowJS 21.2.0 decodes `string_view` correctly; `binary_view` is unverified.
  - `to_arrow()` sends `pl.Object` columns as pointers (section 9), so fix that first.
- **Tests:** Python unit test for the polars serialization path. E2E polars `Date` column.

## 4. Format list items with their element type

**Repro (seen in the `st_dataframe-list_types` snapshot):** the `datetime_list` column of `LIST_TYPES_DF` (lists of datetimes) shows epoch milliseconds in `st.dataframe` and `st.data_editor`, e.g. `1634223342123`. `st.table` is unverified.

- **Cause:** list cells go through `toSafeArray` (`frontend/lib/src/components/widgets/DataFrame/columns/utils.ts`). It JSON-serializes the ArrowJS vector, so timestamps become numbers. Date, time, decimal, and interval items would all show raw values.
- **Fix:** before building chips, format each item with the list's child field (`format(item, childArrowType)`) for item types that need formatting. Reuse the same set as `getFormattableCategoryType` in `arrowTypeUtils.ts`. Do the same in `formatObject` for `st.table`.
- **Risk:** in `st.data_editor`, list values are sent back on edit, so keep the raw values for editing and format only the display.
- **Tests:** frontend unit tests for `toSafeArray` / `ListColumn` with timestamp items. The existing list snapshots will update.

## 5. Tz-aware categoricals

**Repro (verified):** `pd.DataFrame({"t": pd.Categorical([pd.Timestamp("2024-01-01 10:00", tz="US/Eastern")])})`
- **Shows:** a readable datetime after #17684, but in UTC without the offset.
- **Cause:** `pa.Table.from_pandas` creates `dictionary<values=timestamp[us]>` with no timezone; pyarrow drops it during the conversion.
- **Fix:** after the conversion, cast the dictionary's value type to `timestamp[unit, tz]`, using `categories.dtype.tz`. Check for an existing pyarrow issue first.
- **Tests:** Python unit test on the resulting Arrow type, plus an E2E column.

## 6. Rare Arrow types

| Type | Source | Today | Proposed display |
|---|---|---|---|
| `month_day_nano_interval` | DuckDB `INTERVAL`, pyarrow | Raw Int32 words, e.g. `1,2,-1294967296,0` | `1 month 2 days 00:00:03`. The format needs a decision; pandas and DuckDB render it differently. |
| `arrow.uuid` extension (`FixedSizeBinary(16)`) | pyarrow, DuckDB `UUID` (unverified) | Byte list, e.g. `18,52,86,…` | Canonical hex: `12345678-1234-5678-1234-567812345678` |
| `arrow.bool8` extension (`Int8` storage) | pyarrow | `1` / `0` | `true` / `false`; a checkbox column in `st.dataframe` |

Each needs a type check in `arrowTypeUtils.ts` and a formatter branch in `arrowFormatUtils.ts`. `bool8` also needs the column-type mapping in `DataFrame/columns/`. Lowest priority.

## 7. Formatted categories keep raw cell values

Source: the AI QA run and code review on #17684. The causes below come from reading the code; the repros weren't re-run.

Background: since #17684, the selectbox column shows period, interval, date, datetime, and time categories with a formatted label, e.g. `(0, 1]` or `2024-01-01`. The option value and the cell value are still the raw category as a string, e.g. `{"left": 0, "right": 1}` or the epoch milliseconds `1704067200000`. That keeps validation working, but anything that uses the cell value sees the raw form.

**7a. Editing crashes the script (`TypeError`).** This already happened before #17684, when the dropdown listed the raw values; the readable labels make it easier to hit.

```python
import pandas as pd
import streamlit as st

st.data_editor(pd.DataFrame({"bin": pd.cut([0.5, 1.5], bins=[0, 1, 2])}))
# Pick another bin in the dropdown → TypeError when the edit is applied.
```

- **Cause:**
  - A categorical column's data kind comes from its categories (`lib/streamlit/elements/lib/column_config_utils.py:380`).
  - `_parse_value` (`lib/streamlit/elements/widgets/data_editor.py:295`) returns interval and period values unchanged (`:385`). For date, datetime, and time kinds it calls `pd.Timestamp(...)` on the raw string.
  - `_apply_cell_edits` writes the result with `df.iat[...]` (`:423`). It doesn't match an existing category, so pandas raises.
- **Fix options** (needs a design decision):
  - Send the category code instead of the raw value for categorical columns, and look up `categories[code]` in the backend. This is robust but changes what the frontend sends for selectbox edits.
  - Or map the submitted raw string back to a category in the backend, by matching it against each category's serialized form. No protocol change, but fragile.
- **Tests:** Python unit tests for `_apply_cell_edits` on categorical columns of intervals, periods, dates, and datetimes. An E2E test that edits a `pd.cut` column in `st.data_editor`.

**7b. Copying and sorting use the raw value.** `SelectboxColumn.getCell` sets `copyData` to the raw category string, so Ctrl+C copies `1704067200000` instead of `2024-01-01`, and column sorting compares raw strings. For struct JSON like `{"left": 10, ...}` vs `{"left": 2, ...}`, the order is lexicographic.
- **Fix:** set `copyData` to the label. For sorting, sort by the category's position in the options when the categories are ordered. Check that copy and paste still round-trips in `st.data_editor`, where `onPaste` matches against option values.

**7c. `categoricalOptions` is typed `string[]` but holds raw values.** `ArrowType.categoricalOptions` (`frontend/lib/src/dataframes/arrowTypeUtils.ts:148`) is filled by `convertVectorToList`, which casts each dictionary value with `as string`. The values are really `StructRow`, `bigint`, `number`, and so on. `SelectboxColumn` relies on the real runtime types, e.g. a `bigint` category gives a number column.
- **Fix:** type it as `DataType[]`, and update `convertVectorToList`, `parseCategoricalOptionsForColumns` (`arrowParseUtils.ts`), and the selectbox option types. A type-only cleanup, best done together with 7a/7b.

## 8. Decimal values in Vega-Lite charts

Source: the AI QA run on #17684. The cause below comes from reading the code; the repro wasn't re-run.

```python
from decimal import Decimal

import pandas as pd
import streamlit as st

st.line_chart(pd.DataFrame({"v": [Decimal("1.5"), Decimal("2.25")]}))
# Plots 150 and 225 instead of 1.5 and 2.25.
```

- **Cause:**
  - `getDataArray` (`frontend/lib/src/components/elements/ArrowVegaLiteChart/arrowUtils.ts:142`) passes non-date values through unchanged, converting only bigints.
  - A decimal cell is an ArrowJS `DecimalBigNum`. When Vega coerces it to a number, `BigNum.prototype.valueOf()` without a scale returns the unscaled integer (`apache-arrow/util/bn.mjs:30`).
- **Fix:** for decimal columns (`isDecimalType`), convert the value with its scale. Either use `Number(format(value, type))`, which reuses `formatDecimal` and handles decimal256, or `value.valueOf(scale)`. Precision beyond a float64 is lost either way, which is fine for plotting.
- **Prior art:** the ECharts Arrow transport (#17678) already converts decimal cells with `Number(format(value, type))` in `frontend/lib/src/components/elements/EChartsChart/arrowDataset.ts`.
- **Tests:** a frontend unit test for `getDataArray` with a decimal column. An E2E chart with decimal values.

## 9. polars `Object` columns sent as pointers

Source: the AI QA run on #17678. Repro verified 2026-10-30 (polars 2.0.0, pyarrow 23.0.1).

```python
import polars as pl
import streamlit as st


class Point:
    def __repr__(self) -> str:
        return "Point(1, 2)"


df = pl.DataFrame({"obj": [Point(), Point()]}, schema={"obj": pl.Object})
st.table(df)      # Shows raw bytes such as b'\xf0,\x19\x0e\x01\x00\x00\x00'
st.dataframe(df)  # Shows "Point(1, 2)"
```

- **Cause:** `convert_anything_to_arrow_bytes` (`lib/streamlit/dataframe_util.py`) serializes polars input with `to_arrow()`. polars exports an `Object` column as `fixed_size_binary[8]` holding the objects' memory addresses.
- **Affected:** every command that sends polars input through `convert_anything_to_arrow_bytes`: `st.table`, `st.vega_lite_chart` and the built-in charts, `st.echarts_chart` (`dataset.source`), and custom components v2.
  - `st.dataframe` isn't affected: it converts polars through pandas (see section 3), and the pandas fallback turns the objects into their text.
- **Fix:** in `convert_anything_to_arrow_bytes`, send polars frames that have a `pl.Object` column through the existing pandas fallback, which already stringifies object columns. Check the schema first, so other polars frames keep the fast path.
- **Tests:** a Python unit test in `dataframe_util_test.py` (with `require_integration`) that a `pl.Object` column arrives as strings.

## Design questions (not bugs)

- **Integers and decimals beyond 2^53 in `st.dataframe`:** `NumberColumn` shows them as error cells because it stores numbers as JS floats. The text shown is correct. `bigint` support would touch editing, sorting, and formatting, which all assume `number`.
- **Bytes columns** show byte values (`97,98`). This is current behavior, also in the `st_dataframe-special_types` snapshot. A hex or text preview could be friendlier.
- **Sub-second precision:**
  - `st.dataframe` hides it by default, by design (`DateTimeColumn.ts:319`).
  - `st.table` is inconsistent: datetimes always format to seconds, while times show milliseconds when non-zero.
  - `time64[us/ns]` truncates to milliseconds because of moment.js.
- **`fixed_shape_tensor`** shows flattened (`[1,2,3,4]`).

## Chores

- **Stale snapshot:** `st_dataframe-special_types` (`st_dataframe_column_types_test`) still shows `-0.3865` for `Decimal("-0.03864734299516908213")`. The fixed `-0.0386` passes within the snapshot diff tolerance, so the update workflow didn't regenerate it. Refresh it in any PR that touches that snapshot.

## Related pull requests

- #17684 fixed the issues under "Already fixed".
- #17678 (ECharts Arrow transport, merged 2026-10-30) sends `dataset.source` through `convert_anything_to_arrow_bytes`. It also fixed negative decimal scales in `formatDecimal`, `large_list` nested inside lists in `convert_arrow_table_to_arrow_bytes`, and Quiver failing on pandas metadata that names a missing index field.

## Types that render correctly (checked in the sweep)

- **pandas:**
  - Nullable `Int64`, `UInt64`, `Float64`, `boolean`, `string`, and `string[pyarrow]`.
  - `int64` / `uint64` above 2^53 (shown as text).
  - `float32`, NaN, `datetime64` in all units with and without tz, date and time objects.
  - Categoricals of int, float, bool, and str.
  - `ArrowDtype` decimal, timestamp tz, `large_string`, list, struct, dictionary, `date32`, `time64`, and bool.
  - Intervals of datetimes and floats.
  - Datetime, period, interval, multi, and categorical indexes; MultiIndex columns.
- **polars:** String, Null, UInt64 max, Float32, Boolean, Datetime in all units with tz, Time, Categorical, Enum, Struct, List, Array, Decimal, Series, LazyFrame.
- **pyarrow:**
  - `large_string`, `string_view`, `large_list`, `fixed_size_list`, `map`.
  - `float16`, `decimal32`, `decimal64`, `uint64` max.
  - `date32`, `date64`, timestamps from s to ns with and without tz.
  - Dictionaries of int, float, and `large_string`; `null`; `arrow.json`.
