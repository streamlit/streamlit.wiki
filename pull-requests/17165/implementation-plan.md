# Implementation plan: `required` on `st.date_input`

**Scope:** `st.date_input` only. Do not add `required` to `st.time_input` or `st.datetime_input` in this PR.

**Governing spec:** `specs/2026-08-18-required-widgets/product-spec.md` (date_input slice).

**Templates (already on develop):**

- [PR #16956](https://github.com/streamlit/streamlit/pull/16956) — `required` on `st.text_input` (label marker, form validators, leftover chrome).
- [PR #17023](https://github.com/streamlit/streamlit/pull/17023) — `required` on `st.number_input` (closest analog: None-empty typed widget with clear X). **Follow this PR first.**

Agent-wiki plans for those PRs were not present in this checkout (`agent-wiki/pull-requests/16956/` and `17023/` are missing). File lists below come from `gh pr diff --name-only`.

---

## 1. Feature requirements (date_input only)

Add keyword-only `required: bool = False` to `st.date_input`.

`required=True` means: **the committed value must be non-empty.** The command stays non-blocking. The widget still returns its empty default until the user provides input. What `required` prevents is a later empty commit and an empty form submit.

### Emptiness

| Mode | Empty | Non-empty |
| --- | --- | --- |
| Single | `None` (wire: `[]`) | a `date` (wire: one ISO string) |
| Range | `()`, a missing bound, or a one-element `tuple[date]` (wire: `[]` or a 1-element string array) | a complete `(start, end)` (wire: two ISO strings) |

When `required=False`, today's partial-range commit is **unchanged**.

### Typed-widget commit rules

Empty UI while editing is allowed; empty *commit* is not.

| Moment | Empty + `required=True` | Result |
| --- | --- | --- |
| Initial render of empty required | Yes | No error. Return empty default. |
| Unedited empty blur (`dirty === false`) | Yes | No error. |
| Dirty empty commit outside a form (blur / picker close / clear / paste-empty) | Yes | Show `This field is required.` **No rerun.** Last accepted value kept in WidgetStateManager / backend. Keep `dirty` so a sibling rerun does not snap the field. |
| Incomplete range while picker is open | Yes (incomplete is empty) | Local UI only. **No error. No commit.** |
| Re-edit complete range down to one bound | Yes | Must **not** send the previous `(start, end)`. Must **not** send the one-element range either when `required=True`. |
| Inside a form, blur / picker close | Yes | Stage without required check (`skipRequired`). No error yet. |
| Form submit with any required field empty | Yes | Abort submit (no rerun, no `clear_on_submit`). Every failing field shows the error. Do **not** disable the submit button. |
| Successful non-empty commit | No | Follow existing `on_change` (`"rerun"`, callable, or `"ignore"`). |

### Defaults, identity, types, chrome

- `required=True` does **not** change defaults. `st.date_input()` still starts at today unless `value=None`. Empty required: `st.date_input("D", value=None, required=True)` (single) or `st.date_input("D", value=[], required=True)` (range).
- Return types do **not** narrow. `value=None, required=True` stays `date | None`. Range stays `DateWidgetRangeReturn`.
- Visible labels get muted `(required)` via existing `WidgetLabel`. Hidden/collapsed labels omit the marker; keep `aria-required`.
- Error chrome: reuse date_input's existing invalid-input treatment (red field, `stDateInputError` tooltip, visually hidden `role="alert"`). Copy exactly `This field is required.` (with period). Required takes precedence over min/max copy when the value is empty.
- `aria-required="true"` when required; `aria-invalid` + `aria-describedby` while the error is shown.
- Identity: hash `required` when unkeyed; omit from keyed identity (`key_as_main_identity` stays `{"format"}` — do **not** add `required` to that set).
- Client-side only. Docstring note matches `st.number_input` / `st.text_input` (browser-bypass).
- Hide the None-default clear X when `required=True`. Keyboard emptying stays.
- Leftover required chrome must clear if `required` is turned off or the field is filled programmatically (`setValue`).
- Compose with existing `on_change="ignore"` and `bind="query-params"`. Do not regress them. This PR does **not** add ignore plumbing (already shipped).

---

## 2. Existing patterns to copy

### Backend (`st.number_input` / `st.text_input`)

| Piece | Where | What to copy |
| --- | --- | --- |
| Keyword-only param on every overload + implementation | `number_input.py` (`required: bool = False` after `disabled`) | Same placement on all three `date_input` overloads and `_date_input`. |
| Docstring | `number_input.py` `required : bool` (lines ~504–522) | Same structure; swap number-specific default sentence for date_input's today / `value=None` / range emptiness. Include the browser-bypass `.. note::`. Do **not** mention `validate` (date_input has none). Do **not** document `on_change="ignore"` composition (spec checklist). |
| Proto field | `NumberInput.proto` field 27: `bool required = 27;` with comment `If true, empty (None) values cannot be committed (client-side).` | `DateInput.proto` field **16**. |
| Identity | `number_input.py` passes `required=required` into `compute_and_register_element_id`; `text_input` uses `key_as_main_identity={"max_chars", "validate"}` and explicitly does **not** put `required` on the allowlist. | date_input already uses `key_as_main_identity={"format"}`. Pass `required=required` as a kwarg (hashed when unkeyed). Do **not** add `"required"` to the `{"format"}` set. |
| Marshalling | `number_input_proto.required = required` | `date_input_proto.required = required` |
| Metrics | `@gather_metrics("date_input")` already wraps the public method. Keyword-only kwargs are recorded automatically in `_get_command_telemetry` (`for kwarg, kwarg_value in kwargs.items()`), with bool metadata `val:True` / `val:False`. No extra metrics hook. Command name stays `"date_input"`. | No code change beyond adding the param. |
| Tests | `number_input_test.py`: proto default false; parametrize proto field; unkeyed ID changes; keyed ID stable. `number_input_types.py`: `required=True` does not narrow. | Mirror on date_input, including a keyed-identity test that `required` is **not** in the format allowlist. |

### Frontend (`NumberInput.tsx` is the template)

Copy these names/behaviors from `frontend/lib/src/components/widgets/NumberInput/NumberInput.tsx`:

- `REQUIRED_FIELD_MESSAGE = "This field is required."`
- `hasRequiredError` sticky flag + render-time mask:
  ```ts
  const requiredError =
    element.required && hasRequiredError && isRequiredEmpty(...)
      ? REQUIRED_FIELD_MESSAGE
      : null
  if (hasRequiredError && (!element.required || !isRequiredEmpty(...))) {
    setHasRequiredError(false)
  }
  const displayedError = requiredError ?? rangeError
  ```
- `commitValue({ value, fromUser, skipRequired = false })` — required check **before** min/max. Return `false` without writing. `skipRequired` stages empty in-form so submit-time validators can still paint.
- `clearable = defaultEmpty && !disabled && !element.required` — hides the X. Keyboard emptying stays. NumberInput also skips Escape-to-clear when `!clearable`; date_input has **no** Escape-to-clear (Escape closes the calendar). Do not add Escape-to-clear.
- Form: `formSubmitValidatorRef` + `widgetMgr.addFormSubmitValidator(formId, id, validator)` while `inForm`. Run every validator (WidgetStateManager already does not short-circuit). Dirty → `commitValue` without skipRequired. Clean + required-empty → `setHasRequiredError(true); return false`.
- `WidgetLabel required={element.required}`.
- `aria-required={element.required ? true : undefined}`.
- `isInvalid` / `data-has-error` driven from `displayedError`.
- Visually hidden `role="alert"` already exists in Single/Range (`StyledVisuallyHidden`). Point `aria-describedby` at it while any error (range or required) is shown. Required copy must **not** go through the min/max markdown `**Error**:` wrapper — it is plain `This field is required.`
- Leftover chrome tests: required off; required off→on does not resurrect; programmatic `setValue` refill; fill-then-clear.
- `on_change="ignore"`: blocked empty must not call `setStringArrayValue` with `[]`, so the last ignore-pending value stays (`getStringArrayValue` unchanged, `triggerRerun` never fires).
- `bind="query-params"`: blocked empty must not write empty into the URL (do not call `setStringArrayValue`). Keep query-param `clearable: element.default.length === 0` independent of `required` (NumberInput does the same).

`WidgetLabel` already implements the `(required)` marker (`frontend/lib/src/components/widgets/BaseWidget/WidgetLabel.tsx`). Do not change it.

### Files changed in the inspiration PRs (for the analogous date_input set)

**#17023 (number_input):** proto, `number_input.py`, `number_input_test.py`, `number_input_types.py`, `NumberInput.tsx`, `NumberInput.test.tsx`, `st_number_input.py` / `_test.py` + snapshots, `session-state.md`.

**#16956 (text_input):** same shape, plus `WidgetLabel` (already landed). date_input does **not** need a `validate` pipeline.

---

## 3. Files to create or modify

No new production files required. Add tests in existing files. Optional small helper in `dateInputUtils.ts`.

### Proto

- `proto/streamlit/proto/DateInput.proto` — add `bool required = 16;` after `ignore_rerun = 15`. Comment: empty values cannot be committed (client-side). Update `// Next: 16` → `// Next: 17`.
- Run `make protobuf` (regenerates Python + TS protobufs; do not hand-edit generated files).

### Backend

- `lib/streamlit/elements/widgets/time_widgets.py`
  - Three `@overload`s of `date_input` + public `date_input` + `_date_input`: add `required: bool = False` in the keyword-only section (after `disabled`, before `label_visibility`, matching number_input).
  - Docstring `required : bool` (copy number_input; date-specific default / range emptiness).
  - `compute_and_register_element_id(..., required=required)` — keep `key_as_main_identity={"format"}`.
  - `date_input_proto.required = required`.
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/session-state.md` — extend the client-side constraints sentence from `` `required` (`st.text_input`, `st.number_input`) `` to include `st.date_input`.

Do **not** change `DateInputSerde`. Empty single → `None`, empty range → `()`, one-element range → `tuple[date]` stays. Required is client-side; AppTest can still set empty values.

Do **not** change `lib/streamlit/testing/v1/element_tree.py` (`DateInput` does not expose `required`; number_input didn't either).

### Frontend

- `frontend/lib/src/components/widgets/DateInput/dateInputUtils.ts` — add `REQUIRED_FIELD_MESSAGE` and `isRequiredEmptyDateValue(isoValues: string[], isRange: boolean): boolean`.
- `frontend/lib/src/components/widgets/DateInput/dateInputUtils.test.ts` — unit tests for the emptiness helper.
- `frontend/lib/src/components/widgets/DateInput/DateInput.tsx` — commit gate, form validator, dirty/leftover chrome, `WidgetLabel required`, `clearable` includes `!element.required`.
- `frontend/lib/src/components/widgets/DateInput/SingleDateInput.tsx` — `aria-required` / `isRequired` on `DateField`; distinguish required empty commit vs non-clearable revert; pass `required` (or `allowEmptyCommit`) so `allCleared && !clearable` does **not** revert when the widget is required-with-empty-default.
- `frontend/lib/src/components/widgets/DateInput/RangeDateInput.tsx` — same a11y; hide X via parent `clearable`; **defer incomplete commits when `required`** (the date-specific divergence).
- `frontend/lib/src/components/widgets/DateInput/DateInput.test.tsx` — required suite modeled on `NumberInput.test.tsx` `describe("required")`, plus range-specific cases.

### Tests / docs

- `lib/tests/streamlit/elements/date_input_test.py` — proto + identity (see §7).
- `lib/tests/streamlit/typing/date_input_types.py` — `required` does not narrow.
- `e2e_playwright/st_date_input.py` / `st_date_input_test.py` — widgets + `NUM_DATE_INPUTS` bump + snapshots.
- Snapshots (generated later): `st_date_input-required_marker`, `st_date_input-required_error` (and range variants if the error chrome differs).

### Out of scope (do not touch)

- `st.time_input`, `st.datetime_input`, `DateTimeInput.proto`, `TimeInput.proto`.
- `on_change="ignore"` plumbing (already present: `supported_modes=("rerun", "ignore")`, `ignore_rerun` proto field 15).
- Shared extraction of `REQUIRED_FIELD_MESSAGE` (NumberInput duplicated it; do the same or keep it in `dateInputUtils.ts` for DateInput tests).

---

## 4. Implementation steps (order)

Follow `wiki/new-feature-guide.md`: proto → backend → Python tests → frontend → Vitest → E2E → autofix → `make check`.

1. **Proto.** Add `bool required = 16` to `DateInput.proto`. `make protobuf`.
2. **Backend API.** Keyword-only `required` on overloads, `date_input`, `_date_input`. Pass into `compute_and_register_element_id`. Set `date_input_proto.required`. Docstring (number_input wording + date default / range emptiness + browser-bypass note).
3. **Python unit + typing tests.** Proto marshalling, unkeyed vs keyed identity, `assert_type` that return types do not narrow. Run `uv run pytest lib/tests/streamlit/elements/date_input_test.py` and `make python-types` (typing tests are not pytest).
4. **Emptiness helper.** `isRequiredEmptyDateValue` + tests in `dateInputUtils.test.ts`.
5. **DateInput.tsx commit gate.** This is the required-vs-range brain. Wrap writes through a `commitIsoValue` modeled on NumberInput `commitValue`. Register `addFormSubmitValidator` when `inForm`. Merge required error with existing min/max `error` state. `WidgetLabel required={element.required}`. `clearable = element.default.length === 0 && !disabled && !element.required`.
6. **SingleDateInput.** a11y props; **do not** fold required into the non-clearable revert path (see decision D2). Notify parent / call `onChange(null)` on dirty full-clear so the parent can paint the required error.
7. **RangeDateInput.** When `required`, stop calling `onChange([start])` on first calendar click / `handleAnchorSelect` / one-bound paste. Keep incomplete dates in `displayStart`/`displayEnd` while `isOpen`. On close/blur, call `onChange(pending)` even if length is 0 or 1 so the parent can gate. When `required=False`, keep today's one-element commits.
8. **Vitest.** Port NumberInput's required suite; add range cases (open-picker no commit, close-with-one-bound, re-edit complete range).
9. **E2E.** Add required widgets to `st_date_input.py`. Bump `NUM_DATE_INPUTS` (currently **30**). Copy `test_number_input_required_blocks_empty_commits_and_form_submits` + marker/error snapshots. `make run-e2e-test st_date_input_test.py`.
10. **Skill.** One-line update to `session-state.md`.
11. **`make autofix` then `make check`.**

---

## 5. Key decisions and trade-offs

### D1. Prefer NumberInput; isolate date-specific divergences

Reuse NumberInput's commit / skipRequired / form-validator / leftover-chrome / hide-X pattern. Date-only extra work is incomplete ranges, picker-open vs commit, and the two child components.

### D2. Do not reuse `clearable` as the required-empty commit policy

Today (`DateInput.tsx` ~139):

```ts
const clearable = element.default.length === 0 && !disabled
```

`SingleDateInput` close/blur (`SingleDateInput.tsx` ~240–253, ~352–358, ~563): **`allCleared && !clearable` reverts display to the last committed value and does not call `onChange`.**

If we set `clearable = defaultEmpty && !disabled && !required` (correct for hiding the X) **and leave that revert path as-is**, a required empty-default field would **revert on keyboard-clear** instead of showing `This field is required.` That is wrong.

Split the concepts:

| Flag | Meaning |
| --- | --- |
| `clearable` (X button) | `default.length === 0 && !disabled && !required` |
| Close/blur after full clear | If `required`: call `onChange(null)` / `onChange([])` so the parent can block + paint. If `!clearable && !required`: keep today's revert (non-empty default). If `clearable`: commit empty (today). |

NumberInput already splits these: `clearable` only hides the X / disables Escape; keyboard empty still goes through `commitValue`.

Date_input has **no** Escape-to-clear. Do not add one.

### D3. Incomplete range: defer commit only when `required=True`

**Evidence of today's behavior**

- Wire value is `string[]` ISO dates (`DateInput.tsx` `useBasicWidgetState`). Empty is `[]`.
- Python `DateInputSerde.deserialize` (`time_widgets.py` ~709–714): `[]` → `None` (single) or `()` (range); one element → `tuple[date]`; two → `(start, end)`.
- Range first click **commits immediately**: `RangeDateInput.handleAnchorSelect` and `handleCalendarChange` call `onChange([date])` (`RangeDateInput.tsx` ~584–599, ~721–731). Parent `handleRangeChange` writes that 1-element array (`DateInput.tsx` ~207–231).
- Frontend test: `"commits a one-element array after the first calendar click"` (`DateInput.test.tsx` ~1510–1546) expects `setStringArrayValue(..., ["2024-03-06"], ...)`.
- E2E: `test_handles_range_start_end_date_changes` (`st_date_input_test.py` ~314–327) asserts markdown `Value 5: (datetime.date(2019, 7, 10),)` **while the picker stays open**, then the second click completes the range.
- Closing/blurring a one-bound range also commits: close effect uses `compact([displayStart, displayEnd])` (`RangeDateInput.tsx` ~356–381, ~866–870).
- Re-editing a complete range down to one bound **already does not keep sending `(start, end)`** — it sends `[newStart]` (`DateInput.test.tsx` ~1706–1737). For `required=False` that is correct. For `required=True` sending `[newStart]` is an empty commit (one-element is empty) and would rerun with a partial range; **block that write**.

**When `required=False`:** do not change any of the above.

**When `required=True`:**

- While `isOpen`: keep incomplete dates in local `displayStart`/`displayEnd` only. Do **not** call `onChange`. No error.
- On picker close / field blur: pass pending `compact([...])` (length 0, 1, or 2) to the parent. Parent treats length ≠ 2 as empty.
- Inside a form, that close/blur uses `skipRequired` (stage `[]` into form pending, no error until submit). Staging `[]` rather than `[start]` keeps form pending aligned with “empty”.
- `selfCommittedAnchorRef` exists to ignore the echo of a first-click `[start]` write. When required defers that write, the echo path is unused for required widgets; leave it in place for `required=False`.

### D4. Required lives in `DateInput.tsx`, with small child hooks

Single and Range already share min/max error, formCommit, and `clearable` via the parent. Required commit, form validator, leftover chrome, and dirty/snap logic should live once in `DateInput.tsx`.

Children still need:

- `required` (or `isRequired`) for `aria-required` / DateField `isRequired`.
- The D2 close/blur behavior.
- Range: `deferIncompleteCommit={element.required}` (D3).

Do **not** register two form validators (one per child). One validator in the parent, reading pending ISO from child callbacks or refs.

Pass `error={displayedError}` as today so required and min/max share `data-has-error`, tooltip, and `role="alert"`. When both could apply, required wins (empty is not out-of-range).

### D5. Dirty / sibling-rerun snap

NumberInput keeps `dirty` so `formattedValue` is not reset from backend while a blocked empty commit is showing.

DateInput children sync with object identity (`if (prevValue !== value) setDisplayValue(value)` in `SingleDateInput.tsx` ~177–180). A sibling rerun can rebuild `CalendarDate` from the same ISO and snap an emptied required field back to the last accepted date.

Plan:

- Parent `dirty` flag: set `true` when display diverges from committed (child `onEdit`); set `false` on successful commit and form clear.
- Pass `suppressCommittedSync={dirty}` to children (skip parent→display sync while dirty).
- Incoming `setValue` (session_state / script) changes the committed ISO **without** our `setValueWithSource`: clear `dirty` and `hasRequiredError`, then allow sync (leftover refill).
- Sibling rerun with the same last-accepted ISO: `value` unchanged → dirty stays true → no snap.

Unedited empty blur already does not call `onChange` (pending equals committed). Do **not** set dirty on mere focus/open.

### D6. `skipRequired` form staging

Copy NumberInput: in-form blur/close calls `commitValue(..., skipRequired: true)` so empty is written to WidgetStateManager form pending **without** painting the required error. Submit runs the validator with `skipRequired: false`.

For range, stage `[]` (empty) when pending is incomplete, not a 1-element array. That matches “incomplete is empty” and avoids a one-element tuple sitting in form pending.

`handleFormCommit` / `handleRangeFormCommit` today write through `updateWidgetMgrState` and skip min/max-invalid values. Route them through the same `commitIsoValue` so required + skipRequired apply. `updateWidgetMgrState` already treats `[]` as valid (`every` on empty is true) (`DateInput.tsx` ~416–425).

### D7. Default today vs `value=None`

`_date_input` default is `value: DateValue = "today"` (`time_widgets.py` ~1678, ~1973). `_DateInputValues.from_raw_values` parses that to today's date. Proto `default` is a one-element ISO array, not `[]`.

`required=True` must not change that. Tests: `st.date_input("x", required=True)` still has a non-empty `default`; `st.date_input("x", value=None, required=True)` has `default == []`.

With a today default, `clearable` is already false (X hidden). Required is then mostly the label marker + `aria-required`, unless the user keyboard-empties: non-clearable revert still applies (D2, `!required` is false… wait: required + **non-empty** default: follow NumberInput “empty commit falls back to default”. DateInput today **reverts** without calling `onChange`. Keep that revert for non-empty defaults even when `required=True` — emptying a today-default field is not an empty commit of `None`; it restores today. NumberInput test: `"reverts to default when committing empty if default is set, even when required"`.

Required emptiness only bites when the **default is empty** (`value=None` or range `[]` / one-element default) or when a previously committed value is cleared on a clearable-without-required widget that is now required.

### D8. Min/max chrome vs required chrome

Date_input already has invalid-input UI: `validateDate` / `createDateErrorMessage` (`dateInputUtils.ts` ~223–274), `data-has-error`, `stDateInputError` tooltip, visually hidden alert (`SingleDateInput.tsx` ~613–644). **No form-submit validator exists today** — out-of-range is blocked at commit only.

Reuse that chrome. Required message is the plain spec string, not ``**Error**: Date set outside...``. `displayedError = requiredError ?? existingRangeError`.

Do not register a form validator only for min/max in this PR (out of scope). Register when `inForm` (like NumberInput always does) so required is checked; the validator can still return `true` when `!required` and there is no pending required-empty.

### D9. `on_change="ignore"` and `bind="query-params"`

Already implemented:

- Backend: `validate_on_change_mode(..., supported_modes=("rerun", "ignore"))`; `date_input_proto.ignore_rerun = True` (`time_widgets.py` ~1991–1994, ~2104–2105).
- Frontend: `updateWidgetMgrState` spreads `{ triggerRerun: false }` when `element.ignoreRerun` (`DateInput.tsx` ~430–433). Tests in `DateInput.test.tsx` `describe("on_change='ignore' mode")` (~3823+).
- Bind: `queryParamKey` proto field 14; `queryParamBinding` in `DateInput.tsx` ~94–101; `value_type="string_array_value"`; range `urlFormat: "repeated"`.

Blocked empty commit: **do not call** `setStringArrayValue`. That preserves ignore pending (`NumberInput.test.tsx` `"keeps the last accepted ignore pending value when a required empty commit is blocked"`) and does not write empty into the URL (`"does not write null on a blocked empty commit when queryParamKey is set"`).

Inside a form, ignore has no effect (form batches). Staging empty with `skipRequired` is the same as NumberInput.

### D10. Error string and a11y on DateField

React Aria `DateField` already gets `isInvalid={!!error}` and `aria-describedby={error ? errorId : undefined}`. Add `aria-required` / `isRequired={element.required}` on each `DateField` (both start and end in range mode). Prefer `isRequired` if RAC maps it to `aria-required`; otherwise set `aria-required={required ? true : undefined}` on the field/wrapper like NumberInput's `<StyledInputElement>`.

Range: both fields share one error id / one wrapper `data-has-error` (today). Keep that.

Hidden/collapsed labels: `WidgetLabel` already omits `(required)` when not visible. Children still pass `aria-label={label}` / `aria-label={`${label} start date`}`.

---

## 6. Research answers (file + behavior)

### 1. How does date_input commit? Empty/None? Clear button?

**Single** (`SingleDateInput.tsx`): two-layer state. Segment typing updates `displayValue` only (`handleFieldChange` ~389–397). Commits via `onChange` on calendar click (`handleCalendarChange` ~401–410), paste (`handlePaste` ~440–468), clear X (`handleClear` ~433–436), popover close (`useEffect` on `isOpen` ~219–257), and blur (`handleBlur` ~548–571). Parent `handleSingleChange` (`DateInput.tsx` ~166–180) writes `[]` for `null` or `[iso]` for a date, after min/max `validateDate`.

**Range** (`RangeDateInput.tsx`): same two-layer pattern with `displayStart`/`displayEnd`. Extra: first calendar click / `handleAnchorSelect` commits a **one-element** array immediately. Clear commits `[]` (`handleClear` ~734–740). Full keyboard clear on close also commits `[]` even for non-clearable widgets (`RangeDateInput.tsx` ~369–373 comment) — unlike single, which reverts.

**Empty/None:** proto `default: []` means empty (`time_widgets.py` ~2085–2089). Python return: single `None`, range `()`.

**Clear X:** `StyledClearButton` `data-testid="stDateInputClearButton"` when `clearable && hasValue` (range) / `clearable && displayValue != null` (single). Parent `clearable = default.length === 0 && !disabled`.

There is **no** dedicated Enter-to-commit on the field (unlike NumberInput). Enter selects in the active calendar. Do not add a new Enter-commit path.

### 2. Incomplete ranges: frontend vs proto vs Python? Close after only start (`required=False`)?

| Layer | Incomplete representation |
| --- | --- |
| React local | `displayStart` set, `displayEnd === null`; `inAnchorModeRef` |
| Wire / proto widget state | `string[]` of length 1 |
| Python | `tuple[date]` (one element). `()` only when length 0 |

**`required=False`, select only start, close picker:** close effect commits `compact([start, null])` → `[start]` → Python `(date,)`. Same if the user blurs. **Unchanged in this PR.**

While the picker stays open, today's code **already** committed that one-element value (e2e Value 5 one-tuple). That is the behavior to preserve for `required=False` and to **stop** for `required=True`.

### 3. Re-edit complete range down to one bound — send previous complete range?

**No — not today.** First click in a complete range calls `onChange([range.start])` (`RangeDateInput.tsx` ~591–599), replacing `(start, end)` with `[newStart]`. E2E `test_handles_range_start_end_date_changes` shows the one-tuple markdown before the second click.

**`required=False`:** keep sending `[newStart]`.

**`required=True`:** do not send `[newStart]` and do not re-send `(start, end)`. Local UI shows one bound; WidgetStateManager keeps the last accepted complete range until a complete new range is committed or a dirty empty close is blocked (last accepted stays).

### 4. Form-submit validators, range/min-max, invalid chrome?

- **Min/max:** `validateDate` + `createDateErrorMessage`. Commit path returns early without `setValueWithSource` (`DateInput.tsx` ~175–178, ~224–226). `updateWidgetMgrState` also guards (`~416–425`).
- **Form validators:** **none** today. `handleFormCommit` is a sync WM write on blur to win the submit race (`DateInput.tsx` ~258–290), not a validator.
- **Invalid chrome:** already present (see D8). Reuse it.
- **This PR adds** `addFormSubmitValidator` for required (and can no-op when not required).

### 5. `on_change="ignore"` and `bind="query-params"` vs blocked empty?

Both already exist (D9). Interaction: blocked empty does not write, so ignore pending and URL stay on the last accepted non-empty value. Copy NumberInput tests.

### 6. Default when `value` omitted vs `value=None`? Does `required=True` change today?

Omitted / `"today"` → today (`_parse_date_value` + `_DateInputValues`). `value=None` → `parsed_value is None`, proto `default[:] = []`, return `None` until the user picks (`time_widgets.py` ~200–202, ~2085–2089, ~1739–1740).

`required=True` must not change the today default. Python test: `st.date_input("the label", required=True)` still has a default date; `value=None, required=True` has empty default.

### 7. Widget identity / `key_as_main_identity`

```python
key_as_main_identity={"format"},  # time_widgets.py ~2034–2037
```

When keyed, only `format` (plus `active_script_hash`) enters the ID (`utils.py` ~296–298). `required` must be passed as a kwarg so **unkeyed** widgets that differ only by `required` remount; it must **not** be added to `{"format"}`.

Existing tests: `test_stable_id_with_key_single`, `test_whitelisted_stable_key_kwargs_single/range` (`date_input_test.py` ~408–564). Add number_input-style `test_required_is_in_unkeyed_widget_id` and `test_required_not_in_keyed_widget_id`. Optionally include `required=True` in the existing keyed-stability test like `number_input_test.py` ~680.

### 8. Next proto field number

`DateInput.proto` ends with `bool ignore_rerun = 15;` and `// Next: 16`. **Use 16.**

### 9. NumberInput hide clear X / Escape, leftover error, skipRequired, form validator

- Hide X: `clearable = isNullOrUndefined(element.default) && !disabled && !element.required` (`NumberInput.tsx` ~308–309).
- Escape: `case "Escape": if (clearable) handleClear()` (~446–450). date_input: no equivalent; don't add.
- Leftover: render-time mask on `hasRequiredError` (~375–386); tests ~2397–2548.
- `skipRequired` on in-form blur/Enter (~397–406, ~452–463).
- Form validator (~497–531): dirty → `commitValue` (required enforced); clean empty required → set error, return false; all validators run (`WidgetStateManager.submitForm` ~436–442).

Copy all of this into `DateInput.tsx`. Map Enter-to-submit: date_input has no field-Enter commit; form Enter still hits `submitForm`, which runs validators. Calendar Enter selects a date (non-empty) — fine.

### 10. Range emptiness helper (one-element is empty)

```ts
export const REQUIRED_FIELD_MESSAGE = "This field is required."

/** True when `required` treats the pending/committed ISO array as empty. */
export function isRequiredEmptyDateValue(
  isoValues: string[],
  isRange: boolean
): boolean {
  if (isRange) {
    return isoValues.length !== 2
  }
  return isoValues.length === 0
}
```

For `CalendarDate[]` pending (after `compact`), same rule: range empty iff `dates.length !== 2`; single empty iff `dates.length === 0`.

A selected start with no end is **empty** even though the UI shows a date. That is intentional per spec.

Python does not need a helper; enforcement is client-side.

### 11. Single vs Range: where does required live?

**Parent `DateInput.tsx`** owns commit gate, form validator, dirty/leftover, label marker, `clearable`.

**Both children** get a11y + the D2 close/blur split. **Range only** gets deferred incomplete commits when required.

Sharing enough commit/error UI that duplicating the NumberInput machine in both children would be worse.

### 12. `NUM_DATE_INPUTS` / e2e counts

`e2e_playwright/st_date_input_test.py` line 42:

```python
NUM_DATE_INPUTS = 30
```

`test_date_input_rendering` asserts `themed_app.get_by_test_id("stDateInput")` has that count.

`st_number_input` added four required widgets (two in a `clear_on_submit` form, one standalone empty, one `label_visibility="hidden"`). Do the same, plus one required empty **range** (date-specific):

Suggested additions in `st_date_input.py` (keep them after existing widgets so snapshot order of old tests stays stable):

- `st.form("required_date_input_form", clear_on_submit=True)` with required empty single + required empty range + submit button; write submitted flag and values.
- Standalone `st.date_input(..., value=None, required=True, key="required_standalone")`.
- Hidden-label `required=True` for marker-omitted + `aria-required`.

**New count: 30 + 5 = 35** (2 form + 1 standalone + 1 hidden + 1 extra range, or 4 if the form range is the only range). Pick one required range (in the form is enough to cover submit gating). Recommended: **form single + form range + standalone single + hidden single = +4 → `NUM_DATE_INPUTS = 34`.**

Also bump any other `to_have_count` if present (only `NUM_DATE_INPUTS` today).

E2E scenario (copy number_input):

- Initial: no required error; form submitted false; standalone `None`.
- Submit empty form: both fields `This field is required.`; submitted still false; `clear_on_submit` did not run.
- Fill both, submit: success; values written.
- Standalone: pick a date (rerun); keyboard-clear + blur: error, markdown still last date; then fill again: error gone, new date.

Snapshots: `st_date_input-required_marker`, `st_date_input-required_error` (standalone), themed.

---

## 7. Test strategy

### Python unit (`lib/tests/streamlit/elements/date_input_test.py`)

Add next to `test_just_label` (assert `not c.required`):

- `test_required_sets_proto_field` (parametrize True/False).
- `test_required_is_in_unkeyed_widget_id`.
- `test_required_not_in_keyed_widget_id` (comment: not on the `format` allowlist; toggling cannot make a stored value illegal).
- `test_required_does_not_change_today_default`: `st.date_input("x", required=True)` → `len(c.default) == 1`.
- `test_required_with_none_value_stays_empty`: `value=None, required=True` → `c.default == []`.

No serde changes, so no new serde tests unless we add a comment pointing at existing `test_deserialize_empty_range`.

AppTest can still `.set_value(None)` — client-side only; no AppTest change.

### Typing (`lib/tests/streamlit/typing/date_input_types.py`)

```python
assert_type(date_input("foo", required=True), date)  # still today default
assert_type(date_input("foo", required=False), date)
assert_type(date_input("foo", value=None, required=True), date | None)
assert_type(
    date_input("foo", (date(2024, 1, 1), date(2024, 1, 31)), required=True),
    DateWidgetRangeReturn,
)
```

Include `required=True` in the existing combined-kwargs `assert_type` if there is one; otherwise add a combined call. Return types must **not** drop `| None` / empty-tuple.

### Frontend unit (`DateInput.test.tsx` + `dateInputUtils.test.ts`)

Helper tests: single `[]` empty / `["d"]` not; range `[]`, `["d"]` empty / `["a","b"]` not.

Port NumberInput `describe("required")` (~2020–2666), adapted to date segments / `setStringArrayValue`:

- No error on initial empty required.
- `aria-required` only when required.
- Visible label shows `(required)` (`stWidgetLabelRequired`); hidden/collapsed omit marker, keep `aria-required`.
- Dirty empty commit (clear all segments + blur, or clear X when it existed — X should be absent) → alert `This field is required.`; `setStringArrayValue` not called with `[]`.
- Unedited empty blur: no error, no write.
- Hide clear button when required (empty default, after picking a date in the UI); still show X when `required=False` and default empty.
- Keyboard emptying allowed; then blocked on commit.
- In-form empty blur: stages without error; `setStringArrayValue` with `[]` / skipRequired; submit paints error on every field; `clearOnSubmit` does not run (spy `submitForm` return false / no formCleared).
- Leftover: required off; off→on no resurrect; `setValue` refill; fill-then-clear.
- Required vs min/max: empty shows required copy, not the out-of-range markdown.
- ignore pending preserved; queryParamKey blocked empty does not write.

**Date-specific:**

- Required range: first calendar click does **not** `setStringArrayValue` with a 1-element array; calendar stays open.
- Required range: close/blur with one bound → required error, no 1-element write, last accepted (complete or `[]`) kept.
- `required=False` regression: keep `"commits a one-element array after the first calendar click"`.
- Required + complete range re-edit to one bound: no write of previous two-element array and no 1-element write while picker open.

### E2E (`st_date_input.py` / `st_date_input_test.py`)

See §6.12. Use `get_element_by_key`, `expect_markdown`, `get_by_role("alert")`, `aria-required`. Type dates with existing `type_date` helper. Form submit via button name.

Do **not** run via `uv run pytest e2e_playwright/...`. Use `make run-e2e-test st_date_input_test.py`.

### Checks before commit

- `uv run pytest lib/tests/streamlit/elements/date_input_test.py`
- `cd frontend && yarn test lib/src/components/widgets/DateInput/DateInput.test.tsx lib/src/components/widgets/DateInput/dateInputUtils.test.ts`
- `make python-types` (covers typing tests)
- `make run-e2e-test st_date_input_test.py` (after `make frontend-fast` if frontend changed)
- `make check`

---

## 8. Non-goals / explicit non-regressions

- No `required` on time/datetime in this PR.
- Do not add `on_change="ignore"` (already on develop). Keep `ignore_rerun` tests green.
- Do not change range partial-commit when `required=False` (e2e Value 4/5 one-tuple behavior).
- Do not disable `st.form_submit_button`.
- Do not raise if `required=True` outside a form.
- Do not narrow return types.
- Do not put `required` on `key_as_main_identity`.
- Do not change the today default.
- Do not extract a shared required module across widgets in this PR.
