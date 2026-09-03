# QA test plan: Altair bind widgets with `on_select` (#8765 / lusaka-v1)

**Issue:** [streamlit/streamlit#8765](https://github.com/streamlit/streamlit/issues/8765)
**Related:** [streamlit/streamlit#10308](https://github.com/streamlit/streamlit/issues/10308), [altair#3285](https://github.com/altair-viz/altair/issues/3285)
**Fix:** `prepareSpecForSelections` injects chart encodings only when a point param has **neither** `encodings` **nor** `fields`.
**App:** `work-tmp/qa-lusaka-v1/test_app.py`
**Runner:** `work-tmp/qa-lusaka-v1/qa_test.py`

## Bug under test

With `st.altair_chart(..., on_select="rerun")`, Altair `binding_radio` / `binding_select` params already project via `fields`. Streamlit used to inject all chart encodings onto those params. Vega-Lite then duplicated bind widgets (3 radios → 9) and `transform_filter` matched no points (empty chart). The same chart with `on_select="ignore"` was fine.

Unprojected click `selection_point()` (no `fields` / `encodings`) must still receive encodings so the payload is a PointSelection (data fields), not IndexSelection (`_vgsid_`).

## Functional

| ID | Scenario | Steps | Expected | Priority |
|----|----------|-------|----------|----------|
| F1 | `binding_radio` + `transform_filter` + `on_select="ignore"` | Load section 1. Count Region radios and marks. | Exactly **1** `"Region:"` label and **3** radios (USA / Europe / Japan), **not** 9. Graphics-document visible. Default USA filter shows **3** point marks. | P0 |
| F2 | Same chart + `on_select="rerun"` + `selection_mode` targeting the unprojected click selection (issue repro) | Load section 2. Count widgets and marks. | Same as F1: one Region control, 3 radios, 3 visible USA points. Chart is **not** empty. | P0 |
| F3 | F2 radio change filters points | On F2 chart, click **Europe**. | Still 1 Region label and 3 radios (no duplication after interaction). Marks remain visible; count stays 3 (Europe rows). No extra radios spawned. | P0 |
| F4 | `binding_select` + `on_select="rerun"` | Load section 3. Count dropdowns and marks. | Exactly **1** `"Region:"` label and **1** combobox. Graphics-document visible. Default USA shows 3 points. | P0 |
| F5 | F4 dropdown change | Select **Europe** in the combobox. | Still 1 combobox / 1 Region label. Marks remain visible (3 Europe points). | P0 |
| F6 | Click `selection_point()` without `fields`/`encodings` + `on_select="rerun"` | Load section 4. Click a data mark. Read selection markdown. | Payload includes encoded data fields (`Origin`, `Horsepower`, `Miles_per_Gallon`), **not** only `_vgsid_`. | P0 |
| F7 | #10308-style `fields=["index"]` + default `value` + `on_select="rerun"` | Load section 5. Inspect default highlight and returned state. | Intended bar (`index=3`) is highlighted (selected color vs grey). Neighbor bars are unselected color. Optional: selection state reflects `index` 3. | P1 |

## Edge

| ID | Scenario | Steps | Expected | Priority |
|----|----------|-------|----------|----------|
| E1 | `on_select="rerun"` with default `selection_mode=None` (all params) + radio bind | Load section 6. Count radios/marks. | Bind param is itself selected; still **1** Region group / **3** radios, points visible. Encodings must not be injected onto the fields-projected bind. | P1 |
| E2 | Unprojected click param on the issue chart still works under `selection_mode` | On F2 chart, click a visible point. | Streamlit reruns (click param is in `selection_mode`). Bind widgets stay unduplicated. Selection payload for the click param is PointSelection (data fields), not only `_vgsid_`. | P1 |
| E3 | `on_select="ignore"` does not register a widget | F1 chart has a keyed **container**, not `st-key-*` on the Vega element itself. | Chart still renders; no selection markdown. | P2 |
| E4 | Unique Altair param names across radio charts | Two radio charts on one page. | HTML radio `name` attributes do not collide; checking one chart’s radios does not affect the other. | P2 |
| E5 | Bind without `fields`/`encodings` (known remaining risk) | Not in app (explicit non-fix). | Document only: encodings injection still runs; widgets may duplicate. | P3 |
| E6 | Nested/composed views without top-level `encoding` | Not in app (`prepareSpecForSelections` requires top-level `params` **and** `encoding`). | Document only: pre-existing limitation. | P3 |

## Visual

| ID | Scenario | Steps | Expected | Priority |
|----|----------|-------|----------|----------|
| V1 | F1 chart screenshot | Capture section 1 chart. | Scatter with USA points; one radio group labeled Region. | P0 |
| V2 | F2 chart screenshot (default USA) | Capture section 2 chart at load. | Matches V1: points visible, **not** empty axes, **not** 3 stacked Region groups. | P0 |
| V3 | F2 after Europe | Capture after F3. | Europe points; still a single Region radio group. | P0 |
| V4 | F4 dropdown chart | Capture section 3. | One dropdown, USA points visible. | P1 |
| V5 | #10308 default highlight | Capture ignore vs rerun bar charts. | Bar at `index=3` uses selected color on **both**; other bars grey. Rerun chart must not look like “all grey”. | P1 |
| V6 | Full-page final state | Capture after all interactions. | All sections present; no duplicate bind widgets. | P2 |

## Interaction

| ID | Scenario | Steps | Expected | Priority |
|----|----------|-------|----------|----------|
| I1 | Radio click is client-side when bind param is **not** in `selection_mode` | F3: click Europe on F2. | Filter updates without requiring a Streamlit rerun. Widget counts unchanged. | P0 |
| I2 | Combobox change | F5. | Filter updates; one dropdown remains. | P0 |
| I3 | Click unprojected point (altair#3285) | F6. | App reruns; markdown shows data fields. | P0 |
| I4 | Click point on issue-repro chart | E2. | Rerun from click selection; radios stay at 3. | P1 |
| I5 | Radio change when bind **is** in `selection_mode` (E1) | Change Region on section 6. | Streamlit **does** rerun; still 3 radios after rerun; points still visible. | P1 |

## Out of scope

- Removing encodings injection entirely.
- Skipping params solely because they have `bind`.
- Limiting `prepareSpecForSelections` to names in `selectionMode`.
- Python-side spec mutation (none exists).
- Snapshot updates for `e2e_playwright/st_altair_chart_selection_bindings_test.py` (CI `make update-snapshots`).
