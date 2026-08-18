# Spec verification: `type="step"` for `st.expander` and `st.status`

Spec: `specs/2026-04-21-expander-status-step-type/product-spec.md`
Plan: `work-tmp/expander-status-step-type-implementation-plan.md`

Every requirement in the spec's **Proposal** section is checked below against the
implementation, with the covering test named.

## API

| Spec requirement | Status | Evidence |
|---|---|---|
| `type` parameter on `st.expander` | Met (extended) | `layouts.py:1107` |
| `type` parameter on `st.status` | Met (extended) | `layouts.py:1863` |
| Default is `"default"` | Met | both signatures |
| Keyword-only | Met | already after `*` on both commands |
| Invalid values raise a clear error | Met | `StreamlitValueError` listing all three values; `layouts_test.py` |

**Divergence — the parameter already existed.** The spec writes the signature as
`type: Literal["default", "step"] = "default"`, but `type` already ships with
`"default"` and `"compact"`. The implemented signature is therefore
`Literal["default", "compact", "step"]`. This matches the spec's stated intent: it
explicitly frames `type="step"` as using "the same `type` parameter pattern,
allowing future values like `type="compact"` to coexist" (spec lines 29-31).

## Visual design

| Spec requirement | Status | Evidence |
|---|---|---|
| Icon column on the left | Met | `StyledStepIconColumn` |
| Vertical connector line | Met | `StyledStepConnector` |
| Content indented to the right | Met | `StyledDetailsPanel` step branch, `paddingLeft: icon column + gap` |
| No border/box | Met | `hasBorder={false}` for step; `Expander.test.tsx` asserts no `border-style: solid` |

## Icon precedence (default, non-hover state)

All five rows of the spec's precedence table are covered by an `it.each` in
`Expander.test.tsx` plus `test_step_status_states_are_announced` in E2E.

| Condition | Icon | Style | Status |
|---|---|---|---|
| `icon` set explicitly | user icon | normal (`bodyText`) | Met |
| `state="running"` | animated spinner | faded | Met |
| `state="complete"` | `:material/check_circle:` | faded | Met |
| `state="error"` | `:material/error:` | error color (`redTextColor`) | Met |
| no icon, no state | `:material/circle:` | faded | Met |

**Implementation note.** The precedence is evaluated on the proto `state` field
rather than the icon string, because `st.status` encodes its state *into*
`expandable.icon` for the default and compact styles. `st.status` has no `icon`
parameter and `st.expander` has no `state`, so the two inputs never collide. The
backend still sends `:material/check:` in `icon`; only step mode upgrades it to
`check_circle`, which keeps default/compact rendering pixel-identical.

## Hover behavior

| Spec requirement | Status | Evidence |
|---|---|---|
| Chevron appears on hover for steps with content | Met | `test_step_reveals_chevron_on_hover` |
| Chevron replaces the state icon | Met | same test asserts the state icon becomes not-visible |
| Replacement applies even when a user icon is set | Met | the swap is unconditional in CSS; no icon-source branch exists |
| Keyboard focus also reveals the chevron | Met | `test_step_reveals_chevron_on_keyboard_focus_and_toggles_with_enter` |
| Direction reflects state | Met | `keyboard_arrow_down` open, `keyboard_arrow_right` closed |

Implemented as a CSS `:hover` / `:focus-visible` swap rather than React state, so
keyboard focus works without an extra render. jsdom does not evaluate those
pseudo-classes, so the unit test asserts the chevron is mounted-but-hidden and the
reveal itself is covered in E2E.

## Connector line

| Spec requirement | Status | Evidence |
|---|---|---|
| Extends from below the icon to the bottom of the content area | Met | screenshots; `StyledStepConnector` |
| Consecutive steps read as one continuous line | Met | `st_expander-step_basic` snapshot (light + dark) |
| Empty steps render no connector | Met | `test_step_with_content_collapses_and_expands` negative assertion |
| Empty step between two content steps → two segments | Met | `st_expander-step_empty_between` snapshot + count assertion |
| Non-step element between steps terminates the chain | Met | `st_expander-step_broken_chain` snapshot |
| Tracks a non-default container `gap` | Met | `st_expander-step_custom_gap` snapshot |

The gap between adjacent step blocks is bridged by a CSS custom property that the
parent flex container — the only component that knows the gap — sets on step
children that are directly followed by another step. The `:has(+ ...)` scoping is
what produces the terminate-on-interruption and no-dangling-stub behavior for free.

Measured at the default container gap, the connector stops **2px** short of the
next step's icon (reads as continuous). Without the bridging it would stop **18px**
short, i.e. a visible break above every icon. Keeping the line continuous was
confirmed as the intended behavior.

