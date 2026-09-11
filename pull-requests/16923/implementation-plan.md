# P1.3 — String / index modernization

Queue ID: **P1.3** (Wave 1 — tiny correctness)
Wiki: https://github.com/streamlit/streamlit/wiki/2026-09-03-improving-frontend-linting

## Slice

Enable oxlint `unicorn/prefer-string-replace-all`, `unicorn/prefer-string-slice`, `unicorn/prefer-at`, and `unicorn/prefer-includes`, and fix the live findings in the same PR.

`NumberInput` is not in this PR (`prefer-number-properties` is P1.5).

## Linter home

All four rules go on **oxlint** (unicorn plugin already loaded). ESLint copies stay off. `lodash/prefer-includes` stays off — that is a lodash-vs-native policy.

| Rule | Wiki estimate | Live count | Notes |
| --- | ---: | ---: | --- |
| `unicorn/prefer-string-replace-all` | 29 src (43 total) | 29 src / 44 total | Autofix. Literal `/x/g` → `replaceAll("x", …)`; character-class / unicode regexes keep the regex. |
| `unicorn/prefer-string-slice` | 11 src (16 total) | 11 src / 16 total | Autofix only for `substring(1)`. Remaining `substring` → `slice` by hand. All sites used non-negative start ≤ end, so behavior matches. |
| `unicorn/prefer-at` | 15 src (36 total) | 15 src / 36 total | Default options (last-element patterns only). `.at()` is `T \| undefined`; add guards instead of `!` (`no-non-null-assertion`). NodeList has no `.at()` in our TS DOM lib → `Array.from(nodes).at(-1)`. |
| `unicorn/prefer-includes` | 5 src | 6 src | Suggestion-only; applied the oxlint replacements, including `?.includes(…) === true` for optional `indexOf >= 0`. |

## Files to change

- `frontend/.oxlintrc.json` — enable the four unicorn rules
- Source/tests that oxlint reported after enablement (48 files)

## Stay off

- `prefer-number-properties`, `prefer-set-has`, `prefer-logical-operator-over-ternary` (P1.5)
- Promise, type-import, compiler/effect, Testing Library Wave 6 rules
- Oxlint `pedantic` / `style` / `restriction` categories wholesale
- Do not duplicate these checks in ESLint

## Intentional disables

None. NodeList last-element access uses `Array.from(…).at(-1)` instead of a disable.

## Verification

```bash
cd frontend && yarn oxlint
make frontend-lint
cd frontend && yarn test <touched test files>
yarn workspaces foreach --all --parallel run typecheck
```

Est. LOC: < 200 wiki / ~284 live (well under 1,000).
