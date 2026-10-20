# `st.datetime_input(required=...)` — implementation notes

Branch: `feature/datetime-input-required`. Follows `implementation-plan.md`
(decisions D1–D11) and mirrors #17165 (`st.date_input`).

## Files changed

- `proto/streamlit/proto/DateTimeInput.proto` — `bool required = 17;` (`// Next: 18`).
- `lib/streamlit/elements/widgets/time_widgets.py` — keyword-only `required: bool = False` after `disabled`
  in both overloads, the main signature, and `_datetime_input`; docstring entry adapted from `st.date_input`
  (no `on_change="ignore"` mention); hashed into the unkeyed ID only (`key_as_main_identity` stays
  `{"format", "step"}`, comment extended); `date_time_input_proto.required = required`.
- `frontend/lib/src/components/widgets/DateTimeInput/DateTimeInput.tsx` — required state, single
  `commitIsoValue` funnel (required → range → write, sync WM write in forms), `handleEdit`, extended
  `handleClose`, incoming-`setValue` resync, derived `requiredFieldError`, form-submit validator,
  `WidgetLabel required`, `clearable` / `allowEmptyCommit` split, `formResetKey` → `resetKey`.
- `frontend/lib/src/components/widgets/DateTimeInput/SingleDateTimeInput.tsx` — new props `allowEmptyCommit`,
  `required`, `onEdit`; removed `formCommit`; `hasEditedRef`; `onEdit` from every display-changing path;
  `clearedAfterEdit` notify; `aria-required` on wrapper and segment group; `validationBehavior="aria"`;
  `resetKey` rename.
- Tests: `lib/tests/streamlit/elements/datetime_input_test.py`, `lib/tests/streamlit/typing/datetime_input_types.py`,
  `frontend/.../DateTimeInput/DateTimeInput.test.tsx` (new `describe("required")`, 44 cases),
  `e2e_playwright/st_datetime_input.py`, `e2e_playwright/st_datetime_input_test.py`.
- Shared e2e helper: `clear_date_segments(field)` moved from `st_date_input_test.py` (`_clear_date_segments`)
  into `e2e_playwright/shared/app_utils.py`; both test files use it.
- Embedded skill docs: `references/session-state.md` (`required` list) and `references/performance.md`
  (`st.date_input` and `st.datetime_input`: `min_value`, `max_value`, and `required`).

## Decisions (as implemented)

- **D1 empty vs. incomplete**: only `None` is empty. A date without a time, a popover-only time, or one
  cleared segment of an existing value is incomplete: it reverts (or keeps the inline draft) without a
  required error. A form submit still fails while the committed value is `None`.
- **D2 popover TimeField**: a time with no date stays a display buffer (no `onEdit`, no `hasEditedRef`).
  With a date present, a popover time edit is a normal edit. No `aria-required` on the popover TimeField.
- **D3 cleared-after-edit notify gated on `required`** (DateInput gates on `allowEmptyCommit`). Optional
  datetime inputs keep today's behavior: no same-value `[]` write / rerun after type-then-clear.
- **D4 `formCommit` removed**: the parent's `commitIsoValue` does `setValueWithSource` plus the sync in-form
  WM write, so the child calls exactly one handler per commit path. Existing "Dedup guard" write-count tests
  (2 writes per in-form commit, 1 outside) pass unchanged.
- **D5 no `dirty` / `suppressCommittedSync`**: the value is a primitive ISO string, so a sibling rerun
  doesn't change `currentValue` identity and cannot snap an emptied field back (covered by a test).
- **D6 same-value programmatic `setValue` resync** bumps the (renamed) `resetKey` only when the display
  diverged from the incoming value *and* the incoming value equals the current one. A different value
  repaints through the `value` prop; an app that assigns session state every rerun does not remount.
  This is not gated on `required` (matches DateInput, where incoming `setValue` is authoritative).
- **D7 ARIA**: `aria-required` on `stDateTimeInputField` and the segment `role="group"`;
  `validationBehavior="aria"` on the inline DateField; RAC `isRequired` not used.
- **D8 Enter guard**: changed to `if (valid) formSubmit?.()` after QA confirmed the edge case. The `error`
  prop is from before the commit, so a required error the commit just cleared swallowed the submit. Range
  errors already make `commitOrRevert` return false, and the form validators enforce `required`.
- **D9** `handleClose` clears `hasRequiredError` on revert (DateInput parity).
- **D11** no AppTest / metrics changes. Added one Python AppTest check (`at.datetime_input[0].required`
  falls through to the proto; AppTest can still set `None`).

## Divergences from the plan

1. **Paste reports `onEdit` before committing** (not in the plan). Without it, an out-of-range paste after a
   blocked empty commit showed the stale `This field is required.` over a non-empty field (the range error
   was hidden behind the required error). Covered by
   `"shows range copy instead of the required error after an out-of-range paste"`.
2. **AppTest Python test uses `value=None`.** The plan's optional AppTest check is implemented, but
   `set_value(None)` on a non-`None` default falls back to the default (pre-existing serde behavior), so
   the test uses an empty default to show AppTest can still set `None` on a required widget.
3. **Extra tests** beyond the 35-case list: optional type-then-clear stays write-free (D3 guard), optional
   in-form submit unaffected, uncommitted typed value commits through the validator on programmatic
   submit, no remount for a matching same-value `setValue` (D6 guard).
4. **Validator registration**: registered for every in-form datetime input (returns `true` immediately when
   not required), as planned. Non-required behavior is unchanged.
5. **Commit dedup only remembers accepted commits** (code-review fix, not in the plan). `lastCommittedRef` in
   `SingleDateTimeInput` is set only when the parent accepts the commit, so a blocked required-empty commit no
   longer dedupes a later empty retry after another edit. Covered by
   `"blocks a second empty commit after re-editing in the same focus session"`.

## Spec divergence

- The spec says `st.datetime_input` has no `on_change="ignore"`; #17267 shipped it, so `required` composes
  with it (blocked empty value never replaces the unflushed ignore value; passing commits follow
  `on_change`). Tested in Python (proto fields), Vitest, and the debug app. The docstring does not mention
  the composition, per the spec's docs checklist.

## Observations / risks for the PR description

- **Pre-existing, not changed**: backspacing a filled year passes through complete-but-out-of-range years
  (202, 20, 2), so the min/max error can appear mid-clear, and an incoming `setValue` does not clear a
  stale range error. Unrelated to `required`.
- **Pre-existing local flake**: `Popover TimeField > calendar selection keeps popover open for time editing`
  times out (5 s) when the whole `DateTimeInput.test.tsx` file runs locally; it fails identically on the
  unmodified baseline and passes in isolation.
- **Snapshots**: 12 new PNGs (`st_datetime_input-required_marker` / `-required_error`, light/dark ×
  chromium/firefox/webkit) must be generated by CI and pulled with `make update-snapshots`.
