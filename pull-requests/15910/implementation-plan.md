# Dataframe Disable Export Implementation Plan

## Summary of Feature Requirements

- Add `client.disableDataExport` as a boolean Streamlit config option with default `false`.
- Support the option through `.streamlit/config.toml`, CLI/env config, and `st.set_option("client.disableDataExport", True)`.
- When enabled, hide tabular CSV export controls in `st.dataframe`, `st.data_editor`, and chart table views.
- Disable keyboard clipboard copy for `st.dataframe` cell selections, including single-cell and multi-cell selections.
- Keep `st.data_editor` clipboard copy/paste enabled because it is part of editing workflows.
- Keep non-export dataframe features working: search, fullscreen, sorting, selection, column visibility, and editing.
- Treat this as a convenience feature only, not a security boundary.

## Relevant Existing Patterns Found

### Client Config Flow

- Config options are declared in `lib/streamlit/config.py` via `_create_option`. Existing script-level client options set `scriptable=True`, and `config.set_user_option` only permits scriptable options.
- Backend serializes app config through `proto/streamlit/proto/NewSession.proto` in the `Config` message.
- `lib/streamlit/runtime/app_session.py` populates `NewSession.config` in `_populate_config_msg`.
- `NewSession` is emitted on `SCRIPT_STARTED`, before the user script body runs. This means a script-level `st.set_option` may require the next rerun before frontend behavior changes, matching existing scriptable client option behavior.
- Frontend reads `NewSession.config` in `frontend/app/src/App.tsx` (`handleNewSession`) and stores config-derived values in app state.
- `frontend/app/src/components/StreamlitContextProvider.tsx` passes app-wide config into `LibConfigContext`.
- `frontend/lib/src/components/core/LibConfigContext.tsx` is already used for app-wide frontend behavior such as `enforceDownloadInNewTab` and `showErrorLinks`; this is the right consumption path for `disableDataExport`.

### Dataframe/Data Editor Export UI

- `frontend/lib/src/components/widgets/DataFrame/hooks/useDataFrameCapabilities.ts` centralizes feature decisions including `canExportCsv`.
- `frontend/lib/src/components/widgets/DataFrame/DataFrame.tsx` renders the shared toolbar. The `"Download as CSV"` `ToolbarAction` is shown when `canExportCsv` is true.
- `frontend/lib/src/components/widgets/DataFrame/hooks/useDataExporter.ts` implements CSV generation and download.
- `st.dataframe` and `st.data_editor` share `DataFrame.tsx`; the proto `editingMode` distinguishes read-only dataframe behavior from editable data editor behavior.

### Dataframe Clipboard Copy

- Glide clipboard copy is currently activated by `getCellsForSelection={true}` in `DataFrame.tsx`.
- Paste/editing callbacks (`onPaste`, `onCellEdited`, `onDelete`, `onRowAppended`) are only spread onto Glide when `canEdit` is true, so disabling copy can be handled separately without breaking `st.data_editor` paste/editing.
- To disable copy robustly for `st.dataframe`, gate `getCellsForSelection` and intercept `Ctrl/Cmd+C` in `onKeyDown` when copy is disabled.
- `ReadOnlyGrid` also uses read-only `DataFrame`, so add an explicit override if chart table-view clipboard copy should remain enabled while `st.dataframe` copy is disabled.

### Vega/Altair Chart Table-View Export

- `frontend/lib/src/components/elements/ArrowVegaLiteChart/ArrowVegaLiteChart.tsx` toggles chart table view with the `"Show data"` toolbar action.
- The table view is rendered through `ReadOnlyGrid`, which wraps `DataFrame`; therefore chart table-view CSV export is the same `"Download as CSV"` DataFrame toolbar action.
- `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaEmbed.ts` already disables built-in vega-embed export/source/editor actions. Current chart toolbar PNG download is Streamlit-owned, not vega-embed-owned.

## Files to Create or Modify

### Backend and Proto

- `lib/streamlit/config.py`
  - Add `client.disableDataExport`, default `False`, type `bool`, `scriptable=True`.
  - Update the `set_user_option` docstring list of scriptable client options.
- `proto/streamlit/proto/NewSession.proto`
  - Add `bool disable_data_export = 10;` to `message Config`.
