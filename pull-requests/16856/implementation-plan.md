# P0.3 — ESLint zero-cost guards

Queue ID: **P0.3** (Wave 0 — config correctness)
Wiki: https://github.com/streamlit/streamlit/wiki/2026-09-03-improving-frontend-linting

## Slice

Enable ESLint lock-in rules that currently have ~0 production violations (plus one `no-unstable-default-props` test helper). Same PR as any cleanup.

## Linter home

All of these stay on **ESLint**. Do not error the same check in oxlint.

| Rule | Home | Notes |
| --- | --- | --- |
| `react-hooks/void-use-memo` | ESLint | Oxlint `react/void-use-memo` stays `"off"` (avoid dual-error). |
| `@eslint-react/dom-no-missing-iframe-sandbox` | ESLint | Not in `recommended-type-checked`. |
| `@eslint-react/dom-no-unsafe-target-blank` | ESLint | Not in `recommended-type-checked`. |
| `@eslint-react/dom-no-missing-button-type` | ESLint, **src only** | Tests have ~29 implicit `type="submit"` buttons. |
| `@typescript-eslint/no-mixed-enums` | ESLint (type-aware) | |
| `@eslint-react/no-unstable-default-props` | ESLint | Fix the 1 test helper in this PR. |
| `no-self-compare`, `no-return-assign`, `no-sequences`, `no-template-curly-in-string`, `no-extend-native`, `guard-for-in`, `default-case-last`, `no-labels` | ESLint core | `ForInStatement` / `LabeledStatement` already banned via `no-restricted-syntax`; still enable the dedicated rules. |
| `import-x/no-self-import`, `import-x/no-useless-path-segments`, `import-x/no-empty-named-blocks` | ESLint | Wiki listed `no-empty-named-blocks` (import-x). |

Already `"error"` from presets (do not re-enable / do not duplicate):

- `@typescript-eslint/no-array-delete`
- `testing-library/no-wait-for-side-effects`
- `testing-library/await-async-queries`
- `testing-library/await-async-events`

## Files to change

- `frontend/eslint.config.mjs` — enable the rules; src-only overlay for `dom-no-missing-button-type`
- Likely one test helper for `no-unstable-default-props` (enable-then-count)
- Any other hits that the wiki 0-count missed: fix or disable-with-reason

## Enable-then-clean

1. Add the rules to `eslint.config.mjs`.
2. Run workspace ESLint / `make frontend-lint` and clean what actually fires.
3. Autofix only when semantics-preserving. Inspect one file first.
4. Remaining violations: `eslint-disable-next-line <rule> -- reason`.

## Must stay off (later queue rows)

Do not enable Wave 6 Testing Library debt: `no-node-access`, `no-container`, `prefer-presence-queries`, `no-unnecessary-act`, `no-manual-cleanup`, `render-result-naming-convention`. Do not add `prefer-implicit-assert`.

Do not turn on oxlint `pedantic` / `style` / `restriction`. Leave compiler/effect rules (`react-hooks/refs`, `set-state-in-effect`, oxlint twins) off.

## Verification

```bash
make frontend-lint
# Targeted tests only if a helper/source file is edited:
cd frontend && yarn test path/to/File.test.tsx
```

No E2E. Config-only / tiny mechanical PR.

## Est. LOC

Config-only plus at most a handful of source/test edits. Well under 800 / 1,000.
