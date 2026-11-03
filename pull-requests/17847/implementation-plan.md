# Implementation plan: hide stale copies of content that moved up

Branch `fix/hide-stale-moved-up-copies` (based on `origin/develop` at `28ca9ca64c`, which already contains #17804). Research: [research.md](research.md). Related to #2820 (umbrella "ghost elements" report). Don't use "Closes".

## Bug summary and repro

During a rerun, the frontend applies each delta to the previous run's tree. When output disappears above some content, the run writes each element one slot higher. Until it reaches the next slot, that slot still holds the element's old copy. So the element the run just wrote shows twice, its current copy and the stale old copy right below it, until stale cleanup at the end of the run. Elements with an element ID are already deduplicated by key. This affects elements without an ID: markdown, text, images, metrics, captions, and so on.

Repro app: `work-tmp/debug/stale_dup_repro.py?scenario=<shift1|shift2|spinner|fragment|dividers>`. The probe is `work-tmp/debug/probe_stale_dups.py` (see Validation for the commands).

Baseline on develop (Chromium, toggle turned off):

| Scenario | Running samples with a duplicate |
|---|---|
| shift1 (task repro), 0.7 s | 4/4 (`Line 1`, then 2, 3, 4) |
| shift1, 0.1 s | 30/30 and 29/30 |
| shift2 | 4/4, two lines doubled at once |
| spinner | 4/4. The stale copy is the anchor of the spinner's `TransientNode` |
| fragment | 4/4, inside the fragment block |
| dividers (unchanged rerun) | 0. Nothing hides or moves, and that has to stay true |

## Root cause

- `SetNodeByDeltaPathVisitor` writes each delta into its slot and leaves later slots as they were. Stale nodes are only removed by `clearStaleNodes` after a successful run.
- `RenderNodeVisitor` renders every child. For elements without an ID it has no dedup, so the old copy of content that moved up renders next to the new copy.

## Fix (rule B)

Write time, in `AppRoot.applyDelta`'s `newElement` branch: record on the new `ElementNode` whether this write replaced different content. The occupant counts as the same content only if it is an `ElementNode`, or a `TransientNode` whose anchor is one, with the same non-empty `elementHash`. Use the occupant lookup that `canReuseElementPayload` already does. Don't inherit the flag from the occupant.

Render time, in `RenderNodeVisitor`: skip an `ElementNode` child, or a `TransientNode` child's anchor, when all of these hold:

1. its `scriptRunId` differs from the parent block's `scriptRunId` (it's stale relative to its parent);
2. the previous entry in `children`, unwrapped if it is a `TransientNode`, is an `ElementNode` that:
   - has `scriptRunId === block.scriptRunId`,
   - has the flag set,
   - has the same non-empty `elementHash`;
3. it has no element ID.

A skipped entry still advances the positional index. "Previous sibling" always comes from `children[index - 1]`, never from a retained entry.

Why the flag matters: without it (rule A), an unchanged rerun with two identical adjacent elements, such as `st.write("")` pairs or consecutive dividers, hides the second stale copy until the run rewrites it. With slow work between the two, the page jumps on every rerun. With B, an unchanged rewrite never sets the flag, so unchanged reruns never hide anything. Simulation: on unchanged divider and spacer pages, A adds 10 churn and B adds 0. On random edits, A is worse than develop (4802 vs 3003) and B is better (2684).

Known limits, to document in code and in the PR description and not solve:

- **Shift by one slot only.** When two or more elements disappear above, the moved copy isn't adjacent and still shows, as on develop. Window rules fix shift2 and shift3, but they hide copies the run re-emits in place (`[A,B,X]→[X,B,X]`) and aren't better than B on random edits, so they're not proportionate.
- **Interrupted runs.** Right after an interrupted run, the next run's rewrite of an already-moved slot is "unchanged", so the duplicate shows as it does on develop. That misses a hide but isn't a regression.
- **Repeated content inside a shift.** In `[H,D,D,A]→[D,D,A]` one `D` duplicate still shows (missed hide, as on develop). In `[A,D]→[D,D]`, the old `D` can hide until the run rewrites it (simulation: 1 churn for both A and B).
- **Blocks are out of scope.** Containers and columns have no `elementHash`.

