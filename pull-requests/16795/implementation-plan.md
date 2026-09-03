# P0.1 — Restore Testing Library rules without the noisy ones

- **Queue ID:** P0.1
- **Wave:** 0 (config correctness)
- **Slice:** Fix the discarded `testingLibrary.configs["flat/react"]` `rules` spread. Enable 0-hit recommended Testing Library rules plus `testing-library/no-wait-for-multiple-assertions` (~11 tests). Keep `no-node-access`, `no-container`, and `prefer-implicit-assert` off.

## Tooling

| Rule / change | Linter | Notes |
| --- | --- | --- |
| Restore `...testingLibrary.configs["flat/react"].rules` | ESLint | Testing Library is not an oxlint plugin. Custom `streamlit-custom/*` stays on ESLint. |
| `testing-library/no-wait-for-multiple-assertions` | ESLint | Enable (comes from recommended). Split multi-assert `waitFor` callbacks. |
| 0-hit recommended `testing-library/*` rules | ESLint | Come free with the spread. |
| `testing-library/no-node-access` | ESLint **off** | P6.4 (~316). |
| `testing-library/no-container` | ESLint **off** | P6.5 (~25). |
| `testing-library/prefer-implicit-assert` | ESLint **off** | P6.2 / P6.3 (~342). Not in the recommended preset; keep explicit off. |
| `prefer-presence-queries`, `no-unnecessary-act`, `no-manual-cleanup` | ESLint **off** | P6.1 — do not steal that row. |
| `render-result-naming-convention` | ESLint **off** | P6.6. |
| `prefer-screen-queries` | ESLint **warn** | Keep current Streamlit override (recommended is error). |
| `prefer-user-event`, `prefer-find-by` | ESLint **error** | Already on; keep. |

Do not enable oxlint `pedantic` / `style` / `restriction`. Do not duplicate these rules in oxlint.

## Files

- `frontend/eslint.config.mjs` — restore preset `rules` spread; explicit offs; keep Streamlit test overrides.
- Test files that fail `no-wait-for-multiple-assertions` (expected ~11). Live list after enable.

## Enable-then-clean

1. Spread recommended Testing Library rules inside the test `rules` object.
2. Immediately `"off"` noisy / later-queue rules listed above.
3. Keep `prefer-screen-queries` as `warn`, `prefer-user-event` / `prefer-find-by` as `error`.
4. Run ESLint on `**/*.test.ts(x)` and confirm only `no-wait-for-multiple-assertions` (plus any stale 0-hit surprises) remain.
5. Split each multi-assert `waitFor` into one assertion per `waitFor` (or a single combined assertion when they are the same condition). No unattended `--fix` for this rule.
6. Intentional disables: `eslint-disable-next-line testing-library/no-wait-for-multiple-assertions -- reason` only when splitting would hide a real race. Prefer splitting.

## Verification

```bash
make frontend-lint
cd frontend && yarn oxlint
# After listing violating tests:
cd frontend && yarn test <changed test files>
yarn exec eslint --print-config lib/src/components/widgets/Button/Button.test.tsx
```

Config-only + test assertion structure. No E2E / `/qa-testing-feature`. No `tsconfig` / type changes, so skip `make frontend-types`.

## Est. LOC

Config ~20 lines + ~11 test `waitFor` splits. Well under 800. No split plan.
