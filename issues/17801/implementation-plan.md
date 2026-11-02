# Implementation plan: stop rewriting mixin `__module__` on every `DeltaGenerator`

Issue: [#17801](https://github.com/streamlit/streamlit/issues/17801)

## Summary

`DeltaGenerator.__init__` loops over every callable on every base class and sets `func.__module__ = self.__module__`. It does this on every instance, and Streamlit creates a new `DeltaGenerator` for every element call.

That causes three problems:

1. **Free-threaded Python serializes.** Concurrent script threads keep writing to the same shared function objects. On 3.14t, `DeltaGenerator()` throughput drops from about 12,000/s on one thread to 40–130/s on two or more (numbers from the issue).
2. **It is most of the per-element cost on the normal GIL build.** On an Apple M4 Pro with Python 3.13, the loop takes about 10.4 µs of the 10.7 µs that `DeltaGenerator()` costs. A `st.text` call costs about 32 µs end to end in `AppTest`, so the loop is roughly 30% of it.
3. **Container subclasses corrupt the values.** The loop walks `self.__class__.__bases__`. For `ExpanderContainer`, `TabContainer`, `StatusContainer`, `PopoverContainer` and `Dialog`, the only base is `DeltaGenerator`. Creating one of them rewrites `DeltaGenerator`'s *own* methods to the subclass's module. For example, after an expander is created, `DeltaGenerator._enqueue.__module__` is `streamlit.elements.lib.mutable_expander_container`. The next container of another type rewrites them again.

**Decision: remove the rewrite entirely.** Every method keeps the `__module__` of the file that defines it. Also remove the `st.help` branch that existed only to support the rewrite, which has been dead since 2020.

## Options considered

| Option | Values users see | Subclass corruption | Cost per element on the GIL build |
|---|---|---|---|
| Guard from the issue (assign only when the value differs) | Unchanged | Still rewrites on every switch between container types | About 10.3 µs. The cost is walking the 127 callables, not the assignment. |
| Rewrite once at import, restricted to `DeltaGenerator.__bases__` | Unchanged | Fixed | About 0 |
| **Remove the rewrite (chosen)** | Module path changes from `streamlit.delta_generator` to the defining module (see below) | Fixed, since nothing rewrites anything | About 0 |

Removal is the cleanest option. Streamlit stops mutating its own function objects, and two pieces of legacy machinery go away. The safety assessment below shows that the only behavior change is the module path string. If a reviewer insists on keeping the old strings, fall back to rewriting once at import: use a named class-level helper applied right after the `DeltaGenerator` class body, walking `DeltaGenerator.__bases__` explicitly. Do not use `__init_subclass__`. It fires for the container subclasses, which are the source of the corruption.

## Safety assessment

### Why the rewrite exists

- **2019, [#275](https://github.com/streamlit/streamlit/pull/275):** rebuilt `st.help`. Methods from the old `streamlit.DeltaGenerator` module were shown with the module `streamlit` (via `CONFUSING_STREAMLIT_MODULES`). Prefixes such as `(self, element, ` were also stripped from their signatures (via `CONFUSING_STREAMLIT_SIG_PREFIXES`).
- **February 2020, [#1099](https://github.com/streamlit/streamlit/pull/1099):** the `_with_element` decorator hid `self`. The prefix list shrank to `("(element, ",)`.
- **Mid-2020, [#1762](https://github.com/streamlit/streamlit/pull/1762) and [#1805](https://github.com/streamlit/streamlit/pull/1805):** `delta_generator.py` was split into mixins. These PRs removed the `element` parameter from every command and deleted `_with_element`. #1762 added the `__module__` rewrite, with the stated goal to "not break any docs". The likely purpose was to keep the module checks above matching after the methods moved into `streamlit.elements.*`.
- **2023, [#5857](https://github.com/streamlit/streamlit/pull/5857):** redesigned `st.help`. It dropped `CONFUSING_STREAMLIT_MODULES`, so `st.help` shows `__module__` as is. It kept the `(element, ` stripping, guarded by `obj.__module__ == "streamlit.delta_generator"`.

### The dead `st.help` branch

`_get_signature` in `lib/streamlit/elements/help.py` strips `(element, ` from the signature when `obj.__module__ == "streamlit.delta_generator"`. No `DeltaGenerator` method has had an `element` parameter since #1805. I checked all 127 mixin callables (125 functions and 2 `staticmethod`s): every function's first parameter is `self`. Bound methods such as `st.markdown` hide `self` from `inspect.signature` anyway. The only test that reaches the branch (`test_get_signature_strips_element_prefix_for_delta_generator_callables`) spoofs `__module__` on a made-up function.

### Who reads these values

- **Inside `lib/streamlit`:** only `st.help`, which uses `__module__` in two places:
  - The displayed value line (`_get_module` → `_get_value`). The path changes; see the table below.
  - The dead branch above.

  Telemetry (`metrics_util`) uses the `__module__` of argument *types*, not of command functions. Caching and hashing don't read command `__module__`.
- **`lib/tests`:** `help_test.py::test_deltagenerator_func` asserts `streamlit.delta_generator.MediaMixin.audio(...)`. The many `patch("streamlit.delta_generator.DeltaGenerator.<name>")` calls look the attribute up on the module, so they don't depend on `__module__`.
- **Frontend:** no references to `delta_generator`.
- **E2E:** `mega_tester_app.py` calls `st.help(st.write)`, but no snapshot covers it. `st_help.py` only calls `st.help` on user-defined objects.
- **Docs site** ([`streamlit/docs` `python/generate.py`](https://github.com/streamlit/docs/blob/main/python/generate.py)):
  - Source links: it unwraps `__wrapped__`, then calls `inspect.getsourcefile` and `inspect.getsourcelines`. Both read the function's code object. Both cases give `streamlit/elements/markdown.py`, line 91, for `st.markdown`.
  - Names and signatures: it walks `dir(streamlit)` and calls `inspect.signature`, `getmembers` and `isfunction`. None of these depend on `__module__`.
  - Its one `__module__` check is for `ContextProxy` properties, which this change doesn't touch.
- **Third-party code:** a GitHub code search for `__module__ == "streamlit.delta_generator"` only found vendored copies of Streamlit's own `doc_string.py` and `help.py`.

### What changes for users

I compared both states in one process with [`compare_module_paths.py`](https://issues.streamlit.app/agent_wiki_explorer?file=issues/17801/compare_module_paths.py). It resets each mixin callable's `__module__` to its mixin's module. Every difference is the module path:

| Output | Today | After |
|---|---|---|
| `st.help(st.markdown)` value | `streamlit.delta_generator.MarkdownMixin.markdown(body: ...)` | `streamlit.elements.markdown.MarkdownMixin.markdown(body: ...)` |
| `st.help(st.button)` value | `streamlit.delta_generator.ButtonMixin.button(...)` | `streamlit.elements.widgets.button.ButtonMixin.button(...)` |
| `help(st.markdown)` header line | `method markdown in module streamlit.delta_generator` | `method markdown in module streamlit.elements.markdown` |
| `inspect.getmodule(st.markdown)` | `streamlit.delta_generator` | `streamlit.elements.markdown` |

These are unchanged: signatures and docstrings in `st.help` and `inspect`, the `st.help(st.sidebar)` member list (it shows no module paths), source file and line lookups, and pickling of `DeltaGenerator.markdown`. The value line already pairs the module with the mixin class name, so today's `streamlit.delta_generator.MarkdownMixin.markdown` is a mixed path. The new one points to where the code lives.

### Completeness checks

These confirm that nothing else depends on the rewrite happening per instance:

- No mixin inherits from another mixin. Every base of `DeltaGenerator` has `object` as its only base.
- Nothing adds or replaces callables on the mixins after import, including after running elements and containers that import lazily (dataframe, expander, tabs, status, popover).
- `streamlit/__init__.py` creates `_main` at import, so in practice the rewrite has always happened at import.

## Changes

### `lib/streamlit/delta_generator.py`

Delete the loop at the end of `DeltaGenerator.__init__`, along with its comment ("Change the module of all mixin'ed functions to be st.delta_generator ...").

### `lib/streamlit/elements/help.py`

- Delete `CONFUSING_STREAMLIT_SIG_PREFIXES`.
- In `_get_signature`, delete the `is_delta_gen` block. The function then returns the signature straight from `inspect.signature`.
- Remove any imports this leaves unused. `contextlib` is used only by that block.

### Tests

- **`lib/tests/streamlit/elements/help_test.py`:**
  - Update `test_deltagenerator_func` to expect `streamlit.elements.media.MediaMixin.audio(...)`.
  - Delete `test_get_signature_strips_element_prefix_for_delta_generator_callables`.
  - Keep `test_get_signature_for_bound_delta_generator_method_does_not_leak_self`. It covers the behavior users rely on.
- **`lib/tests/streamlit/delta_generator_test.py`:** add a regression test that fails on `develop`. Snapshot the `__module__` of every callable in `DeltaGenerator.__dict__` and in each base's `__dict__`. Then create a `DeltaGenerator` and each container type (`st.expander`, `st.tabs`, `st.status`, `st.popover`). Assert two things:
  - Every value is unchanged from the snapshot.
  - Each mixin callable's `__module__` equals its mixin's `__module__`.

  The second assertion fails on `develop` because import already rewrote every mixin callable to `streamlit.delta_generator`. The first fails on `develop` because creating a container rewrites `DeltaGenerator`'s own methods.
- **Performance coverage:** `delta_generator.py` is a listed backend hot path. Add a `@pytest.mark.performance` benchmark for `DeltaGenerator` construction next to the existing `benchmark` fixture users (see `lib/tests/conftest.py`, and `balloons_test.py` for the class-based pattern). Run it with `make python-performance-tests`.
- No E2E changes are needed. No snapshot covers `st.help` output for Streamlit commands. Use the `assessing-external-test-risk` skill to confirm.

## Measurements for the PR description

- **The issue's repro script** (`DeltaGenerator()` per second at 1, 2, 4 and 8 threads), before and after, on two builds:
  - Free-threaded 3.14t with `PYTHON_GIL=0`.
  - The normal GIL build, which should improve rather than regress.
- **Single-thread per-element cost:** time 2,000 `st.text` calls in an `AppTest` script, before and after. The baseline on an M4 Pro with Python 3.13 is about 32 µs per call, about 10 µs of it from the loop.
- **Method:** state the machine, Python builds, number of runs, and how the baseline was run (separate checkout or `PYTHONPATH`).

## PR description notes

- Call out the user-visible change: the module path shown by `st.help`, `help()` and `inspect.getmodule` for `st.*` commands. Include the before/after table, and say why it's safe (docs site unaffected, no internal consumers left, no third-party dependents found).
- Summarize the history and the dead `st.help` branch in two or three sentences. Link this plan.
- Explain the subclass corruption. It is the reason the issue's guard isn't enough.
- `Closes #17801`.

## Out of scope

- Other free-threading issues found along the way. List them in the PR description instead.
- Making `st.help` show friendlier names (for example `st.markdown` instead of a mixin path).
- Refactoring the mixin structure or how `DeltaGenerator` is constructed.
