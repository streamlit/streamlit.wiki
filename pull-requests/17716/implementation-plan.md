# P4.n3 implementation plan: `strict-boolean-expressions` nullable booleans for `app` + `connection`

- **Queue ID:** P4.n3 (Wave 4: falsy / nullish correctness)
- **Wiki:** https://github.com/streamlit/streamlit/wiki/2026-09-03-improving-frontend-linting
- **Rule:** `@typescript-eslint/strict-boolean-expressions`, stage 1 options
  (`allowNullableBoolean: false`, every other `allow*` option `true`).
- **Linter:** ESLint. The rule is type-aware, so oxlint does not run it here
  (tsgolint spike P7.7 is still open). No oxlint change.

## Config change

`frontend/eslint.config.mjs`: switch the rule's `files` block from
`["lib/src/**/*.{ts,tsx}"]` to `["**/*.{ts,tsx}"]`.

`app/eslint.config.mjs` re-exports the base config, and ESLint resolves `files`
globs relative to the config file that defines the block. A `lib/src/**` or
`app/src/**` glob therefore never matches files linted through the `app`
config. The package-relative `**/*.{ts,tsx}` glob matches every package.

## Recount after enabling (live, not wiki)

| Package | Findings |
| --- | ---: |
| `app` | 59 (56 src + 3 tests) |
| `connection` | 4 |
| `utils`, `component-lib`, `component-v2-lib`, `eslint-plugin-streamlit-custom` | 0 |
| `lib` (already enabled) | 0 |

Matches the wiki's 63.

## Fix patterns (semantics-preserving, same as P4.n / P4.n2)

1. **Destructured optional props** (`isTopNav`, `isInDropdown`, `isExternal`,
   `disabled`, styled-component `isDisabled` / `isRecording` /
   `isTransparentBackground`, test helper `icons`): default to `= false`.
2. **Optional fields we do not own** (protobuf `$Properties` fields such as
   `isDefault`, `isHidden`, `hideGetHelp`, `cacheable`; host config flags;
   `AbortSignal.aborted` behind `?.`): compare with `=== true`, negate with
   `!== true` (never `=== false`, which is false for null / undefined).
3. **Positional params that flow into a protobuf payload** (`isAutoRerun`,
   `isHistoryNavigation` in `App.sendRerunBackMsg`): compare with `=== true`
   rather than defaulting, so the `BackMsg` payload stays unset instead of
   becoming an explicit `false`.
4. **`ReactNode` props in `Header`** (`logoComponent`, `navigation`,
   `rightContent`): convert once with `Boolean(...)` (the rule's own suggested
   fix) so the derived flags are plain booleans. Keeps the falsy-means-absent
   behaviour and removes the now-unneeded `prefer-nullish-coalescing` disables.
5. **`AppView` `shouldShowLogo`**: `logoElement !== null && ...` instead of
   `logoElement && ...` (the element is `JSX.Element | null`).
6. **Mixed unions**: `FontFaceDeclaration` `resolvedWeight` is
   `string | number`; keep truthiness with a reasoned inline disable (same as
   the lib `height` precedents). `focusTabbable` `node.hidden` is
   `boolean | "until-found"`; use `!== false` with a comment.
7. **Test `withScreencast`**: the runtime check verifies the HOC injected
   `screenCast`, which the prop type always claims; use
   `notNullOrUndefined(...)`.
8. Remove `prefer-nullish-coalescing` disables whose left operand becomes a
   plain `boolean` (ESLint reports unused directives).

## Out of scope (later rows)

- `allowNullableString: false` (P4.n4), `allowNullableNumber` / `allowNumber`
  (P4.n5).
- `no-unnecessary-condition` for tests stays off.

## Verification

```bash
cd frontend
(cd app && yarn lint) && (cd connection && yarn lint)
make frontend-lint      # from repo root
make frontend-types     # from repo root
yarn test app/src/components/Header app/src/components/Navigation \
  app/src/components/MainMenu app/src/components/AppView \
  app/src/components/Logo app/src/hocs/withScreencast \
  app/src/util app/src/showDevelopmentOptions.test.ts \
  app/src/components/StreamlitDialog app/src/components/FontFaceDeclaration \
  app/src/App.test.tsx connection/src
```

## Size

Est. ~150 changed lines. No split needed.
