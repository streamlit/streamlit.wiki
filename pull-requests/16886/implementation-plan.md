# Implementation plan: Altair `mark_geoshape` charts render empty (#2910)

Branch: `lukasmasuch/vientiane`
Issue: https://github.com/streamlit/streamlit/issues/2910
Do not implement in this step — this document is the plan only.

---

## Bug summary and reproduction notes

Altair `mark_geoshape` charts often render as an empty Vega plot in Streamlit. Native Altair (Jupyter / `chart.save`) shows the map. The failure is in Streamlit's Vega-Lite marshalling and embed path, not in Altair itself.

### Confirmed reproduction (this workspace)

- Script: `work-tmp/debug/repro_2910.py`
- Spec dump: `work-tmp/debug/dump_2910_spec.py`
- Server: `make debug` at `http://localhost:3003`

| Case | Chart | Result in Streamlit (before fix) |
|---|---|---|
| (a) | `alt.topo_feature(us-10m.url, "states")` + `transform_lookup` on a population DataFrame (original issue) | Empty plot. Population legend is NaN. Vega warning: `Infinite extent for field "population"`. `us-10m.json` returns 200 OK, so the geo URL is not the problem. |
| (b) | GeoJSON loaded by URL (`alt.Data(url=..., format=json/features)`) | Works — two colored polygons. Control case. |
| (c) | Inline `FeatureCollection` via `alt.InlineData(values=..., format=json/features)` | Blank. Vega `TypeError` in `streamLine` / `FeatureCollection` / `projection.fitSize`. |

URL GeoJSON never enters `spec.datasets` or Arrow, which is why (b) works.

### Out of scope

