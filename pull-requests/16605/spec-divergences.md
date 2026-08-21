# Spec divergences: `on_change="ignore"` for `st.text_input`

Source spec: `specs/2026-04-14-on-change-modes/product-spec.md`.

This change implements the spec for **`st.text_input` only**. Other listed widgets remain out of scope (slider already shipped in PR #14828).

## Intentional / expected

1. **Commit timing vs "immediately".** The spec says frontend UI and (when bound) the URL update immediately on interaction. For text input, "interaction" is an **Enter / blur / search-clear commit**, not each keystroke outside a form. That matches existing text-input commit semantics (`#7101`) and the slider pattern of not changing when a widget commits. URL sync still is not gated on rerun.

2. **Widget coverage.** Spec lists all stateful widgets. This PR only adds `st.text_input`. `st.text_area` shares `text_widgets.py` and is left unchanged.

3. **Docs.** Public docstring on `st.text_input` is updated. Website docs are out of scope (same as slider).

No other divergences from the product spec for this widget.