- Generated protobuf outputs after `make protobuf`
  - `lib/streamlit/proto/NewSession_pb2.py`
  - `lib/streamlit/proto/NewSession_pb2.pyi`
  - `frontend/protobuf/proto.js`
  - `frontend/protobuf/proto.d.ts`
- `lib/streamlit/runtime/app_session.py`
  - Populate `msg.disable_data_export = config.get_option("client.disableDataExport")` in `_populate_config_msg`.

### Frontend Runtime/Context

- `frontend/app/src/App.tsx`
  - Add `disableDataExport` to state with initial `false`.
  - Set it from `newSessionProto.config.disableDataExport` on normal reruns.
  - Pass it to `StreamlitContextProvider`.
- `frontend/app/src/components/StreamlitContextProvider.tsx`
  - Add `disableDataExport?: boolean` to lib config context values and memo dependencies.
- `frontend/lib/src/components/core/LibConfigContext.tsx`
  - Add `disableDataExport?: boolean` with default `false` and docs.
- `frontend/lib/src/test_util.tsx`
  - Add default `disableDataExport: false` to test context setup.

### Dataframe and Chart Components

- `frontend/lib/src/components/widgets/DataFrame/hooks/useDataFrameCapabilities.ts`
  - Accept `disableDataExport`.
  - Set `canExportCsv = !disableDataExport && !isLargeTable && !isEmptyTable`.
  - Optionally expose `canCopyCells` or keep copy gating in `DataFrame.tsx`.
- `frontend/lib/src/components/widgets/DataFrame/DataFrame.tsx`
  - Read `disableDataExport` from `LibConfigContext`.
  - Pass it to `useDataFrameCapabilities`.
  - Add a `disableClipboardCopy?: boolean` prop so `ReadOnlyGrid` can override chart-table behavior if needed.
  - Disable copy for direct read-only `st.dataframe` when `disableDataExport` is true, while leaving editable `st.data_editor` copy/paste enabled.
  - Gate `getCellsForSelection` and handle `Ctrl/Cmd+C` in `onKeyDown` when copy is disabled.
- `frontend/lib/src/components/widgets/DataFrame/ReadOnlyGrid.tsx`
  - Continue to inherit CSV disabling through context.
  - Pass `disableClipboardCopy={false}` if chart table-view clipboard copy should remain enabled per spec wording.
- `frontend/lib/src/components/elements/ArrowVegaLiteChart/ArrowVegaLiteChart.tsx`
  - No change required for chart table-view CSV if `ReadOnlyGrid`/`DataFrame` consumes context.
  - Optional: hide `"Download as PNG"` behind `!disableDataExport` only if product confirms chart image download counts as data export.

### Tests

- `lib/tests/streamlit/config_test.py`
  - Add `client.disableDataExport` to expected client options.
  - Add or extend scriptable option coverage for `config.set_user_option`.
- `lib/tests/streamlit/runtime/app_session_test.py`
  - Add `_populate_config_msg` coverage for `disable_data_export`.
- `lib/tests/streamlit/proto_compatibility_test.py`
  - Add the new `Config.disable_data_export` bool field to compatibility expectations.
- `frontend/app/src/App.test.tsx`
  - Add coverage that `NewSession.config.disableDataExport` updates state/context passed to the app tree.
- `frontend/app/src/components/StreamlitContextProvider` tests if a provider test exists later; otherwise cover through `App.test.tsx`.
- `frontend/lib/src/components/widgets/DataFrame/hooks/useDataFrameCapabilities.test.ts`
  - Verify `canExportCsv` is false when `disableDataExport` is true.
- `frontend/lib/src/components/widgets/DataFrame/DataFrame.test.tsx`
  - Verify `"Download as CSV"` is absent when context disables export.
  - Verify read-only dataframe passes disabled copy behavior to Glide.
  - Verify data editor modes keep copy enabled and still expose `onPaste`.
- `frontend/lib/src/components/widgets/DataFrame/ReadOnlyGrid.test.tsx`
  - Verify any explicit `disableClipboardCopy` override passed to `DataFrame`.
- `frontend/lib/src/components/elements/ArrowVegaLiteChart/ArrowVegaLiteChart.test.tsx`
  - Verify chart table view no longer exposes `"Download as CSV"` when export is disabled.
  - If PNG is gated, also verify `"Download as PNG"` is absent.
