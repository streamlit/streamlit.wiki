# Lazy Loading for `st.dataframe` — Implementation Plan

**Repo:** `/Users/lukasmasuch/conductor/workspaces/streamlit/cuzco`
**Specs:** `uploads/product-spec-0.md`, `uploads/tech-spec-1.md` (tech spec is inspiration, not gospel)
**Scope:** Feature Phase 1 + Phase 2 (known-size sources, server-side sorting, tri-state `lazy`, in-memory + native adapters)

---

## 1. Feature Summary

### Phase 1
- Add `lazy: bool | None = None` (keyword-only) to `st.dataframe`.
- Non-rerun chunk transport via existing `BackendOperationRequest`/`BackendOperationResponse` (not media-file manager).
- Internal `DataframeSourceProtocol` + session-scoped source manager with rerun/fragment/session cleanup.
- `DataframeChunkHandler` registered on `BackendOperationDispatcher`.
- Adapters: in-memory pandas/Polars; pandas fallback for `lazy=True` on convertible eager inputs; auto-lazy for in-memory pandas/Polars > 150k rows when `lazy=None`.
- Server-side sorting via source `sortable` capability.
- Proto: `LazyDataframe`, `SortState`, chunk request/response payloads.
- Frontend: `LazyDataframeCache`, `useLazyDataLoader`, `useLazyColumnSort`; integrate into `DataFrame.tsx`; extend `BackendOperationClient`; gate capabilities for lazy mode; Glide `LoadingCell` for missing rows.
- Disable for lazy: search, select-all, CSV export, selection, editing, Styler.

### Phase 2
- Polars `LazyFrame` adapter: `.sort().slice(offset, limit).collect()`.
- Snowpark `DataFrame`/`Table`: `offset` mode (`ORDER BY` + `LIMIT`/`OFFSET`); native count; protocol hooks for future `materialized` mode.

### Non-goals (Phase 1–2)
- `st.data_editor` lazy loading, streaming/unknown-size sources, server-side search/filter, public custom source API, new required dependencies, DuckDB adapter (Phase 3+).

---

## 2. Prerequisite Infrastructure Status (verified by research)

### 2.1 Backend operation infrastructure — EXISTS (extend for dataframe chunks)
- `BackendOperationHandler` protocol + `BackendOperationDispatcher` in `lib/streamlit/runtime/backend_operation_handler.py`. Handler key = `request.WhichOneof("payload")` (e.g. `"deferred_file"`). `DeferredFileHandler` uses `asyncio.to_thread()`.
- `AppSession.handle_backmsg()` routes `BackendOperationRequest` → `asyncio.create_task(_handle_backend_operation_request)` (`app_session.py`), validates `session_id`, enqueues `ForwardMsg.backend_operation_response`.
- Dispatcher registers `"deferred_file"` in `_create_backend_operation_dispatcher()`.
- MISSING: `DataframeChunkHandler`, `"dataframe_chunk"` registration, `DataframeSourceManager`.

### 2.2 Proto — PARTIAL (deferred_file only; field #4 free in both oneofs)
- `BackMsg.BackendOperationRequest.payload`: `deferred_file = 3` used → next free `dataframe_chunk = 4`.
- `ForwardMsg.BackendOperationResponse.payload`: `deferred_file = 3` used → next free `dataframe_chunk = 4`.
- `Dataframe.proto`: fields 1–13 used (`button_click_widgets = 13`) → next free `lazy_data = 14`. `LazyDataframe`/`SortState` MISSING.

### 2.3 Frontend backend operation client — EXISTS (extend)
- `frontend/lib/src/BackendOperationClient.ts`: generic `request()` (UUID request_id, timeout, pending map), `requestDeferredFile()` to mirror, `onResponse()`, `extractResponsePayload()` (only `deferredFile` — add `dataframeChunk`), `payloadField` type union must add `"dataframeChunk"`.
- `App.tsx` routes `backendOperationResponse` → `backendOperationClient.onResponse()`; constructs client; sends via `BackMsg.backendOperationRequest`.
- `frontend/lib/src/components/core/BackendOperationContext.tsx` provides the client; `DownloadButton.tsx` is a usage example.

### 2.4 Media file manager lifecycle (reference pattern) — EXISTS
- `add_deferred()`/`execute_deferred()`/`clear_session_refs()`/`remove_orphaned_files()` in `media_file_manager.py`.
- `script_runner.py`: clears session refs at script start when `not rerun_data.fragment_id_queue`; prunes after script finish; `app_session.shutdown()` clears + prunes.
- MISSING: parallel `DataframeSourceManager` with fragment-aware clear/prune.

