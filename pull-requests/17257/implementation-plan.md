# P3.5 implementation plan

- **Queue ID:** P3.5 (Wave 3 — typed safety, production only)
- **Rule:** `@typescript-eslint/unbound-method`
- **Linter:** ESLint (type-aware). Do not enable an oxlint copy.
- **Slice:** production `src` only. Live count after enable: **49**. Tests stay exempt.
- **Est. LOC:** well under 1,000. No split.

## Why this rule

Extracting a class/interface method (`obj.method` passed as a value) drops `this`.
Hottest cluster is `AudioInput*` (17), then Floating UI `refs.setFloating` /
`setReference`. Tests are `expect(obj.method)` noise and stay off.

## Config

- Keep `"@typescript-eslint/unbound-method": "off"` in the global TypeScript
  block so tests stay exempt.
- Enable as `"error"` in the existing production overlay
  (`**/src/**/*.ts(x)` ignoring `*.test.*`).
- Leave `"off"`: `no-unsafe-assignment` / `no-unsafe-member-access` (P3.6/P3.7),
  `ban-ts-comment` description tightening (P3.8/P3.9).
- Leave Wave 4–6 rules off, including Testing Library debt.

## What we did

1. Enable the rule; live count was 49 (matches the wiki upper bound).
2. `useFloatingOverlay` now returns bound `setFloating` / `setReference`
   callbacks. Overlay and `ref={...}` call sites use those instead of
   `refs.setFloating` / `refs.setReference` (Floating UI types those as
   methods; the rule looks through intersections, so retyping `refs` is not
   enough).
3. Callback props and `WaveformController` use function properties instead of
   method signatures (`Header`, AudioInput action buttons).
4. `AudioInput` calls controller methods instead of destructuring them.
5. Range calendar seeds `anchorDate` via `state.setAnchorDate(...)` (a call).
6. Screen-cast support check uses `'getUserMedia' in mediaDevices`.
7. Luma canvas prototype patch keeps extracting the original method; disable
   with reason because `.bind(prototype)` would lock `this` incorrectly.

## Later-wave rules that stay off

- `no-unsafe-assignment`, `no-unsafe-member-access`
- `ban-ts-comment` `allow-with-description`
- Wave 4–6 rules, including Testing Library debt
- `method-signature-style` globally (P7.4)

## Verification

```bash
make frontend-lint
make frontend-types
cd frontend && yarn test <touched test files>
```
