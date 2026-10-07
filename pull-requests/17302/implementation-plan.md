# P3.7 implementation plan

Queue ID: **P3.7** (Wave 3 — typed safety, production only)

Slice: `@typescript-eslint/no-unsafe-assignment` and `@typescript-eslint/no-unsafe-member-access` on:

- `frontend/lib/src/components/elements/PlotlyChart/PlotlyChart.tsx`
- `frontend/lib/src/components/elements/DeckGlJsonChart/useDeckGl.tsx`
- `frontend/lib/src/components/widgets/DataFrame/hooks/EditingState.ts`

## Linter

Both rules are type-aware `@typescript-eslint` checks. They stay on **ESLint**. Oxlint does not own them (tsgolint spike is P7.7). Do not set the same rules to error in oxlint.

## What changed

Wiki counts (~66 assignment / ~71 member-access across Vega, Arrow, Plotly, DeckGL, and EditingState) are stale. After P3.6, these three files already narrow JSON and cell values (`unknown`, `JSON5.parse<T>`, `getCellValue(): unknown`). Enabling the rules on them reports **0** findings.

This PR only extends the existing file overlay in `frontend/eslint.config.mjs`. No source edits, no disables.

Sibling modules stay off until their own boundary is narrowed:

- `PlotlyChart/utils.ts`, `mapboxCompat.ts`, `CustomTheme.tsx`
- `DeckGlJsonChart.tsx` and `DeckGlJsonChart/utils/*`
- other DataFrame hooks and column parsers

Tests stay exempt (base config keeps both rules `"off"`, and the production overlay does not include `*.test.*`).

## Rules that must stay off

- Later queue rows: `prefer-nullish-coalescing`, `no-unnecessary-condition`, `strict-boolean-expressions`, React compiler/effect rules (`react-hooks/refs`, `set-state-in-effect`, `@eslint-react/exhaustive-deps`), Testing Library debt (`no-node-access`, `no-container`, `prefer-presence-queries`, `no-unnecessary-act`, `no-manual-cleanup`, `render-result-naming-convention`), `prefer-implicit-assert`, `ban-ts-comment` description tightening, Wave 7 rules.
- [Do not enable](https://github.com/streamlit/streamlit/wiki/2026-09-03-improving-frontend-linting#do-not-enable): `no-magic-numbers`, `react-in-jsx-scope`, vitest style dumps, `no-unsafe-type-assertion`.
- Do not turn on oxlint `pedantic` / `style` / `restriction`.

## Intentional disables

None added.

## Verification

```bash
# Enable-then-count (already run): 0 findings
cd frontend && yarn exec eslint --no-cache --max-warnings 0 \
  lib/src/components/elements/PlotlyChart/PlotlyChart.tsx \
  lib/src/components/elements/DeckGlJsonChart/useDeckGl.tsx \
  lib/src/components/widgets/DataFrame/hooks/EditingState.ts

make frontend-lint
```

No unit tests: config-only lock-in, no runtime change. No E2E.

## LOC

Config comments plus three glob entries. Well under 800 lines. No follow-up slice for this ID.
