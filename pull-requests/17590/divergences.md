# `st.text_area(required=...)`: divergences from spec and plan

Plan: [`implementation-plan.md`](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17590/implementation-plan.md).
Spec: `specs/2026-08-18-required-widgets/product-spec.md`.

## Spec

There are no divergences from the spec. Every wave-1 typed-widget rule applies:

- Empty or whitespace-only values are blocked.
- Outside a form, an empty commit is blocked with no rerun and no URL write. `dirty` is kept, so the field does not snap back.
- Inside a form, the submit validator gates the submit and every failing field shows its error.
- The error shows only while the field is required and empty.
- The `(required)` marker shows only when the label is visible.
- `aria-required`, `aria-invalid`, `aria-describedby`, and a `role="alert"` region are set.
- `required` is hashed into the ID for unkeyed widgets but is not on `key_as_main_identity`.
- `disabled=True` combined with `required=True` does not raise.

## Plan

1. **Repainting after a blocked commit when session_state changes (TextArea.tsx).**
   - The plan's render-time branch (`element.setValue && dirty && hasRequiredError`) only cleared `dirty` and the error. `useUpdateUiValue` was then supposed to repaint the field.
   - That leaves one problem. `useBasicWidgetState` applies `setValue` in an effect, so on that commit `value` still holds the previous accepted value. `useUpdateUiValue` would first copy that stale value into the field. With a *different* incoming value, the field would show "" → old value → new value. The old value appears for about one frame. TimeInput (#17420) explicitly avoids this.
   - The branch now also calls `setUiValue(incoming)` and `setValueWithSource({ value: incoming, fromUser: false })` during render, so the field switches straight to the incoming value.
   - Side effect: the effect then writes the same programmatic value to WidgetStateManager a second time. Writes with `fromUser: false` trigger no rerun and no URL write.
   - Scope: only the blocked state (`dirty && hasRequiredError`). A non-required text area keeps today's rule that a dirty edit beats a script write.
2. **The form validator also checks `element.required`.** The plan's validator only checked emptiness. It is still registered only when `inForm && element.required`. The extra check is defensive and costs nothing.
3. **Naming.** `commitOrStage` became `commitOrStageValue`.
4. **Test changes. Coverage is the same or larger.**
   - Vitest:
     - The Ctrl and Meta variants of "blocks empty commit" are parametrized in the new `describe("TextArea required")` block, not added to the existing "on mac" block.
     - The `hidden` and `collapsed` label cases are parametrized together.
     - Two parametrized cases cover both the same-value and different-value session_state writes.
     - "Failed required submit does not clear values" uses two required fields: one filled and one empty. The filled field must keep `"abc"` after a blocked submit with `clear_on_submit`.
     - "Successful clear_on_submit" also checks that the cleared field blocks the next submit.
     - The query-param case also checks `window.location.search`: `my_text=hello2` must still be there after the blocked commit.
   - E2E:
     - The message field uses a multi-line value.
     - The scenario ends with a new step: typing clears the error and blur commits the new value (`Runs: 5`).
5. **No AppTest or agent snapshot source changes, as the plan said.** The proto passthrough exposes `.required`, and only a test was added.

## Verified (plan open question 2)

A throwaway vitest, since deleted, confirmed the `st.text_input` gap:

- Outside a form, after a blocked empty commit, a session_state write leaves the field empty. This holds whether the write repeats the last accepted value or sets a different one.
- The field still has `dirty`, so `useUpdateUiValue` skips the repaint.

This PR does not fix TextInput. It is a candidate follow-up, and the fix would mirror the TextArea branch above.