## Existing patterns to follow

- Keyed-block dedup in `RenderNodeVisitor.visitBlockNode` (`RenderNodeVisitor.tsx:92-106`): `this.index += 1` comes before the dedup `return null`, so later unkeyed keys stay the same. Follow it exactly.
- `visitRetainedElement` doesn't advance `index`. Leave it alone.
- `canReuseElementPayload` (`AppRoot.ts:54-67`) is a small module-level predicate with a doc comment. Add the new helper next to it in the same style.
- The file's comment style: `//` blocks that explain why, and short JSDoc on helpers. Comments describe current behavior only.
- `canReuseElementPayload` must keep treating a `TransientNode` occupant as "no reuse". Only the new flag unwraps the transient.

## Files to modify

| File | Change |
|---|---|
| `frontend/lib/src/render-tree/ElementNode.ts` | New `readonly replacedDifferentContent: boolean` field and 7th constructor param `replacedDifferentContent = false` |
| `frontend/lib/src/render-tree/AppRoot.ts` | New `replacesDifferentContent(existingNode, elementHash)` helper. `addElement` takes a trailing `replacedDifferentContent = false` and passes it to `new ElementNode(...)` |
| `frontend/lib/src/components/core/Block/RenderNodeVisitor.tsx` | Value imports of `ElementNode`/`TransientNode`, a `previousSibling` field, a `visitChild` helper used by both loops, and the `isStaleCopyOfPreviousSibling` check in `visitElementNode` |
| `frontend/lib/src/render-tree/test-utils.ts` | `text(textArg, scriptRunId, elementHash, replacedDifferentContent = false)` |
| `frontend/lib/src/components/core/Block/RenderNodeVisitor.test.tsx` | New `describe` block (see Tests) |
| `frontend/lib/src/render-tree/AppRoot.test.ts` | Flag tests in the `element hash-based payload reuse` section |
| `e2e_playwright/appnode_hierarchy.py` / `appnode_hierarchy_test.py` | Two scenarios at the end of the selectbox list, and two tests |
| `.claude/skills/understanding-streamlit-architecture/references/frontend.md` | One sentence on render dedup (optional, small) |

`new ElementNode(` construction sites (grep), all checked:

- `AppRoot.ts:131`, the loading or skeleton wait element: default `false`, no change.
- `AppRoot.ts:426` in `addElement`: pass the flag.
- `AppRoot.ts:527`, the elements inside a transient: default `false`. They live in `TransientNode.transientNodes`, are rendered by fresh visitors, and are never anyone's previous sibling.
- `test-utils.ts:44` `text()`: new optional param. `test-utils.ts:70` `textInput()`: default, no change.
- Test files: `AppView.test.tsx`, `Block.test.tsx`, `ElementNodeRenderer.test.tsx`, `utils.test.ts`, `Markdown.test.tsx`, `elementRetention.test.ts`, `ClearStaleNodeVisitor.test.ts`, `DebugVisitor.test.ts`, `FilterMainScriptElementsVisitor.test.ts`. They all pass 6 or fewer args, so they get the default `false`, and behavior doesn't change.
- No visitor clones `ElementNode`s, so surviving nodes keep their flag. That's harmless: the render rule requires `prev.scriptRunId === block.scriptRunId`, so a flag left over from an earlier run never fires.
- `DebugVisitor` output isn't part of the change. Don't add the flag there unless a test needs it.

The agent snapshot (`lib/streamlit/runtime/agent/tree.py`), `children`, delta paths, and stale cleanup are unchanged.

## Implementation steps

