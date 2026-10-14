# P4.5b implementation plan

Queue: **P4.5b**, Wave 4. Rule: `@typescript-eslint/no-unnecessary-condition` on DataFrame production source.

## Linter

ESLint only. The rule is type-aware, so it stays out of oxlint. Do not enable it in both.

`frontend/eslint.config.mjs` already errors the rule for `lib/src/components/widgets/**` except tests and `DataFrame/**`. This PR drops the DataFrame ignore. Tests stay off. Elements, app, connection, and the rest of `lib` stay off (later slices).

## Live count

81 findings, 31 files, after enabling the rule. Wiki upper bound was 81.

## What to change

Remove a check only when the declared type and the runtime value agree:

- `element.formId ?? undefined` is a no-op (`formId` is `string`; `??` does not turn `""` into `undefined`).
- Optional chains on values already narrowed or required (`theme.colors`, `props.columnTypeOptions`, `cell.data`, `window.matchMedia`, a ref already null-checked, `columnOrder.length`, `urls.length`, `val.trim()`).
- `?? ""` after `toJsonString`, which already returns a string.
- `if (themeOverride)` when `themeOverride` is always `{}` (empty objects are truthy). Keep applying the override, which is what the branch does today.
- Glide `current.range` is required whenever `current` is set, including a 1×1 single-cell range. The `else if (cell)` branch never runs.
- `getCell()` returns `GridCell`, so `if (cell)` always passes.
- Out-of-range column indexes: replace `columns[i] === undefined` with a length check. Bracket access is typed as present (`noUncheckedIndexedAccess` is off); the bounds check still rejects missing columns.
- Unknown format-menu kinds: `Object.hasOwn` before indexing `COLUMN_KIND_FORMAT_MAPPING`.
- Column-type options: nullish-check before the cast (`columnTypeOptions ?? {}`, or cast to `T | undefined` before `?.`).
- Cell kind checks: test `{ kind?: string } | null | undefined` instead of casting to a type whose `kind` is already the literal.
- Parsed selection JSON: type `rows` / `columns` / `cells` as optional so the existing `?.` stays. The current `isSelectionState` predicate claims a full `DataframeState`.

## Keep, with a reason

- `element.editingMode ?? READ_ONLY`: legacy dataframe messages omit the field. The generated class types it as present.
- `isIncomplete` and `hasClearedCells`: assigned inside `forEach` / `forEachEditedCell`. TypeScript does not treat those callbacks as writes.
- `cell.data ?? null` on text/object cells: `getCell` stores `null` and casts onto `TextCell.data` (`string`). Widen the read so the nullish check stays.

Do not delete index or cast guards that still hide a missing cell.

## Later rows that stay off

`strict-boolean-expressions` (P4.n). Elements, remaining `lib`, app, connection, utils, eslint-plugin. Test files. Testing Library Wave 6 rules. React compiler / effect rules.

## Verification

```bash
cd frontend/lib && yarn run -T eslint --no-cache src/components/widgets/DataFrame
cd frontend && yarn test lib/src/components/widgets/DataFrame
make frontend-lint
```

No E2E. Edits keep the previous runtime behavior.

## Size

About 300 lines across the DataFrame directory. Under the 800-line split threshold, so one PR.
