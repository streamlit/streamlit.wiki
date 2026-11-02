# QA Report: `help` on `st.Page`

## Summary
- **Date:** 2026-11-02
- **Branch:** `lukasmasuch/page-help` @ 0271f61c0d (4 commits on `lukasmasuch/meta-tags-description`)
- **Build under test:** fresh prod bundle from HEAD (`make frontend-fast`, `lib/streamlit/static` is gitignored), served with `--global.developmentMode=false`. Baseline: `streamlit-nightly==1.66.2.dev20261030` (develop merge-base is 2026-10-31; the spec branch only adds spec files).
- **Browsers:** Chromium for everything; Firefox and WebKit for the timing/keyboard matrix and R1.
- **Scenarios:** ~95 browser checks (×3 engines for the timing matrix), 23 `st.page_link` inheritance cases, agent API/schema, DOM/pixel/style A/B across 10 nav views, unit + E2E suites.
- **Result:** 0 blockers, 3 should-fix (2 product, 1 CI), 4 minor, several notes.
- **Overall status:** PASS with should-fix items. The core contract works: delays, warm-up, keyboard, touch, accessible description, page_link inheritance, snapshot/schema, and no-help pages unchanged.

> **Follow-up:** Issues 1, 2, 4, 5, 6 and 7 were addressed after this report. See [implementation-divergences.md](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/implementation-divergences.md) ("Changes after QA") and the [screenshots](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/screenshots.md) taken after the fixes.

Artifacts: the QA run kept its scripts, JSON dumps and screenshots locally in `work-tmp/qa/page-help/`. Only three screenshots are uploaded here, under [`qa-screenshots/`](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/screenshots.md): `E1_long_800.png`, `R1_first_open.png` and `V2_mobile_after_tap.png`. Other evidence files named below were not uploaded. No product code changed, nothing committed, all QA servers stopped, `git status` clean.

## Open risks you asked about

| # | Risk | User-visible? | How bad | Evidence |
|---|------|---------------|---------|----------|
| 1 | First keyboard open of a top-nav dropdown: the focused item's tooltip opens, then closes | **Yes.** Reproduced 100%: every dropdown instance (section and "N more"), once per page load, in Chromium and Firefox. The opening key doesn't matter (ArrowDown, ArrowUp, Enter, Space). The popup is painted for 2 frames, first at the wrong spot (x=131,y=8, over the top bar), then beside the menu. It is removed 4–20ms later. Second and later opens work. An in-app page switch does not re-arm it. Mouse open + ArrowDown works. | **Minor.** A flicker, then the first focused item has no tooltip until the user arrows away and back. The accessible description is unaffected. | `browser/out/t2_results_r1.json`, `t7_r1_scope.py` output, `R1_first_open.png` |
| 2 | Click a nav item, pointer left still | **Yes, but not "immediately".** The hover timer that started on pointer enter is not cancelled by the click. With a click 300ms after entering, the tooltip pops up about 700ms later on the new page (sidebar 694ms, top bar 698ms). If the tooltip was already open at click time, it stays open on the new page until the pointer moves. No warm-up gets stuck: the next hover elsewhere has the full 1000ms (1002–1004ms), and button help keeps 500ms after a dropdown click (503ms). `st.button(help=)` behaves the same way (tooltip 354ms after the click), so this is existing Tooltip behavior. | **Minor.** People click nav items far more often than help buttons, so a sentence popping up right after navigating will be noticed by anyone who clicks through pages with the mouse resting on the nav. | `t2_results_r2.json`, `R2a_after_click.png`, `R2h_topbar_after_click.png` |
| 3 | Keyboard-held tooltip coexisting with a hovered one when the menu mounts under the cursor | **No coexistence.** Sampled every frame across keyboard open under a resting pointer, hover over another item while focus-held, overflow menu + resize re-layout, and a 6-rerun loop: never more than 1 popup (`max_open: 1`). One side effect: when the menu mounts under a resting pointer, Chrome fires pointerover, and warm-up hands the popup to the hovered item ("Headcount by team.") while focus is on Costs. | **Note.** The popup sits next to the hovered row, so it isn't misleading. | `t2_results_r3.json`, `R3_mismatch.png` |
| 4 | Help tooltip while the app is disconnected (`widgetsDisabled`) | **Yes.** Nav help still opens on hover and on keyboard focus while "Connecting". Links have `pointer-events: none`, but the Tooltip trigger wrapper still receives hover. This matches `st.page_link` and `st.button` help, which also open while disconnected. Once the "Connection error" modal appears it blocks all hover. After closing it, all three show tooltips again. | **Note.** Consistent with other help; showing what a page is while offline is harmless. | `t6_results.json` (R4), `R4_after_closing_dialog.png` |
| 5 | Markdown links inside help | **Mouse:** clickable in the sidebar and on top-bar items (new tab opens on docs.streamlit.io). **Not clickable inside a top-nav dropdown or "N more" menu** (Issue 2). **Keyboard:** never reachable. Tab goes from the item to the next nav link, and the hidden description and the portal popup add no tab stops. **Screen reader (Chrome AX tree):** described once. The link has the description, the popup is `aria-hidden` and absent from the AX tree, and the hidden copy isn't exposed as content. axe reports no `aria-hidden-focus` violation with the popup open. | See Issue 2 and Issue 5. | `t3_results.json`, `t5_results_*.json`, `t6_results.json`, `R5_links_tooltip.png`, `R5f_dropdown_link_tooltip.png` |

