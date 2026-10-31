"""Compare index-label edit strategies."""

import timeit
import warnings

import numpy as np
import pandas as pd

warnings.simplefilter("ignore")


def run(label, fn):
    times = []
    for _ in range(5):
        df = pd.DataFrame(np.random.rand(1_000_000, 20), index=pd.Index(range(1_000_000)) * 2)
        start = timeit.default_timer()
        fn(df)
        times.append(timeit.default_timer() - start)
    print(f"  {label:<40} {min(times) * 1000:8.2f} ms")


def positional(df):
    df.index = df.index.delete(5).insert(5, -5)


print(pd.__version__)
run("rename(index=..., inplace=True)", lambda df: df.rename(index={10: -5}, inplace=True))
run("delete/insert", positional)