1. **ElementNode** (`ElementNode.ts`): after `elementHash`, add:
   ```ts
   // Whether the write that created this node replaced different content in
   // its slot. RenderNodeVisitor uses it to tell content that moved up from
   // an unchanged rewrite.
   public readonly replacedDifferentContent: boolean
   ```
   Constructor: append `replacedDifferentContent = false` and assign it.

2. **AppRoot** (`AppRoot.ts`):
   - Add below `canReuseElementPayload`:
     ```ts
     /**
      * Whether a new element puts different content into its slot than the
      * node it replaces. A spinner's transient node counts as the node it wraps.
      */
     function replacesDifferentContent(
       existingNode: AppNode | undefined,
       elementHash: string | undefined
     ): boolean {
       const occupant =
         existingNode instanceof TransientNode ? existingNode.anchor : existingNode
       return !(
         Boolean(elementHash) &&
         occupant instanceof ElementNode &&
         occupant.elementHash === elementHash
       )
     }
     ```
   - In `applyDelta` `newElement`, pass `replacesDifferentContent(existingNode, elementHash)` as the new last argument to `addElement`.
   - `addElement` gets a trailing `replacedDifferentContent = false` and forwards it.
   - `TransientNode`, `ElementNode`, and `AppNode` are already imported there.

3. **RenderNodeVisitor** (`RenderNodeVisitor.tsx`):
   - Imports: `import { type BlockNode, ElementNode, TransientNode } from "~lib/AppNode"` and `import type { AppNode } from "~lib/AppNode"`, or merge them into one import with inline `type`. `Block/utils.ts` already value-imports `BlockNode` from `~lib/AppNode`, so there's no cycle risk.
   - Field: `private previousSibling?: AppNode`. It is the `children` entry before the one being visited. A TransientNode's anchor is visited with `this`, so it sees the same previous sibling.
   - Helper:
     ```ts
     private visitChild(children: AppNode[], index: number): void {
       this.previousSibling = children[index - 1]
       children[index].accept(this)
     }
     ```
     Use it in both loops of `collectReactElements`: `children.forEach((_, index) => visitor.visitChild(children, index))`, and `visitor.visitChild(children, index)` in the retained loop. Retained entries never set `previousSibling`.
   - In `visitElementNode`, after the existing ID dedup `if` and before `renderedKeySet.add`:
     ```ts
     // When output above disappears, the rerun writes each element one slot
     // higher, and until it reaches the next slot, that slot still holds the
     // element's old copy. Skip that stale copy so the element doesn't show
     // twice. Only a shift by one slot is covered; elements with an ID are
     // already deduplicated by key above.
     if (this.isStaleCopyOfPreviousSibling(node)) {
       return null
     }
     ```
   - Predicate (private method, cheap checks first, `getElementId` last):
     ```ts
     /**
      * Whether `node` is the stale old copy of the content that the parent's
      * latest run just moved into the previous slot.
      */
     private isStaleCopyOfPreviousSibling(node: ElementNode): boolean {
       const { scriptRunId } = this.props.node
       const previous =
         this.previousSibling instanceof TransientNode
           ? this.previousSibling.anchor
           : this.previousSibling
       return (
         node.scriptRunId !== scriptRunId &&
         previous instanceof ElementNode &&
         previous.scriptRunId === scriptRunId &&
         previous.replacedDifferentContent &&
         Boolean(node.elementHash) &&
         previous.elementHash === node.elementHash &&
         getElementId(node.element) === undefined
       )
     }
     ```
     `this.index += 1` already runs before both `return null`s, so later keys stay the same.
   - Update the class JSDoc sentence ("tracks rendered element and block IDs so a rerun cannot mount the same widget or keyed container twice"). Add that it also skips the stale copy of content that moved up one slot.
   - Unwrapping a `TransientNode` previous sibling is a one-line ternary. It covers `with st.spinner(): st.markdown(...)` in a shift and can't hide anything wrongly, so include it.

4. **test-utils**: add the `replacedDifferentContent = false` param to `text()` and pass it through.

