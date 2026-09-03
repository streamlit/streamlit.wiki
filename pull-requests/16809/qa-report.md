# QA report: Altair bind widgets with `on_select` (#8765 / lusaka-v1)

**Date:** 2026-09-03  
**Repo:** streamlit/streamlit  
**Base:** `develop`  
**Head:** `lukasmasuch/lusaka-v1`  
**App URL:** http://localhost:3001  
**Debug session:** `work-tmp/debug/20260903-232937-test_app.py-3305`  
**Artifacts:** `work-tmp/qa-lusaka-v1/`

## Summary

**Overall: PASS** (20 / 20 automated checks).

The #8765 fix works in the browser. `st.altair_chart(..., on_select="rerun")` with Altair `binding_radio` / `binding_select` that already project via `fields` no longer duplicates bind widgets and no longer empties `transform_filter`. The same charts with `on_select="ignore"` stay correct. Unprojected click `selection_point()` still returns encoded data fields (altair#3285 / PointSelection), not `_vgsid_`. The #10308 default `fields=["index"]` bar is visually highlighted with `on_select="rerun"`.

No product-blocking issues were found. One follow-up observation: Streamlit widget state does not include Altair’s default `value` until the user interacts (visual highlight is correct; returned dict is empty).

## Counts

| | Count |
|---|---|
| PASS | **20** |
| FAIL | **0** |
| Total automated | **20** |

Must-cover scenarios F1–F7 and interaction/visual checks all passed.

## Functional

