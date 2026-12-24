# Splitting #17782 into stacked PRs

#17782 changes about 14,000 lines in 121 files against `develop`. About 60% of that is tests, and the tech spec is another 1,250 lines. The [tech spec](tech-spec.md) lives on this wiki instead of in the repo, which leaves about 12,800 lines of code, tests, and docs.

This plan splits those into seven stacked PRs, each under 3,000 changed lines with tests and docs included. The seams are the spec's [delivery items](https://github.com/streamlit/streamlit/blob/develop/specs/2026-10-28-server-side-widget-constraints/product-spec.md#ranked-delivery-plan), so each PR is one item, or half of a large one, and reviews against one section of the spec.

## The stack

| # | PR | Spec item | Code and docs | Tests | Total |
| --- | --- | --- | ---: | ---: | ---: |
| 1 | [#18498](https://github.com/streamlit/streamlit/pull/18498): check client values at the boundary, and the parity gate | 1 | 0.69k | 1.21k | **1.9k** (measured) |
| 2 | [#18544](https://github.com/streamlit/streamlit/pull/18544): decide `disabled` at the boundary; links, reconnects; agent API on the shared check | 1 | 0.57k | 1.2k | **1.77k** (measured) |
| 3 | [#18570](https://github.com/streamlit/streamlit/pull/18570): closed option sets; the `select_slider` range shape and order move to PR 4 | 2 | 1.09k | 1.9k | **2.99k** (measured) |
| 4 | [#18614](https://github.com/streamlit/streamlit/pull/18614): bounds and layouts for numbers, dates, and times, plus the `select_slider` range shape and order | 4 | 0.88k | 1.82k | **2.7k** (measured) |
| 5 | Text, chat, and colors | 4 | ~0.45k | ~1.25k | **~1.7k** |
| 6 | `required` | 5 | ~0.3k | ~0.65k | **~0.95k** |
| 7 | Rendered-widget gate | 3 | ~0.15k | ~0.75k | **~0.9k** |

PR 1 targets `develop`, and each later PR's base is the previous PR's branch. The estimates come from the current diff, and each is measured again when its branch is cut. PR 1 came out smaller than estimated, because the `disabled` move, its tests, and the benchmark belong to PR 2.

PR 1 also points the product spec's link to the tech spec at this wiki.

## Why this cut

- **Each item ships with its agent change.** The spec says each item "switches the agent API to the shared check for its constraint and deletes the agent's copy… rather than saved for a final PR". The agent's core switch rides with PR 2, and each later PR adds its own refusal messages and deletes the agent's copy of its rule.
- **Each frontend parity fix ships with the check that exposed it,** so every PR passes the e2e parity gate on its own:

  | Frontend fix | PR | Check that exposed it |
  | --- | --- | --- |
  | Pill labels with an icon and edge whitespace | 3 | Options |
  | Float slider click at a rounded bound | 4 | Bounds |
  | Color picker's typed `transparent` | 5 | Hex color |
  | Chat send with only a failed upload | 5 | Empty message |
  | A form's staged values on remount | 6 | Found through a required text area |
  | Components v2 trigger aggregator | 7 | Rendered gate |

- **The rendered-widget gate goes last.** The spec ranks it third, but it is the riskiest change (sync races) and it depends only on PR 1. On top of the stack, its squash commit can be reverted alone in a patch release, which recovers part of the per-item isolation that the one-release decision gave up. The agent passes `is_rendered=True` until PR 7 adds `SessionState.is_widget_rendered`, a one-line change.
- **Deserializers stop falling back per widget.** The tech spec already plans that each deserializer changes "in the item that gives it a validator", so every intermediate state is coherent.
- **The big test files are already grouped by item.** `client_value_checks_test.py` and `session_state_test.py` have a section per item, and the sections move whole.

## What goes where

### PR 1: check client values at the boundary (item 1, part 1)

- **`widget_checks.py`:** `Violation`, `CheckResult`, and the protocol kinds with their log text; `accepted_value_fields`; `check_client_value` for the wire field, readability, unchanged values, and the validator; and `log_violation`.
- **Hooks:** `WidgetMetadata.validator` and `accepted_value_fields`, the matching `register_widget` parameters, and `pack_widget_state_value`.
- **Accepted wire fields:** `int_value` for `st.number_input`, and bytes and Arrow for Components v1.
- **`SessionState`:**
  - `_check_incoming_widget_states` and the re-sync (`_pending_resync`).
  - The wire field is kept on `Value`, and `__getitem__` stops overwriting `value_type`.
  - The `_compact_state` fix.
  - `_call_callbacks` takes the changed IDs, and replay capture skips refused IDs.
- **Parity gate:** `e2e_playwright/conftest.py` and the `allow_refused_widget_values` marker.
- **Tests:**
  - The protocol half of `widget_checks_test.py`.
  - The boundary tests in `session_state_test.py`, with develop's callback tests passing the changed IDs.
  - The forged-field, re-sync, and upload tests from section 1 of `client_value_checks_test.py`.
  - `common_test.py`.
- **Docs:** the boundary-check section of the architecture skill.

### PR 2: `disabled`, links, and reconnects (item 1, part 2)

- **`disabled` at the boundary:** the `disabled` decision moves to the boundary, so a self-disabling button returns `True`.
- **Links:** a disabled bound widget ignores its URL parameter, through `_url_has_priority` and the correction message.
- **Reconnects:** a widget this session never registered is checked when it registers (`_unregistered_client_ids`).
- **Dialogs:** `dismissible=False` registers the dismiss trigger as disabled.
- **Agent API core switch:**
  - `_check_with_widget` calls `check_client_value` (wire comparison, `_Sent`, the error table for protocol kinds).
  - `_check_readable` is deleted.
  - `query_params` can't set a disabled bound widget.
- **Tests:**
  - The reconnect and disabled-link tests in `session_state_test.py`.
  - The rest of section 1 of `client_value_checks_test.py`, with the dialog test.
  - `session_state_perf_test.py`.
  - The agent tests for the core switch.
  - E2E: `widget_state_new_session`, the self-disabling button, and the disabled link in `st_query_params_history`.

### PR 3: closed option sets (item 2)

- **Helpers:** `one_of`, `items_of`, and `repeats`.
- **Validators:**
  - `selectbox`, `radio`, and `multiselect`, with held repeats.
  - `pills` and `segmented_control`, using the label the browser sends.
  - `select_slider` labels, `feedback`, `tabs`, and `menu_button`.
- **`elements/lib/browser_text.py`** lands with `browser_trim` only, because the button groups need it.
- **URL seeding** calls the validator, and `WidgetMetadata.url_repairer` lands with its first user, `SelectSliderSerde.repair`.
- **`validator_coverage_test.py`** starts with a pending list of the widgets that PRs 4–6 cover, and each of those PRs removes its entries.
- **Agent API:**
  - Delete `_validate_options` and the `max_selections` half of `ElementState.max_items`.
  - Add the option messages.
  - Accept a shared label that is unchanged on the wire.
- **E2E:**
  - Pill edge whitespace.
  - Multiselect "Select all" with repeats, which changes six Linux snapshots.
  - Tabs selection.
  - A keyed form field whose staged option a rerun removed.

### PR 4: numbers, dates, and times (item 4, part 1)

- **Helpers:** `within`, `finite`, `whole_number`, `item_count`, and `ordered`.
- **Validators:**
  - `number_input`.
  - `slider`, which mirrors the browser's rounding and gets a `repair` that sorts a reversed range.
  - `pagination`.
  - The shape and order of `select_slider`.
  - The date, datetime, and time inputs: the ISO readers, `enabled_dates`/`disabled_dates`, and seconds.
- **Frontend:** the slider's pinned rounded bound.
- **Agent API:**
  - Messages for `out_of_range`, `bad_shape`, `malformed`, and `unavailable`.
  - Exact bounds for sliders.
  - Delete the range-length half of `max_items`.
- **E2E:** slider bounds.

### PR 5: text, chat, and colors (item 4, part 2)

- **`browser_text`:** the UTF-16 helpers.
- **Text inputs:**
  - `max_chars` validators, with `repair` for links.
  - Cutting the default and app-written text at registration.
  - The `max_chars=0` docstrings.
- **`st.chat_input`:**
  - App-written text cut to `max_chars`.
  - An empty message is refused.
- **`st.color_picker`:** the hex check.
- **Frontend:**
  - The color picker's `transparent`.
  - Chat send needs an uploaded file.
  - The `max_chars` parity tables.
- **Agent API:**
  - A `too_long` message.
  - Delete the agent's own empty-chat check.
- **E2E:** `max_chars` parity in `text_input`, `text_area`, and `chat_input`.

### PR 6: `required` (item 5)

- **Helpers:** `is_empty` and `filled`.
- **Required branches:** the text, number, `selectbox`, date, time, and datetime inputs, and single-select pills and segmented control.
- **Docstrings:** the `required` notes.
- **Frontend:** a form keeps its staged values when it remounts (`WidgetStateManager`, `useBasicWidgetState`).
- **Agent API:**
  - An `empty_required` message.
  - `minItems` for a filled required date range.

### PR 7: rendered-widget gate (item 3)

- **`SessionState`:**
  - `WStates.rendered_ids`, pruned at stale cleanup and at an early stop.
  - The re-sync set is pruned too.
- **Script runners:**
  - The `request_stop` marker in `ScriptRunner`, and the same rule in AppTest's runner.
- **Components v2:**
  - The trigger aggregator is recorded as rendered.
  - Its events key becomes read-only, and `StreamlitValueAssignmentNotAllowedError` gets a `detail`.
- **Agent API:** `is_widget_rendered`.
- **Tests:**
  - `script_runner_rendered_ids_test.py`.
  - The gate tests in `session_state_test.py` and `script_runner_test.py`.
  - The last section of `client_value_checks_test.py`.
  - The dialog race marker in e2e.

**Docs travel with the behavior.** Each PR adds its own guarantees to the architecture skill (`backend.md`), to the embedded skill's "Widget input constraints" list, and to the OpenAPI `widget_state` text.

## How to build the stack

1. **Cut every branch from the final code, not by cherry-picking.** The first 30 implementation commits went item by item, but later fix commits touch every item.
   - Files that only one PR owns are taken from #17782's head as they are.
   - The shared files start from their final version, and the parts later PRs add are stripped: `widget_checks.py`, `session_state.py`, `widget_writes.py`, the widget modules, and the big test files.
2. **Keep every PR green on its own:** unit tests and types, the parity gate on the e2e files it touches, and full CI on the PR. The test workflows have no base-branch filter, so stacked PRs get CI.
3. **Check that nothing is lost.** The tree of the top branch must equal #17782's tree, so `git diff <#17782 head> <PR 7 branch>` is empty.
4. **Keep #17782 open as a draft `[do not merge]` integration PR.** It holds the history, the full three-browser e2e run, and the QA pass, and it is closed once the stack lands.
5. **Restack by merging, never rebasing.** Merge `develop` into PR 1, then each PR into its child. Reviews keep their context, and nothing is force-pushed.
6. **Append new e2e app cases at the end** so existing snapshots don't shift, and add the `update-snapshots` label per PR where it's needed.

## Landing

Review in order; approval doesn't merge. Once everything is approved, merge it as a train: squash-merge bottom-up, right after a release cutoff. GitHub retargets each child to `develop` when its parent's branch is deleted, and the dedicated QA pass the spec asks for runs on the first nightly with the whole train. `develop` then gets one squash commit per item, so a bisect points at an item, and PR 7 can be reverted alone.

PR 1 alone changes no behavior a correct browser can see, because no widget has a validator yet and the parity gate checks that. Its only effect is that a value in the wrong wire field, or one the widget can't read, is dropped instead of raising or sticking the session. So it can merge ahead of the rest without breaking the one-release rule for user-visible changes.

**Open decision: how Phase 1's train relates to Phase 2.** The spec ships Phases 1 and 2 in one release, and Phase 2 (items 6–9) isn't built yet.

- **A. Hold Phase 1 until Phase 2 is approved too,** with Phase 2's PRs stacked on PR 7, and merge one train. This honors the decision exactly. The cost is restacking against `develop` until then: 443 commits landed on `develop` between this PR's old merge base and its update to develop.
- **B. Merge Phase 1 right after a cutoff, and land Phase 2 before the next one.** The branches live shorter. If Phase 2 slips, choose before the cutoff between reverting the train and shipping Phase 1 alone.

## Risks

- **A stripped-down shared file is new code.** An intermediate version of `session_state.py` or `widget_writes.py` never ran as such. Each PR's own CI covers it, and the tree check in step 3 proves the final state matches.
- **Develop's tests assert today's coercion.** Agent and widget tests that expect a reset to the default change in the PR that adds the validator, not before.
- **The hot files conflict when restacking.** `session_state.py`, `time_widgets.py`, and `widget_writes.py` all conflicted when develop was merged into #17782. Resolve conflicts at the bottom of the stack and merge upward.
