# P2.4 implementation plan

- **Queue ID:** P2.4 (Wave 2 — type-import hygiene)
- **Slice:** remaining frontend packages (`app`, `connection`, `component-lib`, `utils`, `eslint-plugin-streamlit-custom`; `component-v2-lib` and `app/vite-plugins` had 0 findings)
- **Rule:** oxlint `typescript/consistent-type-imports` with `fixStyle: "inline-type-imports"`
- **Not ESLint:** oxlint only (same as P2.2 / P2.2b / P2.3)

## Config

- Promoted the rule from the `lib/src`-only override to top-level `.oxlintrc.json` rules.
- Removed the override block. Wave 2 for this rule is complete.
- Did not enable `verbatimModuleSyntax`.
- Left Wave 6 Testing Library rules off.

## Enable-then-clean

1. Inspected `--fix` on `DeployListElement.tsx`: inline `type` on mixed/all-type imports. Semantics-preserving.
2. Applied oxlint `--fix`, then a second `--fix` so all-type imports became top-level `import type` (`no-import-type-side-effects`).
3. Seven `typeof import()` sites in `vi.mock` / `importOriginal` are not autofixed:
   - `connection/src/utils.test.ts` uses `import type * as StreamlitUtils` (P2.3 pattern).
   - App tests cannot import `~lib/*`; typed `importActual` from already-imported class constructors.
   - An axios namespace import is blocked by the `CancelToken` restriction; used `importOriginal<{ default: typeof axios }>()`.
4. Diff stayed under the split cap (~529 lines / 92 files), so no P2.4b row is needed.

## Intentional disables

None.

## Verification

- `make frontend-lint` green
- `make check` green (1104 tests in changed packages)
- Targeted vitest for the `typeof import()` rewrites