### 2.5 DataFrame element backend — EXISTS (major extension)
- `lib/streamlit/elements/arrow.py` `dataframe()` (no `lazy` param). Always serializes full/capped Arrow into `proto.arrow_data`. Styler via `marshall_styler`. Selection via `on_select != "ignore"`.
- `lib/streamlit/dataframe_util.py`: `is_unevaluated_data_object()`, `_MAX_UNEVALUATED_DF_ROWS = 10000`, `convert_anything_to_arrow_bytes()`, `convert_anything_to_pandas_df()`, polars/lazyframe detection helpers. No row-count helper for unevaluated objects.
- Large-table threshold lives in frontend only: `LARGE_TABLE_ROWS_THRESHOLD = 150000` in `useDataFrameCapabilities.ts`.

### 2.6 Frontend DataFrame + preparatory refactors
- Component-owned Quiver: DONE (`DataFrame.tsx` builds `new Quiver(element.arrowData)`).
- `useDataFrameCapabilities`: PARTIAL — returns `canSort/canSearch/canExportCsv/canEdit/...` but no `isLazy`/`lazySortable`/`dataMode`. Today `canSearch` stays true for >150k.
- Sorting split: MISSING (`useColumnSort.ts` client-side only). Need `useLazyColumnSort.ts`.
- Cell-provider layering: MISSING (`useDataLoader.ts` monolithic synchronous `getCellContent`).
- Row-count abstraction: MISSING (`originalNumRows` from `data.dimensions.numDataRows`).
- Toolbar/search gates: PARTIAL — toolbar gated on capabilities, but Ctrl/Cmd+F `onKeyDown` NOT gated on `canSearch`; select-all disabled when `isLargeTable` → extend to `isLazy`.
- `Quiver.ts`: immutable, `getCell(rowIndex, columnIndex)`, `dimensions.numDataRows` — reuse per-chunk Quivers keyed by chunk index.

### 2.7 Lazy feature code — ALL MISSING (no prototype files present in tree).

---

## 3. Proto Changes

`Dataframe.proto` (add):
```protobuf
message Dataframe { /* ...1-13... */ optional LazyDataframe lazy_data = 14; }

message LazyDataframe {
  string source_id = 1;
  optional uint64 row_count = 2;
  uint64 initial_offset = 3;
  uint32 page_size = 4;
  string generation = 5;
  AccessMode access_mode = 6;
  ArrowData initial_chunk = 7;
  bytes serialized_schema = 8;
  bool sortable = 9;
  enum AccessMode { ACCESS_MODE_UNSPECIFIED = 0; RANDOM_ACCESS = 1; SEQUENTIAL = 2; }
}

message SortState {
  string column = 1;
  SortDirection direction = 2;
  enum SortDirection { SORT_DIRECTION_UNSPECIFIED = 0; ASCENDING = 1; DESCENDING = 2; }
}
```

`BackMsg.proto`:
```protobuf
message BackendOperationRequest {
  oneof payload { DeferredFileRequestPayload deferred_file = 3; DataframeChunkRequestPayload dataframe_chunk = 4; }
}
message DataframeChunkRequestPayload {
  string source_id = 1; uint64 offset = 2; uint32 limit = 3; string generation = 4; optional SortState sort = 5;
}
```

`ForwardMsg.proto`:
```protobuf
message BackendOperationResponse {
  oneof payload { DeferredFileResponsePayload deferred_file = 3; DataframeChunkResponsePayload dataframe_chunk = 4; }
}
message DataframeChunkResponsePayload {
  string source_id = 1; uint64 offset = 2; string generation = 3; bool end_of_stream = 4; ArrowData arrow_data = 5;
}
```
Run `make protobuf` after edits.

---

## 4. Backend Files

- New package `lib/streamlit/dataframe/`:
  - `__init__.py`
  - `source.py`: `DataframeSourceProtocol`, `SortState` dataclass + proto converters, `PandasDataframeSource`, `PolarsDataframeSource`, adapter factory `create_lazy_source(data)`.
  - Phase 2 adapters: `PolarsLazyFrameSource`, `SnowparkDataframeSource` (offset mode).
- `lib/streamlit/runtime/dataframe_source_manager.py`: `register_source`, `load_chunk`, `clear_session_refs`, `prune_orphaned_sources`, `clear_all_for_session`; keyed by (session_id, coordinates, generation); concurrency cap.
- `lib/streamlit/runtime/dataframe_chunk_handler.py`: `DataframeChunkHandler(BackendOperationHandler)`; validate generation/source/limit cap (`MAX_CHUNK_ROWS`); `asyncio.to_thread(load_chunk)`.
- Modify `app_session.py`: register `"dataframe_chunk"` handler; clear sources on shutdown; expose source manager.
- Modify `script_runner.py`: clear source refs at script start (full rerun), prune after finish, fragment-aware.
- Modify `runtime.py`: own a `DataframeSourceManager` (or per-AppSession — decision below).
- Modify `arrow.py`: `lazy` param + `_resolve_lazy_mode(...)` + `_build_lazy_dataframe_proto(...)`.

