# Implementation plan: live update mode for `st.text_input`

Branch: `lukasmasuch/tianjin-v5`  
Spec: `specs/2026-08-03-text-input-live-update/product-spec.md`  
There is no tech spec; this document is the implementation design.

Do **not** implement `st.text_area` live updates (explicitly out of scope).

---

## 1. Feature requirements (from product spec)

Add keyword-only `live: str | bool = False` to `st.text_input`.

| Value | Behavior |
| --- | --- |
| `False` (default, omitted) | Current behavior: commit on blur, Enter, or search-clear |
| `True` | Debounced live commit after **300ms** of inactivity |
| Duration string (`"300ms"`, `"0.5s"`, `"1s"`, `"0"`) | Same debounce with that pause. Format matches `ttl` in `st.cache_data` (`time_to_seconds` / `pd.Timedelta`) |
| Zero-length (`"0ms"`, `"0s"`, `"0"`) | Commit on every accepted user-originated value change (no pause) |
| `int` / `float` (including `300`, `0.3`, `0`) | `StreamlitAPIException` — numbers are ambiguous (ms vs seconds; `streamlit-keyup` used ms) |
| `timedelta` | `StreamlitAPIException` (deferred; adding later is backwards-compatible) |
| Negative duration string (`"-1s"`) | `StreamlitAPIException` — must reject explicitly; `time_to_seconds` / `pd.Timedelta` parse negatives successfully |
| Unparseable string (`"soon"`) | `StreamlitBadTimeStringError` (same path as `ttl`) |

**What starts the timer:** accepted user-originated value changes (typing, paste, cut, drop, autofill, voice). Programmatic `value` / session-state writes do not. IME composition is suspended until `compositionend`. Search-clear is an immediate commit, not a timer start.

**Rerun scope:** unchanged — full app, or enclosing `@st.fragment` / `st.dialog`. Recommend putting live search UI in a fragment.

**Edge cases the implementation must honor:**

1. `on_change` callable runs at the start of the corresponding run; live callbacks may coalesce.
2. `on_change="ignore"` **takes precedence**: each pause still stages via `setStringValue(..., triggerRerun: false)`; with `bind="query-params"` the URL still updates (history replacement).
3. Inside `st.form`, `live` is a **silent no-op** (no warning). Not like form callbacks, which raise `StreamlitInvalidFormCallbackError`.
4. `max_chars` already gates `useOnInputChange`; the timer only sees in-limit values. No HTML `maxlength`.
5. Password type: no special case (values just travel more often).
6. Fast typing resets the debounce; `"0ms"` fires every accepted change.
7. Blur / Enter / search-clear **flush immediately** (cancel pending timer, commit now). Exception: `on_change="ignore"` still stages without rerun. Inside a form, no timer exists.
8. IME: do not fire on intermediate composition; (re)start only on `compositionend`.
9. `validate` still gates commits. Live only changes *when* a commit is attempted. Invalid → error UI, no rerun. Empty still bypasses validation.
10. `bind="query-params"`: URL updates on each live commit via existing `history.replaceState` (already used by `WidgetStateManager.maybeSyncValueToUrl`).
11. Identity: omitted or `False` must be **identity-neutral** (same pattern as unset `validate`). Non-default `live` may participate in unkeyed identity so toggling live mode can reset the widget.

**Focus / caret:** while the user is still editing, a live rerun must not steal focus or jump caret, provided the same enabled widget is still rendered with the same identity. A stale rerun must never overwrite newer edits (including after a live commit clears `dirty`).

**Input instructions:** when `live` is not `False` and the widget is outside a form, hide "Press Enter to apply". `max_chars` character-count still shows. Inside a form, "Press Enter to submit form" is unchanged.

---

## 2. Relevant existing patterns (copy these)

### Backend / identity

