# P3.6 implementation plan

Queue **P3.6** (Wave 3). Enable `@typescript-eslint/no-unsafe-assignment` and `@typescript-eslint/no-unsafe-member-access` on the Vega/Arrow production slice, and narrow the JSON/Arrow edges that still assign `any`.

## Rules and linter

Both rules are type-aware, so they stay on **ESLint** (not oxlint). Do not also enable them in `.oxlintrc.json`.

Enable them as `"error"` only for:

- `useVegaElementPreprocessor.ts`
- `arrowFormatUtils.ts`
- `arrowParseUtils.ts`
- `arrowTypeUtils.ts`
- `Quiver.ts`

Tests stay exempt (the production overlay ignores `*.test.*`, and these filenames do not match tests).

Plotly, DeckGL, and dataframe editing stay `"off"`. Those files are a later slice. Do not enable `no-unsafe-type-assertion`.

## Live count (after enable)

Wiki counts were stale. ESLint on this slice reported:

- `arrowFormatUtils.ts`: 6 `no-unsafe-assignment` (pandas interval extension JSON)
- `arrowTypeUtils.ts`: 1 assignment + 1 member access (`Field.type.timezone`)
- `useVegaElementPreprocessor.ts`, `arrowParseUtils.ts`, `Quiver.ts`: 0

`arrowTypeUtils.ts` is included because it is the shared Arrow type boundary those formatters use, and it was the only other hit in `dataframes/`. `DataFrame/arrowUtils.ts` has one `.unit` member access and stays out of this PR (dataframe widget, not this slice).

## Cleanup

- Parse `pandas.interval` extension metadata into `{ subtype: string; closed: string }`. Invalid JSON still throws into `format()`'s existing catch. A missing string or a parsed object without string `subtype`/`closed` logs and returns `String(x)`.
- Read Arrow timezone as `unknown` before falling through to pandas metadata. `null` still falls through; a non-string Arrow timezone does not.

No intentional `eslint-disable` comments.

## Later rows that must stay off

- P3.7 Plotly / DeckGL / `EditingState` (same two rules, other files)
- P3.8 / P3.9 `ban-ts-comment` descriptions
- Wave 4 nullish / conditions
- Wave 5 compiler / effect rules (`react/refs`, `set-state-in-effect`, `exhaustive-deps`)
- Wave 6 Testing Library debt

## Verification

```bash
cd frontend/lib && yarn run -T eslint --no-cache --max-warnings 0 \
  src/components/elements/ArrowVegaLiteChart/useVegaElementPreprocessor.ts \
  src/dataframes/arrowFormatUtils.ts \
  src/dataframes/arrowParseUtils.ts \
  src/dataframes/arrowTypeUtils.ts \
  src/dataframes/Quiver.ts

cd frontend && yarn test \
  lib/src/dataframes/arrowFormatUtils.test.ts \
  lib/src/dataframes/arrowTypeUtils.test.ts \
  lib/src/dataframes/Quiver.test.ts \
  lib/src/components/elements/ArrowVegaLiteChart/useVegaElementPreprocessor.test.ts

make frontend-lint
```

No `tsconfig` change, so `make frontend-types` is unnecessary. Est. LOC well under 800.
