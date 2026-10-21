# P4.5c — `no-unnecessary-condition` for `lib/src/components/elements/**`

- **Queue ID:** P4.5c (Wave 4 — falsy / nullish correctness)
- **Rule:** `@typescript-eslint/no-unnecessary-condition` (type-aware → stays on **ESLint**; no oxlint twin while tsgolint is unproven)
- **Slice:** non-test source under `frontend/lib/src/components/elements/**`. Tests stay off (existing `ignores`).
- **Live count after enabling:** 97 findings in 21 files (wiki estimate: 96).

## Config

`frontend/eslint.config.mjs`: add `lib/src/components/elements/**/*.{ts,tsx}` to the existing
widgets-only `no-unnecessary-condition` block. Update the comment so it no longer says elements are off.

No other rules change. Later Wave 4 rows (P4.5d, P4.5e, P4.n) stay off.

## Approach

Two buckets:

1. **Dead checks → delete.** The declared type is accurate and other code in the same file already relies on it.
   - Protobuf class fields that always exist (repeated fields, scalars): `subtitles`, `stackTrace`, `chartData`,
     `label`, `hideIndex`, `hideHeader`, `message`, `deltaBlock`.
   - Required props / required context: `widgetMgr` (Dialog, Expander, Popover, Tabs), `expand` / `collapse`
     / `expanded` from `ElementFullscreenContext` (`useRequiredContext` throws when missing).
   - Captured effect locals already guarded at the top of the effect (`audioNode`, `videoNode`).
   - Plotly `layout` (other lines in the same component already read `layout.*` without guards).
   - Redundant `?.` after a truthiness check (`mapStyle`, `jsonCopy`, `deck`).
2. **The type hides a missing value → keep the check, fix the type.**
   - `ParsedDeckGlConfig.layers` → optional (`st.pydeck_chart(None)` sends `EMPTY_MAP` without `layers`);
     entries may be `null` (pydeck serializes `None` layers).
   - DeckGL selection maps are keyed by layer ID; a missing key returns `undefined` → cast lookups to
     `T[] | undefined`.
   - `LAYER_TYPE_TO_FILL_FUNCTION` is looked up by arbitrary layer type → `Partial<Record<…>>`.
   - `selectionMode[0]` / `columnTypes[0]` can be empty → `.at(0)`.
   - `children[defaultTabIndex]` can be out of range before tab deltas arrive → `BlockNode | undefined`.
   - `MaybePatchedCanvasContext` intersected `CanvasContext`, which made the optional `device` / `canvas`
     non-optional → `Omit<CanvasContext, "canvas" | "device">`.
   - Plotly `handleSelection` / `handleClickEvent` are called with `undefined` (Plotly emits
     `plotly_selected` without data; covered by tests) → widen params; `points` may be missing.
   - Untrusted JSON / `postMessage` data: VegaLite `param.select` may be `null`; iframe `event.data` and
     Plotly template traces may be `null`.
   - `ResizeObserverEntry.borderBoxSize` may be missing (tested fallback to `contentRect`) →
     `Partial<ResizeObserverEntry>`.
3. **Closure-written flags** (TS cannot see writes in callbacks):
   - ECharts `withTitleStyleDefaults` / `withLegendLiftedToTop`: drop the `changed` flag and compare mapped
     items by reference (same result).
   - Vega resize effect `ignore` flag, set by cleanup while `await` is pending → disable with reason.

## Verification

```bash
cd frontend/lib && yarn run -T eslint --max-warnings 0 src/components/elements
make frontend-lint
make frontend-types
cd frontend && yarn test lib/src/components/elements/{ArrowVegaLiteChart,Audio,Video,DeckGlJsonChart,Dialog,EChartsChart,ExceptionElement,Expander,IFrame,Metric,PageLink,PlotlyChart,Popover,Table,Tabs}
```

## Size

Est. ~200–300 changed lines. Well under the 800-line split threshold; no follow-up row needed.
