# QA report: `st.columns(..., resizable=True)`

- **Date:** 2026-08-18
- **Branch:** `lukasmasuch/praia` (no PR yet)
- **Method:** custom QA app (`work-tmp/qa_app.py`, 30 keyed scenarios) driven by
  Playwright against `make debug`, Chromium, viewports 400–1600px, light and dark theme.
- **Assertions run:** 331 across three drivers plus five targeted probes.
  Core 239/255 pass, responsive 53/56, extra 19/20.
- **Overall status:** **FAIL** — two high-severity layout bugs at zero gap, plus three medium and
  two low findings. The core drag/keyboard/responsiveness behaviour is otherwise solid.
  **Superseded: see "Re-verification" below — B1/B2/B3 are fixed and the feature now passes.**

Artifacts: `work-tmp/` (`qa_app.py`, `qa_core.py`, `qa_responsive.py`,
`qa_extra.py`, `probe_*.py`, `results_*.md`, screenshots).

The three documented divergences (D1 minimum-width semantics, D2 stacked-vs-narrow, D3 widths
survive stack/unstack) were verified as documented and are **not** reported as bugs. Findings B3 and
B4 go beyond what D1 and D2 describe and are reported.

---

## Re-verification (2026-08-18, after the B1/B2/B3 fixes)

- **Method:** the same QA app extended with a 15-row `gap` × column-count matrix (`gap=None`, `0`,
  `"small"`, `"xxlarge"`, `40` × 2/3/6 columns), driven by a new
  `qa_reverify.py` plus a re-run of all three original suites against the
  rebuilt frontend.
- **Assertions run:** 532. `qa_reverify` **198/198**, core **256/256**, responsive **59/60**,
  extra **19/20**. The two remaining failures are the accepted limitations B6 and B4.
- Also green: `make run-e2e-test st_columns_test.py` (20/20) and the `Block` Vitest suite (223/223).
- **Overall status: PASS.** B1, B2 and B3 are fixed; no regressions and no new bugs found.

### Status per bug

| Bug | Status | Evidence |
|---|---|---|
| B1 zero-gap row wraps | **Fixed** | Zero wrap events across 300 drag end positions and 1,800 arrow-key positions over the whole matrix. At every clamp the columns exactly fill the row (`sum(widths) + gaps = 980.0 = row width`) for all five gaps and 2/3/6 columns. Previously 10 of 30 arrow positions wrapped at `gap=None`/`gap=0`. |
| B2 `gap=None` handle at the wrong position | **Fixed** | `right` now computes to `-4px` (was `318.656px`, i.e. the dropped-declaration `auto` fallback). Handle centre minus boundary is `0.00px` for every handle at every gap, and stays 0.00px through the drag sweep. 0 of 109 handles in the page fall back to `right: auto`. |
| B3 large gaps collapse the dragged column | **Fixed** | A fully clamped column renders 63.9–64.05px at gaps of 0/16/40/128px and 2/3/6 columns (was 21.3px at `gap="xxlarge"` and 10.7px with 6 columns). Non-adjacent columns drift ≤0.03px per resize (was −21.3px). Verified at `gap=128px` with 6 columns at a 1,740px row: `[183.3]*6 → [64.02, 302.61, 183.34, 183.34, 183.34, 183.34]`. |
| B4 `wrap=False` inert once scrolling | Confirmed as described | At a 400px viewport a +40px drag is still a no-op (`[128, 128, 128, 128]` unchanged). The row only scrolls below ~592px of content width, so the original harness assertion at 640/600px was wrong and has been corrected. |
| B5 handle height with center/bottom alignment | Confirmed as described | `valign_bottom` and `valign_center`: `handle0` 102.4px (full row), `handle1` 25.6px (its short column). `valign_top` unaffected. |
| B6 widths lost on positional remount | Confirmed as described | `[0.4283, 0.2383, 0.3334] → [0.3333, 0.3333, 0.3333]` after inserting an `st.info()` above the row. Now documented in the docstring. |
| B7 inert when the row can't fit two minimums | Confirmed as described | `st.columns(3, width=150)` and `st.columns(6, gap="xxlarge")` in a 980px row (columns rest at 56.7px, below the 64px minimum, so `pairFraction 0.3333 < 2·minFraction 0.3483`): drags and arrow keys are no-ops and the layout never wraps. The same row resizes and clamps to exactly 64.02px once widened to 1,740px. |

