# Frontend linting P2.2 implementation plan

## Queue

- **ID:** P2.2
- **Wave:** 2 — type-import hygiene
- **Slice:** `consistent-type-imports` on `frontend/lib/src` non-test files
- **Wiki:** https://github.com/streamlit/streamlit/wiki/2026-09-03-improving-frontend-linting

## Rules

| Rule | Home | Options |
| --- | --- | --- |
| `typescript/consistent-type-imports` | **oxlint** | `prefer: "type-imports"` (default), `fixStyle: "inline-type-imports"` |

Do **not** enable the same check on ESLint (`@typescript-eslint/consistent-type-imports`). Dual-error forks suppressions.

Do **not** enable `import/consistent-type-specifier-style` in this PR (would require the oxlint `import` plugin and would convert existing `import type { Foo }` forms). The queue row only names `consistent-type-imports`. Existing `import type` declarations already satisfy the rule.

Do **not** set `verbatimModuleSyntax` (wiki: own PR after Wave 2).

## Scope

Full `lib/src` non-test autofix was **298 files / ~1,677 lines** — over the 800-line split threshold.

This PR enables the rule only for `lib/src/components/widgets/**` (125 files, ~850 lines after oxfmt). Tests stay off.

Follow-up wiki row **P2.2b**: remaining `lib/src` non-test (elements, shared, core, render-tree, theme, util, …). Same `fixStyle: "inline-type-imports"`. Keep (and broaden) the `*.test.*` last-match-wins `off` override; it is staging, not a permanent exemption.

P2.3 (`lib` tests) removes that `off` override when tests are migrated. P2.4 (`app` + `connection` + remaining) stays off.

Live count before split: **632** findings in **300** non-test files under `lib/src` (widgets **299** / **125** files).

## Files to change

- `frontend/.oxlintrc.json` — override for `lib/src/components/widgets/**` only
- `frontend/lib/src/components/widgets/**` non-test — import-site cleanup (oxlint `--fix`, then `no-import-type-side-effects` for all-type imports)
- Wiki follow-up row **P2.2b** for leftover `lib/src` non-test

## Enable-then-clean

1. Add the oxlint override with `fixStyle: "inline-type-imports"`.
2. Inspect `--fix` on **one** file (`Form.tsx`) before applying repo-wide. Default `separate-type-imports` splits `from "react"` into two statements and would trip `eslint/no-duplicate-imports`.
3. Run `yarn oxlint:fix` from `frontend/`.
4. Format changed files (`oxfmt`).
5. If `git diff --stat` exceeds ~800 changed lines, keep one directory this run (`components/widgets` first), revert the rest, tighten the override glob, and add a `Not started` follow-up row for leftover `lib/src` non-test files. Do not leave P2.2 half-enforced.
6. Remaining violations: `oxlint-disable-next-line typescript/consistent-type-imports -- reason`.

## Stay off (later rows / do-not-enable)

- Wave 6 Testing Library debt (`no-node-access`, `no-container`, `prefer-presence-queries`, `no-unnecessary-act`, `no-manual-cleanup`, `render-result-naming-convention`)
- `prefer-implicit-assert` (P6.2/P6.3)
- oxlint `import` plugin / `import/no-cycle` (P7.1)
- `react/refs`, `react/set-state-in-effect`, `react/preserve-manual-memoization`, `vitest/require-mock-type-parameters`
- Wave 3 `no-unsafe-*` / `unbound-method`, Wave 4 nullish, Wave 5 compiler rules
- `no-magic-numbers`, pedantic/style/restriction categories wholesale

Config comments explain **why** a rule is scoped (tests and other packages still have type-import debt), not wiki IDs.

## Verification

```bash
make frontend-lint
cd frontend && yarn test lib/src/components/widgets
```

Done: `make frontend-lint` green; 115 widget test files / 3471 tests passed.

Config-only + mechanical import rewrite: no E2E / QA feature pass.

## Est. LOC

This run: 126 files, 474 insertions / 379 deletions (under the 1,000-line cap). Remaining `lib/src` non-test is P2.2b.
