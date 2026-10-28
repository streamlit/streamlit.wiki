# QA Report: `st.radio(type="cards")` (#16495)

## Summary
- **Date:** 2026-10-28
- **Branch:** `worktree-tender-greeting-hopper` (uncommitted changes on base `e12f323546`)
- **Automated browser checks:** 34 scenarios x 3 engines (Chromium, Firefox, WebKit), plus a default-style A/B against nightly, custom-theme renders, unit tests, and the branch's own E2E tests
- **Passed:** 32 of 34 scenarios in every engine
- **Failed:** 2 (E6 layout, E7c keyboard activation of caption links)
- **Blocked:** 0
- **Not product bugs:** a Firefox F6 (fragment) failure on the first full run came from harness timing. F6 passed 3 out of 3 reruns in isolation.

## Overall status
**FAIL (one High-severity layout issue).** Widget semantics, a11y naming, keyboard, theming, and default-style parity all hold up well. However, horizontal cards with the default `width="content"` become unreadable in common narrow parents.

Artifacts: `work-tmp/qa/` (`test-plan.md`, `test_app.py` with a `?only=<section>&rtype=cards|default` switch, `qa_test.py`, `ab_test.py`, `probe_wrap.py`, `probe_label_link.py`, `explore.py`) and screenshots in `work-tmp/qa/shots/`.

## Issues found

### Issue 1: Horizontal cards with `width="content"` break words letter by letter in narrow parents
- **Severity:** High. `width="content"` is the default, so `horizontal=True` alone hits this.
- **Test ID:** E6 (fails in all 3 engines). Also seen in V4 (sidebar) and V12 (columns).
- **Description:** In content mode, the group is `grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr)`, so columns shrink without a floor. Card titles inherit `word-break: break-word` / `overflow-wrap: break-word` from the markdown label, so their min-content width collapses and words break between letters:
  - Sidebar (260px), `["Small", "Medium", "Large"]` gives 81px cards reading "Sm/all", "Med/ium", "Lar/ge". With captions, one word fragment per line ("For/indi/vid/ual/s/gett/ing/...").
  - `st.columns(3)` (224px column), `["One", "Two", "Three"]` gives 69px cards reading "O/n/e", "T/w/o", "T/hr/e/e".
  - Main area (704px), 8 options `"Option 1".."Option 8"` gives 81px cards with "Opti/on 1" (3 lines in Firefox).
  - The default style handles all three cases cleanly. In the same column, `One/Two/Three` fit on one row (`shots/col_content_default_style.png`), and default horizontal radios wrap whole options with flex-wrap.
- **Steps to reproduce:**
  1. `with st.sidebar: st.radio("Size", ["Small", "Medium", "Large"], type="cards", horizontal=True)`
  2. Or `c1, c2, c3 = st.columns(3)`, then `with c1: st.radio("x", ["One", "Two", "Three"], type="cards", horizontal=True)`
  3. Or `st.radio("x", [f"Option {i}" for i in range(1, 9)], type="cards", horizontal=True)` in the main area.
- **Expected:** Cards stay legible. They should wrap or stack (as `width="stretch"` does) instead of squeezing below one word.
- **Actual:** Cards shrink to about 70-80px, and labels and captions break mid-word. The stacking media query only triggers at viewport width ≤ 640px, not at container width.
- **Measured:** `grid-template-columns: 81px x 8` (main), `81.3px x 3` (sidebar), `69.3px x 3` (column). Title `<p>` has `overflow-wrap: break-word; word-break: break-word`. Source: `work-tmp/qa/probe_wrap.py`.
- **Screenshots:** `work-tmp/qa/shots/issue1_sidebar_content.png`, `issue1_columns_content.png`, `issue1_eight_content.png`, `chromium/e6_eight_content.png`, `theme-teal/sidebar-light-1280.png` (it reproduces under a custom theme too).
- **Note:** The design doc lists "a narrow desktop parent gets squeezed cards" as an accepted trade-off. It did not anticipate per-letter breaking. Possible directions, for the implementer to decide:
  - Give content-mode tracks a word-level floor, e.g. `minmax(min-content, 1fr)` with titles that do not break inside words.
  - Fall back to the `auto-fit` wrapping grid when the parent is narrower than n x the widest card.
  - Switch content mode to a flex-wrap row whose items do not shrink below their longest word.

