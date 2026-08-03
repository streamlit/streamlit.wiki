# Implementation plan: issue #16281

`st.status` created on a container outside a fragment corrupts the element tree

Branch: `bugfix/issue-16281-status-delta-path` (based on `develop` at `18f6ce450b`)
Phase: 2 (research and planning). No source file was changed while writing this plan.

---

## 1. Summary of the defect

`StatusContainer._create` predicts the delta path of the status block from the parent
cursor *before* it creates the block. Since 1.59.0, `DeltaGenerator._block` can redirect
the write into a layout-transparent wrapper block, which puts the status block one or
more levels deeper than the prediction. The status container stores the wrong path and
`update()` later re-sends the `expandable` block proto at that wrong path.

On the frontend, `AppRoot.addBlock` only inherits an existing node's children when the
new block type equals the old block type. The re-sent `expandable` block lands on the
`transparent` wrapper, the types differ, and the whole subtree is dropped. The next
element delta then targets a path whose parent no longer exists and
`SetNodeByDeltaPathVisitor` throws `Cannot set a node at a delta path`. The app goes
blank.

### Requirements the fix must satisfy

1. `StatusContainer._delta_path` must equal the delta path that `_block()` actually
   enqueued the `expandable` block to, for every write path.
2. The fix must be correct for any number of wrapper levels, not only one.
3. The fix must cover the **silent-corruption** case: one `with` block plus the implicit
   `update(state="complete")` from `__exit__`. There is no visible crash there, but the
   wrapper is still replaced and the element tree is still wrong.
4. The fix must be a no-op for the normal case (no fragment, or a container created
   inside the fragment). Existing status behavior and existing snapshots must not change.
5. The fix must not raise in bare mode, where `_block()` returns early without a cursor.

---

## 2. Verified findings

Each claim from the issue was re-checked against the code on this branch. Delta streams
below were produced by running a throwaway pytest file against
`tests.delta_generator_test_case.DeltaGeneratorTestCase` (created, run, then deleted).

| Claim | Verdict on current code | Evidence |
| --- | --- | --- |
| `StatusContainer._create` captures `delta_path` from `parent._active_dg._cursor` before `_block()` and assigns it after | Correct | `lib/streamlit/elements/lib/mutable_status_container.py:81-91` |
| `update()` bypasses the cursor and sets the stored path directly | Correct | `lib/streamlit/elements/lib/mutable_status_container.py:150-151,176` |
| `__exit__` calls `update(state="complete")` whenever the state is still `running`, so no explicit `update()` call is needed | Correct | `lib/streamlit/elements/lib/mutable_status_container.py:191-204` |
| A fragment write into an outside container is redirected through a `transparent` wrapper | Correct | `_needs_outside_wrapper` at `lib/streamlit/delta_generator.py:754-783`; `_get_or_create_outside_wrapper` at `lib/streamlit/delta_generator.py:786-861`; the redirection in `_block` at `lib/streamlit/delta_generator.py:621-629` |
| `AppRoot.addBlock` inherits children only when `existingNode.deltaBlock.type === block.type` | Correct | `frontend/lib/src/render-tree/AppRoot.ts:465-483` |
| The throw is in `SetNodeByDeltaPathVisitor.visitBlockNode` | Correct | `frontend/lib/src/render-tree/visitors/SetNodeByDeltaPathVisitor.ts:123-126` |
| The observed delta stream in the issue | Reproduced exactly | see 2.1 |

One statement in the issue draft needs a correction. The draft says "Fragment, status, one
`with` block plus a later `update()`: works". That row is misleading. Both the implicit
`update()` from `__exit__` and an explicit `update()` send the block proto to the same
wrong path, so both corrupt the tree. The reason no crash is visible is only that nothing
is written into the status *after* the misdirected delta. The draft's later paragraph says
this correctly; the table row is the loose part.

### 2.1 Reproduced delta stream

`st.title` + `outside = st.container()` + fragment calling `outside.status("query")` with
two separate `with` blocks:

```
[0, 0]           element=heading
[0, 1]           block=flex_container    <- the outside container
[0, 1, 0]        block=transparent       <- outside-write wrapper
[0, 1, 0, 0]     block=expandable        <- the status, inside the wrapper
[0, 1, 0, 0, 0]  element=code            <- first `with` write
[0, 1, 0]        block=expandable        <- BUG: re-emitted at the wrapper's path
[0, 1, 0, 0, 1]  element=text            <- the frontend throws here
```

