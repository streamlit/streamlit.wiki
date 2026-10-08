# P3.8 — `ban-ts-comment` descriptions (src)

Wave 3. Require a description on production `@ts-expect-error` directives. Tests stay undescribed until P3.9.

## Rule home

ESLint only (`@typescript-eslint/ban-ts-comment`). This check is comment text, but the wiki assigns it to ESLint and oxlint does not currently enable a twin. Do not add `typescript/ban-ts-comment` to `.oxlintrc.json`.

## Config

`frontend/eslint.config.mjs` production overlay (`**/src/**/*.{ts,tsx}`, ignoring `*.test.*`):

- `"ts-expect-error": "allow-with-description"` (default minimum length 3)
- Keep `"ts-ignore": true` (banned), `"ts-nocheck": false`, `"ts-check": false`

The base config stays `"ts-expect-error": false` so tests and P3.9 are unchanged. Flat-config overrides replace the whole option object, so the overlay must repeat the other directive flags.

## Live count

18 production `@ts-expect-error` (wiki upper bound was 19). 6 already have descriptions. 12 need one:

- `app/src/App.tsx` (4)
- `app/src/components/Sidebar/Sidebar.tsx` (1)
- `lib/src/test_util.tsx` (2) — test helper, not a `*.test.*` file, so the src overlay covers it
- `lib/src/components/core/Block/utils.ts` (1; the other already explains itself)
- `lib/src/components/widgets/DataFrame/hooks/useCustomRenderer.ts` (1)
- `lib/src/theme/utils.ts` (3)

No `@ts-ignore` or production `@ts-nocheck`.

## Later rows that stay off

- P3.9 test descriptions: do not require descriptions in `**/*.test.*`
- Wave 4–7 rules, including `prefer-nullish-coalescing`, `no-unnecessary-condition`, React compiler/effect rules, Testing Library debt
- Do not enable oxlint `pedantic` / `style` / `restriction`

## Verification

```bash
cd frontend && yarn exec eslint --no-cache --max-warnings 0 \
  app/src/App.tsx app/src/components/Sidebar/Sidebar.tsx \
  lib/src/test_util.tsx lib/src/theme/utils.ts \
  lib/src/components/core/Block/utils.ts \
  lib/src/components/widgets/DataFrame/hooks/useCustomRenderer.ts
make frontend-lint
cd frontend && yarn test \
  lib/src/theme/utils.test.ts \
  lib/src/components/core/Block/utils.test.ts \
  app/src/components/Sidebar/Sidebar.test.tsx
```

Comment-only plus config. No E2E. Est. LOC well under 800.
