# Implementation plan: missing `st.*` lookup must not import suggestion helpers

Issue: [#17298](https://github.com/streamlit/streamlit/issues/17298)
Branch: `lukasmasuch/6oja4` (same commit as `origin/develop`, contains the regression from PR #16912, Streamlit 1.65.0)
Phase 4 QA: **not warranted** (localized backend-only import side effect; user-visible error text stays the same)

## Bug summary and reproduction notes

Since 1.65, any failed attribute lookup on the `streamlit` module imports `streamlit.command_suggestions`, which imports `difflib` at module level. That inserts keys into `sys.modules` while the caller is still iterating it and raises `RuntimeError: dictionary changed size during iteration`.

`hasattr`, `getattr(obj, name, default)`, and `from streamlit import missing` all call module `__getattr__` and then swallow `AttributeError` **without** formatting it. The import has already happened. Existing names such as `st.button` never enter `__getattr__`.

Confirmed on this checkout with `uv run python`, Python 3.14, Streamlit 1.65.0:

```python
import sys
import streamlit
[m for m in sys.modules.values() if getattr(m, "date", None) is not None]
# RuntimeError: dictionary changed size during iteration
```

```python
import sys, streamlit
before = set(sys.modules)
hasattr(streamlit, "date")  # False
# sorted(set(sys.modules) - before) == ['difflib', 'streamlit.command_suggestions']
```

Same import for a private miss (`hasattr(streamlit, "_not_public")`). `from streamlit import missing` raises `ImportError` and does **not** include the suggestion (import machinery probes with `hasattr` and does not stringify the `AttributeError`).

Real misses must keep today's user-visible text, produced by `missing_streamlit_attribute_message` (`lib/streamlit/command_suggestions.py`):

- `st.experimental_rerun` → `module 'streamlit' has no attribute 'experimental_rerun'. st.experimental_rerun has been removed. Use st.rerun instead.`
- `st.text_inpt` → `module 'streamlit' has no attribute 'text_inpt'. Did you mean st.text_input?`
- `st.date` → `module 'streamlit' has no attribute 'date'`
- `st._not_public` → `module 'streamlit' has no attribute '_not_public'`

`name` and `obj` on the `AttributeError` must stay set. `format_uncaught_exception` (`lib/streamlit/runtime/metrics_util.py` around lines 589-597) records `AttributeError:<attribute>` from those fields and only falls back to parsing `str(exc)` when **both** are missing. The in-app exception element displays `str(exception)` (`lib/streamlit/elements/exception.py` line 204). `type(exc)` must stay builtin `AttributeError` (`type(exc).__name__` is the telemetry label; a subclass would show up as a different type).

No Streamlit server is required to reproduce or verify this.

## Root cause

`lib/streamlit/__init__.py` lines 334-339: module `__getattr__` (inside `if not TYPE_CHECKING`) lazy-imports `raise_missing_streamlit_attribute` on every miss.

`raise_missing_streamlit_attribute` (`command_suggestions.py` lines 144-161) builds the full message immediately, then raises `AttributeError(message, name=name, obj=st)`.

`command_suggestions.py` line 17 imports `get_close_matches` from `difflib` at module import. Loading the submodule also binds `st.command_suggestions` (submodule import sets the attribute on the parent package).

`hasattr` / `getattr(..., default)` never call `str()` on the swallowed exception, but the import already mutated `sys.modules`. Confirmed locally: constructing `AttributeError` with a non-string argument does not call `str()`; `str(exc)` does, via `BaseException.__str__` → `str(args[0])`. Traceback formatting and `exception.marshall` do call `str(exc)`.

Do **not** fix this by importing `command_suggestions` at `import streamlit` time. That changes import-time behavior versus 1.64 and binds `st.command_suggestions` for every process.

## Relevant existing patterns

- **Runtime hook is hidden from type checkers.** `lib/streamlit/__init__.py` lines 328-343. `if not TYPE_CHECKING` wraps `__getattr__`; `TYPE_CHECKING` is deleted afterward (line 343) so it is not a public `st` name. mypy only honors the unaliased `TYPE_CHECKING` name. `lib/tests/streamlit/typing/module_getattr_types.py` asserts `st.not_a_streamlit_command` stays an unresolved attribute. Do not move `__getattr__` outside that guard.
- **Private helpers already live in `__init__.py`.** Line 46: prefix with `_` anything the user should not see. `_update_logger` (line 176) is the local private-function pattern. There is no `__all__`.
- **Message builder vs raiser.** `missing_streamlit_attribute_message` (lines 102-141) returns the string. It returns before any close-match work for private names (`name.startswith("_")`, line 105), removed names (`_REMOVED_STREAMLIT_ATTRIBUTES`, line 108), `bokeh_chart`, and `input`. Only the typo path calls `suggest_streamlit_commands` (line 137), which is what needs `difflib`.
- **Catalog snapshot.** `public_streamlit_names` (lines 61-80) copies `vars(module)` before iterating so a concurrent submodule import cannot raise `RuntimeError` on the module dict. It drops `_` names and `ModuleType` values, so a later `st.command_suggestions` binding stays out of the catalog (`command_suggestions_test.py` line 173). Leave this function alone.
- **Telemetry uses `name` / `obj`, not the message class.** `format_uncaught_exception` (`metrics_util.py` lines 589-601) checks `obj is sys.modules.get("streamlit")` and `exc.name`. The regex fallback (`_STREAMLIT_ATTRIBUTE_RE`, line 256) is `fullmatch` and does **not** match enriched messages (`... Did you mean ...`). Tests in `command_suggestions_test.py` already assert `format_uncaught_exception(error) == "AttributeError:<name>"`.
- **Display path is `str(exception)`.** `exception.py` line 204. `ExceptionTest.test_uncaught_app_exception_show_everything` (`exception_test.py` lines 174-183) accesses `st.format(...)` and expects `proto.message == "module 'streamlit' has no attribute 'format'"` and `proto.type == "AttributeError"`.
- **Fresh-interpreter tests.** `lib/tests/streamlit/streamlit_test.py` (`test_pydoc`, `test_cold_import_time`) spawn `sys.executable` so already-imported modules in the pytest process cannot hide an import side effect. Follow that. Do not `importlib.reload` in-process.

`raise_missing_streamlit_attribute` has no other callers (only `__init__.py` line 337). Existing suggestion tests go through `getattr(st, name)` and compare `str(error)`, never `error.args[0]`.

## Files to create or modify

Create none.

Modify:

1. `lib/streamlit/__init__.py` — raise builtin `AttributeError` immediately with a private lazy message object defined in this file.
2. `lib/streamlit/command_suggestions.py` — move the `difflib` import into `suggest_streamlit_commands`; delete `raise_missing_streamlit_attribute` (and the now-unused `NoReturn` import).
3. `lib/tests/streamlit/command_suggestions_test.py` — add one subprocess regression test; tighten the existing `from streamlit import ...` test so the `ImportError` text must not contain the suggestion.

Do not change `module_getattr_types.py`, `metrics_util.py`, `exception.py`, `public_streamlit_names`, or the embedded agent skill. Do not add the message type to any public export.

## Implementation steps

### 1. Add `_MissingStreamlitAttributeMessage` in `__init__.py`

Put the class in `lib/streamlit/__init__.py`, immediately **above** the `if not TYPE_CHECKING` block (around line 334). It must not live in `command_suggestions.py`: the object has to exist before the exception is raised, and importing that module at raise time is the bug.

`__init__.py` does not import `sys` and does not use `from __future__ import annotations`. Keep annotations to builtins (`str`, `None`). Do not subclass `AttributeError` or `str`. Do not give the class a `__repr__` that formats the suggestion (`repr(exc)` would then import during debugging). Underscore prefix matches line 46; that keeps it off the public `st` surface (`public_streamlit_names` already drops `_` names). Defining the class must not import `command_suggestions`.

```python
class _MissingStreamlitAttributeMessage:
    """Lazy AttributeError argument for a missing top-level ``st.*`` name.

    Attribute probes swallow the error without formatting it. The suggestion
    text is built only when ``str()`` runs, so those probes do not import
    ``streamlit.command_suggestions`` or ``difflib``.
    """

    def __init__(self, name: str) -> None:
        self._name = name

    def __str__(self) -> str:
        # Import only while the message is rendered. ``__name__`` is this
        # module's global ("streamlit"), not the missing attribute.
        # Call the message builder only. ``getattr`` of ``name`` on the
        # module would re-enter ``__getattr__``.
        import sys
        from streamlit.command_suggestions import missing_streamlit_attribute_message

        try:
            return missing_streamlit_attribute_message(
                self._name, sys.modules[__name__]
            )
        except Exception:  # pragma: no cover - defensive
            return f"module 'streamlit' has no attribute '{self._name}'"
```

This replaces the defensive `try/except` currently in `raise_missing_streamlit_attribute` (lines 152-155). Keep the `pragma: no cover - defensive` reason.

`from streamlit.command_suggestions import ...` inside `__str__` binds `st.command_suggestions` only when a message is rendered. That is acceptable. Importlib may `hasattr` the parent while loading the submodule; that probe raises a new `AttributeError` and does not call `__str__`, so it does not loop. `missing_streamlit_attribute_message` reads `_REMOVED_STREAMLIT_ATTRIBUTES` and `vars(module)` (via `public_streamlit_names`). It does not look up the missing name.

### 2. Raise immediately from `__getattr__`

Replace the body of `__getattr__` (lines 336-339). Leave the function inside `if not TYPE_CHECKING`, and still `del TYPE_CHECKING` afterward.

```python
def __getattr__(name: str) -> object:
    import sys

    module = sys.modules[__name__]
    # name and obj feed uncaught-exception telemetry
    # (AttributeError:<attribute>) without parsing the message.
    raise AttributeError(
        _MissingStreamlitAttributeMessage(name),
        name=name,
        obj=module,
    )
```

`obj` must be `sys.modules["streamlit"]` (same object as `sys.modules[__name__]` here) so `format_uncaught_exception` recognizes it. A local `import sys` does not bind `st.sys`. Do not call `raise_missing_streamlit_attribute`. Do not import `command_suggestions` on this path.

`__getattr__` still must not run for names already in the module dict (`st.button`, and `command_suggestions` only after a message has been formatted).

### 3. Defer `difflib` inside `suggest_streamlit_commands`

In `command_suggestions.py`, delete line 17 (`from difflib import get_close_matches`). Import it as the first line of `suggest_streamlit_commands` (line 83), which is the only caller (`get_close_matches(...)` at line 89).

Effect when a message **is** shown:

- Private names return at line 105 and do not import `difflib`.
- Removed names, `bokeh_chart`, and `input` return before `suggest_streamlit_commands` and do not import `difflib`.
- Typos and unknown public names (`text_inpt`, `date`) do import `difflib`, because they search for close matches.

Probes import neither module, because they never call `__str__`.

### 4. Delete `raise_missing_streamlit_attribute`

Remove the function (lines 144-161) and drop `NoReturn` from the typing import on line 19. Keeping an eager raiser gives a second path that reintroduces the import if `__getattr__` calls it. Nothing else in the repo calls it. The message builder stays the single source of suggestion text.

Do not add a public wrapper, and do not re-export the lazy message class from `command_suggestions`.

## Test strategy

### Unit

**New test** in `lib/tests/streamlit/command_suggestions_test.py`: `test_attribute_probe_does_not_import_suggestion_helpers`.

This file imports `streamlit.command_suggestions` at collection time (lines 20-27), which hides the side effect in the parent process. The regression test **must** run in a fresh interpreter: `subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=False)` and assert `returncode == 0`, including stderr in the failure message. Same pattern as `streamlit_test.py` (`sys.executable`, not a hardcoded `python`). Do not mark it `slow`.

Child script, in this order, after `import streamlit as st`:

1. **Probes add nothing.** Snapshot `set(sys.modules)` after import. `hasattr(st, "date")` is `False`. `getattr(st, "date", None)` is `None`. `hasattr(st, "_not_public")` is `False`. `st.button` still resolves. Neither `streamlit.command_suggestions` nor `difflib` is in `set(sys.modules) - before`. (`import streamlit` itself does not load either module today, so an absolute `not in sys.modules` check is also valid.)
2. **List-comprehension repro.** `[m for m in sys.modules.values() if getattr(m, "date", None) is not None]` completes and does not raise `RuntimeError`. Do not assert the list is empty (`datetime` and similar modules expose `date`).
3. **`from streamlit import` stays a plain `ImportError` and still imports nothing.** `from streamlit import experimental_rerun` raises `ImportError`. `str(exc)` contains `experimental_rerun` and does not contain `has been removed` or `Did you mean`. `streamlit.command_suggestions` and `difflib` are still absent. Do not try to attach the suggestion to this `ImportError`.
4. **Shown removal message imports the helper, not `difflib`.** Accessing `st.experimental_rerun` raises. Before `str(exc)`: `streamlit.command_suggestions` not in `sys.modules`, `type(exc) is AttributeError`, `exc.name == "experimental_rerun"`, `exc.obj is st`, `exc.args[0]` is not a `str`. After `str(exc)`: text equals `module 'streamlit' has no attribute 'experimental_rerun'. st.experimental_rerun has been removed. Use st.rerun instead.` `streamlit.command_suggestions` is present. `difflib` is still absent (removal map returns before `suggest_streamlit_commands`).
5. **Shown typo imports `difflib`.** `str` of the `st.text_inpt` error equals `module 'streamlit' has no attribute 'text_inpt'. Did you mean st.text_input?` and `difflib` is now in `sys.modules`.

Assert `streamlit.command_suggestions` is absent until step 4's `str()` so the test fails if raise-time code imports the helper.

**Existing tests — do not rewrite assertions onto `args[0]`.** Searched `lib/tests`: no test compares this `AttributeError`'s `args[0]` to a `str`. They use `str(error)`:

- `test_removed_attributes_name_the_replacement` (also `error.name`, `error.obj is st`, `not isinstance(error, StreamlitAPIException)`, `format_uncaught_exception`)
- `test_removed_cache_lists_both_successors`
- `test_removed_bokeh_chart_points_at_the_component`
- `test_input_lists_input_widget_commands`
- `test_typo_suggestions_use_the_public_command`
- `test_unrelated_names_keep_the_standard_attribute_error`
- `test_format_does_not_suggest_form`
- `test_suggestions_exclude_internal_modules` (`"command_suggestions" not in catalog` must stay true after the submodule is imported, because the value is a `ModuleType`)
- `test_existing_public_attributes_are_unchanged`
- `test_private_names_do_not_get_suggestions`
- `test_missing_streamlit_attribute_message_keeps_standard_prefix` (calls the builder directly)

`str(exc)` behavior stays. `args[0]` becomes the private message object; any new assertion must compare `str(exc)`.

**Tighten** `test_from_import_missing_name_is_import_error` (lines 194-197). `match="experimental_rerun"` also matches a message that includes the suggestion, because the old name appears in the hint. After the `pytest.raises`, assert `"has been removed" not in str(exc_info.value)` and `"Did you mean" not in str(exc_info.value)`.

`ExceptionTest.test_uncaught_app_exception_show_everything` needs no edit. It locks the display string for `st.format` through `exception.marshall` → `str(exception)`. It must still pass.

`module_getattr_types.py` needs no edit if the `if not TYPE_CHECKING` guard stays. Those files are not pytest tests.

### E2E

Skip. This cannot be reached through the UI. It is an import side effect of attribute probes (`hasattr` / `getattr` with a default / `from streamlit import`) in the same process that is iterating `sys.modules`. No Playwright app path calls that probe.

### Phase 4 QA

**Not warranted.** Localized backend-only. No widget, layout, or interaction change. User-visible `AttributeError` text is preserved, not changed. Skip `/qa-testing-feature`.

## Verification commands

From the repo root, after the code change:

```bash
uv run python -c '
import sys
import streamlit as st

before = set(sys.modules)
assert hasattr(st, "date") is False
assert getattr(st, "date", None) is None
assert hasattr(st, "_not_public") is False
assert st.button
added = set(sys.modules) - before
assert "streamlit.command_suggestions" not in added, sorted(added)
assert "difflib" not in added, sorted(added)

listed = [m for m in sys.modules.values() if getattr(m, "date", None) is not None]
assert isinstance(listed, list)

try:
    st.experimental_rerun
except AttributeError as exc:
    assert "streamlit.command_suggestions" not in sys.modules
    assert type(exc) is AttributeError and exc.name == "experimental_rerun" and exc.obj is st
    shown = str(exc)
assert shown == "module '\''streamlit'\'' has no attribute '\''experimental_rerun'\''. st.experimental_rerun has been removed. Use st.rerun instead."
assert "streamlit.command_suggestions" in sys.modules
assert "difflib" not in sys.modules

try:
    st.text_inpt
except AttributeError as exc:
    typo = str(exc)
assert typo == "module '\''streamlit'\'' has no attribute '\''text_inpt'\''. Did you mean st.text_input?"
assert "difflib" in sys.modules
'

uv run pytest lib/tests/streamlit/command_suggestions_test.py
uv run pytest lib/tests/streamlit/elements/exception_test.py -k test_uncaught_app_exception_show_everything
```

No running Streamlit server. The first command is the Phase 1 repro plus the “stringify is what imports the helper” check. The pytest file is the regression suite (including the new subprocess test). The exception test is the in-app `str(exception)` path for a plain miss (`st.format`).
