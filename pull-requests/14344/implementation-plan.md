# Chat input submit_mode implementation plan

## Requirements
- Update st.chat_input submit_mode to Literal["submit", "disable", "stop"] with default "submit".
- Map submit => current behavior, disable => disable the triggering chat input during its run, stop => show an enabled stop button while disabling the other sub-controls.
- Keep behavior scoped to the chat_input instance that triggered the run; explicit disabled=True takes precedence.
- Preserve fragmentId propagation so fragment chat inputs request fragment reruns.
- Update Python/frontend unit tests, typing tests, and e2e fixture/tests to use "disable".

## Current patterns
- Backend chat_input builds ChatInput proto and validates user parameters in lib/streamlit/elements/widgets/chat.py.
- Frontend ChatInput tracks local submission state and consumes ScriptRunContext for script run state and stopScript.
- WidgetStateManager.setChatInputValue sends a trigger-like value and already accepts fragmentId.

## Files to update
- proto/streamlit/proto/ChatInput.proto and generated protobuf outputs.
- lib/streamlit/elements/widgets/chat.py and Python tests/typing tests.
- frontend/lib/src/components/widgets/ChatInput/ChatInput.tsx and tests.
- e2e_playwright/st_chat_input.py and e2e_playwright/st_chat_input_test.py.

## Implementation steps
1. Rename submit_mode accepted values and docs from None/disabled to submit/disable.
2. Rename proto enum values to SUBMIT_MODE_SUBMIT and SUBMIT_MODE_DISABLE, preserving numeric values.
3. Update frontend references/tests to the generated enum names.
4. Ensure all non-text sub-controls use the effective disabled state during submit_mode disable/stop.
5. Regenerate protobuf outputs and run focused tests.

## Test strategy
- Python chat_input submit_mode unit tests and typing tests.
- Frontend ChatInput unit tests.
- E2E chat_input submit mode test via make run-e2e-test if feasible.
