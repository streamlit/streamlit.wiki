# Dataframe Disable Export Spec Verification

Spec: `work-tmp/dataframe-disable-export-product-spec.md`

## Verification Summary

- Added `client.disableDataExport` as a scriptable boolean config option with
  default `false`.
- Serialized the option through `NewSession.Config.disable_data_export`.
- Propagated the option to frontend `LibConfigContext` as `disableDataExport`.
- Hid the shared `Download as CSV` toolbar action for `st.dataframe`,
  `st.data_editor`, and chart table views.
- Disabled keyboard clipboard copy for read-only `st.dataframe`.
- Preserved `st.data_editor` clipboard behavior, including copy/paste support.
- Preserved unrelated dataframe features such as search, column visibility,
  fullscreen, sorting, and chart image export.

## Divergences

- No required spec divergences.
- Chart `Download as PNG` remains enabled intentionally. The spec frames this
  feature as disabling data export, and PNG export is an image export rather
  than CSV/table data export.

