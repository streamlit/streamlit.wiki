# P1.2 — eqeqeq + array mutation

Queue ID: **P1.2** (Wave 1 — tiny correctness)
Wiki: https://github.com/streamlit/streamlit/wiki/2026-09-03-improving-frontend-linting

## Slice

Enable oxlint `eslint/eqeqeq`, `unicorn/no-array-sort`, and `unicorn/no-array-reverse`, and fix the live findings in the same PR. Do not run unattended `--fix` (equality and sort/reverse are not semantics-preserving).

## Linter home

All of these go on **oxlint**. ESLint does not currently enable `eqeqeq`; do not add it there.

| Rule | Wiki estimate | Live count | Notes |
| --- | ---: | ---: | --- |
| `eslint/eqeqeq` | 14 src | 14 | Protobuf enums already compared with `===` elsewhere (`App.tsx`, `MainMenu.tsx`, DataFrame editing mode). Configure `{ "null": "ignore" }` so `streamlit-custom/use-strict-null-equality-checks` keeps owning `== null`. |
| `unicorn/no-array-sort` | 7 src (18 total) | 7 src / 11 tests | Prefer `toSorted()`. `deleteRows` currently mutates the caller’s `rows` array. |
| `unicorn/no-array-reverse` | 1–2 src | 1 src (`enforce-memo.ts`) / 3 tests | Prefer `toReversed()`. |

## Stay off

Later queue rows (string modernization, promises, type-imports, compiler/effect rules, Testing Library Wave 6). Do not enable oxlint `pedantic` / `style` / `restriction` categories wholesale.

## Intentional disables

None expected.

## Verification

```bash
cd frontend && yarn oxlint
make frontend-lint
cd frontend && yarn test <touched test files>
```
