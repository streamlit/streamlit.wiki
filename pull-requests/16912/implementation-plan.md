# Exception optimization P0.1 implementation plan

- **Queue rank / score:** 1 / 88
- **ID:** P0.1
- **Status at plan time:** In progress
- **Gate:** None
- **Expected effect:** Faster correction after the first failure (actionable
  `st.*` AttributeError messages). Does not claim a direct reduction in first
  occurrence rate.

## Current behavior and root cause

On `origin/develop`, missing top-level names use Python's default module
AttributeError:

```text
module 'streamlit' has no attribute 'experimental_rerun'
```

There is no module `__getattr__`. Telemetry already labels these as
`AttributeError:<attribute>` in `format_uncaught_exception` (name/obj or the
standard message regex). `DeltaGenerator.__getattr__` is a different path
(container/sidebar; P0.3) and currently returns a callable that raises
`StreamlitAPIException` on call, so `hasattr` is true.

Verified: `st.__dict__` has no `__getattr__`. No open Streamlit PR mentions
queue ID P0.1.

## Smallest implementation

1. Add `lib/streamlit/command_suggestions.py` with:
   - Exact removed-API mappings (old public name → current public name(s)).
   - Conservative close-matches against a curated public surface (public
     commands plus `column_config`, `components`, `typing`; never leaked
     internal modules).
   - Special case: `input` lists public `*_input` commands rather than one
     alias (`info`, a single widget, etc.).
2. Install a **runtime-only** module `__getattr__` at the end of
   `lib/streamlit/__init__.py`, gated by `if not TYPE_CHECKING`, so type
   checkers still flag unknown attributes (PEP 561).
3. Always raise `AttributeError` with `name=` and `obj=st` so `hasattr` is
   false and telemetry stays `AttributeError:<attribute>`.

Lazy-import the helper inside `__getattr__` so successful `st.*` lookups and
cold import time are unchanged.

## Exact files and tests

- `lib/streamlit/command_suggestions.py` (new)
- `lib/streamlit/__init__.py` (runtime `__getattr__`)
- `lib/tests/streamlit/command_suggestions_test.py` (new)
- `lib/tests/streamlit/typing/module_getattr_types.py` (new; unknown `st.*`
  must remain a type error)
- `lib/tests/streamlit/elements/exception_test.py` only if `st.format` gains a
  suggestion (should not with the length-delta filter)
- `lib/tests/streamlit/runtime/metrics_util_test.py` only if live AttributeError
  shape changes (should not; name/obj preserved)

No public docstring, skill, docs, or E2E changes. P0.3 will reuse
`suggest_streamlit_commands` / removed mappings; this PR does not change
container `__getattr__`.

## Regression-first sequence

1. Add tests for: removed mapping, `input` family, typo suggestion, unknown
   name with no suggestion, `hasattr` is false, `AttributeError` (not
   `StreamlitAPIException`), telemetry suffix, internal modules not suggested.
2. Implement helper + runtime `__getattr__`.
3. Add the typing-test guard that unknown attributes still error.

## Exception compatibility

- Keep builtin `AttributeError` so `except AttributeError` and `hasattr` work.
- Do not return a placeholder callable (that would make `hasattr` true).
- Do not subclass `StreamlitAPIException`.
- Set `AttributeError(name=..., obj=st)` so uncaught-exception telemetry stays
  `AttributeError:<attribute>` even when the message is extended.
- Keep the standard `module 'streamlit' has no attribute '{name}'` prefix for
  the regex fallback in `format_uncaught_exception`.
- Hide `__getattr__` from type checkers (`if not TYPE_CHECKING`).

## Telemetry labels

- **Before:** `AttributeError:<attribute>` for missing top-level `streamlit`
  attrs (already shipped).
- **After:** unchanged. Attribute names are already the suffix; do not add
  paths, page names, user types, or free-text. Do not introduce an
  `error_id` (that would retag these as `StreamlitAPIException:<id>`).

## What must remain fail-fast

Missing names still raise. Removed APIs are not restored (unlike P0.2's
`use_column_width` no-op). No silent defaulting to a guessed command.

## What this PR must not include

- P0.3 container/sidebar access-time behavior and `invalid-streamlit-command`
  ID changes
- Restoring removed commands as wrappers
- Product-gated fallbacks
- Skill/doc expansions not required by the row
- Visible `__getattr__` in the typed public module surface

## Estimated LOC

~300–400 (helper + tests + typing guard). Split point ~800; hard cap 1,000.
No split expected.

## Targeted verification

```bash
uv run pytest lib/tests/streamlit/command_suggestions_test.py \
  lib/tests/streamlit/elements/exception_test.py \
  lib/tests/streamlit/runtime/metrics_util_test.py \
  lib/tests/streamlit/streamlit_test.py
make check
```

No E2E (message-only). No `streamlit docs` (no public docstring change).
