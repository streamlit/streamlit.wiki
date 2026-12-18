"""Repro for https://github.com/streamlit/streamlit/issues/17835.

Zero-valued string deltas such as "+0.0 pts" get a colored arrow instead of the
gray, arrow-less zero treatment that the number 0 gets.
"""

from datetime import timedelta

import streamlit as st

# (label, delta, delta_color)
CASES: list[tuple[str, object, str]] = [
    ("issue: +0.0 pts inverse", "+0.0 pts", "inverse"),
    ("+0.0 pts normal", "+0.0 pts", "normal"),
    ("0.0%", "0.0%", "normal"),
    ("0%", "0%", "normal"),
    ("-0.00", "-0.00", "normal"),
    ("-0.0%", "-0.0%", "normal"),
    ("-0", "-0", "normal"),
    ("+0", "+0", "normal"),
    ("00", "00", "normal"),
    ("$0", "$0", "normal"),
    ("+$0", "+$0", "normal"),
    ("-$0", "-$0", "normal"),
    ("$-0", "$-0", "normal"),
    ("€0", "€0", "normal"),
    ("0,00 €", "0,00 €", "normal"),
    ("€ 0,00", "€ 0,00", "normal"),
    ("str 0", "0", "normal"),
    ("int 0", 0, "normal"),
    ("float -0.0", -0.0, "normal"),
    ("leading space ' 0.0%'", " 0.0%", "normal"),
    ("leading spaces '  -0.0%'", "  -0.0%", "normal"),
    ("+0.1 pts", "+0.1 pts", "normal"),
    ("-0.1%", "-0.1%", "normal"),
    ("0.04", "0.04", "normal"),
    ("1,234", "1,234", "normal"),
    ("0,5 (decimal comma)", "0,5", "normal"),
    ("0e5", "0e5", "normal"),
    ("unicode minus −0", "−0", "normal"),
    ("unicode minus −1", "−1", "normal"),
    ("±0", "±0", "normal"),
    ("abc", "abc", "normal"),
    ("empty", "", "normal"),
    ("str(timedelta 5 min)", str(timedelta(minutes=5)), "normal"),
    ("0h 30m", "0h 30m", "normal"),
    ("0 → 1.2", "0 → 1.2", "normal"),
    ("**0%** markdown", "**0%**", "normal"),
    ("+0.0% vs. Q3", "+0.0% vs. Q3", "normal"),
    ("+0.0 pts named green", "+0.0 pts", "green"),
]

with st.container(horizontal=True, key="repro_cases"):
    for label, delta, delta_color in CASES:
        st.metric(
            label,
            "1.2%",
            delta,  # type: ignore[arg-type]
            delta_color=delta_color,  # type: ignore[arg-type]
            border=True,
            width=220,
        )
