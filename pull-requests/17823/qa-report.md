# QA Report: stop rewriting mixin `__module__` per DeltaGenerator (#17801)

## Summary
- **Date:** 2026-11-02
- **Branch:** `fix/delta-generator-module-rewrite` (commit `e1a1f36114`)
- **Python:** 3.14.8 (GIL build), macOS arm64
- **Browser checks (Playwright):** 43 run, 43 passed, 0 failed
- **Differential checks (branch vs `origin/develop`, same interpreter):** no unexpected differences
- **Unit tests (changed test files):** 173 passed; ruff lint and format clean

## Overall status
**PASS. I consider the change ready.** No product issues found. The only user-visible differences are the
intended module paths, plus a source-line shift in `help.py` caused by the deleted lines.

## How I tested

1. **Differential comparison against develop.** I extracted `origin/develop:lib/streamlit` into
   `work-tmp/qa-delta-generator-module-rewrite/develop_lib/` (only `delta_generator.py` and `help.py`
   differ from the branch). I ran the same scripts under `PYTHONPATH=lib` and under the develop copy:
   - `diff_dump.py` / `diff_compare.py`: the `st.help` proto (type, value, docstring, members) for 42
     objects, plus `inspect.signature`, `inspect.getdoc`, source file and line,
     `inspect.getmodule` and `__module__` for every public `st.*` callable. Also the `pydoc` header,
     pickling `DeltaGenerator.markdown`, and `DeltaGenerator`'s own method modules after creating
     every container type.
   - `apptest_dump.py`: ran the whole QA app through `AppTest` with interactions (expander button,
     tab text input, popover checkbox, three reruns) and diffed all 57 emitted element protos.
2. **Browser QA.** I ran `make debug` on `test_app.py` and executed `qa_test.py` with Playwright. It
   checks the rendered name, type, value line, docstring and member count of 16 `st.help` elements,
   both on first load and after reruns. It also exercises widgets inside expander, tabs, status,
   popover and dialog.
3. **Regression test validity.** `regression_check.py` runs the new unit test's two assertions
   standalone against both versions.
4. **Performance spot check.** `perf_spot.py` times `DeltaGenerator()` and 2,000 `st.text` calls in `AppTest`.

## Test results

### Differential (branch vs develop)
| ID | Scenario | Result |
|----|----------|--------|
| D1 | `st.help` proto for 42 objects | Only the `value` of mixin methods differs, and only in the module prefix (e.g. `streamlit.delta_generator.MarkdownMixin.markdown` → `streamlit.elements.markdown.MarkdownMixin.markdown`). Docstrings, types and members are identical. The `st.sidebar` member list is identical (87 members). |
| D2 | `inspect` on all public `st.*` callables | Signatures, docstrings, source files and lines are identical. `__module__` and `getmodule` move from `streamlit.delta_generator` to 55 defining modules under `streamlit.elements.*`. The only line change is `st.help`'s own source line (48 → 44), because four lines were deleted above it in `help.py`. `cache_data` and `cache_resource` source lookup raises `TypeError` on both versions (pre-existing, unrelated). |
| D3 | `pydoc` `help(st.markdown)` | Only the header changes: `method markdown in module streamlit.elements.markdown` |
| D4 | `DeltaGenerator` own methods after creating containers | Develop: 14 methods (e.g. `__init__`, `_enqueue`) become `streamlit.elements.lib.mutable_popover_container`, which confirms the subclass corruption. Branch: stable. |
| D5 | Pickle `DeltaGenerator.markdown`, `copy.copy(st.sidebar)` | Same on both versions (pickle works; `copy` raises the same `StreamlitAPIException` on both). |
| D6 | Full app through `AppTest` with interactions | All 57 element protos are identical after normalising the module prefix. The 7 raw differences are exactly the `st.help` elements for st commands. Session state and exceptions are identical. |