Stored `_delta_path` was `[0, 1, 0]`. The path the block was actually written to was
`[0, 1, 0, 0]`.

### 2.2 The authoritative source of the block's real path

`DeltaGenerator._block` already computes the value we need
(`lib/streamlit/delta_generator.py:636`):

```python
block_delta_path = list(parent_cursor.delta_path)
...
block_cursor = parent_cursor.open_block()
...
_enqueue_add_block(block_delta_path, block_proto)
```

`parent_cursor.delta_path` is `make_delta_path(root_container, parent_path, index)`, that
is `[root_container, *parent_path, index]` (`lib/streamlit/cursor.py:27-33,152-156`).
`open_block()` returns a cursor whose `parent_path` is `(*parent_path, index)`
(`lib/streamlit/cursor.py:254-261` for `RunningCursor`, `lib/streamlit/cursor.py:316-325`
for `LockedCursor`), and whose `root_container` is unchanged.

Therefore, for the DeltaGenerator that `_block()` returns:

```
[cursor.root_container, *cursor.parent_path] == the delta path _block() enqueued
```

This identity is exact, not approximate, and it holds for both cursor types and for any
depth. It is also independent of how many wrappers `_block()` inserted, because it is read
back from the cursor `_block()` produced rather than predicted from the caller's cursor.

Checked cases, all with the same code shape, comparing the stored path against
`[cursor.root_container, *cursor.parent_path]`:

| Scenario | Stored path (wrong) | Real block path |
| --- | --- | --- |
| No fragment (baseline) | `[0, 1, 0]` | `[0, 1, 0]` (identical, fix is a no-op) |
| Fragment, `outside.status(...)` | `[0, 1, 0]` | `[0, 1, 0, 0]` |
| Fragment, `with outside:` then `st.status(...)` | `[0, 1, 0]` | `[0, 1, 0, 0]` |
| Outside container is `st.empty()` (locked wrapper cursor) | `[0, 1]` | `[0, 1, 0]` |
| Outside container is a column | `[0, 1, 1, 0]` | `[0, 1, 1, 0, 0]` |
| `st.sidebar.status(...)` from a fragment | `[1, 0]` | `[1, 0, 0]` |
| Bottom container `status(...)` from a fragment | `[3, 0]` | `[3, 0, 0]` |
| Two wrapper levels (parent fragment container inside an outside container, child fragment statuses into it) | `[0, 1, 0, 0, 0]` | `[0, 1, 0, 0, 0, 0]` |

The two-level case confirms requirement 2. Its full stream:

```
[0, 1]                 block=flex_container
[0, 1, 0]              block=transparent      <- wrapper for the parent fragment
[0, 1, 0, 0]           block=flex_container   <- container created by the parent fragment
[0, 1, 0, 0, 0]        block=transparent      <- wrapper for the child fragment
[0, 1, 0, 0, 0, 0]     block=expandable       <- the status
```

### 2.3 Wrapper depth is not bounded at one

`_needs_outside_wrapper` returns `False` when the target DG is already a descendant of a
wrapper registered for the *same* fragment (`lib/streamlit/delta_generator.py:777-783`).
That bounds nesting per fragment, not overall. With nested fragments, each fragment
registers its own wrappers, so a chain of wrappers can build up, as the two-level case
above shows. Any fix that adds a fixed number of indices to the predicted path is wrong.

---

## 3. The chosen fix

### 3.1 Add one derived property to `DeltaGenerator`

In `lib/streamlit/delta_generator.py`, next to the other cursor properties (after
`_is_top_level` at line 457-459):

```python
@property
def _block_delta_path(self) -> list[int]:
    """The delta path of the block that this DeltaGenerator represents.

    Only meaningful for a DeltaGenerator returned by `_block()`, whose cursor's
    `parent_path` is the block's own path. Elements that re-send their block proto
    later (`st.status`, `st.dialog`) must read the path from here after `_block()`
    returns. They cannot predict it from the parent cursor, because `_block()` may
    redirect the write into one or more layout-transparent wrapper blocks and place
    the block deeper than the parent cursor points to.
    """
    block_cursor = self._cursor
    if block_cursor is None:
        # No script run context (bare mode). `_block()` enqueued nothing, so there
        # is no path to report.
        return []
    return [block_cursor.root_container, *block_cursor.parent_path]
```