| Pattern | Path | What to copy |
| --- | --- | --- |
| `st.text_input` API, serde, proto marshalling | `lib/streamlit/elements/widgets/text_widgets.py` | Add `live` next to `validate` (keyword-only). Keep `_text_input` as the implementation. |
| Identity-neutral optional kwarg | `text_widgets.py` `validate_identity_kwarg` (~lines 646–680) | Only pass `live` into `compute_and_register_element_id` when it is not off. Falsy/default must not appear in the hash. |
| `key_as_main_identity` whitelist | same, `{"max_chars", "validate"}` | Do **not** add `live` to the keyed whitelist. Timing flags (`on_change`, `bind`, `persist_state`) are already excluded. Adding `live=True` to a **keyed** widget must keep state. |
| Duration parsing | `lib/streamlit/time_util.py` `time_to_seconds` | Parse strings via `pd.Timedelta`. Do **not** pass int/float/timedelta into it (those would succeed). |
| Unparseable duration | `StreamlitBadTimeStringError` in `lib/streamlit/errors.py` | Same exception as `ttl`. |
| Unsupported type | `StreamlitInvalidParameterTypeError` / custom `StreamlitAPIException` | Prefer a **custom `StreamlitAPIException`** for int/float so the message points at `True` or `"300ms"` (Principle 23 / spec). |
| Form callback vs silent no-op | `lib/streamlit/elements/lib/policies.py` `check_callback_rules` vs form widget rerun deferral | Live is a timing flag: silent no-op in forms. Do not raise. |
| `on_change="ignore"` | `text_widgets.py` sets `text_input_proto.ignore_rerun = True`; frontend `updateWidgetMgrState` passes `triggerRerun: false` | Live commits reuse this path. No backend change for ignore. |
| Query-param bind | `text_input_proto.query_param_key`; frontend `maybeSyncValueToUrl` already uses `history.replaceState` | Live commits are still `fromUser: true`, so URL sync already does replacement. |
| Widget ID tests | `lib/tests/streamlit/elements/text_input_test.py` (`test_falsy_validate_preserves_backwards_compatible_id`); `lib/tests/streamlit/runtime/state/widgets_test.py` | Mirror validate: delete `live` from `expected_sig` when the widget is called without it. |

### Proto

| Pattern | Path | What to copy |
| --- | --- | --- |
| Optional proto fields that must distinguish unset vs zero | `proto/streamlit/proto/TextInput.proto` `optional string validate_regex`, `optional string query_param_key` | Use **`optional uint32`** so unset (off) ≠ `0` (immediate). |
| Field numbering | `TextInput.proto` `// Next: 19` | New field is `19`. |
| `ignore_rerun` bool | field 18 | Live is **not** a second ignore flag; delay presence is the on/off signal. |

`WidgetStates.proto` / `string_value` do not change. Live commits are still ordinary string widget state.

### Frontend

| Pattern | Path | What to copy |
| --- | --- | --- |
| Dirty / commit on blur, Enter, search-clear | `frontend/lib/src/components/widgets/TextInput/TextInput.tsx` | Keep these paths. Live adds a timer that calls the **same** `tryCommitOutsideForm`. |
| `useOnInputChange` | `frontend/lib/src/hooks/useOnInputChange.ts` | Marks dirty, applies `max_chars`, stages into WSM only inside forms. Do **not** teach this hook to live-commit (shared with text_area conceptually; live is text_input-only). |
| `useUpdateUiValue` | `frontend/lib/src/hooks/useUpdateUiValue.ts` | Skips proto→UI overwrite while `dirty`. Necessary but **not sufficient** after a live commit clears `dirty`. |
| `useBasicWidgetState` `setValue` effect | `frontend/lib/src/hooks/useBasicWidgetState.ts` | Applies backend `set_value` into WSM even while the user is editing. Must be gated for live (see §5). |
| Debounce with cancel + flush | `frontend/lib/src/hooks/useDebouncedCallback.ts` (+ `useTimeout.tsx`) | Use this, not `debounce()` in `utils.ts` (no cancel/flush). Tests already use `vi.useFakeTimers()`. |
| IME-aware Enter | `frontend/lib/src/util/inputUtils.ts` `isEnterKeyPressed` | Already ignores Enter during composition. Add `onCompositionStart` / `onCompositionEnd` for the live timer. |
| Input instructions | `frontend/lib/src/components/shared/InputInstructions/InputInstructions.tsx` | Hide Enter hint by passing `allowEnterToSubmit={false}` when live && !inForm. Char-count is independent. |
| Query param history replacement | `frontend/lib/src/WidgetStateManager.ts` `maybeSyncValueToUrl` (~1483–1503) | Already `replaceState`. Live + ignore still `fromUser: true`. |
| React identity / caret | `ElementNodeRenderer.tsx` `key={textInputProto.id}` | Stable `element.id` keeps the DOM input mounted. Do not remount, do not call `focus()`, do not set `selectionStart`. |
| `setStringValue` / rerun | `WidgetStateManager.ts` | `triggerRerun` defaults to `fromUser`; `ignore_rerun` already overrides. Forms ignore `triggerRerun`. |

