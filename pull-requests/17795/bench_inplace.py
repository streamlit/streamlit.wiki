"""Compare inplace=True against non-deprecated alternatives."""

import timeit
import warnings

import numpy as np
import pandas as pd

warnings.simplefilter("ignore")

N_ROWS = 1_000_000
N_COLS = 20


def make_df() -> pd.DataFrame:
    return pd.DataFrame(np.random.rand(N_ROWS, N_COLS), columns=list(range(N_COLS)))


def bench(label: str, setup_and_run) -> None:
    times = []
    for _ in range(5):
        df = make_df()
        start = timeit.default_timer()
        setup_and_run(df)
        times.append(timeit.default_timer() - start)
    print(f"  {label:<45} {min(times) * 1000:8.2f} ms")


print(f"pandas {pd.__version__}, {N_ROWS:,} x {N_COLS} float64")

print("column rename (data_editor._fix_column_headers)")
bench(
    "rename(columns=..., inplace=True)",
    lambda df: df.rename(columns={c: str(c) for c in df.columns}, inplace=True),
)
bench(
    "df.columns = [...]",
    lambda df: setattr(df, "columns", [str(c) for c in df.columns]),
)

print("index label rename (data_editor._apply_cell_edits)")
bench(
    "rename(index=..., inplace=True)", lambda df: df.rename(index={5: -5}, inplace=True)
)
bench(
    "df.index = df.rename(index=...).index",
    lambda df: setattr(df, "index", df.rename(index={5: -5}).index),
)

print("row deletion (data_editor._apply_row_deletions)")
bench("drop(..., inplace=True)", lambda df: df.drop(df.index[[0, 2, 5]], inplace=True))
bench("df = df.drop(...)", lambda df: df.drop(df.index[[0, 2, 5]]))

print("reset_index (built_in_chart_utils)")
bench("reset_index(inplace=True)", lambda df: df.reset_index(inplace=True))
bench("df = df.reset_index()", lambda df: df.reset_index())
