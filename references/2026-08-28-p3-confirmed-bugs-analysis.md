# P3 confirmed bugs analysis

Agent-generated triage of every **open** GitHub issue labeled
`priority:P3`, `status:confirmed`, and `type:bug` in
[streamlit/streamlit](https://github.com/streamlit/streamlit) as of 2026-08-28
(82 issues). Each issue was inspected in the current
`develop` codebase; simple fixes were sometimes prototyped locally and then
discarded so this document stays analysis-only.

**Not human-reviewed.** Scores and feasibility calls are agent judgments.

Status: 10 of 82 analyzed. Remaining: #5620, #5686, #6099, #6404, #6494, #6916, #7087, #7216, #7397, #7513, #7862, #7955…

## How to read this

| Field | Meaning |
|---|---|
| **Already closed/fixed** | `True` if the reported behavior is already gone on current `develop` (issue may still be open). |
| **Valid and feasible** | `True` if it is a real Streamlit bug and a fix in this repo is realistic. |
| **Requires product decisions** | `True` if a correct fix would change documented/expected behavior or public API. |
| **Complexity** | `1` trivial/localized … `5` architectural or large migration. |
| **Requires/preferred upstream fix** | `True` if the right fix is in a dependency (Altair, Plotly, pydeck, browser, etc.). |

## Index

| Issue | Title | Closed/fixed | Valid+feasible | Product decision | Complexity | Upstream |
|---|---|:---:|:---:|:---:|:---:|:---:|
| [#2302](https://github.com/streamlit/streamlit/issues/2302) | pydeck_chart not showing different pydeck Views types | False | True | False | 3 | False |
| [#2514](https://github.com/streamlit/streamlit/issues/2514) | set_page_config page icons do not work in Safari | False | True | False | 3 | True |
| [#2590](https://github.com/streamlit/streamlit/issues/2590) | Deck object with PointCloudLayer cannot be integrated properly with pydeck_chart | False | True | False | 3 | False |
| [#2910](https://github.com/streamlit/streamlit/issues/2910) | Altair mark_geo chart not rendered | False | True | False | 3 | False |
| [#2975](https://github.com/streamlit/streamlit/issues/2975) | Server shutdown fails to exit while processing infinite loop | False | True | False | 2 | False |
| [#3082](https://github.com/streamlit/streamlit/issues/3082) | Streamlit protobuf names may collide with those of other packages | False | True | False | 3 | False |
| [#3533](https://github.com/streamlit/streamlit/issues/3533) | Element values are not restored properly after `st.rerun` | False | True | False | 2 | False |
| [#4780](https://github.com/streamlit/streamlit/issues/4780) | Doesn't display Altair text when text is positioned with `altair.value()` | False | True | False | 3 | False |
| [#5044](https://github.com/streamlit/streamlit/issues/5044) | empty() does not remove cleared elements? | False | True | False | 3 | False |
| [#5099](https://github.com/streamlit/streamlit/issues/5099) | Inconsistent behavior when value is outside of (min_value, max_value) for st.slider and st.number_value | False | True | True | 3 | False |

## Details

### [#2302](https://github.com/streamlit/streamlit/issues/2302): pydeck_chart not showing different pydeck Views types

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

st.pydeck_chart still ignores pydeck View types (OrbitView, OrthographicView, FirstPersonView, GlobeView). The backend already serializes views into proto.json; the frontend deletes them, never registers View classes on JSONConverter, always mounts a MapView StaticMap, and hardcodes controller/NavigationControl.

<details>
<summary>Root-cause notes</summary>


Issue #2302 (opened 2020, still OPEN, labels type:bug + status:confirmed + priority:P3 + feature:st.pydeck_chart) reports that changing pdk.View(type=...) from MapView to OrbitView/OrthographicView/etc. has no effect. Fanilo confirmed in 2020 that views were dropped and a default StaticMap was used. That is still true on current develop.

Code path: st.pydeck_chart (lib/streamlit/elements/deck_gl_json_chart.py) assigns pydeck_obj.to_json() to DeckGlJsonChart.proto.json with no views filtering. AppTest on 2026-08-28 confirmed proto.json contains {"@@type": "OrbitView", "controller": true}. Protobuf is a JSON string (proto/streamlit/proto/DeckGlJsonChart.proto field json) so no proto change is needed. Frontend parse: useDeckGl parses element.json, then explicitly `delete jsonCopy?.views` (useDeckGl.tsx) 'to avoid a console warning', then jsonConverter.convert(). jsonConverter.ts registers only layer classes from @deck.gl/layers|aggregation-layers|geo-layers|mesh-layers|carto — not MapView/OrbitView/OrthographicView/FirstPersonView/GlobeView from @deck.gl/core. Default pydeck JSON always includes views: [{@@type: MapView}], which is why converting views without registering those classes warns. DeckGlJsonChart.tsx then renders <DeckGL viewState={...} controller layers={...}> wrapping StaticMap + NavigationControl; it never passes a views prop, parameters, or mapProvider=None. Theme code also injects a Carto mapStyle whenever mapStyle is unset, which fights GlobeView (pydeck emits map_provider=None, mapStyle='__MAP_STYLE__', @@type='_GlobeView', parameters.cull).

Related: #2590 (PointCloudLayer + OrbitView, same root cause), #9933 (GlobeView labeled enhancement; same views drop), forum https://discuss.streamlit.io/t/pydeck-chart-not-showing-different-pydeck-views-types/7396. No linked fix PRs. Workaround historically: deck.to_html() in components.html.

Scoring: already_closed_fixed=false because develop still deletes views. valid_and_feasible=true — real bug, fix is in Streamlit frontend. requires_product_decisions=false — honoring Deck.views is documented pydeck/st.pydeck_chart behavior ('3D maps, point clouds, and more'), not an API change. complexity=3 — localized to DeckGlJsonChart (jsonConverter, useDeckGl, DeckGlJsonChart, types, unit+e2e tests) but not a one-liner: must register views, stop deleting them, pass views/parameters to DeckGL, skip StaticMap+NavigationControl for non-MapView, skip default Carto style when mapProvider is null, alias _GlobeView, keep MapView/selection/viewState-diff working. Multi-view split layouts can be a follow-up. requires_upstream_fix=false — @deck.gl/core already ships the View classes.

Suggested fix: (1) Import MapView, OrbitView, OrthographicView, FirstPersonView, GlobeView from @deck.gl/core and add them (plus _GlobeView: GlobeView) to JSONConverter.classes. (2) Remove delete jsonCopy.views; put views on DeckObject. (3) Pass views (and parameters) into <DeckGL>. (4) Render StaticMap + zoom NavigationControl only when the spec is a geospatial MapView with a real mapStyle (not __MAP_STYLE__). (5) Do not overwrite mapStyle when mapProvider is null. (6) Prefer view.controller over hardcoded controller={true}. (7) Unit tests that OrbitView survives convert(); e2e snapshots for OrbitView (and GlobeView). Do not implement as a tiny patch — omitting StaticMap/style injection is required for OrbitView/GlobeView to look correct. Fix not prototyped because it is moderate multi-file frontend work, not a small obvious change.


</details>

### [#2514](https://github.com/streamlit/streamlit/issues/2514): set_page_config page icons do not work in Safari

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** True

Safari still ignores Streamlit's post-load favicon swap: index.html ships `/favicon.png`, then `st.set_page_config` updates `link[rel='shortcut icon']` over the WebSocket after the script runs. WebKit intentionally does not apply dynamic favicon changes, so the tab keeps the default Streamlit mark; a same-session JS tweak will not fix it.

<details>
<summary>Root-cause notes</summary>


The bug is still present on current develop and remains an open, team-confirmed P3 with the `upstream` label (last user ping 2026-04-26). Path: `st.set_page_config(page_icon=...)` → `PageConfig.favicon` ForwardMsg → `App.handlePageConfigChanged` → `handleFavicon` / `overwriteFavicon`, which only mutates the existing `link[rel='shortcut icon']` href. `frontend/app/index.html` always declares `/favicon.png` before JS/WebSocket, so Safari snapshots the default icon first. WebKit bug 75877 / Apple engineer comments state they purposefully do not allow scripted favicon changes; Ken McGrady confirmed Safari Technology Preview still fails (2025-09). PR #10539 also documented that emoji favicons are SVG data URLs, which older Safari (pre-26) does not use as tab icons. Related open enhancements #9058 and #10407 ask to bake title/favicon into the initial HTML / config.toml. A useful Streamlit workaround is feasible without API changes: persist the last page icon (bytes, not session `/media/` URLs), serve it from a stable hashed path, and point `index.html` at that URL on subsequent loads; rasterize emoji/material icons to PNG for Safari <26; optionally add `apple-touch-icon` for home-screen installs (#16157). First visit and same-session dynamic icons would still be wrong unless a static config default is added. Do not bother with remove-and-reinsert link hacks — they cannot override WebKit policy. No local prototype: a small frontend-only change cannot work; the HTML-injection approach is moderate (complexity 3) and was not implemented.


</details>

### [#2590](https://github.com/streamlit/streamlit/issues/2590): Deck object with PointCloudLayer cannot be integrated properly with pydeck_chart

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

st.pydeck_chart still cannot render the official pydeck PointCloudLayer + OrbitView recipe: the cloud is flattened onto a Carto/Mapbox MapView, orbit rotation is ignored, and the basemap cannot be turned off. PointCloudLayer itself is already registered and serialized; this is the same frontend views/StaticMap bug as #2302, with the extra requirement that OrbitView must skip StaticMap even when pydeck's default Carto mapStyle is present.

<details>
<summary>Root-cause notes</summary>


Issue #2590 (opened 2021-01-12, still OPEN, labels type:bug + status:confirmed + priority:P3 + feature:st.pydeck_chart) reports three symptoms for the official pydeck PointCloudLayer gallery (https://deckgl.readthedocs.io/en/latest/gallery/point_cloud_layer.html): the cloud is flat, the map cannot be disabled, and OrbitView does not work. Johannes labeled it a possible duplicate of #2302. That is correct at the root-cause level; there is no separate missing-layer bug.

Current code path: st.pydeck_chart (lib/streamlit/elements/deck_gl_json_chart.py) assigns pydeck_obj.to_json() to DeckGlJsonChart.proto.json with no filtering. AppTest inspect_pointcloud.py on 2026-08-28 confirmed proto.json still contains layers[0].@@type=PointCloudLayer, views=[{@@type: OrbitView, controller: true}], and cartesian initialViewState {target, rotationX, rotationOrbit, zoom}. PointCloudLayer is already in JSONConverter via ...layers from @deck.gl/layers (and in LAYER_TYPE_TO_FILL_FUNCTION). CSVLoader is registered, so the original GitHub CSV URL would load. pydeck 0.9.3 does not emit coordinateSystem for this recipe; deck.gl infers cartesian vs lnglat from whether the viewport is geospatial.

The break is entirely frontend, same as #2302: useDeckGl.tsx does `delete jsonCopy?.views` 'to avoid a console warning'; jsonConverter.ts never registers OrbitView/MapView/etc. from @deck.gl/core; DeckGlJsonChart.tsx always mounts <DeckGL controller> wrapping StaticMap + NavigationControl and never passes a views prop. Theme code injects a Carto mapStyle when mapStyle is unset. Forced MapView then treats cartesian x/y/z as lng/lat (tiny blob near 0,0) and ignores target/rotationOrbit — matching the 'flat cloud on a world map' screenshots.

PointCloudLayer-specific extra vs a generic Views bug: the official gallery Deck still serializes mapProvider=carto and a Carto mapStyle even with OrbitView (it does not set map_provider=None). So a fix that only skips Carto injection when mapStyle is missing would still show a basemap for this issue. StaticMap + zoom controls must be omitted whenever the spec is not a geospatial MapView, including OrbitView with a leftover mapStyle. Issue #809 (closed enhancement, map_enabled flag) is the same 'cannot disable map' symptom; the right fix is view-aware basemap mounting, not a new public API. Closed #1395 was an earlier PointCloudLayer report closed for inactivity after suggesting adding latitude/longitude (a MapView workaround, not a 3D fix). Open #9933 (GlobeView) and #16311 (native 3D viewer) are related but not substitutes. No linked fix PRs.

Scoring: already_closed_fixed=false because develop still deletes views and always mounts StaticMap. valid_and_feasible=true — real bug, PointCloudLayer class is already present, fix is in Streamlit frontend. requires_product_decisions=false — honoring Deck.views and not drawing a basemap for OrbitView is documented pydeck/st.pydeck_chart behavior ('3D maps, point clouds, and more'), not an API change. complexity=3 — same coordinated DeckGlJsonChart work as #2302 (register views, stop deleting them, pass views/parameters, skip StaticMap for non-MapView even if mapStyle is set, keep MapView/selection/viewState-diff). Not a one-liner; not a new element. requires_upstream_fix=false — @deck.gl/layers already ships PointCloudLayer and @deck.gl/core already ships OrbitView.

Suggested fix: implement the #2302 views plumbing and treat this issue as the PointCloudLayer acceptance test. Do not add a Streamlit-only map_enabled flag. Unit-test that PointCloudLayer+OrbitView survives convert() and does not mount StaticMap; e2e snapshot of a local (non-URL) point cloud. Fix not prototyped because it is the same moderate multi-file frontend change as #2302, not a small PointCloudLayer-only patch.


</details>

### [#2910](https://github.com/streamlit/streamlit/issues/2910): Altair mark_geo chart not rendered

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

st.altair_chart still fails to render mark_geoshape charts that use transform_lookup or inline GeoJSON, while URL-only geoshape charts work. Named lookup tables are stripped from the Vega-Lite spec and injected with view.insert after embed, so Vega never joins them onto the URL TopoJSON; inline FeatureCollection dicts are Arrow-flattened and lose geometry. A local prototype that attaches named datasets before embed and keeps GeoJSON in spec.datasets passes unit tests.

<details>
<summary>Root-cause notes</summary>


Issue #2910 (opened 2021, still OPEN, labels type:bug + status:confirmed + priority:P3 + feature:st.altair_chart + area:arrow + area:geospatial) reports that Altair mark_geoshape + transform_lookup renders empty in Streamlit while native Altair shows a choropleth. Ken McGrady reproduced it. Comments add a second failure: inline GeoJSON FeatureCollection is blank, URL GeoJSON works. No linked fix PR. Related open #1002 (GeoPandas geometry dtype) and #6099 (compound Altair data drop); #6269 (from_json datasets) was fixed in #16288 and is a sibling marshalling bug, not this one. Code path: st.altair_chart -> _convert_altair_to_vega_lite_spec (_to_arrow_dataset) -> _marshall_chart_data -> frontend useVegaEmbed.createView -> vega-embed then view.insert. For the original chart, backend serialization is now structurally correct: data stays {url, format: topojson/states}, the pandas lookup table is Arrow-serialized as a named dataset, transform.lookup.from.data.name points at it, projection albersUsa is present. _marshall_chart_data then deletes spec.datasets. useVegaEmbed embeds that spec, then view.insert(name, rows)+runAsync(). Vega-Lite compiles lookup onto source_0 (URL TopoJSON) with from=<hash> and filter isValid(datum.population). A headless Vega 6.4 run on 2026-08-28 showed insert-after-embed leaves source_0 at 0 rows; putting the same rows in spec.datasets before compile yields 52 features. Native Altair inlines lookup rows in spec.datasets at compile time, which is why it works. Removing transform_lookup removes the population filter, matching the reporter. Separate inline-GeoJSON bug: Altair leaves FeatureCollection in datasets with format {property: features}; marshalling convert_anything_to_arrow_bytes() turns it into a 2-row type/features table and drops geometry. URL GeoJSON is untouched (data.url+format stay in spec). GeoPandas geometry columns are still stringified by determine_arrow_column_fix (issue #1002), not covered by this prototype. Suggested fix (prototyped, uncommitted): (1) merge Arrow named datasets into spec.datasets before embed and keep view.insert only for unnamed proto.data; (2) skip Arrow for GeoJSON/TopoJSON payloads and leave them in spec.datasets; (3) stop throwing when spec.datasets is already present. Not a product-API change. Complexity 3 because it is coordinated backend+frontend+tests, not a one-liner; GeoPandas remains a follow-up. requires_upstream_fix=false because Vega compiles correctly when datasets are on the spec.


</details>

### [#2975](https://github.com/streamlit/streamlit/issues/2975): Server shutdown fails to exit while processing infinite loop

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 2
- **Requires/preferred upstream fix:** False

Ctrl-C / SIGTERM still leaves the process alive when a connected session is stuck in a loop with no st.* yield points: Runtime reaches STOPPED, but the non-daemon ScriptRunner thread never observes request_stop(), so CPython's threading._shutdown() waits forever. The scoped process-exit fix is daemon=True on that thread (open draft PR #14928); cooperative UI Stop of tight loops is a separate, harder follow-up.

<details>
<summary>Root-cause notes</summary>


Issue still OPEN (confirmed P3 papercut, last auto-triage 2025-12-31). Reproduced on current develop on 2026-08-28: ScriptRunner.start() creates threading.Thread(target=_run_script_thread, name='ScriptRunner.scriptThread') with daemon default False. Stop/rerun is cooperative via _maybe_handle_execution_control_request, which runs on ForwardMsg enqueue (most st.* calls) and SafeSessionState yield. AppSession.shutdown / Runtime.stop only call request_stop(); they never join or kill the script thread, then set RuntimeState.STOPPED. Python then blocks in threading._shutdown() on the live non-daemon thread. Local confirm_hang.py: a loop that calls st.text each iteration stops after request_stop(); while True: pass does not (daemon=False, join timeout 2s still alive); a child process with that runner hung after SIGINT until SIGKILL. Existing unit test infinite_loop.py is interruptible because it calls st.empty/st.text. Related: #8181 closed as duplicate; #6494 same missing yield points inside user loops; #8182 enhancement for GUI cancellation of long SQL; stale PR #4033 (PyThreadState_SetAsyncExc + timed signal kill) never merged; draft PR #14928 (2026-06-26) implements daemon=True and is the right scoped fix for this issue title. Daemon threads are killed only at process exit, not on reruns; user threads spawned from the script thread inherit daemon=True, which is the main side effect to document. SetAsyncExc still cannot interrupt blocking C calls (sleep, SQL, Kafka poll) without a later force-kill. Workarounds: put any st.* (even st.empty) in the loop, or replace polling with @st.fragment(run_every=...). Do not prototype daemon=True here — it would collide with unrelated uncommitted work, and #14928 already has the patch.


</details>

### [#3082](https://github.com/streamlit/streamlit/issues/3082): Streamlit protobuf names may collide with those of other packages

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Most Streamlit .proto files still omit package, so Empty/Image/Alert register in the process-global descriptor pool as bare names and collide with other libraries (Supervisely). Six newer layout protos already use package streamlit and do not collide, proving the fix; applying it everywhere requires flattening protobufjs JS/TS exports so ~200 frontend imports keep working.

<details>
<summary>Root-cause notes</summary>


Issue #3082 (OPEN since 2021-04-06, last ping 2026-08-23) is still present on develop. google.protobuf uses one process-wide descriptor pool keyed by fully-qualified name. 83 of 90 files under proto/streamlit/proto/ have no package, so generated Python types have DESCRIPTOR.package='' and full_name='Empty' (same for Image, Alert, ForwardMsg, …). import streamlit loads DeltaGenerator -> EmptyMixin/ImageMixin, so those symbols are registered before user code. A second library that also defines unpackaged Empty/Image then raises TypeError (old wording: 'already defined in file streamlit/proto/Empty.proto'; current: 'duplicate symbol Empty'). Six 2025+ layout protos already declare package streamlit (WidthConfig, HeightConfig, GapSize, TextAlignmentConfig, ButtonLikeIconPosition, SelectWidgetFilterMode) and generate JS as export namespace streamlit; an unpackaged WidthConfig does not collide with streamlit.WidthConfig. openmetrics_data_model.proto stays package openmetrics. buf.yaml excepts PACKAGE_DEFINED because of this mix. Python import paths (streamlit.proto.Empty_pb2) follow the file path, not the proto package, so they would not change. Binary wire format is field numbers and stays compatible if backend and frontend regenerate together. The 2021 volunteer fix (add package streamlit everywhere) broke protobufjs codegen: pbjs static-module then exports only streamlit, not top-level Alert/Empty, and TS nested enums (Alert.Format) are namespaces that value-destructuring drops. ~200 files import from @streamlit/protobuf. Preferred fix: add package streamlit to the 83 unpackaged Streamlit files; post-process generate-proto.js to re-export streamlit.* at module root in proto.js and proto.d.ts (export import Alert = streamlit.Alert) so existing imports and streamlit.WidthConfig both keep working; make protobuf; add a descriptor-pool unit test. Coordinate with SiS consumers of the 'relatively stable' protos (Alert, Exception, SessionStatus, NewSession, AppPage, ParentMessage): FQ names change (Alert -> streamlit.Alert) but st.* API and field numbers do not. No linked fix PR; no develop fix. Supervisely does not need to change for Streamlit namespacing to stop the collision. Fix not prototyped (complexity 3). Repro: work-tmp/p3-bugs/3082/repro_collision.py.


</details>

### [#3533](https://github.com/streamlit/streamlit/issues/3533): Element values are not restored properly after `st.rerun`

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 2
- **Requires/preferred upstream fix:** False

st.rerun() is treated as a completed run so SessionState culls every widget not instantiated before the call; those widgets then re-register with defaults while the frontend still shows the old selection. Skipping stale-widget removal on SCRIPT_STOPPED_FOR_RERUN (while still resetting triggers) fixes it; flipping premature_stop would loop the Rerun button.

<details>
<summary>Root-cause notes</summary>


Issue #3533 (OPEN since 2021, labels type:bug + status:confirmed + priority:P3 + feature:st.rerun) still reproduces on current develop. Original snippet: radios after st.experimental_rerun()/st.rerun() return the default while the UI keeps the previous selection; a later widget click resyncs. Briefly closed after 0.84.1, reporter said it returned in 0.86.0, reopened 2021-10-19. Closed duplicates of the same backend cull: #11790, #11266 (fragment-scoped), #10114, #11204, #5537, #5859. PR #3956 (propagate widget state on experimental_rerun) was closed stale and never merged. PR #9389 is a related frontend stale-node issue, not this cull. Root cause: st.rerun() raises RerunException. exec_func_with_error_handling sets premature_stop=False so the stop counts as script completion and SessionState.on_script_finished both resets triggers and _remove_stale_widgets using widget_ids_this_run. Widgets after the st.rerun() line never register on the interrupted run, so they are deleted. The queued follow-up run then re-creates them at defaults. Frontend WidgetStateManager still holds the old values, which is the visual mismatch. premature_stop must stay False: True would skip _reset_triggers and the Rerun button would loop. The existing remove_stale_widgets flag is the split already used for callback-queued st.rerun() (has_script_started=False). In-body st.rerun() has has_script_started=True, so that gate does not help. Suggested change in ScriptRunner._on_script_finished and LocalScriptRunner._on_script_finished: remove_stale_widgets = has_script_started and event != SCRIPT_STOPPED_FOR_RERUN. The next complete run still culls widgets that truly disappeared. AppTest on 2026-08-28: Select1 (before the button) kept Spam; Select2/Select3 reset Bacon/Sausage to Egg; keyed toggle after the button reset True to False. Local prototype of the skip-cull change (reverted) made all four repro tests pass, including fragment-scoped st.rerun() and trigger-reset; 48 related rerun/callback/AppTest unit tests also passed. Not a product-API change. Complexity 2: localized two-file change using existing machinery, plus tests; do not flip premature_stop. requires_upstream_fix=false. Workarounds: declare widgets before st.rerun(); persist_state='session' on keyed widgets; drive state via on_click/session_state; clicking another widget resyncs from the frontend.


</details>

### [#4780](https://github.com/streamlit/streamlit/issues/4780): Doesn't display Altair text when text is positioned with `altair.value()`

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

st.altair_chart still drops Altair's dummy empty dataset and injects autosize:fit, so mark_text charts that position with alt.value() have no data row at Vega compile time and a 20px view that clips the text. Native Altair keeps datasets.empty:[{}] and pad autosize, which is why Jupyter shows FFS. A fix belongs in Streamlit marshalling plus autosize policy (ideally datasets-before-embed, shared with #2910), not upstream Vega-Lite.

<details>
<summary>Root-cause notes</summary>


Issue #4780 (OPEN since 2022-05-26, labels type:bug + status:confirmed + priority:P3 + feature:st.altair_chart; last ping 2025-03-26; no linked fix PRs; 1 thumbs-up) is still present on current develop with Altair 6.2.2. Original snippet: alt.Chart().mark_text(text='FFS', size=160).encode(x=altair.value(0), y=altair.value(0)). Ken/Lukas confirmed Streamlit is blank; Snehankekre showed Jupyter works and that Chart.to_json() (with datasets.empty:[{}]) works in the Vega editor, while Streamlit's generated spec does not. AppTest on 2026-08-28: proto.spec is {data:{name:'empty'}, encoding:{x:{value:0}, y:{value:0}}, mark:{type:'text', size:160, text:'FFS'}, autosize:{type:'fit', contains:'padding'}} with proto.datasets[0] an Arrow table of shape (1, 0). Altair to_dict still has datasets.empty:[{}] and no autosize. Two Streamlit steps each hide the mark. (1) _marshall_chart_data deletes spec.datasets and Arrow-serializes [{}] to a 0-column 1-row table; frontend useVegaElementPreprocessor throws if spec.datasets is present, so the dummy row is not on the spec at vega-embed compile time. Vega-Lite instantiates one text mark per data row; without a row, compiled data empty has values:null and SVG contains no FFS. useVegaEmbed view.insert after embed can restore a row from that Arrow table (Quiver still reports 1 row; getDataArray emits {(index):0} because range indexes are numeric), but layout is already computed and this is the same insert-after-embed class of bugs as #2910/#16614. (2) _prepare_vega_lite_spec always injects autosize:fit when the spec has no autosize. Value encodings create no x/y scales, so Vega-Lite uses discrete default height 20. vl-convert: dummy row + fit + width 700 yields SVG 700x20 with FFS at translate(0,48) font-size 160px, outside the viewBox (invisible). Dummy row + pad yields SVG 314x170 or 862x170 and the text is visible, matching Jupyter. Streamlit also enables Altair theme none, dropping config.view.continuousWidth/Height 300, which does not apply anyway without a continuous y scale. Frontend stretch width then sets spec.width to the container. Not a product-API change: honoring Altair's dummy dataset and not using fit without positional scales is existing chart behavior. Complexity 3: coordinated backend marshalling + autosize heuristic (and likely frontend datasets-before-embed so dummy JSON stays on the spec; frontend currently forbids spec.datasets), plus unit/e2e coverage for value-only text and layered annotations. Do not treat this as a one-liner in _prepare_vega_lite_spec alone — keeping dummy data off the spec still fails in the Vega editor and first layout. requires_upstream_fix=false: Vega-Lite/Altair render correctly given the native spec. Workaround: pass a one-row dataframe, set properties(height=..., autosize={'type':'pad'}). Related: #2910 (named datasets stripped before embed), #6099 (compound Altair data drop), #6269 (from_json datasets, fixed in #16288), #16614 (empty initial Vega run). Fix not prototyped.


</details>

### [#5044](https://github.com/streamlit/streamlit/issues/5044): empty() does not remove cleared elements?

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Calling placeholder.empty() then re-adding widgets with the same auto-generated identity (or the same explicit key) in the same script run still raises StreamlitDuplicateElementId / StreamlitDuplicateElementKey on current develop. empty() overwrites the frontend delta path but never unregisters those IDs from SharedRunState.widget_ids_this_run / widget_user_keys_this_run. This is not a duplicate of #12069 (frontend leftover children); it is the backend same-run ID bookkeeping bug, with open unmerged draft PRs #10186 and #15960.

<details>
<summary>Root-cause notes</summary>


Issue #5044 (OPEN since 2022-07-27, labels type:bug + status:confirmed + priority:P3 + feature:st.empty + feature:state + area:widgets) is still present. Original snippet: placeholder=st.empty(); with placeholder.container(): two number_inputs; on button click, placeholder.empty() then three number_inputs with the same labels. Expected: 2 widgets replaced by 3. Actual: StreamlitDuplicateElementId on the first re-added number_input. AppTest on 2026-08-28 against current develop reproduced it (work-tmp/p3-bugs/5044/repro_app.py). Explicit keys fail the same way (StreamlitDuplicateElementKey). Display-only st.write after empty() does not raise (that path was issue #2395). Rewriting placeholder.container() without calling empty() also DuplicateWidgetID — empty() is documented as the clear API but any same-run reuse of the locked slot has the same backend clash.

Root cause: widget identity is computed from type+params (and optional user key) in compute_and_register_element_id (lib/streamlit/elements/lib/utils.py); delta path is not part of the ID. Uniqueness is enforced for the whole script run via ctx.shared.widget_ids_this_run / widget_user_keys_this_run (ThreadSafeSet.check_and_add). st.empty() returns a DeltaGenerator with a LockedCursor so later writes overwrite the same path. placeholder.empty() only _enqueue('empty', EmptyProto) at that path. SessionState widget cull happens in on_script_finished after the run, so in-run empty() never drops the old IDs. There is no delta-path → widget-id map today, which is why empty() cannot know which IDs to release (raethlein 2025-01-14). ThreadSafeSet currently has no remove/difference_update.

Frontend vs this bug: AppRoot.addBlock inherits children when replacing a same-type block, and ClearStaleNodeVisitor only drops nodes whose scriptRunId differs — that is #12069 (ghost leftover children when a later same-run write has fewer children). Related but not a duplicate: #5044 is a backend exception before those leftover nodes matter. Comments on #5044 that mention time.sleep() after empty() are mostly about ForwardMsgQueue coalescing / same-run visual stale nodes (#12069 / blackary playground), not DuplicateWidgetID. #8198 (chat_input in empty) is another replacement-in-empty manifestation. #10126/.close() and #6063 are enhancements for explicit stale-tail control, not required to fix this.

Not fixed on develop. Draft PR #10186 (PoC, open) added a public empty.clear() plus a string-prefix map on ScriptRunContext — stale vs current SharedRunState, fragile path matching, and a new public API. Draft PR #15960 (2026-07-13, still draft after maintainers converted it) is the right scoped approach: record IDs/keys by delta path at registration, clear the placeholder subtree in empty(), add ThreadSafeSet.difference_update. It was not merge-ready (SharedRunState indent error, Graphite nits). Draft #16053 is a different frontend preserve-on-rerun change, not this bug.

Suggested fix (do not add a new public .clear() unless product wants it): (1) record element_id and user_key against the widget's delta-path tuple in SharedRunState during _register_element_id; (2) on EmptyMixin.empty() for a locked placeholder, drop IDs/keys (and form_ids if a form lived under the slot) whose path equals or is a descendant of the placeholder path — tuple prefix, not string startswith; (3) ThreadSafeSet.difference_update; (4) keep sibling duplicate checks; (5) tests for auto-id reuse, explicit-key reuse, sibling still errors, nested widgets, form-in-empty. Optional follow-up: same unregister on any locked-cursor overwrite, not only empty(). Workarounds: unique keys (including a suffix per generation); or split the redraw across runs. Complexity 3 because this is coordinated scriptrunner/state work with nested paths and thread-safe sets, not a one-liner, but it is localized and already sketched. requires_product_decisions=false: docs already say empty can remove/replace elements; implicit unregister matches that. requires_upstream_fix=false. Fix not prototyped (complexity 3).


</details>

### [#5099](https://github.com/streamlit/streamlit/issues/5099): Inconsistent behavior when value is outside of (min_value, max_value) for st.slider and st.number_value

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** True
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

st.slider still silently expands min/max so a constructor value outside the declared interval is included; st.number_input raises StreamlitValueAboveMaxError/BelowMinError. Session-state assignment is inverted (slider raises, number_input resets to default). Unifying them is a breaking API change that vdonato deferred to Streamlit 2.0; product must pick throw vs expand vs clamp.

<details>
<summary>Root-cause notes</summary>


Issue #5099 (OPEN since 2022-08-05, labels type:bug + status:confirmed + priority:P3 + feature:st.slider; GitHub title still says st.number_value) still reproduces on current develop. Original snippet: st.slider(min_value=1, max_value=10, value=12) plus the same args on st.number_input. AppTest on 2026-08-28: slider renders with value=12 and max expanded to 12; number_input then raises StreamlitValueAboveMaxError ('The value 12 is greater than the max_value 10'). Below-min slider (min=10, max=100, value=0) expands min to 0. No linked fix PR. vdonato confirmed the inconsistency in 2022 and classified unification as a breaking change for Streamlit 2.0. Related closed #9342 (session-state out of range) was a different path: PR #9964 made slider raise StreamlitValueAboveMaxError/BelowMinError when widget_state.value_changed (session_state assignment); number_input constructor still raises, but its post-register path now resets out-of-range session_state/dynamic bounds to default (test_session_state_value_out_of_range_resets_to_default), matching date_input. URL serde for both widgets also resets to default. Root cause is intentional slider bound expansion in _slider (slider.py ~1081-1094: min_value=min(value, min_value); max_value=max(value, max_value)), locked in by unit tests test_value_greater_than_min / test_value_smaller_than_max / test_max_min. Number input constructor raises at number_input.py ~713-717 with StreamlitValueBelowMinError/AboveMaxError. Public slider docstring calls min/max the permitted range and does not document expansion. The same expansion block is the reversed-bounds bug in open #16675 (max_value=max(min_value, max_value) after min_value was overwritten). Closed #16474 is a separate JS-safe-integer date issue. Today there are four policies: slider constructor expands, number_input constructor raises, slider session_state raises, number_input/date_input session_state and URL serde reset. A correct fix is feasible in Streamlit (no upstream), but product must choose throw vs expand vs clamp, and changing slider constructor behavior breaks apps/tests that rely on expansion. Preferred direction after 2.0 sign-off: stop expanding, raise the existing min/max errors for constructor value (including range-slider ends), treat min>max as an error (fixes #16675), update tests and docs. Session-state/URL alignment is a second decision. Not prototyped (complexity 3, unresolved API choice).


</details>

## Remaining issues

[#5620](https://github.com/streamlit/streamlit/issues/5620), [#5686](https://github.com/streamlit/streamlit/issues/5686), [#6099](https://github.com/streamlit/streamlit/issues/6099), [#6404](https://github.com/streamlit/streamlit/issues/6404), [#6494](https://github.com/streamlit/streamlit/issues/6494), [#6916](https://github.com/streamlit/streamlit/issues/6916), [#7087](https://github.com/streamlit/streamlit/issues/7087), [#7216](https://github.com/streamlit/streamlit/issues/7216), [#7397](https://github.com/streamlit/streamlit/issues/7397), [#7513](https://github.com/streamlit/streamlit/issues/7513), [#7862](https://github.com/streamlit/streamlit/issues/7862), [#7955](https://github.com/streamlit/streamlit/issues/7955), [#8008](https://github.com/streamlit/streamlit/issues/8008), [#8076](https://github.com/streamlit/streamlit/issues/8076), [#8196](https://github.com/streamlit/streamlit/issues/8196), [#8198](https://github.com/streamlit/streamlit/issues/8198), [#8531](https://github.com/streamlit/streamlit/issues/8531), [#8607](https://github.com/streamlit/streamlit/issues/8607), [#8765](https://github.com/streamlit/streamlit/issues/8765), [#8882](https://github.com/streamlit/streamlit/issues/8882), [#8934](https://github.com/streamlit/streamlit/issues/8934), [#8949](https://github.com/streamlit/streamlit/issues/8949), [#9082](https://github.com/streamlit/streamlit/issues/9082), [#9091](https://github.com/streamlit/streamlit/issues/9091), [#9380](https://github.com/streamlit/streamlit/issues/9380), [#9621](https://github.com/streamlit/streamlit/issues/9621), [#9872](https://github.com/streamlit/streamlit/issues/9872), [#9878](https://github.com/streamlit/streamlit/issues/9878), [#9904](https://github.com/streamlit/streamlit/issues/9904), [#9971](https://github.com/streamlit/streamlit/issues/9971), [#10093](https://github.com/streamlit/streamlit/issues/10093), [#10102](https://github.com/streamlit/streamlit/issues/10102), [#10115](https://github.com/streamlit/streamlit/issues/10115), [#10169](https://github.com/streamlit/streamlit/issues/10169), [#10308](https://github.com/streamlit/streamlit/issues/10308), [#10805](https://github.com/streamlit/streamlit/issues/10805), [#10880](https://github.com/streamlit/streamlit/issues/10880), [#11115](https://github.com/streamlit/streamlit/issues/11115), [#11178](https://github.com/streamlit/streamlit/issues/11178), [#11276](https://github.com/streamlit/streamlit/issues/11276), [#11344](https://github.com/streamlit/streamlit/issues/11344), [#11346](https://github.com/streamlit/streamlit/issues/11346), [#11360](https://github.com/streamlit/streamlit/issues/11360), [#11367](https://github.com/streamlit/streamlit/issues/11367), [#11419](https://github.com/streamlit/streamlit/issues/11419), [#11671](https://github.com/streamlit/streamlit/issues/11671), [#11974](https://github.com/streamlit/streamlit/issues/11974), [#12051](https://github.com/streamlit/streamlit/issues/12051), [#12065](https://github.com/streamlit/streamlit/issues/12065), [#12069](https://github.com/streamlit/streamlit/issues/12069), [#12260](https://github.com/streamlit/streamlit/issues/12260), [#12683](https://github.com/streamlit/streamlit/issues/12683), [#12865](https://github.com/streamlit/streamlit/issues/12865), [#13009](https://github.com/streamlit/streamlit/issues/13009), [#13963](https://github.com/streamlit/streamlit/issues/13963), [#14290](https://github.com/streamlit/streamlit/issues/14290), [#14782](https://github.com/streamlit/streamlit/issues/14782), [#14837](https://github.com/streamlit/streamlit/issues/14837), [#15001](https://github.com/streamlit/streamlit/issues/15001), [#15022](https://github.com/streamlit/streamlit/issues/15022), [#15378](https://github.com/streamlit/streamlit/issues/15378), [#15549](https://github.com/streamlit/streamlit/issues/15549), [#15568](https://github.com/streamlit/streamlit/issues/15568), [#16069](https://github.com/streamlit/streamlit/issues/16069), [#16388](https://github.com/streamlit/streamlit/issues/16388), [#16569](https://github.com/streamlit/streamlit/issues/16569), [#16608](https://github.com/streamlit/streamlit/issues/16608), [#16611](https://github.com/streamlit/streamlit/issues/16611), [#16631](https://github.com/streamlit/streamlit/issues/16631), [#16674](https://github.com/streamlit/streamlit/issues/16674), [#16675](https://github.com/streamlit/streamlit/issues/16675), [#16677](https://github.com/streamlit/streamlit/issues/16677)
