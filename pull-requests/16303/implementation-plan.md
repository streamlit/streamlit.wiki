# Implementation Plan: Server-side (callable) validation for `st.text_input`

Status: **Design/plan only.** Client-side regex validation already shipped in commit `58a0e8b369` (PR #15714). This plan adds the server-side callable half of the `validate` parameter described in `specs/2025-12-03-text-input-validation/product-spec.md`.

---

## 1. Summary of requirements (server-side portion)

Extend `st.text_input`'s `validate` parameter type from
`str | tuple[str, str] | None` to
`str | tuple[str, str] | Callable[[str], bool | str] | None`.

When `validate` is a callable:

- It runs on the **backend** when the user submits the value (blur/Enter outside a form; form submit inside a form), using a **deferred execution round-trip that does NOT trigger a full script rerun**.
- Return semantics:
  - `True` → valid, allow submission.
  - `False` → invalid, show the generic/default validation error message.
  - `str` → invalid, show the returned string as the error message.
  - Any other return value, or a raised exception → treat as an **internal validation error**: reject the value, show the normal validation error UI with a **generic** message, and log the exception message + full traceback to the **backend console** (never send the traceback to the frontend).
- **Empty string or `None` value** → validation is skipped and the value is accepted (same bypass as client-side regex). Requiredness is a future `required` param.
- The widget's normal blur/Enter commit is **deferred**: today `st.text_input` immediately pushes the new value and schedules a rerun on blur/Enter; with a server-side validator this commit (and its rerun) is held back until validation succeeds. Inside a form, the deferred commit happens on form submit.
- Flow: user submits → frontend sends a validation request (no full rerun) → backend executes callable → returns result → frontend either shows error (no rerun) OR commits the validated value + triggers the normal rerun (and `on_change`). Inside a form, when all fields are valid, the form submits with a **single** rerun; server-side validation must not trigger an extra per-field rerun.
- While validation is in progress: input shows a loading/spinner indicator; submit is disabled to prevent duplicate requests.
- Slow callable: **10-second timeout**, after which validation fails with a timeout error.
- Concurrent validation: if the user modifies the input while validation is in progress, cancel/ignore the pending validation; a new one triggers on the next submit.
- Metrics collected (see §5).

---

## 2. Existing patterns found (with concrete references)

### 2.1 The generic "backend operation" framework — the right foundation ⭐

There is already a generic request/response RPC framework for **server-side operations that don't require a script rerun**. Its docstring and proto comments *explicitly name "server-side validation"* as an intended use, and it is the recommended foundation for this feature.

**Proto (transport):**
- `proto/streamlit/proto/BackMsg.proto`
  - `BackMsg.backend_operation_request = 19` (`BackendOperationRequest`). Comment (lines 57-59): *"Used for server-side operations like deferred downloads, lazy dataframe loading, server-side validation, autocompletion, etc."*
  - `message BackendOperationRequest` (lines 72-93): `request_id` (uuid), `session_id`, and a `oneof payload` (`deferred_file`, `install_skills`, `dismiss_skills_nudge`, `dataframe_chunk`). **We add a new payload here.**
- `proto/streamlit/proto/ForwardMsg.proto`
  - `ForwardMsg.backend_operation_response = 27` (`BackendOperationResponse`).
  - `message BackendOperationResponse` (lines 116-143): `request_id`, `error_msg`, `error_reason`, and a `oneof payload`. **We add a new response payload here.**

**Backend dispatch:**
- `lib/streamlit/runtime/backend_operation_handler.py`
  - Module docstring (lines 15-19): *"Backend operations are server-side operations that don't require a script rerun, such as lazy dataframe chunk loading, server-side validation, and autocompletion."*
  - `BackendOperationHandler` Protocol (`async def handle(request, session_id) -> BackendOperationResponse`, lines 94-103).
  - `BackendOperationDispatcher` (lines 106-155): `register(payload_type, handler)` + `dispatch()` which routes on `request.WhichOneof("payload")` and wraps handler exceptions into a generic `error_msg` response.
  - Existing handlers: `DeferredFileHandler` (executes deferred download callable via `asyncio.to_thread`, lines 158-192), `InstallSkillsHandler`, `DismissSkillsNudgeHandler`.
- `lib/streamlit/runtime/dataframe_chunk_handler.py` — `DataframeChunkHandler` (lines 59-201): **the closest analog** to what we need. It resolves a session-scoped source by id, runs work in `asyncio.to_thread`, dedups in-flight requests, and returns a typed payload or an `error_msg`. Handler `__init__` takes `get_source_mgr: Callable[[], DataframeSourceManager]`.
- `lib/streamlit/runtime/app_session.py`
  - `_create_backend_operation_dispatcher()` (lines 220-247): registers each handler by payload key (`"deferred_file"`, `"dataframe_chunk"`, `"install_skills"`, `"dismiss_skills_nudge"`). **We register `"widget_validation"` here.**
  - Message routing: `elif msg_type == "backend_operation_request":` (lines 386-392) schedules `_handle_backend_operation_request(...)` as a background task.
  - `_handle_backend_operation_request()` (lines 1097-1124): validates `request.session_id == self.id`, dispatches, wraps the `BackendOperationResponse` in a `ForwardMsg`, and enqueues it.

**Frontend client:**
- `frontend/lib/src/BackendOperationClient.ts` — `BackendOperationClient`:
  - `request(payloadField, payload, timeoutMs)` (lines 144-195): generates a uuid `requestId`, registers a `PendingRequest` with a per-request `setTimeout`, sends via `sendRequest`, and returns a promise. **`payloadField` union (lines 145-151) must gain our new field.**
  - Typed helpers e.g. `requestDeferredFile(fileId, timeoutMs)` (lines 204-213), `requestDataframeChunk(...)`. **We add `requestWidgetValidation(...)`.**
  - `onResponse(response)` (lines 265-291): matches `requestId`, rejects with `BackendOperationError(errorMsg, errorReason)` on `error_msg`, else resolves via `extractResponsePayload` (lines 328-339 — **add our payload here**).
  - `cleanup()` rejects all pending on disconnect. Default timeout 30s; per-type overrides at top of file. **There is no per-request cancellation API** — concurrency is handled by the caller ignoring stale responses (relevant for the "concurrent cancel" requirement, see §4.4).
- `frontend/lib/src/components/core/BackendOperationContext.tsx` — React context exposing `backendOperationClient`.
- `frontend/app/src/App.tsx`
  - Instantiates the client (lines 529-542): `sendRequest` builds a `BackMsg({ backendOperationRequest })` and calls `sendBackMsg`; checks connection first.
  - Routes responses: `backendOperationResponse: (response) => this.backendOperationClient.onResponse(response)` (lines 1091-1092).
  - Passes it down (line 2704) → `StreamlitContextProvider.tsx` provides it via `BackendOperationContext.Provider`.
- Consumer example: `frontend/lib/src/components/widgets/DownloadButton/DownloadButton.tsx` (lines 63, 86-126): reads `backendOperationClient` from context, calls `requestDeferredFile`, shows loading (`isLoading`) + disables the button, shows an error message, all with **no rerun**.

### 2.2 The download_button deferred mechanism (media-file specific)

This is the mechanism the spec references by analogy, but it is **download-specific** and not directly reusable:
- `lib/streamlit/elements/widgets/button.py` → `marshall_file()` (lines 1768-1791): if `data` is callable, calls `runtime.get_instance().media_file_mgr.add_deferred(...)` → sets `proto_download_button.deferred_file_id`.
- `lib/streamlit/runtime/media_file_manager.py`:
  - `_deferred_callables: dict[str, DeferredCallableEntry]` (line 114) — a session-referenced registry keyed by an unguessable `uuid.uuid4().hex`.
  - `add_deferred(data_callable, mimetype, coordinates, file_name)` (lines 287-340): stores the callable, tracks it by session + coordinates, returns the id.
  - `execute_deferred(file_id)` (lines 342-409): looks up the callable, runs it **outside the lock**, converts result to bytes, stores it, returns a media **URL**.
  - Orphan pruning: `_remove_orphaned_deferred_callables()` (lines 158-178) + `clear_session_refs()` (lines 190-215).
- Its handler `DeferredFileHandler` returns a **URL** (`DeferredFileResponsePayload.url`), converts data to bytes, and infers a mimetype — all irrelevant to validation, which just needs `bool | str`.

**Takeaway:** reuse the *pattern* (session-scoped registry keyed by an unguessable id, executed in a worker thread by a backend-operation handler) but build a dedicated, validation-specific registry + handler.

### 2.3 Current client-side validation implementation (to extend, not duplicate)

Commit `58a0e8b369` added (files + line refs are current state):

- `lib/streamlit/elements/widgets/text_widgets.py`
  - `_parse_text_input_validate(validate)` (lines 89-108): returns `(validate_regex, validate_message)`; raises `StreamlitAPIException` for invalid shapes. **This is the function to extend for callables.**
  - `text_input` / `_text_input` signatures type `validate: str | tuple[str, str] | None` (lines 130, 155, 180, 438). **Type widens to include the callable.**
  - Identity: `validate_identity_kwarg = {"validate": validate_regex} if validate_regex else {}` and `key_as_main_identity={"max_chars", "validate"}` in `compute_and_register_element_id(...)` (lines 468-489). The message is intentionally excluded (cosmetic). **We must decide how a callable contributes to identity (see §4.7).**
  - Proto marshalling: `if validate_regex is not None: text_input_proto.validate_regex = ...` / `validate_message` (lines 518-522). Register + enqueue at lines 552-580.
- `proto/streamlit/proto/TextInput.proto`: `optional string validate_regex = 16;` `optional string validate_message = 17;` (lines 46-47). **Next field number is 18.**
- `frontend/lib/src/components/widgets/TextInput/TextInput.tsx`:
  - `commitWidgetValue` (lines 189-192) → `setValueWithSource` → `updateWidgetMgrState` → `widgetMgr.setStringValue(...)` (lines 500-512).
  - `validateBeforeCommit()` (lines 211-227): empty bypass, config-error handling, sets `hasUserError`.
  - `tryCommitOutsideForm()` (lines 229-240): the blur/Enter commit gate (only when `dirty`). **The main hook point for deferring the commit.**
  - `formSubmitValidatorRef` (lines 242-254): the **synchronous** form-submit gate registered via `addFormSubmitValidator`; on pass it commits the staged value with `setStringValue`.
  - `handleBlur` (lines 268-294) + `handleKeyDown` (lines 309-352): in-form vs non-form commit/submit behavior. `handleKeyDown` calls `widgetMgr.submitForm(...)` inside a form.
  - `onChange` = `useOnInputChange({ ..., additionalAction: clearUserValidationError })` (lines 300-307): clears the user error as the user types. **Also where we cancel/ignore a pending server validation.**
  - Effect registering the form-submit validator only when `inForm && hasValidationConfig` (lines 363-374).
  - `displayedError` derivation + error UI (icon/tooltip/`role="alert"`, lines 179-187, 425-466). Loading icon precedent: `DynamicIcon iconValue={isLoading ? "spinner" : icon}` in DownloadButton.
- `frontend/lib/src/components/widgets/TextInput/validation.ts` + `validation.test.ts`: `compileTextInputValidationRegex`, `passesTextInputValidation`, `getInvalidTextInputMessage`, `INVALID_TEXT_INPUT_MESSAGE = "Invalid input."`. **Reuse `INVALID_TEXT_INPUT_MESSAGE` as the generic server-side error.**
- `frontend/lib/src/components/widgets/TextInput/styled-components.tsx`: error styling (`StyledInputRoot` `$hasError`, `StyledErrorEnhancer`, `StyledVisuallyHidden`). A spinner enhancer can reuse `StyledStartEnhancer`/`StyledEndEnhancers` conventions.
- `frontend/lib/src/WidgetStateManager.ts`:
  - `FormSubmitValidator = () => boolean` (line 53); `submitValidators: Map<string, FormSubmitValidator>` per form (line 215).
  - `addFormSubmitValidator` / `removeFormSubmitValidator` (lines 351-366).
  - `submitForm(formId, fragmentId, actualSubmitButton?)` (lines 375-439): runs **all** validators synchronously (no short-circuit), aborts if any returns false, else copies form widget states and calls `sendUpdateWidgetsMessage`. **This is synchronous and is the key obstacle for async server validation in forms (see §4.5).**
  - `setStringValue` (lines 641-650) → `onWidgetValueChanged` (lines 841-852): outside a form + `fromUi` → `scheduleFlush` (batched rerun). This is the rerun that gets deferred.
- `frontend/lib/src/WidgetStateManager.test.ts`: existing tests for the validator registry (abort / pass / all-run).
- Form submit entry point: `frontend/lib/src/components/widgets/Form/FormSubmitButton.tsx` `handleSubmit` (lines 65-71) → `widgetMgr.submitForm(...)`. Enter-to-submit also flows through `submitForm` (in `TextInput.handleKeyDown`, and `useSubmitFormViaEnterKey`).

### 2.4 Widget commit + rerun path (where to defer)

- **Outside a form:** blur/Enter → `tryCommitOutsideForm()` → `commitWidgetValue()` → `setStringValue()` → `onWidgetValueChanged()` → `scheduleFlush()` → `sendUpdateWidgetsMessage()` (a rerun `BackMsg`). To defer, we gate `commitWidgetValue()` behind a successful async server validation.
- **Inside a form:** keystrokes stage into the form's pending widget state (`useOnInputChange` + `setStringValue` while `isValidFormId`), no rerun. On submit, `submitForm` runs sync validators then flushes once. To defer, the async server validators must run and pass before `submitForm` proceeds.

### 2.5 Metrics

- `lib/streamlit/runtime/metrics_util.py`: `gather_metrics("text_input")` already decorates `text_input` (text_widgets.py line 162). `_get_command_telemetry` (lines 415-459) records each argument's `k` (name) and `t` (type via `_get_type_name`). A callable passed to `validate` is automatically recorded as `Argument(k="validate", t="function", ...)`, distinguishing it from `str`/`tuple`. So **the callable-usage metric is captured for free** by the existing decorator; no new metric code is strictly required. (Optionally add an explicit counter if product wants finer telemetry, but the argument-type telemetry already satisfies "metrics collected".)

### 2.6 Testing patterns

- Python deferred-callable tests: `lib/tests/streamlit/elements/download_button_test.py`, `lib/tests/streamlit/runtime/media_file_manager_test.py`, `lib/tests/streamlit/runtime/backend_operation_handler_test.py`.
- Client-side validation tests added by the commit: `lib/tests/streamlit/elements/text_input_test.py` (proto marshalling, invalid-shape exceptions, identity), `lib/tests/streamlit/typing/text_input_types.py`, `frontend/.../TextInput/TextInput.test.tsx` (370 lines), `frontend/.../TextInput/validation.test.ts`, `frontend/lib/src/WidgetStateManager.test.ts`.
- Frontend backend-op mocking: `frontend/lib/src/components/widgets/DownloadButton/DownloadButton.test.tsx` uses `renderWithContexts(<Cmp/>, { backendOperationContext: { backendOperationClient: mock } })` with `requestDeferredFile: vi.fn().mockResolvedValue(...)` / `.mockRejectedValue(...)` / delayed promise for loading state.
- E2E: `e2e_playwright/st_download_button_deferred.py` + `_test.py` (async round-trip, error surface, `expect_download`), and `e2e_playwright/st_text_input.py` (validation apps 19-22) + `st_text_input_test.py` (blocking/recovery/tooltips/form).

---

## 3. Design decision

### Recommendation: **Reuse the generic `BackendOperationRequest`/`BackendOperationResponse` framework** by adding a new `widget_validation` payload type, and build a dedicated session-scoped validator registry + handler modeled on `DataframeSourceManager`/`DataframeChunkHandler`.

**Why this over the download_button media-file mechanism:**

1. The generic backend-operation framework was *explicitly designed for this* — its own docstring and BackMsg proto comment list "server-side validation" as a target use case.
2. It already gives us everything the round-trip needs: `request_id` correlation, per-request timeout, a `PendingRequest` map, connection-close cleanup, and a typed `error_msg`/`error_reason` channel — all on the frontend `BackendOperationClient`.
3. The `media_file_mgr` deferred path is download-shaped: it returns a **URL**, converts the callable result to **bytes**, and infers a **mimetype**. None of that fits a validator returning `bool | str`. Bending it would be a hack.
4. `DataframeChunkHandler` + `DataframeSourceManager` are a proven, recent precedent for exactly this shape (resolve a session-scoped, id-keyed resource; run in `asyncio.to_thread`; return a typed payload or an error) and give us a clean template.

**Proto changes:**

- `BackMsg.proto` → add to the `BackendOperationRequest.payload` oneof:
  ```proto
  WidgetValidationRequestPayload widget_validation = 7;
  ...
  // Payload for server-side widget validation requests.
  message WidgetValidationRequestPayload {
    string validator_id = 1;  // token returned to the frontend at registration
    string value = 2;         // the candidate value to validate
  }
  ```
- `ForwardMsg.proto` → add to the `BackendOperationResponse.payload` oneof:
  ```proto
  WidgetValidationResponsePayload widget_validation = 7;
  ...
  // Response payload for server-side widget validation.
  message WidgetValidationResponsePayload {
    bool is_valid = 1;
    // Non-empty only when is_valid == false. Empty string means "use the
    // frontend's generic default message"; a non-empty string is the
    // developer-provided (or generic) message to display.
    string error_message = 2;
  }
  ```
  (Field number 7 is the next free tag in both oneofs.)
- `TextInput.proto` → add a signal that a server-side validator is configured and carry its id:
  ```proto
  optional string validate_callable_id = 18;
  ```
  Presence of `validate_callable_id` is the frontend's "has server-side validation" flag (mirrors how a non-empty `validate_regex` signals client-side validation). Using an **unguessable per-registration token** (uuid) matches the `deferred_file_id` precedent and avoids exposing/relying on the raw widget id.

**Backend registration + execution + timeout + error/logging:**

- New module `lib/streamlit/runtime/widget_validator_manager.py` — a runtime-scoped, session-keyed registry modeled on `DataframeSourceManager`:
  - `register_validator(validator: Callable[[str], bool | str], coordinates: str) -> str`: generate `validator_id = uuid.uuid4().hex`, store `{validator_id -> entry(callable, session_id, coordinates)}` and `{session_id: {coordinates -> validator_id}}`; return the id. (Called during the script run from `_text_input`.)
  - `run_validation(session_id, validator_id, value) -> ValidationOutcome`: validate that the id belongs to the session; call the callable with `value`; interpret the return:
    - `True` → valid.
    - `False` → invalid, generic message.
    - `str` → invalid, that message.
    - anything else → internal error (generic message); log a warning "validator returned unexpected type".
    - raises → internal error (generic message); `_LOGGER.exception(...)` logs message + full traceback to the backend console.
  - Lifecycle: `clear_session_refs(session_id, fragment_ids=...)` on rerun, `remove_orphaned_validators()` after a run, `clear_all_for_session(session_id)` on shutdown — copy `DataframeSourceManager` semantics (drop coordinate refs on full rerun / matching-fragment refs on fragment rerun, then prune unreferenced ids).
  - A `ValidatorError`-style exception class (message safe for the frontend) may be used for expected "unknown/expired/wrong-session" cases → mapped to `is_valid=false` + generic message.
  - Thread-safety via a `threading.Lock`; execute the callable **outside** the lock (like `execute_deferred`/`load_chunk`).
- Wire a runtime-scoped instance analogous to `runtime.get_instance().dataframe_source_mgr` (add `widget_validator_mgr` to `Runtime`), and call `clear_session_refs`/`remove_orphaned_validators` from the same script-lifecycle hooks that already prune `media_file_mgr` / `dataframe_source_mgr` (search those call sites and mirror them).
- New handler `lib/streamlit/runtime/widget_validation_handler.py` — `WidgetValidationHandler(BackendOperationHandler)`:
  - `__init__(self, get_validator_mgr: Callable[[], WidgetValidatorManager])`.
  - `handle(request, session_id)`: read `request.widget_validation` (`validator_id`, `value`); run via `asyncio.wait_for(asyncio.to_thread(mgr.run_validation, session_id, validator_id, value), timeout=10.0)`.
    - `TimeoutError` → `BackendOperationResponse(request_id, widget_validation=WidgetValidationResponsePayload(is_valid=False, error_message="Validation timed out."))` (or generic message; timeout wording TBD). Note: `asyncio.wait_for` cancels the awaitable, but `to_thread` cannot truly kill the OS thread — the callable keeps running in the background; document this limitation (matches Python's general inability to preempt threads).
    - Internal error / unexpected type → `is_valid=False`, generic message (traceback already logged inside the manager).
    - Otherwise → the outcome's `is_valid` + `error_message`.
  - The dispatcher already wraps unexpected exceptions into a generic `error_msg` response, so unknown-id/other failures degrade safely.
- Register in `app_session.py::_create_backend_operation_dispatcher`:
  ```python
  dispatcher.register(
      "widget_validation",
      WidgetValidationHandler(lambda: runtime.get_instance().widget_validator_mgr),
  )
  ```
- **Execution context caveat:** like `download_button` deferred callables, the validator runs on a worker thread with **no `ScriptRunContext`**. `st.*` calls inside it are effectively no-ops/ignored and `st.session_state` is not reliably available. Document this in the docstring (and treat it as an open question, §6).

**Backend API (`text_widgets.py`):**

- Widen `validate` type in the two `@overload`s, the public `text_input`, and `_text_input` to `str | tuple[str, str] | Callable[[str], bool | str] | None`.
- Extend `_parse_text_input_validate` to a three-way return, e.g. `-> tuple[str | None, str | None, Callable[[str], bool | str] | None]`, returning `(None, None, validate)` when `callable(validate)`. Keep the existing regex/tuple/`None` branches; keep raising `StreamlitAPIException` for other shapes.
- In `_text_input`, when a callable is present and `runtime.exists()`, register it:
  ```python
  if validate_callable is not None and runtime.exists():
      validator_id = runtime.get_instance().widget_validator_mgr.register_validator(
          validate_callable, self.dg._get_delta_path_str()
      )
      text_input_proto.validate_callable_id = validator_id
  ```
  (Guard on `runtime.exists()` exactly like `marshall_file`; in raw mode we simply don't register.)

### Frontend request/deferral/loading/cancel handling

- `BackendOperationClient.ts`: add `"widgetValidation"` to the `payloadField` union and an `IWidgetValidationRequestPayload`/`IWidgetValidationResponsePayload` typed helper `requestWidgetValidation({ validatorId, value }, timeoutMs = 10_000)`; add `if (response.widgetValidation) return response.widgetValidation` to `extractResponsePayload`. Add a `WIDGET_VALIDATION_REQUEST_TIMEOUT_MS = 10_000` constant. (Backend also enforces 10s; the client timeout should be slightly larger, e.g. 12-15s, so the server's own timeout/message wins the race rather than the client's generic "Request timed out".)
- `TextInput.tsx`:
  - Derive `hasServerValidation = Boolean(element.validateCallableId)` and read `backendOperationClient` from `BackendOperationContext`.
  - Add state: `isValidating: boolean` (spinner + disable submit) and a "latest request" guard token (a ref incremented on each submit, or an `AbortController`-style `ignore` flag) so a stale response is discarded (concurrent-cancel requirement).
  - Introduce an async `runServerValidation(value): Promise<{ valid: boolean; message?: string }>` that calls `requestWidgetValidation({ validatorId: element.validateCallableId, value })`. On the resolved `WidgetValidationResponsePayload`: `valid = is_valid`; `message = error_message || INVALID_TEXT_INPUT_MESSAGE` when invalid. On reject (timeout/connection): treat as invalid with a generic/timeout message.
  - **Non-form commit deferral:** replace the synchronous `tryCommitOutsideForm()` body for the server-validation case with: if not `dirty` → return; run client regex first (existing `validateBeforeCommit`); if empty/None → commit (bypass); else set `isValidating`, send request, and on success call `commitWidgetValue()` (which triggers the normal rerun + `on_change`), on failure set `hasUserError`/message and do not commit. Blur and Enter (`handleBlur`, `handleKeyDown`) call into this path. Because the commit still goes through `setStringValue` → `scheduleFlush`, the rerun happens exactly once, only after validation passes.
  - **Clear on type / cancel:** extend `clearUserValidationError`/`onChange` to also invalidate the in-flight request token and clear `isValidating` so a pending response is ignored when the user edits.
  - **Loading UI:** show a spinner enhancer while `isValidating` (reuse the `DynamicIcon iconValue="spinner"` convention) and disable submit/commit re-entry.
  - Combine client + server: client regex runs first (instant); only if it passes do we make the server round-trip.

### Forms (the hardest part): async submit gate

`WidgetStateManager.submitForm` is **synchronous** and the current `FormSubmitValidator = () => boolean`. Server-side validation is async, so we need an async gate. Proposed approach (minimal, backward compatible):

1. Add a parallel **async** validator registry: `asyncSubmitValidators: Map<string, () => Promise<boolean>>` with `addAsyncFormSubmitValidator` / `removeAsyncFormSubmitValidator`. TextInput registers the async server-side gate here (in addition to, or instead of, the sync regex gate) when `inForm && hasServerValidation`.
2. Make form submission async-aware without breaking the sync path:
   - Keep `submitForm(...)` synchronous for the common (no async validators) case.
   - Add `async trySubmitForm(formId, fragmentId, actualSubmitButton?): Promise<boolean>` that: (a) runs all **sync** validators first (client regex) — if any fail, abort and return false (fields show errors, no network); (b) if there are async validators, run them all in parallel (`Promise.all`, no short-circuit so every invalid field surfaces), setting a per-form "validating" state; (c) if all pass, call the existing synchronous `submitForm` body to flush once (single rerun); else abort.
   - `FormSubmitButton.handleSubmit` and the Enter-to-submit paths call `trySubmitForm` (awaiting) when the form has async validators, else the existing sync `submitForm`.
3. Each field's async validator resolves by making its own `requestWidgetValidation` round-trip; the field shows its own spinner/error. The submit button shows a disabled/loading state while `trySubmitForm` is pending (prevents duplicate submits). No per-field rerun occurs — only the final `submitForm` flush triggers the single rerun.

This is the primary area of new complexity and risk; it touches `WidgetStateManager`, `FormSubmitButton`, and the Enter-to-submit hook. Keep the sync path untouched for widgets without async validators to avoid regressions.

---

## 4. Files to create or modify

### Proto
- `proto/streamlit/proto/BackMsg.proto` — add `WidgetValidationRequestPayload` + `widget_validation = 7` to the request oneof.
- `proto/streamlit/proto/ForwardMsg.proto` — add `WidgetValidationResponsePayload` + `widget_validation = 7` to the response oneof.
- `proto/streamlit/proto/TextInput.proto` — add `optional string validate_callable_id = 18;`.
- Run `make protobuf` to regenerate Python (`lib/streamlit/proto/*_pb2.py`) and TS (`frontend/protobuf`).

### Backend (Python)
- `lib/streamlit/runtime/widget_validator_manager.py` — **new**: session-scoped validator registry (`register_validator`, `run_validation`, lifecycle/prune methods, `ValidatorError`, `ValidationOutcome`).
- `lib/streamlit/runtime/widget_validation_handler.py` — **new**: `WidgetValidationHandler` (executes via `asyncio.wait_for(asyncio.to_thread(...), timeout=10)`, maps outcomes/timeouts/errors to `WidgetValidationResponsePayload`).
- `lib/streamlit/runtime/runtime.py` (and/or `Runtime` init) — instantiate and expose `widget_validator_mgr` (mirror `dataframe_source_mgr`/`media_file_mgr`), and prune it in the same script-lifecycle cleanup hooks.
- `lib/streamlit/runtime/app_session.py` — register `"widget_validation"` handler in `_create_backend_operation_dispatcher`.
- `lib/streamlit/elements/widgets/text_widgets.py` — widen `validate` type (overloads + impl), extend `_parse_text_input_validate` to return the callable, register the callable and set `validate_callable_id`, update docstring (document server-side behavior, no-`ScriptRunContext` caveat, security note), and decide identity contribution (§4.7 → recommend not hashing the callable object; keep identity stable).

### Frontend (TypeScript)
- `frontend/lib/src/BackendOperationClient.ts` — add `widgetValidation` to the payload union, `requestWidgetValidation(...)` helper, timeout constant, and `extractResponsePayload` case.
- `frontend/lib/src/components/widgets/TextInput/TextInput.tsx` — server-validation deferral, loading state, concurrent-cancel guard, error display, non-form + in-form wiring.
- `frontend/lib/src/components/widgets/TextInput/validation.ts` — (optional) helper to normalize a `WidgetValidationResponsePayload` into a display message using `INVALID_TEXT_INPUT_MESSAGE`.
- `frontend/lib/src/components/widgets/TextInput/styled-components.tsx` — (optional) spinner enhancer styling if not reusing DownloadButton's spinner.
- `frontend/lib/src/WidgetStateManager.ts` — async form-submit validator registry (`addAsyncFormSubmitValidator`/`removeAsyncFormSubmitValidator`) + `async trySubmitForm(...)`; keep sync `submitForm` intact.
- `frontend/lib/src/components/widgets/Form/FormSubmitButton.tsx` — await async validation gate before submit; disable/loading during validation.
- `frontend/lib/src/hooks/useSubmitFormViaEnterKey.ts` — route through the async gate when present.
- (No change needed to `App.tsx`/`StreamlitContextProvider.tsx`/`BackendOperationContext.tsx` — the client + context already flow to widgets.)

### Tests
- `lib/tests/streamlit/elements/text_input_test.py` — callable accepted; `validate_callable_id` set on proto when callable given; invalid shapes still raise; identity behavior with callable.
- `lib/tests/streamlit/typing/text_input_types.py` — add `assert_type` cases for `validate=<callable>`.
- `lib/tests/streamlit/runtime/widget_validator_manager_test.py` — **new**: register/run/prune; True/False/str/other-type/raises; session mismatch; unknown id.
- `lib/tests/streamlit/runtime/widget_validation_handler_test.py` — **new**: handler maps outcomes; timeout path; generic error on exception (assert traceback logged, not leaked).
- `frontend/lib/src/components/widgets/TextInput/TextInput.test.tsx` — valid/invalid/str-message/exception-generic/timeout/concurrent-cancel/empty-bypass/loading-disable, plus in-form submit gating (mock `backendOperationClient` via `renderWithContexts`).
- `frontend/lib/src/BackendOperationClient.test.ts` — `requestWidgetValidation` request/response/timeout.
- `frontend/lib/src/WidgetStateManager.test.ts` — async validator registry + `trySubmitForm` (abort on any async failure, single flush on all-pass, all validators run).
- `e2e_playwright/st_text_input.py` + `st_text_input_test.py` — add server-validated inputs (valid, str-message-invalid, exception→generic, in a form) and assert: value committed only on success, single rerun, error state on failure, no rerun on failure, spinner during validation, empty bypass. (Add to existing files; update any hard-coded element counts.)

---

## 5. Implementation steps (in order)

1. **Proto**: add the three proto changes; run `make protobuf`. Verify generated Python/TS symbols exist.
2. **Backend registry**: implement `WidgetValidatorManager` + unit tests; wire it into `Runtime` and the script-lifecycle prune hooks.
3. **Backend handler**: implement `WidgetValidationHandler` (timeout/error/outcome mapping) + unit tests; register it in `app_session._create_backend_operation_dispatcher`.
4. **Backend API**: widen `validate` typing, extend `_parse_text_input_validate`, register the callable + set `validate_callable_id`, update docstring; add/extend Python + typing tests.
5. **Frontend client**: extend `BackendOperationClient` (union, helper, timeout, extract) + tests.
6. **Frontend non-form flow**: add server-side deferral, loading, and concurrent-cancel to `TextInput.tsx`; component tests for the non-form cases.
7. **Frontend form flow**: add async validator registry + `trySubmitForm` to `WidgetStateManager`; wire `FormSubmitButton` + Enter-to-submit; tests for gating and single-rerun.
8. **E2E**: extend `st_text_input.py`/`st_text_input_test.py`; run `make frontend-fast` before e2e.
9. **Checks**: `make check` (format/lint/types/unit) for touched files; then targeted e2e.

---

## 6. Key decisions, trade-offs, open questions

- **Reuse generic backend-operation framework vs. media-file deferred path** → reuse the generic framework (decided, §3). Trade-off: a small amount of new plumbing (manager + handler + payloads) vs. a much cleaner fit than the download-shaped media path.
- **Validator id: fresh uuid token (recommended) vs. reusing `element.id`.** A uuid matches the `deferred_file_id` precedent and is unguessable; `element.id` avoids a new proto field but is more guessable and couples transport to widget identity. Recommend the uuid token in `validate_callable_id`.
- **Element identity (`compute_and_register_element_id`)**: the callable object is generally unhashable-by-value (a new lambda each rerun would thrash identity if hashed). Recommend **not** contributing the callable to identity (keep the widget stable across reruns), and document that changing to/from a server validator does not by itself reset the widget. Confirm this is acceptable (client-side regex *does* affect identity because a stored value can become invalid; a server validator can't be evaluated at render time, so there's less benefit to resetting).
- **No `ScriptRunContext` inside the validator** (runs on a worker thread, like deferred downloads): `st.session_state` and `st.*` are unavailable/ignored. Open question: is that acceptable for the MVP, or do we need to surface a warning if a validator touches `st`? (Matches `download_button` behavior; recommend documenting and shipping.)
- **10s timeout cannot truly kill the thread**: `asyncio.wait_for` + `to_thread` cancels the awaitable but the Python callable keeps running to completion in the background. The user gets a timeout error; the orphaned computation finishes and is discarded. Document this.
- **Concurrent cancel** is client-side only (`BackendOperationClient` has no per-request cancel). The widget ignores stale responses via a request token; the backend may still finish an obsolete validation. Acceptable and consistent with existing patterns.
- **Async form submit** is the largest change and the main regression risk. Mitigation: keep the synchronous `submitForm` path unchanged for forms without async validators; only route through `trySubmitForm` when an async validator is registered.
- **Generic message wording**: reuse `INVALID_TEXT_INPUT_MESSAGE = "Invalid input."` for `False`/exception/unexpected-type; timeout message wording TBD (e.g. "Validation timed out. Please try again."). Confirm copy with product.
- **`text_area` parity**: the spec lists `st.text_area` as a follow-up; scope this PR to `text_input` and design the manager/handler/proto payloads to be widget-agnostic so `text_area` can reuse them later.
- **Metrics**: covered for free by `gather_metrics` argument-type telemetry (`validate` → `t="function"`); no new metric code required unless product wants an explicit counter.

---

## 7. End-to-end flow (target)

Non-form:
```
user blur/Enter (dirty, non-empty)
  → client regex passes
  → TextInput.isValidating=true, submit disabled
  → BackendOperationClient.requestWidgetValidation({validatorId, value})
  → BackMsg.backend_operation_request (widget_validation)     [NO rerun]
  → AppSession._handle_backend_operation_request → dispatcher → WidgetValidationHandler
  → asyncio.wait_for(asyncio.to_thread(mgr.run_validation), 10s)
  → BackendOperationResponse.widget_validation {is_valid, error_message}
  → onResponse resolves promise
  → valid:  commitWidgetValue() → setStringValue → scheduleFlush → single rerun (+on_change)
    invalid: setHasUserError + message, no commit, no rerun
  (if user typed meanwhile: response ignored via request token)
```

In-form: keystrokes stage into form pending state (no rerun) → submit → sync (regex) gate → async server gate (`Promise.all`, spinner on submit) → if all valid, `submitForm` flush = single rerun; else abort with per-field errors, no rerun.
