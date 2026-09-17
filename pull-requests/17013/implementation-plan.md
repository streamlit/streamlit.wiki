# Implementation plan: callable autocomplete for `st.text_input`

Do **not** implement from this document until an implementation agent is asked to.
Source of truth: `specs/2026-09-17-text-input-suggestions/product-spec.md` and
`tech-spec.md`. GitHub issue: [#7807](https://github.com/streamlit/streamlit/issues/7807)
(text_input half only; selectbox async options are out of scope). Specs are untracked
local copies of [PR #17007](https://github.com/streamlit/streamlit/pull/17007) — do not
commit them.

This plan is written against current `develop` on branch `feature/text-input-suggestions`.
Re-derive proto field numbers at implementation start (see §3).

---

## 1. Feature requirements (from specs)

Overload the existing `autocomplete` parameter on `st.text_input`:

```python
autocomplete: str | Callable[[str], Sequence[str]] | None = None
```

| Value | Meaning |
| --- | --- |
| `None` | Unchanged: native autofill token from `type` |
| `str` | Unchanged: native `<input autocomplete>` token |
| `Callable[[str], Sequence[str]]` | **New.** Server-side suggestion source. No script rerun. |

Return type of `st.text_input` is unchanged (`str` / `str | None`). Suggestions only
propose values; the widget value is always the field text.

When `autocomplete` is a callable:

- Fetch after a **300ms** pause while focused (independent of `live`). Empty text is a
  valid lookup (defaults/recents); `[]` closes the list.
- No request during IME composition; one request after `compositionend`.
- Dropdown is the selectbox popover/list (virtualized, themed). Empty results close the
  list (no "No results" row). No chevron. No match highlighting. Do not apply selectbox's
  mobile `inputReadOnly` heuristic.
- Opening highlights nothing. **Hover must not arm a row** (`shouldFocusOnHover: false`).
  Only ↑/↓ arms. Pointer selection is a click. Until a row is armed, Enter/Tab behave as
  today.
- Choosing a suggestion **commits once** via the existing commit path (not a synthetic
  Enter): outside a form → rerun + `on_change`; inside a form → fill/stage, no submit;
  `on_change="ignore"` → stage, no rerun. Cancel any pending `live` debounce first.
  Suppress blur-on-pointer-down so the popover click does not commit half-typed text.
- `Esc` closes the list only (must not dismiss `st.dialog`).
- Free text is always allowed.
- Fail closed: raise / timeout / bad return type → empty list, **no** `error_msg` except
  a `source_id` belonging to a **different session**. Log server-side only.
- Callable runs on a worker thread, outside a script run. `st.*` display commands already
  raise `NoSessionContext`. `st.session_state` must raise (new worker marker — not the
  process-global mock). Bind context with `functools.partial` at registration. Caching
  works at default `scope="global"`; `scope="session"` fails closed.
- `type="password"` + callable → `StreamlitIncompatibleParametersError`. Native autofill
  is suppressed with a token browsers do not treat as name/address/email.
- `disabled` → no requests. `max_chars` drops (never shortens) over-long suggestions.

Out of scope: static `Sequence[str]`, `st.text_area`, selectbox/multiselect async options,
rich items, `autocomplete_min_chars`, async callables, configurable debounce.

---

## 2. Relevant existing patterns (reuse these)

### 2.1 Backend-operation channel

Already names "autocompletion" as an intended payload.

| Piece | Path | What to copy |
| --- | --- | --- |
| Request envelope | `proto/streamlit/proto/BackMsg.proto` `BackendOperationRequest` | Add payload field to the `oneof payload` (currently 3–6 used; next is **7**) |
| Response envelope | `proto/streamlit/proto/ForwardMsg.proto` `BackendOperationResponse` | Add payload field. Message-level `error_reason = 7` is taken; payload next is **8** |
| Dispatcher | `lib/streamlit/runtime/backend_operation_handler.py` `BackendOperationDispatcher` | `register(payload_type, handler)` where `payload_type` is the proto `WhichOneof("payload")` name (`"dataframe_chunk"`, so autocomplete is `"autocomplete"`) |
| Session check | `AppSession._handle_backend_operation_request` (`app_session.py` ~1203) | Already rejects `request.session_id != self.id`. **Do not change.** |
| Registration site | `AppSession._create_backend_operation_dispatcher` (~283) | Add `dispatcher.register("autocomplete", AutocompleteHandler(...))` next to `dataframe_chunk` |
| Frontend client | `frontend/lib/src/BackendOperationClient.ts` | Extend `request()` `payloadField` union; add `requestAutocomplete`; extend `extractResponsePayload`. Comment already lists autocompletion. |
| Context | `frontend/lib/src/components/core/BackendOperationContext.tsx` | Read client like `DataFrame.tsx` / `DownloadButton.tsx` |
| Routing | `frontend/app/src/App.tsx` ~1155 | Already `backendOperationResponse → client.onResponse`. **No App.tsx change.** |
| Tests | `frontend/lib/src/BackendOperationClient.test.ts`, `lib/tests/streamlit/runtime/backend_operation_handler_test.py` | Add autocomplete request/response/timeout cases |

### 2.2 Lazy dataframe source lifecycle (mirror, with two deliberate departures)

`lib/streamlit/runtime/dataframe_source_manager.py` + `dataframe_chunk_handler.py`.

Copy:

- `uuid.uuid4().hex` unguessable `source_id`
- `threading.Lock` around maps; capture frozen dataclass under the lock, invoke user code
  **outside** the lock
- `_get_session_id()` / `_get_fragment_id()` helpers
- Lifecycle methods: `clear_session_refs` (fragment-aware), `remove_orphaned_sources`,
  `clear_all_for_session`
- `DataframeSourceError` split: unknown vs wrong-session (but autocomplete **silences**
  unknown; only wrong-session sets `error_msg`)
- Coalescing + `asyncio.shield` of in-flight tasks (`DataframeChunkHandler._in_flight`,
  `_remove_completed_task`)
- Oversized-payload guard via `get_max_message_size_bytes()`
  (`lib/streamlit/runtime/runtime_util.py`) so an oversized `BackendOperationResponse` is
  not rewritten into an exception delta

Wire the manager on `Runtime` next to `dataframe_source_mgr`:

```python
# lib/streamlit/runtime/runtime.py (~221)
self._autocomplete_source_mgr = AutocompleteSourceManager()

@property
def autocomplete_source_mgr(self) -> AutocompleteSourceManager:
    return self._autocomplete_source_mgr
```

Lifecycle call sites (add autocomplete next to every dataframe call):

| Hook | File | Current dataframe call |
| --- | --- | --- |
| Full rerun start | `script_runner.py` ~619 | `dataframe_source_mgr.clear_session_refs()` |
| Fragment rerun start | `script_runner.py` ~625 | `clear_session_refs(fragment_ids=rerun_data.fragment_id_queue)` |
| After successful body | `script_runner.py` ~1013 | `remove_orphaned_sources()` |
| `AppSession.shutdown` | `app_session.py` ~392 | `clear_all_for_session(self.id)` |
| `SCRIPT_STOPPED` SHUTDOWN | `app_session.py` ~884 | `clear_all_for_session(self.id)` |

No-runtime guard (copy `arrow.py:_get_dataframe_source_mgr`):

```python
def _get_autocomplete_source_mgr() -> AutocompleteSourceManager | None:
    from streamlit import runtime
    if not runtime.exists():
        return None
    return runtime.get_instance().autocomplete_source_mgr
```

Mock the manager on every `Runtime._instance` test double that already stubs
`dataframe_source_mgr`:

- `lib/tests/delta_generator_test_case.py` ~94
- `lib/streamlit/testing/v1/app_test.py` ~473

**Departures from the dataframe skeleton (do not copy blindly):**

1. **Key on `element_id`, not delta-path coordinates.** A suggestion source identifies a
   widget. Delta-path coordinates shift when a conditional element appears above a keyed
   widget. Register **after** `compute_and_register_element_id(...)`.
2. **Stable `source_id` across reruns.** Mint once per `(session_id, element_id)` and keep
   it; re-registration replaces `func` / `max_chars` behind the same id. Needs a second
   map (`_source_id_by_session_and_element`) that outlives the per-rerun ref map. Accepted
   cost: one stale-hint round trip if the bound `partial` changes mid-flight (tech spec
   §3). Do **not** add a registration generation unless review requires it.

### 2.3 `st.text_input` backend

`lib/streamlit/elements/widgets/text_widgets.py`

- Public `text_input` overloads (~261, ~290), method (~319), `_text_input` (~751).
- Identity: `compute_and_register_element_id(..., key_as_main_identity={"max_chars", "validate"}, autocomplete=autocomplete)` (~806).
  `SAFE_VALUES` (`lib/streamlit/elements/lib/utils.py` ~61) is scalars/`None`/protobuf —
  **never pass the callable**.
- Native token: `text_input_proto.autocomplete = autocomplete` (field 10) (~889).
- Existing incompatibility: `bind="query-params"` + `type="password"` already raises
  `StreamlitIncompatibleParametersError` (~891). Same exception for callable + password.
- Type defaults: `_TEXT_INPUT_TYPE_DEFAULTS` (~224). Callable path must **not** apply the
  type's native token; it uses the suppression token instead.
- Metrics: `@gather_metrics("text_input")` already records arg types via
  `_get_type_name` (`metrics_util.py` ~385). Callable → `function` / `functools.partial`;
  string → `str`; unset → omitted or `NoneType`. **No metrics_util change** unless tests
  show `autocomplete` is dropped. Add a unit assertion in `text_input_test.py` /
  `metrics_util_test.py` that the tracked type distinguishes the three modes.

### 2.4 Widget identity / `SAFE_VALUES` / `key_as_main_identity`

`compute_and_register_element_id` hashes `str(v)` of kwargs. A callable's `str()` includes
the id() and would reset unkeyed widgets every rerun.

Pass `autocomplete=_AUTOCOMPLETE_IDENTITY_SENTINEL` (`"__callable__"`, a `str` — valid
`SAFE_VALUES`) when the param is callable; pass the real `str | None` otherwise.

Behavior to preserve/test:

- **Keyed:** `key_as_main_identity={"max_chars", "validate"}` already excludes
  `autocomplete`. Switching string ↔ callable keeps the value.
- **Unkeyed:** two different callables hash to the same sentinel → same id (value kept).
  String token ↔ callable changes the id (reset). Two otherwise identical unkeyed inputs
  with different callables collide (`StreamlitDuplicateElementId`) — accepted; add a
  `key`.
- Identity is computed from **raw** user values **before** type-default resolution
  (~801 comment). Keep that order. Sentinel substitution happens in the identity kwargs
  only, then registration uses `element_id`.

Existing identity tests to extend: `lib/tests/streamlit/elements/text_input_test.py`
`test_stable_id_with_key` (~588), `test_specialized_type_identity_stable_with_defaults`
(~327).

### 2.5 Session state proxy / worker context

`lib/streamlit/runtime/state/session_state_proxy.py` `get_session_state()` (~36):

- With `ScriptRunContext` → `ctx.session_state`
- **Without** context → process-global `_mock_session_state` (supported for
  `python app.py`)

A suggestion worker has no script context, so today's default is the **shared mock** —
one session's write becomes another's read. That is the leak the spec forbids.

`get_session_id_or_throw` (`cache_utils.py` ~267) only fires when a session id is
requested (`scope="session"` cache). It does **not** protect `st.session_state`.

`enqueue_message()` already raises `NoSessionContext` (`script_run_context.py` ~488)
without a ctx — display commands fail closed with no new work.

`get_script_run_ctx(suppress_warning=True)` (~459): use this around the lookup so a
keystroke does not log "missing ScriptRunContext".

Existing `ContextVar` examples: `in_cached_function` (`script_run_context.py` ~83),
`cached_message_replay.py`, `parallel_coordinator.py` (`copy_context()`).

`cache_data(refresh_mode="background")` submits to
`lib/streamlit/runtime/caching/cache_background_refresh.py` `ThreadPoolExecutor`
**without** `contextvars.copy_context()`. The worker marker will not reach a background
refresh unless submit copies context. That is a required small change there (see §5.4).

### 2.6 AppTest wrappers

`lib/streamlit/testing/v1/element_tree.py` `TextInput` (~1884). Proto fields
(`autocomplete`, `label`, …) fall through `Element.__getattr__` → `self.proto`.

Callables for widgets are stored via `save_for_app_testing(ctx, element_id, value)`
(`utils.py` ~277) into `session_state[TESTING_KEY]`. `AppTest._run` sets
`Runtime._instance = None` after the script returns (~533), so a Runtime-owned manager
**cannot** be resolved afterwards. `TESTING_KEY` lives on `AppTest.session_state` and
survives. This is how `format_func` works (`element_tree.py` ~1007, `selectbox.py`
`save_for_app_testing`).

[#16303](https://github.com/streamlit/streamlit/pull/16303) (open, server-side
`validate` callable) registers on a Runtime manager keyed by delta path and does **not**
yet expose an AppTest helper on `TextInput`. Follow `save_for_app_testing` (format_func)
plus a wrapper method that runs the **same normalizer** as the handler.

### 2.7 Selectbox dropdown / combobox

Reuse the **dropdown**, not the widget. `frontend/lib/src/components/shared/Dropdown/Selectbox.tsx`
is a full widget (`WidgetLabel`, chevron, `className="stSelectbox"`, RAC `<ComboBox>`).
Do not render `<Selectbox>` inside TextInput.

Reuse:

- `useFloatingOverlay` (`~lib/hooks/useFloatingOverlay`): `placement: "bottom-start"`,
  `matchTriggerWidth: true`, sidebar `flipOptions`/`shiftOptions` with
  `document.documentElement` boundary (`Selectbox.tsx` ~240–258). Offset:
  `convertRemToPx(theme.spacing.twoXS)`.
- `Virtualizer` + `ListLayout` with
  `rowSize: convertRemToPx(theme.sizes.dropdownItemHeight)` (~348).
- Item chrome: `StyledItemHighlight` + `[data-hovered]` / `[data-focused]` pill
  (`Selectbox.styled.ts` ~250). Hover highlight without arming depends on this.
- `PASS_THROUGH_FILTER` (~106) — server already filtered; no client filter.
- `FLOATING_OVERLAY_PORTAL_ID` (`~lib/components/core/Portal/constants`) — Selectbox
  cannot portal (RAC ComboBox collection discovery); **we can**, because we own the
  listbox. Portal so dialog stacking works.
- **Do not** copy: `wasOpenBeforeEnterRef` auto-select-first-on-Enter (~302, ~581);
  `inputReadOnly` mobile heuristic (~378); chevron / `StyledOpenButton`; empty-state
  "No results" row as the empty-results UX (close instead).

`useComboBox` is **not** used in the repo yet. Selectbox uses RAC `<ComboBox>`.
`useFocusWithin` is used in `Tooltip.tsx`. Dependencies already present
(`frontend/lib/package.json`): `react-aria` ^3.52.1, `react-stately` ^3.50.0,
`react-aria-components` ^1.21.1. `mergeProps` is exported by `react-aria` and unused
in-tree — use it.

### 2.8 Multiselect Cmd+A exception (#16650)

`frontend/lib/src/components/widgets/Multiselect/Multiselect.tsx` ~655–671:

```ts
if (e.key.toLowerCase() === "a" && (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey) {
  e.stopPropagation() // without preventDefault
  return
}
```

Copy onto the autocomplete input `onKeyDownCapture`. RAC binds Mod+A to "select all
options" and `preventDefault()`s, which would block native select-all in the field.

### 2.9 TextInput frontend commit / IME / blur

`frontend/lib/src/components/widgets/TextInput/TextInput.tsx`

| Symbol | Role for this feature |
| --- | --- |
| `useDebouncedCallback` | Reuse for the 300ms suggestion timer (separate from `live`) |
| `isComposingRef` / `handleCompositionStart` / `End` | Gate suggestion requests |
| `commitWidgetValue` / `tryCommitOutsideForm` | Selection commit path |
| `cancelLiveCommit` | `handleClear` already cancels before commit (~594) — selection must too |
| `handleBlur` | Commits when focus leaves `elementRef`. Popover is outside that subtree |
| `preventFocusLoss` (~917) | `e.preventDefault()` on mousedown; used by clear + password toggle (~810) |
| `useOnInputChange` | `maxChars` gate; `additionalAction` is `handleAcceptedChange` |
| `StyledEndEnhancers` | Spinner lives here beside error icon + clear |
| `DynamicIcon` `iconValue="spinner"` | Existing spinner glyph (`DynamicIcon.tsx` ~138) |
| `StyledVisuallyHidden` | Busy/empty announcements (`role="status"`) |
| `element.autocomplete` | Native `autoComplete` attr (~781) — backend already set the suppression token |

`TextInput` is lazy-loaded from `ElementNodeRenderer.tsx` ~213 / ~1222. No renderer
change if the default export stays `TextInput`.

### 2.10 Exceptions

- `StreamlitIncompatibleParametersError(first_use, second_use, *, explanation=)`
  (`errors.py` ~438). Use `("autocomplete=<callable>", "type='password'", explanation="Password suggestions must not appear in a dropdown.")`.
- `StreamlitInvalidParameterTypeError(parameter, provided_type, expected_types, *, detail=)`
  (~709). Use for non-`str` / non-callable / non-`None` `autocomplete`.

### 2.11 Embedded skill

`lib/streamlit/.agents/skills/developing-with-streamlit/` — follow
`lib/streamlit/.agents/skills/AGENTS.md`. This feature is common, easy to misuse
(session state, cache scope, SQL injection, password), and missing from training data
→ **earn prominent placement** in an existing reference (not a new page).

### 2.12 Open PR #16303 (do not collide)

Server-side `validate` callable. Still open. Claims (when it lands) the next free proto
numbers in the same three messages and a worker-thread marker of the same shape. This
plan uses **current develop** numbers. If #16303 merges first, take the next unused
number in each message. If this lands first, #16303 re-derives. Do **not** skip numbers
"in reservation".

#16303 uses `asyncio.to_thread` (shared default executor) and mints a **fresh**
`source_id` per rerun keyed on delta path. This feature uses a dedicated pool and a
**stable** element-id key — do not copy those 16303 choices.

Whichever PR lands first should own the worker-scoped session-state `ContextVar`. If
#16303 is still open, put the marker in `session_state_proxy.py` (shared, not
autocomplete-named) so 16303 can reuse it.

---

## 3. Exact constants and proto field numbers

Re-check at implementation start: `rg "Next:" proto/streamlit/proto/TextInput.proto proto/streamlit/proto/BackMsg.proto proto/streamlit/proto/ForwardMsg.proto` and inspect #16303 if merged.

**On current develop (2026-09-17):**

| Location | Field | Number | Notes |
| --- | --- | --- | --- |
| `TextInput.proto` | `optional string autocomplete_source_id` | **21** | Existing `string autocomplete = 10` stays. Next comment → `22` |
| `BackMsg.proto` `BackendOperationRequest.payload` | `AutocompleteRequestPayload autocomplete` | **7** | After `dataframe_chunk = 6` |
| `ForwardMsg.proto` `BackendOperationResponse.payload` | `AutocompleteResponsePayload autocomplete` | **8** | `error_reason = 7` is message-level, not in the oneof |

```proto
// TextInput.proto (inside message TextInput, after required = 20)
optional string autocomplete_source_id = 21;
// Next: 22

// BackMsg.proto BackendOperationRequest.payload
AutocompleteRequestPayload autocomplete = 7;

message AutocompleteRequestPayload {
  string source_id = 1;
  string text = 2;
}

// ForwardMsg.proto BackendOperationResponse.payload
AutocompleteResponsePayload autocomplete = 8;

message AutocompleteResponsePayload {
  string source_id = 1;
  string text = 2;
  repeated string suggestions = 3;
}
```

Then `make protobuf`.

**Python / TS constants** (single named constants; do not scatter literals):

| Name | Value | Where |
| --- | --- | --- |
| `_AUTOCOMPLETE_DEBOUNCE_MS` / `AUTOCOMPLETE_DEBOUNCE_MS` | `300` | frontend (and docstring). Independent of `live` (default 250) |
| `_AUTOCOMPLETE_TIMEOUT_S` | `5` | handler |
| `AUTOCOMPLETE_REQUEST_TIMEOUT_MS` | `8000` | `BackendOperationClient` (above server bound; not the 30s default) |
| `_AUTOCOMPLETE_MAX_RESULTS` | `50` | manager normalizer; walk at most N+1 items |
| `_AUTOCOMPLETE_TEXT_CEILING` | `4096` | reject (do not truncate) inbound `text`; `max_chars` may only tighten |
| `_AUTOCOMPLETE_ITEM_CEILING` | `4096` | drop (do not shorten) over-long suggestions; `max_chars` may only tighten |
| `_AUTOCOMPLETE_RATE_BURST` | `20` | per-session token bucket |
| `_AUTOCOMPLETE_RATE_REFILL_PER_S` | `4` | near debounce rate |
| `_AUTOFILL_SUPPRESSED_TOKEN` | `"st-suggestions"` | native proto field 10 in callable mode. Not `"off"` (Chrome ignores it for name/email/address) |
| `_AUTOCOMPLETE_IDENTITY_SENTINEL` | `"__callable__"` | identity hash only |
| `_AUTOCOMPLETE_POOL_WORKERS` | `8` | dedicated `ThreadPoolExecutor` |
| `_AUTOCOMPLETE_GLOBAL_PERMITS` | `8` | `threading.BoundedSemaphore` |
| `_AUTOCOMPLETE_SESSION_PERMITS` | `4` | per `session_id` |
| `_AUTOCOMPLETE_SOURCE_PERMITS` | `1` | per `(session_id, source_id)` |

Frontend `data-testid`: `stTextInputSuggestions` on the popover (parallel to
`stSelectboxVirtualDropdown`). Spinner: `stTextInputSuggestionsSpinner`.

---

## 4. Files to create or modify

### Proto

- Modify `proto/streamlit/proto/TextInput.proto`
- Modify `proto/streamlit/proto/BackMsg.proto`
- Modify `proto/streamlit/proto/ForwardMsg.proto`
- Generated (via `make protobuf`): `lib/streamlit/proto/*_pb2.py*`,
  `frontend/protobuf/proto.js`, `frontend/protobuf/proto.d.ts`

### Backend (create)

- `lib/streamlit/runtime/autocomplete_source_manager.py` — manager + `AutocompleteSourceError` + `normalize_suggestions()` (shared with AppTest)
- `lib/streamlit/runtime/autocomplete_handler.py` — `AutocompleteHandler`

### Backend (modify)

- `lib/streamlit/elements/widgets/text_widgets.py` — API, identity, proto, registration, docstring, `save_for_app_testing`
- `lib/streamlit/runtime/runtime.py` — own the manager
- `lib/streamlit/runtime/app_session.py` — register handler; shutdown cleanup
- `lib/streamlit/runtime/scriptrunner/script_runner.py` — rerun lifecycle hooks
- `lib/streamlit/runtime/state/session_state_proxy.py` — worker marker; raise from `get_session_state()`
- `lib/streamlit/runtime/caching/cache_background_refresh.py` — `copy_context()` on submit
- `lib/streamlit/testing/v1/element_tree.py` — `has_autocomplete`, `get_suggestions`
- `lib/streamlit/testing/v1/app_test.py` — mock `autocomplete_source_mgr`
- `lib/tests/delta_generator_test_case.py` — same mock

### Frontend (create)

- `frontend/lib/src/components/widgets/TextInput/TextInputControl.tsx` — presentational field (extracted from current `TextInput.tsx`)
- `frontend/lib/src/components/widgets/TextInput/TextInputWithAutocomplete.tsx` — combo hooks, request lifecycle, popover
- Optionally `frontend/lib/src/components/shared/Dropdown/dropdownStyles.ts` — extracted style objects

### Frontend (modify)

- `frontend/lib/src/components/widgets/TextInput/TextInput.tsx` — stable split / wiring
- `frontend/lib/src/components/widgets/TextInput/styled-components.tsx` — spinner slot if needed
- `frontend/lib/src/components/shared/Dropdown/Selectbox.styled.ts` — consume extracted styles (visual no-op)
- `frontend/lib/src/BackendOperationClient.ts` — `"autocomplete"` + helper + timeout + extract

### Tests / docs / skill

- `lib/tests/streamlit/runtime/autocomplete_source_manager_test.py` (new)
- `lib/tests/streamlit/runtime/autocomplete_handler_test.py` (new)
- `lib/tests/streamlit/elements/text_input_test.py` (extend)
- `lib/tests/streamlit/typing/text_input_types.py` (extend)
- `lib/tests/streamlit/runtime/state/session_state_proxy_test.py` or new worker-marker tests
- `frontend/lib/src/components/widgets/TextInput/TextInput.test.tsx` (extend)
- `frontend/lib/src/BackendOperationClient.test.ts` (extend)
- `e2e_playwright/st_text_input_suggestions.py` + `st_text_input_suggestions_test.py` (new; keep `st_text_input.py` count at 47)
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/best-practices.md`
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/session-state.md`
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/testing.md`
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/performance.md` (brief: callable autocomplete vs `live` rerun)
- Public docstring in `text_widgets.py` (primary user docs)

No `Element.proto` / `ElementNodeRenderer` change (existing `text_input` oneof).

---

## 5. Implementation steps (in order)

Follow `wiki/new-feature-guide.md`: proto → backend → Python tests → frontend → Vitest →
E2E → `make autofix` → `make check` → embedded skill.

### Step 0 — Pre-flight

1. Confirm proto next numbers (table in §3). If #16303 merged, take next unused.
2. If #16303 already added a worker `ContextVar`, reuse it; do not invent a second marker.

### Step 1 — Proto + `make protobuf`

Edit the three proto files. Compile. Confirm generated TS names:
`autocompleteSourceId`, `request({ autocomplete: { sourceId, text } })`,
`response.autocomplete`.

### Step 2 — `AutocompleteSourceManager`

`RegisteredAutocompleteSource` frozen dataclass: `func`, `source_id`, `session_id`,
`element_id`, `fragment_id`, `max_chars`.

Maps (all under `threading.Lock`):

- `_sources: dict[str, RegisteredAutocompleteSource]`  # source_id → entry
- `_refs_by_session_and_element: dict[str, dict[str, str]]`  # session → element_id → source_id (per-rerun refs)
- `_source_id_by_session_and_element: dict[str, dict[str, str]]`  # stable id assignment; dropped when the source is pruned

`register_source(func, *, element_id, max_chars)`:

- Resolve session/fragment like dataframe.
- If `(session_id, element_id)` already has a `source_id`, **reuse it** and replace the
  entry (new func/max_chars/fragment_id).
- Else mint `uuid.uuid4().hex`.
- Always write the per-rerun ref.

`get_suggestions(session_id, source_id, text) -> list[str]`:

1. Lock, copy entry, unlock.
2. `entry is None` → return `[]` (unknown / expired). **No raise.**
3. `entry.session_id != session_id` → raise `AutocompleteSourceError` (message safe to
   surface; this is the only `error_msg` path).
4. Ceiling = `min(_AUTOCOMPLETE_TEXT_CEILING, entry.max_chars or _AUTOCOMPLETE_TEXT_CEILING)`.
   If `len(text) > ceiling`: return `[]` (reject, do not truncate).
5. Call `entry.func(text)` **outside** the lock (marker must already be set by the
   handler — see step 3).
6. Return `normalize_suggestions(result, max_chars=entry.max_chars)`.

`normalize_suggestions` (module-level, used by manager **and** AppTest):

- Reject a bare `str` and any non-iterable / unexpected type → `[]` (or raise a private
  `_BadSuggestionsError` that the handler maps to `[]`; AppTest should return `[]` too
  so tests see the same list the handler would send).
- Walk at most `N+1` items (`islice`); do not `list(result)`.
- Keep an item only if it is `str` (not `bytes`), non-empty policy: keep empty strings
  if the source returned them? Spec says "collection of strings"; drop non-`str`. Keep
  `""` if returned — it is a legal field value. Drop items longer than
  `min(_AUTOCOMPLETE_ITEM_CEILING, max_chars or ceiling)`.
- Cap at N. Bound encoded size: if joining UTF-8 bytes would exceed
  `get_max_message_size_bytes()` minus envelope slack, drop trailing items (never
  shorten). Fail closed to `[]` only if even an empty payload cannot be sent (should
  not happen).

Lifecycle methods: copy dataframe, but iterate element-id maps instead of coordinate
maps. `clear_all_for_session` must also drop the stable-id assignment map for that
session.

### Step 3 — `AutocompleteHandler` + dedicated pool

Register:

```python
# AppSession._create_backend_operation_dispatcher
dispatcher.register(
    "autocomplete",
    AutocompleteHandler(lambda: runtime.get_instance().autocomplete_source_mgr),
)
```

Handler `handle(request, session_id)`:

```
payload = request.autocomplete
try:
    suggestions = await self._run_bounded(session_id, payload.source_id, payload.text)
except AutocompleteSourceError as err:
    return BackendOperationResponse(request_id=..., error_msg=str(err))
except (TimeoutError, _NoCapacityError):
    suggestions = []
except Exception:
    _log_source_failure_once(payload.source_id, exc_type)  # include session-scoped cache error_id in the message
    suggestions = []
resp.autocomplete.CopyFrom(AutocompleteResponsePayload(source_id, text, suggestions))
return resp  # error_msg empty
```

`_run_bounded`:

1. **Rate budget** (per `session_id`, token bucket 20 @ 4/s). Charge when a **new**
   coalesced call **starts**, not per waiter. Exhausted → log "rate limited" →
   `_NoCapacityError` / return `[]`.
2. **Coalesce** on `(session_id, source_id, text)`. Waiters `await asyncio.shield(task)`.
3. **Admission** (all-or-nothing): global + per-session + per-source
   `threading.BoundedSemaphore`, then `executor.submit`. Any failure releases already
   acquired permits and raises `_NoCapacityError`. Do **not** use `asyncio.Semaphore`
   (not thread-safe; workers release from their thread).
4. Permits are released in the **worker's** `finally`, not when the coroutine times out.
5. Dedicated module-level `ThreadPoolExecutor(max_workers=8, thread_name_prefix="Autocomplete")`.
   Not `asyncio.to_thread`.
6. Timeout 5s on the await. Timeout stops waiting; the thread runs to completion and
   keeps its permits until it exits.
7. Inside the worker, **before** `func(text)`:

   ```python
   token = _WORKER_SESSION_STATE_BLOCKED.set(True)
   try:
       with _suppress_missing_ctx_warning():  # get_script_run_ctx(suppress_warning=True) is enough if we never call the warning path
           return mgr.get_suggestions(...)
   finally:
       _WORKER_SESSION_STATE_BLOCKED.reset(token)
   ```

Log-once key: `(source_id, type(exc))`. If `error_id == "session-scoped-cache-outside-app-thread"`,
the log line must name that cause.

### Step 4 — Worker-scoped session-state marker

In `session_state_proxy.py` (shared name, not `autocomplete_*`):

```python
_WORKER_SESSION_STATE_BLOCKED: ContextVar[bool] = ContextVar(
    "worker_session_state_blocked", default=False
)
```

At the top of `get_session_state()`:

```python
if _WORKER_SESSION_STATE_BLOCKED.get():
    raise StreamlitAPIException(
        "Session state is unavailable from a suggestion source (and other "
        "backend-operation workers). Bind values at registration time with "
        "functools.partial.",
        error_id="session-state-in-backend-operation-worker",
    )
```

Do **not** change bare-script mock behavior (`ctx is None` and marker unset).

`cache_background_refresh.py` `submit`: capture `context = contextvars.copy_context()`
on the submitting thread and run `context.run(_runner)` inside the pool thread so a
`@st.cache_data(refresh_mode="background")` recompute still sees the marker if the
refresh was triggered from a lookup. If the refresh is triggered later from a cache hit
on a normal script thread, marker is unset — correct.

Do **not** attach a `ScriptRunContext` to the worker.

### Step 5 — `text_widgets.py` API

Widen annotations on both overloads, the public method, and `_text_input`.

In `_text_input`, **before** identity:

```python
if autocomplete is not None and not isinstance(autocomplete, str) and not callable(autocomplete):
    raise StreamlitInvalidParameterTypeError(
        "autocomplete", type(autocomplete).__name__, ["str", "callable", "None"]
    )
```

`callable` check uses `callable()` so `functools.partial` works.

Identity kwargs:

```python
autocomplete_identity: str | None
if callable(autocomplete):
    autocomplete_identity = _AUTOCOMPLETE_IDENTITY_SENTINEL
else:
    autocomplete_identity = autocomplete  # str | None, hashed before type defaults
# pass autocomplete=autocomplete_identity to compute_and_register_element_id
```

**After** `element_id` is computed, branch:

```python
if callable(autocomplete):
    if type == "password":
        raise StreamlitIncompatibleParametersError(
            "autocomplete=<callable>",
            "type='password'",
            explanation="Password suggestions must not appear in a dropdown.",
        )
    autocomplete_token = _AUTOFILL_SUPPRESSED_TOKEN
    source_mgr = _get_autocomplete_source_mgr()
    if source_mgr is not None:
        registered = source_mgr.register_source(
            autocomplete, element_id=element_id, max_chars=max_chars
        )
        text_input_proto.autocomplete_source_id = registered.source_id
    if ctx is not None:
        save_for_app_testing(
            ctx,
            element_id,
            {"autocomplete": autocomplete, "max_chars": max_chars},
        )
else:
    autocomplete_token = (
        type_defaults.autocomplete if autocomplete is None else autocomplete
    )
text_input_proto.autocomplete = autocomplete_token
```

Missing manager: still validate password, still use sentinel + suppression token, just
no `autocomplete_source_id`. Field renders; frontend requests nothing.

Docstring (`autocomplete` parameter): document `str | Callable | None`; callable
signature; 300ms debounce; worker-thread constraints (`st.*` / `session_state` raise;
bind with `partial`; `scope="global"` cache only; `text` is untrusted — parameterize
queries); `type="password"` incompatibility; free-text still allowed. Add one
`.. code-block:: python` example (product spec's `functools.partial` + cache). Do not
describe proto/handler internals.

### Step 6 — AppTest

On `element_tree.py` `TextInput`:

```python
@property
def has_autocomplete(self) -> bool:
    return bool(self.proto.HasField("autocomplete_source_id") and self.proto.autocomplete_source_id)

def get_suggestions(self, text: str) -> list[str]:
    ss = self.root.session_state
    stored = ss[TESTING_KEY].get(self.id)
    if not isinstance(stored, dict) or "autocomplete" not in stored:
        return []
    func = stored["autocomplete"]
    max_chars = stored.get("max_chars")
    raw = func(text)
    return normalize_suggestions(raw, max_chars=max_chars)
```

If `TESTING_KEY` is later shared with #16303's validator, store under a nested key
(`{"autocomplete": ..., "max_chars": ..., "validate": ...}`) from day one so the two
do not clobber.

`has_autocomplete` can also be true when proto has a source id but TESTING_KEY is
missing (no-runtime path) — then `get_suggestions` returns `[]`.

### Step 7 — Frontend client

```ts
const AUTOCOMPLETE_REQUEST_TIMEOUT_MS = 8_000

// request() payloadField union += "autocomplete"

requestAutocomplete(
  payload: AutocompleteRequestPayload.$Properties,
  timeoutMs?: number
): Promise<AutocompleteResponsePayload.$Properties>

extractResponsePayload: if (response.autocomplete) return response.autocomplete
```

Any `error_msg` still rejects (wrong-session). Fail-closed empty lists are **success**
payloads with `suggestions: []`. Frontend must not treat empty as an error.

### Step 8 — Split TextInput without remounting the input

Hooks cannot be conditional. Two wrapper *types* as the default export's direct child
**will remount** the input when `autocomplete` flips string ↔ callable.

**Required structure:**

```tsx
// TextInput.tsx (default export — this component type is always mounted)
function TextInput(props: Props) {
  const inputRef = useRef<HTMLInputElement>(null)
  const elementRef = /* existing useCalculatedDimensions */
  const hasAutocomplete = Boolean(props.element.autocompleteSourceId) && !props.disabled

  // All existing field state (uiValue, dirty, IME, live, validate, ...) lives HERE
  // so it survives AutocompleteLayer mount/unmount.

  return (
    <StyledTextInput className="stTextInput" data-testid="stTextInput" ref={elementRef}>
      {hasAutocomplete && (
        <TextInputWithAutocomplete
          key="autocomplete-layer"
          inputRef={inputRef}
          uiValue={uiValue}
          sourceId={props.element.autocompleteSourceId}
          focused={focused}
          disabled={disabled}
          maxChars={maxChars}
          // merged input props go back up via render prop or callback
          onInputProps={...}
          onSelectSuggestion={handleSelectSuggestion}
          ...
        />
      )}
      <TextInputControl
        key="field"  // stable across layer mount/unmount
        inputRef={inputRef}
        extraInputProps={autocompleteInputProps}  // {} when no layer
        ...all presentational props
      />
    </StyledTextInput>
  )
}
```

Rules:

- `TextInputControl` is a **module-level** function (never defined inside render).
- It always renders `StyledInputElement` as the same component type.
- `key="field"` keeps it matched when the layer sibling appears/disappears.
- Do **not** put `useComboBox` in `TextInput`.
- Autocomplete path: do not let RAC `TextField` force `role="textbox"` over combobox.
  Plain path may keep `TextField` + `validationBehavior="aria"`. If `TextField` wraps
  both paths, ensure `inputProps.role` from `useComboBox` wins (`mergeProps` order:
  TextField first, combobox `inputProps` last).
- `handleSelectSuggestion(value)`:
  1. Gate through the same `maxChars` check as `useOnInputChange`.
  2. `cancelLiveCommit()`.
  3. `setUiValueAndRef(value)` **synchronously**.
  4. `commitWidgetValue(value)` / `tryCommitOutsideForm(value)` — **one** commit.
     Inside a form: `commitWidgetValue` only (stage, no `submitForm`).
  5. Mark committed so a following `handleBlur` is a no-op (compare
     `lastCommittedValueRef` / `dirtyRef`, same as a successful `tryCommitOutsideForm`).
- Tab: allow default focus move after select; blur must not commit again.
- Pointer: `onMouseDown={preventFocusLoss}` on the listbox/popover (same helper as
  clear/password) so mousedown does not blur the input.

### Step 9 — `useComboBox` wiring

In `TextInputWithAutocomplete`:

```ts
const state = useComboBoxState({
  inputValue: uiValue ?? "",
  onInputChange: undefined, // TextInput owns uiValue
  defaultFilter: () => true, // PASS_THROUGH_FILTER
  allowsCustomValue: true,
  items: suggestions.map(s => ({ id: s, name: s })), // stable key = the string itself
  selectedKey: null, // never auto-select
})

const { inputProps, listBoxProps, ... } = useComboBox(
  {
    inputRef, listBoxRef, popoverRef,
    allowsCustomValue: true,
    shouldFocusOnHover: false, // LOAD-BEARING
    menuTrigger: "focus", // request on focus; list opens only when items exist
    // ...
  },
  state
)
```

- Opening must leave `state.selectionManager.focusedKey` unset (`aria-activedescendant`
  unset) until ArrowDown/Up.
- `shouldFocusOnHover: false`: hover uses `[data-hovered]` styling only; Enter still
  commits typed text.
- Merge: `mergeProps(textInputHandlers, inputProps)` with precedence: when the list is
  open **and** `focusedKey` is set, combobox owns Enter and ↑/↓; otherwise TextInput's
  Enter (commit / form submit) runs. Combobox always owns Esc while open (`stopPropagation`
  so `st.dialog` does not close).
- Cmd/Ctrl+A: Multiselect capture exception.
- Do not auto-select first item on Enter (`wasOpenBeforeEnterRef` is selectbox-only).
- Empty suggestions → close (`state.close()`), do not render empty state.
- Disabled / no client / no `sourceId` → layer not mounted.

Request lifecycle:

- Constants: `AUTOCOMPLETE_DEBOUNCE_MS = 300`.
- On focus and on each accepted change (after maxChars), if not composing, debounce then
  `backendOperationClient.requestAutocomplete({ sourceId, text: uiValue })`.
- Generation ref: bump on each request and on blur. Apply a response only if generation
  matches **and** echoed `sourceId`/`text` match **and** the field is still focused and
  enabled.
- Any settled outcome (resolve or reject) of the **current** generation clears busy and
  closes the list. Stale-generation outcomes are swallowed (`void promise.catch(() => {})`
  or equivalent) so disconnect timeout cannot leave `aria-busy` stuck.
- IME: skip while `isComposingRef`; schedule one request from `compositionend`.
- Busy: spinner in `StyledEndEnhancers` (`DynamicIcon iconValue="spinner"`,
  `aria-hidden`); `aria-busy="true"` on the input; visually hidden `role="status"`
  "Loading suggestions" / on empty completion "No suggestions".

### Step 10 — Style extraction

In `Selectbox.styled.ts` (or `dropdownStyles.ts`):

Lift the style **objects** used by `StyledPopover`, `StyledListBox`,
`StyledListBoxItem`, `StyledItemHighlight` into functions of `(theme, extras)`.
`styled(Popover)` / `styled(ListBox)` keep calling those functions (no visual change —
snapshot the selectbox e2e if unsure). Autocomplete uses `styled.div` / `styled(ListBox)`
with the same functions so the two dropdowns stay identical without depending on RAC
`Popover` as the outer node (Floating UI + optional `FloatingPortal`).

### Step 11 — Skill + docstring

- `best-practices.md`: new short subsection under widgets/search — prefer
  `autocomplete=callable` for typeahead; do not use `live=True` + a hand-rolled list;
  bind context with `partial`; never interpolate `text` into SQL/URLs; not for passwords.
- `session-state.md`: one paragraph — suggestion callables cannot read `st.session_state`;
  bind on the script thread.
- `performance.md`: one sentence next to the `live=True` search recipe pointing at
  callable autocomplete for hints vs `live` for result reruns.
- `testing.md`: `at.text_input[0].get_suggestions("ap")` / `.has_autocomplete`.
- `api-reference.md`: keep the one-line `st.text_input` blurb; optional "including
  server-side suggestions" — do not list parameters.
- No new reference page; no SKILL.md routing change unless a new file is added.
- No version stamps.

### Step 12 — Checks

`make autofix` then `make check`. Targeted tests while iterating (see §7).

---

## 6. Key decisions and trade-offs

### 6.1 Extract vs copy `DataframeSourceManager` skeleton

**Decision: copy the skeleton; do not extract a shared base in this PR.**

The spec prefers factoring. Do not do it here:

- Autocomplete's identity contract (stable id, element_id key, id map that outlives
  per-rerun refs) is a load-bearing *departure* from dataframe (fresh id, delta-path
  coordinates). A generic base that supports both is a third design, not a mechanical
  extract.
- This PR already spans proto, runtime, widget API, combobox UX, and AppTest.
- #16303 is a third similar manager (`WidgetValidatorManager`) still open; extracting
  after two or three landed copies is cheaper than extracting during the first
  divergence.

Copy lock / uuid / fragment-aware ref clearing / orphan prune. Document the two
departures in the manager module docstring. A later refactor can lift the lifecycle
once a third consumer exists.

**Do** lift the worker marker and (if both land) consider lifting the dedicated pool
later — that machinery is not suggestion-specific. Not in v1 unless #16303 is merged
into the same branch.

### 6.2 Proto field numbers

Use **21 / 7 / 8** on current develop. Re-derive if #16303 (or anything else) landed.
Do not skip numbers to "reserve" for an open PR; the second merger takes the next
unused number. `error_reason = 7` is why the response payload is 8, not 7.

### 6.3 Worker-scoped session-state marker

Put a `ContextVar` in `session_state_proxy.py` with a **generic** name
(`worker_session_state_blocked`) so #16303 can share it. Set it only around user
callables on backend-operation workers. Copy context into `cache_background_refresh`
submit. Probe context with `suppress_warning=True`. Do not make all context-less
`get_session_state()` calls raise (breaks `python app.py`).

### 6.4 Style extraction from Selectbox

**Decision: extract style objects; do not reuse `styled(Popover)` verbatim.**

Option 1 (hooks + extracted styles) is what the spec recommends: ARIA from `useComboBox`,
visual parity from shared style functions. Option 2 (standalone RAC `ListBox` + hand-rolled
keyboard) is cheaper to start and worse for a11y.

Extraction is a pure refactor of `Selectbox.styled.ts`. Keep selectbox snapshots green.

### 6.5 AppTest approach

**Decision: `save_for_app_testing` + wrapper methods, not Runtime lookup.**

`AppTest` clears `Runtime._instance` after `.run()`. Store `{autocomplete, max_chars}`
under `TESTING_KEY[element_id]`. `get_suggestions` calls `normalize_suggestions` so
tests see the capped list the handler would send. `has_autocomplete` reads the proto
field. Do not try to keep the Runtime manager alive for AppTest.

### 6.6 TextInput split / remount

**Decision: one stable parent (`TextInput`) + keyed presentational child + optional
sibling layer.** Conditional wrapper *components* as the default export's child will
remount the `<input>` when `autocomplete` flips. Keep field state in `TextInput`.
`TextInputControl` gets `key="field"`. Layer mounts only when `autocompleteSourceId`
is set.

### 6.7 Dedicated pool vs `asyncio.to_thread`

**Decision: dedicated pool.** Timeout cannot kill a thread; hung callables on the shared
default executor would starve dataframe chunks and deferred files. #16303 currently uses
`to_thread` — do not copy that. Permits are `threading.BoundedSemaphore` released in the
worker `finally`.

### 6.8 E2E file split

**Decision: new `st_text_input_suggestions.py` / `_test.py`.** The existing
`st_text_input.py` already has 47 widgets (`TEXT_INPUT_ELEMENTS = 47`). Adding suggestion
fixtures there churns every rendering snapshot. E2E guide prefers grouping by feature;
a dedicated file is the right group. Do not bump the 47 count.

### 6.9 Hover vs arming

Selectbox can arm on hover (closed set). Here the typed text is a legal value.
`shouldFocusOnHover: false` is mandatory. Visual hover still works via `[data-hovered]`.

---

## 7. Test strategy (mapped to tech spec §8)

### 7.1 Python unit — manager / handler

New files mirroring `dataframe_source_manager_test.py` /
`dataframe_chunk_handler_test.py`.

| Spec §8 item | How |
| --- | --- |
| Permits released on timeout | Fake a hung `func` with `threading.Event`; expire wait; assert another request is admitted after worker `finally` |
| Permits released on failed admission / failed submit | Fill global permits; assert next returns `[]` with no `error_msg`; mock `submit` to raise; assert semaphore value unchanged (no leak) |
| Coalesced waiter expiring without cancelling the other | Two `handle` tasks, same key; cancel/timeout one; other still gets the result (`asyncio.shield`) |
| Rate-budget exhaustion | Fire >20 distinct `text` values quickly; expect `[]` + log "rate"; wait for refill; next succeeds |
| Session-state access raising | Callable reads `st.session_state`; expect `[]` and `session-state-in-backend-operation-worker` logged once |
| Bare-script mock still works | Call `get_session_state()` with no ctx and marker unset → mock, no raise |
| Bare `str` / bad return types | `"apple"` → `[]`; `None` → `[]`; `range(3)` → `[]` (non-str items) |
| Count cap without materializing | Generator that yields forever; assert 50 items and that it did not exhaust (sentinel after 51st) |
| Oversized inbound `text` | 4097 chars → `[]`; func must not be called |
| Over-long suggestions dropped | Item longer than ceiling / `max_chars` absent from list; remaining items untrimmed |
| Unknown `source_id` → `[]` no `error_msg` | |
| Wrong-session `source_id` → `error_msg` | Mirror `test_handle_wrong_session_returns_error` |
| `source_id` survives a rerun | Register, `clear_session_refs` + re-register same `element_id`, same `source_id`, new func used |
| Cleanup full vs fragment | Copy dataframe fragment tests |

Also: encoded payload vs `get_max_message_size_bytes` (patch to 1 byte like chunk handler);
session-scoped cache error log names the cause.

### 7.2 Python unit — `text_widgets`

Extend `lib/tests/streamlit/elements/text_input_test.py`:

- Callable vs string vs `None` dispatch (proto `autocomplete` token +
  `HasField("autocomplete_source_id")`)
- Native token is `_AUTOFILL_SUPPRESSED_TOKEN` in callable mode
- `type="password"` + callable raises `StreamlitIncompatibleParametersError`
- String `autocomplete` + password still works (`new-password`)
- Invalid type raises `StreamlitInvalidParameterTypeError`
- No runtime (`Runtime._instance = None`) → no source id, field still enqueued
- Unkeyed identity stable across two different callables (same id)
- Keyed identity unaffected by swapping callable / string
- Unkeyed string ↔ callable changes id
- Duplicate unkeyed callables → `StreamlitDuplicateElementId`
- Metrics: tracked `autocomplete` arg type is `function` vs `str`
- AppTest: `has_autocomplete`, `get_suggestions("ap")` returns normalized list;
  bare-str source → `[]`

### 7.3 Typing tests

`lib/tests/streamlit/typing/text_input_types.py` (already has `autocomplete="off"`):

```python
def suggest(text: str) -> list[str]: ...
assert_type(text_input("x", autocomplete=suggest), str)
assert_type(text_input("x", value=None, autocomplete=suggest), str | None)
```

Return type must stay `str` / `str | None`. Invalid `autocomplete=123` may use
`# type: ignore` / `# ty: ignore` if asserted as an error.

### 7.4 Frontend unit

Extend `TextInput.test.tsx` (use `renderWithContexts` + mock
`backendOperationClient.requestAutocomplete`). Fake timers for debounce.

| Spec §8 item | How |
| --- | --- |
| Debounce 300ms | Type, assert no call until 300ms |
| Stale by generation / sourceId / blur | Resolve a slow promise after a newer request or blur; list stays closed / old items gone |
| Current-generation rejection clears busy | `requestAutocomplete` rejects with `REQUEST_TIMED_OUT_MESSAGE`; spinner and `aria-busy` gone |
| Hover does not arm | Open list, hover first option, press Enter; widget value is the **typed** text, not the hovered row; `aria-activedescendant` unset on hover |
| Selection commits once (click and Tab) | `sendRerunBackMsg` called once; pending live timer cancelled (`vi.advanceTimers` after select must not send a second rerun) |
| Wrappers do not remount input | Flip `autocompleteSourceId` on/off; input keeps `selectionStart` / focus (spy on unmount or check same DOM node) |
| Ctrl/Cmd+A selects text | With list open, Mod+A; `window.getSelection` / input `selectionStart/End` covers the value |
| IME | `compositionstart` then input; no request until `compositionend` |
| Form: commit-not-submit | `formId` set; select suggestion; `submitForm` not called; widget state updated |

Plus: disabled → no request; empty suggestions close list; spinner in end enhancers;
`autoComplete` attr is `st-suggestions` when source id set.

`BackendOperationClient.test.ts`: `requestAutocomplete` uses 8s timeout; extracts
`response.autocomplete`.

### 7.5 E2E

New `e2e_playwright/st_text_input_suggestions.py` + `_test.py`.
Run: `make run-e2e-test e2e_playwright/st_text_input_suggestions_test.py`.

Cover (aggregate where possible; one app load):

- Keyboard (↓ then Enter) and mouse click selection; `st.write` shows committed value
- Enter after hover with nothing armed commits **typed** text
- `Esc` closes the list; enclosing `st.dialog` stays open (pattern:
  `e2e_playwright/st_dialog_test.py` Escape tests)
- Busy/completion announced (`role="status"` / `aria-busy`)
- Failing source (raises) → no dropdown, field still types
- Rerun mid-lookup: previous suggestions remain until the next lookup (stable
  `source_id`; optional — may be timing-sensitive; prefer unit if flaky)
- Form: select fills, submit still required for script to see it
- Fragment: typing suggestions does not rerun the page body
- `live=True`: selecting still one rerun; typing pauses do not wait on suggestion debounce
  for live commits (independent timers)
- `max_chars`: over-long suggestion not committed
- `disabled=True`: no list on focus
- Snapshot: open dropdown (themed) under ~640px

Helpers: `get_text_input` from `e2e_playwright/shared/app_utils.py`; list via
`get_by_test_id("stTextInputSuggestions")`.

### 7.6 What not to test in E2E

Permit leaks, token bucket math, coalescing, proto field numbers — unit only.

---

## 8. Implementation agent checklist

1. Re-derive proto numbers; `make protobuf`.
2. Manager + normalizer + tests.
3. Handler + pool + rate bucket + tests.
4. Worker `ContextVar` + `copy_context` in background refresh + tests.
5. `text_widgets.py` API/identity/proto/docstring + unit/typing tests.
6. Lifecycle hooks + Runtime mocks.
7. AppTest methods.
8. `BackendOperationClient` + tests.
9. Extract dropdown styles; keep selectbox green.
10. Split `TextInput` / layer / combobox / request lifecycle / Vitest.
11. E2E suggestions app + tests.
12. Embedded skill references.
13. `make autofix` && `make check`.

Do not commit the specs under `specs/2026-09-17-text-input-suggestions/`.
Do not implement selectbox async options.
)
