# P0.2 implementation plan

## Queue

- **ID:** P0.2
- **Wave:** 0 (config correctness)
- **Est. LOC:** config only
- **Slice:** Add oxlint `react`, `vitest`, and `promise` plugins; lock in zero-violation oxlint rules from the flip-the-switch list; keep high-count plugin correctness rules off until their own rows.

## Rules and home

Prefer oxlint. Do not error the same check in both linters.

### Enable in oxlint (this PR)

| Rule | Category | Notes |
| --- | --- | --- |
| `unicorn/prefer-keyboard-event-key` | style | Keeps the #16749 `keyCode` → `event.key` cleanup |
| `unicorn/prefer-array-some` | pedantic | |
| `unicorn/prefer-array-flat-map` | perf | |
| `unicorn/prefer-date-now` | pedantic | |
| `unicorn/prefer-regexp-test` | pedantic | |
| `unicorn/prefer-object-from-entries` | style | |
| `unicorn/prefer-modern-dom-apis` | style | |
| `eslint/prefer-const` | style | Not in ESLint recommended |
| `eslint/array-callback-return` | pedantic | Not in ESLint recommended |
| `eslint/preserve-caught-error` | suspicious | Already error in ESLint recommended → turn ESLint copy off |
| `react/no-unstable-nested-components` | suspicious | Matches `@eslint-react/no-nested-component-definitions` → turn ESLint copy off |
| `unicorn/no-abusive-eslint-disable` | restriction | File-wide disable without a rule list |
| `unicorn/require-post-message-target-origin` | suspicious | |
| `vitest/no-focused-tests` | correctness | Already in ESLint vitest recommended → turn ESLint copy off |
| `vitest/no-commented-out-tests` | suspicious | Already in ESLint vitest recommended → turn ESLint copy off |

Skip `vitest/no-disabled-tests` (wiki: optional; `it.skip` may be a tracked TODO). Leave the ESLint recommended `warn` as-is.

ESLint-only flip-the-switch rows stay for **P0.3** (`void-use-memo`, DOM iframe/button rules, `no-mixed-enums`, Testing Library async guards, other 0-hit ESLint bug-class rules).

### Stay off (oxlint)

| Rule | Why |
| --- | --- |
| `react/refs` | Refs during render; cleanup in Wave 5 |
| `react/set-state-in-effect` | Widget state-sync patterns; cleanup in Wave 5 |
| `react/preserve-manual-memoization` | ChatInput compiler opt-outs; cleanup in Wave 5 |
| `vitest/require-mock-type-parameters` | ~1650 `vi.fn()` sites; noise vs value |
| `vitest/require-to-throw-message` | Later Vitest correctness row (P1.7) |
| `react/void-use-memo` | P0.3 ESLint lock-in |
| `react/exhaustive-deps` | ESLint `react-hooks/exhaustive-deps` already owns this |
| Other React compiler correctness (`set-state-in-render`, `purity`, `use-memo`, …) | Experimental compiler analysis; Wave 5 |
| `react/static-components` | ESLint `@eslint-react/static-components` already owns this |
| Vitest recommended twins (`expect-expect`, `valid-expect`, …) | ESLint vitest recommended already owns these |
| Promise `always-return` / `catch-or-return` | Not correctness; leave unset until P1.4 |

Adding the plugins enables each plugin's **correctness** set. After the config change, re-count and `"off"` anything that fires and belongs to a later row or is high-count. 0-hit plugin correctness can stay on as lock-ins.

Do **not** enable `pedantic` / `style` / `restriction` categories wholesale. Do **not** add `import` or `react-perf` plugins.

## Files

- `frontend/.oxlintrc.json` — plugins, offs, flip-the-switch enables. Pre-commit `check-json` forbids comments, so "why off" notes live here and in `eslint.config.mjs`.
- `frontend/eslint.config.mjs` — turn off ESLint copies now owned by oxlint
- Source/tests: only if enable-then-re-count finds a handful of hits on a supposed 0-hit rule

## Enable-then-clean

1. Update configs.
2. Run `cd frontend && yarn oxlint` (or workspace `yarn lint` for eslint overlap).
3. Re-count. Wiki counts are upper bounds.
4. Autofix only if semantics-preserving; inspect one file first. Do not unattended-fix `eqeqeq`, nullish, sort/reverse, or compiler/effect/ref rules (none of those are in this row).
5. Remaining hits: `oxlint-disable-next-line` / `eslint-disable-next-line` with `-- reason`, or `"off"` with a why-comment if the rule is later-queue / high-noise.
6. Stay under ~800 changed lines; this row should be config-only.

## Later rows that must stay off

Wave 1+ oxlint work (`eqeqeq`, array mutation, string modernization, promise always-return/catch-or-return, type-imports, import/no-cycle, react-perf, vitest require-to-throw-message / no-duplicate-hooks) and Wave 6 Testing Library debt. P0.3 ESLint zero-cost guards.

## Intentional disables

None expected. If a 0-hit rule has a handful of real findings, fix or disable-with-reason in this PR.

## Verification

```bash
make frontend-lint
```

Config-only: no new unit tests, no E2E, no `make frontend-types` unless tsconfig changes.

## Est. LOC

Config only (`frontend/.oxlintrc.json` + a few ESLint offs). No split plan.