## Test results

### Passed
| ID | Scenario | Evidence |
|----|----------|----------|
| F1 | Sidebar nav hover delay | 1006ms Chromium / 1019 Firefox / 1015 WebKit; no tooltip at 600ms hover-then-leave |
| F2 | page_link inherited help delay; button help | 505 / 518 / 519ms; button 505ms |
| F3 | Warm-up to adjacent nav item | 2–5ms, single popup after swap; closes after leaving |
| F2c | Warm-up crosses types (page_link → nav item) | nav opened 3ms after a page_link tooltip, per the spec's shared warm-up |
| F-sweep | Pointer sweeping across 8 items on the way to content | no tooltip |
| F4 | Keyboard Tab focus | opens in 5–18ms; Shift+Tab opens the previous item; Escape closes; one popup while tabbing (all 3 engines; WebKit needs Alt+Tab on macOS) |
| F5 | Top-bar item | 1007ms, popup below the item, warm-up 2ms |
| F6/F7 | Section dropdown + "N more" overflow (19 more at 800px) | popup right of the item, above the menu |
| F8 | External-URL page with help | sidebar tooltip "Opens the Streamlit docs.", `target=_blank` kept, description present |
| F9 | Hidden page with help | no nav item; `st.page_link(hidden)` shows "Hidden page help." |
| F10 | page_link inheritance in the browser (7 cases) | Page object, explicit, `help=""` (no hover target), hidden page, external URL string (none), external Page object, help with link: all as specified (`t11_page_link.json`). Backend fork: 23 AppTest + live-snapshot cases incl. registered path spellings (`./`, `Path`, `sub/../`), shared script (first registered wins for label and help), external URL string with a matching external Page registered (inherits nothing), `help="   "` clears |
| F11 | Agent API `pages` / `page` / `unknown_page` | help only when set, verbatim Markdown; hidden pages listed with help; no key for unset/whitespace; `unknown_page` `error.pages` carries help; `page_link` nodes expose the effective help; `pages/` MPA has no help keys |
| F12 | `/_stcore/agent/openapi.json` | `openapi-spec-validator` OK; `Page.help` optional string with a description; real responses validate and every key is documented; `help: 5` rejected |
| F13 | `pages/` directory MPA | DOM, styles, pixels identical to nightly; no `stTooltipHoverTarget` / `aria-describedby` |
| F14 | `Page.help` normalization | None/""/"   "/"\n\t \n"/NBSP → ""; dedent only (trailing spaces kept); non-str coerced (`5` → "5"); works without a script-run ctx; mypy + ty pass |
| E2 | Markdown: bold, code, link, material icon, emoji, colored text, strikethrough | rendered in the popup (`MD_*.png`) |
| E5 | No tooltip for Home (no help), "Plain", whitespace-only help | no hover target |
| E6 | Tooltip open across 6 reruns (Navigation re-sent) | no flicker, never removed |
| V1 | Dark theme | readable (`V1_dark_sidebar_tooltip.png`, `V1_dark_top_tooltip.png`, `baseline/dark/*`) |
| V2 | Mobile 390×844 touch | tap navigates with 0 popups; long-press (CDP touch, 1.5s) 0 popups; desktop-width touch tap 0 popups (button help still opens on tap, as before); description present on all 7 help links |
| V3 | No-help nav vs nightly | normalized DOM, 28-prop computed styles, rects, pixels identical in sidebar, >10-page collapsed/expanded, top bar, both dropdowns, "N more" at 1280/1000/800 |
| V4 | Help vs no-help layout | pixel-identical rows, focus ring not clipped, ellipsis, icons; rc-overflow split identical at 43 widths (780–1620px) |
| A11y | Accessible description | Playwright accname and Chrome AX description match the rendered text (see Issue 5 for Chrome spacing); no description on items without help |
| Console/logs | Browser console errors/warnings over sidebar, top, many-pages + dropdown keyboard use | 0; no server exceptions |
| Tests | Branch unit tests (937 pass), `st_navigation_help_test.py` 2/2, `agent_api_interact_test.py` 7/7 | `backend/unit-tests.log`, `backend/e2e-*.log` |

