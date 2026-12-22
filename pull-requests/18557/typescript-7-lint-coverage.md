# Frontend lint coverage comparison

The baseline is GitHub `develop` at `f0d20d5ef4`. This snapshot compares the lint rules on that baseline with the Oxlint migration. The inventory covers 262 active ESLint rule IDs across 1,078 tracked files and 51 explicitly enabled Oxlint rules on the baseline. [Develop comparison](https://github.com/streamlit/streamlit/compare/5f9ac31d5a...f0d20d5ef4823bc3e359fef1563c325a3c0c913c) · [Develop ESLint config](https://github.com/streamlit/streamlit/blob/f0d20d5ef4823bc3e359fef1563c325a3c0c913c/frontend/eslint.config.mjs) · [Develop Oxlint config](https://github.com/streamlit/streamlit/blob/f0d20d5ef4823bc3e359fef1563c325a3c0c913c/frontend/.oxlintrc.json)

## Rules removed

| Rule on `develop` | Impact |
| --- | --- |
| `@eslint-react/no-leaked-conditional-rendering` | The migration removes the type-aware check for values that can leak into JSX through a conditional expression. [Native rule request](https://github.com/oxc-project/tsgolint/issues/1561) |
| `@eslint-react/no-unnecessary-use-prefix` | The migration removes the naming check for functions that use a Hook name and call zero Hooks. [Rule documentation](https://eslint-react.xyz/docs/rules/no-unnecessary-use-prefix) |
| `react-hooks/config` and `react-hooks/gating` | The faster configuration removes validation for these React Compiler settings. The frontend uses the plugin defaults. [Compiler config rule](https://react.dev/reference/eslint-plugin-react-hooks/lints/config) · [Gating rule](https://react.dev/reference/eslint-plugin-react-hooks/lints/gating) |
| `@eslint-react/no-context-provider`, `@eslint-react/no-forward-ref`, and `@eslint-react/no-use-context` | These rules apply from React 19. The frontend currently uses React 18.3.1. [Versioned rule sources](https://github.com/Rel1cx/eslint-react/tree/v5.30.9/plugins/eslint-plugin-react-x/src/rules) |
| `no-octal` | Oxlint's parser reports legacy octal literals in strict module code. A TypeScript module fixture confirmed this behavior. [Develop ESLint config](https://github.com/streamlit/streamlit/blob/f0d20d5ef4823bc3e359fef1563c325a3c0c913c/frontend/eslint.config.mjs) |

## Differences in replacement rules

- **Manual memoization.** `react/preserve-manual-memoization` stays enabled. After I removed the Hook suppression names in a scratch copy, the JavaScript rule reported 13 cases that the native rule missed. The final change removes eight directives that became unused. [React rule](https://react.dev/reference/eslint-plugin-react-hooks/lints/preserve-manual-memoization) · [Oxlint rule](https://oxc.rs/docs/guide/usage/linter/rules/react/preserve-manual-memoization.html)
- **Hook order and dependencies.** The final configuration keeps the JavaScript implementations of `rules-of-hooks` and `exhaustive-deps`. The trial found different dependency reports when it used the native rule. [Final Oxlint config](https://github.com/streamlit/streamlit/blob/d894d5c0f3dc4c139869bcda05f7222a7dc293d6/frontend/.oxlintrc.json#L219)
- **React context values and default props.** The native context value check excludes tests and `lib/src/test_util.tsx`. The native default prop check covers values in parameter defaults. The old rule also checks destructuring inside the component body. [Final context rule scope](https://github.com/streamlit/streamlit/blob/d894d5c0f3dc4c139869bcda05f7222a7dc293d6/frontend/.oxlintrc.json#L754) · [Native default prop rule](https://oxc.rs/docs/guide/usage/linter/rules/react/no-object-type-as-default-prop.html)
- **React refs and context display names.** An import restriction covers named `createRef` imports and exempts `App.tsx`, which uses it in a class. The local context rule checks variables initialized by `createContext`. The old context rule also supplied an autofix. [App exception](https://github.com/streamlit/streamlit/blob/d894d5c0f3dc4c139869bcda05f7222a7dc293d6/frontend/.oxlintrc.json#L1040) · [Local context rule](https://github.com/streamlit/streamlit/blob/d894d5c0f3dc4c139869bcda05f7222a7dc293d6/frontend/eslint-plugin-streamlit-custom/src/no-missing-context-display-name.ts)
- **Vitest imports.** In a fixture, the native `no-mocks-import` rule missed a side-effect import from `__mocks__`. The native `consistent-test-it` rule flagged the aliased `test()` call. The old rule also flagged its import declaration. [Native mocks rule](https://oxc.rs/docs/guide/usage/linter/rules/vitest/no-mocks-import.html) · [Native test naming rule](https://oxc.rs/docs/guide/usage/linter/rules/vitest/consistent-test-it.html)
- **Array indexes in React keys.** The native rule reported `key={index}` in a fixture. It did not report `key={row.id ?? index}`. The old rule checks both operands of the fallback expression. [Native rule configuration](https://github.com/streamlit/streamlit/blob/d894d5c0f3dc4c139869bcda05f7222a7dc293d6/frontend/.oxlintrc.json#L239) · [Old rule source](https://github.com/Rel1cx/eslint-react/blob/v5.30.9/plugins/eslint-plugin-react-x/src/rules/no-array-index-key/no-array-index-key.ts#L79)

The rule inventory accounts for renamed rules and consolidated React checks. The behavior notes describe the observed differences from configuration review and fixture tests.

## Verification

- `make frontend-lint` passed three times with unused-suppression checks enabled. In the migration benchmark, the median was 7.56 seconds on a Mac. The previous lint configuration took 13.06 seconds.
- The final branch-scoped `make check` passed 2,584 tests across 50 files.
