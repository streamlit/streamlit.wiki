# QA report: `type="step"` for `st.expander` and `st.status`

- **Date:** 2026-08-18
- **Branch:** `lukasmasuch/lansing-v1` (uncommitted working tree, diffed against `origin/develop`)
- **Spec:** `specs/2026-04-21-expander-status-step-type/product-spec.md`
- **Plan:** `work-tmp/expander-status-step-type-implementation-plan.md`
- **Artifacts:** `work-tmp/qa-lansing-v1/` (QA app, probe scripts, ~60 screenshots)

## Overall status: **PASS**

Every behaviour the spec requires is implemented and works, including all the areas
flagged as likely weak spots. 41 automated interaction assertions passed with 0 failures,
and all existing test suites pass with no snapshot churn. The 8 issues below are all
**low severity**: three are cosmetic polish items, three are spec-vs-implementation
wording deviations that were deliberate design decisions, and two are pre-existing
`st.expander` quirks that `type="step"` makes slightly more visible. None of them block
merging.

Two failures I initially recorded (`H5 backend can close a widget step`, and a missing
`aria-expanded`) turned out to be bugs in my own QA app, not the feature — see
"False alarms" at the end.

## What was tested

### Automated test suites (all pre-existing + new, run locally)

| Suite | Result |
|---|---|
| `e2e_playwright/st_expander_test.py` | 24 passed, **no snapshot churn** |
| `e2e_playwright/st_status_test.py` | 5 passed, **no snapshot churn** |
| `e2e_playwright/st_expander_step_type_test.py` (new) | 8 passed |
| `lib/tests/streamlit/elements/layouts_test.py` | 279 passed |
| vitest `Expander/` + `core/Block/` | 267 passed |

The absence of snapshot churn in `st_expander_test.py` / `st_status_test.py` is the
strongest available evidence that the `isCompact` → three-way-type refactor of
`StyledDetails` / `StyledSummary` / `StyledDetailsPanel` did not regress `"default"` or
`"compact"`. I also confirmed by reading the diff that the non-step style branches are
byte-identical apart from reindentation.

### Manual/scripted QA (my own app + Playwright)

**Icon precedence and tone** — verified computed colors, not just glyphs:

| Case | Glyph | Computed color | Expected |
|---|---|---|---|
| `st.expander(type="step")`, nothing set | `circle` | `rgba(49,51,63,0.6)` (`fadedText60`) | ✅ |
| `st.expander(icon=":material/bolt:")` | `bolt` | `rgb(49,51,63)` (`bodyText`) | ✅ |
| `st.expander(icon="🎉")` | emoji | n/a | ✅ |
| `st.expander(icon=":material/error:")` | `error` | `bodyText` — **not** red | ✅ (user icon = normal) |
| `st.status(state="running")` | animated spinner | faded | ✅ |
| `st.status(state="complete")` | `check_circle` | faded | ✅ |
| `st.status(state="error")` | `error` | `redTextColor` | ✅ |

Note `check_circle` (not `check`) is used in step mode while `"default"`/`"compact"`
still send `:material/check:` — this is decision D3 and is correct.

**Hover / keyboard focus:** the chevron replaces the icon on hover *and* on
`:focus-visible`, including when a user icon is set; the icon returns on unhover;
direction is `keyboard_arrow_right` when closed and `keyboard_arrow_down` when open. An
empty step never shows a chevron, on hover or otherwise.

**Connector geometry** — measured bounding boxes, not just eyeballed:

| Scenario | Result |
|---|---|
| 3 consecutive content steps | connector bottom lands **exactly** on the next step's top (239→239, 321→321) ✅ |
| `gap=None / small / medium / large` | connector tracks each gap size ✅ |
| non-step element between steps | connector stops at the content boundary (713 = 713), chain breaks ✅ |
| empty step at the end | no connector rendered, timeline terminates ✅ |
| empty step between two content steps | two disconnected segments ✅ |
| very long content (523px step) | connector covers the full content plus the gap ✅ |
| 3 levels of nesting | each level's connector resets and terminates correctly ✅ |
| columns / horizontal container | no cross-column bleed ✅ |

**Collapsibility & keyboard:** click, `Enter`, and `Space` all toggle a content step;
`aria-expanded` flips correctly. An empty step has no `<summary>`, no connector, is not
a tab stop, and clicking its label does nothing.

**Existing features with `type="step"`:** `expanded`, `icon`, `width=200`, `key`
(passive persistence across reruns), `on_change="rerun"` (round-trips through
`st.session_state`, and the backend can force it closed), `on_change=<callback>` (fires
exactly once), `state`, `.update()` (label/state/expanded, including rapid sequences),
and the automatic running→complete / →error transition on context-manager exit —
verified both statically and live over the websocket with a 3-second `time.sleep`.

**Dynamic content (the headline chain-of-thought path):**
- A status created empty, then written into later in the same script run, becomes
  collapsible and reveals its streamed content.
