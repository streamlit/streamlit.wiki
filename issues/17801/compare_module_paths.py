"""Compare what users see for st.* commands with and without the mixin __module__ rewrite.

Run from a Streamlit checkout: `uv run python compare_module_paths.py`.
The "without rewrite" section resets each mixin callable's __module__ to its
mixin's module, which is what removing the rewrite from DeltaGenerator.__init__
produces. None of the reported calls create a DeltaGenerator, so the rewrite
does not run again in between.
"""

import inspect
import pickle
import pydoc
import streamlit.logger as l

l.set_log_level("critical")
import streamlit as st
from streamlit.delta_generator import DeltaGenerator
from streamlit.elements.help import _marshall
from streamlit.proto.Help_pb2 import Help as HelpProto


def docs_source(func):
    # Same steps as streamlit/docs python/generate.py get_github_source
    while "__wrapped__" in getattr(func, "__dict__", {}):
        func = func.__wrapped__
    return inspect.getsourcefile(func).split("lib/")[-1], inspect.getsourcelines(func)[
        1
    ]


def report(label):
    print(f"===== {label}")
    for obj in (st.markdown, st.sidebar.button, st.dataframe):
        p = HelpProto()
        _marshall(p, obj)
        print(f"st.help value  : {p.value[:90]}")
    print("pydoc header   :", pydoc.render_doc(st.markdown).splitlines()[0])
    print("inspect.getmodule(st.markdown):", inspect.getmodule(st.markdown).__name__)
    print("inspect.signature(st.markdown):", str(inspect.signature(st.markdown))[:60])
    print("docs generator source:", docs_source(st.markdown))
    f = pickle.loads(pickle.dumps(DeltaGenerator.markdown))
    print("pickle DeltaGenerator.markdown round-trips:", f is DeltaGenerator.markdown)
    p = HelpProto()
    _marshall(p, st.sidebar)
    vals = [
        m.value
        for m in p.members
        if "delta_generator" in m.value or "elements." in m.value
    ]
    print(f"st.help(st.sidebar) member values mentioning a module: {len(vals)}")


report("today (rewrite in place)")
for mixin in DeltaGenerator.__bases__:
    for func in mixin.__dict__.values():
        if callable(func):
            func.__module__ = mixin.__module__
report("without rewrite (each method keeps its defining module)")
