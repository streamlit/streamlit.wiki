# QA Report: `st.selectbox(icon=...)` ([#17840](https://github.com/streamlit/streamlit/issues/17840))

## Summary
- **Date:** 2026-11-03
- **Branch:** feature/selectbox-icon (uncommitted changes), PR [#17850](https://github.com/streamlit/streamlit/pull/17850)
- **Browsers:** Chromium (light, dark, custom theme), Firefox, WebKit (light); touch emulation on all three
- **Scenarios:** 41 distinct checks (about 110 browser runs counted across engines)
- **Passed:** 40 | **Failed:** 1 (E3, narrow width, Low) | **Blocked:** 0
- Artifacts: the QA run kept its test plan, test app, Playwright scripts, `results-*.json` dumps, and
  about 100 screenshots locally. Only the three screenshots linked below are uploaded here, under
  `qa-screenshots/`.

## Overall status
PASS with one Low issue. Nothing blocks merge.

## Issues found

### Issue 1: Icon padding crowds out the value and chevron at narrow widths (Low, caused by this change)
- **Test ID:** E3
- An icon adds 28px of fixed left padding (36px instead of 8px). The input can't shrink below
  44px of padding, so a narrow selectbox runs out of room:
  - `width=60`: the chevron is pushed out and clipped (it spans 45..77px in a 60px box). Without an icon it fits (right edge at 59px).
  - `width=100` with a value selected, so the clear button shows: the text area is 0px, so the selected value is
    completely invisible, and the chevron is clipped by about 2px. Without an icon, 28px of text stays visible.
  - With an icon, the value disappears below a width of about 102px when clearable, or about 78px when not clearable.
- Repro: `st.selectbox("x", ["female"], index=None, icon="👤", width=100)`, then pick "female".
- Same in Chromium, Firefox, and WebKit. Screenshot: [e3-narrow-chromium-light.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17850/qa-screenshots/e3-narrow-chromium-light.png).
- `st.text_input` pays the same 28px but has no chevron or clear button, so it keeps a few characters visible.
  Realistic apps rarely go this narrow. A doc note or nothing is a proportionate fix.

### Observations (not regressions)
- **Spinner duplicate test ID (Info, pre-existing):** `icon="spinner"` renders 2 elements with
  `data-testid="stSelectboxIcon"`, because `DynamicIcon` spreads `data-testid` onto the inner spinner span.
  `stTextInputIcon` behaves the same. It only matters for test locators: `to_have_count(1)` fails for a spinner.
- **Dropdown rows don't line up with the value (UX, by design):** with an icon, the value text starts at 36px,
  but option text in the open list starts about 12px from the left ([v5-sidebar-open-chromium-light.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17850/qa-screenshots/v5-sidebar-open-chromium-light.png)). Not in the spec.
- **Material font missing (Info, pre-existing parity):** when the font request is aborted, the fallback
  ligature text ("person", 29px wide) spills out of the 16px slot. `st.text_input` looks exactly the same ([e6-font-missing-chromium-light.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17850/qa-screenshots/e6-font-missing-chromium-light.png)).
- **Firefox keyboard (Info, pre-existing):** ArrowDown x2 + Enter picks the 2nd option in Firefox and the 3rd in
  Chromium and WebKit. The result is the same with and without an icon.
- **Snapshots (process):** none of the 21 new icon snapshot baselines exist under `__snapshots__/linux`
  yet, and the local e2e run fails only on "Missing snapshot" teardowns. Needs the `update-snapshots` label.

## Passed
- F1-F4: Material (faded `fadedText60`), emoji (person, flag, ZWJ), spinner, and `"  🔥  "` (stripped) all
  render a 16px icon at x=8, vertically centered, with the text at 36px. `None`, `""`, and `"   "` show no icon and keep 8px.
- F5/F6: the icon shows before the placeholder, stays while typing "Zed", and stays after committing "Add: Zed".
- F7/I2: disabled, with a value or a placeholder: the icon is visible, a click does nothing, and the cursor over the icon is `not-allowed`.
- F8: `filter_mode=None`: clicking the icon opens the list, typing is ignored, and picking an option works.
- I1: clicking the icon opens the list and focuses the input in all 3 engines. Touch tap works too. Clicking it again
  behaves the same as clicking the value.
- E2: long values never paint under the icon: checked on blur, focused + End, and while typing 90 chars (pixel probe of the padding region, all engines and the custom theme).
- V1: stacked `text_input`/`number_input`/`selectbox` (Material, emoji, spinner, disabled): icon x, width,
  y offset, text start, and color all match within 0px, in light, dark, Firefox, and WebKit. Also matches
  with `baseFontSize=20` + serif + `baseRadius=full` (everything scales: icon 20px, padding 45px).
- V4: `label_visibility` collapsed or hidden: the icon is centered. V5: sidebar: the icon is placed correctly and the dropdown aligns at dx=0.
- V6: `required=True` in a form: the left icon and the right error icon coexist on the red background. The error clears after a pick.
- V7: the clear button appears and clears the value, and the icon stays.
- I3: Tab focuses the input, ArrowDown opens, Escape closes, Enter selects. I5: the icon is `aria-hidden`, and the AX tree only shows
  `combobox "sb keyboard"` plus the "Open" button.
- I4: in a form, the pending value shows with the icon and applies on submit.
- E4/E5: on rerun, changing the icon resets an unkeyed widget to its default. A keyed widget keeps "female", and its icon
  updates (Material to emoji to Material). Toggling a keyed widget between an icon and `None` adds or removes the icon and switches the padding between 8px and 36px.
- E1: `globe`, `material/public`, `:material/not_a_real_icon:`, `:material/Public:`, `:material/public`, `:smile:`,
  `https://...`, `data:...`, `//cdn...`, `🔥🔥`, and `a🔥` raise clear `StreamlitAPIException`s. `123` raises
  `StreamlitInvalidParameterTypeError`. Uncaught, they render as `stException`.
- F9: AppTest `.icon` returns `"🔥"` (stripped) or `""`. Agent props report `icon` (stripped), and omit it when unset.
- F10: `selectbox_test.py` (167), `agent_spec_coverage_test.py` (461), and the 2 vitest files (113) pass.
- Console: the icon adds no warnings or errors. The aria-label warning only appears in sections with `st.text_input` (known noise).
