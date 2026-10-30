# Frontend lint P4.n4: `strict-boolean-expressions` nullable strings (widgets slice)

- **Queue ID:** P4.n4 (Wave 4, falsy / nullish correctness)
- **Rule:** `@typescript-eslint/strict-boolean-expressions`, stage 2:
  `allowNullableString: false`. Every other option stays as in P4.n–P4.n3.
- **Linter:** ESLint (type-aware). No oxlint twin.

## Live count (2026-10-30, `allowNullableString: false` everywhere)

| Scope | Findings |
| --- | ---: |
| `lib/src/components/widgets/**` | 177 (6 in tests) |
| `lib/src/components/elements/**` | 68 |
| `lib/src/components/shared/**` | 59 |
| rest of `lib/src` (theme 24, core 14, render-tree 8, hooks 9, util, …) | ~74 |
| `lib/src/vendor/sprintf.js/**` (vendored, out of scope) | 14 |
| `app` | 53 (2 in tests) |
| `connection` | 12 |
| `utils` | 3 |
| `eslint-plugin-streamlit-custom` | 1 |
| **Total** | **461** |

That is too much for one PR, so this PR covers **widgets only** (177).

## Config

- Extract the base options into `strictBooleanExpressionsOptions` in
  `frontend/eslint.config.mjs`.
- Keep the `**/*.{ts,tsx}` block on the base options (`allowNullableString: true`).
- Add a scoped block for `lib/src/components/widgets/**/*.{ts,tsx}` with
  `{ ...strictBooleanExpressionsOptions, allowNullableString: false }`.

## Rewrite policy

1. **`""` means unset** (protobuf strings, column-config JSON, user data,
   function params): `isNullOrEmptyString(x)` / `!isNullOrEmptyString(x)`.
   Behavior is identical to the old truthiness check.
2. **Never empty by construction** (blob URLs, internal error states that hold
   fixed messages, regex-captured icons, theme colors, map lookups):
   compare with `null` / `undefined`.
3. **`x || fallback`** with a nullable string LHS becomes
   `isNullOrEmptyString(x) ? fallback : x`. That also removes the
   `prefer-nullish-coalescing` disables that documented "blank means unset".

### New helper

`isNullOrEmptyString(value: string | null | undefined): value is null | undefined | ""`
in `@streamlit/utils` (next to `isNullOrUndefined`).

The predicate type is exactly the "true" set, so both branches narrow soundly:
the false branch narrows to `string`. A `value is string` predicate
(`isNonEmptyString`) would wrongly narrow the false branch to
`null | undefined` even though `""` also lands there.

TypeScript does not narrow an optional-chain base through a predicate
(`isNullOrEmptyString(a?.b)` does not narrow `a`), so those sites reuse
`a?.b` or a local const.

## Exceptions

- `vi.mock` factories in the button tests cannot use imported helpers (the
  factory is hoisted), so they spell out `=== null || === undefined || === ""`.
- `TimeInput` `clearable` uses `isNullOrUndefined(element.default)`, matching
  `allowEmptyDisplay` in the same file. Python always sends a formatted time
  (never `""`).

## Follow-up rows

- **P4.n4b:** `lib/src/components/{elements,shared}/**` (127).
- **P4.n4c:** remaining `lib/src` (~74, excluding vendor) + `app` (53) +
  `connection` (12) + `utils` (3) + `eslint-plugin` (1). Then fold
  `allowNullableString: false` into the base options and exclude or disable
  `lib/src/vendor/**`.

## Verification

- `make frontend-lint`
- `make frontend-types`
- `yarn test lib/src/components/widgets utils/src/types`

## Size

~620 changed lines across 63 files (under the 800 split threshold).
