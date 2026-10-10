# P4.3 prefer-nullish-coalescing remainder

Queue ID: **P4.3** (Wave 4). Rule: `@typescript-eslint/prefer-nullish-coalescing` (ESLint, type-aware). Not an oxlint rule.

P4.1 covered widgets. P4.2 covered markdown, icons, `theme/utils`, and Deck.gl colors. This PR enables the rule for the rest of `**/*.{ts,tsx}`.

## Live count (after enable, before cleanup)

140 errors. Wiki's original ~220 included the slices already merged.

| Area | Hits |
| --- | ---: |
| `lib` | 89 |
| `app` | 46 |
| `connection` | 1 |
| `utils` | 1 |
| `component-lib` | 2 |
| `eslint-plugin-streamlit-custom` | 1 |

Messages: 127 `||` → `??`, 12 `??=` assignments, 1 ternary.

## Where the rule lives

`frontend/eslint.config.mjs` only. Do not also enable it in oxlint.

Later rows that must stay off: `no-unnecessary-condition` (P4.4+), `strict-boolean-expressions` (P4.n), Wave 6 Testing Library rules.

## Enable-then-clean

1. Set the rule to `"error"` for `**/*.{ts,tsx}`.
2. Replace `||` with `??` only when they match:
   - left side is nullish-only (object, function, array), or
   - the fallback is the same falsy value (`""`, `false`, `0`, `[]`), or
   - `0` / `""` is a real value that `||` currently drops (`useStWidthHeight`, CSS `flex: 0`, empty styler display text).
3. Keep `||` with `eslint-disable-next-line -- reason` when:
   - `||` combines booleans (`false` must not hide a later true),
   - a blank string means unset (alt, title, error text, menu items),
   - `x || undefined` omits an empty accessible name,
   - a numeric `0` is intentionally treated as missing (map height, Vega padding normalized to an object, pixel-width presence checks that special-case `=== 0`).
4. Rewrite fixable `if` assignments to `??=` when the rule's type check says null vs undefined matches. Do not rewrite `if (!spec.padding)`.

Do not run `--fix`.

## Tests

- `useStWidthHeight`: explicit `0` width and height stay `0`.
- Existing `preferWindowValue` tests already cover `0`, `""`, and `false`.
- Co-located tests for files whose runtime result changes. Equivalent `??` swaps do not need new tests.

## Verification

```bash
cd frontend && yarn eslint lib/src app/src connection/src utils/src component-lib/src component-v2-lib/src eslint-plugin-streamlit-custom/src
make frontend-lint
cd frontend && yarn test lib/src/hooks/useStWidthHeight.test.ts
```

Est. LOC: under 800 (token swaps, disable comments, a few tests). No follow-up slice if the full remainder fits.