Worth noting for reviewers: the earlier `st.steps()` draft
([#13918](https://github.com/streamlit/streamlit/pull/13918)) did not need this,
because it owned a dedicated gapless container and drew vertical spacing from
padding *inside* each step, which the connector spanned. That option is unavailable
to `type="step"`, whose steps are independent sibling blocks in an ordinary
vertical container with a user-configurable `gap` — which is the practical cost of
the spec's "implicit grouping" choice.

**Known edge case (documented, not fixed).** `st.empty()` between two steps breaks
the chain even though it contributes no visual gap, because it is `display: none`
but still a DOM sibling.

## Collapsibility

| Spec requirement | Status | Evidence |
|---|---|---|
| Steps with content collapse on header click | Met | `test_step_with_content_collapses_and_expands` |
| Collapsed steps still show icon and label | Met | header renders in both states |
| Steps without content are not collapsible | Met | separate render path with no `<details>`; negative assertions in both unit and E2E tests |

## Accessibility

| Spec requirement | Status | Evidence |
|---|---|---|
| Header behaves as a button, responds to Enter/Space | Met (via `<summary>`) | `test_step_reveals_chevron_on_keyboard_focus_and_toggles_with_enter` |
| Exposes `aria-expanded` | Met | asserted in unit and E2E tests |
| Standard Streamlit focus ring | Met | `theme.shadows.focusRing` on `&:focus-visible`, inherited from the shared summary styles |
| State conveyed to screen readers, e.g. "Loading data — running" | Met (different mechanism) | `test_step_status_states_are_announced` asserts the accessible name |

**Divergence 1 — `<summary>` instead of `role="button"`.** The spec asks for
`role="button"`. The implementation keeps the native `<details>`/`<summary>`
disclosure control, which is the semantically correct element for expand/collapse,
gives Enter/Space handling for free, and satisfies `frontend/AGENTS.md`'s "prefer
semantic HTML for interaction" rule. It also preserves the existing expander
machinery unchanged: the height animation, backend-driven `expanded` sync,
`.update()`, widget mode (`on_change="rerun"`), `key`-based persistence, and
`inert` find-in-page handling.

**Divergence 2 — visually hidden text instead of `aria-label`.** The spec
prescribes an `aria-label` combining label and state. The implementation appends
the state as visually hidden text inside the header instead, which yields the same
accessible name ("Loading data — running") while being strictly better in two
ways: it keeps the *rendered* markdown label as the accessible name instead of
flattening the raw markdown source, and it also reaches steps without content,
which are plain `<div>`s and would silently ignore an `aria-label`.

The step icon column is `aria-hidden` because it only restates what the hidden
state text and `aria-expanded` already convey — and because Material icons would
otherwise leak their ligature name into the accessible name ("circle Loading
data").

## Preserved existing behavior

| Feature | Status | Evidence |
|---|---|---|
| `st.expander`: `expanded`, `icon`, `width` | Met | `st_expander_step_type.py` `steps_params` group |
| `st.expander`: `key` persistence and `on_change="rerun"` | Met | `steps_widget` group + `test_keyed_step_persists_expanded_state_and_reruns` |
| `st.status`: `state`, `expanded`, `.update()` | Met | `steps_status` group; `layouts_test.py` |
| `st.status` auto-transition running→complete/error on exit | Met | `layouts_test.py` asserts the transition preserves `type=STEP` |
| `type="default"` / `"compact"` unchanged | Met | all 29 existing expander/status E2E snapshots verified byte-identical against pre-change baselines; regression cases in `Expander.test.tsx` |

## Out of scope, per the spec

`description` parameter, `type="compact"` (already shipped), horizontal timelines,
step numbering, and a standalone `st.steps` container are all correctly absent.

## Open questions for review

QA (`work-tmp/expander-status-step-type-qa-report.md`) returned **PASS** with eight
low-severity findings. One was a real inconsistency and is fixed: the step header
had a square focus ring where `"default"` and `"compact"` round theirs. The rest are
either deliberate divergences (documented above) or the items below.

0. **Trailing connector stub.** When the last step in a timeline has content, the
   connector runs to the bottom of its content panel, leaving roughly 8px of line
   with nothing to connect to. This is the spec's literal wording ("extends from
   below the icon to the bottom of the step's content area"), and the spec's stated
   way to terminate a timeline is a trailing empty step — which every docstring
   example does. Worth confirming, because the primary `st.status` streaming pattern
   ends on a content-bearing step on every run.
1. **User icon tone.** The spec's precedence table gives a user-supplied `icon`
   "Normal" styling while every state icon is faded. Followed literally, but a
   normal-weight icon beside faded neighbours in the same timeline looks
   inconsistent. Worth a design call. The sharpest case QA found is
   `icon="spinner"` next to `state="running"`: the same glyph at two different
   opacities.
2. **Step label size.** A step uses the standard expander label size, so the label
   reads slightly smaller than its own body content. This matches `st.expander`
   but differs from the bold step labels in the earlier `st.steps` draft
   ([#13918](https://github.com/streamlit/streamlit/pull/13918)).
3. **Spec self-inconsistency.** The ASCII diagram (spec lines 118-131) draws a
   connector under a step that appears to have no content, contradicting the prose
   at lines 159-161. The implementation follows the prose and reads that step as
   having collapsed content.
