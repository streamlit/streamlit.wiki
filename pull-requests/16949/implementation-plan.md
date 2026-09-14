# Frontend lint P1.4 implementation plan

## Queue

- **ID:** P1.4
- **Wave:** 1 — tiny correctness (oxlint-first)
- **Row:** Promises (oxlint plugin)
- **Est. LOC:** < 80 (live diff ~200 including tests; under the 1k cap)

## Rules / slice

| Rule | Linter | Live count after enable | Cleanup |
| --- | --- | ---: | --- |
| `promise/catch-or-return` | **oxlint** | 1 | `App.tsx` floated `Promise.resolve().then(...)`. Replaced with `queueMicrotask` and per-handler try/catch + `LOG.error`. |
| `promise/always-return` | **oxlint** | 13 | Last `.then()` callbacks now return on every path so a following `.catch()` sees failures. `FileUploader` extracted replace-existing-file out of `then()` because `try/finally` inside the callback is a false positive. |
| `eslint/no-promise-executor-return` | **oxlint** | 20 (0 src / 20 tests+helpers) | Concise `new Promise(resolve => setTimeout(resolve, n))` implicitly returns the timer id. Use a block body. Never-resolving executor is `() => { /* ... */ }` instead of `() => undefined`. |

Not enabling other promise-plugin rules (`avoid-new`, `no-nesting`, `prefer-await-to-then`, `prefer-catch`, …).

## Oxlint vs ESLint

- All three live in oxlint only.
- `no-promise-executor-return` is not in `eslint.configs.recommended` and is not listed in `frontend/eslint.config.mjs`.
- `make frontend-lint` (oxlint + per-workspace eslint `--max-warnings 0`) is green.

## Files

- `frontend/.oxlintrc.json`
- `frontend/app/src/App.tsx` — script-finished fan-out
- Source `.then()` sites in lib/app/connection
- Test `new Promise` executors (block bodies)

## Must stay off

Later queue rows unchanged: P1.5–P1.7, Wave 2 type-imports, Wave 5 react refs/effects, Wave 6 Testing Library noisy rules, `prefer-implicit-assert`, do-not-enable list, oxlint `pedantic` / `style` / `restriction`.

## Verification

- `cd frontend && yarn oxlint` — 0 findings
- `make frontend-lint` — green
- Targeted vitest: 19 files / 883 tests passed

## Intentional disables

None for the new rules. `component-lib/src/test_utils.ts` keeps the existing `no-restricted-globals` disable on `setTimeout` (moved onto the `setTimeout` line after the executor became a block).
