---
author: lukasmasuch
created: 2026-07-19
---

# Preserve mounted elements during rerun delta application

## Summary

When a rerun changes the number of elements above an existing element, the
frontend temporarily removes that element from the render tree while applying
deltas, causing React to unmount and remount it. This loses all frontend-only
state: uncommitted text input, focus, scroll position, video playback,
custom-component iframe state. This spec proposes a frontend-only,
**position-neutral keep-alive** mechanism: elements with a stable identity that
get displaced by positional delta overwrites are kept mounted in a per-block
side list until they are either re-emitted by the current run (seamless
handover via React keys) or swept by the existing end-of-run stale-node
cleanup. The delta path addressing model, same-run replacement semantics
(`st.empty`), and the post-run tree are all byte-identical to today — no proto
changes, no new user-facing APIs.

Prior art: prototype PR [#12122](https://github.com/streamlit/streamlit/pull/12122)
(“Keep elements alive until run finish”). This spec keeps its goal but replaces
the mechanism, which had two correctness flaws (see
[Prior art](#prior-art-pr-12122-prototype)).

## Problem

### How deltas are applied today

The backend addresses elements purely by **position**. Each container has a
`RunningCursor` (`lib/streamlit/cursor.py`) that assigns monotonically
increasing sibling indices as the script executes; `ForwardMsg.metadata.delta_path`
encodes the position (e.g. `[0, 2]` = main container, third child). The
frontend applies each delta by **overwriting** whatever node currently sits at
that path (`SetNodeByDeltaPathVisitor`, called from `AppRoot.applyDelta`).

Because a rerun rebuilds the tree from scratch while the previous run's nodes
remain in place (stale nodes are only swept on `scriptFinished`, by design — see
[#9389](https://github.com/streamlit/streamlit/pull/9389)), each delta of run
N+1 lands on top of whatever run N left at that position.

### The remount mechanism

React preserves an element across renders only if a node with the same key
exists in **every consecutive render** under the same parent. Widget keys are
identity-based (`RenderNodeVisitor` uses the element ID as React key), so keys
are stable — but positional overwrites make the node *vanish from the tree*
between two deltas:

```python
if st.checkbox("Show notice"):   # run N: off → run N+1: on
    st.info("Notice")            # inserted above
st.text_input("Name")            # shifts from [0, 1] to [0, 2]
```

Delta application in run N+1, with tree state after each step:

| Delta | Tree (main children) | Effect |
| --- | --- | --- |
| start | `[checkbox, text_input]` | |
| `checkbox @ [0,0]` | `[checkbox', text_input]` | in-place update ✓ |
| `info @ [0,1]` | `[checkbox', info]` | **text_input overwritten → React unmounts it** |
| `text_input @ [0,2]` | `[checkbox', info, text_input']` | remounted as a fresh instance |

Between the second and third delta the text input does not exist in the tree.
Each WebSocket message is applied in its own `setState` (`App.handleDeltaMsg`),
so React commits a render in that window — guaranteed when the script does any
work between the two statements, and common even without it. Backend widget
*values* survive (via `WidgetStateManager` + element IDs), but everything
React-local is destroyed: DOM focus, IME/composition state, uncommitted input,
scroll offsets, playing media, custom-component iframes (full reload),
websocket/timer state inside components.

The same mechanism applies to **blocks**, with an extra twist: `AppRoot.addBlock`
inherits the previous children of whatever **same-typed** block sits at the
target path. When blocks shift positions, a container can inherit a *sibling's*
children (content visibly “bleeds” between containers mid-run until overwritten
or swept). The dialog identity guard
([#10907](https://github.com/streamlit/streamlit/issues/10907)) already patched
one instance of this hazard class.

### What already works today (and must not regress)

- **Same-position updates**: unchanged element counts → every delta is an
  in-place update; nothing unmounts. This is the common case.
- **Shift up** (element *removed* above): the moved element's new delta lands
  *before* its old copy is overwritten, so it exists continuously;
  `RenderNodeVisitor`'s per-container duplicate-ID suppression (`elementKeySet`,
  first occurrence wins) hides the old copy until it is overwritten or swept.
  React preserves the element by key. Only **shift down** (element *inserted*
  above) is broken.
- **Same-run replacement**: `st.empty()` / DG handles use a `LockedCursor` to
  overwrite the same path within a run — replacement must remain immediate.
- **Spinners**: `TransientNode` already implements an insertion-style mechanism
  for transient elements, with an `anchor` preserving the displaced node —
  precedent for “render something at a path without evicting the previous
  occupant”.

### Impact

- [#2360](https://github.com/streamlit/streamlit/issues/2360) — expander state
  resets when new elements are included (block variant of this problem)
- [#10756](https://github.com/streamlit/streamlit/issues/10756) — custom
  components unmount and reload on `switch_page`
- Recurring community reports: videos restarting, chat/LLM apps losing input
  focus while streaming, `st.dataframe` scroll jumps, component iframes
  reloading whenever conditional content above them toggles.
- Internal workarounds exist (`elementStates` re-seeding, `persist_state`,
  chart state restoration) but they restore *data* after remount; they cannot
  restore DOM/iframe/media state, and each element needs bespoke code.

## Prior art: PR #12122 prototype

The prototype changed `BlockNode.setIn` (now `SetNodeByDeltaPathVisitor`): when
the incoming node would overwrite an existing node that has an element ID and a
different identity, it **splices the incoming node into the children array**
instead of replacing, and removes same-ID copies found at later indices.
The direction is right, but the mechanism has two flaws:

1. **No run gating.** The insert also triggers for *same-run* replacements.
   `ph = st.empty(); ph.text_input(...); ph.markdown(...)` would show both
   nodes — and since the displaced text input carries the *current*
   `scriptRunId`, `clearStaleNodes` never removes it. Same-run replacement
   semantics must stay untouched.
2. **Splicing children breaks positional addressing.** Delta paths address
   positions, and untouched prior-run nodes must keep their positions:
   fragment runs address paths *through ancestor blocks created in earlier
   runs*, and interrupted runs (`FINISHED_EARLY_FOR_RERUN`, which skips the
   sweep) leave partially-applied trees behind. Inserting/removing children
   shifts every following sibling, so any later delta that addresses through a
   shifted index (e.g. a fragment rerun right after an interrupted run) writes
   to the wrong node. The prototype also clobbers the *following* sibling after
   a splice (replacing a not-yet-re-emitted block with an element), destroying
   its children inheritance.

## Proposal

### Design goals

1. Elements with a stable identity stay mounted across reruns whenever the new
   run re-emits them under the same parent block — regardless of position
   shifts and delta timing.
2. **Zero change to positional semantics**: the `children` arrays must evolve
   byte-identically to today at every point in time.
3. Same-run behavior (`st.empty`, `st.write_stream`, DG handle overwrites)
   unchanged.
4. The tree after `clearStaleNodes` is identical to today's.
5. Frontend-only; no proto or backend changes, no new user-facing API.

### Core idea: displaced-node side list

Keep positional overwrites exactly as they are. But when an overwrite would
evict a node worth preserving, move the evicted node into a new **side list on
the parent `BlockNode`** instead of dropping it. Displaced nodes are
*position-neutral*: they render (interleaved after their former slot) but are
invisible to path addressing. They leave the tree through one of two doors:

- **Revival**: a later delta in the same parent block carries the same
  identity → the side-list copy is removed in the same atomic tree update in
  which the new copy is placed. React sees a continuously-present key and
  preserves the component (this is the exact mechanism that makes shift-up
  work today).
- **Sweep**: `clearStaleNodes` (successful full-run or fragment-run finish)
  removes side-list entries under the same rules as regular stale children.

```ts
export class BlockNode implements AppNode {
  readonly children: AppNode[]
  /** Prior-run nodes evicted by positional overwrites, keyed by the slot
   *  index they were evicted from. Render-only; invisible to delta paths. */
  readonly displacedChildren?: ReadonlyMap<number, AppNode[]>
  // ...
}
```

### Algorithm

In `SetNodeByDeltaPathVisitor.visitBlockNode`, base case (placing `incoming`
at slot `i` of parent `P`, current run `R`):

```text
occupant = P.children[i]

1. Revival: if incoming has a stable ID and P.displacedChildren contains a
   node with that ID → remove it from the side list (same atomic update).

2. Displacement: if occupant exists
     and occupant.scriptRunId !== R                # prior-run only (run gating)
     and identityOf(occupant) is defined           # element ID (phase 2: block ID)
     and identityOf(occupant) !== identityOf(incoming)
   → append occupant to P.displacedChildren[i].

3. P.children[i] = incoming                        # exactly today's overwrite
```

`identityOf` is `getElementId(element)` for `ElementNode`s (valid `$$ID-`
IDs only), drilling through a `TransientNode`'s anchor. Phase 1 treats
`BlockNode` occupants as identity-less (replaced as today); see phase 2.

Everything else is bookkeeping in existing visitors:

- **`RenderNodeVisitor`**: after emitting child `i`, emit the displaced nodes
  anchored at `i` (same keying rules; identity-based keys). The existing
  `elementKeySet` duplicate suppression is the safety net if a revived copy
  and a not-yet-removed displaced copy ever coexist in one container.
- **`ClearStaleNodeVisitor`**: apply the same keep/remove decision to side-list
  entries as to children (they carry their original `scriptRunId`,
  `fragmentId`, `activeScriptHash`). At any successful finish all entries are
  prior-run, so the post-sweep tree equals today's.
- **`FilterMainScriptElementsVisitor`** (MPA page switch): drop side-list
  entries not belonging to the main script hash, mirroring children handling.
- **`ElementsSetVisitor` / `getActiveIds`**: exclude displaced nodes. The
  sweep runs before `removeInactive()` (existing `setState`-callback ordering
  in `App.handleScriptFinished`), so no widget state is GC'd early.
- **`AppRoot.applyDelta` payload reuse** (`canReuseElementPayload`): optionally
  also match the incoming `elementHash` against the parent's side list so a
  shifted-but-unchanged element still skips proto re-parsing (today the reuse
  check misses because a *different* element sits at the target path).

### Why this is safe

- **`children` evolves byte-identically to today.** Every existing consumer of
  tree positions — `GetNodeByDeltaPathVisitor`, block children inheritance,
  fragment path addressing through prior-run ancestors, interrupted-run
  leftovers — is provably unaffected, because the only structural change is an
  additive side list.
- **Same-run gating** (step 2) keeps `st.empty`/`write_stream`/spinner-anchor
  semantics identical: a node created in run R can never be displaced by run R.
- **Bounded growth.** A displaced ID is unique per side list (revival removes
  it; displacing the same ID twice in one run is impossible since the first
  displacement removes it from `children`). Entries never survive a successful
  finish. Rapid interrupted runs (slider dragging with a slow script) can carry
  entries across at most until the next successful finish — the same lifetime
  stale children already have today.
- **Staleness visuals already exist**: displaced nodes have old `scriptRunId`s,
  so `isElementStale` renders them with the standard faded “stale” treatment
  while the run is in progress, then they disappear (sweep) or un-fade
  (revival) — the same visual language users see today for not-yet-updated
  elements.

### Trace (shift down, the broken case)

`[checkbox, text_input]` → run N+1 emits `[checkbox, info, text_input]`:

| Delta | `children` | side list | Rendered |
| --- | --- | --- | --- |
| `checkbox @ 0` | `[cb', text_input]` | – | cb', text_input |
| `info @ 1` | `[cb', info]` | `{1: [text_input]}` | cb', info, text_input *(faded)* |
| `text_input @ 2` | `[cb', info, ti']` | – (revived) | cb', info, ti' |

The text input's key exists in every render under the same parent → React
keeps it mounted; the third delta is just a props update. Note `children`
matches today's sequence exactly.

### Phase 2: keyed blocks

Blocks can carry an `id` (keyed `st.container`/layouts, dialogs, tabs,
popovers; `Block.proto` field 12), already used as the React key in
`RenderNodeVisitor.visitBlockNode`. Extending the same rules to blocks
preserves whole keyed subtrees (e.g. a keyed container full of widgets that
shifts position):

- Step 2 also displaces a prior-run `BlockNode` whose `deltaBlock.id` is set
  and differs from the incoming node's identity.
- Revival for `addBlock`: prefer a same-ID side-list block for children
  inheritance over the same-type occupant at the path — this also fixes the
  wrong-sibling inheritance hazard for keyed blocks.
- `RenderNodeVisitor` needs block-ID duplicate suppression analogous to
  `elementKeySet` (blocks are not deduped today).

Phase 2 ships separately with its own test round; element-level phase 1
already covers the majority of reported pain.

## Behavior changes (intentional, scoped)

All changes are confined to the *mid-run transient* rendering; steady-state
rendering is unchanged.

| Scenario | Today | Proposed |
| --- | --- | --- |
| ID'd element shifted down by insertion above | disappears for part of the run, remounts (state loss) | stays mounted, briefly shown faded below the inserted content, seamlessly handed over |
| ID'd element removed by the new run (conditional off) | disappears the moment its old slot is overwritten | stays visible (faded) until run finish, then swept — matching how trailing leftovers already behave today |
| Element moved to a *different parent block* | old copy lingers until overwritten/swept; new copy mounts fresh (remount unavoidable — React can't move across parents) | unchanged; old copy lingers until swept (may be slightly longer than today). Transient cross-container duplicates are already possible today; per-container dedupe + sweep bound them |
| Everything else (same-position updates, `st.empty`, streams, spinners, appends, chat apps) | — | unchanged by construction |

## Edge cases

- **`st.empty` / same-run overwrites**: excluded by run gating; identical
  behavior.
- **Interrupted runs** (`FINISHED_EARLY_FOR_RERUN`): no sweep, side lists
  persist into the next run — entries are then displaced/revived/swept under
  that run's ID. Positions unaffected (goal 2), so fragment reruns landing
  right after an interrupted run address correctly.
- **Fragment runs**: displacement only occurs inside paths the fragment
  writes; side-list entries carry the fragment's `fragmentId` and are swept by
  the fragment-aware `ClearStaleNodeVisitor` logic at fragment finish.
  Elements outside the fragment are untouched.
- **MPA page switches**: elements common to both pages (emitted before
  `st.navigation(...).run()`, same `active_script_hash` → same ID) now
  survive position shifts across the switch — a free improvement for #10756.
  Page-specific elements have per-page IDs and are swept as today.
- **Duplicate IDs rendered simultaneously**: same parent — impossible past the
  atomic revival step, with `elementKeySet` as backstop; different parents —
  pre-existing transient condition, unchanged mechanics.
- **Elements without IDs** (markdown, text, images, `st.components.v1.iframe`):
  behavior unchanged (positional overwrite). Their React keys are positional
  anyway, so keep-alive could not prevent a remount. Giving `IFrame.proto` an
  ID like `Components.proto`/`BidiComponent.proto` have is a small, worthwhile
  backend follow-up that would extend coverage to `st.components.v1.iframe`.
- **Widgets inside displaced nodes** remain interactive while displayed — same
  as stale-but-visible widgets today.

## Alternatives considered

**In-children insertion (PR #12122 refined with run gating)** — insert instead
of overwrite, pushing prior nodes down inside `children`.
- Pros: no new node-list concept; final order emerges naturally.
- Cons: breaks positional stability of untouched prior-run nodes (fragment
  ancestor addressing, interrupted runs); replace-vs-insert decisions after a
  splice can clobber not-yet-re-emitted siblings; every path-based visitor
  must learn to compensate. Rejected: the side list achieves the same rendered
  output with provably unchanged addressing.

**Render-layer keep-alive** — leave the tree alone; make `ChildRenderer`
remember recently-removed keyed children and keep rendering them until run
finish.
- Cons: duplicates tree lifecycle state inside React components, fights the
  “tree is the single source of truth” architecture, hard to coordinate with
  sweeps/fragments/page-switches. Rejected.

**Delta batching** — buffer deltas and apply per animation frame to shrink the
absence window.
- Cons: does not fix the problem (any script work between two statements keeps
  the window open arbitrarily long); adds latency. Could still be a separate
  perf optimization, but not a solution here.

**Backend keyed-diff protocol** — backend keeps the previous run's tree per
session and emits keyed insert/move/remove operations.
- Pros: the principled long-term fix; would also solve no-ID element shifts.
- Cons: large protocol/runtime change; per-session memory; interacts badly
  with `ForwardMsg` content-hash caching (messages embed positions); needs
  fragment/MPA-aware diffing. Out of scope; the frontend fix is compatible
  with (and a stepping stone toward) it.

**State restoration instead of keep-alive** (extend `elementStates` /
`persist_state`-style re-seeding per element).
- Cons: restores serializable state only — cannot restore DOM focus, media
  playback, or iframe state; requires bespoke code per element type.
  Complementary, not sufficient.

## Testing plan

- **Unit tests** (`AppRoot`/`SetNodeByDeltaPathVisitor`/`ClearStaleNodeVisitor`):
  simulate multi-run delta sequences — shift down/up, element removal,
  same-run `st.empty` overwrites, interrupted runs, fragment-scoped
  displacement + sweep, transient (spinner) interplay, revival with payload
  reuse. Assert `children` sequences stay identical to today's and side-list
  contents/sweeps.
- **Frontend rendering tests**: mount-stability assertions (probe component
  counting mounts) across simulated delta sequences; duplicate-suppression
  cases.
- **E2E** (`e2e_playwright/`): slow-run app (sleeps between statements, as in
  the PR #12122 repro) asserting: uncommitted `st.text_input` text and focus
  survive an insertion above; `st.video` keeps playing; custom component
  iframe does not reload; `st.empty` replacement still immediate; fragment
  rerun after displacement addresses correctly.
- **Full existing suite**: `st_empty`, spinner/transient, fragment, and MPA
  e2e tests must pass unchanged — they encode the semantics this design
  promises not to touch.

## Out of scope (future work)

- Phase 3: keep-alive for identity-less elements via `elementHash` matching
  (prevents blank-gap flicker for static text during slow reruns, at the cost
  of transient duplicate text; needs UX evaluation).
- Non-keyed block matching heuristics beyond today's same-type rule.
- Backend keyed-diff protocol.
- Adding IDs to `IFrame.proto` (small follow-up, noted above).
