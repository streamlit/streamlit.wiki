"""Compare the old rename-based index edit with the positional rebuild."""

import warnings

import pandas as pd

warnings.simplefilter("ignore")

CASES = {
    "int": (pd.Index([1, 2, -3], dtype="int64"), 99),
    "uint": (pd.Index([1, 2, 3], dtype="uint64"), 7),
    "float": (pd.Index([1.0, 2.0, 3.0]), 2.5),
    "int->float": (pd.Index([1, 2, 3]), 2.5),
    "str": (pd.Index(["a", "b", "c"]), "z"),
    "datetime": (
        pd.DatetimeIndex(["2020-01-01", "2020-01-02", "2020-01-03"]),
        pd.Timestamp("2021-05-05"),
    ),
    "datetime tz": (
        pd.DatetimeIndex(["2020-01-01", "2020-01-02"], tz="Europe/Berlin"),
        pd.Timestamp("2021-05-05", tz="Europe/Berlin"),
    ),
    "categorical": (pd.CategoricalIndex(["a", "b", "c"]), "z"),
    "range": (pd.RangeIndex(0, 3), 10),
    "None value": (pd.Index(["a", "b", "c"]), None),
    "cat existing": (pd.CategoricalIndex(["a", "b", "c"]), "a"),
    "datetime None": (pd.DatetimeIndex(["2020-01-01", "2020-01-02"]), None),
    "int None": (pd.Index([1, 2, 3]), None),
    "int str": (pd.Index([1, 2, 3]), "x"),
}


def old(df: pd.DataFrame, row_pos: int, new_value) -> pd.DataFrame:
    df.rename(index={df.index[row_pos]: new_value}, inplace=True)
    return df


def new(df: pd.DataFrame, row_pos: int, new_value) -> pd.DataFrame:
    df.index = df.index.delete(row_pos).insert(row_pos, new_value)
    return df


print("pandas", pd.__version__)
for name, (index, new_value) in CASES.items():
    index = index.rename("key")
    base = pd.DataFrame({"col": range(len(index))}, index=index)
    old_df = old(base.copy(), 1, new_value)
    new_df = new(base.copy(), 1, new_value)
    try:
        pd.testing.assert_frame_equal(old_df, new_df)
        status = "same"
    except AssertionError as ex:
        status = f"DIFF {str(ex).splitlines()[0:4]}"
    print(
        f"  {name:<12} {type(new_df.index).__name__:<16} {new_df.index.dtype!s:<32} {status}"
    )
