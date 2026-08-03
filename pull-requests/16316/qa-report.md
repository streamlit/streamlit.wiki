# QA Report: issue #16281, `st.status` delta path fix

## Summary

- **Date:** 2026-07-31
- **Branch:** `bugfix/issue-16281-status-delta-path` (uncommitted working tree)
- **Overall status: PASS.** No defect found in the fix.
- **Delta-stream probes:** 27 run, 27 passed
- **Browser checks:** 41 run, 41 passed
- **Exact issue repro in a browser:** PASS
- **Python unit tests:** 7434 passed, 10 skipped, 0 failed
- **Python type checks (mypy + ty):** PASS
- **E2E suites:** 7 files, 86 test bodies passed, 0 test-body failures. 4 teardown
  snapshot mismatches, all environmental.

The fix repairs the reported crash, repairs the silent-corruption case, and holds for
every container shape and rerun path I could reach. I found no regression in normal
`st.status` behavior or in `st.dialog`.

## Instruments and why they can be trusted

I used two independent instruments and proved each one detects the bug, so the PASS
results are not vacuous.

1. **Delta-stream probe** (`work-tmp/qa-16281/delta_probe.py`). Drives the real backend
   through `DeltaGeneratorTestCase` and inspects the emitted `ForwardMsg` stream. For
   each shape it asserts the last `expandable` add_block path for the status equals the
   first, the update path is not a `transparent` wrapper path, and anything written after
   the update is a descendant of the status path.

   **Negative control** (`work-tmp/qa-16281/delta_probe_negative.py`) monkeypatches
   `StatusContainer._create` and `Dialog._create` back to the pre-fix behavior at
   runtime, without touching any source file, and reruns the same probes.
   **21 of 27 probes fail under the old code.** The 6 that still pass are exactly the
   shapes the plan predicts are unaffected: the no-fragment baseline, the
   no-context-manager case (no update is sent), both dialog cases (the event container
   never gets a wrapper), the update-from-a-fragment case, and the held-across-runs
   case.

2. **Browser QA** (`work-tmp/qa-16281/qa_test.py` against
   `make debug work-tmp/qa-16281/test_app.py`). The reported symptom is a JS throw in
   `SetNodeByDeltaPathVisitor` that unmounts the whole app, so only a real browser can
   see it.

   **Negative control** (`work-tmp/qa-16281/old_behavior_repro.py` plus
   `negative_control_check.py`): an app that monkeypatches the fix away and then runs the
   exact repro. Observed:

   ```
   stAppViewContainer count: 0
   stExpander count: 0
   stHeading count: 0
   body text: ''
   page errors: ['Cannot set a node at a delta path',
                 'Cannot set a node at a delta path',
                 'Cannot set a node at a delta path']
   ```

   The same page with the fix in place renders
   `'Yeti repro\nkeyboard_arrow_down\n\nquery\n\nfirst\nsecond'` with zero page errors.

## Area-by-area results

### Area 1: the reported crash

**PASS.** Ran `make debug work-tmp/status_outside_fragment_repro.py` and
`work-tmp/qa-16281/repro_check.py` against it in headless Chromium.

Observed: the `Yeti repro` title renders, exactly one `stExpander` is present, the
`stCode` "first" and the `stText` "second" are both inside it in that order, no
`stException` element, no page error, no console error. App view container inner text:

```
Deploy
Yeti repro
keyboard_arrow_down

query

first
second
```

Delta probe F1: the status block lands at `[0, 1, 0, 0]`, the update goes to the same
path, and the trailing element goes to `[0, 1, 0, 0, 1]`, inside the status. Under the
old code the update went to `[0, 1, 0]`, the wrapper's path.

Browser check F1 on the QA app: container markdowns are
`['c1-header', 'c1 first', 'c1 second', 'c1-footer']`, exactly one status block in the
container, both writes inside it. Screenshot: `work-tmp/qa-16281/core.png`.

### Area 2: the silent-corruption case

**PASS.** One `with` block, no explicit `update()`, so only the implicit
`update(state="complete")` from `__exit__` fires.

Browser check F2: container markdowns are `['c2-header', 'c2 body', 'c2-footer']`,
exactly one status block, the body inside it, and the surrounding container's own
children keep their positions. The status shows the complete icon, so the implicit update
did arrive and did land on the status rather than replacing the wrapper.

Delta probe F2: status at `[0, 1, 1, 0]`, header element at `[0, 1, 0]`, footer element at
`[0, 1, 2]`. The header and footer keep their slots in the container. Under the old code
the update went to `[0, 1, 1]`.

### Area 3: outside container types

