# P0.4 implementation plan: Explain Session State mutation failures

## Queue metadata

| Field | Value |
|---|---|
| Rank | 3 |
| Score | 82 |
| Status at claim | Not started → In progress |
| Gate | None |
| Expected effect | Faster correction after the first failure |
| Est. LOC | 200–350 |

## Current behavior (verified on `origin/develop`)

`StreamlitWidgetAlreadyInstantiatedError` (1.63 seven-day mean **0.12764%**) is raised from `SessionState.__setitem__` when a keyed widget or form has already been instantiated this run:

```
`st.session_state.{key}` cannot be modified after the widget with key `{key}` is instantiated.
```

Problems:

1. Attribute access is invalid for non-identifier keys (`my-key`, `the key`).
2. The message forbids the write but does not say how to correct it (assign before the widget, or from a callback).

`StreamlitValueAssignmentNotAllowedError` is raised from `check_session_state_rules(..., writes_allowed=False)` when script code assigns a *new* value to a read-only event widget key (buttons, download/form-submit buttons, file/camera/audio inputs, chart selections, data editor, forms):

```
Values for the widget with `key` '{key}' cannot be set using `st.session_state`.
```

This is a different invariant: the key cannot be assigned at all, including before the widget is created or from a callback. The needed correction is a **separate Session State key**.

Public `st.session_state` docs (`SessionStateProxy` class docstring) are internal proxy notes, not user guidance. The embedded skill (`references/session-state.md`) still names the stale generic `StreamlitAPIException` and shows attribute assignment without a callback/separate-key remedy.

## Root cause

Remediation was never added when these types shipped in [#16637](https://github.com/streamlit/streamlit/pull/16637). Fail-fast is correct; the first-failure message and docs do not teach the two distinct corrections.

## Smallest implementation

Keep both types, constructors, raise sites, and fail-fast behavior. Change messages, public docs, and existing skill guidance only.

1. **Bracket-safe access in both messages** via `st.session_state[{key!r}]` (always copy-pasteable; never `st.session_state.{key}`).
2. **`StreamlitWidgetAlreadyInstantiatedError`**: assign before creating the widget, or from an `on_change` / `on_click` callback (callbacks run before widgets are instantiated).
3. **`StreamlitValueAssignmentNotAllowedError`**: this key stores read-only event state; use a different Session State key.
4. **Public docs**: replace the internal `SessionStateProxy` docstring with user-facing `st.session_state` guidance covering both rules.
5. **Skill**: replace `StreamlitAPIException` with the real types; add assign-before/callback and separate-key examples.

Pass `key=` through `exec_kwargs` for localization. Do **not** put the user key in `parameter` (telemetry would leak keys). Do not add `error_id`.

## Exact files

| File | Change |
|---|---|
| `lib/streamlit/errors.py` | Helper + two message templates |
| `lib/streamlit/runtime/state/session_state_proxy.py` | User-facing `st.session_state` docstring |
| `lib/streamlit/.agents/skills/developing-with-streamlit/references/session-state.md` | Exception names + remedies |
| `lib/tests/streamlit/errors_test.py` | Constructor-level message + compatibility tests |
| `lib/tests/streamlit/runtime/state/session_state_test.py` | Assert new instantiated-widget message |
| `lib/tests/streamlit/elements/element_policies_test.py` | Assert separate-key guidance |
| `lib/tests/streamlit/runtime/metrics_util_test.py` | Telemetry stays type-name only |

## Regression-first sequence

1. Add constructor tests that require bracket access, remedies, `isinstance(..., StreamlitAPIException)`, `exec_kwargs["key"]`, and no `parameter`.
2. Update call-site tests that currently look for `st.session_state.widget_id`.
3. Add `format_uncaught_exception` cases proving labels stay `StreamlitWidgetAlreadyInstantiatedError` / `StreamlitValueAssignmentNotAllowedError`.
4. Implement the messages and docs/skill.
5. Targeted pytest, `uv run streamlit docs st.session_state`, `make check`.

## Exception compatibility

| Requirement | Plan |
|---|---|
| Public imports | Unchanged (`streamlit.errors`) |
| `isinstance(..., StreamlitAPIException)` | Keep subclassing `LocalizableStreamlitException` |
| `isinstance(..., LocalizableStreamlitException)` | Keep |
| `AttributeError` / `KeyError` / `TypeError` protocol | Not involved; mapping misses stay native |
| Constructor signature | Still `__init__(self, key: str)` |

## Telemetry

| Label | Before | After |
|---|---|---|
| `StreamlitWidgetAlreadyInstantiatedError` | type name (`key` not `parameter`) | type name |
| `StreamlitValueAssignmentNotAllowedError` | type name | type name |

Privacy: user keys appear only in the displayed message, never as a telemetry suffix. Do not introduce `parameter=key`. Cardinality stays one label per type.

## What must remain fail-fast

- Assignment after a widget/form is instantiated this run.
- Assignment of a new value onto a read-only event-widget key.
- No silent ignore, coerce, or in-app warning in place of the raise.

## Out of scope

- P0.6 duplicate-key / auto-ID guidance.
- Auto-recovering widget writes after creation (explicit non-priority).
- Product-gated fallbacks.
- Bidi `st.session_state[key].field` wrapper messages (different raise site).
- Renaming `UnserializableSessionStateError` (P4.5 won’t-do).
- E2E (message/docs/skill only).

## LOC estimate and split

~250–320 lines (messages + tests + docstring + skill). Under the 800 split point; no extra queue row.

## Targeted verification

```bash
uv run pytest \
  lib/tests/streamlit/errors_test.py \
  lib/tests/streamlit/runtime/state/session_state_test.py \
  lib/tests/streamlit/elements/element_policies_test.py \
  lib/tests/streamlit/runtime/metrics_util_test.py

uv run streamlit docs st.session_state

make check
```
