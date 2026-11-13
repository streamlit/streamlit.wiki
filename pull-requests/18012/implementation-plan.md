# Plan: typed AppTest node for `st.echarts_chart`

User report (no GitHub issue): "AppTest has no typed ECharts node. To inspect a chart I
had to use `at.get("echarts_chart")[0].proto.spec` and parse the JSON myself."

## Repro

`work-tmp/bug-apptest-echarts/repro.py` (output: `repro-before.txt`). Three charts:
display-only with `theme=None, renderer="svg", alt=...`; keyed `on_select="rerun"`;
dataframe in `dataset.source`.

- All three are `UnknownElement`.
- `.spec` is the raw JSON `str` (via `Element.__getattr__` → proto), so you have to call `json.loads` yourself.
- `.value` is `None` for display-only charts. For the keyed selection chart it is the
  selection dict from session state.
- `theme` is `''`/`'streamlit'`, and `renderer` is the enum int (`1` = SVG).
- A `dataset.source` frame shows only as `{"name": "<hash>"}` in the spec, and the rows
  live in `proto.datasets[i].data.data` (Arrow bytes).
- `at.echarts_chart` and `at.main.echarts_chart` raise `AttributeError`.

Side finding (`seed_check.py`): seeding `at.session_state["pick"] = {...}` before
`run()` reaches the script as a plain `dict`, not `EChartsState`. Bracket access works,
but `event.selection` raises `AttributeError`. Seeded values skip the widget
deserializer. This is general session-state behavior, not specific to the new node.
Out of scope (see Open questions).

## Root cause

`parse_tree_from_messages` (`lib/streamlit/testing/v1/element_tree.py` ~L4311) has no
`ty == "echarts_chart"` branch, so the element falls through to `UnknownElement`. No
typed class exists, and neither `Block` nor `AppTest` has an `echarts_chart` accessor.
`lib/streamlit/AGENTS.md` ("Public API changes") asks for a typed node plus query
properties on `AppTest` and `Block` for commands that can be represented as an element.

## Element vs Widget decision

**Element (inspect-only).** `st.echarts_chart` registers a widget only when `on_select`
is not `"ignore"`. Its selection payload (`selection.selected` per series with data
indices, plus brush `areas` geometry) is computed by the frontend from ECharts events.
Simulating it would require:
- a `Widget` subclass that is a widget for only some instances (display-only charts have no id),
- a `_widget_state` that serializes into `string_value`,
- test authors who hand-build frontend-shaped payloads.

That is more than this report asks for. It also matches the documented AppTest stance:
chart and dataframe selections are browser-only (`testing.md` L410), and `Dataframe`
with `on_select` is an `Element` too. `set_value()` and `click()` keep raising
`AppTestError` through the inherited `Element` behavior.

## API proposal

New class `EChartsChart(Element)` in `element_tree.py`, placed alphabetically near
`Dataframe`/`Exception`. The name mirrors the proto (`EChartsChart`) and the mixin
(`EChartsMixin`). The proto stays imported as `EChartsChartProto` under `TYPE_CHECKING`.

```python
@dataclass(repr=False)
class EChartsChart(Element):
    """A representation of ``st.echarts_chart``. ``.value`` is the parsed spec."""

    proto: EChartsChartProto = field(repr=False)
    selection_activated: bool  # proto passthrough, shown in repr
    form_id: str  # proto passthrough

    def __init__(self, proto, root):
        self.proto = proto
        self.root = root
        self.type = "echarts_chart"
        self.key = user_key_from_element_id(proto.id) if proto.id else None

    @property
    def spec(self) -> dict[str, Any]: ...  # json.loads(self.proto.spec)
    @property
    def value(self) -> dict[str, Any]: ...  # return self.spec
    @property
    def datasets(self) -> dict[str, PandasDataframe]: ...  # name -> DataFrame
    @property
    def theme(self) -> Literal["streamlit"] | None: ...  # proto.theme or None
    @property
    def renderer(self) -> Literal["canvas", "svg"]: ...  # from the enum
    @property
    def alt(self) -> str | None: ...  # proto.alt if HasField("alt") else None
    @property
    def selection(self) -> EChartsState | None: ...  # see below
```

