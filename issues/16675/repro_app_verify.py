"""AppTest repro for #16675 reversed-bound corruption.

Run from repo root:
    uv run python work-tmp/debug/repro_slider_reversed_bounds_apptest.py
"""

from __future__ import annotations

from streamlit.testing.v1.app_test import AppTest


def _run_slider_script(body: str) -> AppTest:
    source = "import streamlit as st\n" + body
    return AppTest.from_string(source).run()


def _describe(at: AppTest, label: str) -> str:
    if at.exception:
        exc = at.exception[0]
        return f"{label}: EXCEPTION type={exc.proto.type!r} message={exc.message!r}"
    slider = at.slider[0]
    return (
        f"{label}: min={slider.min!r} max={slider.max!r} "
        f"value={slider.value!r} proto.min={slider.proto.min!r} "
        f"proto.max={slider.proto.max!r} proto.default={list(slider.proto.default)!r}"
    )


def main() -> None:
    cases = [
        (
            "A  st.slider('a', 10, 1)",
            "st.slider('a', 10, 1)",
        ),
        (
            "B  st.slider('b', min_value=10, max_value=1, value=5)",
            "st.slider('b', min_value=10, max_value=1, value=5)",
        ),
        (
            "C  st.slider('c', min_value=10, max_value=1, value=1)",
            "st.slider('c', min_value=10, max_value=1, value=1)",
        ),
        (
            "D  float collapse  min=10.0 max=1.0 value=1.0",
            "st.slider('d', min_value=10.0, max_value=1.0, value=1.0)",
        ),
        (
            "E  range value, reversed outer bounds",
            "st.slider('e', min_value=10, max_value=1, value=(5, 8))",
        ),
        (
            "F  datetime reversed bounds, value inside",
            "from datetime import datetime\n"
            "st.slider('f', min_value=datetime(2024, 1, 10), "
            "max_value=datetime(2024, 1, 1), value=datetime(2024, 1, 5))",
        ),
        (
            "G  date reversed bounds, value inside",
            "from datetime import date\n"
            "st.slider('g', min_value=date(2024, 1, 10), "
            "max_value=date(2024, 1, 1), value=date(2024, 1, 5))",
        ),
        (
            "H  existing test_max_min shape  st.slider(..., 101, 100, 101)",
            "st.slider('h', 101, 100, 101)",
        ),
    ]

    print("=== #16675 reversed slider bounds on current tree ===")
    for label, body in cases:
        at = _run_slider_script(body)
        print(_describe(at, label))

    # Isolated comparison: date_input / datetime_input reject reversed bounds.
    date_at = AppTest.from_string(
        "from datetime import date\n"
        "import streamlit as st\n"
        "st.date_input('di', min_value=date(2024, 1, 2), max_value=date(2024, 1, 1))"
    ).run()
    print(_describe_generic(date_at, "date_input reversed bounds"))

    dt_at = AppTest.from_string(
        "from datetime import datetime\n"
        "import streamlit as st\n"
        "st.datetime_input('dti', min_value=datetime(2024, 1, 2), "
        "max_value=datetime(2024, 1, 1))"
    ).run()
    print(_describe_generic(dt_at, "datetime_input reversed bounds"))


def _describe_generic(at: AppTest, label: str) -> str:
    if at.exception:
        exc = at.exception[0]
        return f"{label}: EXCEPTION type={exc.proto.type!r} message={exc.message!r}"
    return f"{label}: no exception; widgets={len(at)}"


if __name__ == "__main__":
    main()
