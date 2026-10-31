# Frontend lint P4.n4b: `strict-boolean-expressions` nullable strings (elements + shared)

- **Queue ID:** P4.n4b (Wave 4, falsy / nullish correctness)
- **Rule:** `@typescript-eslint/strict-boolean-expressions`, stage 2:
  `allowNullableString: false`. Every other option stays as in P4.n–P4.n4.
- **Linter:** ESLint (type-aware). No oxlint twin, so nothing changes in
  `.oxlintrc.json`.

## Live count (2026-10-31)

| Scope | Findings |
| --- | ---: |
| `lib/src/components/elements/**` | 68 (5 in tests) |
| `lib/src/components/shared/**` | 59 |
| **Total** | **127** across 49 files |

Matches the wiki estimate.

## Config

Widen the P4.n4 scoped block in `frontend/eslint.config.mjs` from
`lib/src/components/widgets/**` to also cover `lib/src/components/elements/**`
and `lib/src/components/shared/**`. Same options
(`{ ...strictBooleanExpressionsOptions, allowNullableString: false }`).

## Rewrite policy (same as P4.n4 / #17787)

1. **`""` means unset** (protobuf strings, user data, DOM attributes, regex
   captures that are trimmed): `isNullOrEmptyString(x)` /
   `!isNullOrEmptyString(x)` from `@streamlit/utils`. Same behavior as the old
   truthiness check.
2. **Never empty by construction** (blob URLs, data URLs, `useId()` ids,
   option ids, theme sizes, `Map` lookups of CSS strings, sanitized renderer
   names, emoji lookups, fixed step-state labels): compare with `null` /
   `undefined`.
3. **`x || fallback`**: the rule also checks the left operand of `||`, so a
   nullable-string LHS becomes `isNullOrEmptyString(x) ? fallback : x`. This
   removes the `prefer-nullish-coalescing` disables whose reasons said
   "blank means unset" (26 of them). No new disables.
4. `alt?.trim() || undefined` (11 sites) follows the DataFrame pattern from
   #17787: `const trimmedAlt = alt?.trim()` plus an `isNullOrEmptyString`
   ternary. `role={accessibleName ? ... }` then compares with `undefined`.
5. Replace `ExceptionElement`'s local `isNonEmptyString` with the shared
   `isNullOrEmptyString` helper.

### Notable sites

- `TooltipIcon` `getHelpLabel`: the second check on the normalized label was
  redundant (collapsing whitespace in a non-empty trimmed string can't empty
  it), so it folds into one `isNullOrEmptyString(trimmed)` ternary.
- `DynamicIcon.isMenuStyleIconLabel`: drops the `Boolean(...)` wrapper since
  the expression is now boolean.
- `useDeckGl`: `JSON5.parse<DeckGlElementState>` replaces the annotated
  `DeckGlElementState | null` const.
- `LinkButton.test.tsx` `vi.mock` factory cannot use imported helpers
  (hoisted), so it spells out `=== null || === undefined || === ""` like the
  button tests in #17787.

## Cherry-pick

`7754583045` from `chore/frontend-lint-p4-n4-nullable-strings`: review nits
that missed the #17787 merge (Bidi `widgetBorderColor ?? "transparent"`,
comment rewording in `statisticsUtils`, `LinkColumn`, `ButtonActionMenu`,
`NumberInput`, and the config/helper JSDoc). Separate commit. Delete that
branch afterwards.

## Later rows (stay on base options)

- **P4.n4c:** the rest of `lib/src`, `app`, `connection`, `utils`,
  `eslint-plugin`; then fold `allowNullableString: false` into the base
  options and keep `lib/src/vendor/**` off.
- **P4.n5:** nullable numbers / numbers.

## Verification

- `make frontend-lint` (pass)
- `make frontend-types` (pass)
- `yarn test lib/src/components/elements lib/src/components/shared` plus the
  cherry-picked widget files and `utils/src/types` (123 files, 3,409 tests
  pass)

## Size

~450 changed lines across 51 files (plus 37 lines from the cherry-pick).
No E2E: condition rewrites that keep behavior.
