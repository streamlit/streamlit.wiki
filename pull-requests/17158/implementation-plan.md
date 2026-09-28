# P2.1 — `no-import-type-side-effects`

## Queue

- **ID:** P2.1
- **Wave:** 2 (type-import hygiene)
- **Slice:** Enable oxlint `typescript/no-import-type-side-effects` and clean 36 live findings (wiki listed 37; re-counted).
- **Linter:** oxlint only. Do not enable `@typescript-eslint/no-import-type-side-effects` in ESLint (same check; dual-error would fork suppressions).

## Why this rule

`import { type A, type B } from "mod"` is not a type-only import. Under `verbatimModuleSyntax` (planned after Wave 2), TypeScript strips the specifiers and leaves `import "mod"` — a runtime side-effect import. Top-level `import type { A, B }` is fully erased.

This PR is a prerequisite for P2.2–P2.4 (`consistent-type-imports`).

## Files to change

- `frontend/.oxlintrc.json` — enable `typescript/no-import-type-side-effects`: `"error"`
- Source/test files with all-inline-type named imports (36 sites across `app`, `lib`, `connection`, `utils`, `component-lib`)

Do not change `frontend/eslint.config.mjs`.

## Enable-then-clean

1. Add the oxlint rule.
2. Inspect `--fix` on one file (`lib/src/FileUploadClient.ts`: `import { type FileURLs, type FileURLsResponse }` → `import type { FileURLs, FileURLsResponse }`).
3. Apply oxlint `--fix` for this rule only if the one-file transform is semantics-preserving (it is: moves `type` from specifiers to the import keyword).
4. Spot-check mixed imports (`import { type T, U }`) are left alone.
5. Remaining hits: `oxlint-disable-next-line typescript/no-import-type-side-effects -- reason` only if a side-effect import is intentional.

## Keep off (later queue rows)

- `typescript/consistent-type-imports` (P2.2–P2.4)
- Wave 6 Testing Library debt (`no-node-access`, `no-container`, `prefer-presence-queries`, `no-unnecessary-act`, `no-manual-cleanup`, `render-result-naming-convention`)
- Wave 3–5 type-aware / compiler rules
- Do-not-enable list (magic numbers, vitest style, etc.)

## Intentional disables

None expected. Every live hit is an all-type named import that should become `import type`.

## Verification

```bash
make frontend-lint
# Config-only / mechanical import rewrite; no unit-test behavior change.
```

No `make frontend-types` unless tsconfig changes (it does not). No E2E / QA.

## Est. LOC

~40 lines (1 config + 36 one-line import rewrites). No split.