5. **Docs** (optional): in `references/frontend.md` under "Rendering uses `RenderNodeVisitor`", add one sentence. It skips later copies of already-rendered IDs, and a stale element without an ID that repeats the content (`elementHash`) the parent's run just moved into the previous slot. Add `replacedDifferentContent` to the ElementNode bullet.

## Test strategy

### `RenderNodeVisitor.test.tsx`: new `describe("stale copies of content that moved up")`

Helpers in the block:

```ts
const RUN = "run_2"; const OLD = "run_1"
const current = (body: string, moved = true) => text(body, RUN, `h-${body}`, moved)
const stale = (body: string) => text(body, OLD, `h-${body}`)
const keysOf = (b: BlockNode) => RenderNodeVisitor.collectReactElements(createMockProps(b)).map(e => e.key)
const bodiesOf = (b: BlockNode) => ...map(e => (e.props as { node: ElementNode }).node.element.text?.body)
```

Cases:

1. **Skips a stale copy right after its moved copy and keeps later keys.**
   - `block([current("L1"), stale("L1"), stale("L2")], RUN)` gives keys `["0", "2"]` and bodies `["L1", "L2"]`.
2. **`it.each`, not skipped:**
   - the previous sibling is stale too: `block([stale("X"), stale("X")], RUN)`;
   - the hashes differ;
   - the child hash is empty or undefined;
   - the previous hash is empty;
   - the child has an element ID: two `textInput`s with different IDs and the same hash, with `elementHash` passed;
   - the previous sibling lacks the flag: `current("D", false), stale("D")`, an unchanged rerun of adjacent identical elements;
   - the child is current (both written this run, for example two identical writes in a row);
   - the previous sibling is a block.

   Each renders all children.
3. **Repeated identical elements further down still render.**
   - `block([current("D"), stale("A"), stale("D"), stale("B"), stale("D")], RUN)` gives all 5 keys. Only the adjacent copy could be skipped.
4. **Fragment run.**
   - A fragment-container block whose `scriptRunId` is `"fragment_run"`, with children `[text("L1", "fragment_run", "h-L1", true), text("L1", "full_run", "h-L1")]`, skips the stale copy.
   - A main-like block whose `scriptRunId` is `"fragment_run"` and whose element children are all from `"full_run"` skips nothing.
5. **Spinner anchor.**
   - `block([current("L1"), new TransientNode(RUN, stale("L1"), [text("spinner", RUN)]), stale("L2")], RUN)` renders the spinner (key `transient-0`) but not the anchor. Keys are `["0", "transient-0", "2"]`.
   - The previous sibling is a transient with a current, flagged anchor: `block([new TransientNode(RUN, current("L1"), [text("spinner", RUN)]), stale("L1")], RUN)` skips index 1.
6. **Retained entry in between.**
   - A `BlockNode` with children `[current("L1"), stale("L1"), stale("L2")]`, scriptRunId `RUN`, and `retained: [{ node: textInput(...), id, before: 1 }]`.
   - The retained entry renders between them, and the stale `L1` is still skipped (its previous sibling is `children[0]`).
   - Keys are `["0", retainedId, "2"]`.
7. **Sequence through AppRoot.**
   - Build `new AppRoot(FAKE_SCRIPT_HASH, new BlockNode(FAKE_SCRIPT_HASH, [main, sidebar, event, bottom]))`, following the `ROOT` pattern in `AppRoot.test.ts`.
   - Apply run 1: `[0,0]=Header`, `[0,1..3]=L1..L3`, each with hash `h-<body>`. Then `clearStaleNodes("run_1")`.
   - Run 2 writes `[0,0]=L1`, `[0,1]=L2`, `[0,2]=L3`. After each delta, `collectReactElements` on `root.main` gives:
     - after `L1`: bodies `[L1, L2, L3]`, keys `["0","2","3"]`;
     - after `L2`: bodies `[L1, L2, L3]`, keys `["0","1","3"]`;
     - after `L3`: bodies `[L1, L2, L3]`, keys `["0","1","2"]`;
     - after `clearStaleNodes("run_2")`: keys `["0","1","2"]`.
   - Run 3 is an unchanged rerun of a page with an adjacent identical pair (`[S, S, X]`). After every delta, nothing is skipped.
   - Use `makeProto(DeltaProto, { newElement: { text: { body } } })` and `forwardMsgMetadata([0, i])` from test-utils.