**PASS for all 7.** Every one of these shapes creates a `transparent` wrapper, so every
one was affected by the bug. All 7 fail under the negative control.

| Shape | Browser | Delta probe status path |
|-------|---------|------------------------|
| `st.container` | PASS | `[0, 0, 0, 0]` |
| `st.popover` | PASS | `[0, 0, 0, 0]` |
| `st.expander` | PASS | `[0, 0, 0, 0]` |
| `st.empty()` | PASS | `[0, 0, 0]` (locked cursor branch) |
| a column | PASS | `[0, 0, 1, 0, 0]` |
| `st.sidebar` | PASS | `[1, 0, 0]` |
| a tab | PASS | `[0, 0, 1, 0, 0]` |
| bottom container (extra) | not browser-tested | `[3, 0, 0]` |

For the popover and the expander I opened the container first and confirmed both writes
are inside the status. For the column I also asserted the first column holds no status,
which rules out the status drifting into a sibling. Screenshot:
`work-tmp/qa-16281/types.png`.

### Area 4: interaction and reruns

**PASS.** Clicked a button inside the fragment 4 times, then a full-script rerun, then
one more fragment rerun. After each step the container held exactly one status block,
exactly one copy of each write, the header first and the footer last, and the run counter
inside the status incremented by one:

```
R1.0 ['r1-header', 'r1 first', 'r1 second', 'r1-frag-runs-1', 'r1-footer']
R1.1 ['r1-header', 'r1 first', 'r1 second', 'r1-frag-runs-2', 'r1-footer']
R1.2 ['r1-header', 'r1 first', 'r1 second', 'r1-frag-runs-3', 'r1-footer']
R1.3 ['r1-header', 'r1 first', 'r1 second', 'r1-frag-runs-4', 'r1-footer']
R1.4 ['r1-header', 'r1 first', 'r1 second', 'r1-frag-runs-5', 'r1-footer']
R2   ['r1-header', 'r1 first', 'r1 second', 'r1-frag-runs-6', 'r1-footer']  (full rerun)
R3   ['r1-header', 'r1 first', 'r1 second', 'r1-frag-runs-7', 'r1-footer']  (frag again)
```

No duplication, no disappearance, no position drift. Screenshot:
`work-tmp/qa-16281/rerun.png`.

### Area 5: normal status behavior, no fragment

**PASS, 7 of 7.** Screenshot: `work-tmp/qa-16281/normal.png`.

| ID | Scenario | Observed |
|----|----------|----------|
| N1 | `with st.status(...)` | Body present, complete icon after the block |
| N2 | No context manager, methods on the object | Body present, still running (no `__exit__`) |
| N3 | `update(label=...)` | New label shows, old label gone, body kept |
| N4 | `update(expanded=True)` | Content visible |
| N5 | `update(state="error")` | `stExpanderIconError` present, body kept |
| N6 | Exception raised inside the `with` block | Status flipped to error, body kept, the caught message rendered |
| N7 | Markdown, code, metric, dataframe, line chart, button, 2 columns, and a nested keyed container inside one status | All present inside the status |

Delta probe N1 confirms the baseline path is unchanged at `[0, 1, 0]` and that no wrapper
is created without a fragment, which is the "fix is a no-op for normal usage" requirement.

### Area 6: `st.dialog`

**PASS, 4 of 4.**

| ID | Scenario | Observed |
|----|----------|----------|
| D1 | Open dialog A, triggered from a fragment writing into an outside container | Dialog opens with title "Dialog A" and its content |
| D2 | Close dialog A | Dialog gone, and the outside container still holds `['d-outside header', 'd-outside footer']` in order |
| D3 | Open dialog B after A | Dialog B opens with B's content, no "Dialog A" title and no A content |
| D4 | Switch back from B to A | A opens cleanly, no B content |

Delta probes D1 and D2 confirm the plan's claim that the dialog path is a *latent* fix,
not a reachable one: the dialog block always lands on `RootContainer.EVENT` at `[2, 0]`,
and both the create and the open message use that path. Both dialog probes still pass
under the negative control, which is the direct evidence that no wrapper is ever inserted
for dialogs today. The `Dialog._create` change is correct and harmless, but nothing
user-reachable depends on it. Screenshot: `work-tmp/qa-16281/dialog.png`.

### Area 7: multiple statuses and nesting

**PASS, 8 of 8 browser checks.** Screenshot: `work-tmp/qa-16281/multi.png`.

- **M1, three statuses on the same outside container from one fragment.** All three
  present exactly once, in creation order, each with both of its writes. Still correct
  after a fragment rerun. Delta probe: sibling paths `[0, 0, 0, 0]`, `[0, 0, 0, 1]`,
  `[0, 0, 0, 2]`, all distinct and in ascending order.