Details:

- **`.spec` parsing:** the property parses lazily, on each access, with plain
  `json.loads(self.proto.spec)`.
  - Lazy, because `parse_tree_from_messages` builds every node on every run and most
    tests never read the spec. Parsing in `__init__` would cost every run.
  - Not cached, so each read returns a fresh dict and a test that mutates it cannot
    corrupt later reads. The cost is negligible next to a script run.
  - Plain `json.loads` is enough because `_serialize_option` writes the spec with
    `allow_nan=False`. Do not reuse `agent_data.parse_spec`: it maps NaN to `None` and
    swallows malformed JSON, which suits agent responses but would hide bugs in tests.
  - The spec is the wire option. Dataframe sources stay `{"name": <hash>}` placeholders,
    and the docstring says so and points to `.datasets`.
- **`.value`** is `.spec`, the element's contents, following the `Dataframe` precedent:
  `.value` is the table even when `on_select` is set.
  - Behavior change: today `UnknownElement.value` returns the selection state for
    selection charts (documented in `testing.md` L414). `.selection` replaces that.
- **`.datasets`:** `{d.name: dataframe_util.convert_arrow_bytes_to_pandas_df(d.data.data) for d in proto.datasets}`.
  - It is small, and without it the recommended large-data path (`dataset.source`) cannot be asserted on.
  - Users can link a placeholder to its frame: `chart.datasets[chart.spec["dataset"]["source"]["name"]]`.
  - We do not inline frames back into the spec, because that means walking
    `baseOption`/`options`/`media` variants. Too much for this fix.
- **`.selection`:** `None` unless `proto.selection_activated`. Otherwise it returns
  `self.root.session_state[self.proto.id]`. That is the `EChartsState` the script got,
  and it works for unkeyed selection charts, which users cannot reach through
  `at.session_state[key]`. It replaces the `.value` behavior this change removes.
  It costs about 6 lines, so it is worth keeping. Import `EChartsState` under
  `TYPE_CHECKING` only.
- **`.theme` / `.renderer`:** return the public parameter values (`"streamlit"`/`None`,
  `"canvas"`/`"svg"`) instead of proto encodings. `renderer` maps
  `EChartsChartProto.Renderer.SVG` → `"svg"` and anything else → `"canvas"`. That
  needs a runtime import of `EChartsChart_pb2`, the same way `DataframeProto` is
  imported. Or compare to the int via `EChartsChartProto.Renderer.Value("SVG")`.
  Prefer the runtime import.
- **`.alt`:** `None` when unset, using `HasField` on the `optional` field.
- **Not exposed:** width and height. They live on `Element.width_config`/`height_config`, which
  `UnknownElement` already drops and other typed nodes do not expose. `.proto` remains
  the escape hatch.

Accessors:

- `Block.echarts_chart -> ElementList[EChartsChart]`: `return ElementList(self.get("echarts_chart"))  # type: ignore`, placed alphabetically (after `divider`/`download_button`).
- `AppTest.echarts_chart -> ElementList[EChartsChart]`: returns `self._tree.echarts_chart`.
  Its docstring follows `json`/`metric`, mentions `.spec`/`.value`, keyed lookup
  (`at.echarts_chart(key="sales")`), `.datasets`, and `.selection`.
- `at.get("echarts_chart")` keeps working unchanged (node type equals the command name).

Dispatch: add `elif ty == "echarts_chart": new_node = EChartsChart(elt.echarts_chart, root=root)`
in `parse_tree_from_messages`.

## Files to change

1. `lib/streamlit/testing/v1/element_tree.py`: `EChartsChart` class, runtime proto import,
   `TYPE_CHECKING` import of `EChartsState`, the `Block.echarts_chart` property, and the
   dispatch branch.
2. `lib/streamlit/testing/v1/app_test.py`: import `EChartsChart` and add the `AppTest.echarts_chart` property with docstring.
3. `lib/tests/streamlit/testing/element_tree_test.py`: new tests (below).
4. `lib/streamlit/.agents/skills/developing-with-streamlit/references/testing.md` (425 lines; the 500-line cap leaves room):
   - L414: drop `"echarts_chart"` from the untyped-chart list, and say the "`.value` reads widget state first" rule does not apply to it.
   - Add one short line or example under "Asserting on results":
     `at.echarts_chart[0].spec` (parsed option dict, `.value` too), `.datasets` for
     `dataset.source` frames, `.selection` for `on_select` charts.

