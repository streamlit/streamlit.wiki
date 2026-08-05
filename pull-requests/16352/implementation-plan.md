# TD-001 implementation plan: enable `ty` for first-party Streamlit code

## Requirements

- Preserve `[tool.ty.environment] root = ["./lib"]`. It is what makes files resolve under their real `streamlit.*` module names and prevents `lib/streamlit/typing.py` from shadowing stdlib `typing` (astral-sh/ty#2443).
- Remove or narrow `replace-imports-with-any = ["streamlit.**"]` so `ty` resolves first-party imports. Prefer full removal for TD-001: the current debt is bounded and a partial package allowlist would leave unclear coverage gaps.
- Triage every newly exposed diagnostic. Fix real typing/narrowing defects and use narrow `# ty: ignore[rule]` comments only for intentional invalid calls or known mypy/ty inference differences.
- Remove the global `redundant-cast = "ignore"` override and its obsolete explanatory comments. Keep casts required by mypy, but annotate only the individual sites that `ty` considers redundant; remove a cast when both checkers accept the uncast expression.
- Keep `uv run ty check` and `make python-types` green without weakening other existing rules or excluding first-party directories.
- Update `agent-wiki/references/2026-08-03-tech-debt-tasks.md`: strike through the TD-001 index row, set both index/detail statuses to `Implemented`, and add the PR link when one exists. Do not invent a PR URL before publication.
- No frontend, protobuf, public API, or runtime behavior changes are intended.

## Current baseline and architecture context

- Branch/HEAD researched: `lukasmasuch/fix-td-001` at `d9ec239f1e`, equal to `origin/develop`; the worktree was clean before research.
- Current `uv run ty check` passes only because all `streamlit.**` imports are replaced with `Any`.
- A temporary standalone `ty.toml` matching the repository config except for `replace-imports-with-any = []` reproduced exactly 54 errors:

  | Rule | Count |
  |---|---:|
  | `invalid-method-override` | 22 |
  | `invalid-argument-type` | 17 |
  | `invalid-assignment` | 9 |
  | `unresolved-attribute` | 5 |
  | `unknown-argument` | 1 |

- Enabling first-party imports also exposes 30 non-failing warnings: 16 `redundant-cast` warnings and 14 `possibly-missing-submodule` warnings. The implementation should leave a clean diagnostic surface, not merely a zero exit code.
- This change is wholly in the Python/tooling layer. It does not cross Streamlit's backend/protobuf/frontend boundary described by the architecture guide, so protobuf compilation, frontend changes, and UI debugging are unnecessary.
- `make python-types` runs full-project `ty`, full-project `mypy`, then per-template mypy checks for `lib/streamlit/.agents/.../streamlit_app.py`. `make check` also runs full-project `ty` whenever any Python file changes. `.github/workflows/python-tests.yml` runs `make python-types` across the Python test matrix.

## Existing patterns to follow

- Commit `f8613acefb` (PR #16295) introduced `streamlit.typing`, the `root = ["./lib"]` workaround, `replace-imports-with-any`, and the redundant-cast override. TD-001 should remove only the temporary looseness, not the module-resolution root.
- The repository already pairs checker-specific suppressions on one line, for example `# type: ignore[...] # ty: ignore[...]`. Preserve a mypy ignore when it documents a real cross-checker difference and add the narrow `ty` rule alongside it.
- Existing `ty` suppressions always identify a rule (for example `# ty: ignore[invalid-method-override]`); do not use blanket ignores.
- Recent type-check fixes prefer improving annotations/narrowing or removing genuinely redundant casts over suppressing a checker. Suppressions are appropriate for intentional negative-test calls and for checker limitations such as callable `__name__`/`__qualname__` inference.
- There is no dedicated test harness for `tool.ty` configuration. The regression test for this task is the configured full-project checker itself.

## Files likely to change

### Configuration and task record

- `pyproject.toml`
- `agent-wiki/references/2026-08-03-tech-debt-tasks.md`

### Files containing the 54 current errors

- E2E/type-negative examples: `e2e_playwright/st_app_advanced.py`, `e2e_playwright/st_dialog.py`, `e2e_playwright/st_pyplot.py`
- Template app: `lib/streamlit/.agents/skills/developing-with-streamlit/assets/templates/apps/dashboard-companies/streamlit_app.py`
- Commands/connections: `lib/streamlit/commands/page_config.py`, `lib/streamlit/connections/snowflake_connection.py`, `lib/streamlit/connections/sql_connection.py`
- Elements: `lib/streamlit/elements/lib/built_in_chart_utils.py`, `lib/streamlit/elements/lib/dialog.py`, `lib/streamlit/elements/lib/mutable_expander_container.py`, `lib/streamlit/elements/lib/mutable_popover_container.py`, `lib/streamlit/elements/lib/mutable_status_container.py`, `lib/streamlit/elements/lib/mutable_tab_container.py`, `lib/streamlit/elements/lib/options_selector_utils.py`, `lib/streamlit/elements/lib/skeleton_placeholder.py`, `lib/streamlit/elements/map.py`, `lib/streamlit/elements/table.py`, `lib/streamlit/elements/vega_charts.py`, `lib/streamlit/elements/widgets/button.py`, `lib/streamlit/elements/widgets/chat.py`, `lib/streamlit/elements/widgets/slider.py`
- Navigation/runtime/web: `lib/streamlit/navigation/page.py`, `lib/streamlit/runtime/caching/cache_data_api.py`, `lib/streamlit/runtime/caching/cache_resource_api.py`, `lib/streamlit/runtime/connection_factory.py`, `lib/streamlit/runtime/memory_media_file_storage.py`, `lib/streamlit/runtime/memory_uploaded_file_manager.py`, `lib/streamlit/runtime/state/session_state.py`, `lib/streamlit/web/cli.py`

Central declarations may provide cleaner fixes than repeated call-site casts in `lib/streamlit/elements/lib/color_util.py`, `lib/streamlit/elements/lib/js_number.py`, `lib/streamlit/runtime/caching/cache_utils.py`, and `lib/streamlit/runtime/stats.py`. Change these only when their runtime contract supports the broader or aligned annotation.

### Additional files exposed when `redundant-cast` is restored

- `lib/streamlit/elements/arrow.py`
- `lib/streamlit/elements/deck_gl_json_chart.py`
- `lib/streamlit/elements/graphviz_chart.py`
- `lib/streamlit/elements/layouts.py`
- `lib/streamlit/elements/plotly_chart.py`
- `lib/streamlit/elements/widgets/number_input.py`
- Also overlapping error files: `vega_charts.py`, `button.py`, `slider.py`, and `session_state.py`.

### Files with `possibly-missing-submodule` warnings after first-party resolution

- `e2e_playwright/bidi_components/basics.py`
- `e2e_playwright/bidi_components/error_handling.py`
- `e2e_playwright/bidi_components/session_state_interactions.py`
- `e2e_playwright/st_components_v1_import_via_st.py`
- `e2e_playwright/st_sidebar.py`

No files should be created. No frontend or proto files should change. The final changed-file set may be smaller if central annotation fixes eliminate multiple diagnostics.

## Ordered implementation steps

1. **Enable first-party resolution in configuration.** Remove `[tool.ty.analysis] replace-imports-with-any = ["streamlit.**"]` and its temporary comments. Retain `[tool.ty.environment] root = ["./lib"]` and update the nearby comment so it explains only the still-required shadowing workaround. Remove `redundant-cast = "ignore"` and its temporary comments from `[tool.ty.rules]`.

2. **Fix intentional override-name mismatches without hiding them globally.**
   - Align subclass parameter names with base definitions for cache `read_result`, `write_result`, and `_is_stale`, or make the base parameters positional-only if all call sites are positional and that accurately describes the internal API.
   - Align `StatsProvider.get_stats` parameter names, consuming an intentionally unused `family_names` explicitly if Ruff requires it.
   - Align container `__exit__` parameter names (`typ`, `exc`, `tb`) with `DeltaGenerator.__exit__`.
   - Keep targeted `# type: ignore[override] # ty: ignore[invalid-method-override]` on the six mutable-container `__enter__` methods. Their `Self` return is an intentional runtime/API difference from `DeltaGenerator.__enter__ -> None`, so changing the annotation would be false and changing runtime behavior is out of scope.

3. **Repair safe type narrowing and callable/decorator annotations.**
   - Use local values or explicit narrowing for optional menu-item entries in `page_config.py` and for the ASGI discovery import string in `web/cli.py`.
   - Avoid reassigning a locally declared function to the `CachedFunc` wrapper returned by `cache_data`/`cache_resource` in the two connection implementations and `connection_factory.py`; store the decorated callable in a separately named variable or annotate the wrapper accurately.
   - In chart/color code, either broaden only the predicate helpers in `color_util.py` to accept `object` (they already begin with runtime `isinstance` checks) or narrow/cast pandas scalar values at the call sites. Do not broaden conversion functions that require a real color value.
   - In `slider.py`, create explicitly narrowed numeric min/max variables after the date/time conversion branches before JS bound validation and protobuf assignment; avoid checker-only casts when control flow can establish `int | float`.
   - In `options_selector_utils.py`, retain Enum identity through `all`/generator code with an explicit typed intermediate or narrow cast; do not weaken `_coerce_enum`'s Enum bound.
   - Correct `ChatInputSerde.serialize` to accept the same value domain produced by its deserializer/register-widget generic, while preserving the fact that only a string is serialized back into the proto; narrow `widget_state.value` before assigning `chat_input_proto.value`.
   - Narrow deferred download callables in `button.py` to the exact zero-argument callable result accepted by `MediaFileManager.add_deferred`.
   - Use the established pandas Styler targeted ignore for `table.py`, matching `pandas_styler_utils.py`, if the stub still omits `.data`.
   - For cached callable `__name__`/`__qualname__` and metrics `Page.__init__.__wrapped__`, use a small callable protocol/cast only if it is truthful; otherwise add narrow `unresolved-attribute` ignores with the existing runtime invariant documented.

4. **Handle intentional negative examples and template typing.**
   - Add rule-specific `ty` ignores beside existing mypy ignores for the deliberately invalid `st.form_submit_button(..., foo=...)`, matplotlib kwargs expansion, and Starlette exception-handler variance in E2E app scripts.
   - Correct the dashboard template's `account_types` annotation/narrowing so `aggregate_companies` receives `list[str] | None`; do not suppress a real template API mismatch.

5. **Restore a clean warning surface.**
   - For each of the 16 redundant casts, remove it only when mypy also accepts the expression. Where the cast exists specifically for mypy, keep it and add `# ty: ignore[redundant-cast]` rather than globally disabling the rule again.
   - For `st.components` warnings, prefer explicit supported submodule imports in ordinary E2E apps. Where a test intentionally verifies access through `st.components`, keep that surface and add a targeted `possibly-missing-submodule` ignore.
   - Run `uv run ty check` iteratively until it reports no errors; ideally it should report no warnings as well.

6. **Verify cross-checker compatibility and behavior.** Run Ruff formatting/lint on touched Python files, full `uv run ty check`, full `uv run mypy`, and the per-template mypy check via `make python-types`. Address any unused mypy/ty ignores exposed by the annotation changes without weakening `unused-*` policy further.

7. **Run focused runtime tests where executable logic or annotations changed.** Use the modules listed in the test strategy below. E2E browser execution is not required when E2E edits are comments/import typing only; if an E2E app's executable imports or kwargs change, run its corresponding test with `make run-e2e-test <filename>` as required by repository policy.

8. **Run final repository checks and update the backlog.** Run `make check` after all changes. Then mark TD-001 implemented in both places in the task document, striking through the index row and adding the PR link once available.

## Key decisions and trade-offs

- **Full enablement vs staged package allowlist:** fully remove the replacement rule. Fifty-four errors are manageable, and staged scoping would make coverage hard to understand and would not truly complete TD-001.
- **Semantic fix vs suppression:** prefer changes that express an existing runtime invariant (local narrowing, aligned override names, accurate callable domains). Use `ty` ignores for intentional invalid examples, third-party stub omissions, and deliberate context-manager return incompatibility. Do not distort runtime/public types simply to satisfy one checker.
- **Central annotation vs many casts:** broaden `is_*` predicate inputs when their implementation genuinely accepts arbitrary objects; keep value-conversion APIs narrow. For generic cache and JS-number helpers, avoid broadening a base contract solely to silence a call site.
- **Redundant casts:** the global rule must be restored. A narrow `ty` ignore is preferable when a cast is still needed by mypy, because it documents the inference difference and lets `ty` flag new redundant casts elsewhere.
- **Warnings:** although current `ty` does not fail on warnings, leaving 30 warnings would obscure future regressions. Clean or narrowly suppress them as part of this change.
- **Testing scope:** no new unit/E2E test is needed solely for TOML configuration; `ty check` is the executable assertion. Runtime tests are proportional safeguards for any non-comment source edits.

## Test strategy

1. **Required type/lint gates**
   - `uv run ty check` — primary acceptance test; verifies first-party imports resolve and the entire configured source set is clean.
   - `make python-types` — verifies ty, full mypy, and every standalone template app.
   - `uv run ruff check <touched Python files>` and `uv run ruff format --check <touched Python files>` (or repository make targets as appropriate).
   - `make check` — final changed-file validation; note that it reruns full-project ty.

2. **Focused Python unit tests if corresponding executable code changes**
   - `uv run pytest lib/tests/streamlit/commands/page_config_test.py`
   - `uv run pytest lib/tests/streamlit/connections/snowflake_connection_test.py lib/tests/streamlit/connections/sql_connection_test.py`
   - `uv run pytest lib/tests/streamlit/elements/lib/built_in_chart_utils_test.py lib/tests/streamlit/elements/lib/options_selector_utils_test.py`
   - `uv run pytest lib/tests/streamlit/elements/slider_test.py lib/tests/streamlit/elements/chat_test.py lib/tests/streamlit/elements/download_button_test.py lib/tests/streamlit/elements/table_test.py lib/tests/streamlit/elements/vega_charts_test.py`
   - `uv run pytest lib/tests/streamlit/navigation/page_test.py`
   - `uv run pytest lib/tests/streamlit/runtime/caching/cache_data_api_test.py lib/tests/streamlit/runtime/caching/cache_resource_api_test.py lib/tests/streamlit/runtime/connection_factory_test.py lib/tests/streamlit/runtime/memory_media_file_storage_test.py lib/tests/streamlit/runtime/state/session_state_test.py`
   - `uv run pytest lib/tests/streamlit/web/cli_test.py`

3. **E2E policy**
   - No browser run for ignore-comment-only edits.
   - If executable E2E imports/calls are changed, use `make run-e2e-test st_dialog_test.py`, `make run-e2e-test st_pyplot_test.py`, or the matching test filename; do not invoke `uv run pytest` directly on `e2e_playwright/`.

4. **Acceptance checks**
   - A temporary probe containing `import streamlit as st; st.this_attribute_does_not_exist()` must now produce `unresolved-attribute` under the committed config (do not commit the probe).
   - A normal repository `uv run ty check` must no longer depend on `streamlit.**` being `Any` and must complete without the 54 baseline errors.
   - `agent-wiki/references/2026-08-03-tech-debt-tasks.md` must show TD-001 as implemented in both index and detail sections, with a real PR link when available.
