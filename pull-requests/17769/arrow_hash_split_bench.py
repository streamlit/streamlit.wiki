"""Split the Arrow payload build into conversion and content-hash costs."""

from __future__ import annotations

import statistics
import time

import numpy as np
import pandas as pd

from streamlit import dataframe_util
from streamlit.util import calc_hash


def _median_ms(fn, runs: int = 7) -> float:
    fn()
    samples = []
    for _ in range(runs):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000)
    return statistics.median(samples)


rng = np.random.default_rng(0)
for rows in (1_000, 10_000, 100_000):
    df = pd.DataFrame({"x": rng.random(rows), "y": rng.random(rows)})
    data = dataframe_util.convert_anything_to_arrow_bytes(df)
    convert = _median_ms(lambda: dataframe_util.convert_anything_to_arrow_bytes(df))
    hash_bytes = _median_ms(lambda: calc_hash(data))
    hash_str = _median_ms(lambda: calc_hash(str(data)))
    print(
        f"{rows:>7} convert={convert:.2f} hash(bytes)={hash_bytes:.2f}"
        f" hash(str(bytes))={hash_str:.2f}"
    )
