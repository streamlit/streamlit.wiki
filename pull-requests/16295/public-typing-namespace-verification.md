# Spec verification: public `streamlit.typing` namespace

Spec: `specs/2026-07-21-public-typing/product-spec.md`

## Acceptance criteria

| Criterion | Status | Evidence |
|---|---|---|
| Replace internal `UploadedFile` import with `from streamlit.typing import UploadedFile`, no behavior change | ✅ | Object identity preserved; `typing_test.py` + runtime verification |
| All 7 exports via both `streamlit.typing` and `st.typing`, listed in `__all__` | ✅ | `test_import_surfaces_resolve_to_same_module`, `test_all_matches_expected_exports`, runtime script |
| Public exports are the same runtime objects as current definitions | ✅ | `test_exports_preserve_object_identity`, runtime script |
| Type-checking examples pass with repo's supported checkers | ✅ | `uv run mypy` (950 files OK) + `uv run ty check` (All checks passed) + 9 switched typing tests + `typing_namespace_types.py` |
| Loading `streamlit.typing` imports no new third-party packages | ✅ | `test_import_pulls_in_no_new_third_party_modules` (subprocess diff) |
| Docs describe nested selection payloads via outer `*State` types; inner schemas not public | ✅ (code) | Inner selection schemas excluded from `__all__` (`test_excluded_selection_schemas_are_not_exported`); external docs page tracked as follow-up |
| No existing import path or runtime API changes | ✅ | Purely additive; only dev-tooling `ty` config changed (see divergence #1) |

## Divergences / notes for reviewers

1. **ty type-checker config change (`pyproject.toml`).** Necessary and unavoidable.
   ty (0.0.63) resolved a first-party `lib/streamlit/typing.py` as the top-level
   stdlib `typing` under the previous `root = ["./lib/streamlit"]`, which corrupted
   stdlib type resolution project-wide and panicked the checker (astral-sh/ty#2443).
   Fix: point `root` at the real package parent `./lib` (so the file resolves as
   `streamlit.typing`), and preserve the previously-loose cross-module behavior via
   `replace-imports-with-any = ["streamlit.**"]`. Also disabled `redundant-cast`
   because casts to now-`Any` streamlit types are reported as redundant. This is a
   dev-tooling change only — no runtime/import API change. Verified: `ty check` and
   `mypy` both pass; baseline (old config) and new config both report 0 diagnostics.

2. **Re-export style.** Used direct `from … import …` + explicit `__all__` (house
   style, matches `column_config.py`). The spec's `X = _X` form was explicitly noted
   as illustrative only ("The actual implementation should use explicit imports and
   an explicit `__all__`"). No real divergence.

3. **Documentation (out of repo scope).** The `streamlit.typing` API-reference page
   and command return-value cross-links live in the external docs.streamlit.io repo
   and are not gated by this repo's tests. Tracked as a follow-up docs task.

## QA approach

This feature is a pure Python import/typing API with **no frontend/UI surface**, so
Playwright-based QA (debug server) is not applicable. Verification was done via:
- Unit tests (`typing_test.py`): import surfaces, `__all__` exactness, identity,
  isinstance, no-new-deps.
- Typing tests (mypy `assert_type`): public path for all 7 exports + attribute/item
  access on state classes and nested selection payloads.
- Runtime script (`work-tmp/verify_typing_namespace.py`): all spec import examples,
  identity, isinstance, and dict/attribute access.
- Regression: `streamlit_test.py` public-API surface unaffected (module attributes
  excluded, same as `st.column_config`). Pre-existing unrelated local failure:
  `test_matplotlib_uses_agg` fails identically on clean baseline (macOS `macosx`
  backend), not caused by this change.
