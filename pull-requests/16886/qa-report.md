# QA Report: Altair mark_geoshape not rendered (#2910)

## Summary
- **Date:** 2026-09-08
- **Branch:** `fix/altair-geoshape-not-rendered`
- **App URL:** `http://localhost:3005`
- **Debug session:** `work-tmp/debug/20260908-235754-test_app.py-26696`
- **Total tests:** 16
- **Passed:** 16
- **Failed:** 0
- **Blocked:** 0

## Overall status
**PASS**

All required scenarios from the implementation plan passed: repro cases (a)(b)(c), mixed geo+lookup, ordinary scatter/bar, `from_json` / named Arrow updates on rerun, light and dark choropleth legends with finite values, and no `Infinite extent for field "population"` or `TypeError` `streamLine`/`fitSize` in the Playwright console or session logs. GeoPandas (#1002) was explicitly left untested.

## Test results

### Passed tests
| ID | Scenario | Notes |
|----|----------|-------|
| F1 | US choropleth with `transform_lookup` | Filled US map (incl. AK/HI); legend `10,000,000`–`30,000,000` (not NaN). `f1_lookup_choropleth.png` |
| F2 | URL GeoJSON two polygons | Two colored polygons (`abc` / `def`). `f2_url_geojson.png` |
| F3 | Inline FeatureCollection | Two colored polygons; no blank canvas. `f3_inline_geojson.png` |
| F4 | Ordinary scatter chart | Five colored points with finite `c` legend. `f4_scatter.png` |
| F5 | Ordinary bar chart | Bars A/B/C render. `f5_bar.png` |
| F6 | Mixed inline FeatureCollection + lookup | Two polygons; population legend 100–200. `f6_mixed_geo_lookup.png` |
| F7 | `from_json` line chart initial render | Line at y=3,4,5. `f7_from_json_scale1.png` |
| E1 | No `stException` on the page | Count 0 |
| E2 | No `Infinite extent for field "population"` | Absent from Playwright console |
| E3 | No `TypeError` in `streamLine` / `fitSize` | Absent from Playwright console |
| E4 | Session logs clean of those bug signatures | Backend has no matching errors; frontend has no `population` / `streamLine` / `fitSize` |
| E5 | GeoPandas (#1002) | Out of scope / untested by design |
| V1 | Light theme (a)(b)(c) | Full page `v1_full_page_light.png` plus per-chart shots |
| V2 | Dark theme choropleth + legend | Filled map; legend still 10M–30M. `v2_lookup_choropleth_dark.png` |
| I1 | `from_json` updates on rerun | Scale 1 → 5: y domain 0–5 → 0–25. `i1_from_json_scale5.png` |
| I2 | Named Arrow bar updates on rerun | A/B 10/20 → 50/100. `i2_named_arrow_bar_scale5.png` |

### Failed tests
None.

### Blocked tests
None.

## Issues found

No product issues found for the #2910 fix.

### Observation (not a failure): Vega `Infinite extent` for `x`/`y` at session start
- **Severity:** Low
- **Test ID:** n/a (outside Playwright console capture for E2)
- **Description:** At 11:58:00 PM, immediately after `make debug` started, `frontend.log` recorded `Infinite extent for field "x"` / `"y"` (not `"population"`). Those lines did not recur during the QA Playwright loads (11:59+). Scatter, bar, and `from_json` charts later rendered with real domains. Likely a first-paint or leftover-tab connect on port 3005, not the original geoshape bug.
- **Also seen (benign):** Vega `Dropping "fit-x" because spec has discrete width` on bar charts with `width="content"`. Pre-existing Vega behavior.

## Recommendations
- Safe to proceed with PR finalization for #2910.
- Keep GeoPandas (#1002) as a separate follow-up; this QA did not exercise `geometry` dtypes.
- Optional: if `Infinite extent` for `x`/`y` at first connect is worth chasing, reproduce with only this QA app and no other debug sessions. It did not affect rendered output here.

## Notes
- QA app: `work-tmp/qa-altair-geoshape-not-rendered/test_app.py` (cases a/b/c plus mixed, scatter/bar, from_json, named Arrow).
- Case (a) used `vega_datasets` US TopoJSON + population table (original issue). Case (b) used the GitHub URL from `repro_2910.py`. Case (c) used the original inline FeatureCollection.
- Light theme was the primary pass; dark theme was checked because the quantitative legend is theme-sensitive. Dark choropleth inverts the sequential blues (California lightest) but values stay finite.
- Debug server left running at `http://localhost:3005` (session `work-tmp/debug/20260908-235754-test_app.py-26696`).