### 3.2 Use it in `StatusContainer._create`

Replace `lib/streamlit/elements/lib/mutable_status_container.py:81-91` with:

```python
status_container = cast(
    "StatusContainer",
    parent._block(block_proto=block_proto, dg_type=StatusContainer),
)

# Apply initial configuration. Read the delta path back from the created block
# rather than predicting it from the parent cursor: `_block` can redirect the
# write into a layout-transparent wrapper, which places the block deeper than
# the parent cursor points to (see issue #16281).
status_container._delta_path = status_container._block_delta_path
status_container._current_proto = block_proto
status_container._current_state = state
```

### 3.3 Use it in `Dialog._create`

Replace `lib/streamlit/elements/lib/dialog.py:150-159` with the same shape:

```python
dialog = cast("Dialog", parent._block(block_proto=block_proto, dg_type=Dialog))

# We store the delta path here, because in _update we enqueue a new proto message
# to update the open status. Without this, the dialog content is gone when the
# _update message is sent. Read it back from the created block, not from the
# parent cursor, so a redirected write records the block's real path.
dialog._delta_path = dialog._block_delta_path
dialog._current_proto = block_proto
```

### 3.4 Why this is correct

- It reads the path back from the object `_block()` built instead of guessing it, so it
  cannot disagree with what `_block()` enqueued. Section 2.2 proves the identity.
- It is depth-agnostic. Every wrapper level is already baked into the returned cursor's
  `parent_path`.
- It is cursor-type-agnostic. `RunningCursor.open_block` and `LockedCursor.open_block`
  both set `parent_path=(*parent_path, index)`, so the `st.empty()` outside-container case
  works without a special case.
- It is a no-op when no redirection happens. Verified: baseline stored path and computed
  path are byte-identical.
- Bare mode stays safe. When `_block()` returns early
  (`lib/streamlit/delta_generator.py:618-619`) the returned DG has no cursor, so the
  property returns `[]`, exactly what the current code produces.
- After the fix, the `update()` delta lands on the existing `expandable` node. The block
  types match, so `AppRoot.addBlock` inherits the children and the subtree survives. The
  crash and the silent corruption both disappear.

---

## 4. Alternatives considered and rejected

**Store the path as state on the DG inside `_block()`.** Add
`self._block_delta_path: list[int] | None = None` in `__init__` and set
`block_dg._block_delta_path = block_delta_path` in `_block()`. This is the most literal
reading of "the path `_block()` wrote to". Rejected because it adds mutable state to every
DeltaGenerator for two consumers, and it has to be threaded through `__deepcopy__`
(`lib/streamlit/delta_generator.py:413-422`), which fragment reruns rely on. The derived
property carries no state and cannot drift.

**Change `_block()` to return the path alongside the DG.** Rejected: `_block()` has many
call sites and none of the others need the path.

**Compute the path in each `_create` inline, without a shared property.** Rejected: it
duplicates a subtle cursor invariant in two files. One documented property keeps the
invariant in the module that owns cursors.

**A module-level private helper in `delta_generator.py`.** Rejected: `lib/AGENTS.md` says a
root-level name prefixed with `_` is private to its module, so importing it from
`mutable_status_container.py` would break that convention. A `_`-prefixed class member is
the normal way these two subclasses already reach into `DeltaGenerator`.

**Make the wrapper transparent to the delta path, the way the frontend `TransientNode` is
(`SetNodeByDeltaPathVisitor.visitTransientNode`, `.../SetNodeByDeltaPathVisitor.ts:61-83`).**
This would remove the whole class of stale-path problems. Rejected as far too large for a
bug fix: it changes the wire format meaning of every path under a wrapper and touches the
frontend visitors, `AppRoot`, and garbage collection.

**Keep the prediction and subtract the wrapper depth.** Rejected: wrapper depth is not
fixed (section 2.3) and the caller cannot know it.

**Frontend-only fix: let `AppRoot.addBlock` inherit children across differing block
types.** Rejected: it would paper over a wrong path, and the type check is deliberate. It
also guards dialog identity (`frontend/lib/src/render-tree/AppRoot.ts:471-481`).

---

## 5. Stored-delta-path audit

Every place in `lib/streamlit/` that keeps a delta path and later builds a `ForwardMsg`
with it. Command used:
`grep -rn "_delta_path\|delta_path\[:\]\|enqueue_message\|parent_path" lib/streamlit --include="*.py"`.