No proto, frontend, or `st.*` signature changes.

## Test strategy

Unit tests only, in `element_tree_test.py`, following `test_json` / `test_metric`
(`AppTest.from_function(script).run()` then `at.<accessor>[0]`):

1. `test_echarts_chart`: a display-only chart with `theme=None, renderer="svg", alt="..."`.
   Assert `isinstance(at.echarts_chart[0], EChartsChart)`, that `.spec` equals the input
   option dict and `.value == .spec`, `theme is None`, `renderer == "svg"`, `alt`,
   `key is None`, `selection is None`, `selection_activated is False`, and that `repr()`
   works. Also check defaults on a second chart: `theme == "streamlit"`,
   `renderer == "canvas"`, `alt is None`.
2. A keyed selection chart: `at.echarts_chart(key="pick")` resolves, and `.selection` equals
   `{"selection": {"selected": [], "areas": []}}`. Anti-regression: `.value` is the
   spec dict, not the selection. `set_value()` raises `AppTestError`, a one-line check.
3. A dataframe in `dataset.source`: `spec["dataset"]["source"]` is a `{"name": ...}`
   placeholder, and `datasets[name]` is a DataFrame equal to the input
   (`pd.testing.assert_frame_equal`, or check columns and values).
4. Block scoping: a chart inside `st.container` / sidebar shows up in `at.sidebar.echarts_chart`
   and not in `at.main.echarts_chart`. Optional; one assert is enough.

Note: the first AppTest run that imports pandas inside the script timed out at the
default 3s locally. Existing tests use pandas in scripts without trouble (warm imports),
but pass `default_timeout` if a new test flakes.

`proto_variant_parse_test.py` needs no change. It only asserts that the oneof parses, and
its docstring says untyped nodes are `UnknownElement`, which still holds for the others.
Re-run it, plus `app_test_test.py`, to confirm.

- **E2E:** not needed. AppTest has no UI and runs in-process. There are no frontend changes.
- **Typing test (`lib/tests/streamlit/typing/`):** not relevant. Those cover `st.*` command
  signatures, `st.echarts_chart` is unchanged, and no typing test covers AppTest accessors.
  The return annotations are still checked by `make python-types`.
- **QA:** not warranted. The change is a pure Python test-utility addition fully covered by unit tests.
- Run: `uv run pytest lib/tests/streamlit/testing/ -q`, then `make check`.

## Scope notes (other charts)

`plotly_chart`, `vega_lite_chart` (Altair and built-in charts), `deck_gl_json_chart`
(`st.map`/`st.pydeck_chart`), and `graphviz_chart` are all still `UnknownElement`, and
there are no chart accessors on `AppTest` or `Block`. This change does not touch them.
Typed nodes for them would follow the same pattern and could come in later PRs.

## Open questions

1. **`.spec` type change:** today `node.spec` on the `UnknownElement` returns the raw JSON
   string through `__getattr__`. Anyone who wrote `json.loads(at.get("echarts_chart")[0].spec)`
   will break. The user's workaround, `.proto.spec`, keeps working. We accept this, since
   the user explicitly asked for a parsed `.spec`. Should the raw string also stay
   reachable under another name? Recommendation: no, `.proto.spec` is enough.
2. **`.value` semantics:** spec (recommended, `Dataframe` precedent) versus keeping
   selection-first for selection charts (mixed return type). Recommend spec plus `.selection`.
3. **Include `.datasets` and `.selection`?** Both are small. They are recommended, but
   they are the first things to cut if a reviewer wants the minimal "`.spec` only" node.
4. **Follow-up, not this PR:** seeding a selection widget through `at.session_state`
   reaches the script as a plain `dict`, not `EChartsState`. This also likely affects
   `st.dataframe`/`st.plotly_chart` selections. Meanwhile the generic interaction error
   still tells users to "Set its value through at.session_state". Worth a separate AppTest
   fidelity fix.
