# Research: stale copies of content that moved up during a rerun

Branch `fix/hide-stale-moved-up-copies` at `28ca9ca64c` (= `origin/develop`, includes #17804).

## Verdict

**Feasible, frontend-only.** Reproduced on develop: every sample taken while the run was in progress showed the just-written line twice.

## Reusable scripts

- App: `work-tmp/debug/stale_dup_repro.py`. Pick the scenario with `?scenario=`:
  - `shift1`: the task repro
  - `shift2`: two conditional lines above
  - `spinner`: shift1 with each sleep inside `st.spinner`
  - `fragment`: shift1 inside `@st.fragment`, plus an identical "Line 4" in main
  - `dividers`: unchanged rerun of 5 × (markdown, `st.divider()`, `st.write("")`, `st.write("")`) with 0.6 s sleeps
- Probe: `work-tmp/debug/probe_stale_dups.py SCENARIO [INTERVAL_S]`. It loads the app, waits for the run to finish, clicks the first toggle, and samples `stMain` element containers until the run ends. For each container it records kind, text, `data-stale`, computed opacity, and top/height. Visibility is based on `display`/`visibility`, so zero-height spacers count. It prints one line per sample plus a summary, and writes JSON to `work-tmp/debug/probe_<scenario>_<interval>.json`.
- Simulation: `work-tmp/debug/simulate_stale_rules.py` (offline comparison of the rules, see below).

Commands, run from the worktree root:

```
env PATH=<node-24-bin>:<uv-bin>:<wt>/.venv/bin:/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin make debug work-tmp/debug/stale_dup_repro.py
STREAMLIT_APP_URL=http://localhost:<printed port> PYTHONPATH=. uv run python work-tmp/debug/probe_stale_dups.py shift1 0.7
uv run python work-tmp/debug/simulate_stale_rules.py
```

## Baseline on develop (Chromium, headless)

`*` marks a stale copy. Visible rows are listed in DOM order.

| Scenario | Interval | Running samples with a duplicate | Notes |
|---|---|---|---|
| shift1 | 0.7 s | 4/4 | `Line 1`→`Line 2`→`Line 3`→`Line 4` doubled in turn: one current copy plus one stale copy, at opacity 0.97 → 0.47 → 0.33 |
| shift1 | 0.1 s | 30/30 (and 29/30 on a second run) | duplicate present in every running sample |
| shift2 | 0.7 s | 4/4 | two lines doubled from the second sample on, e.g. `L1 \| L2 \| L1* \| L2* \| L3* \| L4*` |
| spinner | 0.7 s | 4/4 | `L1 \| spinner \| L1*`: the stale copy is the **anchor of the TransientNode** at the next slot |
| fragment | 0.7 s | 4/4 inside the fragment block | same artifact during a fragment-only run; the main-block "Line 4" is never stale |
| dividers (unchanged) | 0.7 s | 0 | 5 dividers and 10 empty spacers stay visible, 0 rows move vs baseline |

## Assumptions checked

1. **A hash is set on every delta. Confirmed.**
   - `ScriptRunContext.enqueue` calls `populate_hash_if_needed(msg)` for every message (`lib/streamlit/runtime/scriptrunner_utils/script_run_context.py:366`).
   - That function hashes every type except `ref_hash` and `initialize`, with `metadata` cleared (`lib/streamlit/runtime/forward_msg_cache.py:36-50`).
   - `global.minCachedMessageSize` (default 10 kB, `config.py:473-478`) only gates `metadata.cacheable`, not the hash (`forward_msg_cache.py:62-66`).
   - `storeCachedForwardMessagesInMemory` doesn't exist in this tree.
   - New transient messages (spinner) are hashed too, but `AppRoot.addTransient` doesn't store a hash on their ElementNodes.
2. **Delta path and position don't affect the hash. Confirmed.**
   - `delta_path`, `active_script_hash`, and `agent_props` all live in `ForwardMsgMetadata` (`proto/streamlit/proto/ForwardMsg.proto:186-206`), which is cleared before hashing.
   - `Delta.fragment_id` *is* hashed. `enqueue_message` sets it before `ctx.enqueue` (`script_run_context.py:544-547`). It is the same for every element of one fragment in both full and fragment runs, so siblings still match.
   - Queue composition replaces whole messages, and each keeps its own hash (`forward_msg_queue.py:214-252`).
3. **Frontend plumbing. Confirmed.**
   - `App.handleMessage` passes `msgProto.hash` to `handleDeltaMsg` (`frontend/app/src/App.tsx:1141-1145`), which calls `AppRoot.applyDelta` (`App.tsx:2236-2249`).
   - `addElement` stores the hash as `ElementNode.elementHash` (`frontend/lib/src/render-tree/AppRoot.ts:419-433`, `ElementNode.ts:41,57`).
4. **Cached messages keep the hash. Confirmed.**
   - A backend reference message has an empty `hash` (`forward_msg_cache.py:96-100`).
   - The frontend cache stores the full encoded original, whose `hash` is set (`frontend/connection/src/ForwardMessageCache.ts:165-190`). It resolves by decoding that original and copying in the reference's metadata (`ForwardMessageCache.ts:123-145,215`), so `msgProto.hash` is the content hash.
5. **Block `scriptRunId`. Confirmed.**
   - `SetNodeByDeltaPathVisitor.visitBlockNode` rebuilds every block on the path with the writing run's ID (`SetNodeByDeltaPathVisitor.ts:172-180`).
   - `ClearStaleNodeVisitor` rebuilds a block with the current ID only when its children changed (`ClearStaleNodeVisitor.ts:131-149`), so an untouched block keeps the run that last wrote into it.
   - After a successful full run, every surviving node carries that run's ID, because the full-run branch drops blocks and elements with any other ID (`ClearStaleNodeVisitor.ts:73-78,186`). So nothing is "stale relative to its parent" at rest, and the rule only hides things mid-run.
   - Toasts are never cleared (`:166-168`). Hiding one is harmless: `Toast.tsx:129` has no unmount cleanup.
6. **Fragments. Confirmed.**
   - The fragment `newSession` carries a fresh `script_run_id` (`app_session.py:1180`), and the frontend stores it (`App.tsx:1633-1638`).
   - A fragment always renders inside its own block: `st.container()`, or a pre-allocated container (`lib/streamlit/runtime/fragment.py:766-783`). Writes to outside containers go through wrapper blocks.
   - So during and after a fragment run, main holds the fragment ID while its other children hold older IDs. The fragment's elements are never main-level ElementNode siblings, so the "previous sibling is current" condition can't fire there (verified by the `fragment` scenario).
7. **Interrupted runs and exceptions.**
   - `clearStaleNodes` runs only for `FINISHED_SUCCESSFULLY` / `FINISHED_FRAGMENT_RUN_SUCCESSFULLY` (`App.tsx:2087-2106`). It is skipped for `FINISHED_EARLY_FOR_RERUN` and `FINISHED_WITH_COMPILE_ERROR`.
   - Uncaught runtime exceptions end with `SCRIPT_STOPPED_WITH_SUCCESS` (`app_session.py:1071-1079`), so cleanup runs.
   - After an interrupted run, nodes from two older runs can sit after the frontier. The rule still compares each child only against the parent's ID, so it behaves the same.
8. **Batching. Each ForwardMsg is its own WebSocket frame** (`starlette_websocket.py:363-383`), dispatched one at a time (`frontend/connection/src/WebsocketConnection.tsx:863-890`). Each frame triggers one functional `setState` (`App.tsx:2242`) under `createRoot` (`frontend/app/src/index.tsx:39`). React 18 batches updates that land before its scheduled render, but that isn't guaranteed. So an intermediate tree between two back-to-back deltas can render, and occasionally paint, for about one frame. With a sleep between two writes, the intermediate tree is visible for the whole sleep.
9. **TransientNode anchors.**
   - A spinner delta at slot k+1 lands on the stale copy there. `SetNodeByDeltaPathVisitor.visitElementNode` wraps it as `TransientNode(anchor = stale copy)` (`SetNodeByDeltaPathVisitor.ts:58-66`).
   - `RenderNodeVisitor.visitTransientNode` renders the transient elements with fresh visitors, then visits the anchor with `this` (`RenderNodeVisitor.tsx:118-138`). If prev/parent tracking happens per `children` entry, the anchor gets the same check as a plain child.
   - **Recommendation: apply the rule to a TransientNode's anchor too.** In the spinner scenario the duplicate is the anchor.
   - `GetNodeByDeltaPathVisitor` returns the TransientNode itself for a slot path, not its anchor (`GetNodeByDeltaPathVisitor.ts:41-48`). So a write over a transient never counts as "same content".
   - Optional: if the previous sibling is a `TransientNode` whose anchor is a current ElementNode (writes inside `with st.spinner():`), unwrap it. That case is rarer. Leaving it out only misses some hides; it can't hide anything wrongly.
10. **Retained entries (#17804).**
    - `collectReactElements` interleaves `retained` with a separate loop over `children` (`RenderNodeVisitor.tsx:183-212`).
    - `visitRetainedElement` doesn't advance `index` (`:219-226`). Retained entries always have an element ID, so the new rule never applies to them.
    - The new rule must take "previous sibling" from `children[index - 1]` in both loops, never from the last visited entry.
    - A skipped child must still do `this.index += 1`, like the keyed-block dedup (`:92-106`).
11. **Other `children` consumers.**
    - `assignDividerColor` walks all elements, stale ones included (`Block/utils.ts:132-160`), so skipping at render time doesn't change heading divider colors.
    - `ChildRenderer` memoizes `collectReactElements` on `node` (`Block.tsx:95-115`). The rule reads only `props.node.scriptRunId` and the children's fields, so the memo stays valid.
    - The agent snapshot (`lib/streamlit/runtime/agent/tree.py`) is unaffected.

## The adjacency rule's main weakness, and a cheap refinement

The proposed rule (A) hides a stale child when the previous child in `children` is a current ElementNode with the same non-empty hash. This **also fires on unchanged reruns** whenever two identical elements are adjacent: `st.write("")` pairs, consecutive dividers, repeated "N/A" cells, and so on. Once the run rewrites the first copy, the second, still stale, is hidden until the run rewrites it too, which closes and reopens the flex gap. Without a sleep between the two writes, that is at most a frame (item 8). With slow work between them, it's a visible layout jump on every rerun. The `dividers` e2e page (spacer pairs) is exactly this case.

**Refinement B: record at write time whether the write changed its slot.** In `AppRoot.applyDelta`'s `newElement` branch, `existingNode` is already looked up for `canReuseElementPayload` (`AppRoot.ts:247-271`). Store one extra boolean on the new `ElementNode`, true when the occupant was not an ElementNode with the same non-empty hash. Then require that flag on the previous sibling.

- An unchanged rewrite of `[E, E*]` no longer hides `E*`.
- The moved-up chain still works: each write in the shift replaces different content, e.g. Header → L1, then stale L1 → L2.
- It is render-only. It adds no state to `BlockNode` and no sibling scans, and doesn't touch `children`, delta paths, or cleanup.
- Trade-off: after an interrupted run, the next run's rewrite is "unchanged", so the duplicate shows as it does on develop. That's a missed hide, not a regression. Don't inherit the flag from the occupant: an inherited flag would stick across later unchanged reruns and recreate rule A's false hides.

## Shifts larger than one

Simulation (`simulate_stale_rules.py`) models one block. It measures **excess churn**: the summed edit distance of the visible sequence across every write plus cleanup, minus `lev(old, new)`. 0 is ideal.

| Case | none (develop) | A (proposed) | B (A + changed-write) | C2 (window 2 + changed) | C3 |
|---|---|---|---|---|---|
| shift1 (repro) | 4 | **0** | **0** | 0 | 0 |
| shift2 | 4 | 4 | 4 | 1 | 1 |
| shift3 | 4 | 4 | 4 | 4 | 2 |
| unchanged dividers + spacer pairs | 0 | **10** | **0** | 0 | 0 |
| unchanged `[D, D, D]` | 0 | 2 | 0 | 0 | 0 |
| `[A, B, X]` → `[X, B, X]` | 0 | 0 | 0 | 2 | 2 |
| `[A, D]` → `[D, D]` | 0 | 1 | 1 | 1 | 1 |
| shift1 with a `[D, D]` pair | 2 | 0 | 2 | 2 | 2 |
| random delete-above, 2000 trials, 8-symbol alphabet | 4708 | 3889 | 3015 | 2357 | 2399 |
| random any edit (del/ins/sub/none), 2000 trials | 3003 | **4802** (worse than develop) | **2684** | 2727 | 2916 |

Window rules (C) fix shift2 or shift3, but they hide copies that the run re-emits in place (`[A, B, X]` → `[X, B, X]`), and over random edits they're no better than B. Each larger window needs its own W and more reasoning about false positives. That's not proportionate.

**Recommendation:** ship B, the adjacency rule plus the changed-write flag, applied to plain children and TransientNode anchors. Document that shifts of two or more slots still show duplicates, as on develop. Blocks remain out of scope.

## Tests to extend

- `frontend/lib/src/components/core/Block/RenderNodeVisitor.test.tsx`:
  - Has `visitElementNode`, `collectReactElements` with `retained elements`, and `visitTransientNode` sections.
  - `text(value, scriptRunId, elementHash)` and `block(children, scriptRunId)` in `frontend/lib/src/render-tree/test-utils.ts:38-104` already accept a run ID and a hash. The changed-write flag would need a new optional parameter there.
- `frontend/lib/src/render-tree/AppRoot.test.ts`:
  - The `AppRoot.applyDelta` › `element hash-based payload reuse` section (`:725`) is the place to unit-test the flag.
  - The sequence test (remove one element above N lines, apply deltas, then `collectReactElements` on `root.main` after each step) fits in `RenderNodeVisitor.test.tsx`, since it needs React elements.
- E2E candidates:
  - `e2e_playwright/appnode_hierarchy.py` has a scenario selectbox, and its tests check "no stale duplicates". Add a scenario option at the end of its list. The only snapshot there is `long_compute`, and adding an option doesn't change the closed selectbox.
  - Or append a keyed container to `e2e_playwright/element_retention.py` (#17804). It has no snapshots, but its docstring covers shifts down.
  - Or use a new small app. Put the "dividers stay visible during an unchanged rerun" check in the same place, with `st.write("")` pairs and sleeps between sections.

## Related issue

#2820 "Duplication of ghost app elements" (open, labels `type:enhancement`, `area:frontend`) is the umbrella report for ghost or stale duplicates during long runs. Maintainers attribute most of it to transients, and the chat-input case there is a different shape. This fix covers one cause and doesn't resolve the issue, so reference it as "Related to #2820", not "Closes". No open issue matches this exact repro.
