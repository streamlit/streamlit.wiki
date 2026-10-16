"""Print st.cache_data keys for a few argument types.

Run this in several processes with different PYTHONHASHSEED values: keys that
differ between runs would miss in a cache shared by multiple replicas.
"""

from __future__ import annotations

import enum

import numpy as np
import pandas as pd

from streamlit.runtime.caching import cache_utils
from streamlit.runtime.caching.cache_type import CacheType


class Color(enum.Enum):
    RED = "red"


def load(arg: object) -> object:
    return arg


cases: dict[str, object] = {
    "str": "hello",
    "dict": {"b": 1, "a": 2},
    "set[str]": {"alpha", "beta", "gamma", "delta", "epsilon"},
    "frozenset[str]": frozenset({"alpha", "beta", "gamma", "delta", "epsilon"}),
    "set[int]": {3, 1, 2},
    "enum": Color.RED,
    "small_df": pd.DataFrame({"a": [1, 2, 3]}),
    "large_df": pd.DataFrame({"a": np.arange(200_000)}),
    "large_ndarray": np.arange(2_000_000),
}

print("function_key", cache_utils._make_function_key(CacheType.DATA, load))
for name, value in cases.items():
    value_key = cache_utils._make_value_key(CacheType.DATA, load, (value,), {}, None)
    print(name, value_key)