### Tests / skills

| Pattern | Path | What to copy |
| --- | --- | --- |
| Python marshalling + identity | `lib/tests/streamlit/elements/text_input_test.py` | New tests beside validate/ignore_rerun. |
| Typing tests | `lib/tests/streamlit/typing/text_input_types.py` | `assert_type(..., live=True)` / `live="300ms"`. |
| AppTest | same file `test_text_input_interaction` | AppTest commits immediately via `.input()`; no debounce simulation needed. |
| Frontend unit tests | `TextInput.test.tsx` | Fake timers; follow ignore-rerun and search-clear tests. |
| E2E | `e2e_playwright/st_text_input.py` + `_test.py` | Extend existing files. Prefer `wait_until` / `wait_for_app_run`. No Playwright `page.clock` (none in repo; would fight heartbeats). |
| Bundled skill | `lib/streamlit/.agents/skills/developing-with-streamlit/` | Brief mention in performance / best-practices (easy to misuse). Do **not** expand `api-reference.md` with the parameter. |

---

## 3. Files to create or modify

### Proto

- Modify `proto/streamlit/proto/TextInput.proto`
- Generated (via `make protobuf`, do not hand-edit):
  - `lib/streamlit/proto/TextInput_pb2.py` / `.pyi`
  - `frontend/protobuf/` generated JS/TS

### Backend

- Modify `lib/streamlit/elements/widgets/text_widgets.py`
  - Public `text_input` overloads + implementation + `_text_input`
  - New `_parse_text_input_live`
  - Docstring `live` parameter + live-search example
- No change to `WidgetStates.proto`, session state, or form policy helpers
- No `lib/streamlit/__init__.py` change (`text_input` already exported)

### Frontend

- Modify `frontend/lib/src/components/widgets/TextInput/TextInput.tsx`
- Modify `frontend/lib/src/hooks/useBasicWidgetState.ts` (optional `shouldApplyIncomingValue` gate)
- Tests: `TextInput.test.tsx`; possibly `useBasicWidgetState` tests if the hook change is non-trivial
- Do **not** change `useOnInputChange` unless a tiny `onAcceptedChange` callback is cleaner than wrapping `onChange` in TextInput (prefer wrapping in TextInput to keep the shared hook form-only)

### Tests

- Modify `lib/tests/streamlit/elements/text_input_test.py`
- Modify `lib/tests/streamlit/typing/text_input_types.py`
- Modify `lib/tests/streamlit/runtime/state/widgets_test.py` (drop `live` from expected ID kwargs when unset, same as `validate`)
- Modify `e2e_playwright/st_text_input.py` and `e2e_playwright/st_text_input_test.py`
- `lib/tests/streamlit/element_mocks.py` — no change (default `live=False`)

### Skills (user-facing)

- Modify `lib/streamlit/.agents/skills/developing-with-streamlit/references/performance.md` — live search belongs in a `@st.fragment`; warn that `live="0ms"` / short delays can hammer the server
- Modify `lib/streamlit/.agents/skills/developing-with-streamlit/references/best-practices.md` — the current "search in a form" example stays valid; add a short live-search alternative (`type="search", live=True` inside a fragment)
- Do **not** change the one-line `st.text_input` blurb in `references/api-reference.md` (policy: no specific parameters)
- Do **not** add a new reference page

### Docs in library docstring

- `text_input` Numpydoc in `text_widgets.py` (user docs are generated from this)

### Not in scope

- `st.text_area`, other widgets, `timedelta` values, throttle, silent running/stale UI, `aria-live` for result regions, tech-spec markdown in `specs/`

---

## 4. Key decisions and trade-offs

### 4.1 Protobuf encoding of delay (chosen)

```protobuf
// Unset = live off (default). 0 = commit on every accepted change.
// Positive = debounce delay in milliseconds (True → 300).
optional uint32 live_delay_ms = 19;
// Next: 20
```

**Why optional uint32, not bool + delay, not non-optional uint32, not float seconds:**

