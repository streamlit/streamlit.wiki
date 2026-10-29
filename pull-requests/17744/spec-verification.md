# Spec verification: restore Vega-Lite interval brush overlays

Verified against the task prompt and implementation plan after Phase 3.

## Requirements

| Requirement | Status | Notes |
| --- | --- | --- |
| Restore visible interval overlay on compatible remount | Met | Persist `{param}_x`/`_y` plus `{param}_{field}`; restore via `setState` after sanitizing unknown keys |
| Preserve store, mark styling, Python value, no extra rerun | Met | Store filter unchanged; `isRestoringViewState` + `isEqual` skip; e2e asserts `Runs: 3` not `4` |
| Persist only stable interval extents | Met | Transient suffixes excluded; named param signal not persisted; `hasSignal` required |
| 2D, x-only, y-only, multiple named interval params | Met in unit tests; e2e covers 2D + x-only | y-only and multi-param are unit-only (plan allowed this) |
| Clear removes data and overlay; incompatible specs drop stale extents | Met | Empty extents captured; form clear deletes `viewState`; sanitize drops missing keys |
| Point / legend / bind unchanged | Met | Those params have no `_x`/`_y`; e2e still covers them |

## Divergences from the plan (acceptable)

- Capture predicate also requires `hasSignal(name)` so x-only/y-only rejects the missing visual channel.
- `endSelectionRestore()` is also invoked from `createView` `finally`.
- Interval remount e2e uses `Runs: 3`/`4` rather than the point-remount `6`/`7` counts.
- Concat/facet overlay restore remains out of scope (`recurse: false`).
- Linux CI snapshots for the new x-interval images are generated in CI (`make update-snapshots`); local e2e passed.

## Public API / proto / backend

No changes. Frontend-only.
