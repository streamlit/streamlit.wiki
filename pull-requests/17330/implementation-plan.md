# P3.9 — `ban-ts-comment` descriptions in tests

Wave 3. Require a description on every test `@ts-expect-error`, matching production (P3.8 / #17321).

## Rules

- ESLint `@typescript-eslint/ban-ts-comment` (type-aware; stays on ESLint).
- Set base `ts-expect-error` to `"allow-with-description"`.
- Keep `ts-ignore` banned, and `ts-nocheck` / `ts-check` allowed.
- Do not add an oxlint copy. Do not enable any later-wave rules.

## Live count

194 bare `// @ts-expect-error` directives in tests (wiki “180” is stale):

| Workspace | Bare | Hottest file |
| --- | ---: | --- |
| app | 92 | `App.test.tsx` |
| lib | 71 | `ComponentInstance.test.tsx` (20) |
| connection | 30 | `WebsocketConnection.test.tsx` (18) |
| component-lib | 1 | `streamlit.test.ts` |

Already-described directives stay as they are. The prose mention in `connection/src/utils.test.ts` is not a directive.

194 same-line description edits plus the config comment is under the 1,000-line cap, so this PR finishes P3.9. No follow-up row.

## Config

`frontend/eslint.config.mjs`:

- Base rule: `"ts-expect-error": "allow-with-description"`.
- Production overlay already requires descriptions and ignores `*.test.*`. Update its comment so it no longer says tests are exempt. Keep the overlay copy because that block replaces rule options and must still ban `ts-ignore`.

## Cleanup

Append ` - <mismatch>` on the directive line. Same style as existing test comments (`// @ts-expect-error - props are private`). Descriptions name the mismatch: private members, vitest mock fields, `Window` gaps, required props, and similar. No behavior changes.

`@ts-nocheck` in `MetricsManager.test.ts` stays allowed. Removing it is outside this row.

## Later rows that stay off

Wave 4–7 rules, Testing Library debt (`no-node-access`, `no-container`, `prefer-presence-queries`, `no-unnecessary-act`, `no-manual-cleanup`, `render-result-naming-convention`), and `prefer-implicit-assert`.

## Verify

```bash
make frontend-lint
```

Comment-only test edits; no e2e.