- Unset vs `0` must be distinct (`False` vs `"0ms"`). Non-optional proto3 uint32 defaults to 0 and cannot express "off".
- Milliseconds match the product default (300ms) and avoid float seconds on the wire (`AutoRerun.interval` is float seconds for fragment timers; that API treats numbers as seconds, which `live` deliberately does not).
- A separate `bool live` is redundant: presence of `live_delay_ms` **is** the on switch.
- `sint32` sentinel `-1` for off is uglier than proto3 optional presence.

**Backend mapping:**

| Python `live` | Proto |
| --- | --- |
| omitted / `False` | field unset (`HasField("live_delay_ms")` is false) |
| `True` | `live_delay_ms = 300` |
| `"500ms"` / `"0.5s"` | `live_delay_ms = 500` |
| `"0ms"` / `"0s"` / `"0"` | `live_delay_ms = 0` |

**Frontend:** after `make protobuf`, confirm generated TS preserves presence (`liveDelayMs === undefined` when unset, `=== 0` when immediate). Gate with `element.liveDelayMs !== undefined` (not truthiness). If the generator collapses unset to `0`, add a companion `bool live = 20` — only as a fallback; optional uint32 is expected to work like `optional string validate_regex`.

### 4.2 Python validation function (chosen)

Add `_parse_text_input_live` in `text_widgets.py` (module-private, next to `_parse_text_input_validate`):

```python
_DEFAULT_LIVE_DELAY_MS: Final = 300
_UINT32_MAX: Final = 2**32 - 1

def _parse_text_input_live(live: object) -> int | None:
    """Return debounce delay in milliseconds, or None if live is off.

    None → do not set the proto field (identity-neutral default).
    0 → commit on every accepted user-originated change.
    """
    if live is False:
        return None
    if live is True:
        return _DEFAULT_LIVE_DELAY_MS

    # bool is a subclass of int — True/False must be handled before this.
    if isinstance(live, (int, float)) or isinstance(live, timedelta):
        raise StreamlitAPIException(
            "The `live` parameter does not accept a number or "
            "`datetime.timedelta`. Use `True` for a 300ms pause, "
            "or a duration string like `'300ms'` or `'0.5s'`. "
            "`live=300` is not milliseconds (and `live=0.3` is not "
            "seconds); duration units must be explicit."
        )

    if not isinstance(live, str):
        raise StreamlitInvalidParameterTypeError(
            "live",
            type(live).__name__,
            ["bool", "str"],
        )

    seconds = time_to_seconds(live, coerce_none_to_inf=False)
    # time_to_seconds(str) either returns float or raises StreamlitBadTimeStringError.
    if seconds < 0:
        raise StreamlitAPIException(
            "The `live` parameter cannot be a negative duration. "
            "Got: `{live}`.".replace("{live}", live)
        )

    delay_ms = int(round(seconds * 1000.0))
    if delay_ms < 0:  # pragma: no cover - defensive
        delay_ms = 0
    if delay_ms > _UINT32_MAX:
        raise StreamlitAPIException(
            "The `live` duration is too large. Maximum is about 49 days."
        )
    return delay_ms
```

Call this **before** identity hashing and proto fill. `True is` / `False is` checks are mandatory so `isinstance(True, int)` never accepts `live=True` as a bare number.

Sub-millisecond strings (`"1us"`) round to `0` and behave like `"0ms"`. That is acceptable.

### 4.3 Identity hashing (chosen)

Copy the validate pattern:

```python
live_delay_ms = _parse_text_input_live(live)
live_identity_kwarg = {"live": live_delay_ms} if live_delay_ms is not None else {}

element_id = compute_and_register_element_id(
    "text_input",
    user_key=key,
    key_as_main_identity={"max_chars", "validate"},  # unchanged — no "live"
    ...
    **validate_identity_kwarg,
    **live_identity_kwarg,
)
```

- Omitted / `False` → no `live` key → **byte-for-byte same ID** as today's unkeyed widgets.
- Non-default hashed as **normalized milliseconds**, so `live=True` and `live="300ms"` share identity (same behavior). `live="500ms"` is a different widget.
- **Keyed** widgets: `live` is not in `key_as_main_identity`, so enabling live on an existing keyed input does not reset its value (like `help` / `on_change`). Unkeyed widgets still reset when live is toggled, which satisfies the spec's "may be part of identity".

