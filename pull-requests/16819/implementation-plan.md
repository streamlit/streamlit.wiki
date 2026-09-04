# Implementation plan: Honor pydeck views in `st.pydeck_chart`

Closes #2302, #2590, #9933.

## Summary

Python already serializes `views`, `parameters`, `mapProvider`, and `mapStyle` (including pydeck's `"__MAP_STYLE__"` sentinel for `map_provider=None`) into `DeckGlJsonChart.json`. The frontend currently:

1. Deletes `views` before `JSONConverter` runs (avoids a Deck+View `controller` double-bind warning).
2. Does not register view classes, so `OrbitView` / `_GlobeView` / `GlobeView` would hydrate to `null`.
3. Always mounts `StaticMap` + zoom `NavigationControl` and hardcodes `controller` on `<DeckGL>`.

Result: every chart is a 2D MapView + Carto/Mapbox shell. Point clouds look flat; globes render as Mercator.

Keep today's MapView + basemap path as the default. If the spec asks for a non-map view or no basemap, honor that. No proto or Python API changes.

## Existing patterns

- Converter catalog lives in `frontend/lib/src/components/elements/DeckGlJsonChart/utils/jsonConverter.ts` (named class imports, not `import * as core`).
- `ParsedDeckGlConfig` already has `views`; `DeckObject` does not yet pass `views` / `parameters`.
- `useDeckGl` owns JSON parse, Carto default style, viewState diffs, and `jsonConverter.convert`.
- `<DeckGL>` in `DeckGlJsonChart.tsx` always sets `controller` and always mounts `StaticMap` + `NavigationControl`.
- E2E uses a selectbox subtest pattern in `e2e_playwright/st_pydeck_chart.py` + chromium snapshots.
- Python `st.pydeck_chart` is a passthrough of `Deck.to_json()` (`lib/streamlit/elements/deck_gl_json_chart.py`).

## Files to modify

| File | Change |
|---|---|
| `frontend/.../utils/jsonConverter.ts` | Register `MapView`, `OrbitView`, `OrthographicView`, `FirstPersonView`, `_GlobeView`, alias `GlobeView` |
| `frontend/.../utils/jsonConverter.test.ts` | **Create.** Hydration tests per `@@type`; unknown type stays `null` |
| `frontend/.../utils/mapShell.ts` | **Create.** Sentinel, MapView detection, basemap + provided-views helpers |
| `frontend/.../utils/mapShell.test.ts` | **Create.** Unit tests for helpers |
| `frontend/.../types.ts` | Optional `views` / `parameters` on config + `DeckObject` |
| `frontend/.../useDeckGl.tsx` | Stop deleting `views`; treat `"__MAP_STYLE__"` as unset; only apply Carto default for MapView |
| `frontend/.../useDeckGl.test.tsx` | Views preserved; sentinel; orbit viewState; parameters |
| `frontend/.../DeckGlJsonChart.tsx` | Pass `views` / `parameters`; omit Deck `controller` when views present; conditional StaticMap + zoom |
| `frontend/.../DeckGlJsonChart.test.tsx` | Zoom chrome on MapView; absent for orbit / no-basemap |
| `lib/tests/streamlit/elements/pydeck_test.py` | Assert OrbitView / GlobeView / `parameters` / sentinel survive `to_json()` |
| `e2e_playwright/st_pydeck_chart.py` | Orbit+point cloud and globe subtests (in-memory data) |
| `e2e_playwright/st_pydeck_chart_test.py` | Chromium snapshots; no zoom button on orbit/globe; zoom button on basic map |

## Implementation steps

1. Register view constructors in the JSON catalog (`GlobeView: _GlobeView`).
2. Add `mapShell` helpers so MapView detection uses `@@type` (pre-convert) and `instanceof MapView` (post-convert) — constructor names are unsafe when minified.
3. In `useDeckGl`:
   - If `mapStyle === "__MAP_STYLE__"`, delete it (do **not** apply Carto default).
   - Else if `mapStyle` is missing **and** the spec is MapView/omitted, apply the existing light/dark Carto URL.
   - Do not `delete jsonCopy.views`.
4. Extend `DeckObject` with `views` and `parameters`.
5. In `DeckGlJsonChart`:
   - Pass `views` and `parameters` to `<DeckGL>`.
   - If views are present, do not also set `controller` on `<DeckGL>` (prefer View.controller from pydeck). If views are omitted (`EMPTY_MAP`), keep `controller`.
   - Mount `StaticMap` + zoom only when `shouldShowBasemap` (MapView/omitted **and** a real map style).
6. Tests as listed above. Skip multi-view (split/minimap).

## Key decisions

- **Default path unchanged:** omitted views or `MapView` + Carto/Mapbox still get basemap + zoom.
- **Basemap gated on view type, not only `map_provider`:** Orbit/Ortho/FirstPerson/Globe never mount `StaticMap` (react-map-gl is Web Mercator), even if pydeck still emits a Carto style.
- **`"__MAP_STYLE__"` is unset, not a URL:** truthy today, so `map_provider=None` still mounts a broken `StaticMap` (#2590).
- **Controlled `viewState` stays:** diffs on `initialViewState` keys work for orbit (`target`, `rotationX`) without assuming lat/lon.
- **P0 is one view.** Multi-view is out of scope.
- **Possible visual change:** apps that already passed `OrbitView`/`GlobeView` currently got a silent MapView fallback; they will get the requested camera.

## Test strategy

- **Converter:** each supported `@@type` is an instance of the real class; unknown is `null`; `GlobeView` === `_GlobeView`.
- **useDeckGl:** views not dropped; sentinel skips Carto; orbit keys preserved; `parameters.cull` passed through.
- **DeckGlJsonChart:** zoom test id present for MapView+style; absent for orbit and `__MAP_STYLE__`.
- **Python:** `st.pydeck_chart` JSON still contains `views` / `parameters` / sentinel (passthrough regression).
- **E2E (chromium, existing selectbox, ~400px):**
  1. Orbit + small in-memory `PointCloudLayer`, `map_provider=None` — snapshot; no `stDeckGlJsonChartZoomButton`.
  2. `_GlobeView` + tiny local GeoJSON, `parameters.cull`, `map_provider=None` — snapshot; no zoom button.
  3. Basic SF chart still has zoom button (regression).
- Snapshots may mismatch until manually updated; that is expected.

## Out of scope

- `#5127` custom libraries
- `@deck.gl/widgets`
- New Python API
- Multi-view layouts