### New-bug hunt

- **`measureRow`'s `getComputedStyle` behaves.** `columnGap` resolves to a plain px length in all 15
  configurations (`0px`/`16px`/`40px`/`128px`) — the `"normal"` fallback never triggers. Nested rows
  read their own gap, not the parent's: an outer `gap="xxlarge"` row and its inner `gap=None` row
  both clamp to exactly 64px. A row inside a collapsed `st.expander` is `display: none`, hits the
  existing `width <= 0` guard, and clamps correctly once expanded. No page errors in any run.
- **Generated CSS is clean.** The clamped basis serializes as `6.53061%`,
  `calc(7.61905% - 1rem)` and `calc(15.2381% - 128px)`; 0 over-precise numbers across 5,346 `calc()`
  rules and 0 unresolvable `flex-basis` values across 171 columns. No
  `calc(15.000000000000002% - 1rem)`-style artifacts.
- **New minor observation — `floorFraction` leaks a sliver per resize.** Rounding the right-hand
  fraction down means each resize gives back up to `1e-4` of the row (~0.1px at 980px), which
  `flex-grow: 1` then redistributes equally, so non-adjacent columns gain roughly 0.005px per
  operation. Measured over 400 arrow presses: +1.31px (6 columns, `gap=0`), +0.54px (3 columns,
  `gap=0`), +2.14px (3 columns, `gap="xxlarge"`). The row stays exactly filled, never wraps, and
  `Enter`/double-click restores the `spec` widths exactly. Not worth fixing, but if the team wants
  it gone, deriving the left fraction from a floored pair total would remove the bias.
- The `Cannot update a component (AppView) while rendering a different component (Sidebar)` console
  warning seen while narrowing the viewport comes from `useExecuteWhenChanged` in
  `frontend/app/src/components/Sidebar/Sidebar.tsx` and is unrelated to these changes.

### Harness corrections made during re-verification

The `single_row` helper used a y-spread heuristic that flagged `vertical_alignment="center"/"bottom"`
rows (legitimately offset within one flex line) and the `wrap=False` row's scrollbar padding as
wrapping; it now checks that column `x` increases and that every column's vertical range overlaps.
`qa_core`'s minimum-width assertion encoded the old `64 - gap + gap/N` formula and now asserts the
documented flat 64px. `qa_responsive` needed a hover before clicking the sidebar collapse button, a
`viewport` on the dark-theme context instead of `new_page`, and the corrected `wrap=False` scroll
expectation.

---

## Issues found

### B1 — High: a zero-gap row wraps onto a second line after any resize

**Scenario R1 / F2.** `st.columns(3, resizable=True, gap=None)` (and `gap=0`).

Steps: focus the first handle and press `ArrowRight` once (or drag it a few pixels).

Expected: all three columns stay on one row.
Actual: the third column drops onto a **second row** and the first two expand to fill the first
line. Reproduces on **10 of 30** arrow-key positions and roughly half of drag end positions — for
both `gap=None` and `gap=0`, with the very first 10px nudge already breaking the layout.

```
press 1: widths=[499.9, 480.1, 980]  bases=['34.35%', '32.32%', '33.3333%']  ys=[467, 467, 493]
```

Root cause: `resizeColumnFractions` stores
`nextRightFraction = roundFraction(pairFraction - nextLeftFraction)`. For three equal columns
`pairFraction` is `0.6666…`, which rounds **up** to `0.6667`, so the stored fractions sum to
`1.0000333` instead of `1`. `StyledColumn` renders that as flex bases totalling `100.0033%` of the
row. A non-zero gap leaves exactly `gap` px of slack (bases sum to `100% − N·gap` while only
`(N−1)·gap` is consumed) which absorbs the overshoot; a zero gap leaves **zero** slack, so the flex
line overflows and `flex-wrap: wrap` pushes the last column down.

Fix direction: never let the stored fractions exceed the pair total — derive
`nextRightFraction` exactly (`pairFraction - nextLeftFraction`, unrounded) or round the pair sum
down rather than the individual sides.

