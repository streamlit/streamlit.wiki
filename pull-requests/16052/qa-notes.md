# Plotly identity/state fix QA

## Independent review

- No blocking findings.
- Fixed the reviewer's state-consistency finding by capturing the source spec
  for each rendered figure and using that value in asynchronous Plotly state
  callbacks.
- Added a unit regression proving that an older recovered figure is stored with
  its older source spec until the current backend spec has been applied.

## Plan divergences

- The focused E2E test covers the two direct regressions with stable assertions:
  identical passive unkeyed charts both render, and a changed passive unkeyed
  spec updates without remounting the Plotly component.
- The broader planned browser matrix (programmatic camera/zoom changes,
  `uirevision` reset behavior, and a passive keyed structural remount) was not
  added in this change. The bundled Plotly instance does not expose a stable
  browser-global `Plotly.relayout` API, while coordinate-based drag assertions
  would be brittle. These contracts are instead covered at the identity/state
  synchronization boundaries by Python and frontend unit tests; the existing
  interactive Plotly remount E2E test was also checked for compatibility.

## Validation

- Focused Plotly Python tests pass.
- Focused Plotly frontend tests pass.
- Focused new Plotly E2E tests pass.
- Frontend production build passes.
- `make check` is the final required validation and is rerun after QA fixes.