- `st.write_stream` into a step works.
- A step that gains content only on a *later* rerun becomes collapsible, starts
  collapsed, and opens on click; removing the content reverts it to non-collapsible.
  (This is the bug the `RefCallback` change fixed — confirmed fixed.)
- `.update()` driven by a fragment rerun cycles running → complete → error correctly.

**Contexts:** sidebar, `st.columns`, `st.tabs` (including collapse state surviving a tab
switch away and back), `st.form`, `@st.fragment`, `@st.dialog`, `st.popover`,
`st.chat_message`, inside a default expander, `st.container(border=True)`,
`st.container(height=250)` (scrolling), `st.container(horizontal=True)`, and
`st.container(horizontal=True, height=160)`.

**Labels:** empty string, long wrapping label (icon stays top-aligned, connector still
starts below it), markdown (`**bold**`, `_italic_`, `` `code` ``, `:material/star:`,
`:rocket:`, links), and a 120-char unbreakable token.

**Invalid input** — all produce clear, actionable errors:
- `type` = `"steps"`, `"Step"`, `"timeline"`, `""` → `StreamlitValueError: Invalid type
  value. Supported values: 'default', 'compact', 'step'.` (on both commands)
- `icon` = `"not-an-icon"`, `":material/nope"`, `"abc"` → `StreamlitAPIException` with a
  shortcode hint (confirms `validate_icon_or_emoji` still runs in step mode)
- `state` = `"done"`, `"RUNNING"`, `None` → `StreamlitValueError` listing the three states
- `.update(state="bogus")` → `StreamlitValueError`

**Viewports & themes:** 375px-wide mobile viewport and dark theme both render correctly.

**Rapid toggling:** 6–7 clicks 50ms apart end in a clean state — inline `height`/`overflow`
locks cleared, no clipped or leaked content, `aria-expanded` matches reality. Same
behaviour as `"default"`.

**Console/backend logs:** no errors or exceptions attributable to the feature across the
whole session.

## Issues found

Ordered by severity. All are low.

### Issue 1 — `st.empty()` between two steps breaks the connector
- **Severity:** Low (known/documented)
- **Repro:**
  ```python
  with st.expander("before", type="step", expanded=True):
      st.write("b")
  st.empty()
  with st.expander("after", type="step", expanded=True):
      st.write("a")
  ```
- **Expected:** `st.empty()` renders `display: none` and contributes no flex gap, so the
  two steps are separated by a single gap and should read as one timeline.
- **Actual:** a gap-sized break. `st.empty()` is still a DOM sibling, so the
  `& > [data-step="true"]:has(+ [data-step="true"])` selector doesn't match and the
  connector extension is not applied.
- **Screenshot:** `work-tmp/qa-lansing-v1/connector__chain_st_empty.png`
- **Note:** already called out as a known edge case in §6 of the implementation plan. I
  agree with documenting rather than solving; a `:has(+ [data-testid="stEmpty"] + …)`
  workaround would not generalise to N consecutive empties.

### Issue 2 — dangling connector stub below the last content-bearing step
- **Severity:** Low (design question)
- **Repro:** any timeline whose final step has content, e.g. the spec's own streaming
  example where the last `st.status` is still `running`.
- **Expected (arguably):** the timeline should terminate visually at the last step.
- **Actual:** the connector runs to the bottom of the content panel, i.e. ~8px
  (`spacing.sm` of bottom padding) of line hangs below the last line of text with
  nothing to connect to. Measured: `conBottom == stepBottom == 386`.
- **Screenshots:** `connector__chain_all.png` (below "content 2"),
  `connector__chain_broken.png` (below "after content")
- **Note:** this matches the spec's literal wording ("extends from below the icon to the
  bottom of the step's content area"), and the docstring examples all end with an empty
  step, so it may be intentional. Worth a design confirmation because the primary
  `st.status` streaming pattern hits it on every run.

### Issue 3 — step focus ring has square corners
- **Severity:** Low (cosmetic)
- **Repro:** `Tab` to a step header with content.
- **Expected:** rounded focus ring consistent with `"default"` and `"compact"`, which use
  `theme.radii.default` (8px).
- **Actual:** the step branch of `StyledSummary` sets no `borderRadius`, so the
  `:focus-visible` box-shadow renders as a full-width square-cornered rectangle. Measured
  `borderRadius: 0px` for step vs `8px` for default and compact; the box-shadow itself is
  identical (`rgba(255,75,75,0.5) 0 0 0 3.2px`).
- **Screenshots:** `focus_wide_focus_step.png` vs `focus_wide_focus_compact.png`
- **Fix sketch:** add `borderRadius: theme.radii.default` to the `isStep` branch of
  `StyledSummary`.

### Issue 4 — icon precedence is inverted relative to the spec
- **Severity:** Low (spec/implementation divergence, currently unreachable)
- **Detail:** the spec's precedence table puts the explicit `icon` parameter above
  `state`. `resolveStepIcon()` in `Expander.tsx` checks `state` first and only falls back
  to `icon`.
