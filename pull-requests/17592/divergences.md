# PR 4 divergences from the stack plan and prototype

Verified against `specs/2026-08-28-agent-app-interface/product-spec.md` ("Actions in v1",
the outcomes table in "When a run fails") and the PR 4 section of `implementation-plan.md`.
QA (`work-tmp/qa-agent-writes/report.md`): 472 checks, 7 failures from 4 issues, all low;
three fixed on the branch, one predates it.

## Changes from the prototype's `widget_patch.py`

- **Every acceptance decision comes from the last snapshot.** The prototype preferred the
  widget registry's `formatted_options` and `max_array_length`. The registry now supplies
  only the codec (wire type, serializer, deserializer). `ElementState.options` keeps the
  advertised list on `accept_new_options` widgets, with a new `accepts_new_options` flag, so
  a number naming an option and a label several options share are still judged there.
- **A bare value for an array schema is `invalid_value`.** The prototype wrapped it in a
  list. The spec's JSON-type check says to refuse it; reported values for arrays are always
  lists, so round trips are unaffected. A one-item list for a single-value schema is still
  unwrapped, as the spec says.
- **`true`/`false` is refused for text and number schemas up front**, so a selectbox with
  an option labelled `"True"` gets the type error rather than an options error.
- **`null` on a clearable widget** sends no value when the widget's default is already
  empty (`selectbox(index=None)`, empty number/date/time/datetime inputs), and the empty
  form a browser sends (`[]` or `""`) only when the default is not empty. The prototype's
  rule would have made `selectbox(index=None)` return `""`.
- **Errors never quote a value**, including in chained causes, except an option candidate.
- **`menu_button` payloads use the shared options check** (listing capped at 20, shared
  labels refused).

## Additions beyond the plan

- **Validation runs in a worker thread** with the detached script context, like the
  snapshot build, and the session stays claimed until it finishes, including when the
  client disconnects. The prototype validated on the event loop.
- **`not_on_page` also covers an element the latest snapshot shows but cannot offer**: a
  widget in a closed dialog, or any widget after a compile error. One-phrase spec tweak.
- **A request that sets one element twice** (its authored key and its element ID) is
  `invalid_request`. The prototype let the last one win.
- **Batched values are encoded in snapshot order**, so callbacks do not depend on the
  client's JSON key order. Callbacks run in the order widget states arrive.
- **A write after an uncollected timed-out result** builds that run's snapshot first (or
  reuses it) and is checked against it, so a widget the run removed gets `not_on_page`
  instead of taking a value and firing its callback. The result stays collectable if the
  write is refused.
- **`AppSession.request_rerun` uses the new `has_fragment` hook** for its existing check,
  so the two cannot drift.

## QA findings

| Finding | Outcome |
| ------- | ------- |
| Keyed `st.link_button` without `on_click` was `unknown_key` | Fixed: an authored key also resolves to the element ID the snapshot recorded it under. Now `unsupported_element`. |
| `st.download_button(on_click="ignore")` was `not_on_page` ("closed dialog") | Fixed: `ElementState.has_action` decides display-only before the closed-dialog check. |
| A write after a discarded timed-out result was checked against the older snapshot | Fixed, see above. |
| Option objects of a script-defined class re-fire the selectbox callback in the browser | Predates the branch (same on PR 3); the API's behavior is the expected one. |

## Changes from code review

- **Value or trigger is decided by the snapshot's `action`**, not the registry's wire type,
  so every acceptance decision comes from the snapshot.
- **`st.chat_input` text past `max_chars` is refused** (counted in UTF-16 code units, as the
  browser counts; `0` means no limit). Only the browser enforces it, and a cut message would
  never show in a snapshot. One-sentence spec edit.
- **Batched callbacks run in page order, a container before its contents.** Ordering by
  `element_states` put a stateful tab, expander, or popover after its children.
- **A write to an open dialog whose fragment the runtime dropped is `not_on_page`**: the
  full-rerun fallback would close the dialog and discard the write.
- **A closed-dialog or compile-error refusal wins over `disabled_widget`** and names its
  reason.
- **The element states are cleared when a run starts**, so a write after a failed snapshot
  build is not checked against the page before that run.
- **Retry matching compares canonical JSON**, so `true` and `1` are different writes and a
  different write cannot collect a timed-out one.
- A refusal of repeated multiselect items was tried and reverted: an app's own
  `default=["a", "a"]` is kept and reported, so refusing it broke sending reported values
  back.

## Spec behavior QA asked about

- Duplicate multiselect items and empty-string new options are accepted: neither is
  refused by the spec's three checks. A browser cannot send them.
- `GET /_stcore/agent/openapi.json` does not exist yet: PR 6.

## Ported prototype checks

`verify_schema`, `verify_fragments`, and `verify_dialog_status` became tests in
`widget_patch_test.py` (every reported value accepted and read back, codec fixtures) and
`interaction_integration_test.py` (fragment scoping, `st.rerun(scope="fragment")` and
`st.rerun("<key>")` from callbacks, the dropped-fragment fallback, a dialog across turns,
`cross_dialog_batch`).

## Not covered by E2E, and where instead

- The dropped-fragment fallback and a client leaving during validation:
  `interaction_integration_test.py` (they need a patched hook or a blocked worker).
- Setting a bound widget rewriting the browser's URL: the E2E checks the browser's URL and
  that the API drops the parameter; the API does not rewrite it (declared in the spec).
