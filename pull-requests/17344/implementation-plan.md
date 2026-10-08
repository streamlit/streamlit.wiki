# P4.1 — `prefer-nullish-coalescing` for widgets

## Queue

- **ID:** P4.1
- **Wave:** 4 (falsy / nullish correctness)
- **Slice:** `frontend/lib/src/components/widgets/**`
- **Rule:** `@typescript-eslint/prefer-nullish-coalescing` (type-aware)

## Linter

ESLint only. The rule requires type information (`recommended: stylistic`, `requiresTypeChecking: true`). Oxlint's non-type-aware typescript plugin must not also error on it.

Live count after a type-aware pass on `lib/src/components/widgets`: **47** findings (wiki upper bound for the whole frontend was ~220). No open PR mentions P4.1.

## Config

Add an ESLint override whose `files` glob is `**/components/widgets/**/*.{ts,tsx}` only. Do not enable the rule globally — P4.2 (markdown / theme / icons) and P4.3 (remainder) stay `Not started`.

Leave these later-wave rules off:

- `@typescript-eslint/no-unnecessary-condition` (P4.4 / P4.5+)
- `@typescript-eslint/strict-boolean-expressions` (P4.n)
- `@typescript-eslint/no-unnecessary-type-conversion` / `no-unnecessary-boolean-literal-compare` (companions, not this row)
- Wave 6 Testing Library debt (`no-node-access`, `no-container`, `prefer-presence-queries`, `no-unnecessary-act`, `no-manual-cleanup`, `render-result-naming-convention`)
- `prefer-implicit-assert` (not in the recommended preset)

Use default rule options (`ignorePrimitives` all false, `ignoreConditionalTests: true`). Do not run `--fix`. `||` and `??` differ for `0`, `""`, `false`, and `NaN`.

## Enable, then clean

Switch to `??` / `??=` only when null and undefined are the values that should fall through:

- Objects, functions, alignment unions (`"left" | "center" | "right"`), string enums, and `Date` (always truthy)
- `x || 0` / `x || ""` / `x || false` where `0` / `""` / `false` already match the fallback, so the operators agree (`containerWidth || 0`, `cellData || ""`, `disabled || false`, `map.get(k) || 0`)
- `value === undefined ? null : value` (already preserves `0` and `""`) → `value ?? null`
- `if (x === null)` / `if (x === undefined)` assignment when the type cannot be the other nullish value → `??=`

Keep `||` with `eslint-disable-next-line … -- reason` when a blank string is the unset sentinel:

- Protobuf `""` normalized to `undefined` / `null` (bidi `formId`, `jsContent`, paths, `mixedJson`; chat `fragmentId`)
- Blank copy that must fall through (alt text, icon-only menu labels, link display text, validation / file-type messages, date `format`, timezone, widget border color, shortcut display mocks)

## Behavior that can change

- JSON cell editor: empty-string `value` is kept instead of being replaced by `displayValue`. Cover with a unit test in `JsonCell.test.tsx`.
- Datetime columns: `utcOffset()` for `UTC` is `0`. `|| undefined` dropped that offset on empty cells because the type is `number` (the rule does not flag it). Switch to `??` and assert `timezoneOffset === 0` for an empty UTC cell.
- `progress ?? null` keeps `0`. The progress bar is still gated on a truthy check, so `0` stays hidden. Existing `CameraInputButton` tests cover `0` and `50`.
- Table width `initialWidth ?? "100%"` and `containerWidth ?? 0` match today's results for `undefined` and `0`. `useTableSizer` tests already expect content width `"100%"`.

## Verification

```bash
cd frontend && yarn exec eslint lib/src/components/widgets
make frontend-lint
cd frontend && yarn test \
  lib/src/components/widgets/DataFrame/columns/cells/JsonCell.test.tsx \
  lib/src/components/widgets/DataFrame/columns/NumberColumn.test.ts \
  lib/src/components/widgets/DataFrame/columns/TextColumn.test.ts \
  lib/src/components/widgets/DataFrame/columns/ProgressColumn.test.ts \
  lib/src/components/widgets/DataFrame/columns/DateTimeColumn.test.ts \
  lib/src/components/widgets/DataFrame/columns/SelectboxColumn.test.ts \
  lib/src/components/widgets/DataFrame/hooks/useTableSizer.test.ts \
  lib/src/components/widgets/CameraInput/CameraInputButton.test.tsx \
  lib/src/components/widgets/TextInput/TextInput.test.tsx \
  lib/src/components/widgets/ChatInput/ChatInput.test.tsx \
  lib/src/components/widgets/BidiComponent/BidiComponent.test.tsx
```

## Size

About 100–150 changed lines. No follow-up slice; P4.2 and P4.3 already cover the rest of the frontend.