| Site | Verdict | Evidence |
| --- | --- | --- |
| `StatusContainer._create` / `.update()` | **Defective.** Predicts the path before `_block()`, re-sends the block proto at it. | `elements/lib/mutable_status_container.py:81-91`, `:150-151` |
| `Dialog._create` / `._update()` | **Latent defect, not reachable today.** Identical prediction bug, but `@st.dialog` always creates the dialog on `event_dg` (`elements/dialog_decorator.py:84`), which is top-level with `root_container == EVENT`. `_needs_outside_wrapper` returns `True` for a top-level DG only in `{SIDEBAR, BOTTOM}` (`delta_generator.py:770-771`), so no wrapper is ever inserted. Verified: the real `@st.dialog` path inside a fragment inside a `with outside:` block emits `[2, 0] block=dialog` and the stored path is correct. Fixing it anyway, because the pattern is identical and one line. | `elements/lib/dialog.py:150-159`, `:188` |
| `DeltaGenerator._enqueue` | Safe. Applies the redirection first (`:534-535`), then reads `dg._cursor.delta_path` at send time (`:568`). No stored path. | `delta_generator.py:534-570` |
| `DeltaGenerator._block` | Safe. Snapshots the path and enqueues in the same call, after the redirection. | `delta_generator.py:621-662` |
| `_get_or_create_outside_wrapper` / `OutsideContainerWrapper.creation_delta_path` | Safe. Stores the path it actually enqueued the wrapper block to, and `fragment.py:439` re-sends the wrapper at that same path on a fragment rerun. Correct by construction. | `delta_generator.py:826,847,851-860`; `runtime/fragment.py:439` |
| `st.spinner` | **Separate latent issue, out of scope.** `_transient` reads `self._active_dg._cursor` directly (`delta_generator.py:685`, `:465-470`) and never calls `_needs_outside_wrapper`, so a fragment's spinner in an outside container is not redirected. Verified: `with outside: with st.spinner(...)` from a fragment emits `new_transient` at `[0, 1, 0]`, the slot the wrapper would occupy, and no wrapper block is emitted at all. This is a *missing redirection*, not a stale stored path, and fixing it means deciding how transients and wrappers interact. Recommend filing a separate issue. | `elements/spinner.py:112-115`; `delta_generator.py:673-733` |
| `SkeletonPlaceholder` | Safe. Anchors on `self._dg`, the DG that `_enqueue` returned, so the redirection is already applied. | `elements/lib/skeleton_placeholder.py:144-151` |
| `st.toast` | Safe. Plain `_enqueue` on `event_dg`; no stored path. | `elements/toast.py` |
| `st.form`, `st.tabs`, `st.expander`, `st.popover`, `st.chat_message`, `st.empty`, `st.progress`, `bottom_container` | Safe. All go through `_block()` or `_enqueue()` and never store a path for later re-send. The only other `dg_type=` users of `_block` are `tabs` (`elements/layouts.py:1010`), `expander` (`:1340`), and `popover` (`:1717`), and none of them keep a `_delta_path`. | `elements/layouts.py` |

Net: `st.status` is the only user-reachable defect. `st.dialog` gets the same fix
defensively. `st.spinner` has a different, separate problem.

---

## 6. Scope decision on frontend changes

**No frontend change in this PR.**

The case for hardening: `SetNodeByDeltaPathVisitor.visitBlockNode` throws from
`AppRoot.addElement`, which runs while handling a `ForwardMsg`, not during a React render.
No error boundary catches it, so one malformed path destroys the entire app. Any future
backend defect, or any third party that enqueues a raw `ForwardMsg`, produces total loss
instead of a local glitch.

The case against, which wins here:

1. The backend owns delta paths. The frontend invariant is real, and the throw is the
   only reason this regression was diagnosable at all.
2. Making the visitor lenient trades a loud failure for a silent one. That is the exact
   failure mode this issue already shows in the single-`with` case, and it is worse: it
   would have hidden the regression for longer.
3. "Degrade instead of crash" is an unspecified design. Dropping the delta, synthesizing
   placeholder parents, and keeping the previous tree all have different visible results,
   and each needs its own tests and probably a user-visible error surface.
4. Relaxing the `addBlock` type check would break behavior it deliberately protects,
   including dialog identity (`frontend/lib/src/render-tree/AppRoot.ts:471-481`).

