# P4.5 — `no-unnecessary-condition` for widgets except DataFrame

Wave 4. ESLint only (`@typescript-eslint/no-unnecessary-condition` is type-aware). Do not enable the oxlint copy. Do not enable the rule in both linters.

Live count after P4.4 (src, tests excluded): 354. This PR cleans the 44 findings under `lib/src/components/widgets/**` outside `DataFrame/**`.

## Config

- Add an ESLint overlay for `lib/src/components/widgets/**/*.{ts,tsx}`.
- Ignore `**/*.test.ts(x)` and `**/widgets/DataFrame/**`.
- Leave the rule off everywhere else, including tests.
- Later rows that must stay off: P4.5b DataFrame, P4.5c elements, P4.5d rest of lib, P4.5e app/connection/utils/eslint-plugin, P4.n `strict-boolean-expressions`.
- Default rule options. No `checkTypePredicates`. No constant-loop allowance (widgets have no `while (true)`).

## Fixes

Remove a check only when the declared type and the runtime value agree:

- Proto class fields typed as required (`default: number[]`, `acceptAudio: boolean`, `rawValues: string[]`) — `?? fallback` is dead. protobufjs materializes those defaults. Do not rewrite `??` into `||`.
- `focusedValue ?? undefined` where `focusedValue` is `CalendarDate`.
- `vws.value || []` where `value` is `string[]` (empty arrays are already truthy).
- `result?.()` after `if (maybeCleanup)` narrows to `CleanupFunction`.
- `arrowProto?.data` where `arrowProto` is `ArrowData.$Properties`.
- `match[1]?.split` where the regex requires group 1.

Keep the runtime guard when the type hides a missing value. Prefer a type-honest check over a disable:

- Index access (`noUncheckedIndexedAccess` off): bounds check, or `Array.at` only for a non-negative index. `at` wraps negatives (`tags.at(-1)` is the last tag; `tags[-1]` is undefined). Button-group option indexes and multiselect tag neighbors use an explicit range check. Slider labels and regex group 3 use `at` with a non-negative index.
- Missing Arrow ref: `Object.hasOwn` before the index read.
- `AbortSignal.aborted` across `await`: read it through a helper so control flow does not freeze it at `false`.
- Paste data: React types `clipboardData` as `DataTransfer`; the native event is `DataTransfer | null`. Check `nativeEvent.clipboardData`.
- Unknown text-input proto types: `element.type in DOM_INPUT_TYPE_BY_PROTO` instead of `?? "text"` on an index signature.
- Range date errors assigned inside `forEach`: switch to `for...of` so the error flag is visible to control flow. Do not delete the error return.

## Out of scope

- DataFrame (81), elements (96), remaining lib (76), app/connection/utils/eslint-plugin (57).
- Test files (131).
- `strict-boolean-expressions`, `no-unnecessary-type-conversion`, `no-unnecessary-boolean-literal-compare`.

## Verification

```bash
cd frontend && yarn exec eslint --no-cache lib/src/components/widgets
cd frontend && yarn test lib/src/components/widgets/AudioInput/AudioInput.test.tsx lib/src/components/widgets/ButtonGroup/ButtonGroup.test.tsx lib/src/components/widgets/ChatInput/ChatInput.test.tsx lib/src/components/widgets/Checkbox/Checkbox.test.tsx lib/src/components/widgets/ColorPicker/ColorPicker.test.tsx lib/src/components/widgets/DateInput/DateInput.test.tsx lib/src/components/widgets/DateTimeInput/DateTimeInput.test.tsx lib/src/components/widgets/Multiselect/Multiselect.test.tsx lib/src/components/widgets/NumberInput/NumberInput.test.tsx lib/src/components/widgets/Slider/Slider.test.tsx lib/src/components/widgets/TextInput/TextInput.test.tsx lib/src/components/widgets/TimeInput/TimeInput.test.tsx lib/src/components/widgets/BidiComponent
make frontend-lint
```

Estimated diff: under 400 lines.
