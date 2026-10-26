# Frontend lint P4.n2 — implementation plan

- **Queue ID:** P4.n2 (Wave 4: falsy / nullish correctness)
- **Wiki:** https://github.com/streamlit/streamlit/wiki/2026-09-03-improving-frontend-linting
- **Rule:** `@typescript-eslint/strict-boolean-expressions`, stage 1 options
  (`allowNullableBoolean: false`, every other `allow*` option `true`).
- **Slice:** the remaining `lib/src/**` files outside
  `components/{widgets,elements}/**` (P4.n already covered those).

## Linter choice

ESLint. The rule is type-aware, so it stays on ESLint until the
`oxlint-tsgolint` spike (P7.7). No oxlint copy exists, so no duplicate.

## Config change

`frontend/eslint.config.mjs`: widen the existing scoped block's `files` from
`lib/src/components/{elements,widgets}/**/*.{ts,tsx}` to
`lib/src/**/*.{ts,tsx}`. Options are unchanged. `app`, `connection`, and the
other packages stay off until P4.n3. Nullable strings and numbers stay
allowed until P4.n4 / P4.n5.

## Live count (after widening)

145 findings across 32 files: 129 `conditionErrorNullableBoolean`, 13
`conditionErrorOther` (mixed `string | number` / generic / `ReactNode`), 3
`conditionErrorObject` (index access). The wiki estimate was ~145, so it held.

Largest: `StreamlitMarkdown.tsx` 21, `StreamlitMarkdown/styled-components.ts`
18, `useLayoutStyles.ts` 10, `ElementNodeRenderer.tsx` 9, `Tooltip.tsx` 9,
`Selectbox.tsx` 8, `Toolbar.tsx` 7.

## Fix patterns (same as P4.n)

1. Optional boolean props, styled-component props, and parameters: default to
   `= false` when destructuring.
2. Protobuf `boolean | null | undefined` fields and optional-chain calls
   (`ref.current?.contains(x)`, `s?.endsWith(...)`): `=== true`, and negate
   with `!== true` (never the rule's suggested `=== false`).
3. Values that only feed a boolean:
   `!!x?.pixelWidth`, `isValidCssColor(x ?? "")`,
   `(arr?.length ?? 0) > 0`, `notNullOrUndefined(...)`.
4. `prefer-nullish-coalescing` disables that become unused once both operands
   are plain booleans are deleted. `reportUnusedDisableDirectives` would fail
   on them otherwise.
5. Mixed unions where `0` / `""` intentionally mean unset get a reasoned
   `eslint-disable-next-line`:
   - `Toolbar/styled-components.ts` (`height: string | number`)
   - `useStWidthHeight.ts` (container `height`)
   - `useTextInputAutoExpand.ts` (`defaultHeight`)
   - `Tooltip.tsx` (`content: ReactNode`)
   - `SetNodeByDeltaPathVisitor.ts` (array index past the end or into a hole)
6. `useLazyPlugin`: the generic `PluginState<T>` cannot be truth-tested.
   `pluginCache` starts every key at `null`, and `isLoadedPlugin` already
   uses `!== null`, so `!== null` keeps the same behavior.
7. `HostCommunicationManager.test.tsx`: type the listener map as
   `Partial<Record<...>>` and use `??=`, matching how the helpers already
   read it with `?.`.
8. `vendor/sprintf.js/sprintfjs.ts` is Streamlit-maintained TypeScript, and
   other ESLint rules already lint it. Fix the one site in place.

## Type follow-ups found by `make frontend-types`

- `Toolbar.tsx`: `Boolean(onExpand)` drops the aliased-condition narrowing for
  the `onClick={() => onExpand()}` closure. Use `onExpand !== undefined`.
- `Selectbox.tsx`: after the `target?.isCreatable === true` early return,
  `isCreatable` is `false | undefined`, so the later check is just `if (target)`.

## Verification

```bash
cd frontend/lib && yarn run -T eslint --max-warnings 0 src   # 0 findings
make frontend-types
make frontend-lint
cd frontend && yarn test <28 co-located / consumer test files>  # 1822 passed
```

## Size

~33 files, ~300 changed lines (well under the 800-line split threshold).