### `AppRoot.test.ts`: in `element hash-based payload reuse`

- The flag is `true` when the slot was empty, when the hash differs, when the occupant is a block, and when the delta has no hash.
- The flag is `false` when the occupant has the same hash. Reuse the existing two-delta setup and assert `node2.replacedDifferentContent === false`.
- A transient occupant whose anchor has the same hash gives `false`. Use `addTransient` at the slot, then the same-hash `newElement`; assert through `GetNodeByDeltaPathVisitor` on the resulting node, or its anchor if it's still wrapped. Also assert `canReuse` still doesn't reuse the payload (`node.element !== anchor.element`).
- A transient occupant whose anchor has a different hash gives `true`.

### E2E: `e2e_playwright/appnode_hierarchy.py` and `appnode_hierarchy_test.py`

This app's tests already guard "no stale duplicates". Append two options at the **end** of the `Choose scenario` list, after `chat_transient_spinner`, and add their `elif` branches at the end. The only snapshot in the file is `long_compute` (main block with the selectbox closed), and new options don't change it.

App:

```python
def render_moved_up_content() -> None:
    show_header = st.toggle(
        "Show moved-up header", value=True, key="moved_up_show_header"
    )
    if show_header:
        st.markdown("moved-up header")
    for i in range(1, 4):
        st.markdown(f"moved-up line {i}")
        # Sleep only after hiding the header, so the test can check each line
        # while the run is still writing them one slot higher.
        if not show_header:
            time.sleep(1)


def render_repeated_dividers() -> None:
    st.button("Rerun repeated dividers")
    with st.container(key="repeated_dividers"):
        for i in range(1, 3):
            st.markdown(f"repeated section {i}")
            st.divider()
            st.write("")
            # The sleep sits between two identical spacers, and the sections
            # repeat the same dividers further down.
            time.sleep(1)
            st.write("")
            st.divider()
```

Update the module docstring bullet list: "Hide output above other content during a rerun" and "Rerun a page with repeated identical elements".

Tests:

- `test_moved_up_content_shows_each_line_once_while_running`:
  1. `_select_mode(app, "moved_up_content")`, then expect `moved-up header` visible.
  2. `get_toggle(app, "Show moved-up header").locator("label").click()`. This follows `element_retention_test.py`; don't use `click_toggle`, which waits for the run to end.
  3. For `i in 1..3`:
     - Checkpoint (auto-wait):
       ```python
       fresh = app.get_by_test_id("stElementContainer").filter(has_text=f"moved-up line {i}").and_(app.locator("[data-stale='false']"))
       expect(fresh).to_have_count(1)
       ```
       This resolves once the run writes line `i` into its new slot. The app then sleeps 1 s.
     - Immediate check in that window:
       ```python
       expect(app.get_by_test_id("stMarkdown").filter(has_text=f"moved-up line {i}")).to_have_count(1, timeout=1)
       ```
       Use `timeout=1`, the existing pattern in this file. A retrying check would also pass on develop once cleanup removes the copy at the end of the run.
     - Prove the check ran mid-run:
       ```python
       expect(app.get_by_test_id("stApp")).to_have_attribute("data-test-script-state", "running", timeout=1)
       ```
       The state can't go back to `running` without a new rerun.
  4. `wait_for_app_run(app)`.
  5. Expect `moved-up header` to have count 0, each line count 1, and `[data-stale='true']` count 0.
  6. On develop, step 3's immediate check sees 2 copies, so the test fails.

