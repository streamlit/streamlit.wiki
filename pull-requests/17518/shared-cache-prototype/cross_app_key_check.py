"""Check whether identical cached functions in two different apps share a function key."""

from __future__ import annotations

import importlib.util
import tempfile
from pathlib import Path

from streamlit.runtime.caching import cache_utils
from streamlit.runtime.caching.cache_type import CacheType

_APP_SOURCE = """
import pandas as pd

def load_data():
    return pd.read_csv("data.csv")
"""


def function_key_for_app(app_dir: Path) -> str:
    script = app_dir / "streamlit_app.py"
    script.write_text(_APP_SOURCE)
    # Streamlit executes every app script and page as a module named "__main__".
    spec = importlib.util.spec_from_file_location("__main__", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return cache_utils._make_function_key(CacheType.DATA, module.load_data)


with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
    first_key = function_key_for_app(Path(first))
    second_key = function_key_for_app(Path(second))
    print("app 1:", first_key)
    print("app 2:", second_key)
    print("same key:", first_key == second_key)
