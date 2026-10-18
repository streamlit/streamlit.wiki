# Snapshot builder (agent API PR 2)

Stacked on `feature/agent-element-descriptions` (#17512). Port the verified
prototype at `feature/agent-api-prototype` (`5d24fb3554`, worktree `lahore`),
scoped to the snapshot section of the product spec. Nothing calls this except
tests. The agent API stays off.

## What this PR builds

`runtime/agent/snapshot.py` turns a run's `ForwardMsg`s plus session state into
the JSON document an agent would read:

- `merge_deltas` walks `delta_path` the way the frontend tree does: four root
  containers, later deltas replace a position, a block adopts children that
  arrived first.
- Each node reports `type`, the authored key or element id, `props`,
  `value_schema`, `support` (a container's reason repeated onto its contents),
  `form_id`, `bind` from widget metadata, and `fragment`. A dialog block keeps
  the opener's fragment id; its body keeps the dialog's.
- Contentless `empty` / `space` / `html` / `skeleton` nodes are dropped.
  Transparent wrappers and a single-child `container` with nothing configured
  collapse. An undescribed element is named after its proto field and listed in
  `undescribed_types`. Widget values and defaults are left out of that fallback.
- `value` is read through the widget's own serializer, then `json_encoding`, so
  it is the form a request can send back: `format_func` labels, typed text left
  as typed, a selected `None` option as null, and that same option's label
  inside a list. Password values are never reported.
- `actions` lists every element that can be set or fired, with `type` and
  `label` when it has one. Disabled elements and elements with `support` are
  omitted.
- The envelope is `schema_version`, `session_id`, `status` (compile error, the
  run-failed flag, or an uncaught exception), `observed_at`, `page`, `pages`,
  and `query_params`.
- `ElementState` is recorded on the same walk. The writes PR checks requests
  against it; recording it here keeps that PR from rewriting serialization.
- `_attach_data` is the step the data PR fills. It attaches nothing, so a
  snapshot has no `data` block.

## Deliberately not in this PR

Data summaries, Arrow URLs, media-URL rewriting, routes, sessions, and widget
writes. `server.enableAgentApi` does not exist yet. No browser-visible change.

## Public hook

`SessionState.get_widget_metadata` replaces the prototype's reach into
`_new_widget_state.widget_metadata`. `agent_spec.decode` is the inverse of the
description encoder.

## Tests

`lib/tests/streamlit/runtime/agent/snapshot_test.py` runs commands through
`DeltaGeneratorTestCase` with recording on, plus a few hand-built messages for
merge order, the undescribed fallback, and inherited `support`.
