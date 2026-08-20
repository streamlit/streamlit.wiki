# Blinker replacement verification

## Request verification

- The required `blinker` dependency is removed from the published package
  manifest, generated minimum constraints, and lockfile.
- All four production signal owners now use the internal implementation.
- Existing synchronous delivery, default weak bound-method retention,
  `weak=False` strong retention, stable disconnect identity, duplicate
  registration, exception propagation, and callback mutation behavior are
  covered by focused tests.
- Registry access is synchronized, and callbacks run from a receiver snapshot
  without holding the registry lock.

## Intentional divergence from PR 15839

The prototype's general-purpose Blinker compatibility surface is intentionally
not included. Current Streamlit code does not use sender-specific subscriptions,
`ANY` routing, weak sender bookkeeping, receiver-result collection,
`receivers_for`, public receiver mappings, async wrappers, or per-instance
signal docstrings. The replacement provides only broadcast behavior used by
Streamlit's current owners.

## QA result

Independent QA found no functional regressions. Its two low-severity findings
were addressed by correcting ScriptRunner's thread-context comment and adding
durable assertions for exception short-circuiting and in-flight snapshot
delivery after disconnect.

No E2E test or UI debug session is required because the change affects an
internal synchronous callback mechanism and no browser, protocol, routing,
embedding, authentication, or public `st.*` API behavior.
