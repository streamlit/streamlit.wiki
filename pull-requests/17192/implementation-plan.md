# Frontend linting P2.2b implementation plan

## Queue

- **ID:** P2.2b
- **Wave:** 2 — type-import hygiene
- **Slice:** `consistent-type-imports` on remaining `frontend/lib/src` non-test files (not widgets)
- **Wiki:** https://github.com/streamlit/streamlit/wiki/2026-09-03-improving-frontend-linting

## Rules

| Rule | Home | Options |
| --- | --- | --- |
| `typescript/consistent-type-imports` | **oxlint** | `prefer: "type-imports"` (default), `fixStyle: "inline-type-imports"` |

Do **not** enable the ESLint twin (`@typescript-eslint/consistent-type-imports`).
Do **not** enable `import/consistent-type-specifier-style` or `verbatimModuleSyntax`.

## Scope

P2.2 (#17179) already covers `lib/src/components/widgets`. Live remaining count before this PR: **333** findings in **175** non-test files.

Enable the rule for all `lib/src/**/*.ts(x)`. Broaden the staging `*.test.*` `off` override to all of `lib/src`. Drop it in P2.3.

If `git diff --stat` exceeds ~800 changed lines, keep one directory (elements first), revert the rest, and add a follow-up queue row.

P2.3 (`lib` tests) and P2.4 (`app` + `connection` + remaining packages) stay off.

## Enable-then-clean

1. Broaden the oxlint override with `fixStyle: "inline-type-imports"`.
2. Inspect `--fix` on **one** file (`AlertElement.tsx`) before applying repo-wide.
3. Run `yarn oxlint:fix` from `frontend/`.
4. Format changed files (`oxfmt`).
5. Remaining violations: `oxlint-disable-next-line typescript/consistent-type-imports -- reason`.

## Est. LOC

176 files, 517 insertions / 425 deletions (942 changed lines; under the 1,000-line cap).

## Verification

Done:

- `make frontend-lint` green (oxlint + ESLint + format)
- `yarn typecheck` in `frontend/lib` green
- `yarn test --exclude 'src/components/widgets/**'` — 177 files / 4940 tests passed

Config-only + mechanical import rewrite: no E2E / QA feature pass.

## Remaining disables

Three `typeof import()` return types in `StreamlitMarkdown/utils.ts` (lazy plugin loaders). `import type` cannot express `typeof import("mod")` without a static type-only namespace that TypeScript rejects in `typeof` position. Documented `oxlint-disable-next-line`.