- `test_repeated_dividers_stay_visible_during_unchanged_rerun` (must not happen):
  1. `_select_mode(app, "repeated_dividers")`.
  2. Set `containers = get_element_by_key(app, "repeated_dividers").get_by_test_id("stElementContainer")` and expect count 10.
  3. Click `Rerun repeated dividers` with `get_button(...).click()`, no run wait.
  4. Section 1 checkpoint:
     ```python
     expect(containers.and_(app.locator("[data-stale='false']"))).to_have_count(3)
     ```
     That's section 1's markdown, divider, and first spacer rewritten, with the app sleeping between the spacers. Then `expect(containers).to_have_count(10, timeout=1)` and the `running` attribute check.
  5. Section 2 checkpoint: the fresh count reaches `8`, then the same two immediate checks.
  6. `wait_for_app_run(app)`, then count 10 and no stale.
  7. This catches:
     - rule A (the second spacer hidden during the sleep, count 9);
     - a "match any current element" rule (later dividers and spacers hidden);
     - any skip that misses the flag.

Timing: every checkpoint waits on DOM state with auto-wait. Each immediate check lands inside a 1 s sleep that starts with the write that satisfied the checkpoint, and the `running` check proves it. No fixed `wait_for_timeout`.

### What runs where

- Unit tests cover the rule, keys, flag, fragments, spinners, retained entries, and the AppRoot sequence.
- E2E covers the user-visible path (toggle, then moved-up lines during the run) and the no-regression case.
- The spinner, shift2, and fragment scenarios are checked with the `make debug` probe. They're covered at unit level, and adding more slow E2E cases isn't proportionate.

## Validation

Use this PATH prefix for make targets: `<node-24-bin>:<uv-bin>:<wt>/.venv/bin:/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin`.

1. Targeted vitest runs: `RenderNodeVisitor.test.tsx`, `AppRoot.test.ts`, `ElementNode`-related and `Block` tests.
2. `make check`, and the full `make frontend-tests`. Lazy-import tests can time out under load; rerun them individually if they do.
3. `make frontend-fast`, then:
   - `make run-e2e-test appnode_hierarchy_test.py`. Confirm the new moved-up test fails with the fix stashed via a WIP commit or revert, and passes with it.
   - Regression set, with bare names: `st_markdown_test.py st_empty_test.py st_write_stream_test.py st_spinner_test.py st_status_test.py st_fragment_*_test.py st_tabs_test.py st_expander_test.py st_form_test.py st_chat_message_test.py st_columns_test.py st_container_test.py element_retention_test.py`.
   - Local macOS "Missing snapshot" teardown errors aren't failures. The fragment-run-every flake is #16708.
4. `make debug work-tmp/debug/stale_dup_repro.py` (read the printed port), then:
   - `STREAMLIT_APP_URL=http://localhost:<port> PYTHONPATH=. uv run python work-tmp/debug/probe_stale_dups.py <scenario> 0.7`, and `shift1` at `0.1`.
   - Expected results:
     - shift1, spinner, fragment: 0 running samples with a duplicate;
     - shift2: still doubled, as on develop (document it);
     - dividers: 0 rows hidden or moved.
   - Also try `st.empty` streaming (a `ph.markdown` loop) and `st.write_stream` by hand, and expect no flicker.
   - Record the before and after numbers for the PR description.

## Phase 4 QA

Warranted. The change affects what every app shows during reruns: elements hiding during a run, layout stability, spinners, fragments, chat, `st.empty` streaming, and `st.write_stream`.

## PR

- Draft PR against `develop` titled `[fix] Hide stale copies of content that moved up`, with labels `impact:users` and `change:bugfix`.
- Description:
  - the rule, including the flag and why rule A wasn't enough;
  - the shift-by-one limit, interrupted runs, and that blocks are out of scope;
  - the before and after repro numbers;
  - "Related to #2820".
