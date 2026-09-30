# P2.3 implementation plan

- **Queue ID:** P2.3 (Wave 2 — type-import hygiene)
- **Slice:** all `frontend/lib/src/**/*.test.ts(x)` (180 files; 278 live findings)
- **Rule:** oxlint `typescript/consistent-type-imports` with `fixStyle: "inline-type-imports"`
- **Not ESLint:** oxlint only (same as P2.2 / P2.2b)

## Config

- Production `lib/src/**/*.{ts,tsx}` already errors the rule.
- Removed the last-match-wins `lib/src/**/*.test.*` `"off"` override so tests inherit the error.
- Did not enable `verbatimModuleSyntax`.
- Left Wave 6 Testing Library rules off.

## Enable-then-clean

1. Inspected `--fix` on `Button.test.tsx`: inline `type` on mixed imports. Semantics-preserving.
2. Applied oxlint `--fix` across `lib/src`, then a second `--fix` so all-type imports became top-level `import type` (`no-import-type-side-effects`).
3. Seven `typeof import()` sites in `vi.mock` / `importActual` are not autofixed. Rewrote to `import type * as Namespace` + `typeof Namespace` (same pattern as markdown plugin loaders in P2.2b).
4. Diff stayed under the split cap (~670 lines / 181 files), so the test override is gone and no P2.3b row is needed.

## Intentional disables

None.

## Verification

- `make frontend-lint` green
- Targeted vitest: typeof-import rewrites + Button/FileUploader/AudioInput/FileDropzone
