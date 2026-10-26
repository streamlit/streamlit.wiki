# Frontend lint P4.n — `strict-boolean-expressions`, nullable booleans (lib widgets + elements)

- **Queue ID:** P4.n (Wave 4 — falsy / nullish correctness)
- **Wiki:** https://github.com/streamlit/streamlit/wiki/2026-09-03-improving-frontend-linting
- **Row text:** "Last. Start with nullable booleans only (`allowNullableBoolean: false`,
  everything else permissive). Then strings, then numbers."

## Linter

`@typescript-eslint/strict-boolean-expressions` is type-aware, so it stays on
**ESLint**. Oxlint has no non-type-aware equivalent, so nothing is duplicated.

## Options (stage 1)

```js
{
  allowString: true,
  allowNumber: true,
  allowNullableObject: true,
  allowNullableBoolean: false, // the only stage-1 check
  allowNullableString: true,
  allowNullableNumber: true,
  allowNullableEnum: true,
  allowAny: true,
}
```

The rule still reports two cases no option can allow:

- `conditionErrorOther`: mixed unions such as `string | string[] | object`,
  `number | Long`, `ReactNode`, or branded strings (`ChartColor`).
- `conditionErrorObject`: values typed as non-nullable objects (always truthy).

## Live count (default stage-1 options, whole frontend)

| Scope | Count |
| --- | ---: |
| `lib` src | 344 |
| `lib` tests | 3 |
| `app` src | 56 |
| `app` tests | 3 |
| `connection` src | 4 |
| `utils`, `component-lib`, `component-v2-lib`, eslint plugin | 0 |
| **Total** | **410** (368 nullable boolean, 38 other, 4 object) |

A first mechanical pass over all of `lib` came to ~850 changed lines, so this
PR covers `lib/src/components/{widgets,elements}/**` (202 findings, incl. 1 test).

## Slice plan

1. Add a scoped ESLint block (`files`: widgets + elements) with the stage-1 options.
2. Mechanical, semantics-preserving pass driven by the ESLint API:
   - `x` → `x === true`
   - `!x` → `x !== true` (the rule's own `x === false` suggestion is **not**
     equivalent for nullish `x`, so it is not used)
   - `!!x` → `x === true`
3. Polish by hand where the mechanical form is noisy:
   - Styled-component and component destructures: `= false` defaults
     (`({ theme, $truncate = false })`), unless the prop also allows `null`
     (`BaseWidget` keeps `=== true`) or the wider header would reindent a whole
     style object (kept `=== true` there).
   - Optional boolean params: `= false` defaults (`isInRoot`, `autoReset`,
     `isFullScreen`, `shouldClearError`, `allowDuplicates`).
   - `ComponentInstance` keeps `useState<boolean>()` for `isReadyTimeout` and
     uses `=== true`: `setIsReadyTimeout(false)` on COMPONENT_READY relies on the
     `undefined → false` change to re-render and hide the skeleton. A
     `useState(false)` attempt failed
     `ComponentInstance.test.tsx > hides the skeleton and maintains iframe height of 0`.
   - Member access (`heightConfig?.useStretch`, `ref.current?.contains(...)`,
     `column.isRequired`, `cell.readonly`) keeps `=== true` / `!== true`.
   - Remove two now-unused `prefer-nullish-coalescing` disables in `Popover.tsx`
     and the now-redundant `?? false` / `Boolean(...)` they guarded.
4. Mixed-union findings: `Expander` gets a real boolean via `Boolean(icon)`.
   The rest get `eslint-disable-next-line ... -- reason` because the explicit
   check would either change runtime behavior for JSON input (null, `""`, Long)
   or is a false positive (branded `ChartColor` string).

## Out of scope (later rows)

- Remaining `lib` src (shared, core, hooks, theme, render-tree, hostComm): ~145
- `app` + `connection` + their tests: ~63
- Stage 2 (`allowNullableString: false`) and stage 3 (numbers)

## Verification

```bash
# Per-workspace JSON counts (work-tmp/p4n/lint-all.sh) — lib now 0
make frontend-lint
cd frontend/lib && yarn typecheck
cd frontend && yarn test lib/src/components/widgets lib/src/components/elements
```

## Size

~355 changed lines across 75 files (config 25).
