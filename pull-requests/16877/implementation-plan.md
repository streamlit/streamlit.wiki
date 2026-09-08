# P1.1 — One-finding oxlint/ESLint fixes

Queue ID: **P1.1** (Wave 1 — tiny correctness)
Wiki: https://github.com/streamlit/streamlit/wiki/2026-09-03-improving-frontend-linting

## Slice

Enable small oxlint correctness rules and fix the live findings in the same PR. Skip `@eslint-react/no-unstable-default-props` (already an error from P0.3 / #16856).

## Linter home

All of these go on **oxlint**. Do not also error them in ESLint.

| Rule | Wiki estimate | Live count | Notes |
| --- | ---: | ---: | --- |
| `eslint/radix` | 1 | 1 | `useCustomTheme.ts` `parseInt(..., 10)` |
| `oxc/no-accumulating-spread` | 1 | 1 | `useDeckGl.tsx` mutate owned `{}` accumulator |
| `unicorn/no-typeof-undefined` | 1 | 1 | `Promise.withResolvers === undefined` (oxlint autofix) |
| `oxc/no-map-spread` | 1 | 6 | Audit predated ECharts; clone via `Object.assign({}, …)` (do not mutate user option objects) |
| `unicorn/no-instanceof-builtins` | 1–2 | 2 | Keep boxed-`String` support with `Object.prototype.toString` |
| `eslint/no-unneeded-ternary` | 2 | 2 | `DataFrame.tsx` |
| `typescript/no-dynamic-delete` | 2 | 3 | Rest-omit / `null` + `skipNull` / `Map` |
| `@eslint-react/no-unstable-default-props` | 1 | 0 | Already enabled; skip |

## Stay off

Later queue rows (eqeqeq, array mutation, string modernization, promises, type-imports, compiler/effect rules, Testing Library Wave 6). Do not enable oxlint `pedantic` / `style` / `restriction` categories wholesale.

## Verification

```bash
cd frontend && yarn oxlint
make frontend-lint
cd frontend && yarn test <touched test files>
```