`widgets_test.py` `test_widget_id_computation` must `del expected_sig["live"]` for `st.text_input`, same as `validate`.

Add `test_falsy_live_preserves_backwards_compatible_id` analogous to the validate test (absent and `False`). Do **not** treat `"0ms"` as identity-neutral — it is a real live mode.

### 4.4 Debounce timer placement (chosen)

**Place the timer in `TextInput.tsx`**, not in `useOnInputChange` or `WidgetStateManager`.

- Live is text-input-only; `useOnInputChange` is the shared keystroke helper (forms + max_chars) and must keep committing on every keystroke **inside forms** (issue #7101).
- Blur / Enter / search-clear already know how to commit; the timer should call that same function.
- `useDebouncedCallback(callback, delayMs)` already has `cancel` + `flush`. **Prefer `cancel` on blur/Enter/clear**, then the existing immediate commit path — that avoids double-commit (flush + tryCommit).

Sketch:

```tsx
const isLive = element.liveDelayMs !== undefined
const liveDelayMs = element.liveDelayMs ?? 0
const liveEnabled = isLive && !inForm

const { debouncedCallback: scheduleLiveCommit, cancel: cancelLiveCommit } =
  useDebouncedCallback(() => {
    tryCommitOutsideForm()
  }, liveDelayMs)

// on accepted user change (after max_chars gate, not during IME, liveEnabled):
if (liveDelayMs === 0) {
  // Commit the event value, not closed-over uiValue (setState is async).
  tryCommitValue(eventValue)
} else {
  scheduleLiveCommit()
}

// handleBlur / handleKeyDown Enter / handleClear (outside form):
cancelLiveCommit()
// then existing tryCommitOutsideForm / handleClear
```

**Delay 0:** do not rely on `setTimeout(0)` racing React's re-render. Commit the **event's** `newValue` synchronously. Refactor `commitWidgetValue` / `tryCommitOutsideForm` to take an explicit `string | null` (defaulting to current `uiValue` for blur/Enter).

**Do not start the timer** from `useUpdateUiValue` / proto `setValue` (programmatic writes).

### 4.5 IME (chosen)

There is no composition handling on TextInput today except Enter (`isEnterKeyPressed` skips `isComposing`).

Add:

```tsx
const isComposingRef = useRef(false)

onCompositionStart → isComposingRef.current = true; cancelLiveCommit()
onCompositionEnd → isComposingRef.current = false; if liveEnabled: schedule (or immediate if 0ms)
onChange → if isComposingRef.current: update uiValue/dirty only; do not schedule
```

Local `uiValue` **should** update during composition (IME preview). Only the **rerun timer** is suspended.

Some browsers fire `input` after `compositionend`. Scheduling on both is OK for debounce (reset). For `0ms`, `tryCommitValue` must be idempotent when `dirty` is already false and the value equals the last commit (existing `tryCommitOutsideForm` returns early when `!dirty` — after the first commit, the trailing `input` is a no-op if we set dirty false). If the trailing `input` runs first and compositionend second, still one commit.

Enter during IME already does not submit (existing helper).

### 4.6 Dirty / stale overwrite (chosen)

Today:

1. Live commit sets `dirty=false` and writes WSM.
2. User types more (`dirty=true`, newer `uiValue`). `useUpdateUiValue` protects the **input**.
3. A **slower older rerun** arrives with `set_value=true` and the old string.
4. `useBasicWidgetState`'s setValue effect writes that old string into **WSM** (`fromUser: false`, no rerun) even while dirty.
5. The next unrelated widget rerun would send the stale WSM value. With `live="0ms"` this is common (commit A in flight, commit B applied, echo of A clobbers WSM).

`useUpdateUiValue` alone is not enough.

**Chosen fix:** add an optional predicate to `useBasicWidgetState`:

```ts
shouldApplyIncomingValue?: (incoming: T) => boolean
```

In the `element.setValue` effect:

```ts
if (!element.setValue) return
element.setValue = false
const incoming = getCurrStateFromProto(element)
if (shouldApplyIncomingValue && !shouldApplyIncomingValue(incoming)) return
setNextValueWithSource({ value: incoming, fromUser: false })
```

TextInput:

```ts
shouldApplyIncomingValue: incoming => {
  if (dirty) return false
  if (focused && incoming !== uiValue) return false
  return true
}
```

- Uncommitted keystrokes: dirty → skip.
- Focused after a live commit (`dirty=false`) while a stale echo arrives with a different string → skip.
- Echo of the latest commit (`incoming === uiValue`) → apply (no caret jump).
- Script `session_state` write while **not** focused → apply.
- Script write while focused: user's in-progress text wins until blur (acceptable; spec privileges the editor).

Do not call `input.focus()` or restore selection; rely on `key={textInputProto.id}` plus not changing the controlled `value` while dirty/focused-with-mismatch.

If the widget is disabled, rekeyed, or removed during the rerun, caret loss is allowed (spec).

### 4.7 Forms, ignore, bind, validate (no extra machinery)

| Case | Behavior from existing code + live timer |
| --- | --- |
| Form | `liveEnabled = isLive && !inForm`. No timer. `useOnInputChange` still stages keystrokes into form WSM. |
| `on_change="ignore"` | Same `tryCommitOutsideForm` → `updateWidgetMgrState` already passes `triggerRerun: false`. |
| `bind="query-params"` | `setStringValue` → `maybeSyncValueToUrl` on `fromUser: true`, including ignore. Already `replaceState`. |
| `validate` | `tryCommitOutsideForm` → `validateBeforeCommit`. Invalid: error UI, no WSM write, no rerun. Timer may fire again after the next pause. Empty bypasses. |
| Search-clear | Existing `handleClear` commits `""` immediately (empty bypasses validation). Add `cancelLiveCommit()` first. |

### 4.8 Input instructions

```ts
const allowEnterToSubmit = inForm
  ? widgetMgr.allowFormEnterToSubmit(formId)
  : dirty && !isLive
```

Enter still commits when live (existing keydown); only the hint is hidden.

---

## 5. Implementation steps (order from `wiki/new-feature-guide.md`)

### Step 1 — Protobuf

1. Add `optional uint32 live_delay_ms = 19` to `TextInput.proto`.
2. Run `make protobuf`.
3. Confirm Python `HasField("live_delay_ms")` and TS `liveDelayMs?: number` distinguish unset vs `0`.

### Step 2 — Backend

1. Add `_parse_text_input_live` (exact behavior in §4.2).
2. Add `live: str | bool = False` to both overloads, `text_input`, and `_text_input` (keyword-only, after `validate`).
3. Parse `live` immediately after `validate_on_change_mode` / type checks (fail fast before widget registration).
4. Identity: spread `live_identity_kwarg` only when `live_delay_ms is not None`.
5. If `live_delay_ms is not None`: `text_input_proto.live_delay_ms = live_delay_ms`.
6. Docstring: parameter bullets for `False` / `True` / duration / `"0ms"`; notes that forms ignore it, `on_change="ignore"` still wins, prefer a fragment, identity-neutral default; add a live-search example (`type="search", live=True`).
7. Update `on_change` / `bind` docstring lines that say commits happen only on Enter/blur/search-clear — mention live pauses when `live` is set.

### Step 3 — Python unit tests

Run: `uv run pytest lib/tests/streamlit/elements/text_input_test.py lib/tests/streamlit/runtime/state/widgets_test.py`

See §6.1.

### Step 4 — Frontend

1. `useBasicWidgetState`: optional `shouldApplyIncomingValue` (default: always apply). Consume `setValue` even when skipping.
2. `TextInput.tsx`:
   - Derive `isLive` / `liveEnabled`
   - `useDebouncedCallback` + composition handlers
   - Wrap `onChange` for live schedule / 0ms commit
   - `cancelLiveCommit` on blur, Enter, search-clear, unmount (hook already clears on unmount)
   - Hide Enter instructions when live && !inForm
   - Pass `shouldApplyIncomingValue` as above
3. No `ElementNodeRenderer` change (proto already flows through).

### Step 5 — Vitest

Run from `frontend/`:  
`yarn test lib/src/components/widgets/TextInput/TextInput.test.tsx`

Use `vi.useFakeTimers()` + `userEvent` with `{ advanceTimers: vi.advanceTimersByTime }` (or `userEvent.setup({ advanceTimers: ... })`). Follow `useDebouncedCallback.test.ts`.

### Step 6 — E2E

Add widgets to `e2e_playwright/st_text_input.py` (live default, custom delay, `0ms`, form no-op, ignore+live, validate+live, bind+live, fragment).  
Tests in `st_text_input_test.py`.

Run: `make run-e2e-test e2e_playwright/st_text_input_test.py`  
(If frontend changed: `make frontend-fast` first.)

Do **not** mock the browser clock. For "must not rerun yet", use `live="1s"`, type, assert markdown still shows the old value, then `wait_until` it updates. For immediate mode, use `live="0ms"` and `wait_for_app_run`. For default 300ms, type then `wait_for_app_run` / `wait_until`.

If existing tests assert text-input counts, update them.

### Step 7 — Bundled skill

Short additions only (see §3). `live` is new, easy to misuse (rerun storms), and missing from training data — that earns a brief mention in existing performance/best-practices sections, not a new page.

### Step 8 — Autofix and check

```
make autofix
make check
```

---

## 6. Test strategy

### 6.1 Python unit tests (`text_input_test.py`)

Marshalling:

- default / omitted → `not HasField("live_delay_ms")`
- `live=False` → unset
- `live=True` → `live_delay_ms == 300`
- `"300ms"`, `"0.5s"`, `"1s"` → expected ms
- `"0ms"`, `"0s"`, `"0"` → `HasField` and value `0`
- password + `live=True` still sets delay (no error)
- form + `live=True` still **sets the proto field** (frontend no-ops; backend does not need `form_id` to strip it — keeps server logic simple). Document this: silent no-op is frontend-only, matching how forms already ignore widget-level reruns.

Errors:

- `live=300`, `live=0.3`, `live=0` → `StreamlitAPIException` (message mentions `True` / `"300ms"`)
- `live=timedelta(milliseconds=300)` → `StreamlitAPIException`
- `live="-1s"`, `live="-1ms"` → `StreamlitAPIException` (not BadTimeStringError)
- `live="soon"`, `live=""` → `StreamlitBadTimeStringError`
- `live=None` → `StreamlitInvalidParameterTypeError`

Identity:

- omitted and `False` match a reconstructed ID **without** a `live` kwarg (upgrade-safe), including keyed widgets
- `True` vs `"300ms"` same ID (normalized ms)
- `"500ms"` ≠ `True`
- `"0ms"` ≠ `False`
- keyed widget: changing `live` does **not** change ID (`key_as_main_identity` unchanged)
- unkeyed: `live=True` vs omitted → different IDs

`widgets_test.py`: `del expected_sig["live"]` for text_input.

Typing tests: `live=True`, `live=False`, `live="300ms"` still return `str` / `str | None` from the value overloads.

AppTest: no debounce; existing `.input("Foo").run()` remains valid. Optional: script with `live=True` still round-trips `.input()`.

### 6.2 Frontend unit tests (`TextInput.test.tsx`)

Use fake timers. Cover:

| Spec edge | Test |
| --- | --- |
| Default (no live) | Typing does not call `setStringValue` until blur/Enter (existing) |
| `liveDelayMs: 300` | Type "abc" quickly → no commit; advance 299ms → still none; 1ms more → one commit `"abc"` |
| Timer reset | Type, advance 200ms, type again, advance 300ms → one commit of final value |
| `liveDelayMs: 0` | Each accepted change commits (assert call count / last value) |
| Blur / Enter / search-clear flush | Type, do not wait full delay, blur → immediate commit; timer must not fire a second commit |
| Form + liveDelayMs | Keystrokes still only stage via form path; timer does not `sendRerunBackMsg` |
| `ignoreRerun` + live | After delay, `setStringValue` with `triggerRerun: false`; `sendRerunBackMsg` not called |
| `validate` + live | Invalid value after delay: no `setStringValue`, error icon shown; valid value commits |
| Empty + validate + live | Empty commits (bypass) |
| `maxChars` | Over-limit keystroke does not schedule (existing early return) |
| IME | `compositionstart` → type → advance timers → no commit; `compositionend` then delay → commit |
| Instructions | Live + dirty + focused → no "Press Enter to apply"; with `maxChars` still shows `n/max` |
| Search-clear | Click clear cancels timer and commits `""` once |
| Stale overwrite | Focused, live commit, then apply proto `setValue` with older string while dirty/focused → input value unchanged |
| Password | live works (no special case) |

Keep existing ignore-rerun and search-clear tests passing.

If `shouldApplyIncomingValue` is added, a small hook test that skipped incoming values do not call `updateWidgetMgrState`.

### 6.3 E2E (`st_text_input.py` / `_test.py`)

Add labeled widgets (do not break snapshots that count inputs — update counts). Suggested widgets:

- `live=True` + `st.write` of value + rerun counter (or markdown of the query)
- `live="1s"` for the "no rerun yet" assertion
- `live="0ms"`
- `live=True` inside `st.form` (value only appears after submit)
- `live=True, on_change="ignore"` + a button to trigger the next rerun
- `live=True, validate=r"^[a-z]+$"`
- `live=True, type="search", bind="query-params"`
- `@st.fragment` wrapping `live=True` (fragment rerun does not increment a main-app counter)

Scenarios (aggregate where possible):

1. **Default live:** type into `live=True`, `wait_until` markdown shows the typed string without pressing Enter; rerun counter increments.
2. **Debounce quiet:** `live="1s"`, type, immediately assert markdown still old; then wait until it updates once (not per keystroke).
3. **Zero delay:** `live="0ms"`, type one char, `wait_for_app_run`, markdown updated.
4. **Enter flushes:** `live="1s"`, type, press Enter before 1s, value applies immediately.
5. **Search-clear flushes:** search + live, type, click clear, empty value applies without waiting.
6. **Form no-op:** type in form live input, assert app markdown unchanged until submit.
7. **ignore:** live+ignore, type and wait; rerun counter unchanged; URL (if bound) or later button click shows staged value.
8. **validate:** type invalid, wait; no markdown update; type valid, wait; updates.
9. **bind:** live search bound to query params; after pause URL contains value; `history.length` does not grow per pause (replace, not push). If history length is flaky, assert `window.location.search` and that Back does not walk partial queries (optional).
10. **Fragment:** typing live input inside fragment does not increment a counter **outside** the fragment.
11. **Focus:** after a live rerun, the input is still focused (`to_be_focused`) and caret is not forced to 0 (type extra chars at the end still append).
12. **Instructions:** focused live input does not show "Press Enter to apply".
13. **Identity (keyed):** keyed `live=True` widget keeps value across a label change (existing keyed identity test style).

IME e2e: optional; frontend unit tests are the reliable IME coverage (`st_data_editor_editing_test.py` is the only e2e that synthesizes `isComposing`). Skip a full CJK e2e unless we can do it without flakiness.

Negative durations / bad types are Python-only (exception screenshots not required).

### 6.4 What not to test in E2E

- Every duration string format (`"300ms"` vs `"0.5s"`) — unit tests.
- `timedelta` / int rejection — unit tests.
- Proto field presence — unit tests.
- Heartbeat / Running-status flicker — out of spec.

---

## 7. Mental model (end-to-end)

```
User types
  → useOnInputChange: max_chars gate, set dirty, set uiValue
  → if liveEnabled && !composing:
        delay 0 → tryCommitValue(newValue)
        delay >0 → reset debounce timer
  → timer fires / blur / Enter / search-clear
        → validateBeforeCommit
        → setStringValue (triggerRerun false if ignore_rerun)
        → maybeSyncValueToUrl (replaceState)
        → scheduleFlush → BackMsg widget_states.string_value
  → ScriptRunner rerun (app or fragment)
        → on_change callback
        → text_input() returns new string
  → ForwardMsg delta (same element.id)
        → shouldApplyIncomingValue skips stale/focused mismatch
        → React keeps the same keyed <TextInput> → caret preserved
```

---

## 8. Risks and follow-ups

- **Rerun storms** with `"0ms"` or very short delays: docstring + skill warning; authors should use fragments. No server-side rate limit in v1.
- **`useBasicWidgetState` change** affects every widget that uses the hook. Default predicate is apply-always; only TextInput passes a gate. Add a unit test on the hook.
- **Proto presence in protobufjs:** verify immediately after `make protobuf`. Fallback: extra `bool live`.
- **`live=True` vs `"300ms"` identity:** hashing normalized ms is the friendlier choice; if reviewers want raw-value hashing, IDs would churn when rewriting `True` as `"300ms"`.
- **text_area:** leave a one-line comment in `_parse_text_input_live` or the proto field that this is text_input-only for now — do not add dead API on text_area.
