"""Repro for https://github.com/streamlit/streamlit/issues/18407.

For every input type st.data_editor accepts, call
``convert_anything_to_pandas_df(x, ensure_copy=True)``, write into the result the
way ``_apply_cell_edits`` does (``df.iat[0, 0] = value``), and report whether the
caller's original object changed.

Run with any interpreter that has Streamlit installed. The write-back shows on
pandas < 3; the read-only pyarrow/polars cases show on every pandas version:
    python repro_conversion.py
"""

from __future__ import annotations

import array
import sys
from collections import deque
from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa

from streamlit import dataframe_util

try:
    import polars as pl
except ImportError:  # pragma: no cover - optional
    pl = None

try:
    import xarray as xr
except ImportError:  # pragma: no cover - optional
    xr = None


def _cow_enabled() -> bool:
    if int(pd.__version__.split(".")[0]) >= 3:
        return True
    try:
        return bool(pd.options.mode.copy_on_write)
    except AttributeError:
        return False


class _ToPandasWrapper:
    """A wrapper object whose to_pandas() returns a stored DataFrame."""

    def __init__(self, df: pd.DataFrame) -> None:
        self._df = df

    def to_pandas(self) -> pd.DataFrame:
        return self._df


class _ArrowStreamWrapper:
    """A minimal Arrow PyCapsule producer around a pyarrow table."""

    def __init__(self, table: pa.Table) -> None:
        self._table = table

    def __arrow_c_stream__(self, requested_schema: Any = None) -> Any:
        return self._table.__arrow_c_stream__(requested_schema)


# Each case: name -> (factory returning the original, snapshot of the original,
# value to write into cell [0, 0]).
Case = tuple[Callable[[], Any], Callable[[Any], Any], Any]


def _cases() -> dict[str, Case]:
    to_list = lambda x: list(x)  # noqa: E731
    cases: dict[str, Case] = {
        "DataFrame (control)": (
            lambda: pd.DataFrame({"a": [1, 2, 3], "b": [4, 5, 6]}),
            lambda x: x.to_dict("list"),
            99,
        ),
        "Styler (control)": (
            lambda: pd.DataFrame({"a": [1, 2, 3], "b": [4, 5, 6]}).style,
            lambda x: x.data.to_dict("list"),
            99,
        ),
        "Series unnamed int64": (lambda: pd.Series([1, 2, 3]), to_list, 99),
        "Series named int64": (lambda: pd.Series([1, 2, 3], name="a"), to_list, 99),
        "Series float64": (lambda: pd.Series([1.0, 2.0, 3.0]), to_list, 99.0),
        "Series object (str)": (lambda: pd.Series(["x", "y", "z"]), to_list, "zz"),
        "Series bool": (lambda: pd.Series([True, False, True]), to_list, False),
        "Series datetime64": (
            lambda: pd.Series(pd.to_datetime(["2024-01-01", "2024-01-02"])),
            to_list,
            pd.Timestamp("1999-01-01"),
        ),
        "Series Int64 (masked EA)": (
            lambda: pd.Series([1, 2, 3], dtype="Int64"),
            to_list,
            99,
        ),
        "Index int64": (lambda: pd.Index([1, 2, 3]), to_list, 99),
        "ExtensionArray pd.array Int64": (
            lambda: pd.array([1, 2, 3], dtype="Int64"),
            to_list,
            99,
        ),
        "ExtensionArray pd.array Float64": (
            lambda: pd.array([1.0, 2.0, 3.0], dtype="Float64"),
            to_list,
            99.0,
        ),
        "ExtensionArray Categorical": (
            lambda: pd.Categorical(["a", "b", "a"]),
            to_list,
            "b",
        ),
        "ndarray 1D int": (lambda: np.array([1, 2, 3]), lambda x: x.tolist(), 99),
        "ndarray 2D int (3x2)": (
            lambda: np.array([[1, 2], [3, 4], [5, 6]]),
            lambda x: x.tolist(),
            99,
        ),
        "ndarray 2D int (3x1)": (
            lambda: np.array([[1], [2], [3]]),
            lambda x: x.tolist(),
            99,
        ),
        "ndarray 2D float (2x2)": (
            lambda: np.array([[1.0, 2.0], [3.0, 4.0]]),
            lambda x: x.tolist(),
            99.0,
        ),
        "dict of 1 ndarray": (
            lambda: {"a": np.array([1, 2, 3])},
            lambda x: {k: v.tolist() for k, v in x.items()},
            99,
        ),
        "dict of 2 ndarrays (same dtype)": (
            lambda: {"a": np.array([1, 2, 3]), "b": np.array([4, 5, 6])},
            lambda x: {k: v.tolist() for k, v in x.items()},
            99,
        ),
        "dict of ndarrays (mixed dtype)": (
            lambda: {"a": np.array([1, 2, 3]), "b": np.array([4.0, 5.0, 6.0])},
            lambda x: {k: v.tolist() for k, v in x.items()},
            99,
        ),
        "dict of 1 Series": (
            lambda: {"a": pd.Series([1, 2, 3])},
            lambda x: {k: list(v) for k, v in x.items()},
            99,
        ),
        "dict of 2 Series (same dtype)": (
            lambda: {"a": pd.Series([1, 2, 3]), "b": pd.Series([4, 5, 6])},
            lambda x: {k: list(v) for k, v in x.items()},
            99,
        ),
        "dict of lists": (
            lambda: {"a": [1, 2, 3], "b": [4, 5, 6]},
            lambda x: {k: list(v) for k, v in x.items()},
            99,
        ),
        "list of ints": (lambda: [1, 2, 3], to_list, 99),
        "list of lists": (lambda: [[1, 2], [3, 4]], lambda x: [list(r) for r in x], 99),
        "list of Series": (
            lambda: [pd.Series([1, 2]), pd.Series([3, 4])],
            lambda x: [list(s) for s in x],
            99,
        ),
        "tuple of ints": (lambda: (1, 2, 3), to_list, 99),
        "deque": (lambda: deque([1, 2, 3]), to_list, 99),
        "array.array": (lambda: array.array("i", [1, 2, 3]), to_list, 99),
        "pyarrow Table": (
            lambda: pa.table({"a": [1, 2, 3], "b": [4, 5, 6]}),
            lambda x: x.to_pydict(),
            99,
        ),
        "pyarrow Table (1 col)": (
            lambda: pa.table({"a": [1, 2, 3]}),
            lambda x: x.to_pydict(),
            99,
        ),
        "pyarrow Array": (lambda: pa.array([1, 2, 3]), lambda x: x.to_pylist(), 99),
        "pyarrow ChunkedArray": (
            lambda: pa.chunked_array([[1, 2, 3]]),
            lambda x: x.to_pylist(),
            99,
        ),
        "Arrow PyCapsule producer": (
            lambda: _ArrowStreamWrapper(pa.table({"a": [1, 2, 3]})),
            lambda x: x._table.to_pydict(),
            99,
        ),
        "custom obj, to_pandas() -> stored DataFrame": (
            lambda: _ToPandasWrapper(pd.DataFrame({"a": [1, 2, 3], "b": [4, 5, 6]})),
            lambda x: x._df.to_dict("list"),
            99,
        ),
        "custom obj, to_pandas() -> stored Series": (
            lambda: _ToPandasWrapper(pd.Series([1, 2, 3])),  # type: ignore[arg-type]
            lambda x: list(x._df),
            99,
        ),
    }
    if pl is not None:
        cases["polars DataFrame"] = (
            lambda: pl.DataFrame({"a": [1, 2, 3], "b": [4, 5, 6]}),
            lambda x: x.to_dict(as_series=False),
            99,
        )
        cases["polars DataFrame (1 col)"] = (
            lambda: pl.DataFrame({"a": [1, 2, 3]}),
            lambda x: x.to_dict(as_series=False),
            99,
        )
        cases["polars Series"] = (
            lambda: pl.Series("a", [1, 2, 3]),
            lambda x: x.to_list(),
            99,
        )
    if xr is not None:
        cases["xarray DataArray"] = (
            lambda: xr.DataArray(np.array([1, 2, 3]), dims="x", name="a"),
            lambda x: x.values.tolist(),
            99,
        )
        cases["xarray Dataset"] = (
            lambda: xr.Dataset({"a": ("x", np.array([1, 2, 3]))}),
            lambda x: x["a"].values.tolist(),
            99,
        )
    return cases


