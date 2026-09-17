# Frontend lint P1.6 implementation plan

Queue ID **P1.6** (Wave 1): iframe listeners + fragments + duplicates.
Est. LOC from wiki: &lt; 80. Split plan: not needed unless live counts blow past ~800.

## Rules / slice

| Rule | Linter | Notes |
| --- | --- | --- |
| `unicorn/prefer-add-event-listener` | **oxlint** | Prefer `addEventListener` over `on*` assignment. Wiki estimate ~6 (iframe / postMessage). Do not unattended `--fix` if it exists later; inspect each site (cleanup / `once` / MediaRecorder). |
| `react/jsx-no-useless-fragment` | **oxlint** | Oxlint twin of `@eslint-react/jsx-no-useless-fragment`. Keep the ESLint copy `"off"` so the check is not duplicated. Cherry-pick this pedantic rule; do not enable the pedantic category. |
| `eslint/no-duplicate-imports` | **oxlint** | Type-import wave (P2.1–P2.4) has not landed. Enable now. Default options first (merge type+value from the same module). |

Wave 6 Testing Library rules stay `"off"` (`no-node-access`, `no-container`, `prefer-presence-queries`, `no-unnecessary-act`, `no-manual-cleanup`, `render-result-naming-convention`). Do not add `prefer-implicit-assert`.

Do not enable anything in the wiki Do not enable list. Do not turn on oxlint `pedantic` / `style` / `restriction` categories wholesale.

## Files to change

- `frontend/.oxlintrc.json` — enable the three oxlint rules
- `frontend/eslint.config.mjs` — keep `@eslint-react/jsx-no-useless-fragment` off; comment that oxlint owns fragments
- Source/tests that actually fire after enable-then-re-count

## Enable-then-clean

Live oxlint count after enable (2026-09-17): **34** (21 fragments, 7 duplicate imports, 6 event listeners). Wiki estimates were close.

Cleanup:

1. `react/jsx-no-useless-fragment`: empty `<></>` → `null`; unwrap single-child wrappers; return `children` / `elements` directly. Return types widened to `ReactNode` or `ReactElement | null` where needed.
2. `unicorn/prefer-add-event-listener`: Image/script/link/MediaRecorder `on*` → `addEventListener`. BidiComponent effects use named handlers plus `removeEventListener` so `@eslint-react/web-api-no-leaked-event-listener` stays green. Image/MediaRecorder test mocks gained a small EventTarget subset.
3. `eslint/no-duplicate-imports`: merge type+value imports from the same module (inline `type` specifiers). Type-import wave (P2) has not landed.

No remaining disables. Est. LOC from wiki was &lt; 80; live diff is ~430 lines including tests/mocks, under the 1k cap.

## Later-queue rules that stay off

- Wave 2 type-import rules (`typescript/no-import-type-side-effects`, `typescript/consistent-type-imports`)
- Wave 5 `react/refs`, `react/set-state-in-effect`, `react/preserve-manual-memoization`
- Wave 6 Testing Library debt listed above
- `vitest/require-mock-type-parameters`, `vitest/require-to-throw-message` (P1.7), other vitest style dumps

## Intentional disables

Documented in the PR if any remain after cleanup (e.g. MediaRecorder `onerror` if `addEventListener` is not equivalent).
