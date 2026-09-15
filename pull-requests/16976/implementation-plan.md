# Frontend lint P1.5 implementation plan

## Queue

- **ID:** P1.5
- **Wave:** 1 — tiny correctness (oxlint-first)
- **Row:** Number coercions + set membership
- **Est. LOC:** < 150 wiki / ~89 live findings (under the 1k cap)

## Rules / slice

| Rule | Linter | Live count after enable | Cleanup |
| --- | --- | ---: | --- |
| `unicorn/prefer-number-properties` | **oxlint** | 79 | `Number.parseInt` / `Number.parseFloat` (autofix). `Number.isNaN` after a parse or `typeof === "number"` (equivalent). Oxlint `checkNaN` defaults **true** → `NaN` literals become `Number.NaN` (same value). Leave `Infinity` (checkInfinity default false). Custom-component `height` uses `typeof !== "number"` so JSON strings are not kept via global `isNaN` coercion. |
| `unicorn/prefer-set-has` | **oxlint** | 5 | Membership-only arrays → `Set` + `.has()`: `Block.tsx` stretch lists, `GLOBAL_ELEMENTS`, DataFrame boolean token lists. |
| `unicorn/prefer-logical-operator-over-ternary` | **oxlint** | 5 | `x ? x : y` → `x \|\| y` (same falsy collapse as the ternary). Do **not** use `??` for protobuf `shortcut` or empty error messages. |

Wiki called out `NumberInput` / theme radius `isNaN`. After `parseInt`/`parseFloat` the value is a `number`, so `Number.isNaN` matches. Video `startTime`/`endTime` are protobuf numbers. `ComponentInstance` JSON `height` is asserted as `number \| undefined`; tighten to `typeof !== "number"` so a non-numeric string is not kept.

## Oxlint vs ESLint

- All three live in oxlint only (unicorn plugin already loaded).
- No ESLint unicorn copies. `lodash/prefer-includes` stays off.
- `make frontend-lint` is the gate.

## Files

- `frontend/.oxlintrc.json` — enable the three unicorn rules
- Number/parse sites: `NumberInput`, `theme/utils.ts`, Video, layout, ChatInput, Metric, Json, Feedback, Radio, AppView, Sidebar, etc.
- Set membership: `Block.tsx`, `Block/styled-components.ts`, DataFrame `columns/utils.ts`
- Ternaries: Button / FormSubmitButton / DownloadButton shortcuts, StreamlitDialog, `createEmotionTheme` base theme pick
- Tests that pass `NaN` literals

## Stay off

- P1.6 (`prefer-add-event-listener`, useless fragments, `no-duplicate-imports`)
- P1.7 leftover vitest rules (`no-duplicate-hooks`, `require-to-throw-message`)
- Wave 2 type-imports, Wave 4 `prefer-nullish-coalescing`, Wave 5 compiler/effects, Wave 6 Testing Library noisy rules
- Oxlint `pedantic` / `style` / `restriction` wholesale
- `checkInfinity` (not part of this row)
- Do not duplicate these checks in ESLint

## Intentional disables

None expected. `ComponentInstance` uses a typeof guard instead of a disable.

## Verification

```bash
make frontend-lint
cd frontend && yarn test <touched test files>
```

Est. LOC: well under 1,000; one PR, no split.