### Failed / issues
| ID | Scenario | Issue | Evidence |
|----|----------|-------|----------|
| E1 | Long help at 900px / 800px | popup overflows the viewport on the right (Issue 1) | `E1_long_800.png`, `t5_results_*.json` |
| R5f/R5h | Help link inside a dropdown / "N more" item | click closes the menu, link not followed (Issue 2) | `R5f_dropdown_link_tooltip.png`, `t5`/`t6` results |
| R1 | First keyboard open of each dropdown | tooltip flickers and closes (Issue 4) | `t2_results_r1.json` |

### Blocked
None. Not covered: real screen readers (NVDA/VoiceOver), real iOS/Android devices, host-driven `SET_INPUTS_DISABLED` (the disconnected state was used as a proxy).

## Issues found

### Issue 1: Long nav help overflows the viewport at narrow desktop widths
- **Severity:** should-fix
- **Test ID:** E1
- **Description:** The nav tooltip is the only `Placement.RIGHT` user of the shared Tooltip. `useFloatingOverlay` has `flip` + `shift` but no width constraint. `shift` only moves along the y axis for a right placement, and `flip` to the left has even less room. A help long enough to reach the 672px max width gets cut off at the right edge whenever the viewport is narrower than about sidebar + 672px (~970px).
- **Steps to reproduce:** `st.Page(..., help=<~300-char sentence>)` in the sidebar; set the window to 800px wide (sidebar still expanded); hover the item for 1s.
- **Expected:** the popup wraps inside the viewport (or flips below).
- **Actual:** popup at x=290, width 672, so its right edge is at 962px on an 800px viewport and the text is clipped.
- **Screenshot:** `work-tmp/qa/page-help/browser/out/E1_long_800.png`
- **Suggested fix:** in Tooltip, add a Floating UI `size` middleware that caps `maxWidth` to `availableWidth` (the text then wraps onto more lines), or give the nav tooltip fallback placements (`flip({fallbackPlacements: ["bottom", "top"]})`). The spec says "one or two sentences", but there is no length limit.

### Issue 2: Links in help can't be clicked inside top-nav dropdown / overflow menus
- **Severity:** should-fix
- **Test ID:** R5f, R5h
- **Description:** The tooltip popup is portaled outside the menu. `TopNavSection`'s `useOverlayDismissal` capture-phase `pointerdown` handler treats a press inside the popup as an outside click. It closes the menu, which unmounts the item and its tooltip before `click`, so the link never fires. This works in the sidebar and on top-bar items.
- **Steps to reproduce:** `position="top"`, a section page with `help="See [the docs](https://docs.streamlit.io)."`. Open the section, hover the item 1s, move into the popup, click the link.
- **Expected:** docs open in a new tab (as in the sidebar).
- **Actual:** the menu closes, there is no new tab, and the app URL is unchanged (`'new_page': 'no new page: TimeoutError', 'menu': 0`).
- **Screenshot:** `R5f_dropdown_link_tooltip.png` (state just before the click)
- **Suggested fix:** pass `excludeSelectors: [".stTooltipContent"]` (or the tooltip portal host) to `useOverlayDismissal` in `TopNavSection`. Alternatively, render dropdown-item help with `disableLinks` if links in menus aren't wanted.

### Issue 3: Linux snapshot baseline missing for the new E2E test
- **Severity:** should-fix (CI)
- **Description:** `e2e_playwright/__snapshots__/linux/st_navigation_help_test/` does not exist. Only an untracked darwin `st_navigation_help-sidebar_tooltip[chromium].png` exists. The local pass therefore never compared a real baseline, and CI will fail with a missing snapshot.
- **Suggested fix:** add the `update-snapshots` label (or commit the Linux baseline from CI).

