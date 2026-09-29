# P0.6 implementation plan

## Queue row

| Field | Value |
|---|---|
| Rank | 6 |
| Score | 72 |
| Status at claim | `Not started` → claimed `In progress` |
| Gate | None |
| Expected effect | Faster correction after the first failure |
| Est. LOC | 150–300 |

**Acceptance:** Make `StreamlitDuplicateElementKey` say that regular user keys are app-wide during a run—not scoped by element type or container. Correct standard key docstrings, add stable loop/data-ID guidance to the skill, and explain identical Plotly charts across tabs/columns. Keep form/fragment namespace wording specific; do not capture two stacks per element.

## Current behavior (verified on `origin/develop`)

- `StreamlitDuplicateElementKey` says there are multiple elements with the same key and to make `key` unique, but it does not say the namespace is app-wide or that type/container do not isolate keys.
- Widget `key` docstrings say "No two widgets may have the same key," which is too narrow (keyed containers/charts also share the registry; keys are not namespaced by type or layout).
- `st.form` keys live in `form_ids_this_run`; `@st.fragment` keys live in a fragment-definition registry. Those are separate from `widget_user_keys_this_run`. Form/fragment docstrings already describe their own uniqueness rules.
- Unkeyed `st.plotly_chart` auto-IDs hash type + parameters, not tab/column context, so identical figures collide across layout. That remains fail-fast (`StreamlitDuplicateElementId`); this PR only explains it.
- Bundled skill has no general uniqueness, loop/data-ID, or Plotly-across-layout guidance.
- Open PRs: none for exact ID `P0.6`. Behavior is not already present.

## Smallest implementation

1. Rewrite the `StreamlitDuplicateElementKey` constructor message to name app-wide uniqueness and the type/container non-scope, plus a short unique-key fix. Keep `DuplicateWidgetID` / `AttributeError` unrelated. Do not convert to `LocalizableStreamlitException` (that would risk putting the user key in telemetry).
2. Replace the standard "No two widgets may have the same key" sentence in public `key` docstrings. Leave `st.form(key=)` and `@st.fragment(key=)` wording specific to those namespaces.
3. Add one Plotly `key` sentence: identical charts collide across tabs/columns without a unique `key`.
4. Extend `developing-with-streamlit` `references/best-practices.md` (existing Widgets and state section): app-wide keys, stable loop/data IDs, identical Plotly across tabs/columns, and that form/fragment keys stay in their own namespaces. Optionally one concise line in `SKILL.md` quick reference. No new reference page or routing row.
5. Constructor-level message test plus one cross-type and one cross-container fail-fast test. Update the form duplicate-key exact-message assertion.

## Files and tests

- `lib/streamlit/errors.py`
- Standard widget/layout `key` docstrings under `lib/streamlit/elements/`
- `lib/streamlit/elements/plotly_chart.py`
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/best-practices.md`
- `lib/streamlit/.agents/skills/developing-with-streamlit/SKILL.md` (one-line quick-ref, if it stays concise)
- `lib/tests/streamlit/errors_test.py`
- `lib/tests/streamlit/form_test.py`
- `lib/tests/streamlit/delta_generator_test.py`

## Regression-first sequence

1. Add failing constructor and cross-type/container tests.
2. Update the exception message until they pass.
3. Update docstrings and skill.
4. Targeted pytest, `streamlit docs st.button` / `st.plotly_chart`, then `make check`.

## Exception compatibility

- Keep raising `StreamlitDuplicateElementKey` / `DuplicateWidgetID`. Callers catching those names, `StreamlitAPIException`, or `Exception` must still match.
- Do not change fail-fast registration, `hasattr`, mapping behavior, or stack capture. Do not capture two stacks per element.
- Telemetry labels: still the exception type name (`StreamlitDuplicateElementKey`). No `error_id`, no `parameter` suffix, no user key in telemetry. Message may include the colliding key for display only.

## What must remain fail-fast

Duplicate regular user keys, duplicate form IDs, duplicate fragment definition keys, and duplicate auto-generated element IDs. No silent reuse, no container namespacing, no hashing of labels.

## What this PR must not include

- P3.7 smarter container-aware auto-IDs, parent keys, column index in IDs, or registry unification.
- Adding `key` to `st.audio` / more containers.
- Changing form/fragment registries so they share widget keys.
- Extra traceback/stack capture.
- Telemetry changes or product-gated fallbacks.

## LOC

~180–250 production+docs+tests. Split not needed (<800).

## Verification

```bash
uv run pytest lib/tests/streamlit/errors_test.py lib/tests/streamlit/form_test.py lib/tests/streamlit/delta_generator_test.py
uv run streamlit docs st.button
uv run streamlit docs st.plotly_chart
make check
```

No E2E: message/docs/skill only; fail-fast behavior is unchanged.