### Issue 2: Caption links in cards look and focus like links but don't work, and Enter/Space on them changes the selection
- **Severity:** Medium (a11y/behavior)
- **Test ID:** E7c (fail), E7b (documented trade-off)
- **Description:** In cards mode the caption sits inside the `<label>`. A caption link (`"Caption with [docs link](...)"`) is still rendered and styled as a link and is still in the Tab order. However:
  - A mouse click selects the card and does not open the link. This is the documented trade-off.
  - Keyboard: focusing the link and pressing **Enter** or **Space** does not open it. Instead, it **selects that card and triggers a rerun** (and `on_change`). Keyboard users get a focusable control that does something other than what it announces.
  - In the default style, the same caption link opens with click and with Enter, and does not change the selection (#16811 behavior).
  - Option-label links in the default style already select instead of navigating, so that part is pre-existing. Cards newly extends it to captions.
- **Steps to reproduce:**
  1. `st.radio("x", ["A", "B"], captions=["", "See [docs](https://docs.streamlit.io)"], type="cards")`
  2. Tab to the "docs" link (or `link.focus()`), then press Enter.
- **Expected:** The link opens, or the link is not presented as a link (not focusable, not link-styled). Open question 5 in the plan suggests `disableLinks` for card captions.
- **Actual:** No navigation. Option B becomes selected and the app reruns.
- **Evidence:** `probe_label_link.py` output:
  - `cards docs link space opens=False -> value md: Has a link in label`
  - `default docs link enter opens=True, checked value after=0` (from E7c)

### Issue 3: Caption text in cards can't be selected or copied, and shows a pointer cursor
- **Severity:** Low (documented trade-off, listed for visibility)
- **Test ID:** I5
- **Description:** Dragging across a card caption selects nothing (`getSelection() == ''`). The computed cursor on the caption is `pointer`. In the default style, the same drag selects "Advanced controls and support" with an `auto` cursor. A drag that starts on a caption does not change the selection either, which is good.

### Issue 4: Multi-line card titles center the radio dot on the whole title block
- **Severity:** Low (polish; same mechanism as the default style)
- **Description:** When a title wraps (long labels, or narrow cards from Issue 1), the dot sits at the vertical middle of the title block, not on the first line. Cards make this more noticeable than the default list. See `work-tmp/qa/shots/obs_multiline_dot.png` ("Long h content": the dot sits beside line 2-3 of a 4-line title).

### Issue 5: New E2E snapshot baselines are missing
- **Severity:** Low (process)
- **Description:** `e2e_playwright/__snapshots__/linux/st_radio_test/` has no `st_radio-cards*` images. The 4 new names (`st_radio-cards`, `st_radio-cards_horizontal`, `st_radio-cards_disabled`, `st_radio-cards_states`) add 18 images, so CI needs the `update-snapshots` label. The non-snapshot test `test_radio_cards_behavior` passes locally in all 3 engines.

## Test results

### Passed tests (all 3 engines unless noted)
| ID | Scenario | Notes |
|----|----------|-------|
| F1 | Click card title | Selects, exactly one rerun |
| F2 | Click caption text, card corner padding, empty stretched area | All select |
| F3 | `index=None` vertical and horizontal | No card checked, value `None`, click selects |
| F4 | Disabled (selected and unselected) | Forced clicks ignored, no rerun, `cursor: not-allowed` |
| F5 | Inside `st.form` | No rerun until submit; submitted value correct |
| F6 | Inside `@st.fragment` | Fragment runs 1->2, script runs unchanged (one Firefox flake, then 3/3 pass) |
| F7/F15 | `on_change` + `args`; re-clicking the selected card | One callback per change; re-click causes no rerun and no callback |
| F8 | `on_change="ignore"` | No rerun on click; next rerun returns the new value |
| F9 | Session state preset, `on_click` set, set to `None` | Cards reflect state; the `None` reset clears the tint |
| F10 | `bind="query-params"` | Click writes `plan=Pro`; `?plan=Enterprise` preselects; an invalid URL value falls back to the default |
| F11 | Toggle `type` on a keyed widget | Value S3 kept across cards->default->cards; border 1px->0px->1px, so no stale card styles |
| F12 | Toggle `type` on an unkeyed widget | Resets to the first option (new element id, as designed) |
| F13 | `format_func` with dicts; int options | Object returned, `int` preserved |
| F14 | `persist_state="page"` + conditional hide | Value restored |
| E1/E2 | Invalid `type`: `"pills"`, `"Cards"`, `None`, `1`, `["cards"]`, `""`, `"card"`, `" cards"`; positional `type` | All raise `StreamlitValueError: Invalid type value. Supported values: 'default', 'cards'.` Uncaught, it shows in `stException`. Positional use raises `TypeError` (keyword-only) |
| E3 | Empty options | "No options to select." rendered as one disabled card; returns `None` |
| E4 | Whitespace caption, captions shorter/longer than options | Whitespace = no caption (no `aria-describedby`), extras ignored, no spacer, equal heights |
| E5 | Long labels/captions, 102-character unbreakable word | No overflow outside any card (vertical, content, stretch) |
| E7 | Markdown, material icons, emoji, `code`, LaTeX, links | Accessible names and descriptions identical to the default style (e.g. "rocket_launch icon Launch now" / "Deploy immediately.") |
| E8 | `label_visibility` hidden/collapsed, `help` | Collapsed group keeps accessible name "Collapsed label"; tooltip shows |
| I1/I2 | Tab into vertical group; arrows | Tab lands on the selected card with `data-focus-visible` and focus ring; Up/Down/Right wrap around |
| I2b | Arrows across a wrapped 8-card stretch grid (2 rows) | Linear order (Right/Down next, Left/Up previous); ArrowDown does not jump rows, matching RAC radio semantics |
| I6 | `index=None` keyboard | Tab focuses the first card without selecting it (hover tint + 0.2rem ring); Space selects |
| I3 | A11y name/description | `name == label`, `description == caption`, no `aria-describedby` without a caption, no duplicate DOM ids, aria snapshot matches |
| I4 | Touch tap on caption (390x844, `has_touch`) | Selects; card height 69px (single-line cards are 46px, at least 44px) |
| V2 | Dark theme | Borders, tint (`rgba(primary, .1)`), hover and disabled are legible (`shots/*-dark-1280.png`) |
| V3 | Custom themes: purple + `baseRadius=full` + `baseFontSize=14` + `baseFontWeight=300`; dark teal + `baseRadius=none` + `borderColor` + sidebar bg | Tokens flow through (radius, primary, border, font size). With weight 300, the semibold title renders at 400, so the hierarchy is subtle but correct (`shots/theme-purple/`, `shots/theme-teal/`) |
| V5 | Viewports 375 / 640 / 641 / 800 | Content-horizontal stacks at ≤ 640px (matches `st.columns`), not at 641. Stretch wraps to 2 per row at 375 |
| V6 | Equal widths/heights | Within 1px for H content, H stretch, V stretch (704), V 300px (300), V content (244); H 400px wraps 2+1 |
| V7 | State styles | Hover `darkenedBgMix15`; selected = primary border + 10% tint + 1px inset ring; selected + hover unchanged; disabled + selected = neutral border + faded fill, no ring |
| V8 | Focus ring in sidebar and bordered container | Fully visible, not clipped (`chromium/v8_*_focus.png`) |
| V10 | Forced colors | Selected card gets a `solid 2px` outline; unselected has none |
| V11 | **Default-style regression A/B** vs `streamlit-nightly==1.66.2.dev20261027` (prod builds, 10 default radios incl. horizontal, captions, disabled, `index=None`, empty, markdown, stretch, collapsed + help; plus hover and keyboard-focus states) | Chromium and Firefox, light and dark: **computed styles identical on every node**. Pixels identical except one 2x6px spot on the focus shot with a max channel delta of 1/255 (anti-aliasing) |
| V12 | Popover, expander, bordered container, horizontal container, columns (stretch/vertical) | Render and select correctly (content-horizontal in columns: see Issue 1) |
| I5 (console) | Browser console and logs | Only the known "Cannot send rerun backMessage when disconnected" / font-preload / ws-close noise. No React warnings. Backend tracebacks come only from the intentional invalid-`type` section |

### Failed tests
| ID | Scenario | Issue | Screenshot |
|----|----------|-------|------------|
| E6 | 8 options horizontal, `width="content"` (also sidebar/columns) | Issue 1: mid-word breaking | `shots/issue1_*.png`, `shots/chromium/e6_eight_content.png` |
| E7c | Enter/Space on a focused caption link | Issue 2: selects the card, no navigation | n/a (probe output) |

### Blocked tests
None.

### Other verification
- Python unit tests: `radio_test.py`, `agent_spec_coverage_test.py`, `agent_description_session_test.py` give 708 passed.
- Frontend unit tests: `shared/Radio/Radio.test.tsx` and `widgets/Radio/Radio.test.tsx` give 86 passed.
- Branch E2E: `test_radio_cards_behavior` and `test_radio_has_correct_default_values` pass in Chromium, Firefox and WebKit (`make run-e2e-test st_radio_test.py` with `-k`).

## Recommendations
1. Fix Issue 1 before merge. Content-mode horizontal cards need a word-level minimum width plus a wrap/stack fallback by container width, not only by viewport width. Add an E2E bounding-box check: 3 cards in the sidebar or a 3-column layout, with the title height equal to one line.
2. Decide on caption links in cards (Issue 2). Either render captions with links disabled (non-focusable, plain text) or keep links working. At minimum, keyboard activation of a focused link should not silently change the selection. If it stays, document it in the `type` docstring.
3. Optionally align the dot to the first title line in cards (`align-items: flex-start` with a line-height-based offset) so wrapped titles look intentional.
4. Add the `update-snapshots` label in CI for the 4 new snapshot names.

## Notes
- Design-intended behaviors confirmed and not counted as bugs:
  - Unkeyed widgets reset when `type` changes.
  - Stretch/pixel grids can leave an orphan card on the last row (e.g. `width=400` gives 2+1).
  - Content-mode stacked cards at ≤ 640px keep the widest-card width, not the full width.
  - An empty-string option label renders a 40px card (vs 46px).
- Selected-card tint is translucent, so in the sidebar it mixes with the sidebar background (plan open question 2). It looked fine in the default and custom sidebar colors tested.
- Running locally: `make debug work-tmp/qa/test_app.py`, then `STREAMLIT_APP_URL=<url> PYTHONPATH=. uv run python work-tmp/qa/qa_test.py <chromium|firefox|webkit> [ids]`. The A/B needs the nightly on 8651 and the branch prod build (`--global.developmentMode=false`) on 8652.
- All servers started for QA have been stopped. No source files were modified.
