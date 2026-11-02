# Page help: browser screenshots

Screenshots from the browser checks for `help` on `st.Page` (PR #17807).
Open each link to view the image.

## Nav tooltips (current branch)

- [sidebar-hover-tooltip-light.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/screenshots/sidebar-hover-tooltip-light.png): Hovering a sidebar item shows its help to the right, including a Markdown link.
- [sidebar-hover-tooltip-dark.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/screenshots/sidebar-hover-tooltip-dark.png): The same tooltip in the dark theme.
- [sidebar-keyboard-focus.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/screenshots/sidebar-keyboard-focus.png): Keyboard focus on a sidebar item opens its help right away (bold Markdown rendered).
- [top-nav-tooltip.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/screenshots/top-nav-tooltip.png): Top-bar item with its help below the item.
- [top-nav-first-keyboard-open.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/screenshots/top-nav-first-keyboard-open.png): First keyboard open of a section dropdown. The focused item's help stays open (fix for QA Issue 4).
- [dropdown-help-link.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/screenshots/dropdown-help-link.png): Help with a Markdown link on a dropdown item (QA Issue 2 is about clicking this link).
- [top-nav-overflow-menu-tooltip.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/screenshots/top-nav-overflow-menu-tooltip.png): Hovering an item in the "N more" overflow menu. The help flips to the left of the menu and wraps.
- [top-nav-overflow-keyboard.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/screenshots/top-nav-overflow-keyboard.png): Keyboard focus in the overflow menu opens the focused item's help.
- [long-help-800px.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/screenshots/long-help-800px.png): Long help at an 800px-wide window wraps inside the viewport (fix for QA Issue 1).
- [mobile-sidebar.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/screenshots/mobile-sidebar.png): Mobile sidebar. Items with help look the same as items without.
- [mobile-after-tap.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/screenshots/mobile-after-tap.png): Mobile, after tapping an item with help: the page changes and no popup opens.

## From the QA run (before the QA fixes)

These are referenced by name in the [QA report](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/qa-report.md).

- [E1_long_800.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/qa-screenshots/E1_long_800.png): QA Issue 1 before the fix. Long help at 800px is cut off at the right edge.
- [R1_first_open.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/qa-screenshots/R1_first_open.png): QA Issue 4 before the fix. First keyboard open of the dropdown: the focused item has no tooltip.
- [V2_mobile_after_tap.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/qa-screenshots/V2_mobile_after_tap.png): Mobile (390x844) after a tap on an item with help: no popup.