Screenshot: `wrap_gap_none.png`

### B2 — High: with `gap=None` every handle renders at the left edge of its own column

**Scenario V5.** `st.columns(3, resizable=True, gap=None)`, hover the first handle.

Expected: the handle straddles the boundary between columns 1 and 2.
Actual: the handle sits at the **left content edge of its own column**, ~320px away from the
boundary:

| row | computed `right` | handle centre | boundary |
|---|---|---|---|
| `gap="small"` | `-12px` | 700.0 | 700.0 |
| `gap=0` | `-4px` | 706.7 | 706.7 |
| `gap=None` | `318.656px` (`auto`) | **384.0** | **706.7** |

Root cause: `StyledColumnResizeHandle` uses
`right: calc((${gapWidth} + ${handleWidth}) / -2)`. For `gap=None`, `translateGapWidth` returns
`theme.spacing.none`, which is the **unitless** string `"0"` (`theme/primitives/spacing.ts:19`), so
the declaration becomes `right: calc((0 + 0.5rem) / -2)`. Mixing a `<number>` with a `<length>` in
`calc()` is invalid, the declaration is dropped, and `right` falls back to `auto` — placing the
absolutely positioned handle at its static position.

Consequences beyond the wrong position:
- the 1px indicator line is drawn **on top of the column's own text**;
- `document.elementFromPoint` at columns 1 and 2's left edge returns `stColumnResizeHandle`, so the
  handle swallows clicks on the leftmost 8px of that content;
- the last boundary has no handle anywhere near it, and column 1's handle sits at the very start of
  the row where there is no boundary at all.

`gap=0` (integer) is unaffected, which isolates the bug to the `GapSize.NONE` branch. The product
spec calls this case out explicitly ("Zero gap (`gap=None`): Resize handle still appears, positioned
at the column boundary") and the spec-verification doc marks it *Met*, citing
`right: calc((0px + 8px) / -2)` — the generated value is not `0px`.

Fix direction: emit `0px` (not `theme.spacing.none`) for the handle offset, or wrap the sum so the
zero carries a unit.

Screenshots: `handle_gap_none.png` vs `handle_basic3.png`

### B3 — Medium: gaps wider than 64px let a column collapse to ~10px and shrink non-adjacent columns

**Scenario F2.** `st.columns(3, resizable=True, gap="xxlarge")`, drag the first handle fully left.

Expected: the pair's combined width is preserved and the third column does not move (spec:
"Other columns in the row remain unchanged").
Actual:

```
before: [241.3, 241.3, 241.3]   pair = 482.7
after:  [ 21.3, 482.7, 220.0]   pair = 504.0   third column lost 21.3px
```

With six columns the clamped column renders **10.7px** and the same leak occurs
(`[145.3, 10.7, 46, 46, 46, 46]`).

Root cause: at the clamp the column's basis is `calc(6.53% − 128px)` = −64px. A negative
`flex-basis` is clamped to 0, which shrinks the row's leftover free space; `flex: 1 1` then
redistributes that leftover **equally across all columns**, so non-adjacent columns lose a share too.

Triggers when the gap exceeds `MIN_COLUMN_WIDTH_PX` (64px): `gap="xlarge"` (96px),
`gap="xxlarge"` (128px) and integer gaps > 64. At `gap="large"` (exactly 64px) there is no leak but
the clamped column still renders only ~21px.

This is not covered by divergence D1: D1's formula `64 − gap + gap/N` goes negative here, and D1's
stated purpose ("Columns never collapse to nothing, which is what the requirement exists for") is
not met at 10.7px.

### B4 — Medium: `wrap=False` handles are completely inert once the row scrolls

**Scenario P5.** `st.columns(4, resizable=True, wrap=False)` at a 400px viewport
(row client width 368px, `scrollWidth` 560px).