### Issue 4: First keyboard open of each dropdown loses the focused item's tooltip (R1)
- **Severity:** minor
- **Description:** Confirms the divergence note. The menu mounts at fixed (0,0) and moves one frame later. The tooltip's `hide` middleware reports `referenceHidden`, and Tooltip closes it. Measured: add at 11–16ms, remove at 17–37ms; 2 painted frames, the first at (131,8) in the top bar, then at (697,52). Affects each `TopNavSection` instance once per page load, in Chromium and Firefox.
- **Suggested fix (targeted):** in `TopNavSection`, move the initial `focus()` out of `menuListRef` into a layout effect gated on the menu's `isPositioned` from `useFloating`. **Shared alternative:** in Tooltip, only close on `referenceHidden` after the popup has been positioned once with the reference visible.

### Issue 5: Chrome pads inline Markdown in the hidden description ("region . Excludes refunds .")
- **Severity:** minor
- **Description:** Chrome computes text from a `display:none` (`hidden`) subtree without layout, so every inline element gets surrounding spaces. Its AX description for `"Net revenue by **region**. Excludes `refunds`."` is `"Net revenue by region . Excludes refunds ."`, and the Icons page reads `"warning icon Heads up 😄 red text and strike ."`. A screen reader may announce stray punctuation ("dot") or pause, and mid-word bold would split words. Playwright's accname gives the clean text, which is why the E2E passes. The same element made visually hidden (clip, not `hidden`) yields `"Net revenue by region. Excludes refunds."`.
- **Evidence:** `browser/out/t8_desc_spacing.json`
- **Suggested fix:** render the description element visually hidden instead of `hidden`, and keep links out of the tab order (e.g. `disableLinks` on that copy, which loses nothing for a description). The spec text says "hidden element", so this needs a decision.

### Issue 6: Tooltip pops up after clicking a nav item (R2)
- **Severity:** minor
- **Repro:** hover a sidebar or top-bar item, click within 1s, keep the mouse still. The help appears about 0.7s later on the new page. If it was already open, it stays open after navigation.
- **Suggested fix:** pass `dismissOnClick` to the nav Tooltip. `Toolbar` already pairs a 1000ms delay with `dismissOnClick`. `close(true)` also clears the pending warm-up timer.

### Issue 7: Docstring and skill-doc accuracy
- **Severity:** minor (docs)
- The `st.Page` docstring says help "is also the page's `help` in the snapshot of Streamlit's agent API". External-URL pages are not in the snapshot's `pages`, so add a qualifier.
- `references/multipage-apps.md` says help is "the page description coding agents read". The agent-API snapshot is what reads it. Only the first `st.Page` example block got `help=`; the later examples in the file don't have it.

## Notes
- **Hover target while disconnected (R4):** see the risks table. Consistent with page_link and button help.
- **AX tree:** dropdown rows with help keep an ignored `role="none"` node in Chrome's raw tree (it holds the description target). The Playwright aria snapshot is identical with and without help, and posinset/setsize could not be checked via CDP. Worth one real screen-reader pass ("Costs, 1 of 4").
- **Help normalization edge cases:**
  - Zero-width-only help (`"​"`) survives `.strip()` and yields an empty-looking tooltip and snapshot `help`. Rare; leave as is.
  - Triple-quoted help keeps its leading and trailing `\n` in the snapshot, the same as widget help.
- **Path lookup before `st.navigation`:** `st.page_link("revenue.py")` called before `st.navigation` raises `StreamlitPageNotFoundError`, as before. The label lookup had the same constraint.
- **Pre-existing, not from this branch:**
  - Unit test `page_link_test.py::test_allows_paths_accepted_by_the_public_api_0_windows_drive` fails only when it is the first page_link call in a process (`inspect.stack()` → many `realpath` calls break `assert_called_once`). Green in the full suite.
  - axe `list` / `listitem` violations on `stSidebarNavItems` with sections, and `region` on the menu portal, are identical with `nohelp=1`.
- **Tooltip first frame:** ordinary hover tooltips (nav and button) paint at their final position from the first frame. The wrong-position frame only happens in the R1 dropdown case.
- **Untested:** no Firefox/WebKit AX-tree check (Playwright no longer exposes `page.accessibility`).

## Recommendations
1. Fix Issue 1 (width cap or fallback placement) and Issue 2 (`excludeSelectors` for the tooltip in `TopNavSection`). Both are small and limited to the nav.
2. Add `update-snapshots` before CI (Issue 3).
3. Consider `dismissOnClick` for nav tooltips (Issue 6) and the R1 positioning gate (Issue 4) together. Both are one-line-scale changes in nav code.
4. Decide on Issue 5 (visually hidden vs `hidden` description) with the a11y owner.
5. Add E2E coverage for the dropdown link click and the narrow-width long help once fixed.
