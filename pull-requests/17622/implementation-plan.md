> **Final decisions (added after implementation).** This plan was written before implementation and review. Where it differs from the merged code, the code wins:
>
> - **D3 changed:** agent-filled `st.cache_data` entries no longer store a second Arrow copy for tables, data editors, and Vega charts. Replay reads the bytes back from the cached payload (`data_offload.arrow_in_payload`); only `st.map`'s derived table is stored (`in_payload=False`).
> - **D4 adopted:** replayed agent data registers at the replaying position.
> - **D6 resolved without `external_url`:** pydeck charts stay `complete: true` (the spec says a chart given a specification is complete); `row_count` only when every layer's data is inline. Left open for reviewers.
> - **Q1 adopted:** the spec's worked example gained `"on_select": "ignore"`; a golden test pins it.
> - **Added after QA:** the Arrow copy's media file name is a full-content digest, so two same-size tables over 1 MiB (which media storage IDs by sampling) never share a URL; a table without columns previews one empty row per row; the Arrow MIME type is pinned to no URL extension (some platforms map it to `.arrows`); a failed preview keeps the schema and the URL.
> - **E2E:** the data-URL test is not marked `external_test`.

# PR 5 implementation plan: Data, charts, and maps

Branch `feature/agent-api-data`, stacked on PR 4 (`feature/agent-api-writes`,
[#17592](https://github.com/streamlit/streamlit/pull/17592)). HEAD currently equals the PR 4 tip
(`8ec788a7e1`). Reference implementation: `origin/feature/agent-api-prototype`
([#16930](https://github.com/streamlit/streamlit/pull/16930)); its data-side files are byte-identical
to the copies under `work-tmp/proto/` (verified with `diff`).

Rule for the whole PR: keep every PR 1-4 convention (`support="action_unsupported"`,
`on_select`/`on_change` reporting, `clearable`/`choices`, `described_column_config` and
`described_hide_index` in `column_config_utils`, raw `color`/`size` chart props, no `theme`) and
port only the **data side** from the prototype.

Scratch probes used to verify the claims below are in `work-tmp/pr5/` (run from the repo root with
`PYTHONPATH=lib uv run pytest work-tmp/pr5/<file> -s -p no:cacheprovider`).

---

## 1. Requirements

### 1.1 What the PR delivers

Complete data for tables, charts, and maps, without putting the dataset in the snapshot
(spec: "Data, charts, and media in v1", "What v1 does not support", "Limits and configuration";
stack plan: PR 5).

- `elements/lib/data_offload.py`: register an element's Arrow bytes in media storage while the
  script runs, only for agent sessions, bounded by `server.maxMessageSize`, re-registered on cache
  replay into an agent session and never into a browser session.
- `agent_spec`'s data side: `element(..., data_url=..., data_summary=...)` and the Vega helpers
  `vega_arrow_buffers(proto)` and `vega_loads_from_url(spec)`.
- Data elements pass them: `st.dataframe`, `st.table`, `st.data_editor` (Arrow copy), the Vega
  charts (single buffer, including the built-in charts' named dataset), and `st.map` (plotted columns
  only, no index, as `data_url` + `data_summary`).
- The snapshot serializer's `data` block, `server.agentPreviewRows` (hidden, default 100), and
  `data.url` rebased relative to the request.

**Observable:** an agent gets complete answers about filtered tables by fetching `data.url`.

### 1.2 The `data` block contract

A sibling of `props` on tabular, chart, and map nodes. Never inside `props`.

```jsonc
"data": {
  // Arrow schema of exactly the bytes behind `url`, by position (duplicate names kept).
  // Includes index columns the payload carries: a named index ("id") or an unnamed non-range
  // index ("__index_level_0__"), after the data columns. A RangeIndex is metadata, not a column.
  "columns": [{ "name": "quarter", "type": "large_string" }, { "name": "revenue", "type": "int64" }],
  "row_count": 4,          // omitted when unknown (lazy source of unknown size)
  "column_count": 2,
  "complete": true,        // row_count <= server.agentPreviewRows, i.e. preview.rows is everything
  "preview": { "rows": [["2026-Q1", 284000], ...] },  // first <= agentPreviewRows rows,
                                                       // values in `columns` order, JSON-encoded
  "url": "../../media/4f1c8ab27d9e5306",   // present whenever the copy was registered,
                                           // even when complete (as in the spec's example)
  "unavailable": "too_large_to_serve",     // only when complete is false and there is no url
  "spec": { ... },          // charts and pydeck only: the native specification
  "spec_omitted": ["layout.template"]       // Plotly only, when the theme template was dropped
}
```

**Invariant (review focus):** every `data` block has `complete: true`, or a `url`, or an
`unavailable` reason. A `url` and an `unavailable` never appear together.

| `unavailable`        | When                                                                                                   | Notes |
| -------------------- | ------------------------------------------------------------------------------------------------------ | ----- |
| `too_large_to_serve` | Described element, `complete: false`, and no `data_url` because the Arrow bytes exceed `server.maxMessageSize` | `data_offload` returns `None` above the bound |
| `multiple_datasets`  | Vega-Lite chart with more than one Arrow buffer (layered or concatenated Altair chart over several dataframes) | Set by `_element_data`; no copy registered |
| `external_url`       | Vega-Lite spec loads any data from a URL (top level, a layer, a `lookup`'s `from.data`), even beside a dataframe | Checked after `multiple_datasets`; the URL stays in `spec`; no copy registered |
| `lazy_loading`       | `st.dataframe` delivered lazily; the initial chunk is the preview                                       | Never a `url`: the chunk would pass for the whole table |
| `undescribed`        | No description (element replayed from a cache a browser filled), and `complete: false`                  | The node is typed by its proto field and listed in `undescribed_types` |

### 1.3 Per element

| Element | `data` |
| ------- | ------ |
| `st.dataframe`, `st.table`, `st.data_editor` (proto fields `dataframe`, `table`) | `summarize_arrow(payload.arrow_data.data)` + `url` |
| Lazy `st.dataframe` | summary of `lazy_data.initial_chunk`, `complete: false`, `unavailable: lazy_loading`, `row_count` from `lazy_data.row_count` when set, else omitted |
| Vega (`st.vega_lite_chart`, `st.altair_chart`, six built-in charts) | 0 buffers: `{"complete": true}`; 1 buffer: summary + `url`; >1: `multiple_datasets`; URL-loaded: `external_url`. Always `spec` (parsed `proto.spec`, minus `width`/`height` equal to 0, which the built-in charts write for "fill the container") |
| `st.plotly_chart`, `st.echarts_chart` | `{"spec": ..., "complete": true}`; Plotly's `layout.template` dropped (kept: its `annotations`, `shapes`, `images`) and named in `spec_omitted`; base64 typed arrays (`{"dtype","bdata","shape"}`) expanded into numbers, NaN to null |
| `st.pydeck_chart` | `{"spec": ..., "complete": true, "row_count": n}` (see decision D6) |
| `st.map` | `data_summary` from the description: the plotted columns' summary + `url`; the generated Deck.gl spec is never reported |

### 1.4 Other rules that bind this PR

- **Nothing the browser does not receive.** The bytes behind `data.url` are byte-identical to the
  payload the browser gets (`proto.arrow_data.data`, the Vega buffer). `st.map` serves only the
  plotted columns, with the index dropped, because the browser receives `to_dict("records")` of
  those columns.
- **Description arguments never raise and cost nothing in browser sessions.** Every new data
  argument is evaluated only behind `agent_spec.is_recording()`; `serve_arrow_over_http` is a
  second gate.
- **Nothing heavy on the event loop.** Registration runs on the script thread; summarizing runs in
  the snapshot worker thread (`interaction._build_in_worker`), which also runs the route's
  `encode` (`_encode_snapshot` → `rebase_media_urls`).
- **`data.url` lifetime:** at least while the element is rendered; collected after (media
  storage's reference counting). Fetch-now bearer handle; identical bytes share one URL across
  sessions (content-hash ID).
- **Limits:** preview rows `server.agentPreviewRows` (hidden, default 100); served bytes
  `server.maxMessageSize` per element (200 MB default); no cap on chart specs (follow-up #9).

---

## 2. Existing patterns on the PR 4 branch

| Area | Where | What to reuse |
| ---- | ----- | ------------- |
| Recording gate | `elements/lib/agent_spec.py::is_recording`, `register_agent_session`, `forget_agent_session` | All data work goes behind it |
| Description builder | `agent_spec.element(command, /, *, key, action, value_schema, support, clearable, choices, **props)` → `_json_description(...)`; reserved keys `_TYPE_KEY` … `_CHOICES_KEY` | Add `data_url`/`data_summary` the same way `clearable`/`choices` were added |
| Snapshot serializer | `runtime/agent/snapshot.py::_SnapshotBuilder._serialize_element` (no data step yet), `_fallback_description`, `build_snapshot`, `rebase_media_urls(document, *, paths, prefix)` (props `url`/`src`/`avatar` only) | Add `_data_block` step; extend `rebase_media_urls` |
| Tree | `runtime/agent/tree.py::merge_deltas`, `Node.description` (empty dict when undescribed) | `bool(node.description)` distinguishes `too_large_to_serve` from `undescribed` |
| Worker-thread build | `runtime/agent/interaction.py::_wait_and_build` → `_build_in_worker(ctx, encode, ...)` | No change: summarizing already happens off the loop |
| URL rebasing at the route | `web/server/starlette/starlette_agent_routes.py::_encode_snapshot` with `_MEDIA_PATHS = ("/media", "/app/static")`, `_APP_ROOT_FROM_ROUTE = "../.."` | No change: picks up `data.url` once `rebase_media_urls` walks it |
| Media storage | `runtime/media_file_manager.py::MediaFileManager.add(data, mimetype, coordinates)` (keys refs by `ctx.session_id` and coordinates), `clear_session_refs`, `remove_orphaned_files`; `runtime/memory_media_file_storage.py::_calculate_file_id` (content + mimetype hash), `get_url` → `/media/<id><ext>` | Arrow mimetype `application/vnd.apache.arrow.stream` has no extension (verified), so the URL is `/media/<id>` as in the spec example |
| Media lifecycle | `script_runner.py:625-640` clears session refs at the start of a full run (not a fragment run); `script_runner.py:1027` removes orphans at the end of a run whose body started; `app_session.py:515,1126` on shutdown | Gives "served while rendered, collected after", fragment-safe, released on session close/TTL (`AgentSessionRegistry.close` → `runtime.close_session`) |
| Media in cache replay | `elements/lib/image_utils.py` and `elements/media.py` call `caching.save_media_data(data, mimetype, coordinates)`; `runtime/caching/cached_message_replay.py::replay_cached_messages` re-adds every `MediaMsgData` unconditionally | Add an agent-only flag and gate it |
| Description in cache replay | `cached_message_replay.py::_agent_props_for_this_session` drops the description unless recording; `ElementMsgData.agent_props` | Same gate for the Arrow media |
| Size bound | `runtime/runtime_util.py::get_max_message_size_bytes()` (cached in a module global, so tests patch the function, not the option) | Bound in `data_offload` |
| Coordinates | `DeltaGenerator._get_delta_path_str()` (the next element's position; image/media pattern), `st.table` already computes `delta_path` | Same for Arrow |
| Hidden config options | `config.py:1260-1322` (`server.enableAgentApi`, `agentWaitTimeout`, `agentSessionTTL`, `agentMaxSessions`: `visibility="hidden"`, `type_=int`, no validation hook) | Add `server.agentPreviewRows` after `agentMaxSessions` |
| JSON encoding | `runtime/agent/json_encoding.py::to_json_value` | Already handles every `to_pylist()` cell type (verified, see 4.3); no change |
| Dataframe input matrix | `lib/tests/streamlit/data_test_cases.py::SHARED_TEST_CASES` | Description-arguments check for `st.dataframe`/`st.table` |
| Snapshot test harness | `lib/tests/streamlit/runtime/agent/snapshot_test_case.py::SnapshotCase` (records, `_build()`), helpers `_one`, `_one_keyed`, `_by_type`, `_walk` | Data unit tests |
| Real runtime harnesses | `interaction_integration_test.py::_running_app` / `_App` (real `Runtime`, `MemoryMediaFileStorage("/media")`); `starlette_agent_routes_test.py::_served_app` (real runtime + agent, media, and static routes, `TestClient`) | URL lifetime; route-relative URL fetch; golden test |
| E2E | `e2e_playwright/agent_api_interact.py` (+`_test.py`, `--server.enableAgentApi=true`, `_interact`, `_snapshot`, `_keyed`, `urljoin(_interact_url(...), url)` for media) | New `data` page and one test |

---

## 3. Prototype code to port, and what stays behind

Port (adapting names):

- `work-tmp/proto/elements/lib/data_offload.py` (whole file; add `agent_only=True` to the
  `save_media_data` call; import modules rather than functions).
- `work-tmp/proto/elements/lib/agent_spec.py`: `_DATA_URL_KEY`, `_DATA_SUMMARY_KEY`, the
  `data_url`/`data_summary` parameters of `element()` and their docstrings, `vega_arrow_buffers`,
  `vega_loads_from_url`.
- `work-tmp/proto/runtime/agent/snapshot.py`: `_preview_row_limit`, `_DATA_SUMMARY_KEY` handling and
  the `data_url`/`unavailable` resolution in `_serialize_element`, `_element_data`, `_figure_data`,
  `_TEMPLATE_CONTENT`, `_expand_typed_arrays`, `_decode_typed_array`, `_deck_gl_row_count`,
  `_parse_json`, `summarize_arrow`, `arrow_columns`, `arrow_rows`, and the `data.url` half of
  `_map_media_urls`.
- `work-tmp/proto/config.py`: `server.agentPreviewRows`.
- Element hunks: `arrow.py`, `table.py`, `data_editor.py` (`data_url=...` only), the data hunks of
  `vega.diff` (`data_offload` import, `buffers = agent_spec.vega_arrow_buffers(proto)`, the
  `data_url=` conditional), `map.py` (`_agent_description`, `_plotted_columns`, reshaped, see 5.10).

Leave behind:

- `agent_spec.proto_alt`, `agent_spec.described_column_config`, `_drop_unset` (PR 1 territory,
  already resolved differently).
- `read_only_in_v1`, `theme=` on Plotly/ECharts/Vega, removal of `on_select`.
- `vega_charts._builtin_chart_encoding` (drops literal `color`/`size`). It is a description
  (presentation) change, not data, and it contradicts PR 1's
  `agent_description_session_test.py::test_chart_reports_the_color_and_size_arguments`.
- Prototype `map.py`'s `_DEFAULT_COLOR` tuple, its `size`/`color` filtering, and its pre-`"primary"`
  colour code (develop moved on).
- `snapshot.media_file_ids`, `media_file_id`, `AgentSession.media_ids` (MCP only).
- `snapshot.merge_deltas`/`_Node`/`ElementState`/`_widget_value` (PRs 2-4 have their own).
- The prototype's `cache_data_api.py` diff (unrelated: develop added `max_size`).

---

## 4. Verified facts the plan relies on

### 4.1 Vega payloads (`work-tmp/pr5/vega_probe_test.py`)

| Call | buffers | where | spec `data` | spec width/height |
| ---- | ------- | ----- | ----------- | ----------------- |
| `st.line_chart(df, x=, y=)`, wide `st.line_chart(df)` | 1 | named dataset | `{"name": <hash>}` | `0`/`0` |
| `st.altair_chart(single)`, layered over the same df | 1 | named dataset | `{"name": ...}` | absent |
| `alt.layer(chart(df), chart(other))` | 2 | named datasets | none at top | absent |
| `alt.Chart("https://…csv")` | 0 | — | `{"url": ...}` | absent |
| `st.vega_lite_chart({"data": {"values": [...]}})`, `st.vega_lite_chart(df, spec)` | 1 | `proto.data` | removed | absent |

Built-in charts serve the long-form dataset the browser receives, with generated names, e.g.
`['index -- streamlit-generated', 'color -- streamlit-generated', 'value -- streamlit-generated']`
for `st.line_chart(df)` (9 rows from a 3x3 frame). Reported as is: the spec's encodings name those
columns, so renaming them would break the `spec`/`data` correspondence.

### 4.2 Plotly

Plotly 7.1 writes NumPy arrays as `{"dtype": "f8", "bdata": "..."}`; the template is 3,665 of 3,828
bytes of a one-trace figure.

### 4.3 Arrow cells and types (`work-tmp/pr5/arrow_probe*.py`, pandas 3.0.6, pyarrow 26)

- `to_pylist()` + `json_encoding.to_json_value`: tz timestamp → `"2026-01-01T10:30:00+01:00"`,
  naive → ISO without offset, duration → seconds (`3600.0`), `decimal128` → `"0.10"`, Decimal NaN →
  `null`, `binary` → `{"bytes": 3}`, list → list, struct → object, dictionary → its value, NaN/inf →
  `null`, int64 max → exact int, date/time → ISO. Arrow nulls → `null`. No `json_encoding` change.
- pandas 3 text → `large_string`; object dtype (pandas < 3, including the min-deps CI job's pandas
  1.5.3) → `string`. Matters for the golden test.
- Index columns: RangeIndex → none; named → `id` appended after data columns; unnamed non-range →
  `__index_level_0__`; MultiIndex → one column per level.
- Duplicate column names cannot come from pandas (pyarrow raises in `from_pandas`), only from a
  `pa.Table` (`pa.Table.from_arrays(..., names=["a", "a"])`), which `st.dataframe` serializes as is;
  `arrow_rows` keeps both because it zips by position.

### 4.4 The spec's worked example on the current branch

Through `_served_app` (`work-tmp/pr5/golden_route_probe_test.py`), with `st.navigation` and a pandas
frame: `page`, `pages`, title, caption, selectbox, button, metric, expander, and `actions` already
match the spec verbatim. Differences:

1. The dataframe also reports `"on_select": "ignore"` (PR 1 reports it on every selection-capable
   element). See open question Q1.
2. The button's element ID has 32 hex digits, not 16 (format is opaque; normalize).
3. `session_id`, `observed_at`, and the media file ID are volatile (normalize).
4. No `data` block yet: PR 5.

### 4.5 Oversized messages

`runtime_util.serialize_forward_msg` replaces a browser message over `server.maxMessageSize` with a
`MessageSizeError` exception element. `AgentSessionClient` buffers raw messages and never applies
it. See Q6.

---

## 5. Files to create or modify

### 5.1 `lib/streamlit/config.py`

After `server.agentMaxSessions` (line ~1322):

```python
_create_option(
    "server.agentPreviewRows",
    description="""
        Maximum number of rows the agent API includes in a table's
        `data.preview`.

        A table with more rows is reported as incomplete, with a URL that
        serves all of its data.
    """,
    visibility="hidden",
    default_val=100,
    type_=int,
)
```

No validation hook, as for PR 3's options; `_preview_row_limit()` clamps negatives to 0.

### 5.2 `lib/streamlit/elements/lib/agent_spec.py`

- Constants: `_DATA_URL_KEY: Final = "data_url"`, `_DATA_SUMMARY_KEY: Final = "data_summary"`.
- `_json_description(..., data_url: str | None = None, data_summary: dict[str, Any] | None = None)`:
  set `description[_DATA_URL_KEY]` / `[_DATA_SUMMARY_KEY]` when not `None` (top-level keys beside
  `value_schema`, never under `props`).
- `element(command, /, *, key=None, action=None, value_schema=None, support=None, clearable=False,
  choices=None, data_url: str | None = None, data_summary: dict[str, Any] | None = None, **props)`,
  forwarding both. Docstring entries from the prototype, reworded: `data_url` "where the element's
  complete data can be fetched, from `data_offload.serve_arrow_over_http`; reported as `data.url`";
  `data_summary` "the element's `data`, for a command whose payload does not carry its table
  (`st.map`); built with `snapshot.summarize_arrow`". `block()` gets neither.
- New public helpers (prototype verbatim, after `Content`):
  - `vega_arrow_buffers(proto: Any) -> list[bytes]`: `[proto.data.data]` if set, plus every
    `dataset.data.data`.
  - `vega_loads_from_url(spec: Any) -> bool`: accepts parsed spec or JSON text; true for any dict
    whose `data` is a dict with `url`, at any depth; malformed JSON → `False`.
- Module docstring: replace the "Two things deliberately stay out ... `data` ... budget decisions"
  bullet with: the schema, counts, and preview are derived by the serializer from the payload; a
  data command adds only `data_url`, where its complete data is served, and, when its payload does
  not carry the table, `data_summary`.

### 5.3 New `lib/streamlit/elements/lib/data_offload.py`

Port the prototype (109 lines). Changes:

```python
from streamlit import runtime
from streamlit.elements.lib import agent_spec
from streamlit.runtime import caching, runtime_util

ARROW_MIMETYPE: Final = "application/vnd.apache.arrow.stream"

def serve_arrow_over_http(arrow_bytes: bytes | None, *, coordinates: str) -> str | None:
    if not arrow_bytes or not agent_spec.is_recording():
        return None
    if len(arrow_bytes) > runtime_util.get_max_message_size_bytes():
        _LOGGER.debug(...)   # debug: repeats every run; the snapshot says it via `unavailable`
        return None
    if not runtime.exists():
        return None
    url = runtime.get_instance().media_file_mgr.add(arrow_bytes, ARROW_MIMETYPE, coordinates)
    caching.save_media_data(arrow_bytes, ARROW_MIMETYPE, coordinates, agent_only=True)
    return url
```

Check that the top-level `from streamlit.runtime import caching, runtime_util` does not create an
import cycle with `elements` (`image_utils.py` already imports `caching` at top level; fall back
to function-local imports as in the prototype if it does). Keep the docstring's lifecycle
paragraph and the #16378 note; trim the "no size threshold" paragraph to one sentence.

### 5.4 `lib/streamlit/runtime/caching/cached_message_replay.py` and `caching/__init__.py`

- `MediaMsgData`: add `agent_only: bool = False` with a comment ("Table data behind an agent
  description's `data_url`. Only an agent session fetches it, so a browser session replaying the
  entry does not register it."). A default keeps unpickling entries persisted by older versions
  working (the class attribute supplies `False`).
- `CachedMessageReplayContext.save_media_data(self, media_data, mimetype, media_id, *,
  agent_only: bool = False)`; `caching.save_media_data(..., *, agent_only=False)` forwards to both
  contexts.
- `replay_cached_messages`: look up `dg` before the media loop, then:

  ```python
  for data in msg.media_data:
      coordinates = data.media_id
      if data.agent_only:
          if not agent_spec.is_recording():
              continue
          # Where this replay puts the element, which may differ from where the
          # run that filled the cache put it.
          coordinates = dg._get_delta_path_str()
      runtime.get_instance().media_file_mgr.add(data.media, data.mimetype, coordinates)
  ```

  (The replay-position part is decision D4; drop it to keep image parity if reviewers prefer.)
- `ElementMsgData` docstring: "media_data is filled in iff this is a media element (image,
  audio, video), or an agent session's table or chart data".

### 5.5 `lib/streamlit/runtime/agent/snapshot.py`

- Imports: `json`, `from streamlit import config`, `from streamlit.elements.lib import agent_spec`,
  `from streamlit.logger import get_logger`; `_LOGGER`.
- Module docstring: replace "``data`` ... is not attached yet" with one paragraph on the `data`
  block: derived from the payload (or the command's `data_summary`), bounded by
  `server.agentPreviewRows`, with `url` from the description and `unavailable` otherwise.
- `UnavailableReason: TypeAlias = Literal["too_large_to_serve", "multiple_datasets",
  "external_url", "lazy_loading", "undescribed"]` (documents the closed set; PR 6's OpenAPI reads
  it).
- `_TEMPLATE_CONTENT: Final = ("annotations", "shapes", "images")`.
- `_preview_row_limit() -> int`: `max(0, int(config.get_option("server.agentPreviewRows")))`.
- In `_SnapshotBuilder._serialize_element`, after the value block and before `form_id`:

  ```python
  data = _data_block(proto_field, payload, description, described=bool(node.description))
  if data:
      result["data"] = data
  ```

- New module functions:

  ```python
  def _data_block(proto_field: str, payload: Any, description: dict[str, Any], *, described: bool) -> dict[str, Any] | None:
      """The `data` an element carries, resolved so `complete` always has an answer."""
      if "data_summary" in description:        # st.map: its payload is a generated spec
          summary = description["data_summary"]
          data = dict(summary) if isinstance(summary, dict) else {}
      else:
          data = _element_data(proto_field, payload) or {}
      if not data:
          return None
      if (url := description.get("data_url")) and "unavailable" not in data:
          data["url"] = url                    # also when complete, as in the spec's example
      elif data.get("complete") is not True:
          data["complete"] = False
          data.setdefault("unavailable", "too_large_to_serve" if described else "undescribed")
      return data
  ```

  `elif ... is not True` (prototype: `is False`) also covers a block without `complete`, so the
  invariant holds by construction.
- `_element_data(proto_field, payload)`: the prototype's branches for `dataframe` (eager and lazy),
  `table`, `vega_lite_chart`, `plotly_chart`/`echarts_chart`, `deck_gl_json_chart`. One change for
  lazy: when `lazy_data` has no `row_count`, `data.pop("row_count")` (spec: "`row_count` ... when
  known"; the prototype left the chunk's count, which reads as the table's).
- `_figure_data`, `_expand_typed_arrays`, `_decode_typed_array` (NumPy imported inside),
  `_parse_json` (NaN/Infinity → null): prototype verbatim.
- `_deck_gl_row_count(spec)`: per decision D6, return `None` unless every layer's `data` is a list.
- `summarize_arrow(arrow_bytes: bytes) -> dict[str, Any] | None`: public (used by `map.py`);
  returns `None` for empty or unreadable bytes and logs at debug. `_arrow_columns(table)` and
  `_arrow_rows(table, limit)` private (the prototype's `offset` and public names served MCP).
- `rebase_media_urls`: in `walk`, before props:

  ```python
  data = node.get("data")
  if isinstance(data, dict) and "url" in data:
      data["url"] = rebase(data["url"])
  ```

  Update the docstring ("Only `data.url` and the `url`, `src`, and `avatar` props ...").

### 5.6 `lib/streamlit/elements/arrow.py`

Import `data_offload`. Inside `dataframe_agent_props()` (already behind `is_recording()`), add:

```python
# Empty for a lazy table, whose first chunk served alone would pass for the whole table.
data_url=data_offload.serve_arrow_over_http(
    proto.arrow_data.data, coordinates=self.dg._get_delta_path_str()
),
```

Update the closure docstring ("Column config is walked and the Arrow copy registered only while
recording."). No browser-path change.

### 5.7 `lib/streamlit/elements/table.py`

Import `data_offload`; inside the existing `agent_spec.element("table", ...) if
agent_spec.is_recording() else None`, add `data_url=data_offload.serve_arrow_over_http(
proto.arrow_data.data, coordinates=delta_path)` (reuse the `delta_path` computed at line ~402).
Update the comment above it.

### 5.8 `lib/streamlit/elements/widgets/data_editor.py`

Same, inside the gated `agent_spec.element("data_editor", ...)`:
`data_url=data_offload.serve_arrow_over_http(proto.arrow_data.data,
coordinates=self.dg._get_delta_path_str())`. `support="action_unsupported"` unchanged.

### 5.9 `lib/streamlit/elements/vega_charts.py`

Import `data_offload`. In `_chart_agent_props`, after the `is_recording()` check:

```python
buffers = agent_spec.vega_arrow_buffers(proto)
...
return agent_spec.element(
    command,
    key=proto.id or key,
    support="action_unsupported" if selection_mode else None,
    # Not registered for several datasets or URL-loaded data: the snapshot
    # then serves none of it, so the copy would only hold memory.
    data_url=data_offload.serve_arrow_over_http(
        buffers[0], coordinates=self.dg._get_delta_path_str()
    )
    if len(buffers) == 1 and not agent_spec.vega_loads_from_url(proto.spec)
    else None,
    alt=proto.alt or None,
    **own_arguments,
)
```

Update the method docstring ("Built here because the element ID, normalized selection modes, and
Arrow buffers exist only once the chart proto is filled."). Nothing else (no
`_builtin_chart_encoding`, no `theme`).

### 5.10 `lib/streamlit/elements/map.py`

Refactor so the Arrow copy is built from the same frame `to_deckgl_json` plots, rather than the
prototype's second `convert_anything_to_pandas_df(data)`, which re-converts (and would get nothing
from a one-shot iterable `to_deckgl_json` already consumed):

- `to_deckgl_json(...) -> tuple[str, DataFrame | None]`: returns the JSON and the plotted frame
  (`None` for the default map: `data is None` or empty). Inside, replace
  `df = df[used_columns].copy()` with `plotted = df[used_columns]` and `df = plotted.copy()` before
  `_convert_color_arg_or_column` mutates `df`. Same number of copies as today; `plotted` keeps the
  author's values (`"#ff0000"`, not the converted RGBA tuple). Only `map.py` calls it.
- `map()`: `deck_gl_json, plotted = to_deckgl_json(...)`, then
  `agent_props=_map_agent_props(self.dg, plotted, latitude=latitude, longitude=longitude,
  size=size, color=color, zoom=zoom, alt=map_proto.alt or None)`. The props are PR 1's, unchanged.
  Update the comment.
- New:

  ```python
  def _map_agent_props(dg: DeltaGenerator, plotted: DataFrame | None, **props: Any) -> str | None:
      """Describe a map for the agent API, with its plotted columns as its data.

      st.map and st.pydeck_chart share a proto, and a map's points are only in the Deck.gl
      spec generated from the author's columns, which is not a data contract. So the plotted
      columns are summarized and served the way a dataframe's are. Only those columns, and
      without the index: the browser receives `to_dict("records")` of them, which never
      includes it, and an index can hold values such as customer IDs.
      """
      if not agent_spec.is_recording():
          return None
      from streamlit.runtime.agent import snapshot
      frame = plotted if plotted is not None else pd.DataFrame()   # empty map: an empty table
      arrow_bytes = None
      try:
          arrow_bytes = dataframe_util.convert_pandas_df_to_arrow_bytes(frame.reset_index(drop=True))
      except Exception:
          _LOGGER.debug("Could not describe map data as Arrow.", exc_info=True)
      return agent_spec.element(
          "map",
          data_url=data_offload.serve_arrow_over_http(arrow_bytes, coordinates=dg._get_delta_path_str())
          if plotted is not None else None,
          data_summary=snapshot.summarize_arrow(arrow_bytes) if arrow_bytes else None,
          **props,
      )
  ```

  `_LOGGER` added; `pd` imported lazily or via `dataframe_util`. On a conversion failure
  `data_summary` is `None`, so the snapshot falls back to the payload's Deck.gl spec, as in the
  prototype (decision D7).

### 5.11 No change expected

- `runtime/agent/interaction.py`: snapshot already built and encoded in a worker; the prototype's
  data-related code there (`media_ids`) is MCP-only.
- `web/server/starlette/starlette_agent_routes.py`: `_encode_snapshot` already calls
  `rebase_media_urls`.
- `elements/plotly_chart.py`, `echarts_chart.py`, `deck_gl_json_chart.py`: the snapshot derives
  their data from the payload.
- `runtime/agent/json_encoding.py`, `tree.py`, `widget_values.py`, `widget_patch.py`, `errors.py`.
- `lib/streamlit/.agents/skills/`: the API stays hidden until PR 6.

### 5.12 Docstrings and internal docs

- `runtime/agent/__init__.py`: "``snapshot`` turns a run's messages into the document an agent
  reads, including each table's and chart's ``data``." (one clause).
- `lib/streamlit/AGENTS.md`, "Agent API element descriptions": one bullet:
  "**Data:** a table or chart passes `data_url=data_offload.serve_arrow_over_http(arrow_bytes,
  coordinates=self.dg._get_delta_path_str())` from inside its `is_recording()`-guarded builder,
  so an agent can fetch the complete Arrow data the browser receives. The snapshot derives the
  schema and preview from the payload. A command whose payload does not carry its table, such as
  `st.map`, also passes `data_summary=snapshot.summarize_arrow(...)`." Then run
  `uv run python scripts/generate_agent_rules.py` (regenerates `.cursor/rules/python_lib.mdc` and
  `.github/instructions/python_lib.instructions.md`).
- `.claude/skills/understanding-streamlit-architecture/references/communication.md`, "Agent command
  descriptions": one sentence that a data command also sets `data_url`, the media-storage URL of an
  Arrow copy that `elements/lib/data_offload.py` registers for agent sessions, and that cache
  replay registers it again only for agent sessions.
- `.claude/skills/understanding-streamlit-architecture/references/backend.md`, AppSession agent
  paragraph: one sentence that an agent session's table and chart copies live in media storage and
  are released with its other media at the next full run and on shutdown.
- `specs/2026-08-28-agent-app-interface/product-spec.md`: the worked example's dataframe `props`
  gains `"on_select": "ignore"` and "with only `column_config` above the line" becomes "with only
  its parameters above the line" (Q1). If D6's `external_url` for pydeck is adopted, add it to the
  "Chart data that is not one table" row and the charts bullets.
- `specs/2026-08-28-agent-app-interface/potential-follow-ups.md` does not exist on this branch;
  nothing to update.

---

## 6. Implementation steps

1. **Config.** Add `server.agentPreviewRows`; update `config_test.py` (`test_config_option_keys`
   list, sorted between `server.agentMaxSessions` and `server.agentSessionTTL`;
   `test_agent_api_options_are_hidden_with_their_defaults` gets `"server.agentPreviewRows": 100`).
2. **`agent_spec` data side.** `data_url`/`data_summary`, `vega_arrow_buffers`,
   `vega_loads_from_url`, docstring; `agent_spec_test.py` cases; add `"data_url"` and
   `"data_summary"` to `_RESERVED_KEYWORDS` in `agent_spec_coverage_test.py`.
3. **`data_offload` and the cache gate.** New module; `MediaMsgData.agent_only`,
   `save_media_data(..., agent_only=)`, gated replay; `data_offload_test.py`.
4. **Snapshot data block.** `_preview_row_limit`, `_data_block`, `_element_data` and helpers,
   `summarize_arrow`, `rebase_media_urls`; new `snapshot_data_test.py`; flip
   `snapshot_test.py:239` (`assert "data" not in _one(document, "dataframe")`) to assert the block
   (`complete is True`, `url` set); extend the two `rebase_media_urls` tests.
5. **Element wiring.** `arrow.py`, `table.py`, `data_editor.py`, `vega_charts.py`, `map.py`;
   run `agent_spec_coverage_test.py`, `agent_description_session_test.py`, and the element suites
   (`arrow_dataframe_test.py`, `table_test.py`, `data_editor_test.py`, `vega_charts_test.py`,
   `map_test.py`, `plotly_chart_test.py`, `echarts_chart_test.py`) to prove the browser path is
   unchanged.
6. **Description-arguments and cache-replay tests** in `agent_description_session_test.py`.
7. **Integration and route tests:** URL lifetime, fragment rerun, session close; route-relative
   `data.url`; the golden worked-example test; the spec edit for Q1.
8. **E2E:** `data` page in `agent_api_interact.py` and its test;
   `make run-e2e-test e2e_playwright/agent_api_interact_test.py`.
9. **Docs:** module docstrings, `lib/streamlit/AGENTS.md` + regeneration, the two architecture
   references.
10. `make check`; `make python-types` (new `TypeAlias`, `tuple` return of `to_deckgl_json`).

---

## 7. Key decisions and trade-offs

**D1. Register a copy for every described data element, complete or not.** Matches the spec's
example (`complete: true` with a `url`) and the prototype, and gives every table one uniform
contract. Cost: small tables are copied too. Alternative: register only when `row_count >
agentPreviewRows`; it saves memory for small tables but needs the row count at description time
and diverges from the spec example.

**D2. Cache replay gate: a flag on `MediaMsgData`.** Options considered:
- (a) `agent_only: bool = False` on `MediaMsgData`, set by `data_offload`, checked on replay with
  `agent_spec.is_recording()`. Explicit, about 10 lines, pickle-compatible. **Recommended.**
- (b) Skip media whose mimetype is the Arrow mimetype when not recording. Implicit; breaks the day
  the browser fetches Arrow over HTTP (#16378).
- (c) Store agent media in a separate `ElementMsgData.agent_media_data` replayed only when
  `_agent_props_for_this_session` keeps the description. Couples a description to its file
  exactly, but needs a second context buffer; more code for the same behavior.

**D3. Store the Arrow bytes in the cache entry rather than recompute them on replay.** The
prototype stores them (as images do). Recomputing from `ElementMsgData.message` would avoid a
second copy for dataframe/table/editor/single-buffer Vega, but replay would have to know each
proto's buffer, and `st.map`'s plotted table is not in its proto at all. Cost: an agent-filled
`st.cache_data` entry holds one extra copy of each table it emits. It is pickled into the entry,
so `max_size`, `max_entries`, and `ttl` bound it. Browser-filled entries carry nothing extra.

**D4. Register replayed agent data at the replaying position.** The existing replay re-adds media
under the coordinates of the run that filled the cache. If the cached call moved, another media
element at those stale coordinates overwrites the reference, and the table's file is collected at
the end of the run while its URL is still in the snapshot. Images already have this behavior.
Using `dg._get_delta_path_str()` for agent-only entries costs two lines and keeps "served while
rendered". **Recommended.** Image replay is left unchanged.

**D5. `st.map` builds its copy from the frame `to_deckgl_json` plots** (5.10), not by
re-converting `data`. It costs no extra copy, keeps the author's values, and handles one-shot
iterables. The browser path does the same work as today.

**D6. `st.pydeck_chart` data.** The prototype reports `spec`, `complete: true`, and `row_count` =
sum of `len(layer.data)` over list-valued layers. Two flaws: a layer whose `data` is a URL string
or a GeoJSON object is silently not counted, and a URL-loaded layer is reported `complete` although
the browser fetches data this API does not hold. Recommended:
- report `row_count` only when every layer's `data` is an inline list;
- report `complete: false, unavailable: "external_url"` when any layer's `data` is a string (URL),
  mirroring the Vega rule. This extends the spec, which names only Vega-Lite for `external_url`;
  it needs a one-line spec addition and product sign-off. If declined, keep the prototype's
  `complete: true` and only the `row_count` fix.

**D7. `st.map` conversion failure falls back to the Deck.gl spec** (prototype behavior). It is
rare: `convert_pandas_df_to_arrow_bytes` already stringifies Arrow-incompatible columns. The spec
does carry the plotted records. An empty map (`None` or an empty frame) reports an empty table
(`columns: []`, `row_count: 0`, `complete: true`) and registers nothing, never the generated spec.

**D8. `summarize_arrow` lives in `snapshot.py`,** imported lazily by `map.py` behind the gate, as
in the prototype. `_arrow_columns` and `_arrow_rows` become private.

**D9. Excluded non-data changes:** `_builtin_chart_encoding` and `theme` (see 3).

**Memory cost (review focus).** Per agent session, at most one extra copy per rendered data element
in media storage, beside the message buffer PR 3 already keeps. Bounds: `server.maxMessageSize`
per element, `server.agentMaxSessions` sessions, the 15-minute idle TTL, and collection at the end
of the next full run once the element stops rendering. Identical bytes share one stored file across
sessions (content-hash ID), so many agents on one dashboard hold one copy. Agent-filled cache
entries hold one more copy each (D3). Browser sessions pay nothing: no registration, no replay
registration, and one truth test per element.

**Hot paths.** The dataframe/Arrow path and `_enqueue` are unchanged for browser sessions; every
new call sits behind `is_recording()`. The cache replay loop adds one boolean check per media item.
No performance-test change is needed. The PR description should state that the browser path does
no new work.

---

## 8. Test strategy

### 8.1 New `lib/tests/streamlit/runtime/agent/snapshot_data_test.py` (`SnapshotCase`)

| Test | Asserts |
| ---- | ------- |
| `test_a_long_table_reports_a_bounded_preview_and_a_url` | 150-row `st.dataframe`: `row_count` 150, `column_count`, `complete: false`, 100 preview rows in `columns` order, `url` `/media/<id>` with no extension, no `unavailable`; the stored file's bytes equal `proto.arrow_data.data` byte for byte and its mimetype is the Arrow one (nothing beyond what the browser receives) |
| `test_a_short_table_is_complete_and_keeps_its_url` | 4 rows: `complete: true`, all rows, `url` present (spec example) |
| `test_summarize_arrow_keeps_duplicate_column_names` | `pa.Table.from_arrays(..., names=["a","a"])`: two columns, rows keep both values by position |
| `test_summarize_arrow_reports_non_finite_numbers_as_null` | NaN, inf, -inf, Decimal NaN, and Arrow nulls → `null`; finite values unchanged |
| `test_summarize_arrow_reports_the_index_columns_the_payload_carries` (parametrized) | RangeIndex → no extra column; named index → `id`; unnamed non-range → `__index_level_0__` even with `hide_index=True`; MultiIndex → one per level |
| `test_preview_cells_follow_the_encoding_table` | tz/naive timestamps, duration, decimal, binary, list, struct, dictionary, date, time (4.3) |
| `test_summarize_arrow_returns_none_for_unreadable_bytes` | `b""` and garbage → `None`, no raise |
| `test_preview_rows_follow_server_agent_preview_rows` | `patch_config_options({"server.agentPreviewRows": 2})` → 2 rows; `0` → no rows and a 1-row table incomplete with `url`; `-5` behaves as `0` |
| `test_a_table_over_the_size_limit_is_too_large_to_serve` | patch `runtime_util.get_max_message_size_bytes` small: incomplete table → no `url`, `unavailable: too_large_to_serve`, no Arrow file in storage; a complete table over the limit → `complete: true`, no `url`, no `unavailable` |
| `test_a_lazy_dataframe_reports_its_first_chunk` | `st.dataframe(big, lazy=True)`: `complete: false`, `lazy_loading`, `row_count` = source rows, preview ≤ limit, no `url`, no Arrow file; a hand-built `lazy_data` message without `row_count` → no `row_count` key |
| `test_table_and_data_editor_carry_their_data` | `st.table`, `st.data_editor`: block + `url`; editor keeps `support: action_unsupported` |
| `test_vega_charts_report_one_table_or_say_why_not` (parametrized; ports `verify_vega_datasets`) | built-in `line_chart` (named dataset → summary + `url`; `spec` has no `width`/`height` 0), wide `line_chart` (long-form generated column names), Altair single, layered over one df (one buffer), layered over two dfs → `multiple_datasets`, URL data → `external_url` with the URL kept in `spec`, URL layer beside a df → `external_url` and no Arrow registered, inline `values` → summary, no data → `complete: true`; selections keep `support` and the data |
| `test_plotly_drops_its_theme_and_expands_typed_arrays` | NumPy figure: `bdata` arrays become lists, NaN → `null`, `spec_omitted == ["layout.template"]`, `complete: true`, no `url`; a template carrying a "DRAFT" annotation keeps `layout.template.layout.annotations` and `spec_omitted` names the other template parts |
| `test_echarts_reports_its_option_as_complete` | `spec` equals the option, `complete: true` |
| `test_pydeck_reports_its_spec` | inline layer lists → `row_count` sum; a URL layer → per D6 |
| `test_a_map_reports_its_plotted_columns_without_the_index` | frame indexed by customer IDs with an unplotted `email` column: `data.columns` is the sorted plotted columns only, no `__index_level_0__`, no `spec`; neither `email` nor an index value appears in the document or in the stored Arrow file; color column values are the author's |
| `test_an_empty_map_reports_an_empty_table` | `st.map()` and `st.map(empty_df)`: `row_count: 0`, `complete: true`, no `url`, no Arrow file |
| `test_an_undescribed_table_says_so` | dataframe message without `agent_props`, 150 rows: type `dataframe` in `undescribed_types`, `unavailable: undescribed`, no `url`; 3 rows → `complete: true` |
| `test_every_data_block_resolves` | one page with every data element and variant above, plus a too-large variant: each `data` has `complete is True` or `url` or `unavailable` in `UnavailableReason`, never `url` with `unavailable` |

In `snapshot_test.py`: flip line 239; add a `data.url` node to
`test_rebase_media_urls_rewrites_media_props_throughout_the_tree` and an external `data.url`
(`https://…/media/x`) to `test_rebase_media_urls_leaves_other_values_untouched`.

### 8.2 New `lib/tests/streamlit/elements/lib/data_offload_test.py` (`DeltaGeneratorTestCase`)

| Test | Asserts |
| ---- | ------- |
| `test_a_browser_session_registers_nothing` | not recording → `None`, storage empty |
| `test_an_agent_session_registers_the_arrow_bytes` | URL `/media/<id>`, stored content and mimetype |
| `test_the_message_size_limit_bounds_what_is_served` | at the limit → registered; one byte over → `None`, nothing stored |
| `test_no_bytes_or_no_runtime_returns_none` | `b""`, `None`; `Runtime._instance = None` |
| `test_inside_a_cached_function_the_bytes_are_saved_as_agent_only` | `MediaMsgData(..., agent_only=True)` recorded |

### 8.3 `lib/tests/streamlit/elements/lib/agent_spec_test.py`

| Test | Asserts |
| ---- | ------- |
| `test_data_url_and_summary_sit_beside_props` | top-level `data_url`/`data_summary`, absent from `props`; `None` omitted |
| `test_vega_arrow_buffers_lists_inline_and_named_datasets` | inline + two datasets → 3; empty proto → `[]` |
| `test_vega_loads_from_url_at_any_depth` (parametrized) | top level, layer, `lookup.from.data.url`, JSON text → `True`; named data, malformed JSON → `False` |

### 8.4 `lib/tests/streamlit/elements/lib/agent_description_session_test.py`

| Test | Asserts |
| ---- | ------- |
| `test_browser_session_registers_no_table_data` | every producer in `_PRODUCERS` in a browser session with `serve_arrow_over_http` patched `wraps=`: never called; no stored file has the Arrow mimetype |
| `test_dataframe_and_table_data_accept_every_input` (parametrized over `SHARED_TEST_CASES`) | recording on: `st.dataframe(x)` and `st.table(x)` do not raise; the snapshot's `row_count` equals the proto's Arrow row count; the invariant holds |
| `test_map_data_accepts_the_inputs_map_accepts` (parametrized) | dict, `pa.Table`, a color column of RGBA tuples, a column named `primary`, numeric column names, `None`, an empty frame: no raise in either session, a valid block when recording |
| `test_cache_replay_registers_table_data_only_for_agent_sessions` | agent fills a cached `st.dataframe`; refs cleared and orphans removed; replay in the agent session registers the file again and it survives `remove_orphaned_files`; replay after `forget_agent_session` registers no Arrow file and attaches no description |
| `test_a_browser_filled_cache_replays_as_undescribed` | browser fills, agent replays: no Arrow file, and the snapshot's 150-row table is `undescribed` without `url` |
| `test_replayed_table_data_follows_the_replaying_position` (if D4) | the cached call moves below a new image; after the run and orphan collection, the replayed `data.url` still resolves |

Coverage test: only `_RESERVED_KEYWORDS`; `_RESERVED_FIELDS` signatures are unchanged.

### 8.5 `lib/tests/streamlit/runtime/agent/interaction_integration_test.py`

Keep the `MemoryMediaFileStorage` instance on `_App` (new field `media_storage`) so tests can look
files up.

| Test | Asserts |
| ---- | ------- |
| `test_a_tables_url_is_served_while_rendered_and_collected_after` | script: `rows = st.number_input("Rows", value=150, key="rows")`, `st.dataframe(pd.DataFrame({"n": range(rows)}))`. The create call's `data.url` file exists; writing `rows=120` gives a different URL whose file exists while the first is gone; closing the session removes the second |
| `test_a_fragment_rerun_keeps_the_rest_of_the_pages_data` | a table outside and one inside a fragment; a write inside the fragment keeps the outside URL and its file, replaces the inside one and collects the old file |
| `test_sessions_with_identical_tables_share_one_file` | two sessions report the same URL; closing one keeps the file for the other |

### 8.6 `lib/tests/streamlit/web/server/starlette/starlette_agent_routes_test.py`

| Test | Asserts |
| ---- | ------- |
| `test_a_tables_data_url_resolves_against_the_request` | under `base_url="base"`: `data.url` starts with `../../media/`; `urljoin(response.url, url)` → 200, `Content-Type: application/vnd.apache.arrow.stream`; `pa.ipc.open_stream(body).read_all().num_rows == data["row_count"]` and its names equal `data.columns` |
| `test_the_specs_worked_example_end_to_end` (golden) | the script from `work-tmp/pr5/golden_route_probe_test.py`; `POST {}`; normalize `session_id` → `s_7f3a`, `observed_at` → `2026-09-06T10:00:00Z`, every `$$ID-[0-9a-f]+-None` → `$$ID-8f2c9a1d4b6e7f30-None`, `data.url` (asserted to match `^\.\./\.\./media/[0-9a-f]+$`) → `../../media/4f1c8ab27d9e5306`, and `quarter`'s type `string` → `large_string` (pandas < 3 in the min-deps job); then `document == _SPEC_EXAMPLE`, the spec's JSON embedded verbatim with Q1's `on_select` line and a comment naming the spec section |

Embedding the example avoids parsing Markdown in a unit test; the comment ties it to the spec. The
alternative, extracting the first JSON block after "Omit absent content", keeps the two in sync
automatically but breaks on any spec reflow.

### 8.7 Config tests

`config_test.py`: the option-keys list and the hidden-defaults test (step 1).

### 8.8 E2E (`e2e_playwright/agent_api_interact.py` + `_test.py`)

- App: add a page `st.Page(data, title="Data", url_path="data")` with
  `rows = st.number_input("Rows", min_value=1, max_value=500, value=250, key="rows")`, a frame of
  `rows` orders (`order`, `amount`), `st.dataframe(frame, key="orders")`, and
  `st.line_chart(frame, x="order", y="amount")`. Existing page assertions are subset checks
  (`{"report", "slow"} <= ...`), so they keep passing.
- `test_a_tables_url_serves_every_row_the_snapshot_counts` (mark `@pytest.mark.external_test`: it
  only uses `app_base_url` and relative URLs, which is the proxy risk):
  - create on `page: "data"`; `orders.data`: `row_count == 250`, `complete is False`, 100 preview
    rows, `url` starting with `../../media/`, no `unavailable`;
  - GET `urljoin(_interact_url(app_base_url), url)` → 200 with the Arrow content type; parse with
    `pyarrow.ipc.open_stream` → `num_rows == row_count`, names equal `data.columns`; the line
    chart's URL likewise;
  - negative: `widget_state: {"rows": 40}` → `complete is True`, 40 preview rows, no `unavailable`.
- Run: `make run-e2e-test e2e_playwright/agent_api_interact_test.py`.

---

## 9. Spec divergences and open questions

- **Q1. The worked example omits `on_select`.** PR 1 reports `on_select` on every selection-capable
  element (the documented default is still reported for charts and dataframes). Recommended:
  add `"on_select": "ignore"` to the example and reword "only `column_config` above the line";
  the golden test pins the edited example. Alternative: drop `on_select` when it is `"ignore"`, a
  PR 1 description change across five commands.
- **Q2. Lazy `row_count` when unknown:** omitted (spec: "when known"); the prototype reported the
  chunk's count. Recommended as above.
- **Q3. A lazy table whose first chunk is the whole table** still reports `lazy_loading` (spec
  wording). Reporting `complete: true` when the known `row_count` fits the preview is a possible
  refinement; it is not in this plan.
- **Q4. pydeck `external_url` and `row_count`** (D6): needs product sign-off for the spec addition.
- **Q5. Replay position for agent data** (D4): recommended, but differs from image replay.
- **Q6. Oversized messages (4.5).** A table above `server.maxMessageSize` reaches the browser as a
  `MessageSizeError` element, while the agent sees its preview with `too_large_to_serve`. This
  follows the spec's limit table, but the agent sees content the browser does not show. Mirroring
  `serialize_forward_msg` in `AgentSessionClient` (by `msg.ByteSize()`) would close it. That is
  PR 3 territory, so propose it as a follow-up and mention it in the PR description.
- **Q7. Stale page after a compile error.** The run clears the session's refs and skips orphan
  collection, but any other session's run end collects them, so the old page's `data.url` can 404
  while it is still reported. This is existing media behavior for images too; note it, no change.
- **Q8. `st.data_editor` data is the frame the app passed**, not edits set through session state:
  that is the proto's payload, and an agent cannot edit. Note it, no change.
- **Q9. Built-in charts' generated column names** (4.1) are reported as the browser receives them.
- **Q10. Golden test types:** `string` vs `large_string` across pandas versions. Normalized in the
  test; the alternative is a `pa.table` input with explicit `large_string`, which makes the app
  less realistic.

## 10. Risks

- `map.py`'s `to_deckgl_json` signature change, owned by the map element owners; verify
  `map_test.py` and the `st_map` E2E snapshots are unaffected.
- An import cycle from `data_offload` importing `streamlit.runtime.caching` at module level (5.3).
- The golden test is brittle by design: any PR 1-4 description change to the example's commands
  fails it. That is its purpose, but the failure message should point at the spec section.
- E2E `external_test`: the hosted deployment of `agent_api_interact.py` needs redeploying with the
  new page before the external run.
- The min-deps CI job (pandas 1.5.3, pyarrow 10): `pa.RecordBatchStreamReader(bytes)` and
  `ChunkedArray.to_pylist()` exist there; the `SHARED_TEST_CASES` matrix will exercise it.
