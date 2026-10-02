# P3.3 implementation plan

- **Queue ID:** P3.3 (Wave 3 — typed safety, production only)
- **Rule:** `@typescript-eslint/no-unsafe-argument`
- **Linter:** ESLint (type-aware). Do not enable an oxlint copy.
- **Slice:** production `src` only. Live count before cleanup: **21** (18 in `lib`, 2 in `component-lib`, 1 in `connection`). Tests stay exempt.

## Why this rule

`any` passed into a typed parameter infects the callee. Production hits are small after P3.2 typed JSON/Arrow call/return sites. Prefer real types at the boundary over `as any`.

## Config

- Keep the rule `"off"` in the global TypeScript block so tests stay exempt.
- Enable as `"error"` in the existing production overlay (`**/src/**/*.ts(x)` ignoring `*.test.*`), next to `no-unsafe-call` / `no-unsafe-return`.
- Leave `"off"`: `no-unsafe-assignment` / `no-unsafe-member-access` (P3.6/P3.7), `unbound-method` (P3.5).

## What we did

- Wash `JSON.parse` / `MessageEvent.data` / Arrow `Field.type` through `unknown` (or a concrete target) before passing them to typed APIs.
- Narrow Arrow `Field.type` with `ArrowDataType.isTimestamp` / `isTime` / `isDuration` / `isDecimal` for unit, timezone, and scale.
- `migratePlotlyMapboxFigure` now accepts `unknown` wire JSON; non-records warn and become an empty figure.
- `reconstructMixedData` accepts `unknown` so mixed JSON does not need a call-site assertion.
- Websocket `message` events that are not `ArrayBuffer` take `FATAL_ERROR` (`binaryType` is already `"arraybuffer"`).
- No remaining `eslint-disable` for this rule.

## Later-wave rules that stayed off

- `no-unsafe-assignment`, `no-unsafe-member-access`
- `unbound-method`, `no-misused-spread`, `ban-ts-comment` description tightening
- Wave 4–6 rules, including Testing Library debt

## Verification

```bash
make frontend-lint
make frontend-types
make check
```

Est. LOC: ~190 changed (under the 1,000 cap). No split needed.