Expected: still resizable — this is the configuration divergence D2 keeps the handles visible for
("`wrap=False` columns never stack — they shrink and the row scrolls horizontally — so they stay
resizable at any viewport width").
Actual: drags of +40, +100, +150 and +250px all produce **zero** change; widths stay
`[128, 128, 128, 128]`. Arrow keys are equally dead. The handles remain hoverable, focusable,
`cursor: col-resize`, and announced as an ARIA splitter.

Root cause: the `wrap=false` branch of `StyledColumn` sets `min-width: 8rem` (128px), while
`measureRowWidth()` returns the row's **visible** width (368px), not its scroll width. The largest
basis a drag can produce is `(pairFraction − 64/W)·W − gap` = 104px, always below the 128px floor
while the row is overflowing. So resizing is impossible in exactly the scrolling regime.

Screenshot: `probe_nowrap_400.png`

### B5 — Low/Medium: with `vertical_alignment="center"`/`"bottom"` the handle shrinks to its own column's height

**Scenario V5.** `st.columns(3, resizable=True, vertical_alignment="bottom")` with unequal content.

```
row      h=102.4
handle0  h=102.4  (100% of the row)
handle1  h= 25.6  (25% of the row, offset to the bottom)
```

The boundary next to a short column is only draggable over a small strip in an unexpected vertical
position. Cause: `margin-top/bottom: auto` for center/bottom overrides the container's
`align-items: stretch`, so the column box is content-height and the handle's `height: 100%` follows
it. `vertical_alignment="top"` is unaffected (columns stretch).

Screenshot: `handle_valign_bottom_h1.png`

### B6 — Low: dragged widths are lost on a rerun that changes the elements *above* the row

**Scenario F7.** Drag, then toggle a checkbox that conditionally renders `st.info()` above the
columns in the same container.

Expected (per the docstring, widths reset only "when your app reruns with a different `spec`"):
widths preserved.
Actual: `[0.4283, 0.2384, 0.3333]` → `[0.3333, 0.3333, 0.3333]`.

Cause: `RenderNodeVisitor` keys `st.columns` rows positionally, so inserting a sibling before the
row remounts it and discards the provider state. The reset key (`specFractions.join(",")`) is not
the trigger. `st.columns` has no `key`, so there is no user-side workaround. Conditionally rendering
a message above a column row is a common pattern, so this is worth either fixing or documenting.

### B7 — Low: handles render but are permanently inert when the row is narrower than two minimums

**Scenario F2.** `st.columns(3, resizable=True, width=150)` → columns 39px each.
`resizeColumnFractions` bails out because `pairFraction < 2 · minFraction`, so dragging does
nothing, yet the handle still renders with a `col-resize` cursor. Same inert-control class as B4;
consider not rendering handles when the row cannot honour two minimum widths.

---

## Docstring review (`lib/streamlit/elements/layouts.py`, `resizable`)

| # | Finding |
|---|---------|
| 1 | **Keyboard support is undocumented.** `ArrowLeft`/`ArrowRight` resize in 10px steps and `Enter` resets — both implemented and verified. `Enter` is a deliberate addition beyond the spec and is invisible to users. |
| 2 | **The ~64px minimum drag width is not mentioned**, so a drag that suddenly stops looks like a bug. |
| 3 | "a drag handle appears between adjacent columns" implies a persistent affordance. The handle is `opacity: 0` until hovered or focused, so discoverability is zero. Suggest "a drag handle appears when you hover the border between adjacent columns". |
| 4 | "Widths are reset when your app reruns with a different ``spec``" is incomplete — they also reset on page refresh and (B6) when the elements preceding the row change. |
| 5 | **The `wrap=False` interaction is not mentioned** even though the implementation plan called for it, and it is where B4 lives. |
| 6 | Double-click / `Enter` reset the **whole row**, not just the adjacent pair as the product spec described. The docstring's wording ("restore the widths defined by ``spec``") is accurate for the implemented behaviour, but the divergence from the spec should be called out in the PR description. |
| 7 | Everything else checks out: default `False`, keyword-only, placed after `wrap`, "happens in the browser and doesn't rerun your app" (verified: 0 script runs across dozens of drags), "handles are hidden while the columns are stacked vertically" (verified at 600px and 640px), Example 7 is runnable. |

---

## Verified working

| Area | Result |
|---|---|
| Drag mechanics, 2 / 3 / 6 columns | Boundary tracks the pointer 1:1 (80.0px for a +80px drag); neighbour shrinks by the same amount; pair total preserved to <0.1px; non-adjacent columns unchanged |
| Row integrity | One row at both clamps for `gap="xxsmall"…"xxlarge"` and integer gaps, 2/3/6 columns, and with content that resists shrinking (dataframe, long button label, unbreakable token) — **except** the zero-gap cases (B1) |
| Clamping | No collapse to zero/negative, no page-level horizontal overflow in any configuration tested |
| Reset | Double-click and `Enter` both restore the whole row's `spec` proportions |
| Keyboard | ~10px per arrow press, cumulative and reversible; `ArrowUp`/`ArrowDown`/`Space`/letters/`Home`/`End`/`PageUp` inert; `Tab` from the preceding input lands on the handle and it is operable |
| A11y | `role="separator"`, `aria-orientation="vertical"`, `aria-valuemin/max` 0/100, `aria-valuenow` tracks the drag, `aria-label`, `tabIndex=0`, focus ring `rgba(255,75,75,0.5) 0 0 0 3.2px` |
| Hover affordance | `opacity` 0 → 1 with a 150ms transition, `cursor: col-resize` |
| Responsiveness | Dragged proportions hold within 1% across viewports 900/1100/1440/1600 and across sidebar collapse/expand; totals scale (948 → 608 → 1108px), so widths are not frozen in pixels |
| Stacking | At 640px and 600px the columns stack, zero handles exist in the DOM, and `Tab` cannot reach one; widening restores 2 handles and the dragged widths (D3) |
| `wrap=False` | Handles present and functional at wide viewports; row scrolls internally without overflowing the page at 400px (but see B4) |
| Other params | `border=True`, `vertical_alignment` top/center/bottom, `gap` all sizes + integer, `width=400`, `width="stretch"`, `spec=[0.7, 0.3]`, `spec=[1, 2, 3]` all drag correctly |
| Nested | Inner drag leaves the outer row untouched; outer drag preserves the inner row's proportions; a non-resizable nested row inside a resizable column gets no handles |
| Containers | Sidebar, `st.expander`, `st.tabs`, `st.form`, `@st.fragment` all resizable; fragment rerun and form submit preserve dragged widths |
| Reruns | Same-spec rerun preserves widths; changing `spec` (`[0.6, 0.2, 0.2]`) or the count (4) resets to the new proportions |
| No rerun | Backend "Running script" count unchanged (19 → 19) across many drags, arrow presses and resets |
| Non-resizable columns | Zero handles, `position: static`, layout unchanged; `st.columns(1, resizable=True)` renders with no handle |
| Backend validation | `StreamlitValueError: Invalid \`resizable\` value. Supported values: True, False.` for `"yes"`, `1`, `0`, `None`, `"True"`, `[]`, `1.0` |
| Dark theme | Handle visible on hover (`::after` `rgba(250, 250, 250, 0.2)`), focus ring visible |

## Minor observations

- At the clamp, `Math.max(roundFraction(...), minFraction)` returns the **unrounded** `minFraction`
  (e.g. `flex-basis: 6.53061%`), so the stated rationale for rounding — bounding the number of
  Emotion class names — is bypassed on the clamped edge.
- With `border=True` the handle is 1px off the boundary because `right` is resolved against the
  column's padding box, which excludes the border. Not noticeable.
- The handle is 8px wide, so at `gap="xxsmall"` (4px) it overhangs 2px into each adjacent column.
  No interaction problems observed.

## Recommendations

1. Fix B1 and B2 before merge — both make `gap=None` (a spec-listed edge case) visibly broken, and
   B1 also affects `gap=0`.
2. Clamp the flex basis at a floor of `gap` (or drop the `- gap` term when the basis would go
   negative) to fix B3, and revisit whether the 64px minimum should be expressed in rendered width.
3. For B4, either hide handles while a `wrap=False` row is overflowing, or measure and resize against
   the row's scroll width and relax the `min-width` floor for resizable columns. Update D2 either way.
4. Add keyboard support and the minimum-width behaviour to the docstring, and reword "a drag handle
   appears" to mention hover.
5. Consider extending the E2E suite with a `gap=None` resizable row and a post-drag "all columns
   share one row" assertion — the existing tests use the default gap and would not have caught B1.