Constants: `AUTO_LAZY_ROW_THRESHOLD = 150_000`, `FORCED_LAZY_MIN_ROWS = 1_000`, `DEFAULT_PAGE_SIZE = 500`, `MAX_CHUNK_ROWS = 10_000`.

---

## 5. Frontend Files

New: `LazyDataframeCache.ts`, `hooks/useLazyDataLoader.ts`, `hooks/useLazyColumnSort.ts`.
Modify: `BackendOperationClient.ts` (`requestDataframeChunk`), `useDataFrameCapabilities.ts` (`isLazy`/`lazySortable`), `DataFrame.tsx` (dual hooks, row count from `lazy_data.row_count`, build schema Quiver from `initial_chunk`, gate Ctrl+F, LoadingCell, error UI after hooks), optionally split `useDataLoader.ts`.

Rules of Hooks: always call both `useColumnSort` and `useLazyColumnSort`, select by `isLazy`.

---

## 6. Lazy Mode Resolution (pseudocode)
See tech spec §"Lazy Mode Resolution". Order: validate → `lazy=False` eager → incompatible (styler / on_select) → native adapter (Phase 2) → `lazy=True` pandas fallback for eager inputs → `lazy=None` auto-lazy >150k in-memory → unevaluated w/o adapter raises (lazy=True) / capped preview (lazy=None/False). Small-data short-circuit: `<= 1000` rows → eager even for `lazy=True`.

---

## 7. Phase 2 Adapters
- Polars LazyFrame: feasible, no new deps. Schema via `collect_schema()`/`head(0)`; row count via `select(pl.len()).collect()`; chunk `.sort().slice(offset,limit).collect()`.
- Snowpark: optional dep; row count `.count()`; offset mode subquery + deterministic `ORDER BY` + `limit(n, offset=m)`; no local Snowflake → unit tests mock; mark integration tests skip without snowflake.

---

## 8. Test Strategy
- Python unit: `lib/tests/streamlit/dataframe/source_test.py`, `runtime/dataframe_source_manager_test.py`, `runtime/dataframe_chunk_handler_test.py`, extend `elements/arrow_*_test.py` for resolution matrix + validation, extend `backend_operation_handler_test.py`.
- Frontend unit: `LazyDataframeCache.test.ts`, `useLazyDataLoader.test.ts`, `useLazyColumnSort.test.ts`, extend `useDataFrameCapabilities.test.ts`, `BackendOperationClient.test.ts`.
- E2E: `e2e_playwright/st_dataframe_lazy.py` + `_test.py` using `dataframe_utils` (`expect_canvas_to_be_stable`, `sort_column`). Scroll without rerun, server sort, hidden search/CSV, rerun invalidation, `height="content"` with row_count.
- Typing test: `lib/tests/streamlit/typing/dataframe_types.py` for `lazy`.

---

## 9. Implementation Order
1. Proto + `make protobuf`.
2. Backend source protocol + pandas/Polars in-memory sources + unit tests.
3. Source manager + script_runner lifecycle + unit tests.
4. Chunk handler + dispatcher registration + unit tests.
5. `arrow.py` `lazy` param + resolution + proto population (Phase 1 adapters).
6. Frontend capabilities prep (`isLazy`/`lazySortable`, gate Ctrl+F).
7. `BackendOperationClient.requestDataframeChunk`.
8. `LazyDataframeCache` + `useLazyDataLoader` + `useLazyColumnSort`.
9. `DataFrame.tsx` integration (dual hooks, row count, LoadingCell).
10. E2E app + tests.
11. Phase 2 Polars LazyFrame adapter + tests.
12. Phase 2 Snowpark adapter (offset mode) + mocked tests.
13. Typing test + docs.

---

## 10. Risks / Decisions / Divergences
- Ctrl+F not gated today → fix as part of lazy.
- Cell-provider split optional for MVP — branch inside DataFrame instead of full refactor if needed.
- Prefer empty top-level `arrow_data` for lazy + `lazy_data.initial_chunk`; guard Quiver construction when `lazyData` present.
- Fragment lifecycle needs partial clear (follow `fragment_ids_this_run`).
- Source manager location: per-`AppSession` (session-scoped) with handler receiving `session_id`. RECOMMENDED.
- WS message size: enforce `MAX_CHUNK_ROWS`, return chunk error if oversized.
- Concurrency cap per source (~3 in flight).
- Snowflake deep OFFSET: warn >100k offset; no perf promise until materialized mode.
- Stale responses: generation UUID on both sides.