Recommendation: file a separate issue for a malformed-delta recovery strategy at the
`AppRoot` level, so it gets its own design and its own tests. Keep this PR to the backend
correctness fix. No proto change is needed either.

---

## 7. Files to create or modify

Modify:

1. `lib/streamlit/delta_generator.py` - add the `_block_delta_path` property.
2. `lib/streamlit/elements/lib/mutable_status_container.py` - read the path after
   `_block()`.
3. `lib/streamlit/elements/lib/dialog.py` - read the path after `_block()`.
4. `lib/tests/streamlit/delta_generator_test.py` - tests for the property.
5. `lib/tests/streamlit/elements/layouts_test.py` - regression tests for `st.status`.
6. `e2e_playwright/st_fragment_basics.py` - new scenario.
7. `e2e_playwright/st_fragment_basics_test.py` - new test for that scenario.

Create: none.

Delete: `work-tmp/status_outside_fragment_repro.py` and
`work-tmp/issue_draft_status_outside_fragment.md` stay in `work-tmp`, which is gitignored,
so nothing to clean up in the commit.

---

## 8. Ordered implementation steps

1. Add the `_block_delta_path` property to `DeltaGenerator`, after `_is_top_level`
   (`lib/streamlit/delta_generator.py:457-459`).
2. Add the property unit tests to `lib/tests/streamlit/delta_generator_test.py` and run
   them. They must fail nowhere; the property is new.
3. Add the failing regression tests for `st.status` to
   `lib/tests/streamlit/elements/layouts_test.py`. Confirm they fail on the unfixed code
   (red).
4. Change `StatusContainer._create` to read `status_container._block_delta_path`. Confirm
   the new tests pass (green).
5. Change `Dialog._create` the same way.
6. Run the existing suites that could regress:
   `uv run pytest lib/tests/streamlit/elements/layouts_test.py lib/tests/streamlit/delta_generator_test.py lib/tests/streamlit/elements/dialog_decorator_test.py lib/tests/streamlit/runtime/fragment_test.py lib/tests/streamlit/cursor_test.py`
7. Add the e2e scenario to `e2e_playwright/st_fragment_basics.py` at the end of the file,
   and the matching test to `e2e_playwright/st_fragment_basics_test.py`.
8. Run `make run-e2e-test st_fragment_basics.py`. Confirm the new test passes and no
   existing test in that file regresses. Note that the file has one snapshot test
   (`test_outside_container_transparent_wrapper`) that is scoped to the
   `visual_container` key, so appending a scenario at the end must not change it.
9. Run `make run-e2e-test st_status.py` to confirm the status snapshots are unchanged.
10. Reproduce the original bug manually with `make debug work-tmp/status_outside_fragment_repro.py`
    and confirm the app renders both writes with no console error. See the environment
    note in section 11 first.
11. Run `make check`.

---

## 9. Test strategy

### 9.1 `lib/tests/streamlit/delta_generator_test.py`

Add a test class next to `BlockCreationDeltaPathTest` (line 1371). Use the existing
`_message_queue(self)` helper (line 1366) and the `_enter_fragment` pattern from
`OutsideWrapperCreationTest` (line 1494).

| Test | Assertion |
| --- | --- |
| `_block_delta_path` equals the `add_block` message's `delta_path`, no fragment | For `st.container()`, the property equals the `delta_path` of the emitted `add_block` message. |
| `_block_delta_path` equals the `add_block` message's `delta_path` for a redirected write | Inside a fragment, `outside.container()` emits a `transparent` block then a `flex_container`. The property must equal the `flex_container` message's path, not the `transparent` one. |
| `_block_delta_path` is `[]` without a cursor | A `DeltaGenerator(root_container=None)` returns `[]`. This is the bare-mode guard. |
| `_block_delta_path` reflects a locked parent cursor | With `outside = st.empty()` and a fragment write, the property matches the emitted `add_block` path (the locked-wrapper case). |

### 9.2 `lib/tests/streamlit/elements/layouts_test.py`

Add a new class, `StatusContainerDeltaPathTest(DeltaGeneratorTestCase)`, after
`StatusContainerTest` (line 1322). It needs the `ThreadState`-based `_enter_fragment`
helper, so import `ThreadState` from
`streamlit.runtime.scriptrunner_utils.script_run_context` in that file.

The core assertion in every case is the same: the delta path of the **last** `add_block`
message whose block type is `expandable` must equal the delta path of the **first** such
message. That single check catches both the crash and the silent corruption, because both
come from `update()` targeting a different path from `_create()`.