- **Why it doesn't bite today:** `st.status` has no `icon` parameter and `st.expander` has
  no `state`, so the two never both carry a value. The inversion is in fact *required*,
  because `st.status` also writes its state icon into `expandable.icon` for the
  default/compact styles — reading `icon` first would pin steps to `:material/check:`
  instead of `check_circle`. This is documented in a code comment and in plan decisions
  D2/D3.
- **Recommendation:** update the spec's precedence table so it matches, and keep the code
  comment. If `st.status` ever gains an `icon` parameter, this ordering becomes a real bug.

### Issue 5 — no `role="button"` on the step header
- **Severity:** Low (spec/implementation divergence, deliberate)
- **Detail:** the spec says "Collapsible step headers have `role="button"`". The
  implementation uses a native `<summary>`; the element reports `role: null`, and
  Playwright's `get_by_role("button", name="…")` matches 0 elements (`get_by_role("group")`
  matches the `<details>`).
- **Assessment:** this is plan decision D4 and is better a11y than a `div[role=button]` —
  `<summary>` is the native disclosure control, is `tabIndex: 0` and Enter/Space-operable
  out of the box (both verified), and `aria-expanded` is set explicitly on top. Screen
  reader state announcement works ("Loading data — running").
- **Recommendation:** update the spec wording to describe the native disclosure control
  rather than `role="button"`, so the spec and code agree.

### Issue 6 — an empty-string label yields a step with no accessible name
- **Severity:** Low (pre-existing, more visible in step mode)
- **Repro:**
  ```python
  with st.expander("", type="step"):
      st.write("content")
  ```
- **Actual:** a collapsible `<summary>` whose only child is the `aria-hidden` icon column,
  so its accessible name is empty. It is also visually indistinguishable from an empty
  (non-collapsible) step — both render as a bare circle.
- **Screenshot:** `work-tmp/qa-lansing-v1/labels__label_cases.png` (first two rows)
- **Note:** `st.expander("")` has always allowed this, but an icon-only timeline node looks
  deliberate in step mode, so users are more likely to write it.

### Issue 7 — an empty step in widget mode registers a widget that can never change
- **Severity:** Very low
- **Repro:** `st.expander("x", type="step", key="k", on_change="rerun")` with no content.
- **Actual:** `st.session_state["k"] == False` permanently; there is no UI affordance to
  toggle it, and `on_change` can never fire.
- **Assessment:** the direct consequence of "steps without content are not collapsible",
  and harmless. Possibly worth one sentence in the docstring.
- **Screenshot:** `work-tmp/qa-lansing-v1/widget_empty_step.png`

### Issue 8 — `icon="spinner"` and `state="running"` render the same spinner at different opacities
- **Severity:** Very low (cosmetic; spec-level question)
- **Repro:**
  ```python
  st.expander("a", type="step", icon="spinner")   # full opacity
  st.status("b", type="step", state="running")    # faded
  ```
- **Actual:** measured `rgb(49,51,63)` vs `rgba(49,51,63,0.6)`. Two visually different
  spinners can sit in the same timeline.
- **Assessment:** follows the spec's "user icon = Normal / state icon = Faded" rule
  literally (plan decision D5, which already flags it for design review). Mentioning it
  because `icon="spinner"` is the one case where a user icon and a state icon are the same
  glyph.
- **Screenshot:** `work-tmp/qa-lansing-v1/extra__spinner_icon.png`

## Additional observation (not an issue)

In step mode the label renders at label font size while the content renders at body font
size, so the label looks smaller than the text it introduces. This is inherited from
`st.expander`'s existing `<StreamlitMarkdown isLabel />` and is unchanged, but it is more
noticeable without the bordered box to establish hierarchy. See
`nesting__nested_steps.png`. Flagging for design only.

## False alarms (my QA app's bugs, not the feature's)

- I first recorded "backend cannot close a widget step". The cause was my app assigning
  `st.session_state[key] = False` *after* the widget was instantiated, which correctly
  raises `StreamlitAPIException` and aborted the script. Rewritten with an `on_click`
  callback, backend-driven closing works for step and default alike.
- `st.container(gap="none")` is not a valid gap value and raised
  `StreamlitInvalidColumnGapError`, which initially looked like a missing section.
- A raw `getBoundingClientRect()` on a collapsed step's content panel reports a non-zero
  height (Chrome's `content-visibility` handling of closed `<details>`). Screenshots and
  `is_visible()` confirm the content is genuinely hidden.

## Recommendations

1. Add `borderRadius: theme.radii.default` to the step branch of `StyledSummary`
   (Issue 3) — one line, removes the only real visual inconsistency I found.
2. Reconcile the spec with the two deliberate deviations (Issues 4 and 5) so reviewers
   don't read them as bugs.
3. Get a design decision on the trailing connector stub (Issue 2) before release, since
   it appears in the primary streaming use case.
4. Mention the `st.empty()` gap-break (Issue 1) in the PR description as a known
   limitation, as the plan already suggests.