def _backing_arrays(obj: Any) -> list[np.ndarray]:
    """Best-effort list of numpy buffers that back the original object."""
    arrays: list[np.ndarray] = []
    if isinstance(obj, np.ndarray):
        arrays.append(obj)
    elif isinstance(obj, (pd.Series, pd.Index)):
        values = obj.array
        arrays.extend(
            a
            for a in (getattr(values, "_data", None), getattr(values, "_ndarray", None))
            if isinstance(a, np.ndarray)
        )
        codes = getattr(values, "_codes", None)
        if isinstance(codes, np.ndarray):
            arrays.append(codes)
        if not arrays:
            arrays.append(np.asarray(obj))
    elif isinstance(obj, pd.api.extensions.ExtensionArray):
        for attr in ("_data", "_ndarray", "_codes"):
            a = getattr(obj, attr, None)
            if isinstance(a, np.ndarray):
                arrays.append(a)
    elif isinstance(obj, dict):
        for v in obj.values():
            arrays.extend(_backing_arrays(v))
    elif isinstance(obj, _ToPandasWrapper):
        df = obj._df
        if isinstance(df, pd.DataFrame):
            arrays.extend(np.asarray(df[c]) for c in df.columns)
        else:
            arrays.extend(_backing_arrays(df))
    return arrays


def _shares_memory(original: Any, result: pd.DataFrame) -> str:
    backing = _backing_arrays(original)
    if not backing:
        return "n/a"
    result_arrays = [
        a for i in range(result.shape[1]) for a in _backing_arrays(result.iloc[:, i])
    ]
    shared = any(
        np.shares_memory(a, b) for a in backing for b in result_arrays if a.size
    )
    return "yes" if shared else "no"


def main() -> None:
    print(
        f"python {sys.version.split()[0]} | pandas {pd.__version__} | numpy "
        f"{np.__version__} | pyarrow {pa.__version__} | polars "
        f"{getattr(pl, '__version__', '-')} | xarray {getattr(xr, '__version__', '-')}"
        f" | copy-on-write={_cow_enabled()}"
    )
    header = f"{'input type':46} | {'data format':24} | shares mem | original mutated"
    print(header)
    print("-" * len(header))
    bugs = []
    for name, (factory, snapshot, new_value) in _cases().items():
        original = factory()
        data_format = dataframe_util.determine_data_format(original).name
        before = snapshot(original)
        try:
            result = dataframe_util.convert_anything_to_pandas_df(
                original, ensure_copy=True
            )
            shares = _shares_memory(original, result)
            result.iat[0, 0] = new_value
            after = snapshot(original)
            mutated = "YES (BUG)" if after != before else "no"
            if after != before:
                bugs.append(name)
        except Exception as ex:
            shares = "-"
            mutated = f"error: {type(ex).__name__}: {ex}"
        print(f"{name:46} | {data_format:24} | {shares:10} | {mutated}")
    print()
    print(f"Inputs whose original was mutated: {bugs or 'none'}")


if __name__ == "__main__":
    main()