| Test | Case it locks down |
| --- | --- |
| `test_update_targets_status_block_path_without_fragment` | Baseline. No fragment, one `with`. The fix must not change the path. Guards requirement 4. |
| `test_update_targets_status_block_path_for_outside_container_write` | The reported crash. Fragment, `outside.status(...)`, two separate `with` blocks. Also assert the second element's path starts with the status block's path, which is the property the frontend needs. |
| `test_single_with_block_update_targets_status_block_path` | **The silent-corruption case (requirement 3).** Fragment, `outside.status(...)`, exactly one `with` block, no explicit `update()`. `__exit__` still sends the update. Assert the update path equals the status block path and, as an anti-regression check, assert it is **not** the `transparent` wrapper's path. |
| `test_update_targets_status_block_path_with_two_wrapper_levels` | **Multi-level nesting (requirement 2).** Parent fragment creates a container inside an outside container; a child fragment calls `.status()` on it. Two `transparent` blocks appear in the stream. Assert the update path is 6 entries deep and equal to the status block's path. |
| `test_update_targets_status_block_path_for_empty_outside_container` | `outside = st.empty()`, which produces a `LockedCursor` wrapper. Covers the other cursor branch. |
| `test_update_targets_status_block_path_in_sidebar` | `st.sidebar.status(...)` from a fragment. Covers the top-level `SIDEBAR` branch of `_needs_outside_wrapper`. |

### 9.3 `lib/tests/streamlit/elements/dialog_decorator_test.py`

Add one test asserting that a dialog created through `@st.dialog` from inside a fragment
inside a `with outside_container:` block records `_delta_path` equal to the emitted
`add_block` path. This documents that the dialog path is currently unaffected and fails if
dialog creation ever moves off `event_dg`.

### 9.4 `e2e_playwright/st_fragment_basics.py` and `_test.py`

