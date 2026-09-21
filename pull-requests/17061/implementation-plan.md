# Frontend lint P1.7 implementation plan

Queue ID **P1.7** (Wave 1): Vitest correctness.
Est. LOC from wiki: &lt; 80. Split plan: not needed unless live counts blow past ~800.

## Rules / slice

| Rule | Linter | Notes |
| --- | --- | --- |
| `vitest/no-focused-tests` | **oxlint** | Already `"error"` from P0.2. Keep it. ESLint copy stays `"off"` (oxlint owns it; vendor tests keep the ESLint copy because oxlint ignores `lib/src/vendor/**`). |
| `vitest/no-duplicate-hooks` | **oxlint** | Style-category; not on by default. Cherry-pick as `"error"`. Wiki: 1 hit in `ColumnMenu.test.tsx` (two `beforeEach` in the same describe). |
| `vitest/require-to-throw-message` | **oxlint** | Correctness-category, currently `"off"`. Enable as `"error"`. Wiki ~10–12. Does not flag `.not.toThrow()`. `toThrow(TypeError)` already has an argument. |

Wave 6 Testing Library rules stay `"off"` (`no-node-access`, `no-container`, `prefer-presence-queries`, `no-unnecessary-act`, `no-manual-cleanup`, `render-result-naming-convention`). Do not add `prefer-implicit-assert`.

Do not enable anything in the wiki Do not enable list (`vitest/require-mock-type-parameters`, `prefer-expect-assertions`, `require-test-timeout`, `prefer-strict-equal`, `prefer-to-be*`, `max-expects`, `no-disabled-tests` as a global lock-in). Do not turn on oxlint `pedantic` / `style` / `restriction` categories wholesale.

## Files to change

- `frontend/.oxlintrc.json` — `"error"` for `no-duplicate-hooks` and `require-to-throw-message`
- `frontend/eslint.config.mjs` — explicitly `"off"` those two on the ESLint copy so the check is not duplicated if the recommended preset grows
- Tests that actually fire after enable-then-re-count (expected):
  - `frontend/lib/src/components/widgets/DataFrame/menus/ColumnMenu.test.tsx`
  - `frontend/lib/src/components/elements/Dialog/Dialog.test.tsx` (RTL `getBy*` throw assertions → `queryBy*` + `not.toBeInTheDocument()`)
  - `frontend/lib/src/SessionInfo.test.ts`
  - `frontend/lib/src/util/formatNumber.test.ts`
  - `frontend/lib/src/components/widgets/BidiComponent/utils/idBuilder.test.tsx`
  - `frontend/connection/src/utils.test.ts`
  - `frontend/connection/src/DefaultStreamlitEndpoints.test.ts`

Vendor `sprintfjs.test.ts` is ignored by oxlint; leave it.

## Enable-then-clean

Live oxlint count after enable (2026-09-21), then cleanup: **0 remaining**. Wiki estimate (~1 hook + ~10–12 throw messages) matched.

Cleanup:

1. `vitest/no-duplicate-hooks`: merge the two `beforeEach` blocks in `ColumnMenu.test.tsx`.
2. `vitest/require-to-throw-message`: add expected messages from source. Dialog absence checks use `queryBy*` + `not.toBeInTheDocument()` instead of `getBy*` throw (matches `frontend/AGENTS.md`).

No remaining disables. Est. LOC from wiki was &lt; 80; live diff is ~41 lines.

No autofix for these rules. Inspect `--fix` is N/A.

## Later-queue rules that stay off

- Wave 2 type-import rules
- Wave 3 `no-unsafe-*` / `unbound-method`
- Wave 4 nullish / unnecessary-condition
- Wave 5 `react/refs`, `react/set-state-in-effect`, `react/preserve-manual-memoization`
- Wave 6 Testing Library debt listed above
- `vitest/require-mock-type-parameters` (1650), other vitest style dumps

## Intentional disables

None expected. If Dialog `getBy*` throw is the only remaining shape, rewrite rather than disable.

## Verification

```bash
make frontend-lint
cd frontend && yarn test lib/src/components/widgets/DataFrame/menus/ColumnMenu.test.tsx \
  lib/src/components/elements/Dialog/Dialog.test.tsx \
  lib/src/SessionInfo.test.ts \
  lib/src/util/formatNumber.test.ts \
  lib/src/components/widgets/BidiComponent/utils/idBuilder.test.tsx \
  connection/src/utils.test.ts \
  connection/src/DefaultStreamlitEndpoints.test.ts
```
