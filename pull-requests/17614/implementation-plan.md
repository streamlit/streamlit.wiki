# Frontend lint P4.5d — `no-unnecessary-condition` in remaining `lib` src

- **Queue ID:** P4.5d (Wave 4 — falsy / nullish correctness)
- **Rule:** `@typescript-eslint/no-unnecessary-condition` (type-aware → **ESLint**; no oxlint twin to turn off)
- **Slice:** every non-test file under `frontend/lib/src/**` not already covered by the elements/widgets override (theme, shared, dataframes, audio, hooks, core, util, render-tree, hostComm, vendor, `lib` root).
- **Live count after enabling:** 74 findings in 33 files (wiki estimate: 76).

## Config

`frontend/eslint.config.mjs`: widen the existing override from
`lib/src/components/{elements,widgets}/**` to `lib/src/**/*.{ts,tsx}`, keep the
`*.test.*` ignore. The app / connection / utils / eslint-plugin packages stay
off (P4.5e). Tests stay off.

No preset is spread, so no later-row rules need explicit `"off"` entries.

## Triage

Remove (types are right, check is dead):

- Required props / fields: `Toolbar` `onClick`, `node.deltaBlock` (`RenderNodeVisitor`, `ElementsSetVisitor`), `useLayoutStyles` `element` (+ its unreachable "nullish element" test), metric `chartData` (repeated field), styler `displayValues`, `ArrowType.arrowField`, `FileSize` param, `Element.textContent`, `KeyboardEvent.key`, `window.parent`, `window.matchMedia` (jsdom stub lives in `vitest.setup.ts`), recorder `Blob` / `Error.message`.
- Narrowed already: `useBasicWidgetState` query-param binding, `useLayoutStyles` `flexContext`, `useScrollAnimation` `target`, combobox `state.collection`, `getStyledCell` `data.styler`.
- `WidgetStateManager.setDoubleArrayValue`: the only caller passes `number[]`; keep the NaN filter, drop `null`/`undefined`.
- `useDrawerResize`: pointer capture exists in every supported browser; the `?.` only papered over jsdom. Stub the methods on the test handle.
- MermaidChart: the `!isCancelled` branch after the post-await check runs synchronously, so its `else` is unreachable.

Restructure (rule is right, TS can't see the write):

- `ClearStaleNodeVisitor` / `ClearTransientNodesVisitor`: `forEach` → `for...of` so TS sees `childrenChanged` writes. Same semantics, no closure per block.

Keep the check, make the type honest:

- `theme/utils` `parsedColors`: `Partial<Record<string, string>>` (configured colors can be missing) — 17 findings.
- `Profiler` profiles map: `Partial<Record<…>>`, use `??=`.
- `sprintfjs` cache: `Partial<Record<string, ParseTree>>`, read once into a local.
- `formatPeriodFromFreq`: lookup result typed `| undefined` (unknown pandas frequencies).
- `formatInterval`: drop the `?.` on `Struct.children` (field is defined once the extension name matched).
- `AppRoot.ensureBlockNode`: cast to `BlockNode | undefined`.
- `isPandasRangeIndex`: keep `kind === "range"` on the parsed JSON (read via `{ kind?: unknown }`); pyarrow treats `kind` as open-ended. Changed after local review.
- `HostCommunicationManager`: `event.data` can be `null`/`undefined`/non-objects.
- `isEnterKeyPressed`: `nativeEvent` optional in the accepted event shape (tests pass none).
- `getEditableEventTarget`: `composedPath` optional (documented older-browser fallback, tested).
- Markdown `wrapRehypePlugin` / `wrapRemarkPlugin`: tree param `| undefined` (documented guard, tested).
- `encodeToWav`: `typeof AudioContext === "undefined"` feature detection (tested).

Reasoned disables:

- `MermaidChart` post-`await mermaid.render` `isCancelled` check — cleanup sets it during the await.
- `useWaveformController` `playerRef.current?.getDuration()` — unmount cleanup can clear the ref during the awaits.
- `filterSelectOptions` last `FILTER_MODE_PREFIX` check — protobufjs passes unknown enum values from newer backends through.

## Verification

```bash
cd frontend/lib && yarn run -T eslint src
make frontend-lint
make frontend-types
cd frontend && yarn test <touched test files>
```

Targeted tests: theme/utils, WidgetStateManager, useLayoutStyles, StreamlitMarkdown utils, MermaidChart, useDrawerResize, Profiler, audio (encodeToWav, useWaveformController, WaveSurferRecordBackend), dataframes (arrowFormatUtils, arrowParseUtils, arrowTypeUtils, pandasStylerUtils), hooks (useBasicWidgetState, useRegisterShortcut, useScrollAnimation), render-tree visitors / AppRoot, hostComm, util (FileHelper, fuzzyFilterSelectOptions, inputUtils, plainText, utils), sprintf, Toolbar, OverflowTooltip, combobox hook.

## Size

Est. ~250–350 changed lines; one PR, no split.
