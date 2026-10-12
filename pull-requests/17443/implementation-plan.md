# P4.4 — `no-unnecessary-condition` dead code

Wave 4. Queue slice: the live "always falsy" / "types have no overlap" / "comparison is always false" findings. Not the redundant `?.` / always-truthy findings (P4.5+).

## Live count (after enabling the rule on a throwaway ESLint run)

`@typescript-eslint/no-unnecessary-condition`: 495

| Message | Count | Owner |
| --- | ---: | --- |
| Unnecessary optional chain | 280 | P4.5+ |
| `??` operand is never nullish | 79 | P4.5+ |
| Always truthy | 79 | P4.5+ |
| Always falsy | 29 | P4.4 |
| Types have no overlap | 22 | P4.4 |
| Comparison always false | 1 | P4.4 |
| Comparison always true | 5 | P4.5+ (always-truthy family) |

52 dead-code findings in 39 files. ESLint lives in `frontend/eslint.config.mjs`. Oxlint has no type-aware twin for this rule.

## Why the rule stays off in this PR

The rule has no option to report only always-falsy / no-overlap messages. Turning it on also errors on the ~443 P4.5+ findings. Those stay deferred. This PR removes checks that are unreachable given accurate types. It does not delete checks the types get wrong.

## Fix (unreachable given the declared type)

- `withScreencast` `!recorder` — already returned when the ref is null.
- `StreamlitReact` `!== null` / `=== null` — state is `T | undefined`, not null.
- `enforce-memo` `if (!node)` — parameter is `TSESTree.Node`.
- `no-aria-hidden` `attr.value === undefined` — ESTree value is `... | null`, not undefined. Keep `=== null`.
- `no-hardcoded-theme-values` `!node.quasi` and `quasi.type !== TemplateElement` — a tagged template always has template-element quasis.
- `encodeToWav` `!blob` — parameter is `Blob`. Keep the empty-size check and the `AudioContext` feature detects.
- `ElementNodeRenderer` `if (!node)` — `node` is a required prop.
- `RenderNodeVisitor` `if (!props.node.children)` — `BlockNode.children` is always an array.
- `arrowUtils` `if (!x)` — repeated protobuf elements are `WrappedNamedDataset`, not null.
- `useHandleJsContent` `if (!module)` — dynamic `import()` returns a module namespace object.
- `ComponentInstance` cleanup `if (!contentWindow)` — the const is already narrowed before the cleanup is created.
- `ImageColumn` `cell.data === undefined` — glide `ImageCell.data` is `string[]`. Keep `length === 0`.
- `useColumnLoader` `if (!columnConfigMapping)` — the parameter is a `Map` (always truthy; an empty map is too).
- `useRegisterShortcut` inner `if (disabled)` — the effect already returns when `disabled` is true and rebinds when it changes.
- `utils.canAccessIFrame` `html !== null` — `innerHTML` is a string. Keep `html !== ""`.
- `Video` `if (!subtitles)` — protobuf repeated field is always an array. Empty array already stringifies to `[]`.

## Leave in place (types lie, or control-flow analysis misses a write)

Deleting these would change runtime behavior:

- Closure / callback writes: Mermaid `isCancelled`, `useEditReconciliation` `hasClearedCells`, `DateInput` range `errorType`.
- `AbortSignal.aborted` after `await` in `AudioInput` (narrowed to `false` across the await).
- Feature detects the DOM lib claims always exist: `window.AudioContext`, `window.OfflineAudioContext`, `Promise.withResolvers`.
- Index access without `noUncheckedIndexedAccess`: dataframe column lookups, multiselect tag index, slider formatted values, selection tuple destructure, `match[3]` on shorter time regexes.
- JSON / cast lookups: Vega `param.select === null`, Deck.gl layers and fill-function map, period frequency formatter.
- Defensive checks covered by tests or comments: Plotly `handleSelection(undefined)`, `StreamlitDialog` `case undefined` (closed modal), `useLayoutStyles` nullish element, markdown `if (!tree)` (`undefined as unknown as HastRoot`), `FileHelper` empty-string unit (`"" as FileSize` falls back to bytes), `setDoubleArrayValue` null/NaN filter, multiselect option `null` (test casts nulls into the array), clipboard `clipboardData`.
- `dateTimeInputUtils` test helper: `Partial` values can be `undefined` even though `Object.entries` drops that from the type.

## Not in this PR

- P4.5+ optional chains and always-truthy conditions.
- Companions `no-unnecessary-type-conversion` (19) and `no-unnecessary-boolean-literal-compare` (14). The wiki allows merging them here; they stay out so this PR stays a dead-code review. They are not separate queue rows.

## Verification

- Re-run ESLint with the rule on and confirm the fixed sites are gone and the kept sites still report.
- `make frontend-lint` once the tree matches the committed config (rule remains off).
- Targeted vitest for the edited modules that have tests.