- **M2, nested fragments.** A parent fragment creates a container inside an outside
  container, and a child fragment writes a status into it. The status renders inside the
  grandparent-owned container, and the outer container holds exactly one status block.
  Still correct after a child-fragment rerun and after a parent-fragment rerun. Delta
  probe: two `transparent` wrappers at `[0, 0, 0]` and `[0, 0, 0, 0, 0]`, status at
  `[0, 0, 0, 0, 0, 0]`, six levels deep. This is the requirement that the fix be
  depth-agnostic, and it fails under the negative control at the 5-deep wrapper path.
- **M3, two different fragments writing into the same outside container.** Both statuses
  present, in order, each with its own content. Reran fragment a alone and fragment b
  alone; both stayed correct. Delta probe: distinct paths `[0, 0, 0, 0]` and
  `[0, 0, 1, 0]`, one wrapper per fragment.

### Area 8: edge shapes

| ID | Scenario | Result |
|----|----------|--------|
| E2 | Status created outside a fragment, then `update()`d from inside one | PASS. New label shows, body kept, complete icon. Delta probe: create and both updates all at `[0, 0, 0]`, and no wrapper is created by an `update()` |
| E3 | `st.status` inside `st.form`, created by a fragment on the outside form | PASS. Status and the form's own text input and submit button all present. Still correct after submitting the form |
| E4 | The status `with` block contains another container | PASS. The keyed inner container is inside the status, contents in order `['e4 inside inner container', 'e4 second']` |
| E1 | Status stored in `st.session_state` and reused on a later run | See below. No crash, behavior unchanged by this fix, out of scope |

Extra edge shapes I probed at the delta level, all PASS and all failing under the
negative control: a status nested inside another status (both statuses correct),
`with outside:` followed by a bare `st.status(...)` rather than `outside.status(...)`,
`st.columns` inside the status, and an explicit `update()` mid-block followed by a
further write.

## Observation, not a defect: a status held across runs (E1)

A `StatusContainer` stored in `st.session_state` on run 1 and `update()`d on run 2
overwrites whatever node now sits at the stored path. In my app the run-2 markdown
"e1 reused from session state" was written to that slot first and the `update()` replaced
it, so the markdown disappeared. The app did not crash and no exception surfaced.

This is **pre-existing and unchanged by this fix**, and matches plan section 10.2, which
declares it out of scope. Evidence that the fix does not change it: delta probe E9 creates
a status, simulates a second run, and updates the held status. The create and the update
land on the same path, `[0, 0, 0]`, and **E9 passes identically under the negative
control**, so the message stream the frontend receives is byte-identical before and after
the fix for this shape. It is worth its own issue, not a blocker here.

## Regression suites

All judged on test-body assertions only, per instruction. Snapshot mismatches at teardown
are environmental and are not counted as failures.

| Suite | Result | Snapshot noise |
|-------|--------|----------------|
| `st_status_test.py` | **PASS**, 5 passed | 2 teardown errors, 28 mismatches across both themes, 0.6% to 4.9% |
| `st_fragment_basics_test.py` | **PASS**, 33 passed, 1 skipped (pre-existing unconditional skip) | 1 teardown error, `outside_container_transparent_wrapper`, 1.32% |
| `st_dialog_test.py` | **PASS**, 38 passed | 1 teardown error, `st_dialog-with_inline_error`, 0.83% |
| `st_fragments_nested_test.py` | **PASS**, 5 passed | none |
| `st_fragment_multiple_fragments_test.py` | **PASS**, 3 passed | none |
| `st_fragment_dynamic_containers_test.py` | **PASS**, 1 passed | none |
| `st_fragment_chat_response_test.py` | **PASS**, 1 passed | none |

`st_fragment_test.py` does not exist in this repo. I ran the four other fragment suites
above instead, which are the ones that touch containers and nesting.

The new test in the diff,
`st_fragment_basics_test.py::test_status_in_outside_container_keeps_contents`, passed.

Python unit tests:

| Command | Result |
|---------|--------|
| `pytest lib/tests/streamlit/elements lib/tests/streamlit/runtime lib/tests/streamlit/delta_generator_test.py lib/tests/streamlit/cursor_test.py` | **PASS**, 7434 passed, 10 skipped, 301 subtests passed |
| `pytest` on the 5 suites named in plan section 8 step 6 | **PASS**, 1018 passed, 8 subtests passed |
| `make python-types` (mypy and ty) | **PASS** |

