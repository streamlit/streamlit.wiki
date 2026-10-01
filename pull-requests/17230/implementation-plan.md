# P3.2 implementation plan

- **Queue ID:** P3.2 (Wave 3 — typed safety, production only)
- **Rules:** `@typescript-eslint/no-unsafe-call`, `@typescript-eslint/no-unsafe-return`
- **Linter:** ESLint (type-aware). Do not enable an oxlint copy.
- **PR:** [#17230](https://github.com/streamlit/streamlit/pull/17230)
- **Slice:** production `src` only. Live count after enable: **48** (45 in `lib`, 3 in `component-lib`). Tests stay exempt.

## Why these rules

`any` that is called or returned infects every caller. Production hits are small
compared with assignment/member-access, so this is the first `no-unsafe-*`
lock-in. Prefer real types at the boundary over `as any`.

## Config

- Keep both rules `"off"` in the global TypeScript block so tests stay exempt.
- Enable both as `"error"` in the existing production overlay
  (`**/src/**/*.ts(x)` ignoring `*.test.*`).
- Leave `"off"`: `no-unsafe-argument` (P3.3), `no-unsafe-assignment` /
  `no-unsafe-member-access` (P3.6/P3.7), `unbound-method` (P3.5).
- Leave Wave 4–6 rules off. Leave Wave 6 Testing Library debt off.

## What we did

- Typed JSON.parse / JSON5.parse / JSON.stringify replacers as `unknown`
  (or a concrete target type) instead of letting `any` flow.
- Typed Apache Arrow `Vector.get()` returns as `DataType` / `string` at the
  library boundary.
- Removed empty `@loaders.gl/*` ambient modules so shipped types apply;
  typed `native-file-system-adapter` with `showSaveFilePicker`.
- Dynamic CCv2 `import(moduleUrl)` is asserted as a default-export renderer.
- Plotly fullscreen mode-bar button sets `title` (required by `ModeBarButton`).
- No remaining `eslint-disable` for these two rules.

## Later-wave rules that stayed off

- `no-unsafe-argument`, `no-unsafe-assignment`, `no-unsafe-member-access`
- `unbound-method`, `no-misused-spread`, `ban-ts-comment` description tightening
- Wave 4–6 rules, including Testing Library debt

## Verification

```bash
make frontend-lint
make frontend-types
cd frontend && yarn test <touched test files>
```

Est. LOC: ~230 changed (under the 1,000 cap). No split needed.