Append a scenario at the end of the app file. This file is where the other outside-write
scenarios live (added by #15598, #15620, #15623), and all its count assertions are scoped
to a keyed container, so appending is safe.

```python
# A fragment creating an st.status on an outside container, then opening that status
# twice with two separate `with` blocks. The status re-sends its own block proto on
# exit, which must land on the status block and not on the fragment's transparent
# wrapper (see issue #16281).
status_container_outside = st.container(key="status_container_outside")
with status_container_outside:
    st.markdown("status-outside header")


@st.fragment
def status_outside_fragment():
    st.button("rerun status outside", key="rerun_status_outside")
    status = status_container_outside.status("status outside", expanded=True)
    with status:
        st.markdown("status first write")
    with status:
        st.markdown("status second write")


status_outside_fragment()
with status_container_outside:
    st.markdown("status-outside footer")
```

The test must assert:

1. The header and footer markdowns are present and in order. Before the fix the app
   renders blank, so these assertions fail on the unfixed code.
2. Both `status first write` and `status second write` are inside the status expander
   (`get_expander(app, "status outside")`, from `e2e_playwright/shared/app_utils.py`).
3. `expect_no_exception(app)`. Note that `expect_no_exception` only checks for the
   `stException` element, so it does **not** by itself detect the JS crash. Assertions 1
   and 2 are the real regression signal, because the crash blanks the app.
4. After clicking `rerun status outside`, the same content is still present exactly once,
   and the header and footer keep their positions. This covers the fragment-rerun path,
   where the wrapper is re-created at its stored `creation_delta_path`.

No snapshot for this scenario. It adds no new visual behavior and a snapshot would only
add three baseline images to maintain.

### 9.5 Existing coverage that must keep passing

- `lib/tests/streamlit/elements/layouts_test.py::StatusContainerTest` (line 1322), the
  whole class, in particular `test_mutation_via_update` and
  `test_usage_with_context_manager`, which exercise `update()` in the non-fragment case.
- `lib/tests/streamlit/delta_generator_test.py`: `BlockCreationDeltaPathTest`,
  `NeedsOutsideWrapperTest`, `OutsideWrapperCreationTest`.
- `e2e_playwright/st_status_test.py`, all 14 status snapshots.
- `e2e_playwright/st_dialog_test.py`.

---

## 10. Open questions and risks

1. **`st.spinner` outside-write.** Confirmed broken and confirmed distinct (section 5).
   Decide whether to file it as its own issue during Phase 5. Recommendation: file it, do
   not fix it here.
2. **A status held across runs.** If a user stores a `StatusContainer` in
   `st.session_state` and calls `update()` on a later run, the stored path can be stale
   for reasons unrelated to wrappers. That behavior is unchanged by this fix and is out of
   scope.
3. **`_block_delta_path` is easy to misuse.** On a DG returned by `_enqueue()` (a
   `LockedCursor`), the same expression yields the *parent block's* path, not the element's.
   The docstring says so. If reviewers want a stronger guarantee, the stored-attribute
   variant from section 4 makes misuse impossible at the cost of extra state; note the
   trade-off in the PR description.
4. **e2e timing.** `st.status` sleeps 0.05 s in `_create` and again in `__exit__`
   (`mutable_status_container.py:99`, `:198`). The new scenario adds roughly 0.1 s per run
   of `st_fragment_basics.py`. Acceptable.
5. **Blank-page failure mode in CI.** If the new e2e test somehow does not fail on the
   unfixed code, the scenario is wrong. Phase 3 must confirm red before green by running
   the e2e test with the backend fix reverted.

---

## 11. Environment health

The dev environment was broken and is now usable, with two caveats. Read this before
Phase 3.

### 11.1 `uv` cannot re-lock: `mypy==2.3.0 has no publish time`

Any plain `uv run` or `uv sync` fails:

```
  x No solution found when resolving dependencies for split (markers:
  | python_full_version == '3.14.*' and sys_platform == 'win32'):
  +-> Because mypy==2.3.0 has no publish time and streamlit-dev:dev depends
      on mypy==2.3.0, we can conclude that streamlit-dev:dev's requirements
      are unsatisfiable.
```

The root `pyproject.toml:45` sets `exclude-newer = "24 hours"`, and uv filters out any
package whose index metadata carries no upload date. Dozens of packages hit this.

**Workaround, verified working:** never let uv re-lock. Use the committed lockfile.

```
uv sync --frozen --refresh          # one-time; this succeeded and populated .venv
UV_FROZEN=1 uv run pytest ...       # or: uv run --frozen ...
UV_FROZEN=1 make protobuf
UV_FROZEN=1 make check
```

`UV_FROZEN=1` is the form that works for `make` targets, because the Makefile calls
`uv run` without flags. Every `uv` command in Phase 3 should carry it. Do **not** run
`uv lock`; it will fail and this branch changes no dependency.

Note that `uv run` without `--frozen` inside `lib/` also tries to create a second
`lib/.venv`. Always run from the repo root. To run a specific test file from the root:

```
UV_FROZEN=1 uv run pytest lib/tests/streamlit/elements/layouts_test.py --rootdir=lib -c lib/pyproject.toml
```

### 11.2 Python protobufs were missing; now generated

`import streamlit` failed with
`ModuleNotFoundError: No module named 'streamlit.proto.RootContainer_pb2'`.
`UV_FROZEN=1 make protobuf` generated the Python protos, and
`UV_FROZEN=1 uv run python -c "import streamlit; print(streamlit.__version__)"` now prints
`1.60.0`. The generated files are gitignored.

### 11.3 Frontend protobuf generation still fails; it is not needed

`make protobuf` completes the Python half, then fails on the frontend half:

```
Generating proto.js with optimizations...
Failed to generate protobuf files: Error
    at runCommand (frontend/protobuf/scripts/generate-proto.js:63:11)
```

Cause: the script shells out to `yarn run --silent pbjs`, and yarn reports
`Couldn't find a script named "pbjs"` from `frontend/protobuf`. The binary exists at
`frontend/node_modules/.bin/pbjs`, so the workspace install is incomplete;
`yarn install` in `frontend/` should fix it.

**This does not block Phase 3.** `frontend/protobuf/proto.js` and `proto.d.ts` are already
present, include the `Transparent` block type, and this fix changes no `.proto` file.

### 11.4 What is confirmed working

- Python unit tests via `UV_FROZEN=1 uv run pytest ... --rootdir=lib -c lib/pyproject.toml`.
- Frontend unit tests: `cd frontend && yarn test lib/src/render-tree/AppRoot.test.ts --run`
  passed, 44 tests.
- `make debug` was **not** verified in this phase. It needs the frontend to build. If it
  fails, run `yarn install` in `frontend/` first, and prefix with `UV_FROZEN=1`.