- [#1002](https://github.com/streamlit/streamlit/issues/1002) GeoPandas `geometry` dtype. Do not add GeoDataFrame handling.
- Proto changes. `VegaLiteChart.datasets[].data` stays Arrow IPC bytes.
- [#16288](https://github.com/streamlit/streamlit/pull/16288) / [#6269](https://github.com/streamlit/streamlit/issues/6269) merge of existing `spec.datasets` with Arrow datasets in `_convert_altair_to_vega_lite_spec`. That merge is correct and is **not** this bug. Do not regress `alt.Chart.from_json` charts.

---

## Root cause

Two independent marshalling bugs. Both must be fixed. A mixed chart (inline FeatureCollection **and** a lookup table) needs both.

### Bug 1 — Named lookup tables are stripped from the spec, then inserted after Vega-Lite compile

Native Altair puts the lookup table in `spec.datasets` so Vega-Lite can compile `transform_lookup` (and any filter that depends on the joined field) on first embed.

Streamlit's path today:

1. `_to_arrow_dataset` in `lib/streamlit/elements/vega_charts.py` Arrow-serializes the lookup DataFrame and stores it in the transformer `datasets` map. That serialization is fine.
2. `_convert_altair_to_vega_lite_spec` merges those Arrow datasets into `chart_dict["datasets"]` (Arrow wins on key collisions). This is the #6269 fix and should stay.
3. `_marshall_chart_data` copies every entry to `proto.datasets`, then **`del spec["datasets"]`**. The spec JSON sent to the browser has no lookup rows.
4. Frontend `useVegaElementPreprocessor` → `generateSpec` **throws** if `spec.datasets` is present (`"Datasets should not be passed as part of the spec"`).
5. `useVegaEmbed.createView` calls `embed(container, spec)` **first**, then `view.insert(name, rows)` for each named Arrow dataset.

Vega-Lite compiles lookup+filter during `embed` against an empty lookup source. The geo `source_0` is filtered to nothing. `view.insert` is too late. Symptom: empty map, `Infinite extent for field "population"`.

### Bug 2 — Inline GeoJSON / TopoJSON is Arrow-flattened

Native Altair keeps a `FeatureCollection` (or Topology) in `spec.datasets` and points `data` at it with `format: {property: "features", type: "json"}` (or `type: "topojson"`).

`_marshall_chart_data` always does:

```python
dataset.data.data = (
    dataset_data
    if isinstance(dataset_data, bytes)
    else dataframe_util.convert_anything_to_arrow_bytes(dataset_data)
)
```

`convert_anything_to_arrow_bytes` on a FeatureCollection dict produces a 2×2 table (`type`, `features`). Vega then tries to `fitSize` a broken FeatureCollection → `TypeError` in `streamLine`. The geometry is gone.

Inline GeoJSON typically arrives via Altair's existing `datasets` (the #6269 merge path), **not** via `_to_arrow_dataset`, because `alt.InlineData` is not a pandas DataFrame. The transformer is still a defense-in-depth site: if a geo dict ever reaches `_to_arrow_dataset`, hashing Arrow bytes would destroy it before marshalling can see a dict.

### Why a proto change is unnecessary

Geo / TopoJSON payloads are already JSON. Keep them in `proto.spec` under `datasets`. Tabular named datasets stay on `proto.datasets` as Arrow. The frontend reconstitutes tabular named datasets into `spec.datasets` **before** `embed`.

---

## Relevant existing patterns

- **`_convert_altair_to_vega_lite_spec`** (`vega_charts.py` ~425–486): registers `_to_arrow_dataset`, calls `altair_chart.to_dict()`, then merges `{**existing_datasets, **datasets}` so `from_json` inline datasets survive (#6269). Do not replace this merge.
- **`_marshall_chart_data`** (`vega_charts.py` ~374–422): in-place. Named datasets → `proto.datasets` + delete `spec["datasets"]`. Top-level `data.values` / raw `data` → `proto.data`. URL `data` (`{url: ...}`) and `{name: ...}` refs are left in the spec. Extend the named-dataset loop; do not change URL handling.
- **`_to_arrow_dataset`** (`vega_charts.py` ~2469–2482): Altair transformer. Converts to Arrow bytes, names by `calc_hash(str(data_bytes))`, returns `{"name": name}`. Tabular DataFrames keep this path.
- **`test_chart_from_json_data_survives_roundtrip`**, **`test_layered_chart_from_json_keeps_its_inline_datasets`**, **`test_regular_chart_datasets_still_arrow_serialized`** (`vega_charts_test.py` ~557–652): #6269 regressions. Must stay green. Tabular data remains Arrow on the proto, not inlined as JSON rows in `proto.spec`.
- **`test_datasets_in_spec`** / **`test_datasets_correctly_in_spec`** (`vega_charts_test.py` ~1538–1556): `st.vega_lite_chart({"datasets": {"foo": df1}})` currently asserts `spec["datasets"]` is stripped. After the fix these still pass for **tabular** DataFrames. Add new tests for geo payloads that **remain** in the spec.
- **`useVegaEmbed.createView`** (`useVegaEmbed.ts` ~115–204): `embed` then `getDataArrays` → `view.insert` for every named dataset, plus `getInlineData` → `view.insert(defaultDataName)`. Unnamed `proto.data` insert and `updateView` stay. Named datasets move to pre-embed `spec.datasets`.
- **`getDataArrays` / `getDataArray`** (`arrowUtils.ts`): Quiver → JSON row objects. Reuse this to build `spec.datasets` rows. Do not add a parallel converter.
- **`generateSpec`** (`useVegaElementPreprocessor.ts` ~219–334): `JSON.parse(inputSpec)`, theme/size/padding, then throws on `spec.datasets`. Remove the throw so geo `datasets` in `proto.spec` survive. Do not strip `datasets`.
- **Mutually exclusive data vs datasets** (`arrowUtils.ts` `VegaLiteChartElement`): unnamed `data` and named `datasets` are not both populated in production. Keep that contract.
- **E2E static files**: `e2e_playwright/AGENTS.md` — no live CDN/GitHub URLs. Put assets in `e2e_playwright/static/` and reference them as `./app/static/<file>`. Follow `st_altair_chart.py` + `st_altair_chart_test.py` (container `key=` + `get_element_by_key`, `get_vega_graphics_document` from `shared/vega_utils.py`, `NUM_CHARTS`).
- **Comments**: describe current behavior / why the code exists. Do not narrate the old bug.

---

## Files to create or modify

### Create

| File | Why |
|---|---|
| `e2e_playwright/static/two_polygons.geo.json` | Tiny GeoJSON FeatureCollection (two unit squares, feature `id` 1 and 2, `properties.name`). Used as a local URL for lookup and loaded in Python for inline FeatureCollection. |
| `e2e_playwright/static/two_polygons_population.json` | Tiny lookup table: `[{"id": 1, "population": 100}, {"id": 2, "population": 200}]`. |

### Modify — backend

| File | Change |
|---|---|
| `lib/streamlit/elements/vega_charts.py` | Add `_is_geojson_or_topojson_payload` and `_named_datasets_with_geo_format`. In `_marshall_chart_data`, leave geo/json-format dict payloads in `spec.datasets`; Arrow-serialize only tabular named datasets. In `_to_arrow_dataset`, if the payload is geo, store the raw dict (not Arrow bytes) and still return `{"name": ...}`. Update `_marshall_chart_data`'s docstring to match. |

### Modify — frontend

| File | Change |
|---|---|
| `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaEmbed.ts` | Before `embed`, shallow-copy the spec and merge named Arrow datasets into `spec.datasets` as JSON rows. `view.insert` only unnamed `proto.data` (and keep `updateView` as-is). |
| `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaElementPreprocessor.ts` | Delete the `if (spec.datasets) throw ...` block in `generateSpec`. |

### Modify — tests

| File | Change |
|---|---|
| `lib/tests/streamlit/elements/vega_charts_test.py` | Keep `test_datasets_in_spec` (tabular still stripped). Add geo + lookup marshalling tests. Do not weaken #6269 tests. |
| `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaEmbed.test.ts` | Named datasets on `createView` go to `embed`'s spec, not `view.insert`. |
| `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaElementPreprocessor.test.ts` | Replace `throws when datasets are included in the spec` with a preserves-datasets assertion. |
| `e2e_playwright/st_altair_chart.py` | Append two keyed geoshape charts (lookup + inline). |
| `e2e_playwright/st_altair_chart_test.py` | Bump `NUM_CHARTS` (12 → 14). Add snapshot/visibility tests keyed by container. |

### Do not touch

- Protobuf definitions / generated code
- `_convert_altair_to_vega_lite_spec` merge logic (unless a geo dict accidentally becomes Arrow bytes there — that is handled in `_to_arrow_dataset` / `_marshall_chart_data`)
- `updateView` / `updateData` in `useVegaEmbed.ts` (reruns still replace named datasets via `view.data` / `view.insert`)
- GeoPandas / geometry-column handling

---

## Implementation steps

### 1. Backend detection helpers (`vega_charts.py`)

Add two private helpers next to `_marshall_chart_data`. Prefix with `_`.

**`_is_geojson_or_topojson_payload(data: Any) -> bool`**

Return true when `data` is:

- a `dict` whose `"type"` is `"FeatureCollection"`, `"Topology"`, or `"Feature"`
- a `dict` with both `"arcs"` and `"objects"` (Topology without a type)
- a non-empty `list` whose first element is a `dict` with `"type" == "Feature"` and a `"geometry"` key

Do not treat pandas DataFrames or Arrow bytes as geo.

**`_named_datasets_with_geo_format(spec: VegaLiteSpec) -> set[str]`**

Walk the spec (dicts and lists, including `layer` / `hconcat` / `vconcat` / `concat` / `facet` / `repeat` / nested `spec`, plus `transform[].from.data`) and collect `data.name` whenever `data.format.type` (string, case-insensitive) is `"json"` or `"topojson"`.

Use this only as an additional keep-in-spec signal when the **payload is a `dict`** (FeatureCollection / Topology). A JSON **list of plain records** with `format.type == "json"` stays on the Arrow path; Bug 1 is fixed on the frontend by merging those rows into `spec.datasets` before embed. That avoids pulling ordinary tabular JSON out of Arrow.

### 2. `_marshall_chart_data` — keep geo in the spec

Replace the current “copy everything then `del spec['datasets']`” loop with:

1. Build `geo_format_names = _named_datasets_with_geo_format(spec)`.
2. For each `(name, payload)` in `spec["datasets"]`:
   - **Keep in spec** (do not Arrow, do not add to `proto.datasets`) when:
     - `_is_geojson_or_topojson_payload(payload)`, or
     - `name in geo_format_names` **and** `payload` is a `dict` (not `bytes`, not a list of records, not a DataFrame).
   - **Otherwise** (tabular): existing behavior — `proto.datasets.add()`, `name` / `has_name = True`, `data.data = payload if bytes else convert_anything_to_arrow_bytes(payload)`.
3. If any payloads were kept, set `spec["datasets"]` to that remaining dict. If none remain, `del spec["datasets"]`.

Bytes payloads from `_to_arrow_dataset` are always tabular after step 3 below; do not try to sniff geo inside Arrow bytes.

Update the function docstring: named tabular datasets are moved to the proto as Arrow; GeoJSON/TopoJSON named datasets stay in the spec JSON so Vega-Lite can compile them on embed. Leave the existing TODO about `convert_anything_to_arrow_bytes` only if it still applies to the tabular branch; do not add history comments.

`json.dumps(spec)` in the enqueue path (`~2398`) already JSON-encodes remaining `spec.datasets`. FeatureCollection dicts are serializable. No proto field changes.

### 3. `_to_arrow_dataset` — do not Arrow geo dicts

At the top of `_to_arrow_dataset`, if `_is_geojson_or_topojson_payload(data)`:

- Name with `calc_hash` of a stable JSON dump (`json.dumps(data, sort_keys=True, default=str)`), not Arrow bytes.
- Store the **raw dict** in `datasets[name]`.
- Return `{"name": name}` as today.

Tabular DataFrames (including anything that is not a geo dict) keep `convert_anything_to_arrow_bytes` + hash of bytes. GeoPandas DataFrames are not dicts and stay out of scope.

### 4. Frontend: stop throwing on `spec.datasets`

In `generateSpec` (`useVegaElementPreprocessor.ts` ~322–324), **delete**:

```ts
if (spec.datasets) {
  throw new Error("Datasets should not be passed as part of the spec")
}
```

`JSON.parse` already preserves `datasets`. Do not strip or rewrite them. Theme/size/padding logic stays.

### 5. Frontend: merge named Arrow datasets before `embed`

In `useVegaEmbed.createView`, after `finalizeView()` and **before** `embed(...)`:

1. `const dataArrays = getDataArrays(latestDatasetsRef.current)`.
2. Build a spec object for embed without mutating the preprocessor spec (that object is also used for copy-to-clipboard):
   - If `spec` is a string, `JSON.parse` it; otherwise shallow-copy `{ ...spec }`.
   - If `dataArrays` is non-null and has at least one key:

     ```ts
     specForEmbed.datasets = {
       ...(specForEmbed.datasets ?? {}),
       ...dataArrays,
     }
     ```

     Existing geo entries in `spec.datasets` are kept. Arrow JSON rows fill in lookup / tabular names. Collision policy matches the backend merge: later (Arrow rows) win. Names should not collide in practice (Altair content-hash vs `data-…` geo names).
3. `embed(container, specForEmbed, options)`.
4. Keep the default-dataset-name heuristic (`datasetNames.length === 1` → that name, else `vgSpec.data` → `"source"`).
5. If `getInlineData(latestDataRef.current)` is non-null, `view.insert(defaultDataName, dataObj)` as today.
6. **Do not** `view.insert` named datasets on first create. Inserting after compile is Bug 1, and inserting after putting rows in `spec.datasets` would duplicate rows.

`updateView` / `updateData` stay: reruns still `view.data` / `view.insert` / `view.remove` named Arrow datasets. Those views were compiled with data already present.

Empty `getDataArrays` (`{}` or `null`): do not assign `spec.datasets = {}`. Only merge when there is at least one named table.

### 6. Constraints while coding

- Minimal diff. No new dependencies. No proto change.
- Follow neighboring style (`from streamlit import dataframe_util`, `_` prefix, keyword-only extras).
- Comments describe current behavior only.
- Do not inline ordinary DataFrames into `proto.spec` — that would break `test_regular_chart_datasets_still_arrow_serialized` and “Show data”.

---

## Test strategy

### Python unit tests (`lib/tests/streamlit/elements/vega_charts_test.py`)

Keep using `DeltaGeneratorTestCase` in this file (existing class style). Add tests next to `test_regular_chart_datasets_still_arrow_serialized` / `test_datasets_in_spec`. Do not import `_marshall_chart_data` unless a helper is cleaner; prefer `st.altair_chart` / `st.vega_lite_chart` and inspect `proto.spec` + `proto.datasets`.

**Must remain passing (do not weaken):**

- `test_datasets_in_spec` — tabular `datasets: {foo: df1}` still stripped from spec JSON; data lives on `proto.datasets`.
- `test_datasets_correctly_in_spec` — spec keeps `data: {name: foo}` only.
- `test_chart_from_json_data_survives_roundtrip`
- `test_layered_chart_from_json_keeps_its_inline_datasets`
- `test_regular_chart_datasets_still_arrow_serialized`

**Add:**

1. **`test_inline_geojson_featurecollection_stays_in_spec_datasets`**
   - Build the same tiny FeatureCollection as the repro (two polygons, `properties.name`).
   - `alt.Chart(alt.InlineData(values=..., format=alt.DataFormat(property="features", type="json"))).mark_geoshape()`.
   - `st.altair_chart(...)`.
   - Parsed `proto.spec["datasets"]` contains a dict with `"type": "FeatureCollection"` and `len(features) == 2`.
   - That named dataset is **not** on `proto.datasets` (no Arrow flattening).
   - `spec["data"]["format"]["type"] == "json"` (or equivalent Altair output).
   - Negative: decoding any `proto.datasets` entry as a pandas frame must not yield columns `type`/`features` for this chart (proto.datasets should be empty).

2. **`test_lookup_dataframe_still_arrow_serialized_on_proto`**
   - Tiny URL geo is unnecessary here; a `mark_bar`/`mark_geoshape` chart whose only named dataset is a pandas lookup-style DataFrame is enough, **or** a geoshape with `transform_lookup` from a DataFrame plus `alt.Data(url="https://example.invalid/map.json")` so geo stays a URL.
   - Assert the lookup/table dataset is on `proto.datasets` as Arrow (round-trip via `convert_arrow_bytes_to_pandas_df`) and **not** left as a JSON list in `spec["datasets"]`.
   - This proves Bug 1 is not “fixed” by dumping tabular data into `proto.spec`.

3. **`test_inline_geojson_plus_lookup_keeps_geo_in_spec_and_table_on_proto`** (covers mixed chart)
   - Inline FeatureCollection with feature `id` + `transform_lookup` from a 2-row DataFrame (`id`, `population`).
   - Spec `datasets` still has the FeatureCollection dict.
   - Proto has exactly one Arrow dataset whose columns include `id` and `population`.
   - Negative: FeatureCollection is not Arrow-flattened; lookup table is not the only thing in `spec.datasets`.

Optional helper-level tests (same file or small extra tests): Feature payload, Topology `{type: Topology, arcs, objects}`, and a list of Feature dicts are kept; a list of `{x, y}` records is Arrow-serialized.

Run: `uv run pytest lib/tests/streamlit/elements/vega_charts_test.py -k "datasets_in_spec or geojson or lookup_dataframe or from_json or regular_chart_datasets"`.

### Frontend unit tests

**`useVegaElementPreprocessor.test.ts`**

Replace:

```ts
it("throws when datasets are included in the spec", () => {
  expect(() => renderSpec({ mark: "bar", datasets: { foo: [] } })).toThrow(
    "Datasets should not be passed as part of the spec"
  )
})
```

with an assertion that `renderSpec({ mark: "bar", datasets: { foo: featureCollection } })` **does not throw** and `spec.datasets.foo` is unchanged. Use a tiny FeatureCollection fixture. Negative: a spec **without** `datasets` still has no `datasets` key.

**`useVegaEmbed.test.ts`**

`embed` is already mocked. `getDataArrays` is already mocked.

- Update **`uses latest props data/datasets on createView after rerender`**: after `createView(containerRef, {})`, `embed` is called with a spec whose `datasets.new` is `[{ x: 1 }]`. `view.insert` is **not** called for `"new"`. Keep asserting `getDataArrays` received `updatedDatasets`.
- Update **`creates a new Vega view via embed...`**: still no insert when `getDataArrays` returns `{}`.
- Update **`uses single dataset name as default for inline data insert`**: named rows go to `embed` spec; `view.insert` is only the inline `getInlineData` call targeting `"only"`.
- Add **`merges named arrow datasets into existing spec.datasets before embed`**: pass `createView(ref, { datasets: { geo: featureCollection } })` with `getDataArrays` returning `{ lookup: [{ id: 1, population: 10 }] }`. The object passed to `embed` has both `geo` and `lookup`. `view.insert` is not called. Negative: original spec object passed into `createView` is not mutated (`spec.datasets` still has only `geo` if it started that way — pass a clone-sensitive object).
- Keep **`uses 'source' as default dataset name when no datasets but vgSpec.data present`**: unnamed insert unchanged.
- Keep `updateView` tests: named dataset updates still use `view.data` / `view.insert` / `view.remove`.

Run from `frontend/`: `yarn test lib/src/components/elements/ArrowVegaLiteChart/useVegaEmbed.test.ts lib/src/components/elements/ArrowVegaLiteChart/useVegaElementPreprocessor.test.ts`.

### E2E (`st_altair_chart.py` + `st_altair_chart_test.py`)

Do **not** hit `cdn.jsdelivr.net`, GitHub raw, or `vega_datasets` URLs.

**Assets** (tiny, committed):

- `e2e_playwright/static/two_polygons.geo.json` — FeatureCollection, two polygons, `id` 1/2, `properties.name` `"left"` / `"right"`. Same coordinates as `work-tmp/debug/repro_2910.py` case (c).
- `e2e_playwright/static/two_polygons_population.json` — `[{"id": 1, "population": 100}, {"id": 2, "population": 200}]`.

**App** — append at the end of `st_altair_chart.py` so existing `nth()` snapshot indices (0–8, 9, 10) stay valid. Bindings chart is already keyed; new charts must be keyed too.

1. **Lookup choropleth (Bug 1 / case a)**  
   `st.container(key="altair_geoshape_lookup")`  
   Geo source: `alt.Data(url="./app/static/two_polygons.geo.json", format=alt.DataFormat(property="features", type="json"))`.  
   Lookup: `pd.read_json` of the local static file (path via `pathlib` relative to the app file, **or** inline the two rows in Python after loading the JSON file — the file must exist under `static/`).  
   `mark_geoshape` + `encode(color="population:Q")` + `transform_lookup(lookup="id", from_=alt.LookupData(...))` + `project(type="identity", reflectY=True)` + small `properties(width=..., height=...)`.  
   `st.altair_chart(..., width="content")`.

2. **Inline FeatureCollection (Bug 2 / case c)**  
   `st.container(key="altair_geoshape_inline")`  
   `json.loads` of `two_polygons.geo.json` from disk → `alt.InlineData(values=..., format=alt.DataFormat(property="features", type="json"))` → `mark_geoshape` + `encode(color="properties.name:N")` + identity projection.

Do not add a live-URL control; case (b) is already proven by the lookup chart’s local URL geo source (geo-by-URL continues to work, and the lookup join is the new coverage).

**`st_altair_chart_test.py`:**

- `NUM_CHARTS = 14` (was 12). Every `to_have_count(NUM_CHARTS)` picks this up.
- New test `test_geoshape_lookup_and_inline_featurecollection_render` (single aggregated scenario):
  - `expect(charts).to_have_count(NUM_CHARTS)`
  - For each keyed container: `expect(get_vega_graphics_document(chart)).to_be_visible()`, `expect(chart.locator("canvas, svg").first).to_be_visible()`
  - `expect(app.get_by_test_id("stException")).to_have_count(0)` (no `fitSize` / compile crash)
  - `assert_snapshot` each chart: `st_altair_chart-geoshape_lookup`, `st_altair_chart-geoshape_inline_geojson`
- Snapshots must show **filled colored polygons**, not an empty axes box. Lookup snapshot must show a quantitative legend with real numbers (not NaN).
- Ignore first-run snapshot mismatches; they are updated manually.

Run: `make run-e2e-test e2e_playwright/st_altair_chart_test.py` (frontend must be rebuilt with `make frontend-fast` if TS changed).

### How the fix will be verified

| Check | Pass criteria |
|---|---|
| Python marshalling | Inline FeatureCollection remains a FeatureCollection in `proto.spec` `datasets`. Lookup DataFrame remains Arrow on `proto.datasets`. `from_json` charts still deliver Arrow named datasets. |
| Frontend preprocessor | Specs with `datasets` parse; geo payload is not dropped. |
| Frontend embed | First `embed` argument includes lookup rows under `spec.datasets`. No `view.insert` of those named rows on create. Unnamed `proto.data` still inserted. `updateView` still updates named datasets. |
| E2E lookup | Two polygons colored by population; legend not NaN; no empty plot; no `stException`. |
| E2E inline | Two polygons colored by name; no blank canvas. |
| Manual repro | Re-run `work-tmp/debug/repro_2910.py` via `make debug`. (a) US choropleth fills; (b) unchanged; (c) two polygons. Browser console: no `Infinite extent for field "population"` on (a), no `TypeError` in `streamLine`/`fitSize` on (c). |
| `make check` | Format, lint, types, unit tests on changed files. |

---

## Whether Phase 4 QA is warranted

**Yes.** This is user-visible chart rendering (`st.altair_chart` / Vega-Lite geoshape). Empty maps and NaN legends are the product bug.

After implementation, run the `qa-testing-feature` agent (output dir `work-tmp/qa-vientiane`). QA should:

- Exercise `repro_2910.py` cases (a)(b)(c) in `make debug` (light and dark if theming affects the legend).
- Confirm lookup choropleth is filled, legend values are finite, URL GeoJSON still renders, inline FeatureCollection renders.
- Confirm ordinary Altair charts (scatter/bar from `st_altair_chart.py`) still render — no regression from merging `spec.datasets` or removing the preprocessor throw.
- Confirm `from_json` / named Arrow datasets still update on rerun (selection charts if cheap to click).
- Note #1002 GeoPandas as explicitly untested / out of scope.

Do not skip Phase 4 because unit tests are green: Vega compile-time vs `view.insert` timing only shows up in a real embed.