## Notes on the fix and its tests

These are observations for the author, not defects.

1. **Bare mode works, but not the way the docstring implies.** In bare mode
   (`python app.py`, no script run context) `_block()` returns the *parent*
   DeltaGenerator, so `st.status(...)` returns a plain `DeltaGenerator`, not a
   `StatusContainer`. `_block_delta_path` on it returns `[]` and nothing raises, which
   matches the old behavior exactly. As a side effect `with st.status(...) as s:` binds
   `s = None` in bare mode, because `DeltaGenerator.__enter__` returns `None`. That is
   pre-existing and untouched by this change. Verified by running a bare script.

2. **The e2e coverage in the diff covers the two-`with` crash but not the single-`with`
   silent-corruption case.** The silent case has unit coverage
   (`test_single_with_block_update_targets_status_block_path`) and I confirmed it in a
   real browser (check F2), so I would not ask for another e2e scenario. Worth knowing
   that the e2e suite alone would not catch a regression of the silent case.

3. **`expect_no_exception(app)` in the new e2e test does not detect the JS crash.** It
   only looks for an `stException` element, and the crash unmounts the app instead of
   rendering one. The real regression signal in that test is the content and count
   assertions, which is what the plan says. Correct as written.

4. **The new unit test class covers 6 of the shapes I probed.** Baseline, the crash case,
   the silent case, two wrapper levels, `st.empty()`, and the sidebar. I additionally
   probed popover, expander, column, tab, bottom container, form, nested statuses,
   `with outside:` plus bare `st.status`, columns inside a status, and multiple and
   concurrent fragments. All pass, and all except the baseline fail under the negative
   control. No gap I would call a defect.

## What I could not test, and why

- **`st.spinner` in an outside container.** Plan section 5 documents this as a separate
  latent problem: a fragment's spinner is not redirected into the wrapper at all, which
  is a missing redirection rather than a stale stored path. Out of scope for this fix and
  it needs its own design decision, so I did not test it. It still deserves its own
  issue.
- **Visual snapshot regressions.** Ruled out as testable on this machine. The team lead
  proved that on clean `develop` with all changes stashed, all 28 `st_status` snapshots
  mismatch in both themes from font anti-aliasing. I did not regenerate any baseline and
  I judged no test on a snapshot comparison. A snapshot review still has to happen in CI.
- **`run_every` auto-rerunning fragments.** Not exercised. The rerun path they use is the
  same fragment rerun path covered by area 4, and the stored path does not depend on what
  triggered the rerun, so I judged the marginal value low against the flakiness of
  timing-driven tests.
- **Non-Chromium browsers.** Everything ran in headless Chromium. The bug is in the
  backend delta stream and the frontend visitor, neither of which is browser-specific.
- **Multi-page apps and `st.navigation`.** Not exercised. No reason to expect an
  interaction, but I am stating it rather than implying coverage.

## Artifacts

All under `work-tmp/qa-16281/`:

| File | What it is |
|------|-----------|
| `test-plan.md` | The QA test plan |
| `test_app.py` | The Streamlit QA app, scenario groups selected by the `group` query param |
| `qa_test.py` | The browser QA script, 41 checks |
| `repro_check.py` | Browser check of the exact repro from the issue |
| `delta_probe.py` | 27 delta-stream probes |
| `delta_probe_negative.py` | Negative control for the probes, patches the fix away at runtime |
| `old_behavior_repro.py` | Control app that patches the fix away, then runs the repro |
| `negative_control_check.py` | Browser check that the control app blanks and throws |
| `e2e-run.log`, `e2e-run-extra.log` | Raw E2E output |
| `core.png`, `types.png`, `rerun.png`, `normal.png`, `dialog.png`, `multi.png`, `edge.png` | Final state of each group |
| `repro.png` | The repro rendering correctly |
| `old-behavior-blank.png` | The blank page under the old behavior |

Reproduce the two halves:

```bash
# Backend structural checks, then the negative control
UV_FROZEN=1 PYTHONPATH=lib uv run python work-tmp/qa-16281/delta_probe.py
UV_FROZEN=1 PYTHONPATH=lib:work-tmp/qa-16281 uv run python work-tmp/qa-16281/delta_probe_negative.py

# Browser checks
UV_FROZEN=1 make debug work-tmp/qa-16281/test_app.py
STREAMLIT_APP_URL=http://localhost:3001 PYTHONPATH=. UV_FROZEN=1 \
  uv run python work-tmp/qa-16281/qa_test.py
```

I modified no source file, no test file, and no snapshot. I did not commit, push, or open
a PR, and I deleted nothing from `work-tmp/`.