### Browser (Playwright), all passed, on first load and after reruns
| ID | Scenario | Notes |
|----|----------|-------|
| F1 | `st.help(st.markdown)` | Type `method`, value `streamlit.elements.markdown.MarkdownMixin.markdown(body: ...)`, no `self`, docstring shown |
| F2 | `st.help(st.button)` | `streamlit.elements.widgets.button.ButtonMixin.button(label: ...)` |
| F3 | `st.help(st.dataframe)` | `streamlit.elements.arrow.ArrowMixin.dataframe(data: ...)` |
| F4 | `st.help(st.write)` | `streamlit.elements.write.WriteMixin.write(*args: ...)` |
| F5 | `st.help(st.sidebar)` | `DeltaGenerator`, 87 members |
| F6a | `st.help(st.container())` | `DeltaGenerator`, 87 members |
| F6b | `st.help(st.expander(...))` | `ExpanderContainer`, 88 members |
| E1 | User function | `__main__.user_func(a: int, b: str = 'x') -> str` with docstring |
| E2 | User class instance | `Dog`, 2 members |
| E3 | Builtin `len` | `builtins.len(obj, /)` |
| E4 | numpy ufunc `np.minimum` | Renders, 13 members, no error |
| E5 | Object whose `__module__` raises `AttributeError` | Renders, no error |
| E6 | User function whose first parameter is `element` | Signature kept intact: `(element, x)` (the removed branch only ever applied to `streamlit.delta_generator` functions) |
| I1 | Expander, tabs, status, popover and dialog with widgets | Button, text input, tab switch, popover checkbox, and dialog open and close all work |
| I2 | Reruns (session state persists) | Run count increments; tab input and popover checkbox state persist; no `stException` |
| I3 | Magic: bare `st.markdown`, `st.button` | Help element shown with the new module path |
| I4 | `st.help(st.text)` inside an expander after all container types were created | Correct module (`streamlit.elements.text`); no `mutable_*` module leaks |

### Unit tests and regression-test validity
- `help_test.py` and `delta_generator_test.py`: 173 passed (including the new benchmark).
- The new regression test's assertions **fail on develop** (14 `DeltaGenerator` methods corrupted;
  128 mixin callables report `streamlit.delta_generator`) and **pass on the branch**, so the test does
  guard the bug. Note: running pytest with `PYTHONPATH` pointing at another library copy doesn't work,
  because the repo's pytest config prepends the worktree `lib/`. I used a standalone script instead.

### Performance spot check (GIL build, best of several runs)
| | develop | branch |
|---|---|---|
| `DeltaGenerator()` | 10.40 µs | 0.05 µs |
| 2,000 `st.text` calls in `AppTest` | 78.7 ms (39.4 µs/call) | 51.3 ms (25.7 µs/call) |

This is consistent with the implementer's free-threaded measurements in `work-tmp/bench/issue_repro_results.jsonl`,
which I did not re-run: on develop, throughput collapses at two or more threads; on the branch it scales.

## Issues found
None attributable to the change.

## Observations (not caused by this branch)
- **Status collapses on completion.** `with st.status(..., expanded=True)` followed by
  `status.update(label=..., state="complete")` (no `expanded` argument) renders collapsed in the
  browser. The emitted proto is identical on develop, so this is existing frontend behavior.
- **Benign console message.** The frontend logs `Cannot send rerun backMessage when disconnected from server.`
  once each time a fresh browser session connects. It's unrelated to this change.

## Recommendations / notes for the PR
- Other `__module__` readers in `lib/streamlit`: `cache_utils` and `fragment.py` hash `func.__module__`,
  but only for functions the user wraps with `st.cache_*` or `st.fragment`. They would only be
  affected if a user cached a bound Streamlit command, and then the effect is a one-time key change.
  This isn't worth acting on; I mention it for completeness alongside the plan's consumer analysis.
- No repo code outside the changed files references `streamlit.delta_generator.<X>Mixin` or the removed
  `CONFUSING_STREAMLIT_SIG_PREFIXES` / `is_delta_gen`.
- Not tested: free-threaded throughput (already measured by the implementer), and the external docs
  site generator (the plan's analysis covers it; it uses source and signature lookups, which D2 shows are unchanged).

## Artifacts
All files are in `work-tmp/qa-delta-generator-module-rewrite/`: `test-plan.md`, `test_app.py`,
`qa_test.py`, `qa_results.txt`, `diff_dump.py`, `diff_compare.py`, `diff_result.txt`, `branch.json`, `develop.json`,
`apptest_dump.py`, `apptest_branch.json`, `apptest_develop.json`, `regression_check.py`, `perf_spot.py`,
screenshots (`help_markdown.png`, `dialog.png`, `popover.png`, `status.png`, `full_initial.png`), and
`develop_lib/` (develop's library copy for the differential runs).
