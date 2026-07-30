This is an **enhancement** request for `st.session_state` ergonomics: return `None` when reading an uninitialized key/attribute instead of raising, in order to cut the common `if "foo" not in st.session_state` initialization boilerplate and simplify empty event/selection checks (e.g. `if event_data.selection.points`).

Today this deliberately raises: `SessionStateProxy.__getitem__` delegates to `SessionState.__getitem__` (`lib/streamlit/runtime/state/session_state.py`), which raises `KeyError` for missing keys, and `SessionStateProxy.__getattr__` (`lib/streamlit/runtime/state/session_state_proxy.py`) converts that `KeyError` into an `AttributeError`. The referenced `AttributeDictionary` (`lib/streamlit/util.py`) already backs the recursive, attribute-style access used for chart/dataframe selection event data, but it too raises `AttributeError`/`KeyError` on missing entries. As the author notes, defaulting to `None` is a **breaking change**: it silently masks typos and diverges from `dict` semantics, so it would likely need to be opt-in or paired with a migration path.

### Related Issues

- [#10089 — Session State convenience function for initialization](https://github.com/streamlit/streamlit/issues/10089): Same underlying motivation (reducing session-state initialization boilerplate), approached via a bulk `init({...})` helper rather than a `None` default.
- [#14717 — Native support for multi-level nested keys in `st.session_state`](https://github.com/streamlit/streamlit/issues/14717): Another session-state access-ergonomics enhancement about nested/attribute-style access, closely tied to the `AttributeDictionary` behavior referenced here.
- [#13065 — Provide ruff linting rules for Streamlit](https://github.com/streamlit/streamlit/issues/13065): Targets the same class of problem (common `st.session_state` initialization/misuse patterns) via static analysis instead of changing runtime behavior.

---
*This is an automated triage comment using `claude-opus-4-8-thinking-xhigh`. Please verify the suggested labels and related issues.*