| ID | Scenario | Result | Evidence |
|----|----------|--------|----------|
| F1 | `binding_radio` + `transform_filter` + `on_select="ignore"` | **PASS** | 1× `"Region:"`, 3 radios, 3 USA points. `01-radio-ignore.png` |
| F2 | Same chart + `on_select="rerun"` + `selection_mode` on unprojected click param (#8765 repro) | **PASS** | Same widget counts; points visible (not empty). `02-radio-rerun.png` |
| F3 | Change radio to Europe on F2 | **PASS** | Still 1 label / 3 radios; Europe points visible. `02-radio-rerun-europe.png` |
| F4 | `binding_select` + `on_select="rerun"` | **PASS** | 1× `"Region:"`, 1 combobox, USA points. `03-select-rerun.png` |
| F5 | Change dropdown to Europe | **PASS** | Still 1 combobox; Europe points. `03-select-rerun-europe.png` |
| F6 | Click unprojected `selection_point()` + `on_select="rerun"` | **PASS** | `{'click_unprojected': [{'Origin': 'USA', 'Miles_per_Gallon': 10, 'Horsepower': 40}]}` — data fields, not `_vgsid_`. `04-click-selection.png` |
| F7 | #10308 `fields=["index"]` + `value=3` + `on_select="rerun"` | **PASS** | Bar index=3 is `#4682b4`; others grey. Matches ignore control. `05-index-highlight-rerun.png` |

## Edge

| ID | Scenario | Result | Evidence |
|----|----------|--------|----------|
| E1 | `on_select="rerun"` default `selection_mode` (all params) + radio bind | **PASS** | Still 3 radios, points visible. Bind param itself is selected. `06-radio-allparams.png` |
| E2 | Click a point on the issue-repro chart | **PASS** | Radios stay at 3. Payload `radio_single` is PointSelection with `Origin` / `Miles_per_Gallon` / `Horsepower` (Europe row after F3 filter). `02-radio-rerun-click.png` |
| E3 | `on_select="ignore"` is not a widget | **PASS** (by construction) | Ignore chart is wrapped in `st.container(key="bind_radio_ignore")`; no selection markdown. |
| E4 | Unique Altair param names | **PASS** | Radio `name` attrs: `ignore_og_select_Origin`, `radio_og_select_Origin`, `allparams_og_select_Origin` |
| E5 | Bind with neither `fields` nor `encodings` | **N/A** | Explicit non-fix; encodings injection still runs. |
| E6 | Nested views without top-level `encoding` | **N/A** | Pre-existing `prepareSpecForSelections` gate. |

## Visual

| ID | Scenario | Result | File |
|----|----------|--------|------|
| V1 | Ignore radio chart: one Region group, points visible | **PASS** | `01-radio-ignore.png` |
| V2 | Rerun radio chart: not empty, not triple-bound | **PASS** | `02-radio-rerun.png` |
| V3 | After Europe: still one group, filtered points | **PASS** | `02-radio-rerun-europe.png` |
| V4 | Select dropdown: one control, points visible | **PASS** | `03-select-rerun.png` |
| V5 | #10308 ignore vs rerun: index=3 highlighted on both | **PASS** | `05-index-highlight-ignore.png`, `05-index-highlight-rerun.png` |
| V6 | Full-page final state | **PASS** | `final-state.png` |

## Interaction

| ID | Scenario | Result | Notes |
|----|----------|--------|-------|
| I1 | Radio click when bind is **not** in `selection_mode` | **PASS** | Client-side Vega filter; no extra widgets. |
| I2 | Combobox change | **PASS** | Filter updates; dropdown count stays 1. |
| I3 | Click unprojected point | **PASS** | App reruns; markdown shows data fields. |
| I4 / E2 | Click point on issue chart | **PASS** | Rerun from click param; radios stay 3. |
| I5 | Radio change when bind **is** in `selection_mode` | **PASS** | Rerun occurs; still 3 radios; Japan points visible. `06-radio-allparams-japan.png` |

## Issues found

### OBS-1 — Default Altair `value` is not in Streamlit selection state (low / follow-up)

**Severity:** Low (does not regress #8765 or the #10308 *visual* bug)

**Where:** Section 5, `on_select="rerun"` bar chart with `fields=["index"]`, `value=3`.

**Observed:** The bar at index=3 is highlighted in both ignore and rerun charts (the original #10308 empty/all-grey symptom is gone). Streamlit’s returned state is still:

```
{'selection': {'highlight_idx_rerun': {}}}
```

`payload_index3=False`. Vega applied the default selection; Streamlit widget state starts empty until a user click.

**Why this is not a FAIL of this PR:** The fields-guard restores Vega’s projected default so the mark highlights. Syncing that default into Streamlit widget state is a separate product question (widget identity / initial value), not encodings injection.

**Recommendation:** If authors need the default in `on_select` output without a click, file a follow-up. Do not block #8765 on it.

### Known remaining risks (not bugs in this change)

| Risk | Severity | Notes |
|------|----------|-------|
| Point param with `bind` but neither `fields` nor `encodings` | Low | Encodings are still injected; Altair’s documented binds set `fields`. Explicit non-fix. |
| Composed specs without top-level `encoding` | Low | `prepareSpecForSelections` only runs when both `params` and `encoding` exist at the top level. Pre-existing. |
| E2E snapshot not in tree | Info | `st_altair_chart_selection_bindings-radio_on_select_rerun` still needs `make update-snapshots` for CI. Widget counts are the deterministic signal. |

## Logs

Session: `work-tmp/debug/20260903-232937-test_app.py-3305`

- **Backend:** no `Error` / `Exception` / `Traceback` during QA.
- **Frontend:** only `Cannot send rerun backMessage when disconnected from server` during Playwright connect/reload. Typical debug-session noise; not caused by the spec preprocessor.

## Recommendations

1. **Ship the fields-guard.** User-visible #8765 (duplicate radios / empty plot) is fixed for radio, select, `selection_mode="…_single"`, and default all-params.
2. **Keep encodings injection for unprojected point params.** F6/E2 payloads include `Origin` / `Horsepower` / `Miles_per_Gallon`.
3. **Update the E2E snapshot** (`make update-snapshots`) so `st_altair_chart_selection_bindings_test.py` is green in CI.
4. **Optional follow-up:** surface Altair `selection_point(..., value=…)` in Streamlit’s initial `on_select` dict (OBS-1). Not required to close #8765.
5. **Do not** skip all `bind` params or stop injecting encodings for unprojected clicks.

## Environment

- `make debug work-tmp/qa-lusaka-v1/test_app.py`
- App: http://localhost:3001 → backend http://localhost:8501
- Runner: `STREAMLIT_APP_URL=http://localhost:3001 PYTHONPATH=. uv run python work-tmp/qa-lusaka-v1/qa_test.py`
- Charts requested SVG via `usermeta.embedOptions.renderer` so mark counts could be asserted. Widget counts and screenshots would catch the bug on canvas as well.
- Debug servers stopped after this report.

## Artifact index

| File | Role |
|------|------|
| `test-plan.md` | Functional / edge / visual / interaction plan |
| `test_app.py` | Six-section local-dataframe QA app |
| `qa_test.py` | Playwright runner |
| `qa-results.json` | Machine-readable PASS/FAIL |
| `01-radio-ignore.png` … `06-radio-allparams-japan.png` | Per-scenario screenshots |
| `final-state.png` | Full page after all interactions |
| `qa-report.md` | This report |