- E2E: create focused app/test files, likely under `e2e_playwright/config/` or alongside `st_dataframe_interactions`.
  - Start app with `--client.disableDataExport=true` using an `app_server_extra_args` fixture or config file.
  - Assert dataframe/data editor/chart table view CSV buttons are absent.
  - Assert `Ctrl/Cmd+C` does not write selected `st.dataframe` cell data to clipboard.
  - Assert `st.data_editor` clipboard copy/paste still works.

## Ordered Implementation Steps

1. Add `client.disableDataExport` to `lib/streamlit/config.py` with default `False`, `type_=bool`, and `scriptable=True`.
2. Add `disable_data_export` to `NewSession.Config` in `proto/streamlit/proto/NewSession.proto`.
3. Run `make protobuf` to update generated Python and frontend protobuf files.
4. Populate the new config field in `lib/streamlit/runtime/app_session.py`.
5. Add backend tests for config registration/scriptability, runtime config serialization, and proto compatibility.
6. Thread `disableDataExport` through `frontend/app/src/App.tsx`, `StreamlitContextProvider`, and `LibConfigContext`.
7. Update frontend test utilities with the new default context value.
8. Update `useDataFrameCapabilities` and `DataFrame.tsx` so `disableDataExport` hides CSV export.
9. Add DataFrame clipboard gating so copy is disabled for direct read-only `st.dataframe` but remains enabled for `st.data_editor`.
10. Update `ReadOnlyGrid` behavior for chart table view:
    - CSV export disabled through the shared DataFrame capability.
    - Clipboard copy explicitly left enabled unless product decides chart table copy should also be disabled.
11. Decide final handling for Vega chart `"Download as PNG"`:
    - Recommended: leave it enabled because it is image export, not data export.
    - If reviewers interpret "chart components" literally, hide it with `!disableDataExport`.
12. Add/adjust frontend unit tests for context propagation, toolbar visibility, DataFrame copy gating, and chart table view.
13. Add focused E2E coverage for config-enabled behavior.
14. Run targeted checks, then `make check` before finalizing implementation.

## Key Decisions and Trade-offs

- Use app-wide config, not per-element proto fields. This matches the spec and avoids increasing `st.dataframe`/`st.data_editor` API surface.
- Make the config scriptable because the spec includes `st.set_option`. Document/test that script-time changes follow the existing NewSession timing behavior and may need a rerun.
- Use `NewSession.Config` rather than host config. The option is a Streamlit app config, while host config is a platform override API. Host support can be added later if needed.
- Keep CSV gating in `useDataFrameCapabilities` so toolbar behavior stays centralized.
- Disable copy via Glide configuration plus keydown prevention. Gating only the toolbar is insufficient because clipboard copy is keyboard-driven.
- Do not disable `st.data_editor` clipboard copy/paste. Its edit workflow depends on clipboard operations, and the spec explicitly preserves it.
- Chart table-view CSV export falls out naturally from `ReadOnlyGrid` using `DataFrame`. Chart PNG download is ambiguous: the feature is framed as data export, so the recommended implementation leaves PNG enabled unless product asks for literal hiding of all chart download buttons.

## Targeted Test Strategy

Run focused checks while developing:

```bash
uv run pytest lib/tests/streamlit/config_test.py -k disableDataExport
uv run pytest lib/tests/streamlit/runtime/app_session_test.py -k populate_config_msg
uv run pytest lib/tests/streamlit/proto_compatibility_test.py -k NewSession
yarn test frontend/app/src/App.test.tsx -t disableDataExport
yarn test frontend/lib/src/components/widgets/DataFrame/hooks/useDataFrameCapabilities.test.ts
yarn test frontend/lib/src/components/widgets/DataFrame/DataFrame.test.tsx -t "disableDataExport|Download as CSV|clipboard|data editor"
yarn test frontend/lib/src/components/widgets/DataFrame/ReadOnlyGrid.test.tsx
yarn test frontend/lib/src/components/elements/ArrowVegaLiteChart/ArrowVegaLiteChart.test.tsx -t "Show data|Download as CSV|Download as PNG"
```

Run E2E through make, not direct pytest:

```bash
make run-e2e-test config/dataframe_disable_export_test.py
```

Before final PR readiness:

```bash
make check
```
