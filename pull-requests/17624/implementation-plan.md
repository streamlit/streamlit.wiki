# Frontend lint P4.5e — `no-unnecessary-condition` outside `lib`

- **Queue ID:** P4.5e (Wave 4 — falsy / nullish correctness)
- **Wiki:** https://github.com/streamlit/streamlit/wiki/2026-09-03-improving-frontend-linting
- **Rule:** `@typescript-eslint/no-unnecessary-condition` (type-aware, so it stays on **ESLint**; no oxlint twin is enabled)
- **Slice:** non-test source in `app`, `connection`, `utils`, `eslint-plugin-streamlit-custom`, plus `component-lib` and `component-v2-lib` (already clean). Tests (`*.test.ts(x)`) stay off.

## Config change

`frontend/eslint.config.mjs`: widen the existing block from `files: ["lib/src/**/*.{ts,tsx}"]` to `files: ["**/*.{ts,tsx}"]`, keeping `ignores: ["**/*.test.ts", "**/*.test.tsx"]`.

`**` is required, not `app/**`: `app/eslint.config.mjs` re-exports the base config, and flat-config globs resolve relative to the loaded config file, so `app/src/**` would never match when ESLint runs from `frontend/app`.

## Live count (after enabling)

Matches the wiki: **57** (app 22, eslint-plugin 31, connection 3, utils 1, component-lib 0, component-v2-lib 0).

The first `connection` run reported `@streamlit/utils` as unresolved until `utils/dist` was built. Build `utils`, `connection`, `component-lib`, and `component-v2-lib` before trusting type-aware counts in a fresh worktree.

## Fixes

| File | Finding | Action |
| --- | --- | --- |
| `connection/ConnectionManager.ts` | `?.` / `?? []` after `instanceof` narrowing | Drop both |
| `connection/DoInitPings.tsx` | `error.message ?? ""` on `FetchError` | Drop `?? ""` (`Error.message` is a string) |
| `utils/polyfills/index.ts` | `Promise.withResolvers === undefined` | Disable with reason: real polyfill guard for older browsers |
| `eslint-plugin-streamlit-custom/*` (31) | `?.` on TSESTree fields that are always present (`parent`, `callee`, `id`, `declaration`, `key`, `value`, `object`, `property`) and `x &&` on AST array members | Drop. Parser output guarantees these. Keep `arguments[0]?.` (index access) |
| `enforce-memo.ts` `isPascalCase` | `name?.` on `string` | Reorder to `name.length > 1 && name[0] === name[0].toUpperCase()` (also avoids `""[0].toUpperCase()` throwing) |
| `enforce-memo.ts` fixer | `if (isVariableStatementExported)` always true after the early return | Remove the dead `else` branch (and its two non-null-assertion disables) |
| `App.tsx` | `window.location?.search ?? ""`, `appPages?.`, `theme?.activeTheme?.` | Drop |
| `App.tsx` `processThemeInput` | `if (themeInput)` "always truthy" because the caller cast `customTheme` (nullable proto field) to `CustomThemeConfig` | **Keep the guard, fix the type:** cast to `CustomThemeConfig \| null \| undefined`; widen `processThemeInput` / `createThemeHash` params |
| `App.tsx` `hasAppDefinedMenuItems`, `MainMenu.tsx` | `!menuItems?.hide*` after a truthy `menuItems?.url` check | Drop `?.` (TS narrows) |
| `MetricsManager.ts` | `if (this.metadata)` on a `{}`-initialized field; `navigator?.webdriver ?? false` | Return `pick(...)` directly (lodash `pick` returns `{}` for nullish); `window.navigator.webdriver` |
| `LogoComponent.tsx` | `MAP[size] \|\| "xl"` with `Record<string, …>` | Keep fallback: type map as `Partial<Record<…>>`, use `??` (values are non-empty strings) |
| `Navigation/utils.ts` | `navSections[""] \|\| []` | Keep fallback: index access can miss, cast to `… \| undefined` and use `??` |
| `Sidebar.tsx` | `innerWidth ?? Infinity`; `if (ref)` in `onResizeStop` | Drop both. The context types `innerWidth` as `number`, and `re-resizable` checks `this.resizable` before it calls `onResizeStop` |
| `StreamlitDialog.tsx` | `case undefined:` | Disable with reason: guards untyped callers, covered by an existing test |

## Test-helper follow-on

Dropping `window.location?.search ?? ""` made 35 `App.test.tsx` tests fail. The shared `mockWindowLocation` helper (`lib/src/test_util.tsx`) replaced `window.location` with an object that had no `search`. Add `search: ""` to the mock instead of keeping a guard in production code that only test mocks need.

## Later rows, untouched

- Test files stay off (`**/*.test.ts(x)` ignore).
- `strict-boolean-expressions` (P4.n), `no-unnecessary-type-conversion`, and `no-unnecessary-boolean-literal-compare` are not enabled.

## Verification

```bash
make frontend-lint
yarn workspaces foreach --all --parallel run typecheck
yarn workspace eslint-plugin-streamlit-custom test        # 163 passed
yarn test app/src/App.test.tsx app/src/MetricsManager.test.ts \
  app/src/components/{Logo,MainMenu,Navigation,Sidebar,StreamlitDialog} \
  utils/src connection/src \
  lib/src/components/elements/ArrowVegaLiteChart/ArrowVegaLiteChart.test.tsx   # 1064 passed
```

## Size

About 110 changed lines across 16 files, well under the 400 LOC estimate. No split is needed.
