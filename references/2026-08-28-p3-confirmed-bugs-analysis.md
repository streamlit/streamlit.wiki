# P3 confirmed bugs analysis

Agent-generated triage of every **open** GitHub issue labeled
`priority:P3`, `status:confirmed`, and `type:bug` in
[streamlit/streamlit](https://github.com/streamlit/streamlit) as of 2026-08-28
(82 issues). Each issue was inspected in the current
`develop` codebase; simple fixes were sometimes prototyped locally and then
discarded so the original scores stayed analysis-only.

**Not human-reviewed.** Scores and feasibility calls are agent judgments.

Status: All 82 issues analyzed.

`/implementing-bug-fix` uses this document to select the next feasible bug
and to record outcomes. See [Agent fix workflow](#agent-fix-workflow).

## Snapshot

| Metric | Count |
|---|---|
| Issues analyzed | 82 |
| Already closed/fixed on develop | 3 |
| Valid and feasible in this repo | 80 |
| Requires a product decision | 13 |
| Preferred/requires upstream fix | 11 |
| Complexity 1 / 2 / 3 / 4 / 5 | 3 / 9 / 70 / 0 / 0 |

### Likely quick wins

Complexity 1–2, still present, valid, no product call, no upstream dependency:

- [#2975](https://github.com/streamlit/streamlit/issues/2975): Server shutdown fails to exit while processing infinite loop (complexity 2)
- [#3533](https://github.com/streamlit/streamlit/issues/3533): Element values are not restored properly after `st.rerun` (complexity 2)
- [#8765](https://github.com/streamlit/streamlit/issues/8765): New Selection mode on st.altair_chart doesn't work with binding_radio and binding_select (complexity 2)
- [#8949](https://github.com/streamlit/streamlit/issues/8949): Sort by column value for timedelta uses string representation rather than underlying value (complexity 2)
- [#9878](https://github.com/streamlit/streamlit/issues/9878): (CommunityCloud) Moving slider seems to generate 2 new (empty) window.history states (complexity 2)
- [#13963](https://github.com/streamlit/streamlit/issues/13963): Back button changes URL query params but not `st.query_params` until user leaves page and comes back (complexity 2)
- [#16675](https://github.com/streamlit/streamlit/issues/16675): st.slider corrupts min_value/max_value when bounds are reversed, silently producing a wrong range (complexity 1)

### Already gone on develop (close or confirm)

- [#10805](https://github.com/streamlit/streamlit/issues/10805): Widget state is not persisted after adding run_every to a fragment (complexity 2)
- [#16631](https://github.com/streamlit/streamlit/issues/16631): st.download_button: a filename containing a double quote produces a malformed Content-Disposition header (complexity 2)
- [#16674](https://github.com/streamlit/streamlit/issues/16674): is_mem_address_str() fails on uppercase hex addresses, breaking st.write() and st.help() object rendering on Windows (complexity 1)
- [#16677](https://github.com/streamlit/streamlit/issues/16677): StreamlitInvalidColorError message renders as one run-on line because bullets lack newlines (complexity 1)

### Not a Streamlit-core fix

- [#11346](https://github.com/streamlit/streamlit/issues/11346): Tick styling inconsistent in `st.bokeh_chart()` vs `streamlit_bokeh()` for caliber theme (complexity 3)
- [#15549](https://github.com/streamlit/streamlit/issues/15549): Stucked Hover in streamlit-bokeh charts (complexity 3)

### Blocked on product decisions

- [#5099](https://github.com/streamlit/streamlit/issues/5099): Inconsistent behavior when value is outside of (min_value, max_value) for st.slider and st.number_value (complexity 3)
- [#5686](https://github.com/streamlit/streamlit/issues/5686): Widgets are not consistent when displaying decimal separator (complexity 3)
- [#7216](https://github.com/streamlit/streamlit/issues/7216): Callback state change issue on date widget (complexity 3)
- [#7862](https://github.com/streamlit/streamlit/issues/7862): Inputs are not saved in `st.session_state` when blocking happens (complexity 3)
- [#8934](https://github.com/streamlit/streamlit/issues/8934): st.popover with many rows deploys above the "button" when there are many items [based on the screen size] (complexity 2)
- [#10169](https://github.com/streamlit/streamlit/issues/10169): Pending changes to a widget are not submitted if interrupted by `st.rerun()` or `st.switch_page()`. (complexity 3)
- [#11671](https://github.com/streamlit/streamlit/issues/11671): A long sidebar allows the collapse control to get scrolled out of view preventing sidebar collapsing (complexity 3)
- [#12051](https://github.com/streamlit/streamlit/issues/12051): Thread 'ThreadPoolExecutor-4_0': missing ScriptRunContext! This warning can be ignored when running in bare mode. (complexity 3)
- [#12065](https://github.com/streamlit/streamlit/issues/12065): Sidebar remains open when navigating through pages with `initial_sidebar_state="collapsed"` (complexity 3)
- [#12260](https://github.com/streamlit/streamlit/issues/12260): Regression: Selectbox/Multiselect keyboard focus not activating on mobile (only works in desktop mode) (complexity 3)
- [#13009](https://github.com/streamlit/streamlit/issues/13009): Dialog is re-executed if `st.rerun` is triggered in an `if` statement that uses the return val from an `st.button`. (complexity 3)
- [#14290](https://github.com/streamlit/streamlit/issues/14290): Regression in `st.login()` / `st.logout()` Behavior Since Streamlit 1.53 (complexity 3)
- [#16608](https://github.com/streamlit/streamlit/issues/16608): A custom component cannot own the `r` or `c` keys: the app-level shortcuts fire regardless (complexity 3)

## How to read this

| Field | Meaning |
|---|---|
| **Already closed/fixed** | `True` if the reported behavior is already gone on current `develop` (issue may still be open). |
| **Valid and feasible** | `True` if it is a real Streamlit bug and a fix in this repo is realistic. |
| **Requires product decisions** | `True` if a correct fix would change documented/expected behavior or public API. |
| **Complexity** | `1` trivial/localized … `5` architectural or large migration. |
| **Requires/preferred upstream fix** | `True` if the right fix is in a dependency (Altair, Plotly, pydeck, browser, etc.). |

## Agent fix workflow

`/implementing-bug-fix` picks the next bug from this file and writes outcomes
back here. Keep the [Progress](#progress) table, Index flags, detail sections,
and Snapshot lists in sync after every run.

### Selecting the next bug

When no issue is specified:

1. Exclude a row when any of the following is true **from this file**:
   - **Upstream** is `True`
   - **Valid+feasible** is `False`
   - **Product decision** is `True`
   - **Closed/fixed** is `True`
   - [Progress](#progress) lists the issue as `In progress`, `Implemented`,
     `Not feasible`, `Needs product`, `Not reproducible`, `Upstream`, or
     `Closed`
2. For remaining candidates, fetch live GitHub state, labels, assignees, and 👍
   reactions (assignees are not in this file). Exclude the issue when:
   - GitHub `state` is `closed`
   - GitHub labels include `priority:P4`
   - It is assigned to someone other than the current GitHub user
   - An open PR already targets the issue (`gh pr list --repo streamlit/streamlit
     --search "<id> in:body" --state open` and the body has `Closes #N`)
3. Rank remaining issues by **Complexity** ascending, then GitHub 👍 reactions
   descending. Issue number ascending breaks ties.
4. Re-fetch assignees immediately before claiming. `--add-assignee` is not an
   exclusive lock. If any assignee is not the current user, pick the next
   candidate. Otherwise assign with `gh issue edit <id> --add-assignee @me`,
   add an `In progress` row to [Progress](#progress) (replace the placeholder
   row if present), and push this file to wiki `master`.

When an issue URL or ID is given, still read this file for context, but do not
auto-skip Phase 1 research solely because a flag is set. Assign `@me` only when
the issue is unassigned or already assigned to the current user. If this run
assigned `@me` and then exits early, remove that assignment.

### Progress status

| Status | Meaning |
|---|---|
| **In progress** | Claimed and assigned to the current GitHub user; investigation or a fix PR is underway |
| **Implemented** | A fix PR has been opened (link it) |
| **Not feasible** | Cannot reasonably be fixed in this repo |
| **Needs product** | A correct fix would change documented or expected behavior |
| **Not reproducible** | Could not reproduce on current `develop` |
| **Upstream** | The right fix is in a dependency or the browser |
| **Closed** | Already fixed on `develop`, or the GitHub issue is closed |

Set Index **Closed/fixed** to `True` only when the reported behavior is already
gone on current `develop`. After opening a PR, use **Implemented** in Progress
and leave **Closed/fixed** `False` until the fix is on `develop`.

If investigation changes a flag, update the Index row, the detail section, and
the Snapshot lists (quick wins, blocked, already gone, not a core fix).

### Progress

| Issue | Status | Date | Notes |
|---|---|---|---|
| [#17195](https://github.com/streamlit/streamlit/issues/17195) | Implemented | 2026-10-01 | [PR #17224](https://github.com/streamlit/streamlit/pull/17224) — reset dataframe selection skip token so a later identical empty JSON clears the grid |
| [#16569](https://github.com/streamlit/streamlit/issues/16569) | Implemented | 2026-09-24 | [PR #17114](https://github.com/streamlit/streamlit/pull/17114) — compress OIDC cookies; store access tokens only when exposed |
| [#7397](https://github.com/streamlit/streamlit/issues/7397) | Implemented | 2026-09-18 | [PR #17020](https://github.com/streamlit/streamlit/pull/17020) — stop restyling Graphviz SVG fonts after layout |
| [#9971](https://github.com/streamlit/streamlit/issues/9971) | In progress | 2026-09-18 | Assigned to lukasmasuch — last-column fill handle hidden under overlay scrollbar |
| [#8076](https://github.com/streamlit/streamlit/issues/8076) | Implemented | 2026-09-17 | [PR #17010](https://github.com/streamlit/streamlit/pull/17010) — keep Plotly plot box stable on scroll-zoom |
| [#11419](https://github.com/streamlit/streamlit/issues/11419) | Implemented | 2026-09-14 | [PR #16950](https://github.com/streamlit/streamlit/pull/16950) — recover file uploads after mobile picker disconnect |
| [#6404](https://github.com/streamlit/streamlit/issues/6404) | Implemented | 2026-09-10 | [PR #16913](https://github.com/streamlit/streamlit/pull/16913) — wait to evict sys.modules until in-flight exec ends |
| [#2910](https://github.com/streamlit/streamlit/issues/2910) | Implemented | 2026-09-08 | [PR #16886](https://github.com/streamlit/streamlit/pull/16886) — keep GeoJSON in spec; merge lookup tables before Vega embed |
| [#9878](https://github.com/streamlit/streamlit/issues/9878) | Implemented | 2026-09-04 | [PR #16831](https://github.com/streamlit/streamlit/pull/16831) — skip identical `pushState` in `handlePageInfoChanged` |
| [#16631](https://github.com/streamlit/streamlit/issues/16631) | Closed | 2026-09-04 | GitHub issue closed; [PR #16646](https://github.com/streamlit/streamlit/pull/16646) merged to develop |
| [#8765](https://github.com/streamlit/streamlit/issues/8765) | Implemented | 2026-09-03 | [PR #16809](https://github.com/streamlit/streamlit/pull/16809) — skip encodings injection on fields-projected Altair binds |
| [#3533](https://github.com/streamlit/streamlit/issues/3533) | Implemented | 2026-09-01 | [PR #16762](https://github.com/streamlit/streamlit/pull/16762) — keep widget values after body-level `st.rerun` |
| [#16675](https://github.com/streamlit/streamlit/issues/16675) | Implemented | 2026-08-29 | [PR #16716](https://github.com/streamlit/streamlit/pull/16716) — swap reversed `st.slider` bounds |

## Index

| Issue | Title | Closed/fixed | Valid+feasible | Product decision | Complexity | Upstream |
|---|---|:---:|:---:|:---:|:---:|:---:|
| [#2302](https://github.com/streamlit/streamlit/issues/2302) | pydeck_chart not showing different pydeck Views types | False | True | False | 3 | False |
| [#2514](https://github.com/streamlit/streamlit/issues/2514) | set_page_config page icons do not work in Safari | False | True | False | 3 | True |
| [#2590](https://github.com/streamlit/streamlit/issues/2590) | Deck object with PointCloudLayer cannot be integrated properly with pydeck_chart | False | True | False | 3 | False |
| [#2910](https://github.com/streamlit/streamlit/issues/2910) | Altair mark_geo chart not rendered | False | True | False | 3 | False |
| [#2975](https://github.com/streamlit/streamlit/issues/2975) | Server shutdown fails to exit while processing infinite loop | False | True | False | 2 | False |
| [#3082](https://github.com/streamlit/streamlit/issues/3082) | Streamlit protobuf names may collide with those of other packages | False | True | False | 3 | False |
| [#3533](https://github.com/streamlit/streamlit/issues/3533) | Element values are not restored properly after `st.rerun` | False | True | False | 2 | False |
| [#4780](https://github.com/streamlit/streamlit/issues/4780) | Doesn't display Altair text when text is positioned with `altair.value()` | False | True | False | 3 | False |
| [#5044](https://github.com/streamlit/streamlit/issues/5044) | empty() does not remove cleared elements? | False | True | False | 3 | False |
| [#5099](https://github.com/streamlit/streamlit/issues/5099) | Inconsistent behavior when value is outside of (min_value, max_value) for st.slider and st.number_value | False | True | True | 3 | False |
| [#5620](https://github.com/streamlit/streamlit/issues/5620) | text_input hidden by checkbox doesn't load from session state | False | True | False | 3 | False |
| [#5686](https://github.com/streamlit/streamlit/issues/5686) | Widgets are not consistent when displaying decimal separator | False | True | True | 3 | False |
| [#6099](https://github.com/streamlit/streamlit/issues/6099) | [Altair] `st.altair_chart` removes data from a compound plot with interaction that works with `altair` | False | True | False | 3 | False |
| [#6404](https://github.com/streamlit/streamlit/issues/6404) | Race conditions resulting in KeyError in module reloading | False | True | False | 3 | False |
| [#6494](https://github.com/streamlit/streamlit/issues/6494) | Infinite loop after breaking | False | True | False | 3 | False |
| [#6916](https://github.com/streamlit/streamlit/issues/6916) | App width error: content intermittently shifts and automatically scrolls horizontally back into correct position | False | True | False | 3 | False |
| [#7087](https://github.com/streamlit/streamlit/issues/7087) | `st.session_state` becoming empty intermittently | False | True | False | 3 | False |
| [#7216](https://github.com/streamlit/streamlit/issues/7216) | Callback state change issue on date widget | False | True | True | 3 | False |
| [#7397](https://github.com/streamlit/streamlit/issues/7397) | graphviz node spacing expanding for no reason in nodes shape=record | False | True | False | 3 | False |
| [#7513](https://github.com/streamlit/streamlit/issues/7513) | [BUG]:  Keyboard focus on mobile devices using st.selectbox | False | True | False | 3 | False |
| [#7862](https://github.com/streamlit/streamlit/issues/7862) | Inputs are not saved in `st.session_state` when blocking happens | False | True | True | 3 | False |
| [#7955](https://github.com/streamlit/streamlit/issues/7955) | Cannot set custom st.plotly_chart() font attributes with fig.update_layout() | False | True | False | 3 | False |
| [#8008](https://github.com/streamlit/streamlit/issues/8008) | Selectbox returns old element not in options if format_func returns the same value for old and new options | False | True | False | 3 | False |
| [#8076](https://github.com/streamlit/streamlit/issues/8076) | plot size changes when using scroll-zoom with st.plotly_chart | False | True | False | 3 | False |
| [#8196](https://github.com/streamlit/streamlit/issues/8196) | Values duplicated across x axis in plotly tooltip when using x unified hovermode | False | True | False | 3 | True |
| [#8198](https://github.com/streamlit/streamlit/issues/8198) | Bugs when using chat_input() with st.empty() | False | True | False | 3 | False |
| [#8531](https://github.com/streamlit/streamlit/issues/8531) | Altair Grouped Barchart with st.altair_chart(use_container_width=True) creates multiple charts instead of one single grouped chart | False | True | False | 3 | True |
| [#8607](https://github.com/streamlit/streamlit/issues/8607) | Inconsistent case sensitivity (`streamlit run`, `st.switch_page`, and the file name) | False | True | False | 3 | False |
| [#8765](https://github.com/streamlit/streamlit/issues/8765) | New Selection mode on st.altair_chart doesn't work with binding_radio and binding_select | False | True | False | 2 | False |
| [#8882](https://github.com/streamlit/streamlit/issues/8882) | Unable to persist camera view in 3d plotly charts | False | True | False | 3 | False |
| [#8934](https://github.com/streamlit/streamlit/issues/8934) | st.popover with many rows deploys above the "button" when there are many items [based on the screen size] | False | True | True | 2 | False |
| [#8949](https://github.com/streamlit/streamlit/issues/8949) | Sort by column value for timedelta uses string representation rather than underlying value | False | True | False | 2 | False |
| [#9082](https://github.com/streamlit/streamlit/issues/9082) | widget cannot get default value from session state if it is placed in conditional statement | False | True | False | 3 | False |
| [#9091](https://github.com/streamlit/streamlit/issues/9091) | width="stretch" not working for Altair facet charts | False | True | False | 3 | True |
| [#9380](https://github.com/streamlit/streamlit/issues/9380) | Attempting to show a table with nested lists fails with `cannot mix list and non-list, non-null values` | False | True | False | 3 | False |
| [#9621](https://github.com/streamlit/streamlit/issues/9621) | Streamlit balloons not working in callback for function decorated with fragment | False | True | False | 3 | False |
| [#9872](https://github.com/streamlit/streamlit/issues/9872) | `st.column_config.TimeColumn` does not enforce `step` | False | True | False | 3 | False |
| [#9878](https://github.com/streamlit/streamlit/issues/9878) | (CommunityCloud) Moving slider seems to generate 2 new (empty) window.history states | False | True | False | 2 | False |
| [#9904](https://github.com/streamlit/streamlit/issues/9904) | Stale output from a long-running computation erroneously shows as not stale when app rerun | False | True | False | 3 | False |
| [#9971](https://github.com/streamlit/streamlit/issues/9971) | Unable to drag to copy a value from one cell to a range of cells in the rightmost column of st.data_editor | False | True | False | 3 | False |
| [#10093](https://github.com/streamlit/streamlit/issues/10093) | In selectbox, if options chage from None to not, the defalut value rendered is still None. | False | True | False | 3 | False |
| [#10102](https://github.com/streamlit/streamlit/issues/10102) | on_change callback is triggered without user-interaction on in-script delays | False | True | False | 3 | False |
| [#10115](https://github.com/streamlit/streamlit/issues/10115) | Input widget does not take input from password manager | False | True | False | 3 | False |
| [#10169](https://github.com/streamlit/streamlit/issues/10169) | Pending changes to a widget are not submitted if interrupted by `st.rerun()` or `st.switch_page()`. | False | True | True | 3 | False |
| [#10308](https://github.com/streamlit/streamlit/issues/10308) | altair.selection_point value ignored in st.altair_chart if on_select="rerun" | False | True | False | 3 | False |
| [#10805](https://github.com/streamlit/streamlit/issues/10805) | Widget state is not persisted after adding run_every to a fragment | True | True | False | 2 | False |
| [#10880](https://github.com/streamlit/streamlit/issues/10880) | `st.dataframe` displays wrong indizes for pivoted dataframe | False | True | False | 3 | False |
| [#11115](https://github.com/streamlit/streamlit/issues/11115) | session_state not preserved when using st.switch_page | False | True | False | 3 | False |
| [#11178](https://github.com/streamlit/streamlit/issues/11178) | plotly_chart fullscreen with image shrinks plot | False | True | False | 3 | False |
| [#11276](https://github.com/streamlit/streamlit/issues/11276) | Plotly bar graph point selection giving wrong values for x and label | False | True | False | 3 | True |
| [#11344](https://github.com/streamlit/streamlit/issues/11344) | Custom components rendered in non-active tabs rendered with height of 0 | False | True | False | 3 | False |
| [#11346](https://github.com/streamlit/streamlit/issues/11346) | Tick styling inconsistent in `st.bokeh_chart()` vs `streamlit_bokeh()` for caliber theme | False | False | False | 3 | True |
| [#11360](https://github.com/streamlit/streamlit/issues/11360) | Multiple `st.audio` calls with same parameters and autoplay=True raises DuplicateWidget error, prompts you to add a key, but you can't add a key | False | True | False | 3 | False |
| [#11367](https://github.com/streamlit/streamlit/issues/11367) | Bug st.toast breaks the app when executed from a callback | False | True | False | 3 | False |
| [#11419](https://github.com/streamlit/streamlit/issues/11419) | Timeout on Android Chrome Browser for st.file_uploader, cant upload file | False | True | False | 3 | False |
| [#11671](https://github.com/streamlit/streamlit/issues/11671) | A long sidebar allows the collapse control to get scrolled out of view preventing sidebar collapsing | False | True | True | 3 | False |
| [#11974](https://github.com/streamlit/streamlit/issues/11974) | `theme.chartCategoricalColors` requires a full reload to be applied to Plotly charts | False | True | False | 3 | False |
| [#12051](https://github.com/streamlit/streamlit/issues/12051) | Thread 'ThreadPoolExecutor-4_0': missing ScriptRunContext! This warning can be ignored when running in bare mode. | False | True | True | 3 | True |
| [#12065](https://github.com/streamlit/streamlit/issues/12065) | Sidebar remains open when navigating through pages with `initial_sidebar_state="collapsed"` | False | True | True | 3 | False |
| [#12069](https://github.com/streamlit/streamlit/issues/12069) | st.empty does not clear removed elements | False | True | False | 3 | False |
| [#12260](https://github.com/streamlit/streamlit/issues/12260) | Regression: Selectbox/Multiselect keyboard focus not activating on mobile (only works in desktop mode) | False | True | True | 3 | False |
| [#12683](https://github.com/streamlit/streamlit/issues/12683) | Dataframes with width="content" are not resizable. | False | True | False | 3 | False |
| [#12865](https://github.com/streamlit/streamlit/issues/12865) | Fullscreen menu partially hidden in fixed height containers. | False | True | False | 3 | False |
| [#13009](https://github.com/streamlit/streamlit/issues/13009) | Dialog is re-executed if `st.rerun` is triggered in an `if` statement that uses the return val from an `st.button`. | False | True | True | 3 | False |
| [#13963](https://github.com/streamlit/streamlit/issues/13963) | Back button changes URL query params but not `st.query_params` until user leaves page and comes back | False | True | False | 2 | False |
| [#14290](https://github.com/streamlit/streamlit/issues/14290) | Regression in `st.login()` / `st.logout()` Behavior Since Streamlit 1.53 | False | True | True | 3 | False |
| [#14782](https://github.com/streamlit/streamlit/issues/14782) | `LinkColumn(width=..., display_text=":material/...` fails to render the icon when the width is less than 4 times the length of the icon's name | False | True | False | 3 | True |
| [#14837](https://github.com/streamlit/streamlit/issues/14837) | `st.dataframe` horizontal scroll bar sometimes not working custom indices | False | True | False | 3 | False |
| [#15001](https://github.com/streamlit/streamlit/issues/15001) | `st.vega_lite_chart` - width="stretch", behaves differently versions x>1.52.2 | False | True | False | 3 | True |
| [#15022](https://github.com/streamlit/streamlit/issues/15022) | Intermittent `OSError: [WinError 121]` in logs since upgrading to `v1.57.0` | False | True | False | 3 | True |
| [#15378](https://github.com/streamlit/streamlit/issues/15378) | Running Streamlit with Starlette in Corporate Network | False | True | False | 3 | False |
| [#15549](https://github.com/streamlit/streamlit/issues/15549) | Stucked Hover in streamlit-bokeh charts | False | False | False | 3 | True |
| [#15568](https://github.com/streamlit/streamlit/issues/15568) | "OAuthError: invalid_grant: Invalid authorization code" with Opera browser (mobile) | False | True | False | 3 | False |
| [#16069](https://github.com/streamlit/streamlit/issues/16069) | Reduced number of supported options in selectbox while in Popover | False | True | False | 3 | False |
| [#16388](https://github.com/streamlit/streamlit/issues/16388) | Deleting a widget's session_state key leaves the frontend showing the stale value (backend/frontend divergence for one rerun) | False | True | False | 3 | False |
| [#16569](https://github.com/streamlit/streamlit/issues/16569) | OIDC payload breaks streamlit | False | True | False | 3 | False |
| [#16608](https://github.com/streamlit/streamlit/issues/16608) | A custom component cannot own the `r` or `c` keys: the app-level shortcuts fire regardless | False | True | True | 3 | False |
| [#16611](https://github.com/streamlit/streamlit/issues/16611) | `AppTest.switch_page()` cannot navigate to an `st.navigation` page that sets a custom `url_path` | False | True | False | 3 | False |
| [#16631](https://github.com/streamlit/streamlit/issues/16631) | st.download_button: a filename containing a double quote produces a malformed Content-Disposition header | True | True | False | 2 | False |
| [#16674](https://github.com/streamlit/streamlit/issues/16674) | is_mem_address_str() fails on uppercase hex addresses, breaking st.write() and st.help() object rendering on Windows | True | True | False | 1 | False |
| [#16675](https://github.com/streamlit/streamlit/issues/16675) | st.slider corrupts min_value/max_value when bounds are reversed, silently producing a wrong range | False | True | False | 1 | False |
| [#16677](https://github.com/streamlit/streamlit/issues/16677) | StreamlitInvalidColorError message renders as one run-on line because bullets lack newlines | True | True | False | 1 | False |

## Details

### [#2302](https://github.com/streamlit/streamlit/issues/2302): pydeck_chart not showing different pydeck Views types

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

st.pydeck_chart still ignores pydeck View types (OrbitView, OrthographicView, FirstPersonView, GlobeView). The backend already serializes views into proto.json; the frontend deletes them, never registers View classes on JSONConverter, always mounts a MapView StaticMap, and hardcodes controller/NavigationControl.

<details>
<summary>Root-cause notes</summary>


Issue #2302 (opened 2020, still OPEN, labels type:bug + status:confirmed + priority:P3 + feature:st.pydeck_chart) reports that changing pdk.View(type=...) from MapView to OrbitView/OrthographicView/etc. has no effect. Fanilo confirmed in 2020 that views were dropped and a default StaticMap was used. That is still true on current develop.

Code path: st.pydeck_chart (lib/streamlit/elements/deck_gl_json_chart.py) assigns pydeck_obj.to_json() to DeckGlJsonChart.proto.json with no views filtering. AppTest on 2026-08-28 confirmed proto.json contains {"@@type": "OrbitView", "controller": true}. Protobuf is a JSON string (proto/streamlit/proto/DeckGlJsonChart.proto field json) so no proto change is needed. Frontend parse: useDeckGl parses element.json, then explicitly `delete jsonCopy?.views` (useDeckGl.tsx) 'to avoid a console warning', then jsonConverter.convert(). jsonConverter.ts registers only layer classes from @deck.gl/layers|aggregation-layers|geo-layers|mesh-layers|carto — not MapView/OrbitView/OrthographicView/FirstPersonView/GlobeView from @deck.gl/core. Default pydeck JSON always includes views: [{@@type: MapView}], which is why converting views without registering those classes warns. DeckGlJsonChart.tsx then renders <DeckGL viewState={...} controller layers={...}> wrapping StaticMap + NavigationControl; it never passes a views prop, parameters, or mapProvider=None. Theme code also injects a Carto mapStyle whenever mapStyle is unset, which fights GlobeView (pydeck emits map_provider=None, mapStyle='__MAP_STYLE__', @@type='_GlobeView', parameters.cull).

Related: #2590 (PointCloudLayer + OrbitView, same root cause), #9933 (GlobeView labeled enhancement; same views drop), forum https://discuss.streamlit.io/t/pydeck-chart-not-showing-different-pydeck-views-types/7396. No linked fix PRs. Workaround historically: deck.to_html() in components.html.

Scoring: already_closed_fixed=false because develop still deletes views. valid_and_feasible=true — real bug, fix is in Streamlit frontend. requires_product_decisions=false — honoring Deck.views is documented pydeck/st.pydeck_chart behavior ('3D maps, point clouds, and more'), not an API change. complexity=3 — localized to DeckGlJsonChart (jsonConverter, useDeckGl, DeckGlJsonChart, types, unit+e2e tests) but not a one-liner: must register views, stop deleting them, pass views/parameters to DeckGL, skip StaticMap+NavigationControl for non-MapView, skip default Carto style when mapProvider is null, alias _GlobeView, keep MapView/selection/viewState-diff working. Multi-view split layouts can be a follow-up. requires_upstream_fix=false — @deck.gl/core already ships the View classes.

Suggested fix: (1) Import MapView, OrbitView, OrthographicView, FirstPersonView, GlobeView from @deck.gl/core and add them (plus _GlobeView: GlobeView) to JSONConverter.classes. (2) Remove delete jsonCopy.views; put views on DeckObject. (3) Pass views (and parameters) into <DeckGL>. (4) Render StaticMap + zoom NavigationControl only when the spec is a geospatial MapView with a real mapStyle (not __MAP_STYLE__). (5) Do not overwrite mapStyle when mapProvider is null. (6) Prefer view.controller over hardcoded controller={true}. (7) Unit tests that OrbitView survives convert(); e2e snapshots for OrbitView (and GlobeView). Do not implement as a tiny patch — omitting StaticMap/style injection is required for OrbitView/GlobeView to look correct. Fix not prototyped because it is moderate multi-file frontend work, not a small obvious change.


</details>

### [#2514](https://github.com/streamlit/streamlit/issues/2514): set_page_config page icons do not work in Safari

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** True

Safari still ignores Streamlit's post-load favicon swap: index.html ships `/favicon.png`, then `st.set_page_config` updates `link[rel='shortcut icon']` over the WebSocket after the script runs. WebKit intentionally does not apply dynamic favicon changes, so the tab keeps the default Streamlit mark; a same-session JS tweak will not fix it.

<details>
<summary>Root-cause notes</summary>


The bug is still present on current develop and remains an open, team-confirmed P3 with the `upstream` label (last user ping 2026-04-26). Path: `st.set_page_config(page_icon=...)` → `PageConfig.favicon` ForwardMsg → `App.handlePageConfigChanged` → `handleFavicon` / `overwriteFavicon`, which only mutates the existing `link[rel='shortcut icon']` href. `frontend/app/index.html` always declares `/favicon.png` before JS/WebSocket, so Safari snapshots the default icon first. WebKit bug 75877 / Apple engineer comments state they purposefully do not allow scripted favicon changes; Ken McGrady confirmed Safari Technology Preview still fails (2025-09). PR #10539 also documented that emoji favicons are SVG data URLs, which older Safari (pre-26) does not use as tab icons. Related open enhancements #9058 and #10407 ask to bake title/favicon into the initial HTML / config.toml. A useful Streamlit workaround is feasible without API changes: persist the last page icon (bytes, not session `/media/` URLs), serve it from a stable hashed path, and point `index.html` at that URL on subsequent loads; rasterize emoji/material icons to PNG for Safari <26; optionally add `apple-touch-icon` for home-screen installs (#16157). First visit and same-session dynamic icons would still be wrong unless a static config default is added. Do not bother with remove-and-reinsert link hacks — they cannot override WebKit policy. No local prototype: a small frontend-only change cannot work; the HTML-injection approach is moderate (complexity 3) and was not implemented.


</details>

### [#2590](https://github.com/streamlit/streamlit/issues/2590): Deck object with PointCloudLayer cannot be integrated properly with pydeck_chart

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

st.pydeck_chart still cannot render the official pydeck PointCloudLayer + OrbitView recipe: the cloud is flattened onto a Carto/Mapbox MapView, orbit rotation is ignored, and the basemap cannot be turned off. PointCloudLayer itself is already registered and serialized; this is the same frontend views/StaticMap bug as #2302, with the extra requirement that OrbitView must skip StaticMap even when pydeck's default Carto mapStyle is present.

<details>
<summary>Root-cause notes</summary>


Issue #2590 (opened 2021-01-12, still OPEN, labels type:bug + status:confirmed + priority:P3 + feature:st.pydeck_chart) reports three symptoms for the official pydeck PointCloudLayer gallery (https://deckgl.readthedocs.io/en/latest/gallery/point_cloud_layer.html): the cloud is flat, the map cannot be disabled, and OrbitView does not work. Johannes labeled it a possible duplicate of #2302. That is correct at the root-cause level; there is no separate missing-layer bug.

Current code path: st.pydeck_chart (lib/streamlit/elements/deck_gl_json_chart.py) assigns pydeck_obj.to_json() to DeckGlJsonChart.proto.json with no filtering. AppTest inspect_pointcloud.py on 2026-08-28 confirmed proto.json still contains layers[0].@@type=PointCloudLayer, views=[{@@type: OrbitView, controller: true}], and cartesian initialViewState {target, rotationX, rotationOrbit, zoom}. PointCloudLayer is already in JSONConverter via ...layers from @deck.gl/layers (and in LAYER_TYPE_TO_FILL_FUNCTION). CSVLoader is registered, so the original GitHub CSV URL would load. pydeck 0.9.3 does not emit coordinateSystem for this recipe; deck.gl infers cartesian vs lnglat from whether the viewport is geospatial.

The break is entirely frontend, same as #2302: useDeckGl.tsx does `delete jsonCopy?.views` 'to avoid a console warning'; jsonConverter.ts never registers OrbitView/MapView/etc. from @deck.gl/core; DeckGlJsonChart.tsx always mounts <DeckGL controller> wrapping StaticMap + NavigationControl and never passes a views prop. Theme code injects a Carto mapStyle when mapStyle is unset. Forced MapView then treats cartesian x/y/z as lng/lat (tiny blob near 0,0) and ignores target/rotationOrbit — matching the 'flat cloud on a world map' screenshots.

PointCloudLayer-specific extra vs a generic Views bug: the official gallery Deck still serializes mapProvider=carto and a Carto mapStyle even with OrbitView (it does not set map_provider=None). So a fix that only skips Carto injection when mapStyle is missing would still show a basemap for this issue. StaticMap + zoom controls must be omitted whenever the spec is not a geospatial MapView, including OrbitView with a leftover mapStyle. Issue #809 (closed enhancement, map_enabled flag) is the same 'cannot disable map' symptom; the right fix is view-aware basemap mounting, not a new public API. Closed #1395 was an earlier PointCloudLayer report closed for inactivity after suggesting adding latitude/longitude (a MapView workaround, not a 3D fix). Open #9933 (GlobeView) and #16311 (native 3D viewer) are related but not substitutes. No linked fix PRs.

Scoring: already_closed_fixed=false because develop still deletes views and always mounts StaticMap. valid_and_feasible=true — real bug, PointCloudLayer class is already present, fix is in Streamlit frontend. requires_product_decisions=false — honoring Deck.views and not drawing a basemap for OrbitView is documented pydeck/st.pydeck_chart behavior ('3D maps, point clouds, and more'), not an API change. complexity=3 — same coordinated DeckGlJsonChart work as #2302 (register views, stop deleting them, pass views/parameters, skip StaticMap for non-MapView even if mapStyle is set, keep MapView/selection/viewState-diff). Not a one-liner; not a new element. requires_upstream_fix=false — @deck.gl/layers already ships PointCloudLayer and @deck.gl/core already ships OrbitView.

Suggested fix: implement the #2302 views plumbing and treat this issue as the PointCloudLayer acceptance test. Do not add a Streamlit-only map_enabled flag. Unit-test that PointCloudLayer+OrbitView survives convert() and does not mount StaticMap; e2e snapshot of a local (non-URL) point cloud. Fix not prototyped because it is the same moderate multi-file frontend change as #2302, not a small PointCloudLayer-only patch.


</details>

### [#2910](https://github.com/streamlit/streamlit/issues/2910): Altair mark_geo chart not rendered

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

st.altair_chart still fails to render mark_geoshape charts that use transform_lookup or inline GeoJSON, while URL-only geoshape charts work. Named lookup tables are stripped from the Vega-Lite spec and injected with view.insert after embed, so Vega never joins them onto the URL TopoJSON; inline FeatureCollection dicts are Arrow-flattened and lose geometry. A local prototype that attaches named datasets before embed and keeps GeoJSON in spec.datasets passes unit tests.

<details>
<summary>Root-cause notes</summary>


Issue #2910 (opened 2021, still OPEN, labels type:bug + status:confirmed + priority:P3 + feature:st.altair_chart + area:arrow + area:geospatial) reports that Altair mark_geoshape + transform_lookup renders empty in Streamlit while native Altair shows a choropleth. Ken McGrady reproduced it. Comments add a second failure: inline GeoJSON FeatureCollection is blank, URL GeoJSON works. No linked fix PR. Related open #1002 (GeoPandas geometry dtype) and #6099 (compound Altair data drop); #6269 (from_json datasets) was fixed in #16288 and is a sibling marshalling bug, not this one. Code path: st.altair_chart -> _convert_altair_to_vega_lite_spec (_to_arrow_dataset) -> _marshall_chart_data -> frontend useVegaEmbed.createView -> vega-embed then view.insert. For the original chart, backend serialization is now structurally correct: data stays {url, format: topojson/states}, the pandas lookup table is Arrow-serialized as a named dataset, transform.lookup.from.data.name points at it, projection albersUsa is present. _marshall_chart_data then deletes spec.datasets. useVegaEmbed embeds that spec, then view.insert(name, rows)+runAsync(). Vega-Lite compiles lookup onto source_0 (URL TopoJSON) with from=<hash> and filter isValid(datum.population). A headless Vega 6.4 run on 2026-08-28 showed insert-after-embed leaves source_0 at 0 rows; putting the same rows in spec.datasets before compile yields 52 features. Native Altair inlines lookup rows in spec.datasets at compile time, which is why it works. Removing transform_lookup removes the population filter, matching the reporter. Separate inline-GeoJSON bug: Altair leaves FeatureCollection in datasets with format {property: features}; marshalling convert_anything_to_arrow_bytes() turns it into a 2-row type/features table and drops geometry. URL GeoJSON is untouched (data.url+format stay in spec). GeoPandas geometry columns are still stringified by determine_arrow_column_fix (issue #1002), not covered by this prototype. Suggested fix (prototyped, uncommitted): (1) merge Arrow named datasets into spec.datasets before embed and keep view.insert only for unnamed proto.data; (2) skip Arrow for GeoJSON/TopoJSON payloads and leave them in spec.datasets; (3) stop throwing when spec.datasets is already present. Not a product-API change. Complexity 3 because it is coordinated backend+frontend+tests, not a one-liner; GeoPandas remains a follow-up. requires_upstream_fix=false because Vega compiles correctly when datasets are on the spec.


</details>

### [#2975](https://github.com/streamlit/streamlit/issues/2975): Server shutdown fails to exit while processing infinite loop

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 2
- **Requires/preferred upstream fix:** False

Ctrl-C / SIGTERM still leaves the process alive when a connected session is stuck in a loop with no st.* yield points: Runtime reaches STOPPED, but the non-daemon ScriptRunner thread never observes request_stop(), so CPython's threading._shutdown() waits forever. The scoped process-exit fix is daemon=True on that thread (open draft PR #14928); cooperative UI Stop of tight loops is a separate, harder follow-up.

<details>
<summary>Root-cause notes</summary>


Issue still OPEN (confirmed P3 papercut, last auto-triage 2025-12-31). Reproduced on current develop on 2026-08-28: ScriptRunner.start() creates threading.Thread(target=_run_script_thread, name='ScriptRunner.scriptThread') with daemon default False. Stop/rerun is cooperative via _maybe_handle_execution_control_request, which runs on ForwardMsg enqueue (most st.* calls) and SafeSessionState yield. AppSession.shutdown / Runtime.stop only call request_stop(); they never join or kill the script thread, then set RuntimeState.STOPPED. Python then blocks in threading._shutdown() on the live non-daemon thread. Local confirm_hang.py: a loop that calls st.text each iteration stops after request_stop(); while True: pass does not (daemon=False, join timeout 2s still alive); a child process with that runner hung after SIGINT until SIGKILL. Existing unit test infinite_loop.py is interruptible because it calls st.empty/st.text. Related: #8181 closed as duplicate; #6494 same missing yield points inside user loops; #8182 enhancement for GUI cancellation of long SQL; stale PR #4033 (PyThreadState_SetAsyncExc + timed signal kill) never merged; draft PR #14928 (2026-06-26) implements daemon=True and is the right scoped fix for this issue title. Daemon threads are killed only at process exit, not on reruns; user threads spawned from the script thread inherit daemon=True, which is the main side effect to document. SetAsyncExc still cannot interrupt blocking C calls (sleep, SQL, Kafka poll) without a later force-kill. Workarounds: put any st.* (even st.empty) in the loop, or replace polling with @st.fragment(run_every=...). Do not prototype daemon=True here — it would collide with unrelated uncommitted work, and #14928 already has the patch.


</details>

### [#3082](https://github.com/streamlit/streamlit/issues/3082): Streamlit protobuf names may collide with those of other packages

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Most Streamlit .proto files still omit package, so Empty/Image/Alert register in the process-global descriptor pool as bare names and collide with other libraries (Supervisely). Six newer layout protos already use package streamlit and do not collide, proving the fix; applying it everywhere requires flattening protobufjs JS/TS exports so ~200 frontend imports keep working.

<details>
<summary>Root-cause notes</summary>


Issue #3082 (OPEN since 2021-04-06, last ping 2026-08-23) is still present on develop. google.protobuf uses one process-wide descriptor pool keyed by fully-qualified name. 83 of 90 files under proto/streamlit/proto/ have no package, so generated Python types have DESCRIPTOR.package='' and full_name='Empty' (same for Image, Alert, ForwardMsg, …). import streamlit loads DeltaGenerator -> EmptyMixin/ImageMixin, so those symbols are registered before user code. A second library that also defines unpackaged Empty/Image then raises TypeError (old wording: 'already defined in file streamlit/proto/Empty.proto'; current: 'duplicate symbol Empty'). Six 2025+ layout protos already declare package streamlit (WidthConfig, HeightConfig, GapSize, TextAlignmentConfig, ButtonLikeIconPosition, SelectWidgetFilterMode) and generate JS as export namespace streamlit; an unpackaged WidthConfig does not collide with streamlit.WidthConfig. openmetrics_data_model.proto stays package openmetrics. buf.yaml excepts PACKAGE_DEFINED because of this mix. Python import paths (streamlit.proto.Empty_pb2) follow the file path, not the proto package, so they would not change. Binary wire format is field numbers and stays compatible if backend and frontend regenerate together. The 2021 volunteer fix (add package streamlit everywhere) broke protobufjs codegen: pbjs static-module then exports only streamlit, not top-level Alert/Empty, and TS nested enums (Alert.Format) are namespaces that value-destructuring drops. ~200 files import from @streamlit/protobuf. Preferred fix: add package streamlit to the 83 unpackaged Streamlit files; post-process generate-proto.js to re-export streamlit.* at module root in proto.js and proto.d.ts (export import Alert = streamlit.Alert) so existing imports and streamlit.WidthConfig both keep working; make protobuf; add a descriptor-pool unit test. Coordinate with SiS consumers of the 'relatively stable' protos (Alert, Exception, SessionStatus, NewSession, AppPage, ParentMessage): FQ names change (Alert -> streamlit.Alert) but st.* API and field numbers do not. No linked fix PR; no develop fix. Supervisely does not need to change for Streamlit namespacing to stop the collision. Fix not prototyped (complexity 3). Repro: work-tmp/p3-bugs/3082/repro_collision.py.


</details>

### [#3533](https://github.com/streamlit/streamlit/issues/3533): Element values are not restored properly after `st.rerun`

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 2
- **Requires/preferred upstream fix:** False

st.rerun() is treated as a completed run so SessionState culls every widget not instantiated before the call; those widgets then re-register with defaults while the frontend still shows the old selection. Skipping stale-widget removal on SCRIPT_STOPPED_FOR_RERUN (while still resetting triggers) fixes it; flipping premature_stop would loop the Rerun button.

<details>
<summary>Root-cause notes</summary>


Issue #3533 (OPEN since 2021, labels type:bug + status:confirmed + priority:P3 + feature:st.rerun) still reproduces on current develop. Original snippet: radios after st.experimental_rerun()/st.rerun() return the default while the UI keeps the previous selection; a later widget click resyncs. Briefly closed after 0.84.1, reporter said it returned in 0.86.0, reopened 2021-10-19. Closed duplicates of the same backend cull: #11790, #11266 (fragment-scoped), #10114, #11204, #5537, #5859. PR #3956 (propagate widget state on experimental_rerun) was closed stale and never merged. PR #9389 is a related frontend stale-node issue, not this cull. Root cause: st.rerun() raises RerunException. exec_func_with_error_handling sets premature_stop=False so the stop counts as script completion and SessionState.on_script_finished both resets triggers and _remove_stale_widgets using widget_ids_this_run. Widgets after the st.rerun() line never register on the interrupted run, so they are deleted. The queued follow-up run then re-creates them at defaults. Frontend WidgetStateManager still holds the old values, which is the visual mismatch. premature_stop must stay False: True would skip _reset_triggers and the Rerun button would loop. The existing remove_stale_widgets flag is the split already used for callback-queued st.rerun() (has_script_started=False). In-body st.rerun() has has_script_started=True, so that gate does not help. Suggested change in ScriptRunner._on_script_finished and LocalScriptRunner._on_script_finished: remove_stale_widgets = has_script_started and event != SCRIPT_STOPPED_FOR_RERUN. The next complete run still culls widgets that truly disappeared. AppTest on 2026-08-28: Select1 (before the button) kept Spam; Select2/Select3 reset Bacon/Sausage to Egg; keyed toggle after the button reset True to False. Local prototype of the skip-cull change (reverted) made all four repro tests pass, including fragment-scoped st.rerun() and trigger-reset; 48 related rerun/callback/AppTest unit tests also passed. Not a product-API change. Complexity 2: localized two-file change using existing machinery, plus tests; do not flip premature_stop. requires_upstream_fix=false. Workarounds: declare widgets before st.rerun(); persist_state='session' on keyed widgets; drive state via on_click/session_state; clicking another widget resyncs from the frontend.


</details>

### [#4780](https://github.com/streamlit/streamlit/issues/4780): Doesn't display Altair text when text is positioned with `altair.value()`

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

st.altair_chart still drops Altair's dummy empty dataset and injects autosize:fit, so mark_text charts that position with alt.value() have no data row at Vega compile time and a 20px view that clips the text. Native Altair keeps datasets.empty:[{}] and pad autosize, which is why Jupyter shows FFS. A fix belongs in Streamlit marshalling plus autosize policy (ideally datasets-before-embed, shared with #2910), not upstream Vega-Lite.

<details>
<summary>Root-cause notes</summary>


Issue #4780 (OPEN since 2022-05-26, labels type:bug + status:confirmed + priority:P3 + feature:st.altair_chart; last ping 2025-03-26; no linked fix PRs; 1 thumbs-up) is still present on current develop with Altair 6.2.2. Original snippet: alt.Chart().mark_text(text='FFS', size=160).encode(x=altair.value(0), y=altair.value(0)). Ken/Lukas confirmed Streamlit is blank; Snehankekre showed Jupyter works and that Chart.to_json() (with datasets.empty:[{}]) works in the Vega editor, while Streamlit's generated spec does not. AppTest on 2026-08-28: proto.spec is {data:{name:'empty'}, encoding:{x:{value:0}, y:{value:0}}, mark:{type:'text', size:160, text:'FFS'}, autosize:{type:'fit', contains:'padding'}} with proto.datasets[0] an Arrow table of shape (1, 0). Altair to_dict still has datasets.empty:[{}] and no autosize. Two Streamlit steps each hide the mark. (1) _marshall_chart_data deletes spec.datasets and Arrow-serializes [{}] to a 0-column 1-row table; frontend useVegaElementPreprocessor throws if spec.datasets is present, so the dummy row is not on the spec at vega-embed compile time. Vega-Lite instantiates one text mark per data row; without a row, compiled data empty has values:null and SVG contains no FFS. useVegaEmbed view.insert after embed can restore a row from that Arrow table (Quiver still reports 1 row; getDataArray emits {(index):0} because range indexes are numeric), but layout is already computed and this is the same insert-after-embed class of bugs as #2910/#16614. (2) _prepare_vega_lite_spec always injects autosize:fit when the spec has no autosize. Value encodings create no x/y scales, so Vega-Lite uses discrete default height 20. vl-convert: dummy row + fit + width 700 yields SVG 700x20 with FFS at translate(0,48) font-size 160px, outside the viewBox (invisible). Dummy row + pad yields SVG 314x170 or 862x170 and the text is visible, matching Jupyter. Streamlit also enables Altair theme none, dropping config.view.continuousWidth/Height 300, which does not apply anyway without a continuous y scale. Frontend stretch width then sets spec.width to the container. Not a product-API change: honoring Altair's dummy dataset and not using fit without positional scales is existing chart behavior. Complexity 3: coordinated backend marshalling + autosize heuristic (and likely frontend datasets-before-embed so dummy JSON stays on the spec; frontend currently forbids spec.datasets), plus unit/e2e coverage for value-only text and layered annotations. Do not treat this as a one-liner in _prepare_vega_lite_spec alone — keeping dummy data off the spec still fails in the Vega editor and first layout. requires_upstream_fix=false: Vega-Lite/Altair render correctly given the native spec. Workaround: pass a one-row dataframe, set properties(height=..., autosize={'type':'pad'}). Related: #2910 (named datasets stripped before embed), #6099 (compound Altair data drop), #6269 (from_json datasets, fixed in #16288), #16614 (empty initial Vega run). Fix not prototyped.


</details>

### [#5044](https://github.com/streamlit/streamlit/issues/5044): empty() does not remove cleared elements?

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Calling placeholder.empty() then re-adding widgets with the same auto-generated identity (or the same explicit key) in the same script run still raises StreamlitDuplicateElementId / StreamlitDuplicateElementKey on current develop. empty() overwrites the frontend delta path but never unregisters those IDs from SharedRunState.widget_ids_this_run / widget_user_keys_this_run. This is not a duplicate of #12069 (frontend leftover children); it is the backend same-run ID bookkeeping bug, with open unmerged draft PRs #10186 and #15960.

<details>
<summary>Root-cause notes</summary>


Issue #5044 (OPEN since 2022-07-27, labels type:bug + status:confirmed + priority:P3 + feature:st.empty + feature:state + area:widgets) is still present. Original snippet: placeholder=st.empty(); with placeholder.container(): two number_inputs; on button click, placeholder.empty() then three number_inputs with the same labels. Expected: 2 widgets replaced by 3. Actual: StreamlitDuplicateElementId on the first re-added number_input. AppTest on 2026-08-28 against current develop reproduced it (work-tmp/p3-bugs/5044/repro_app.py). Explicit keys fail the same way (StreamlitDuplicateElementKey). Display-only st.write after empty() does not raise (that path was issue #2395). Rewriting placeholder.container() without calling empty() also DuplicateWidgetID — empty() is documented as the clear API but any same-run reuse of the locked slot has the same backend clash.

Root cause: widget identity is computed from type+params (and optional user key) in compute_and_register_element_id (lib/streamlit/elements/lib/utils.py); delta path is not part of the ID. Uniqueness is enforced for the whole script run via ctx.shared.widget_ids_this_run / widget_user_keys_this_run (ThreadSafeSet.check_and_add). st.empty() returns a DeltaGenerator with a LockedCursor so later writes overwrite the same path. placeholder.empty() only _enqueue('empty', EmptyProto) at that path. SessionState widget cull happens in on_script_finished after the run, so in-run empty() never drops the old IDs. There is no delta-path → widget-id map today, which is why empty() cannot know which IDs to release (raethlein 2025-01-14). ThreadSafeSet currently has no remove/difference_update.

Frontend vs this bug: AppRoot.addBlock inherits children when replacing a same-type block, and ClearStaleNodeVisitor only drops nodes whose scriptRunId differs — that is #12069 (ghost leftover children when a later same-run write has fewer children). Related but not a duplicate: #5044 is a backend exception before those leftover nodes matter. Comments on #5044 that mention time.sleep() after empty() are mostly about ForwardMsgQueue coalescing / same-run visual stale nodes (#12069 / blackary playground), not DuplicateWidgetID. #8198 (chat_input in empty) is another replacement-in-empty manifestation. #10126/.close() and #6063 are enhancements for explicit stale-tail control, not required to fix this.

Not fixed on develop. Draft PR #10186 (PoC, open) added a public empty.clear() plus a string-prefix map on ScriptRunContext — stale vs current SharedRunState, fragile path matching, and a new public API. Draft PR #15960 (2026-07-13, still draft after maintainers converted it) is the right scoped approach: record IDs/keys by delta path at registration, clear the placeholder subtree in empty(), add ThreadSafeSet.difference_update. It was not merge-ready (SharedRunState indent error, Graphite nits). Draft #16053 is a different frontend preserve-on-rerun change, not this bug.

Suggested fix (do not add a new public .clear() unless product wants it): (1) record element_id and user_key against the widget's delta-path tuple in SharedRunState during _register_element_id; (2) on EmptyMixin.empty() for a locked placeholder, drop IDs/keys (and form_ids if a form lived under the slot) whose path equals or is a descendant of the placeholder path — tuple prefix, not string startswith; (3) ThreadSafeSet.difference_update; (4) keep sibling duplicate checks; (5) tests for auto-id reuse, explicit-key reuse, sibling still errors, nested widgets, form-in-empty. Optional follow-up: same unregister on any locked-cursor overwrite, not only empty(). Workarounds: unique keys (including a suffix per generation); or split the redraw across runs. Complexity 3 because this is coordinated scriptrunner/state work with nested paths and thread-safe sets, not a one-liner, but it is localized and already sketched. requires_product_decisions=false: docs already say empty can remove/replace elements; implicit unregister matches that. requires_upstream_fix=false. Fix not prototyped (complexity 3).


</details>

### [#5099](https://github.com/streamlit/streamlit/issues/5099): Inconsistent behavior when value is outside of (min_value, max_value) for st.slider and st.number_value

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** True
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

st.slider still silently expands min/max so a constructor value outside the declared interval is included; st.number_input raises StreamlitValueAboveMaxError/BelowMinError. Session-state assignment is inverted (slider raises, number_input resets to default). Unifying them is a breaking API change that vdonato deferred to Streamlit 2.0; product must pick throw vs expand vs clamp.

<details>
<summary>Root-cause notes</summary>


Issue #5099 (OPEN since 2022-08-05, labels type:bug + status:confirmed + priority:P3 + feature:st.slider; GitHub title still says st.number_value) still reproduces on current develop. Original snippet: st.slider(min_value=1, max_value=10, value=12) plus the same args on st.number_input. AppTest on 2026-08-28: slider renders with value=12 and max expanded to 12; number_input then raises StreamlitValueAboveMaxError ('The value 12 is greater than the max_value 10'). Below-min slider (min=10, max=100, value=0) expands min to 0. No linked fix PR. vdonato confirmed the inconsistency in 2022 and classified unification as a breaking change for Streamlit 2.0. Related closed #9342 (session-state out of range) was a different path: PR #9964 made slider raise StreamlitValueAboveMaxError/BelowMinError when widget_state.value_changed (session_state assignment); number_input constructor still raises, but its post-register path now resets out-of-range session_state/dynamic bounds to default (test_session_state_value_out_of_range_resets_to_default), matching date_input. URL serde for both widgets also resets to default. Root cause is intentional slider bound expansion in _slider (slider.py ~1081-1094: min_value=min(value, min_value); max_value=max(value, max_value)), locked in by unit tests test_value_greater_than_min / test_value_smaller_than_max / test_max_min. Number input constructor raises at number_input.py ~713-717 with StreamlitValueBelowMinError/AboveMaxError. Public slider docstring calls min/max the permitted range and does not document expansion. The same expansion block is the reversed-bounds bug in open #16675 (max_value=max(min_value, max_value) after min_value was overwritten). Closed #16474 is a separate JS-safe-integer date issue. Today there are four policies: slider constructor expands, number_input constructor raises, slider session_state raises, number_input/date_input session_state and URL serde reset. A correct fix is feasible in Streamlit (no upstream), but product must choose throw vs expand vs clamp, and changing slider constructor behavior breaks apps/tests that rely on expansion. Preferred direction after 2.0 sign-off: stop expanding, raise the existing min/max errors for constructor value (including range-slider ends), treat min>max as an error (fixes #16675), update tests and docs. Session-state/URL alignment is a second decision. Not prototyped (complexity 3, unresolved API choice).


</details>

### [#5620](https://github.com/streamlit/streamlit/issues/5620): text_input hidden by checkbox doesn't load from session state

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Still open on develop: a session_state value assigned before a keyed widget first renders is kept in Python state, but register_widget does not set value_changed, so the frontend mounts at the widget default (empty). persist_state="page" and same-run init inside the if are workarounds; a correct default-path fix must push that first-mount value without turning persist_state=None hide/show into implicit persistence.

<details>
<summary>Root-cause notes</summary>


Issue #5620 (OPEN since 2022-10-28, labels type:bug + status:confirmed + priority:P3 + feature:st.text_input + feature:st.session_state) still reproduces on current develop. Original snippet: if "text" not in st.session_state: st.session_state.update({"text": "Hello, World!"}); then st.checkbox; if checked: st.text_input(..., key="text"). Expected: text_input prefilled with Hello, World!. Actual: field empty while session_state still holds the string. Ken McGrady briefly closed as a duplicate of #5813 (widget state dropped when not rendered), then reopened: this is a first-mount init bug; workaround is to put the initialization inside the if. jcarroll pointed at #6074 (persist keyed widgets when not rendered); that enhancement closed after persist_state shipped in 1.59 (PR #15645, frontend remount restore in PR #15660). No linked fix PR for #5620. Sibling still-open #9082 is the same class (conditional widget + setdefault). Closed relatives: #5604 (expander/text_area, different), #5813 (multipage drop, now persist_state), #6074 (opt-in persist_state). AppTest 2026-08-28 (work-tmp/p3-bugs/5620): always-mounted control has proto.value='Hello, World!' and set_value=True. Original snippet after checkbox.check(): session_state['text']='Hello, World!' but proto.value='' and set_value=False. Ken's inside-if init: set_value=True. persist_state='page': first show and hide/show both restore. After uncheck without persist_state, the pre-seeded user key is NOT culled (unlike a widget that only ever lived under its element id). Root cause: SessionState.register_widget only sets widget_value_changed when is_new_state_value(user_key) (assignment this run), restored_bound_value, restored_persisted_value (gated on persist_state is not None), dropped_page_scoped_value, or disabled_value_discarded. A previous-run user assignment is compacted under the user key in _old_state; lookup still returns it (so Python/AppTest.value are correct) but value_changed stays False. text_input then enqueues proto.value='' (constructor default) without set_value. Frontend useBasicWidgetState uses getDefaultStateFromProto when setValue is false, so the input mounts empty. A later real-browser rerun sends that empty string and can overwrite session_state; AppTest masks that because TextInput.value reads session_state, not proto. Suggested fix: on first registration of a keyed widget, if a non-default value already lives under the user key and no frontend widget-state has arrived, set value_changed (same path persist_state already uses). Also drop leftover user keys for persist_state=None widgets in _remove_stale_widgets so hide/show still resets; otherwise pre-seeded keys become accidental persistence. Do not change persist_state=None default for values that originated as widget interactions. Tests: original #5620 AppTest (assert proto.set_value), #9082 input3 first appearance, Ken workaround, persist_state page/session remount, persist_state=None hide/show still drops interaction values. Not prototyped (complexity 3). Workarounds: init inside the conditional; persist_state='page'|'session'; shadow keys.


</details>

### [#5686](https://github.com/streamlit/streamlit/issues/5686): Widgets are not consistent when displaying decimal separator

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** True
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Default st.slider still sprintf-formats floats as %0.2f (always '.'), while default st.number_input is a native <input type='number'> whose displayed decimal separator follows the browser/OS locale. format='localized' on the slider is an opt-in workaround; number_input rejects that format, and changing defaults would also decide thousand separators and input parsing.

<details>
<summary>Root-cause notes</summary>


Issue #5686 (OPEN since 2022-11-10, labels type:bug + status:confirmed + priority:P3 + area:widgets + area:localization; 2 thumbs-up; last user ping 2026-05-19) still reproduces on current develop for the original snippet. No linked fix PR. Related closed work: PR #13392 (2025-12) added slider format='localized' via Intl.NumberFormat (issue #13243); #7702/#11291 shipped the same opt-in for dataframe NumberColumn; #1301/#4897 are format-string siblings, not this default-display bug. AppTest 2026-08-28: default float slider proto.format='%0.2f'; default number_input proto.format='%0.2f'; slider(..., format='localized') proto.format='localized'; number_input(..., format='localized') raises StreamlitInvalidNumberFormatError because the backend requires float(format % 2). Root cause is two display pipelines. Slider.tsx formatValue -> formatNumber() -> sprintf('%0.2f') into a text node, so de-DE still shows 25.00. NumberInput.tsx uses type='number' with a sprintf-produced value attribute; Chrome paints that with the OS/browser locale (0,10) while the JS .value stays canonical with '.'. index.html hardcodes html lang='en', which some browsers (Firefox) use for number inputs, so even number_input is not consistent across browsers. Niteftef's 2026 comment that sliders can only use printf is outdated after #13392, but the default path is still unlocalized and format='localized' also inserts grouping separators (1.234,56), which the reporter did not ask for. A correct Streamlit-side fix is feasible: either (A) change the float slider default to locale-aware formatting (Intl with useGrouping:false to match only the decimal separator), or (B) stop using type=number so number_input displays sprintf ASCII like the slider. Product must choose default-on vs opt-in, grouping vs decimal-only, and whether number_input should accept comma input / format='localized' (incompatible with type=number's 'purely numeric' contract). Complexity 3: coordinated slider default + number_input architecture + locale e2e/snapshots + docs, not a one-liner. requires_upstream_fix=false. Workaround: st.slider(..., format='localized'). Fix not prototyped.


</details>

### [#6099](https://github.com/streamlit/streamlit/issues/6099): [Altair] `st.altair_chart` removes data from a compound plot with interaction that works with `altair`

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

st.altair_chart still drops named datasets from the Vega-Lite spec and inserts Arrow rows only after vega-embed, so an overview+detail interval chart compiles against empty data, TypeErrors on the unbound scale domain, and never draws the detail lines. Putting the same 120 rows on spec.datasets before compile matches native Altair; Ken's interval value={'x':['','']} is only a workaround for the empty first run.

<details>
<summary>Root-cause notes</summary>


Issue #6099 (OPEN since 2023-02-10, labels type:bug + status:confirmed + priority:P3 + feature:st.altair_chart; last Ken comment 2025-01-08; no linked fix PRs) still reproduces on current develop with Altair 6.2.2 / Vega-Lite 6.4.3. Original snippet is (line_chart & view) | histogram: nested hconcat of a vconcat overview+detail pair plus a histogram, with the detail x-scale domain bound to alt.selection_interval(encodings=['x']) and the histogram transform_filter'd by the same param. Native Altair keeps datasets['data-…']=120 rows and no autosize; Jupyter/Vega editor show 8 line marks. Streamlit _convert_altair_to_vega_lite_spec Arrow-serializes those 120 rows (proto.datasets[0] shape 120x3, datetime64[us] index + variable + value), then _marshall_chart_data deletes spec.datasets. Frontend useVegaElementPreprocessor throws if spec.datasets is present; useVegaEmbed calls vega-embed on the stripped spec (data:{name:<hash>}) and only then view.insert+runAsync. Headless Vega 6.4 compile on 2026-08-28: stripped spec has 0 rows and 0 line marks; insert-after-embed restores 120 rows / 7 histogram bins but still 0 line marks, and the first empty run logs TypeError Cannot read properties of undefined (reading '0') in the interval-domain expression; restoring datasets onto the spec before compile yields 8 line marks / 321 paths, matching native. Ken's value={'x':['','']} initializes param_1_store so insert-after-embed then draws 8 lines (workaround, not a spec fix). Even a control without scale.domain binding still fails insert-after-embed (same TypeError, 0 lines), so the poison is the empty first run of a concat+interval spec, not only domain=interval.ref(). Secondary: _has_nested_composition only inspects top-level vconcat children, so this top-level hconcat-with-nested-vconcat gets autosize:{type:fit}; Vega warns fit only works for single/layered views, but restored-with-fit still draws lines — fit is a layout wart (sibling of #13410), not why data disappears. Related open marshalling bugs #2910 and #4780; #6269 (from_json datasets) was fixed in #16288 and is not this. Closed #1667/#2751 are layer/width relatives, not duplicates. Suggested fix (do not one-line Ken's init into marshalling): (1) merge Arrow named datasets into spec.datasets before embed and keep view.insert only for unnamed proto.data, same as #2910; (2) stop throwing when spec.datasets is present; (3) treat top-level hconcat/concat with nested compositions like nested vconcat (autosize pad, not fit). Workarounds: interval value={'x':['','']}; or omit scale.domain=interval.ref(). Not prototyped (complexity 3, shared with #2910).


</details>

### [#6404](https://github.com/streamlit/streamlit/issues/6404): Race conditions resulting in KeyError in module reloading

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Confirmed importlib KeyError from deleting sys.modules while another thread is inside import. PR #14826 stopped the watcher thread from popping modules immediately, but runner.fastReruns (default True) still starts a new ScriptRunner that flush_pending_evictions()s while the previous script thread may still be importing. A process-wide barrier between eviction and in-flight exec is needed; do not treat this as fully fixed.

<details>
<summary>Root-cause notes</summary>


Root cause is concurrent mutation of process-global sys.modules. CPython importlib._load_unlocked inserts spec.name into sys.modules, runs exec_module, then does sys.modules.pop(spec.name) to rotate the entry; a concurrent pop yields KeyError: '<module>' (and nested imports can KeyError on the parent, e.g. 'core.external'). Originally LocalSourcesWatcher.on_path_changed deleted every watched module from the watcher thread. Merged PR #14826 (May 2026, closes #14593) queues names under a lock and flushes at ScriptRunner._run_script start via on_script_run/flush_pending_evictions. That removes the watcher-vs-import race and the pickle identity bug, and AnOctopus's run_module/alter_sys experiment was a red herring (modified_sys_path only touches sys.path). Remaining race: AppSession.request_rerun with runner.fastReruns=True request_stops the current ScriptRunner without joining and immediately _create_scriptrunner; the new thread flushes sys.modules while the old thread can still be in import (imports are not Streamlit yield points). The same overlap exists across AppSessions, which each have a LocalSourcesWatcher but share one sys.modules. Related: #1430 (closed as dup of this), #14593 (fixed by #14826), #7087 (session_state, different subsystem). Suggested fix: do not pop sys.modules while any ScriptRunner is _execing (condition wait before flush), and/or join the previous ScriptRunner before the replacement flushes; swallow KeyError only on a dying runner as a belt-and-suspenders. Avoid holding a process-wide lock for the entire user script (would serialize tabs). Catching KeyError and st.rerun() is a workaround, not a fix. Complexity 3 because it intersects fastReruns, multi-session, fragments, and #14593 eviction timing. Fix not prototyped.


</details>

### [#6494](https://github.com/streamlit/streamlit/issues/6494): Infinite loop after breaking

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Clicking Button 2 (or Stop) does not abort a prior run whose loop only uses print/time.sleep, because ScriptRunner cancellation is cooperative and only checked at st.* yield points. The reporter's `if b2: break` also cannot see a later click in the same run; trigger reset on the *new* run was fixed by #7283, but the zombie first thread still runs. Related to #2975 (unkillable script thread on shutdown).

<details>
<summary>Root-cause notes</summary>


Issue still OPEN (confirmed P3, no linked fix PR). Two overlapping reports: (1) original `while True` + print/sleep after Button 1 never stops after Button 2; (2) MathCatsAnd's 1.20 regression that the first button stayed True if a second click arrived before the script finished (fastReruns default). (2) was fixed by PR #7283 (`SessionState.on_script_will_rerun` calls `_reset_triggers()` so disconnected runs do not leak trigger=True; also #7643 for st.rerun). AppTest on develop confirms sequential clicks: after Button 2, b1=False and b2=True, so a *new* run does not enter `if b1`. (1) remains: `request_stop()` / Stop button / fastReruns only raise StopException inside `_maybe_handle_execution_control_request`, which runs when enqueueing a ForwardMsg (most st.* calls). A loop with only print + time.sleep never yields, so the ScriptRunner thread (non-daemon) keeps going; MathCatsAnd already noted st.write in the loop makes it stop. `_coalesce_widget_states` still preserves old trigger=True when multiple reruns queue on one runner (fastReruns=False), which is intentional so clicks are not lost—not the original hang. #2975 is the same unkillable thread at process shutdown. A complete kill of arbitrary Python (CPU-bound) loops is not realistic; a feasible mitigation is treating time.sleep as a yield point (or adding interruptible st.sleep) plus docs that stop/rerun is cooperative. Not prototyped (complexity 3). Workaround: put any st.* call in the loop, or drive start/stop via session_state flags rather than `if b2: break` inside `if b1`.


</details>

### [#6916](https://github.com/streamlit/streamlit/issues/6916): App width error: content intermittently shifts and automatically scrolls horizontally back into correct position

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Confirmed visual glitch: after zoom/resize, opening the developer menu can pan the app horizontally, then the layout snaps back. Develop still has the ingredients (stMain overflow:auto, MainMenu focus without preventScroll, overflow:hidden scrollers). Related sidebar-on-resize (#12016) and MainMenu portal (#15691) did not specifically fix this.

<details>
<summary>Root-cause notes</summary>


Issue #6916 (opened 2023-06-28, still OPEN, labels type:bug + status:confirmed + priority:P3 + feature:st.sidebar) reports that after a resize/zoom, opening the developer menu when it would overlap main content pushes the page sideways; the content then slides itself back with no further input. Repro from the reporter: collapse sidebar, open/close the menu once, zoom (e.g. Chrome Cmd+ to 125% in fullscreen, OS 'Larger text' helps), open the menu again. First open after a session start does not glitch; first open after a resize/zoom does. Lukas confirmed it in 2023 and suspected the sidebar. Reporter retested 2025-07-23: still triggerable in 1.45.1; could not in 1.47.0 because zoom reset sidebar state (#12016), hiding the steps rather than proving a fix. No linked fix PR for 6916. #12016 was fixed by #12024 (sidebar collapsed state persisted in localStorage). #6953 is a different vertical auto-scroll-on-widget-rerun issue (cannot-reproduce). Layout path: StyledAppViewContainer is a flex row with overflow:hidden; Sidebar (re-resizable, collapse via max-width 0 + translateX(-sidebarWidth) with 300ms transition) sits beside StyledMainContent (width 100%, minWidth 0); Header is position:absolute in that column; stMain is overflow:auto (both axes), width 100%, height 100dvh, tabIndex=0. stApp also uses overflow:hidden. overflow:hidden still creates a scroll container that focus/scrollIntoView can pan; overflow:auto on stMain is a known ancestor scrollport (ButtonGroup even avoids scrollIntoView because it pans stMain). MainMenu opens with useFloatingOverlay(strategy:fixed, placement:bottom-end) into a bare FloatingPortal, then immediately focuses the first item via .focus() with no preventScroll (also on close, returning focus to the trigger). After zoom, the menu is closed so Floating UI autoUpdate is not running; the first open can focus a right-edge overlay against stale visual-viewport vs layout-viewport geometry, pan stMain/stApp/the visual viewport, then autoUpdate + layout (and the sidebar width transition if collapse state was touched) snap scrollLeft back — matching 'shifts then automatically scrolls back' and 'only the first open since a resize'. Collapse-the-sidebar is required because it widens main so the menu overlaps content. #15691 (2026-06) portaled MainMenu with position:fixed, which should have removed in-flow 'menu pushes the header/page wider' from the old Baseweb popover, but the focus-scroll and overflow:auto/hidden path remain. Suggested fix (not prototyped; complexity 3 and hard to verify): (1) MainMenu focus({preventScroll:true}) on open, item move, and close; (2) split stMain to overflow-x:clip (or hidden) + overflow-y:auto so the app column is not a horizontal scrollport; (3) consider overflow:clip on stApp/AppViewContainer so focus cannot pan those hidden scrollers; (4) regression-test zoom/resize + collapsed sidebar + main menu without resetting sidebar. Do not treat #12024 or #15691 as a complete fix. Avoid changing sidebar persist/lock behavior as part of this.


</details>

### [#7087](https://github.com/streamlit/streamlit/issues/7087): `st.session_state` becoming empty intermittently

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

With runner.fastReruns (default on), a new ScriptRunner starts while the previous one is still executing (sleep, I/O, CPU). Both wrap the same SessionState in separate SafeSessionState objects with separate locks, so _compact_state can wipe a concurrent assignment and the dying run sees {}. Not fixed on develop; a shared SessionState lock is the core hardening, but overlapping compact/callbacks/fragments make it more than a one-liner.

<details>
<summary>Root-cause notes</summary>


Issue still OPEN (created 2023-07-28, last updated 2026-07-20). Labels: type:bug, status:confirmed, priority:P3, feature:st.session_state. No linked closing PRs. Original report (Streamlit 1.24.1): KeyError on st.session_state.disabled after prints of session_state showed {} even on the line after assigning disabled=False; worse with extra tabs and a 5s sleep plus experimental_rerun. Contributor Asaurus1 could not reproduce with four tabs refreshing. Commenter lgov reproduced consistently: a custom component triggers a second ScriptRunner while the first is in a long list comprehension; after the second run, the first thread's session_state is {}. Asaurus1 asked whether runner.fastReruns=false avoids it; no follow-up. A later comment mixed in Streamlit-Authenticator $$WIDGET_ID KeyErrors after idle/reconnect (related to #7206, separately papered over).

Root cause on current develop: AppSession.request_rerun (lib/streamlit/runtime/app_session.py) with runner.fastReruns True (config.py, default True) calls ScriptRunner.request_stop() and immediately _create_scriptrunner(). Each ScriptRunner wraps AppSession._session_state in a new SafeSessionState with its own RLock and a per-runner yield_callback (script_runner.py). SafeSessionState is documented as preventing the dying runner from mutating SessionState, but: (1) time.sleep / pure Python / blocking I/O are not yield points—_maybe_handle_execution_control_request only runs on st.* enqueue or session_state access; (2) the two wrappers do not share a lock, so on_script_will_rerun → _compact_state on the new runner interleaves with __setitem__/__getitem__/filtered_state on the old one. _compact_state snapshots keys, copies into _old_state (swallowing KeyError per #7206), then _new_session_state.clear(). An assignment that lands after the snapshot is wiped and never copied—matching print-after-set showing {}. Deterministic analog in work-tmp/p3-bugs/7087/race_repro.py (distinct_locks_same_state, compact_wipes_post_snapshot_assignment, compact_keyerror_skip_drops_user_key). session_state_proxy.py still has TODO: iteration is unsafe if fastReruns is true. Config already warns fastReruns can race apps that mutate nested objects, but this bug drops explicit user-key assignments.

Not the same as websocket reconnect: lastSessionId is in-memory per tab (App.tsx sessionInfo.last); disconnect stores the AppSession for ~2 minutes (MemorySessionStorage). After TTL or server restart, a new empty session is expected. Multiple browser tabs are separate AppSessions, which is why a 4-tab refresh did not hit the race; the original extra-tab hint is load/timing, not shared state.

Related: #7206 (compact KeyError, closed by swallowing—can drop keys), #10102 (callbacks during in-script delay, still open), #9100/#8365/#7338 (overlapping ScriptRunner widget races, closed). Workaround: runner.fastReruns=false. Fix direction: put the lock on SessionState and pass it into every SafeSessionState so compact/get/set serialize; keep per-runner yield_callbacks. Still need tests for overlapping compact vs assignment, callback-under-lock, fragment workers, and free-threaded Python. Do not treat nested-object mutation without assignment as in-scope. Fix not prototyped (complexity 3).


</details>

### [#7216](https://github.com/streamlit/streamlit/issues/7216): Callback state change issue on date widget

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** True
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Open, still reproducible on develop: assigning a datetime to a date_input session_state key does not fire on_change on that run, but the next rerun deserializes a date and SessionState._widget_changed treats date != datetime as a user edit. Assigning a date (even a different day) does not fire. Fixing it means choosing among coerce, serializer equality, raising on type mismatch, or never firing programmatic callbacks — maintainers already flagged that as 2.x.

<details>
<summary>Root-cause notes</summary>


Issue #7216 (opened 2023-08-22, still OPEN, labels type:bug + status:confirmed + priority:P3 + feature:st.date_input) reports that st.date_input(on_change=...) fires when the widget key is set programmatically to datetime.now(), but not when it is set to a date. Lukas confirmed it. Asaurus1 traced it in 2024 to callback dispatch in SessionState.on_script_will_rerun / _call_callbacks. No linked fix PRs. The only GitHub cross-reference is closed #14109 (datetime vs date TypeError in _validate_date_value), which was a related type-mismatch and is already patched via _to_date; that does not stop the spurious callback. PR #9620 only tightened date_input typing overloads.

AppTest on 2026-08-28 (work-tmp/p3-bugs/7216/repro_test.py) still shows the bug. Flow: (1) Callbacks run before the script body. A button on_click may write st.session_state[key] = datetime.now() into _new_session_state. That write does not itself invoke date_input on_change. (2) date_input accepts datetime as a value (DateInputSerde.serialize / _date_to_proto_string use year/month/day; the frontend stores a date-only string_array_value). (3) _getitem prefers _new_session_state over widget state, so on that run session_state[key] stays a datetime. (4) on_script_will_rerun compact copies self[widget_id] (the datetime) into _old_state. The frontend (and AppTest) always resends all widget states; DateInput deserializes to date. (5) _widget_changed is `new_value != old_value` with no serde. In Python, date(Y,M,D) != datetime(Y,M,D[,0,0]) is always True, so on_change fires even though the displayed day did not change and the user did not touch the picker. A follow-up at.run() after assigning date + timedelta does not fire. A real date_input.set_value() still fires (expected). Midnight datetime still fires — this is type identity, not clock time (Lukas's original 'because now() includes time' note is slightly off).

Same class of bug: number_input(step=1) + session_state[key] = 3.14159 also fires on_change on the next rerun once the frontend round-trips 3 (3.14159 != 3). 3.0 does not fire because 3.0 == 3. Asaurus1's number_input analogy holds for truncating floats, not for exact 3.0.

Why not a tiny patch: several plausible fixes have different user-visible effects. (A) Coerce datetime→date (and analogously other widget types) when registering the widget / writing session_state, so compact stores a date. This changes what session_state[key] returns on the assignment run (datetime today vs date after date_input()). (B) Compare serializer output in _widget_changed (hot path in session_state.py). For date_input that would treat same-day datetime and date as equal because serialize already drops time. Broader and could hide other type mismatches. (C) Raise when session_state holds a type the widget cannot represent. (D) Never fire on_change for programmatic session_state mutations — current behavior already does not fire on the assignment run; D would be a larger 2.x contract change. Maintainers (Lukas + Asaurus1, 2024-03) explicitly preferred documenting until 2.x rather than changing callback semantics. Workaround: assign date.today() / .date(), not datetime.now().


</details>

### [#7397](https://github.com/streamlit/streamlit/issues/7397): graphviz node spacing expanding for no reason in nodes shape=record

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Confirmed open bug: GraphVizChart CSS restyles SVG text to Source Sans at ~0.6rem after WASM Graphviz has already sized record/HTML cells for Times-Roman ~14pt, so right padding grows with label length. Develop still has the override; no fix PR. A spacing-correct themed-font solution is more than a CSS delete because @hpcc-js/wasm only has metrics for a few PostScript fonts.

<details>
<summary>Root-cause notes</summary>


Issue #7397 (OPEN, type:bug + status:confirmed + priority:P3 + feature:st.graphviz_chart) reports extra right-side space in shape=record nodes, growing with label length. Lukas reproduced it; Snehan traced it to GraphVizChart styled-components.ts. No linked fix PRs (7398 is unrelated fullscreen scaling). Backend marshall() passes DOT through unchanged. Frontend d3-graphviz 5.6.0 / @hpcc-js/wasm 2.22.4 renderDot() lays out with Graphviz default metrics (Times-Roman 14pt). StyledGraphVizChart then sets fontFamily=theme.genericFonts.bodyFont (Source Sans) and fontSize=calc(twoSm * 0.8)=0.6rem on every descendant, which also stomps user fontname/fontsize. Record/HTML-like labels size cells from the layout font then left-align smaller CSS text, leaving proportional trailing space. WASM Graphviz cannot measure browser/theme fonts (hpcc-js-wasm discussion 50); a correct themed fix needs Helvetica-or-TTF-in-WASM plus no post-layout CSS override. E2E st_graphviz_chart.py has no record-shape case. Fix not prototyped.


</details>

### [#7513](https://github.com/streamlit/streamlit/issues/7513): [BUG]:  Keyboard focus on mobile devices using st.selectbox

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

st.selectbox is a React Aria ComboBox whose <input> stays focused after an option is picked, so the mobile software keyboard does not dismiss. The ≤10-option readOnly heuristic and filter_mode=None inputMode=none only try to stop the keyboard from opening; they do not blur after selection, and they fail for >10 options, accept_new_options, tablets, and some Android Chrome cases.

<details>
<summary>Root-cause notes</summary>


Issue #7513 (OPEN, P3, confirmed; Oct 2023, Streamlit 1.27.0, Android Chrome) reports that after picking a st.selectbox value on a phone, the software keyboard stays up. Expected: it closes. No official repro snippet; screenshots at ibb.co/zh15L1m and ibb.co/Ssp1tX4. One later comment (#gquinche, Aug 2025) reports the inverse for multiselect (keyboard never opens), which is #12260, not this bug. No linked fix PR. Related open issue #12260 (keyboard does not activate on mobile except with accept_new_options=True). Related closed #12205 / merged #12219 (accept_new_options typing on mobile). Product heuristic #5979 (Jan 2023) set readOnly on mobile when options<=10 to hide the keyboard entirely. Current develop (shared Dropdown/Selectbox.tsx + Multiselect.tsx) still uses that heuristic, plus inputMode=none only for filter_mode=None (#15962). Default filter_mode is fuzzy. isMobile() is UA-based and treats tablets as not mobile. ComboBox uses menuTrigger=manual; commitSelection updates state but never blurs; RAC closes the list and leaves the input focused, which is why the OS keyboard stays. A correct fix is localized (blur on mobile after list pick; prefer inputMode=none over readOnly for pick-only modes) but must not regress RAC keyboard nav, Streamlit rerun focus, type-to-filter for large lists, or #12260. Not prototyped.


</details>

### [#7862](https://github.com/streamlit/streamlit/issues/7862): Inputs are not saved in `st.session_state` when blocking happens

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** True
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Still reproduces on develop: a button on_click receives stale widget return values via args when a text_area commit and button click land in one rerun, or when sleep interrupts the commit rerun before st.button re-registers. Duplicate of #8365, which was closed as expected callback/args timing; the key+session_state workaround works.

<details>
<summary>Root-cause notes</summary>


Not a session_state persistence failure. TextArea stays dirty until blur; clicking Begin typically sends two BackMsgs (string_value, then string_value+trigger) because WidgetStateManager.scheduleFlush only batches same-macrotask updates. ScriptRunner applies widget protos then calls callbacks before exec; callback_args are the Python snapshot from the last completed st.button() (register_widget WidgetMetadata). time.sleep before widgets makes msg1 get stuck so st.button never rebinds args before msg2 runs the old on_click. Same-rerun AppTest (set_value+click) also yields stage=1 and lines=[] — batching does not help args=. Sequential commit-then-click and key=text reading st.session_state.text inside the callback both work. Frontend coalescing would regress the no-sleep args= path. A real code fix (defer trigger reruns until widgets reconstruct, or move callbacks after registration) changes documented callback-before-script behavior (#8365 expected). No linked fix PRs. Repro: work-tmp/p3-bugs/7862/repro_app.py and test_repro.py.


</details>

### [#7955](https://github.com/streamlit/streamlit/issues/7955): Cannot set custom st.plotly_chart() font attributes with fig.update_layout()

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Still valid on develop: default theme="streamlit" injects more-specific template.layout tick/title/legend font size and color, so fig.update_layout(font=dict(size=24)) does not cascade the way fig.show() does. #11031 only scrubbed Sankey/icicle template textfont.color; theme=None and per-axis tickfont remain the workarounds.

<details>
<summary>Root-cause notes</summary>


Issue is OPEN, confirmed P3 (Jan 2024, Streamlit 1.30). Will Huang confirmed it as a bug and pointed at theme=None. No linked fix PR. Related #11031 (Sankey layout.font.family/color) was fixed in PR #16164 by respectUserFontOnTemplateTraces, which only deletes Streamlit-injected template.data.sankey/icicle textfont.color when the user set layout.font.color — it does not touch template.layout nested fonts, so #7955 remains. Backend: configure_streamlit_plotly_theme() registers pio.templates['streamlit'] with colorway/colorscales and a few trace defaults, but no layout.font or axis tickfont. plotly.io.to_json keeps the user's layout.font (verified: {size:24, family, color} survives marshall). Frontend applyTheming() → applyStreamlitTheme() → applyStreamlitThemeTemplateLayout() lodash-merges Streamlit sizes/colors into spec.layout.template.layout, including font.size (twoSm), xaxis/yaxis.tickfont.{color,size}, xaxis/yaxis.title.font.{color,size}, legend.font, title.font (headingFont + md), hoverlabel.font, coloraxis.colorbar fonts, ternary tickfonts. Plotly treats those as more specific than layout.font, so user layout.font.size/color never reach ticks, axis titles, or legend. That is why update_yaxes(tickfont=...) works (user-level specific path) and why theme=None works (layoutWithThemeDefaults only fills missing layout.font.color/family, no tickfont). layout.font.family often does cascade for ticks because template tickfont has no family; title.family still loses to template title.font.family=headingFont unless the user also sets title.font. Suggested fix: extend the #11031 pattern — when the user set layout.font.size/color/family, omit (or delete) the matching Streamlit-injected nested template.layout font keys so Plotly's normal cascade applies; leave theme defaults intact when those keys are unset; keep user-owned custom templates. Localized to CustomTheme.tsx plus unit tests and likely e2e snapshot updates for st_plotly_chart-layout_customization. Not prototyped: moderate cascade surface (axes, title, legend, hover, colorbar, ternary) rather than a one-line patch.


</details>

### [#8008](https://github.com/streamlit/streamlit/issues/8008): Selectbox returns old element not in options if format_func returns the same value for old and new options

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Confirmed on current develop: when format_func yields the same labels for two different option sets, selectbox (and radio) keep returning the previous Python value even though it is not in the new options. Widget IDs hash formatted labels, and resolve_value_against_options treats a format_func hit as membership. No fix prototyped.

<details>
<summary>Root-cause notes</summary>


Open P3, confirmed by kmcgrady in 2024; no linked fix PR. #4264 (crash on non-invertible format_func) was closed in 2025 with the leftover wrong-value behavior pointed here. AppTest on 2026-08-28: NY then Washington returns City: New York (tuple=0,'New York'); Alice/Bob with format_func=x[0] still returns Alice after swapping to Amy/Barry; radio has the same collision; selectbox element id is unchanged across that swap ($$ID-858fdc0faf45a578ab2842a471c3ba46-None). Root cause is dual: (1) compute_and_register_element_id hashes formatted_options, not raw options, so colliding labels reuse the widget; (2) resolve_value_against_options / validate_and_sync_value_with_options keep current_value when format_func(current_value) is in the new label map, so (0,'New York') is kept because str(0)=='0' is still a Washington label. That label-as-identity model is intentional for deepcopy/custom classes (#13648, #15618 / PR #15639) and must not be ripped out. A correct fix is to never return a value that is not an instance from the current options: on a format_func label hit, remap to opt[formatted_option_to_option_index[label]] (current option), and keep the existing wire-label fallback when format_func raises. That would make the reporter's NY->Washington case return Seattle, and Alice->Amy. Cascading widgets that should reset (not remap by index/letter) still use key=parent as kmcgrady suggested. Same membership helper is used by radio; multiselect/select_slider have analogous format_func checks. Including raw options in the widget id is not a safe one-liner (custom objects, unstable repr). Complexity 3: shared identity path, several widgets, regression tests for #15618. Workaround: key=state (or key=parent) so the child widget identity changes. Original snippet's format_func returning int now TypeErrors on SelectboxProto.options; repro uses str(index). Fix not attempted.


</details>

### [#8076](https://github.com/streamlit/streamlit/issues/8076): plot size changes when using scroll-zoom with st.plotly_chart

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

st.plotly_chart still re-applies the full Plotly figure (including constraint-computed axis domains and forced width/height) on every scroll-zoom relayout, so image charts with Plotly.js default scaleanchor+constrain:'domain' shrink or jitter the plot box. Native fig.show() of the same figure does not. The bug is in the PlotlyChart wrapper, not a public-API change.

<details>
<summary>Root-cause notes</summary>


Issue is OPEN (confirmed P3); no linked fix PRs; not a duplicate of #8882 (uirevision/camera). Original 1.31.0 repro: px.imshow + config scrollZoom=True; box-zoom and fig.show() stay stable. Plotly.js image traces auto-apply scaleanchor and constrain:'domain' (square pixels by shrinking axis domain). On current develop, PlotlyChart (not PlotlyComponent) is a fully controlled react-plotly.js figure: onUpdate (from #8191) does setPlotlyFigure(figure) on every wheel tick, feeding Plotly-mutated layout.domain/margins back into Plotly.react so constraints are re-applied. Render-time setState also overwrites layout.width/height from the container without setting autosize:false, so autosize and explicit size fight after each relayout. Streamlit theme adds automargin:true and margin l/r 0, which makes tick-label changes during zoom resize the plot box (related upstream plotly.js#7449). Backend only serializes spec+config; scrollZoom is passed through. An unmerged frontend-perf-fix commit (05447233b1) skips setPlotlyFigure for non-selection charts and is the right direction but is incomplete (selection/remount/width path) and not on develop. Suggested fix stays in PlotlyChart: persist figure for remount without re-feeding computed domains, set autosize:false when forcing size, keep image scaleanchor. Do not globally disable scaleanchor. Fix not prototyped (complexity 3).


</details>

### [#8196](https://github.com/streamlit/streamlit/issues/8196): Values duplicated across x axis in plotly tooltip when using x unified hovermode

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** True

Confirmed, still present: hovermode x unified shows an adjacent year's value from the other trace when the plot is narrow. Streamlit does not duplicate hovertemplate; Plotly.js snaps each trace to the nearest pixel-x, which Streamlit's default stretched width makes easy to trigger. A complete fix belongs in Plotly.js, not a Streamlit theme/hover patch.

<details>
<summary>Root-cause notes</summary>


Issue #8196 (opened 2024-02-24, still OPEN) is labeled type:bug + status:confirmed + priority:P3 + feature:st.plotly_chart + upstream. No linked fix PRs or duplicates in streamlit/streamlit. One maintainer comment (sfc-gh-wihuang): fig.show() does not reproduce, but Streamlit fullscreen does show the correct tooltip — the figure JSON is fine; available plot pixels change the result. Reporter also notes legend on/off and more x values change how many boundary years bleed, which is the same density effect. Path: st.plotly_chart serializes with plotly.io.to_json (lib/streamlit/elements/plotly_chart.py) and the frontend JSON.parse + applyTheming (PlotlyChart.tsx / CustomTheme.tsx). Streamlit theme only styles hoverlabel (bg/border/font); the scatter template only sets marker.line.width=0; user hovermode is preserved (hovermode is overridden only when unset and selection is on). There is no hovertemplate injection or value duplication in Streamlit. Root cause is Plotly.js x / x-unified hover: each trace contributes its closest point in pixel-x, not an exact data-x match. When Actual ends at 2022 and Forecast starts at 2023 and those years are a few pixels apart, both points enter the unified tooltip. Same class of bug as plotly/plotly.js#4787 (closed 2021 via PR #5668 hover filters; incomplete) and plotly/plotly.js#6921 (closed stale; still reported on plotly.js 3.3.0 in Dec 2025). develop locks plotly.js 3.7.0; no later hover rewrite. Workarounds: pad traces with shared x + None y; hoverdistance=1 (partial); widen/fullscreen; avoid x unified. Do not inject hoverdistance or rewrite user traces in Streamlit — incomplete and would change hover globally. No complexity 1-2 fix attempted.


</details>

### [#8198](https://github.com/streamlit/streamlit/issues/8198): Bugs when using chat_input() with st.empty()

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

st.empty().chat_input() in the main area still pins the widget to the BOTTOM root container and therefore ignores empty()'s LockedCursor overwrite, so a second chat_input is appended instead of replacing the first. Sidebar and st.bottom.empty() work because those calls stay inline on the empty slot. Confirmed on current develop with AppTest; no linked fix PR.

<details>
<summary>Root-cause notes</summary>


Open, confirmed P3 (2024-02-25, still OPEN). Regression from PR #7896 (inline chat_input, v1.31): main-body chat_input is redirected to RootContainer.BOTTOM via bottom_dg._enqueue, while layout containers stay inline. st.empty() is an element with a LockedCursor, not a block, so _ancestor_block_types is empty and the MAIN+no-ancestors heuristic still chooses bottom. The empty slot in MAIN is left as an Empty proto; sequential chat_input calls on the same placeholder use the shared bottom RunningCursor and land at BOTTOM[0], BOTTOM[1], … AppTest 2026-08-28: after submit, main empty has two bottom chat_inputs (first+second placeholders); sidebar.empty and st.bottom.empty each replace to a single second placeholder. Same-run double write also yields two bottom widgets. Related: #8564 (tabs pin, closed enhancement — commenter's tab note is that separate request). Workaround remains st.bottom.empty(). Suggested fix: when position is bottom and the active DG cursor is locked, enqueue through a cached bottom empty for that DG so overwrite semantics apply in BOTTOM. Not prototyped (complexity 3: cursor identity across MAIN vs BOTTOM, leftover MAIN empty, multiple empties, unit+e2e).


</details>

### [#8531](https://github.com/streamlit/streamlit/issues/8531): Altair Grouped Barchart with st.altair_chart(use_container_width=True) creates multiple charts instead of one single grouped chart

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** True

The reporter used Altair's official grouped-bar example, which is a column-facet chart. Vega-Lite applies width to each facet cell, so container stretch used to explode into one full-width panel per site. Develop already defaults facets to content width and the frontend refuses stretch outside fullscreen, but explicit stretch still cannot size the composition as one chart.

<details>
<summary>Root-cause notes</summary>


Issue #8531 (OPEN, type:bug + status:confirmed + priority:P3 + feature:st.altair_chart + upstream) reports that Altair barley grouped bars look like one chart with st.altair_chart(fig) but become multiple stacked charts with use_container_width=True. The spec is encoding.column='site:N' — Altair gallery grouped-bar, which Vega-Lite treats as a facet, not a single grouped mark. Vega-Lite docs and issues (#2992, #5219; Vega #1444) state autosize fit/fit-x and width/container do not work for facet/concat/repeat: a top-level width is the inner cell width. Setting spec.width=containerWidth therefore makes each site as wide as the page and wraps to one panel per row. Ken confirmed this on the issue (2024-06-06): Vega ignores responsive-width hints; Streamlit should not compute per-cell sizes. Same root cause as still-open #9091 (width=stretch for facets). Historical duplicates #2023, #3814, #4121 were closed as Vega-Lite limitations. Backend (lib/streamlit/elements/vega_charts.py) already detects facet/row/column/facet encodings: default width is content (PR #10064, cites #9091); _prepare_vega_lite_spec uses autosize pad for facets even when use_container_width=True. Local proto dump of the issue chart: default → width_config=use_content, proto.use_container_width=false, autosize=pad, spec.width unset; use_container_width=True → width_config=use_stretch, proto.use_container_width=true, still autosize=pad and no spec.width; width='stretch' → use_stretch with proto.use_container_width=false. Frontend ArrowVegaLiteChart.isFacetChart treats encoding.column as a facet. Outside fullscreen, useStretchWidth is forced false and currentWidth is 0 so generateSpec does not write spec.width (PR #15302), avoiding the infinite-extent / stacked-cell loop. Fullscreen still force-stretches non-nested-composition facets. e2e_playwright/st_altair_chart.py has this exact barley chart commented out: 'use_container_width=True (note that this doesn't work well)' plus flicker TODOs. A Streamlit-only 'divide container width by unique facet values' hack is possible but fragile (legends, spacing, wrap, row+column, data not in spec) and was rejected by Ken. True stretch needs Vega autosize for composed views. Workaround: omit stretch / use width='content', or rewrite as a single-view grouped bar with xOffset (included in the repro). Fix not prototyped (complexity 3, preferred fix is upstream).


</details>

### [#8607](https://github.com/streamlit/streamlit/issues/8607): Inconsistent case sensitivity (`streamlit run`, `st.switch_page`, and the file name)

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

On case-insensitive filesystems, st.switch_page (and st.page_link) compare script paths with exact string equality after realpath/resolve, which preserve the caller’s casing rather than the on-disk name. The homepage is therefore keyed by the streamlit run argv case, so the other casing raises StreamlitPageNotFoundError; develop is unchanged and PR #14546 closed stale.

<details>
<summary>Root-cause notes</summary>


Root cause is still in execution_control.switch_page: requested_page = os.path.realpath(...) then p['script_path'] == requested_page. The same exact compare lives in button.py page_link and navigation.page._validate_registered_page. CLI stores os.path.abspath(argv); MPA v1/st.Page then Path.resolve() that string. On macOS APFS, exists()/is_file() accept any case, but abspath/realpath/Path.resolve/Path.__eq__ all keep the input case (confirmed on this machine with Python 3.14). After streamlit run app.py with on-disk App.py, only switch_page('app.py') matches; switch_page('App.py') does not — and the reverse if launched as App.py. Windows often looks fine because resolve/realpath canonicalize via GetFinalPathNameByHandle. Linux cannot launch with the wrong case, so it never enters the inconsistent state. pathlib.Path equality is still case-sensitive on Darwin (Asaurus1’s suggested Path==Path fix does not work). Blind .lower() (closed PR #14546) would also collide distinct App.py/app.py files on Linux. Correct fix is a shared FS-aware matcher (exact string, else os.path.samefile with OSError -> False) used by switch_page, page_link, and page validation, plus tests for macOS/Windows vs Linux. Optional complementary: canonicalize the stored main_script_path to the on-disk spelling at CLI/bootstrap so titles/__file__ are stable. Not prototyped: multi-site, platform-aware, easy to get wrong with naive casefold.


</details>

### [#8765](https://github.com/streamlit/streamlit/issues/8765): New Selection mode on st.altair_chart doesn't work with binding_radio and binding_select

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 2
- **Requires/preferred upstream fix:** False

When on_select is enabled, prepareSpecForSelections injects chart encodings onto every point param, including Altair bind radio/select params that already project over fields. Vega-Lite then unions fields+encodings and applies the same bind to each projected field, which duplicates widgets and empties transform_filter.

<details>
<summary>Root-cause notes</summary>


Issue is OPEN (confirmed P3, feature:st.altair_chart). No linked fix PRs; develop still mutates bind params. Repro: alt.selection_point(fields=['Origin'], bind=binding_radio(...), value=...) used in transform_filter, plus a click selection named 'single'; st.altair_chart(..., on_select='rerun', selection_mode='single'). Without on_select the compiled Vega spec has one bind signal (og_select_Origin). With on_select, prepareSpecForSelections (useVegaElementPreprocessor.ts) runs because selectionMode is non-empty and adds encodings=['color','x','y'] to ALL select params that lack encodings — including og_select, which already has fields and bind. Vega-Lite 6.4.3 compile then emits three radio binds (og_select_Horsepower, og_select_Miles_per_Gallon, og_select_Origin) with the same USA/Europe/Japan options; the filter requires all projected fields so no points match. The encodings injection exists to force PointSelection vs IndexSelection (altair#3285) and is only needed when neither fields nor encodings are set. Related: #10308 (selection_point value ignored with on_select) is the same injection; #9905 (closed, unnamed alt.param + bind_select + _stabilize_vega_json_spec) is a different bug. Fix: skip adding encodings when select.fields or param.bind is present. Prototype applied locally with unit tests; vega-lite compile confirms the mutated spec is what creates the extra radios. No product decision: bind widgets are documented Altair interactions and on_select should not rewrite their projection. Not upstream.


</details>

### [#8882](https://github.com/streamlit/streamlit/issues/8882): Unable to persist camera view in 3d plotly charts

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Confirmed regression from Streamlit 1.35: Plotly layout.uirevision no longer keeps 3D camera (or zoom/pan/legend) across widget reruns because st.plotly_chart hashes the figure JSON into the element id, React remounts the chart, and recovered figure state is looked up under the new id. develop is still broken; open PR #16052 implements the intended key-stable identity + in-place spec update fix but is not merged.

<details>
<summary>Root-cause notes</summary>


Issue #8882 (OPEN, type:bug + status:confirmed + priority:P3 + feature:st.plotly_chart) is a real 1.35.0 regression. Pre-1.35, a 3D Plotly figure with layout.uirevision='const' kept camera across slider/selectbox reruns because the same frontend Plotly instance was reused. PR #8191 added selection support and a content-derived element id for every plotly chart so frontend figure state (widgetMgr.getElementState(id, 'figure')) could survive remounts. That id is computed in lib/streamlit/elements/plotly_chart.py with key_as_main_identity=False and kwargs including plotly_spec, plotly_config, selection_mode, theme, width, and height. Even a user key is only a suffix: the hash still includes the full figure JSON, so any data change yields a new id. ElementNodeRenderer.tsx then sets React key={plotlyProto.id}, so the PlotlyChart component remounts. On mount, PlotlyChart.tsx recovers prior figure state only via widgetMgr.getElementState(element.id, 'figure'); the old camera lives under the previous id, which App.tsx removeInactive() then drops. There is no useEffect that applies a new element.spec onto an existing plotlyFigure, so Plotly.react never sees a same-instance data update and uirevision cannot run. Passing key= does not currently help: a local identity_check.py on this develop confirmed both unkeyed and keyed ids change when the surface z-data changes. Same root cause as closed-but-unfixed #8782 (map flicker on update) and open #11424 (duplicate ids when the same figure is rendered twice). Vega charts already use key_as_main_identity={'selection_mode'} for keyed identity; Plotly does not. Suggested fix (already prototyped in open PR #16052, not on this branch): (1) interactive on_select charts keep content-derived ids; (2) keyed passive charts use key_as_main_identity=True so identity survives data updates and remounts; (3) unkeyed passive charts omit id (positional React key) to fix duplicates; (4) frontend applies changed specs in place via lastAppliedSpecRef so Plotly honors uirevision, and persist figure+source-spec only when id is set. That is backend identity + frontend spec-sync + tests, complexity 3 — not a one-liner. Do not merge a naive key_as_main_identity=True-only patch: without in-place spec application a stable id would keep the old figure data. Not an upstream Plotly bug. Reproduction: work-tmp/p3-bugs/8882/repro_app.py.


</details>

### [#8934](https://github.com/streamlit/streamlit/issues/8934): st.popover with many rows deploys above the "button" when there are many items [based on the screen size]

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** True
- **Complexity of fix:** 2
- **Requires/preferred upstream fix:** False

Tall st.popover bodies still flip above the trigger when Floating UI flip() finds more room above than below. Sidebar overflow/off-screen cases were improved by #16087/#16173 (viewport boundary + size clamp + overflow:auto), but the reporter's always-below-with-scrollbars policy is not implemented and conflicts with the intentional flip-then-clamp overlay behavior.

<details>
<summary>Root-cause notes</summary>


Issue #8934 (OPEN, type:bug + status:confirmed + priority:P3 + feature:st.popover) was filed against Streamlit 1.35 / BaseWeb: a sidebar st.popover with >9 items opened above the trigger on laptop/tablet viewports or at ~150% zoom. Lukas reproduced it. Expected behavior in the issue: always open below the button and grow a scrollbar if the body is too tall. No PR is linked to 8934; the issue is not a duplicate of a closed ticket.

Current develop no longer uses BaseWeb for this component (#15339). Positioning lives in frontend/lib/src/components/elements/Popover/Popover.tsx and frontend/lib/src/hooks/useFloatingOverlay.ts. Default placement is bottom-start. useFloatingOverlay always runs flip() then shift(), then any extra middleware. Popover adds Floating UI size() after flip so clampPopoverSize() can set max-height to min(availableHeight, 70vh) and max-width for narrow embeds; StyledPopoverBody already has overflow:auto and a CSS 70vh cap. In the sidebar, flip/shift boundaries are overridden to document.documentElement so the sidebar's overflow:auto box is not treated as the clipping ancestor.

Those size/boundary changes shipped in #16087 (closed #9387, sidebar off-screen) and #16173 (closed #9340, oEmbed truncation). They make the original top-of-sidebar repro much less severe: a high trigger has more viewport space below than above, so flip stays on bottom-start and size+overflow provide scrollbars. e2e test_popover_in_sidebar_stays_within_viewport asserts on-screen bounds only — it does not assert the body stays below the trigger.

The titled behavior is not gone. flip() still compares unclamped (CSS-70vh) overflow and moves the body to top-start whenever that side overflows less. Because size runs after flip, clamping cannot keep the preferred side. A tall popover whose trigger sits in the lower half of a short/zoomed window still opens above the button. Implementing the issue's expected always-below policy is a one-file frontend change (flipOptions:false, or run size for the preferred side before flip), but it would change the #9387 overlay policy (prefer the roomier side, then clamp) and would leave a short scrollable sliver when the trigger is near the bottom. #12046 already tracks a placement API; #10254 is a stale BaseWeb-era WIP. #10239 (dynamic height) and #16069 (selectbox perf inside popover) are related-area but different bugs. Public st.popover docs do not specify placement. Fixing 8934 therefore needs a product call: keep flip, force below+scroll, or add an explicit placement parameter. No upstream Floating UI bug; no prototype attempted.


</details>

### [#8949](https://github.com/streamlit/streamlit/issues/8949): Sort by column value for timedelta uses string representation rather than underlying value

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 2
- **Requires/preferred upstream fix:** False

Eager st.dataframe/st.data_editor still sorts timedelta columns alphabetically on moment.humanize() strings because Arrow duration is mapped to ObjectColumn, which stores the formatted text as cell.data. NumberColumn already formats durations and sorts numerically on the ns value; the GitHub upstream label is a misdiagnosis. A complete fix is mapping duration to NumberColumn while keeping columns read-only and skipping the 2^53 integer error that would blank timedeltas longer than ~104 days.

<details>
<summary>Root-cause notes</summary>


Issue #8949 (opened 2024-06-20, still OPEN, labels type:bug + status:confirmed + priority:P3 + feature:st.dataframe + upstream) reports that clicking a timedelta header in st.dataframe/st.data_editor sorts ['14 days','2 hours','3 days','a day'] instead of chronological ['2 hours','a day','3 days','14 days']. AppTest on 2026-08-28 confirmed the backend still sends Arrow duration (pandas timedelta64[ns] round-trips). getColumnTypeFromArrow does not call isDurationType; duration is not isNumericType, so it falls through to ObjectColumn (sortMode default). getCellFromArrow then does column.getCell(formatArrowCell(...)) for object cells, so cell.data is already the humanized string from formatDuration -> moment.duration().humanize(). Glide's useColumnSort cellToSortData for Text cells returns that string; default/smart compare localeCompares it. NumberColumn already has useArrowFormatting for isDurationType/isPeriodType (numeric data + humanized displayData, sortMode smart). Glide Number cells sort on data.toString() then compareSmart parses back to a number, so NumberColumn duration cells sort chronologically. Confirmed with a local useColumnSort unit test (then discarded): NumberColumn order was 2h, 1d, 3d, 14d; ObjectColumn order matched [...humanized].sort(). Lukas's NumberColumn() workaround works for that reason. Closed stale PR #16012 (never merged) only added the mapping + isEditable:false; it did not skip NumberColumn's Number.isSafeInteger check, so pandas timedelta64[ns] above ~104 days (2^53 ns) would become error cells. data_editor docs and e2e_playwright/st_data_editor_column_types.py already keep timedelta uneditable by default because ns overflow JS Number. The automated triage comment and upstream label are wrong: this is not a glide-data-grid-source bug. Related: #7672 (LineChartColumn string sort, different cell kind), #9751 (TimeColumn + Timedelta), #11794 (LinkColumn sort). Lazy/server-side sort should already be numeric via pyarrow duration (isServerSortableColumn allows it). Suggested fix: (1) getColumnTypeFromArrow: isDurationType -> NumberColumn. (2) NumberColumn: skip the 2^53 error when useArrowFormatting so long durations still humanize (precision loss is finer than humanize). (3) Keep duration read-only unless the user opts into NumberColumn (initColumnFromArrow isEditable: !isDurationType, matching current ObjectColumn.isEditableType=false). (4) Unit tests for mapping + numeric sort; check e2e timedelta snapshots if Number vs Text cells look different. Do not add a public DurationColumn. Complexity 2, not 1, because of the overflow and editability constraints that made PR 16012 incomplete.


</details>

### [#9082](https://github.com/streamlit/streamlit/issues/9082): widget cannot get default value from session state if it is placed in conditional statement

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Still open and still broken on develop: a keyed widget first created inside a later-run conditional does not push its pre-set session_state value to the frontend (proto.set_value stays false), so the UI is empty while session_state holds the value. Same first-mount gap as #5620; persist_state='page' and same-run initialization are workarounds, not a default fix.

<details>
<summary>Root-cause notes</summary>


Root cause is in SessionState.register_widget: widget_value_changed (which sets TextInputProto.set_value and has_one_shot_effect) is True only for same-run session_state writes (is_new_state_value), persist_state remounts, query-param restore, or disabled discard. A key set on a previous run and first consumed when the widget appears later is resolved correctly on the backend (AppTest widget.value / session_state show it) but the proto keeps default='' and set_value=False, so useBasicWidgetState initializes from element.default. The frontend then stores that empty default in WidgetStateManager (fromUser:false). Unmount culling of persist_state=None widgets is documented expected behavior (#5813/#6074 closed via persist_state in PR 15645); the empty first-mount UI with session_state still populated is the actual bug. #5620 is the same first-mount failure (checkbox-gated text_input); #9082 additionally shows selectbox branch switching. No linked fix PR; issue still OPEN.


</details>

### [#9091](https://github.com/streamlit/streamlit/issues/9091): width="stretch" not working for Altair facet charts

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** True

Explicit width='stretch' (and use_container_width=True) still cannot size Altair/Vega-Lite facet charts as one composition. Vega-Lite treats top-level width as inner cell width and still does not support autosize fit for composed views; Streamlit already defaults facets to content width and the frontend refuses stretch outside fullscreen, which avoids the stacked-panel explosion but does not fulfill stretch.

<details>
<summary>Root-cause notes</summary>


Issue #9091 (OPEN, type:bug + status:confirmed + priority:P3 + feature:st.altair_chart + feature:st.vega_lite_chart + upstream) reports that facet charts created with chart.facet(column/row=...) or encoding.column/row do not fill the container when use_container_width=True. Lukas reproduced it and pointed at Vega-Lite autosize fit limitations (https://vega.github.io/vega-lite/docs/size.html#limitations, vega/vega-lite#5219). No linked fix PRs. Historical duplicates #2023, #3814, and #4121 were closed as the same Vega-Lite limitation. Same root cause as still-open #8531 (barley encoding.column grouped bars explode into one full-width panel per site under stretch). #8531 is the column-facet explosion symptom; #9091 is the broader request that stretch should size the whole composition. PR #10064 (merged 2024-12) only mitigates the default: when width is omitted, facet/hconcat/repeat/nested-comp charts get width=content (vega_charts.py cites #9091). Explicit stretch still maps to width_config=use_stretch. Proto dump 2026-08-28: facet(column) default -> use_content, proto.use_container_width=false, autosize=pad, inner spec.width=100; facet(column) stretch and use_container_width=True -> use_stretch (proto.use_container_width true only for the deprecated flag), still autosize=pad and no top-level width; encode(column) keeps Altair Chart width=100 on the top-level spec (applied per cell), which is why the reporter saw two different native sizes; non-facet stretch gets autosize=fit. Backend _prepare_vega_lite_spec always chooses pad for is_facet_chart even when stretching. Frontend ArrowVegaLiteChart.isFacetChart treats facet plus encoding.row/column/facet as facets; outside fullscreen useStretchWidth is forced false and currentWidth is 0 so generateSpec does not write spec.width (prevents the infinite-extent / stacked-cell loop). Fullscreen still force-stretches non-nested facets, so the old per-cell explosion can still appear there. Vega-Lite 6.4.3 (frontend/lib/package.json) still documents that fit/fit-x and width=container do not work for facet/concat/repeat. Upstream #5219 remains open; stalled PR vega-lite#6672; open PR vega-lite#9769 would only add directional fit (row facet fit-x/width, column facet fit-y/height) and would not stretch a column facet across container width. Ken on #8531: Streamlit should not compute per-cell sizes. A Streamlit-only divide-container-width-by-unique-facet-values hack is possible but fragile (legends, spacing, columns wrapping, row+column, data not in spec). Workaround: omit stretch / use width='content', or rewrite grouped bars with xOffset instead of column. Fix not prototyped (complexity 3; preferred fix is upstream Vega-Lite autosize for composed views).


</details>

### [#9380](https://github.com/streamlit/streamlit/issues/9380): Attempting to show a table with nested lists fails with `cannot mix list and non-list, non-null values`

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Still broken on current develop (pyarrow 23.0.1): a pandas object column that mixes list nesting depths (GeoJSON Polygon vs MultiPolygon) fails Arrow conversion, and Streamlit's stringify fallback never runs because it only inspects the first non-null cell. Homogeneous nested lists work; the intended fix is to stringify the failing column after Arrow reports it, not to represent mixed nesting natively.

<details>
<summary>Root-cause notes</summary>


Issue #9380 (OPEN, labels type:bug + status:confirmed + priority:P3 + area:arrow + feature:st.dataframe + feature:st.data_editor + upstream) is a real crash, not a docs/API question. Reproduced 2026-08-28 via AppTest and convert_pandas_df_to_arrow_bytes on develop: st.write/st.dataframe/st.table/st.data_editor/st.bar_chart all raise. No linked Streamlit fix PRs; apache/arrow#30648 is still open and Arrow maintainers treat mixed nested Python objects as unsupported (columns must be homogeneous). Streamlit already retries pa.Table.from_pandas after fix_arrow_incompatible_column_types, which uses determine_arrow_column_fix: for object/mixed columns it only looks at the first non-null value, and if that value is list-like (and not a dict/frozenset/ExtensionArray) it returns None (compatible). The issue dataframe has row0=list<list<float>> (Polygon) and row1=list<list<list<float>>> (MultiPolygon), so the heuristic misses it; the retry hits the same ArrowInvalid. Reversed row order, leading NaN, and intra-cell mixes like [[24, 27, [1, 1]]] fail the same way. Uniform nesting of either depth converts fine. List+scalar at the top level is already classified as string and succeeds. st.data_editor calls pa.Table.from_pandas directly after the same first-cell disable/stringify pass, so it bypasses convert_pandas_df_to_arrow_table's retry wrapper. Suggested Streamlit-side fix (no product decision): on ArrowInvalid, parse args for 'Conversion failed for column X' (present in pyarrow 23) and/or try pa.array per remaining object column, stringify that column, and retry—keep homogeneous list columns as lists. Also route data_editor through the same helper. Scanning every nested value up front is possible but slower and easy to get wrong (empty lists, None, intra-cell mix). Frontend ListColumn need not gain mixed-depth support; string display matches the reporter's JSON-inspect request. Complexity 3 because the heuristic is shared, data_editor uses a separate conversion path, exception-parsing must be robust across pyarrow versions, and tests need mixed-depth, intra-cell, reversed-order, and still-list uniform cases. Fix not prototyped.


</details>

### [#9621](https://github.com/streamlit/streamlit/issues/9621): Streamlit balloons not working in callback for function decorated with fragment

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Confirmed on current develop: st.balloons() (and any other st.* command) from a widget callback registered inside @st.fragment is enqueued at main delta path [0] because callbacks still run before the fragment restores its cursor snapshot; the fragment container then occupies the same path and ForwardMsgQueue coalescing drops the balloons so the frontend never sees them. A draft PoC (PR 9981) exists but is stale against today's callback/rerun-voting and ThreadState machinery, and running callbacks before the fragment body would still collide with the first fragment widget unless cursor identity is designed carefully.

<details>
<summary>Root-cause notes</summary>


Issue #9621 (opened 2024-10-07, still OPEN: type:bug + status:confirmed + priority:P3 + feature:st.balloons + feature:st.fragment) reports that st.balloons() inside an on_change callback of a widget created in @st.fragment never appears; commenting out @st.fragment, or calling st.balloons() in the fragment body instead of the callback, works. Collaborators reproduced it; raethlein documented the delta-path collision and a st.empty() placeholder workaround. Root cause on current develop: ScriptRunner.code_to_exec still calls SessionState.on_script_will_rerun (and therefore WStates.call_callback) before ctx.on_script_start() and before wrapped_fragment() restores cursors_snapshot / dg_stack_snapshot. ctx.reset() has already cleared cursors, so st.balloons() allocates a fresh main RunningCursor at index 0. The subsequent fragment rerun restores the definition-time snapshot (also index 0), emits st.container() at [0], and the toggle at [0,0]. ForwardMsgQueue composes same-path deltas, so the balloons message is replaced by the fragment flex_container and never reaches the client. This is not balloons-specific: st.snow() and st.write() collide the same way. The frontend GLOBAL_ELEMENTS overlay styling and has_one_shot_effect stale-hiding (issue #10961 / e2e st_effects_with_fragment_interactions) are unrelated; those tests cover balloons triggered outside a fragment. Current code already sets ThreadState.run_location=CALLBACK and fragment_id during call_callback, and _enqueue prints 'displaying elements is not officially supported because those elements will replace the existing elements at the top of your app' — a stopgap warning, not a fix. _needs_outside_wrapper does not apply here because callbacks do not set ts.delta_path. AppTest.from_function().run() cannot reproduce the user path: it always does a full script rerun, so the callback advances the main cursor and the fragment lands in the next slot, leaving balloons visible. Fragment-scoped LocalScriptRunner reruns (fragment_id_queue + is_fragment_scoped_rerun) reproduce the overwrite; the empty-placeholder workaround keeps balloons. Draft PR 9981 (still OPEN, last updated 2026-03-10) would collect fragment-widget callbacks and invoke them inside wrapped_fragment after entering the fragment container. That is the right direction but incomplete: (1) today's _call_callbacks has rerun-voting, switch_page coalescing, and ThreadState that 9981 predates; (2) invoking the callback before the fragment body still writes balloons at the first child slot, which the toggle then overwrites unless callbacks run after the body or write to a reserved/event slot. A balloons-only alternative is enqueueing st.balloons/st.snow onto event_dg (overlay elements, similar to style-only st.html), which would avoid the main-path collision but would not fix arbitrary st.* in fragment callbacks. No prototype: general fix is complexity 3.


</details>

### [#9872](https://github.com/streamlit/streamlit/issues/9872): `st.column_config.TimeColumn` does not enforce `step`

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

TimeColumn/DatetimeColumn/DateColumn pass `step` to glide-data-grid's HTML picker (spinner only) but `validateInput` still has an unimplemented `TODO: validate step size`, so typed off-step values like 11:13 with a 15-minute step are accepted. min/max already reject; a correct step check must use the right unit (seconds vs days), a min-or-midnight/epoch step base, and float-safe remainder — a naive `getTime() % stepMs` (WIP #10037) is wrong.

<details>
<summary>Root-cause notes</summary>


Confirmed on current develop. Backend serializes step (timedelta → seconds). Frontend only forwards it as the HTML input step attribute; cell commit validation never uses it. Same gap for DatetimeColumn (comment 2026-03-24) and DateColumn. Open draft PR #10037; closed unmerged #10489 targeted min/max by mistake. Recommended fix: implement step in DateTimeColumn.validateInput (reject like min/max), plus unit tests. Do not use epoch-ms modulo on parsed time strings (today's date) or ignore min as HTML step base.


</details>

### [#9878](https://github.com/streamlit/streamlit/issues/9878): (CommunityCloud) Moving slider seems to generate 2 new (empty) window.history states

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 2
- **Requires/preferred upstream fix:** False

App.handlePageInfoChanged always history.pushState'd on page_info_changed, even when path+search were already identical. Apps that re-assign st.query_params on every rerun (Community Cloud ?issue=… or st.query_params["number"]=1) therefore filled the back-stack with no-op entries. A skip-if-same guard is prototyped in App.tsx; handlePageInfoChanged unit tests pass.

<details>
<summary>Root-cause notes</summary>


Not Community-Cloud-only: collaborator repro is checkbox + st.query_params["number"]=1. QueryParams.__setitem__ always enqueues page_info_changed (no unchanged skip); ForwardMsgQueue does not coalesce those messages. handlePageInfoChanged built targetUrl from pathname+queryString and called pushState unconditionally — the HTML spec creates a history entry even for an identical URL, so Back/Forward no-op. Original '2 states' on issues.streamlit.app is iframe pushState plus host SET_QUERY_PARAM (joint session history). Slider-only local apps never write query params so they never hit this path. Related work did not fix it: #8112/#9049 (page_link query params) closed unmerged; #13129 and #14184 are back-nav / navigation races. Widget bind= already replaceState+skips in WidgetStateManager; st.query_params still used pushState. Prototype skips pushState when pathname+search already match, still setState and still SET_QUERY_PARAM (host confirmation). GitHub comment snippet is inverted and must not be used. Follow-ups: optional skip of redundant SET_QUERY_PARAM (Community Cloud may still push parent history), encoding (+ vs %20), coalesce multiple page_info_changed per run. Changing push vs replace for real query-param updates is a separate product question (#13853/#13963), not required here.


</details>

### [#9904](https://github.com/streamlit/streamlit/issues/9904): Stale output from a long-running computation erroneously shows as not stale when app rerun

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

After a completed run, Rerun then Stop mid-sleep, leftover previous-run elements immediately lose the stale overlay even though the interrupted runner has not yielded. develop still does this; unmerged PRs #13787/#13919 are not in the tree and their backend FINISHED_EARLY_FOR_RERUN reuse would skip the prune the issue expects once the thread actually finishes.

<details>
<summary>Root-cause notes</summary>


Root cause is frontend isElementStale() in frontend/lib/src/components/core/Block/utils.ts: overlay is true only for RERUN_REQUESTED (all nodes) or RUNNING (scriptRunId mismatch, fragment-scoped when fragmentIdsThisRun is set). STOP_REQUESTED and NOT_RUNNING return false; utils.test.ts explicitly asserts that. App.stopScript sets STOP_REQUESTED immediately on the Stop click, so leftovers from the previous completed run look current while the new run is still inside time.sleep. Stop is cooperative: ScriptRunner._maybe_handle_execution_control_request only runs on ForwardMsg enqueue, so sleep is not interrupted. When the next st.write runs, StopException sets premature_stop=True and the runner still emits SCRIPT_STOPPED_WITH_SUCCESS (documented as completion or user interrupt). handleScriptFinished(FINISHED_SUCCESSFULLY) then clearStaleNodes, which is why leftovers disappear after the remaining sleep. Issue is OPEN (confirmed P3). Linked PR #13787 still open (treat STOP_REQUESTED like RUNNING; emit SCRIPT_STOPPED_FOR_RERUN on stop-requested premature exits); #13919 closed as duplicate. That backend half is the wrong extra change: FINISHED_EARLY_FOR_RERUN skips clearStaleNodes to avoid rerun flicker, so after NOT_RUNNING leftovers would look permanently fresh. Copilot also noted is_stop_requested() is true for the runner terminal STOP state, not only a user Stop click. runner.fastReruns (default true) is not required for the reported complete→rerun→stop sequence; it only matters if Rerun is clicked while a prior sleep is still in flight (old ScriptRunner request_stop + new runner; AppSession ignores non-current runner events). Correct fix: treat STOP_REQUESTED like RUNNING so overlay stays until yield+clearStaleNodes; do not reuse SCRIPT_STOPPED_FOR_RERUN; optional immediate clearStaleNodes on Stop click; add e2e from the issue Playwright notes. Complexity 3 because finish-status, fragments, and the failed PRs make this more than a one-liner. No product API change and no upstream dependency.


</details>

### [#9971](https://github.com/streamlit/streamlit/issues/9971): Unable to drag to copy a value from one cell to a range of cells in the rightmost column of st.data_editor

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

The last-column fill handle is drawn under Streamlit's overlay vertical scrollbar, and DataFrame.tsx stopPropagation in that ~8-17px strip so glide never sees the drag. Develop still uses scrollbarWidthOverride:0 plus negative paddingRight; duplicates #8091 and #15295 were closed in favor of this open issue. A Streamlit inset (gutter or last-column padding) can fix it without a glide change, but it is tangled with the overlay-scrollbar system so it is not a 1-2 complexity patch.

<details>
<summary>Root-cause notes</summary>


Confirmed on develop. st.data_editor enables glide fillHandle via supportsFillHandle (canEdit && !touch). Glide paints the handle at the selection's bottom-right on canvas. Streamlit forces overlay scrollbars (experimental.scrollbarWidthOverride=0 and paddingRight=-scrollbarGutterSize when hasVerticalScroll, from PR #7090 after overflow:overlay was removed) so the last column extends under the native bar. StyledResizableContainer also stopPropagation on pointerdown within scrollbarGutterSize or a 0.5rem fallback of the right edge so scrollbar clicks do not select cells; that same zone is the fill handle. Result: drag-to-fill on the last column scrolls instead of copying. The reporter CSS workaround (scrollbar-gutter:stable on .dvn-scroller) works but adds header whitespace. Collaborators (raethlein, lukasmasuch) reproduced this and attributed it to the overlay hack; GitHub is labeled upstream but the overlay/click-steal is Streamlit-owned and a Streamlit inset is sufficient. Same geometry affects the bottom row vs the horizontal bar. No linked fix PR; glide pin is 6.0.4-alpha24. Fix options: reserve gutter when fillHandle is on; dummy/inset last column; custom scrollbar; or glide fill-handle offset. Not prototyped (complexity 3).


</details>

### [#10093](https://github.com/streamlit/streamlit/issues/10093): In selectbox, if options chage from None to not, the defalut value rendered is still None.

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Keyed st.selectbox and st.radio still stay stuck on None after options go from empty to non-empty with a declared index (regression since index=None landed in 1.34.0). Open PR #16285 attempts a SessionState user-set-None marker plus helper-level reset but is unmerged/stale; develop still has the session-state None override and resolve_value_against_options short-circuit.

<details>
<summary>Root-cause notes</summary>


Issue is OPEN, status:confirmed, P3. Reporter flow: keyed selectbox with options=[] and index=None, then options=['dataset1','dataset2'] and index=0; expected dataset1, actual None. Confirmed by sfc-gh-dmatthews and sfc-gh-lwilby; also happens on st.radio. Regression vs 1.33.0; None-as-empty was added in 1.34.0. AppTest on current develop (work-tmp/p3-bugs/10093/repro_test.py) still reproduces for both widgets. Workaround of deleting the key on parent change restores the default. Unkeyed selectbox remounts (id changes) and correctly takes dataset1. Root cause is three cooperating pieces, not a frontend bug: (1) With a user key, selectbox identity is key_as_main_identity={'accept_new_options'} and radio is True, so empty→non-empty is the same widget and session state is reused. (2) selectbox.py:705-706 and radio.py:512-513 force index=None whenever session_state[key] is None, discarding the developer's new index=0; AppTest shows proto.HasField('default') stays False after options populate. (3) resolve_value_against_options / validate_and_sync_value_with_options return immediately when current_value is None, so they never reset stale empty-options None the way they reset a value that left the options list. SelectboxSerde.deserialize(None) would return options[default] if default_index were left intact, but the override zeros that default first. A naive delete of the override plus resetting None when index is an int would fix the report but break test_None_session_state_value_retained (explicit st.session_state[k]=None must keep the widget empty) and collide with deserialize(None) snapping empty wire protos to options[index] before register_widget. Shared validate_and_sync_value_with_options is also used by st.pills / st.segmented_control, which rely on stored None for required-deselection. Not a duplicate of #8008 (format_func collision). Linked unmerged PR https://github.com/streamlit/streamlit/pull/16285 (stale, review required) is the existing approach: drop the per-widget override, opt-in stale-None reset for selectbox/radio only, and track _user_set_none_keys so programmatic None survives reruns. Fix not prototyped here because that session-state/serde interaction is complexity 3, not a 1-2 line patch.


</details>

### [#10102](https://github.com/streamlit/streamlit/issues/10102): on_change callback is triggered without user-interaction on in-script delays

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Still present on develop. A fastReruns=false interaction during time.sleep() preempts the run with RerunException (premature_stop=False since #7643/1.29.0), wipes widgets that were not re-registered, then treats frontend-sent defaults as changes and fires every on_change. Sequential AppTest is fine; the interrupt simulation in repro_test.py reproduces the spurious callbacks.

<details>
<summary>Root-cause notes</summary>


Issue is OPEN (confirmed P3 regression from 1.29.0). No linked fix PRs. Reporter's script sleeps 0.2s, then a text_input and three checkboxes with on_change; typing and quickly clicking checkbox 1 fires the other checkboxes too. time.sleep is not a ScriptRequests yield; the next st.* after sleep raises RerunException for the queued BackMsg. exec_func_with_error_handling sets premature_stop=False for all RerunExceptions (PR #7643, to reset trigger widgets on st.rerun() / #7629). on_script_finished then stale-cleans with an empty or partial widget_ids_this_run, dropping checkbox values from _old_state while keeping callback metadata. WidgetStateManager.createWidgetStatesMsg() sends every widget. _widget_changed is `new != old`; missing old vs False is True, so untouched checkboxes fire. has_script_started only skips cleanup when a callback reruns before the body; on_script_start() runs before exec, so sleep is already 'started'. fastReruns=true usually StopException (premature_stop=True, no wipe), hence sporadic. Related but distinct: #7216 (programmatic session_state type mismatch — product question whether programmatic writes should fire on_change) and #7862 (lost inputs while blocking). Control: same proto without the wipe fires only checkbox 1. Fix must distinguish st.rerun() from client-preempted runs; do not revert #7643 wholesale. Complexity 3 because those two RerunException causes share one path.


</details>

### [#10115](https://github.com/streamlit/streamlit/issues/10115): Input widget does not take input from password manager

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Confirmed on current develop: st.text_input only syncs React onChange (native input) into uiValue and commits on blur/Enter, so password-manager autofill that writes the DOM without those events never reaches WidgetStateManager and is wiped on the next rerun. A first-party fix PR (#13903) already designs native input/change listeners plus blur DOM reconciliation, but it is unmerged, conflicting, and predates the React Aria TextInput rewrite.

<details>
<summary>Root-cause notes</summary>


Root cause is frontend event handling, not the Python API. TextInput (and TextArea/NumberInput) is a controlled React input: value={uiValue}. useOnInputChange listens to React onChange, which maps to the bubbling native input event, then only marks dirty / updates uiValue. Outside forms, WidgetStateManager is updated on blur or Enter via commitWidgetValue(uiValue). Password managers (Dashlane in the report; 1Password in related #5659) often (1) blur the field when the extension UI is clicked, then (2) set input.value and/or dispatch a non-bubbling input/change, or (3) set the value with no events at all (the maintainer DevTools repro). In those cases dirty stays false and uiValue stays the old server value, so Submit collects the empty widget state and the rerun resets the visible field. Forms are only partially better: #7101 made in-form onChange push widget state immediately, but silent DOM writes still miss that path. Switching onChange to onInput would not help — React already binds onChange to input. A correct fix is still in-repo: capture-phase native input+change listeners, reconcile e.currentTarget.value on blur even when !dirty, and commit programmatic change events immediately without extra typing reruns. #11057 (blurTriggered flag) was closed unmerged as incomplete/buggy. #13903 (useNativeInputValueChange + useStringInputHandlers, LGTM) is the right approach but CONFLICTING with develop and does not yet cover the React Aria TextInput, TextArea, NumberInput, or maxChars/validate/on_change='ignore' edge cases. No product decision: autofill should participate in the existing commit-on-blur/submit contract (immediate commit on a completed programmatic change is compatible with that). Not an upstream browser bug.


</details>

### [#10169](https://github.com/streamlit/streamlit/issues/10169): Pending changes to a widget are not submitted if interrupted by `st.rerun()` or `st.switch_page()`.

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** True
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Deferred-commit widgets (text_area/text_input/number_input/date/time) keep uncommitted edits in React dirty state and only flush on blur or Enter. Programmatic st.rerun()/st.switch_page() never flush that state, so the UI can show a pending value while session_state keeps the old one, especially after the widget is disabled. Still present on develop; a fix is feasible in the frontend but needs a product choice among auto-commit, discard, or a stronger pending indicator.

<details>
<summary>Root-cause notes</summary>


Issue OPEN (confirmed P3, feature:st.rerun), no linked fix PRs. Button clicks commit pending edits because the click blurs the focused input (TextArea.onBlur -> commitWidgetValue -> WidgetStateManager). st.rerun()/st.switch_page() are backend RerunException/request_rerun paths: handleScriptFinished does not commit dirty UI, and sendUpdateWidgetsMessage only serializes already-committed WidgetStateManager values. useUpdateUiValue skips applying backend values while dirty=true, so the typed text stays on screen. widgetsDisabled is only inputsDisabled||disconnected (not RUNNING), so users can type during time.sleep. A reverted vitest probe confirmed TextArea does not commit when disabled flips true; the pending value remains visible. AppTest cannot reproduce this (set_value always commits). Related but distinct: #7862 (sleep vs callback args), #16388 (session_state delete vs frontend). Johannes asked whether auto-sending without user action is acceptable vs clearing vs a stronger Press Cmd+Enter indicator — auto-commit would also fire on_change and an extra rerun. Suggested direction after a product call: shared commit-or-revert on disabled/scriptFinished across deferred-commit widgets, plus e2e. Not prototyped (complexity 3 + product decision).


</details>

### [#10308](https://github.com/streamlit/streamlit/issues/10308): altair.selection_point value ignored in st.altair_chart if on_select="rerun"

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

When on_select is active, prepareSpecForSelections injects every chart encoding onto point params that lack encodings, even if the user already set fields and value. That mutation changes Vega-Lite's init from an index/field selection into an encoding-based PointSelection, so a scalar Altair value is ignored.

<details>
<summary>Root-cause notes</summary>


Issue #10308 (OPEN, type:bug + status:confirmed + priority:P3 + feature:st.altair_chart) reports that alt.selection_point(..., fields=['index'], value=3) highlights the matching bar with default on_select='ignore', but highlights nothing once on_select='rerun'. Ken reproduced it on 2025-02-03 and noted the proto spec still contains value; no linked fix PRs. Develop still has the same frontend mutation. Altair 6.2.2 serializes the reporter spec as params[0] = {name:'foobar', select:{type:'point', fields:['index']}, value:3} with encoding keys color/x/y. generateSpec calls prepareSpecForSelections only when selectionMode.length > 0 (on_select != ignore). That function expands shorthand select strings and, for every point param without encodings, sets select.encodings = Object.keys(spec.encoding) — here ['color','x','y'] — without checking fields, bind, or value. Vega-Lite then requires encoding-tuple init; scalar 3 no longer matches, and color is itself the selection condition so the identity is circular. The same injection is the #8765 bind_radio/bind_select failure (bind params also lack encodings). Not a duplicate: #8765 is bind widgets rendering broken; #10308 is default value ignored. Widget Python state is a second surface (VegaLiteStateSerde.deserialize(None) is {param:{}} and writes_allowed=False) but the reported visual bug is the spec mutation. Suggested fix: skip encoding injection when fields, encodings, or bind is already set; avoid using condition-only channels as identity; add unit tests for fields+value and bind, plus an e2e that the default bar stays highlighted with on_select='rerun'. Do not strip value. Coordinated with #8765 in the same function. Not prototyped: not a one-liner because the injection still must run for unspecified point selections (IndexSelection vs PointSelection, altair#3285) and a full fix needs tests plus bind/condition-channel handling.


</details>

### [#10805](https://github.com/streamlit/streamlit/issues/10805): Widget state is not persisted after adding run_every to a fragment

- **Already closed/fixed:** True
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 2
- **Requires/preferred upstream fix:** False

The reported interrupt-cleanup + run_every + page-switch reset no longer reproduces on current develop: a LocalScriptRunner fragment auto-rerun keeps the keyed radio, including after switching pages with no widget protos. The historical failure mode is still latent — `_is_stale_widget(None)` is unconditionally True, and only an accidental WStates.clear() that leaves widget_metadata in place prevents eviction. Draft PR #14064 is unmerged and based on the outdated claim that compact wipes metadata.

<details>
<summary>Root-cause notes</summary>


Issue #10805 (OPEN, type:bug + status:confirmed + priority:P3 + feature:st.fragment, Streamlit 1.43.1) is the documented interrupt-cleanup pattern (st.session_state[key] = st.session_state.get(key, default) before instantiating a keyed widget) failing across MPA pages once @st.fragment(run_every=...) has fired. kajarenc reproduced it; a later comment notes the same drop after any fragment-scoped rerun, not only run_every. Draft PR #14064 (open, not merged) proposed treating metadata=None as preserve during fragment-only runs. On 2026-08-28 develop the symptom is gone: AppTest still shows interrupt-cleanup surviving a page switch without a fragment-only rerun; SessionState compact + fragment cleanup keeps the keyed value; LocalScriptRunner full run → select option 2 → fragment auto-rerun → switch to pages/1_other_page.py keeps option 2 even with empty widget_states. Root cause of the original report: after a fragment-only run, _compact_state() copies values onto widget ids (SessionState._keys() rewrites user keys through KeyIdMapper) and clears _new_session_state; _remove_stale_widgets then consults _is_stale_widget. If metadata is missing, that helper returns True without checking active_widget_ids or fragment_ids_this_run, so the outside widget id is dropped and interrupt-cleanup has nothing to copy on the next page. Current WStates inherits MutableMapping.clear, which deletes states but not widget_metadata, so leftover metadata.fragment_id is None and the existing 'unrelated to running fragments' branch preserves the widget. Explicitly wiping widget_metadata after compact reproduces the total loss. Widget element ids do not include fragment_id (compute_and_register_element_id hashes active_script_hash + key/kwargs); fragment identity is only WidgetMetadata.fragment_id from calc_hash(module.funcname + delta_path). Cross-page identity is the page hash in the element id, which is why interrupt-cleanup (or persist_state='session' from #15645) is required at all. Remaining work is hardening, not a product change: make fragment-run missing-metadata preserve explicit, add a ScriptRunner regression test, and close or recast #14064. Official workaround now: persist_state='session' on the keyed widget.


</details>

### [#10880](https://github.com/streamlit/streamlit/issues/10880): `st.dataframe` displays wrong indizes for pivoted dataframe

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Still broken on develop. After set_index + unstack, a MultiIndex with two levels both named Index is stored correctly in Arrow (outer then inner by position) but Quiver looks up index columns by field name, so apache-arrow-js getChild('Index') returns the first level twice.

<details>
<summary>Root-cause notes</summary>


Issue is OPEN (P3, confirmed, also labeled feature:st.dataframe / st.data_editor / upstream). Reporter: df.set_index('Index'); st.dataframe(df.T.corr().unstack()) shows the outer index twice instead of outer+inner. Works with default RangeIndex. Lukas confirmed 2025-03-25: duplicate index names; suggested a warning (never added). Related open enhancement #10932 (duplicate column names). No linked fix PRs; #3696 is a different closed Arrow conversion bug; #15891 is CSV MultiIndex column headers. AppTest 2026-08-28: proto schema for the unstacked frame is ['0','Index','Index']; positional columns are data, outer [X,X,X,Y,Y,Y,Z,Z,Z], inner [X,Y,Z,X,Y,Z,X,Y,Z]. pandas metadata index_columns=['Index','Index']. Frontend parsePandasIndexData uses table.getChild(indexCol) and parsePandasIndexColumnTypes uses fields.find(name) (arrowParseUtils.ts); PandasSchema comments claim index names are guaranteed unique. Unnamed MultiIndex uses unique __index_level_N__ so it works. convert_arrow_bytes_to_pandas_df / pyarrow read_pandas() crashes (ValueError: invalid literal for int() with base 10: 'Index') so AppTest.value also fails. PyArrow Table.column('Index') raises 'exists 2 times'. Display fix belongs in Streamlit (positional lookup and/or uniquify physical field names before serialize). Not prototyped: needs parser + serialization + tests across dataframe/table/editor, same class as #10932.


</details>

### [#11115](https://github.com/streamlit/streamlit/issues/11115): session_state not preserved when using st.switch_page

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

st.switch_page omits widget_states, so ScriptRunner's page-change cull drops every widget — including keyed widgets in the common script that remount on every page. Sidebar and st.page_link keep those values because the frontend sends common-script widget states; persist_state="session" and non-widget keys also survive. On current develop the key remounts at the widget default (no AttributeError); the value is still lost.

<details>
<summary>Root-cause notes</summary>


Issue #11115 (OPEN, confirmed P3, filed 2025-04-16 against 1.44.1) reports that a sidebar checkbox with key="unit" in streamlit_app.py (before st.navigation().run()) stays True across sidebar/st.page_link navigation but disappears after st.switch_page, originally as AttributeError. No linked PR; timeline has no cross-references. persist_state (2026) is an opt-in workaround for unmounted widgets, not a fix for always-mounted common-script widgets. Related: #7338/#8425 introduced the page-change cull; #10169 is pending uncommitted edits on rerun/switch_page (different). AppTest (work-tmp/p3-bugs/11115/repro_app.py) reproduces on develop: after checking unit and unit_persist, st.switch_page yields unit=False (reset), unit_persist=True, plain non-widget key kept; no exception. AppTest.switch_page() is not this bug (it sends widget states). Root cause: execution_control.switch_page builds RerunData without widget_states. script_runner on page_script_hash change calls session_state.on_script_finished(widget_ids) using rerun_data.widget_states, which is empty, so _remove_stale_widgets culls all widgets before the new page body. Frontend onPageChange instead keeps mainScriptHash elements and sends those widget states — that is why page_link works. Common-script IDs are stable (active_script_hash=main_script_hash), so remount uses the default. AttributeError is gone because the checkbox remounts before page code; the value is still wrong. Fix (complexity 3, not prototyped): on switch_page page-change, treat common-script widget IDs as active (track IDs registered under main_script_hash, like _query_param_bound_widget_ids). Attaching all get_widget_states() would also leak page-local keys for one run and risk #7338. Must honor persist_state page/session and query-param binding; add AppTest via button-triggered st.switch_page plus e2e. No product decision: frontend already defines intended common-script behavior.


</details>

### [#11178](https://github.com/streamlit/streamlit/issues/11178): plotly_chart fullscreen with image shrinks plot

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Confirmed regression since 1.34: toggling Plotly fullscreen on go.Image (or px.imshow) charts shrinks the plot area cumulatively. Root cause is Streamlit persisting Plotly-mutated layout.width/height through onUpdate and container measurement, which Image traces rewrite to preserve aspect ratio. A Copilot fix PR (#13605) was closed unmerged; develop still has the loop.

<details>
<summary>Root-cause notes</summary>


Issue is open, labeled type:bug / status:confirmed / priority:P3 / feature:st.plotly_chart, assigned to sfc-gh-lwilby. kmcgrady reproduced it on issues.streamlit.app; a second user reproduced on 1.48.0 (DICOM viewer). Duplicate search: related but distinct from #8076 (scroll-zoom also changes Image plot size — same onUpdate class), #5644/#5645 (scatter fullscreen size, fixed in 1.14 by resetting dimensions on exit), and #11327 (reset-axes after fullscreen, fixed in #11498). PR #13605 (Jan 2026, sfc-gh-kmcgrady / Copilot) attempted this exact fix, was converted to draft, then closed unmerged; commit 3ab225f163 is not an ancestor of develop. Frontend still uses chartContainerHeight for non-fullscreen height, StyledPlotlyChartContainer height:100%, render-time setPlotlyFigure when layout size differs, and onUpdate that saves Plotly's full figure including layout.width/height. go.Image specs do not set layout.height (so #13605's initialFigureSpec.layout.height branch would not even apply to the reported repro). Image traces uniquely constrain aspect ratio and report a smaller layout on relayout; Streamlit then treats that as the new source of truth, so each fullscreen enter/exit ratchets size down. A correct fix should (1) treat width/height as React-controlled and not adopt Plotly's onUpdate dimensions, (2) restore pre-fullscreen size on collapse rather than measuring a 100% container during the transition, and (3) still persist zoom/pan/selection. Must not break height='stretch' or the 450px content-height LayoutConfig. Complexity 3 because the previous attempt was abandoned for those interactions; not a 1-2 prototype.


</details>

### [#11276](https://github.com/streamlit/streamlit/issues/11276): Plotly bar graph point selection giving wrong values for x and label

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** True

Confirmed P3: st.plotly_chart on_select forwards Plotly.PlotSelectionEvent.point.x/label unchanged. For grouped bars on a date axis those fields are the visual (bargap-offset) coordinate, not the category date — 2025-07-31 value2 becomes 2025-08-05 14:24. develop does not remap them; a Streamlit-side bar-only rewrite is possible but chart-type-sensitive.

<details>
<summary>Root-cause notes</summary>


Issue is open, labeled type:bug / status:confirmed / priority:P3 / feature:st.plotly_chart / upstream. No linked PRs or duplicates; #8760 is a different on_select gap (imshow/heatmap). Maya confirmed the payload is react-plotly.js PlotSelectionEvent as-is and suggested looking up df[date][point_index] via curve_number. The heitormarcal comment is an unrelated rendering complaint.

Root cause: handleSelection (frontend/lib/src/components/elements/PlotlyChart/utils.ts) spreads each Plotly point, strips data/fullData, and JSON.stringifies it. It never substitutes data.x[pointIndex]. px.bar with Python date x + barmode='group' serializes x as 'YYYY-MM-DD' (correct in the figure spec). Plotly.js then treats the axis as date (linear ms) and offsets grouped traces. Default bargap=0.2 and two traces yield ±0.2 * min_category_gap. For month-end 2025 dates the min gap is 28 days (Jan 31→Feb 28), so the value2 bar at 2025-07-31 sits at +5.6 days = 2025-08-05 14:24:00 — exactly the reporter's example. label is the same formatted offset date. y is correct. JSON widget state makes x a str (not a Python date).

Not fixed on develop. E2E st_plotly_chart_select.py covers a single-series numeric-year bar and a stacked categorical bar, not grouped date bars. A Streamlit mitigation could overwrite x/label from point.data.x[pointIndex] for bar traces only; doing that for histograms/boxes would be wrong because point.x is a computed bin/center. That gating plus date-string vs Date serialization is complexity 3. True event-coordinate fix belongs in Plotly.js. User workaround: ignore x/label and join on point_index + curve_number.


</details>

### [#11344](https://github.com/streamlit/streamlit/issues/11344): Custom components rendered in non-active tabs rendered with height of 0

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Custom v1 component iframes that first load under a display:none ancestor (inactive st.tabs panels, also collapsed expanders) report scrollHeight 0 in Chrome and keep that iframe height when shown. develop still force-mounts hidden tab panels with display:none (#15894) and ComponentInstance never remesures on visibility. A host-side remesure-on-visible fix is feasible without API changes; do not drop display:none (that regresses tab stacking).

<details>
<summary>Root-cause notes</summary>


Confirmed open P3. Duplicate #7376 documented Chrome document.body.scrollHeight===0 while the tab is hidden, then a real height after switch; it was closed as resolved in 2024 without a linked fix and reports continued. Current Tabs keep all panels mounted (shouldForceMount, #5069) and hide inactive ones with display:none keyed on $isActive (explicitly restored in #15894 to fix #15892/#15893 stacking when RAC dropped inert). ComponentInstance defaults iframe height to 0 until SET_FRAME_HEIGHT; streamlit-component-lib setFrameHeight() uses body.scrollHeight and skips repeats via lastFrameHeight, so a first 0 sticks. Tab switch does not remount the iframe; ResizeObserver on withCalculatedWidth often does not fire for display:none ancestors in Chrome, which is why viewport resize (a real width change -> RENDER) is the known workaround. Same pattern for collapsed <details> expanders. CCv2 is out of scope (no setFrameHeight). Fix: IntersectionObserver/checkVisibility in ComponentInstance, re-send RENDER when becoming visible, optionally ignore height 0 while hidden; add unit + e2e coverage. Do not revert display:none. Incomplete to only patch component-lib because published components pin old versions. Complexity 3: visibility across tabs/expanders, no stacking regression, cross-origin iframes cannot be measured from the parent.


</details>

### [#11346](https://github.com/streamlit/streamlit/issues/11346): Tick styling inconsistent in `st.bokeh_chart()` vs `streamlit_bokeh()` for caliber theme

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** False
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** True

Confirmed styling bug, but not in this repo: st.bokeh_chart was removed in #15636 and streamlit-bokeh still applies named Bokeh themes via frontend use_theme() after json_item() serialization, so caliber's Axis major_tick_line_alpha=0.25 (and #5B5B5B defaults) wash user tick colors into near-invisible grey on dark backgrounds. A naive streamlit-bokeh PR (#59) that set bokeh_theme=None was closed unmerged; the real fix belongs in streamlit/streamlit-bokeh (apply named themes in Python json_item(theme=...) and keep frontend use_theme only for the Streamlit theme).

<details>
<summary>Root-cause notes</summary>


Issue still OPEN with labels type:bug, status:confirmed, priority:P3, papercut, area:styling, feature:st.bokeh_chart, and upstream. Maya confirmed with screenshots that legacy st.bokeh_chart showed lightsteelblue/yellow ticks while streamlit_bokeh(theme='caliber') showed dark-grey/missing ticks on the same plot. No streamlit/streamlit PR fixes this; the only attempt is streamlit/streamlit-bokeh#59 (closed, not merged). Related #11085 (missing axis lines under the default Streamlit theme) was closed as intended — that theme sets Axis major_tick_line_alpha/axis_line_alpha to 0 on purpose; this issue is specifically about named Bokeh theme 'caliber' not honoring user tick colors. On current develop, lib/streamlit has no bokeh_chart implementation (removed in #12964 then fully deleted in #15636); the public replacement is the streamlit-bokeh custom component. streamlit_bokeh() serializes with json_item(figure) (no theme argument) and sends bokeh_theme to the iframe/CCv2 frontend, which calls Bokeh.require('core/properties').use_theme(Bokeh.Themes.caliber) before embed_item. BokehJS Property.initialize uses JSON values when present, otherwise global_theme. Caliber sets Axis major_tick_line_color='#5B5B5B' and major_tick_line_alpha=0.25. The reporter set colors but not alpha; alpha therefore comes from caliber. lightsteelblue at 25% on #2c2c2c composites to ~#585858, matching the 'dark grey ticks' report. Legacy st.bokeh_chart never called use_theme, so unserialized themed defaults used BokehJS intrinsic alpha=1.0 and user colors stayed opaque. Correct fix is in streamlit-bokeh: pass named themes into json_item(..., theme=...) (Bokeh Python merge keeps dirty user props), skip frontend use_theme for those themes, and leave use_theme only for theme='streamlit'. Do not resurrect st.bokeh_chart. Workaround: set major/minor_tick_line_alpha=1 alongside tick colors.


</details>

### [#11360](https://github.com/streamlit/streamlit/issues/11360): Multiple `st.audio` calls with same parameters and autoplay=True raises DuplicateWidget error, prompts you to add a key, but you can't add a key

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Still broken on develop: autoplay registers a content-hashed element ID with user_key=None, so repeated identical st.audio/st.video calls raise StreamlitDuplicateElementId and tell users to pass a key that the APIs do not accept. A community PR (#15995) already prototyped key + occurrence-counter disambiguation but went stale unmerged.

<details>
<summary>Root-cause notes</summary>


Root cause is in marshall_audio/marshall_video (lib/streamlit/elements/media.py): only when autoplay=True do they call compute_and_register_element_id with user_key=None and kwargs (url, mimetype, timing, loop, autoplay, width, plus sample_rate for audio). IDs are stable hashes of those args plus form_id and root container (main vs sidebar), not delta path, so a loop of the same file collides. The frontend (Audio.tsx / Video.tsx) needs that id to store preventAutoplay in WidgetStateManager.elementStates so remounts do not replay autoplay; without an id, autoplay is forced off. StreamlitDuplicateElementId always says to pass a unique key, but inspect.signature(st.audio) has no key (TypeError if you try). AppTest on 2026-08-28 confirmed: no-autoplay duplicates OK; single autoplay OK; three identical autoplay audio/video raise; key= is rejected; distinct sample_rate values dodge the ID collision but emit the unused-sample_rate warning. Same bug for st.video. Related: #11424 (Plotly duplicate IDs; Plotly already has key). Closed unmerged PR #15995 added key plus an occurrence-counter fallback; it never landed (stale). Correct fix is add optional key on both commands (docs, typing, e2e remount-no-autoplay) and pass user_key through. Optional extra: auto-disambiguate unkeyed duplicates (counter vs parent metadata) so the crash goes away without a key; do not salt a single player's ID with layout position or remounts will reset preventAutoplay. Not prototyped: public API + identity/autoplay semantics, not a 1-2 change.


</details>

### [#11367](https://github.com/streamlit/streamlit/issues/11367): Bug st.toast breaks the app when executed from a callback

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Still reproducible on develop: st.toast from a widget callback inside @st.dialog writes a toast leaf at EVENT[0], replacing the open dialog BlockNode. The next fragment deltas then call setIn on that ElementNode and the frontend white-screens.

<details>
<summary>Root-cause notes</summary>


Issue #11367 (OPEN, type:bug + status:confirmed + priority:P3 + feature:st.toast + feature:st.dialog; Streamlit 1.45.0) reports that st.toast() inside an on_click callback of a button that lives in @st.dialog whitescreens the app. The JS error (also reported on closed duplicate #9871) is "'setIn' cannot be called on an ElementNode" from SetNodeByDeltaPathVisitor.visitElementNode. AppTest of the issue repro on 2026-08-28 confirms the backend collision: after opening the dialog, EVENT[0] is a dialog Block with children; after clicking the callback button, EVENT[0] is a Toast leaf and the dialog is gone. The fragment-callback warning is also printed ("displaying elements is not officially supported because those elements will replace the existing elements at the top of your app"). st.toast is bound to the event DG (lib/streamlit/__init__.py toast = _event.toast). @st.dialog is also created on event_dg (dialog_decorator.py). _needs_outside_wrapper treats EVENT as single-owner and does not wrap top-level event writes (unlike SIDEBAR/BOTTOM). Callbacks run first with a reset event cursor, so the toast is enqueued at delta path [RootContainer.EVENT, 0] == [2, 0] — the same slot as the live dialog. On the browser fragment rerun the dialog block is not recreated; the fragment then writes children at [2, 0, …] into the toast ElementNode and applyDelta throws. Control cases: main-script callback toast is fine (no dialog to overwrite); toast from if st.button inside the dialog is the supported path and is covered by e2e test_toast_above_dialog (that test does not use on_click); a plain @st.fragment callback toast lands at EVENT[0] without crashing because nothing else lives there. #9621 (balloons in a fragment callback) is the same family but balloons are bound to _main, so they clobber MAIN rather than replacing the dialog. Closed #9871 is the same crash, closed as 'callbacks should only mutate session_state' with an if-button workaround; #11367 was later confirmed as a P3, so a white-screen is not acceptable. Unmerged attempts: PR #11766 (closed) and draft PR #13871 (reset callback DG/cursors). Resetting cursors does not help — the event cursor is already 0. A real fix needs an event-container policy so one-shot EVENT leaves (toast) cannot occupy the dialog's slot during fragment/callback runs (reserved toast lane, do not reset EVENT on fragment reruns, or frontend refuse to replace a BlockNode with a toast and/or recover setIn), plus a callback-in-dialog e2e. Not prototyped: moderate cross-layer work, not a 1–2 line change.


</details>

### [#11419](https://github.com/streamlit/streamlit/issues/11419): Timeout on Android Chrome Browser for st.file_uploader, cant upload file

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Android Chrome backgrounds the tab in the system file picker, which drops Streamlit's WebSocket; st.file_uploader then cannot send fileUrlsRequest and the selected file is lost. 1.52 (#13132) raised the Android connecting timeout from 15s to 60s and rejects disconnected URL requests with an error — a mitigation, not a full fix. A complete fix needs visibility-aware reconnect plus upload state that survives the reconnect rerun remount.

<details>
<summary>Root-cause notes</summary>


Issue is OPEN, confirmed (sfc-gh-nbellante), still valid on develop. Repro: Android Chrome, open st.file_uploader, wait ~15s (now ~60s) in the system file manager, then pick a file; status shows Connecting and the file never appears. Fast picks and desktop browsers work. Root cause is not FileUploader/react-dropzone (plain <input type=file>, useFsAccessApi=false). Upload requires a live WebSocket: dropHandler -> FileUploadClient.fetchFileURLs -> App.requestFileURLs sends BackMsg.fileUrlsRequest -> server returns URLs -> axios POST. When !isServerConnected or !sessionInfo.isSet, requestFileURLs rejects immediately (App.tsx, added in #13132) because queue-and-retry was judged unsafe: reconnect reruns the script, remounts FileUploader, and drops the promise callback and local files state. Android backgrounds the tab in the picker; Chrome often closes the socket (onclose). FSM goes CONNECTED -> CONNECTION_CLOSED -> PINGING_SERVER -> CONNECTING and starts WEBSOCKET_TIMEOUT_MS (connecting handshake only). Handshake cannot finish while the tab is frozen; the timer fires (15s non-Android, 60s Android via isAndroidDevice in frontend/connection/src/constants.ts, cited to this issue) -> CONNECTION_TIMED_OUT and Connecting UI. Returning from the picker fires input.change while still disconnected. No visibilitychange/document.hidden handling exists in frontend/. Server ws ping 30s/30s can also drop a frozen tab around 60s; disconnectedSessionTTL default 120s is usually enough to restore the session. PR #13132 (merged 2025-11-26) explicitly called a proper fix complicated and only mitigated P2->P3. PR #15770 reconnect backoff (250ms-4s after stream close) can widen the onChange-vs-CONNECTED race. Related: #12905 closed as the same Android failure; #7230 older mobile Chrome uploader; #13627 is a different multi-select issue. camera_input/chat_input/audio_input share fetchFileURLs and can hit the same race. Full fix: pause connecting timeouts / defer reconnect until visible; queue file URL requests; persist in-flight File objects outside the FileUploader instance so remount does not wipe them; flush after CONNECTED. Not prototyped (complexity 3). Desktop make debug cannot reproduce the Android picker backgrounding.


</details>

### [#11671](https://github.com/streamlit/streamlit/issues/11671): A long sidebar allows the collapse control to get scrolled out of view preventing sidebar collapsing

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** True
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

The collapse chevron lives in stSidebarHeader inside overflow:auto stSidebarContent, so a long sidebar scrolls it off-screen. develop is unchanged; open PR 13825 pins the header behind a new client.sidebarStickyHeader config but is blocked on product (jrieke is unsure the chrome should change).

<details>
<summary>Root-cause notes</summary>


Issue is OPEN, confirmed P3, 3 thumbs-up, no user comments. Root cause is layout, not a missing click handler: Sidebar.tsx renders StyledSidebarHeaderContainer (logo + StyledCollapseSidebarButton / stSidebarCollapseButton) as a child of StyledSidebarContent, which is height 100% + overflow auto + scrollbar-gutter stable both-edges. StyledSidebarHeaderContainer is a non-sticky flex row (height theme.sizes.headerHeight = 3.75rem). Desktop hover on the whole content toggles the chevron visibility; mobile always shows it. Once scrollTop exceeds the header, the only in-sidebar collapse control is gone. Workaround: scroll back to top, or (after collapsing) use Header.tsx stExpandSidebarButton; mobile also collapses on outside tap or SidebarNav page click. No keyboard shortcut. Not a duplicate of closed #11449 (overlap when expanded). PR 11663 is unrelated top-nav. Direct fix attempt is open PR 13825 (harshang03, Feb 2026): position sticky + background + z-index on the header, default-on, plus host/lib/config plumbing (LibConfigContext, hostConfigHelpers, client.sidebarStickyHeader in config.py and host-config). Labeled change:feature, status:needs-product-approval, missing:visual-demonstration. Johannes asked for a video and said he is not sure the behavior should change. That config is not on develop. A one-line sticky would work because the header is a direct child of the scroll container, but shipping it needs a product call (pin whole header/logo vs floating chevron vs split the scroll DOM vs keep current chrome) plus opaque sidebar-themed background, z-index above widgets, padding instead of marginBottom, hover/locked/mobile preserved, and an e2e that scrolls stSidebarContent and asserts the button stays in view. PR 13825 also adds flex-column on the scroll box without flex:1 overflow on the body, which can break scrolling. No prototype: complexity 3 and blocked on product. Repro: work-tmp/p3-bugs/11671/repro_app.py.


</details>

### [#11974](https://github.com/streamlit/streamlit/issues/11974): `theme.chartCategoricalColors` requires a full reload to be applied to Plotly charts

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Confirmed frontend bug: Plotly theming string-replaces placeholder hex colors once, then re-applies theming on the already-themed figure, so config.toml / light-dark palette changes never remap. Altair rebuilds from the original spec on every theme change; a full reload works because widget figure state is discarded. Three prior PRs (#12078, #13854, #16359) stalled on preserving zoom/selection/non-Cartesian interaction state.

<details>
<summary>Root-cause notes</summary>


Root cause is Streamlit's Plotly color-placeholder design, not a Plotly.js template cache and not a missing theme broadcast. Backend `streamlit_plotly_theme.py` stamps CATEGORY_0..9 as `#000001`–`#000010` (plus sequential/diverging/GO placeholders) into the serialized figure. Frontend `replaceTemporaryColors` / `applyTheming` substitutes those with `theme.colors.chartCategoricalColors` once. `PlotlyChart` keeps the result in `plotlyFigure` state, persists it via `widgetMgr` `onUpdate`/`onInitialized`, and the theme `useEffect` calls `applyTheming(prevState, ...)`. After the first pass the placeholders are gone, so later `chartCategoricalColors` (or sequential/diverging) changes are no-ops even though `App.processThemeInput` does update the Emotion theme on config rerun. Vega-Lite instead regenerates from the original spec with `theme` in `useVegaElementPreprocessor` deps. The intended fix is to re-theme from memoized `initialFigureSpec` and merge back interaction-only fields; that merge is the hard part (selections, axis ranges, 3D/geo/map, legend, recovered widget state, stable-id spec updates). Issue remains OPEN on develop; e2e `test_plotly_with_custom_theme` currently reloads after injecting theme, which matches the bug.


</details>

### [#12051](https://github.com/streamlit/streamlit/issues/12051): Thread 'ThreadPoolExecutor-4_0': missing ScriptRunContext! This warning can be ignored when running in bare mode.

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** True
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** True

LangChain/LangGraph still invoke StreamlitCallbackHandler methods on ThreadPoolExecutor workers that have no ScriptRunContext, so writes into pre-created containers raise NoSessionContext. Streamlit's own handler was removed in #15051; the runtime still stores context as a thread attribute, and calling st.* from library threads remains unsupported. The callback crash belongs in langchain_community; a Streamlit-side auto-attach for every pool would be a product decision.

<details>
<summary>Root-cause notes</summary>


Issue #12051 (OPEN, type:bug + status:confirmed + priority:P3 + area:threading/processing + area:integrations + feature:runtime) reports StreamlitCallbackHandler.on_tool_start raising NoSessionContext plus the get_script_run_ctx warning Thread 'ThreadPoolExecutor-4_0': missing ScriptRunContext! when a LangGraph create_react_agent tool runs. ScriptRunContext is stored on the Thread object (streamlit_script_run_ctx), not in a ContextVar. get_script_run_ctx() reads only that attribute. ThreadPoolExecutor workers are started lazily and reused; they never inherit the script thread's attribute. add_script_run_ctx(thread) wraps thread.run only for not-yet-started threads, so attaching after submit is a no-op (confirmed in test_repro.py). Self-attach from inside the worker — add_script_run_ctx(ctx=saved_ctx) — does work and is the pattern PR #12052 used. Bare st.markdown() on a pool worker warns and no-ops because _cursor is None. The original crash is the other path: the handler creates a container/expander on the script thread (provided cursor), then the worker calls .markdown()/.update()/.expander() on that DeltaGenerator; _enqueue sees a cursor and calls enqueue_message(), which raises NoSessionContext when ctx is missing. AppTest on work-tmp/p3-bugs/12051/repro_app.py reproduces both the warning and that exception, and shows the self-attach workaround. Streamlit's copy of StreamlitCallbackHandler was deleted in merged PR #15051 (May 2026); users were told to import langchain_community.callbacks.StreamlitCallbackHandler. That community handler still has no add_script_run_ctx calls (checked 2026-08-28). Streamlit-owned thread pools already propagate context: ParallelFragmentCoordinator uses _scoped_ctx_attach + copy_context().run(). cache_data background refresh does not, and must not call st.*. Community workaround threads on #1326 wrap every on_* method with add_script_run_ctx. Related: #1326 (better missing-context error, OPEN enhancement), #7851 (friendlier multi-threading, OPEN), #8490 (CLOSED 2026-07-24 — team: st.* from library threads remains unsupported; use st.fragment(parallel=True) or #6687). PR #12052 (11-line handler attach) closed stale 2026-03-07 and cannot land because the file is gone. PR #16160 catalogs this as threading blocker T1. A Streamlit-only auto-fix that makes every third-party ThreadPoolExecutor inherit ScriptRunContext would endorse concurrent UI writes (cursor races, unpredictable order) and needs a product call. The LangChain-specific crash is an upstream one-liner in langchain_community. A Streamlit incremental improvement (public scoped-attach helper, ContextVar storage so copy_context works, clearer warning that this is not bare mode) is feasible but does not by itself fix uncooperative libraries. No fix prototyped (complexity 3).


</details>

### [#12065](https://github.com/streamlit/streamlit/issues/12065): Sidebar remains open when navigating through pages with `initial_sidebar_state="collapsed"`

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** True
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Confirmed regression on develop: after localStorage persistence (#12024 / #11709), AppView prefers the app-wide saved collapse flag over each page's explicit initial_sidebar_state, and handlePageConfigChanged ignores page-entry when the enum value is unchanged. Open PR #15952 implements a page-entry override that still honors the stored preference on reload/rerun, but it is unmerged and the persist-vs-per-page precedence still needs a product call.

<details>
<summary>Root-cause notes</summary>


Root cause is frontend-only. st.set_page_config(initial_sidebar_state=...) is sent as PageConfig and stored on App state only when the enum differs from the current value and is not SIDEBAR_UNSET. AppView then initializes and updates isSidebarCollapsed by preferring getSavedSidebarState(pageLinkBaseUrl) over shouldCollapse(initialSidebarState). The localStorage key is per-app, not per-page, so one toggle (or a prior visit) permanently overrides every page's config, including destination pages that set collapsed. Multipage nav keeps the sidebar mounted across pages, so React collapse state also carries over. When two pages both set collapsed (or a page with no st.sidebar widgets follows an open sidebar), the enum does not change and AppView never re-applies config. A naive always-apply-config fix would break reload/resize persistence and the existing e2e that asserts localStorage wins; the correct fix must distinguish page navigation from rerun/reload, ignore shared-main-script config, not persist the page-entry override, and keep locked-sidebar behavior. That is already prototyped in unmerged PR https://github.com/streamlit/streamlit/pull/15952.


</details>

### [#12069](https://github.com/streamlit/streamlit/issues/12069): st.empty does not clear removed elements

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Confirmed on develop: rewriting an st.empty() container in the same script run with fewer children leaves leftover nodes visible. Stale cleanup is scriptRunId-based, so same-run extras are never pruned; a naive skip-inherit-on-same-run guard (closed PR #15387) would also wipe st.status().update() and dialog open/close children. Distinct from #5044, which is backend DuplicateWidgetID after empty() overwrites a widget slot.

<details>
<summary>Root-cause notes</summary>


Issue is OPEN (confirmed P3). AppTest on 2026-08-28 reproduces leftover markdown: after the reporter's 3-iteration empty().container() loop, Special content for 0 and Special content for 1 remain alongside iteration-2 content. Backend deltas are correct (later writes simply omit those children); the leak is inherit-on-replace in AppRoot.addBlock (frontend/lib/src/render-tree/AppRoot.ts) and the mirrored copy in AppTest parse_tree_from_messages. When a same-type Block is replaced, the new node keeps the previous children so widget/React state survive reruns. Incoming deltas overwrite by index via SetNodeByDeltaPathVisitor; extras are supposed to drop in ClearStaleNodeVisitor, which only removes nodes whose scriptRunId differs. Same-run empty rewrites stamp leftovers with the current run id, so they stay. Single-element empty replacement (new_element) already works; the bug is shrinking nested blocks. PR #15387 (Fix stale children when rewriting blocks in same run) implemented existingNode.scriptRunId !== scriptRunId, was never merged, and closed as stale. That one-liner is unsafe: st.status().update() and Dialog._update() re-send add_block in the same run as a metadata refresh without re-emitting children. A prototype of skip-inherit also broke AppTest test_removed_widget_does_not_persist_on_rerun (status children vanished). Correct fix is a replace-vs-update signal, e.g. Block.reset_children set from _block() when parent_cursor.is_locked (empty/placeholder slot), not from status/dialog/fragment wrapper re-emits; frontend skips inherit only when that flag is set. Also update AppTest's parser. #5044 is related but distinct: same empty() same-run trigger, but StreamlitDuplicateElementId from widget_ids_this_run (PoC PR #10186). Same-label button after placeholder.empty() still raises; leftover markdown does not. Related: #10907 dialog identity inherit exception, #6063/#10126 explicit clear APIs, #14280/#14706 rerun-clear reports.


</details>

### [#12260](https://github.com/streamlit/streamlit/issues/12260): Regression: Selectbox/Multiselect keyboard focus not activating on mobile (only works in desktop mode)

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** True
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

The original accept_new_options=True repro is already fixed on develop (#12219/#12330). The remaining reopened complaint is the intentional mobile heuristic: default selectbox/multiselect with <=10 options sets the search input readOnly so the software keyboard never opens. Changing that conflicts with #7513 and the #5979 product decision to hide the keyboard on small mobile pick-lists.

<details>
<summary>Root-cause notes</summary>


Issue is OPEN (reopened 2025-10-04). Original reporter (gquinche) used accept_new_options=True; on 1.48.1 tapping the widget opened the dropdown but not the software keyboard, unless the browser was in desktop-site mode. jrieke first closed this as fixed by #12219 (shipped 1.49, also closed #12205). wrb2012 then reported that 1.49/1.50 still hide the keyboard unless accept_new_options=True; jrieke reopened. Current develop still implements: inputReadOnly = isMobile() && options.length <= 10 && !acceptNewOptions && !isFilterNone in frontend/lib/src/components/shared/Dropdown/Selectbox.tsx and the same rule in Multiselect.tsx. Unit tests explicitly lock the small-list readOnly policy. isMobile() uses parseUserAgent(navigator.userAgent).deviceType === 'mobile', which is why “Desktop site” works: the UA is no longer classified mobile. The heuristic originated in #5979 (Jan 2023, requested by jrieke) as a UX enhancement, predating accept_new_options; #12219 only added the acceptNewOptions exception, and #12330 copied it to Multiselect. RAC migration (#15438/#16175) kept the same rule. #7513 is related but distinct: it is about the keyboard remaining after a value is chosen (dismiss), not about opening/focusing the search input. A naive fix (drop readOnly) restores type-to-filter on small lists but re-opens #7513. A complete fix needs a product call on when mobile type-to-filter is allowed, plus blur-on-select and likely inputMode='none' instead of readOnly (readOnly breaks RAC keyboard nav / Chromium ComboBox pointer lifecycle; #15962 already made that switch for filter_mode=None only). Not prototyped: complexity 3 and not a quick isolated change.


</details>

### [#12683](https://github.com/streamlit/streamlit/issues/12683): Dataframes with width="content" are not resizable.

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Still present on develop: content-width dataframes disable the bottom-right resize handle unless they sit in the root container. This is a deliberate PR #12682 trade-off because parent-width measurement collapses inside a fit-content wrapper, and a 100% wrapper breaks horizontal_alignment. A correct fix needs an alternative available-width measurement (likely FlexContext), not a one-line revert.

<details>
<summary>Root-cause notes</summary>


Issue #12683 is OPEN, team-authored (sfc-gh-lwilby), labeled type:bug + status:confirmed + priority:P3 + feature:st.dataframe. Introduced in 1.51.0 by merged PR #12682 ([fix] DataFrame content width horizontal alignment). Community PR #13775 tried to restore resize by changing disableResize to only isInHorizontalLayout; Laura closed it on 2026-02-05 as a revert that does not solve the measurement/alignment conflict. Current develop still has DataFrame.tsx: disableResize = isInHorizontalLayout || (widthConfig?.useContent && !isInRoot). ElementNodeRenderer only applies the 100% wrapper when useContent && isInRoot. useTableSizer maxWidth comes from ElementFullscreenContext width of the immediate parent; for content-width that parent is fit-content, so maxWidth equals the table's own width and resize either collapses the grid or overflows the enclosing container. FlexContext.parentWidth today is only widthConfig.pixelWidth, not a measured ancestor width. Proper fix: measure the nearest stretch/fixed ancestor (ResizeObserver onto FlexContext, or a narrower opt-in) and use that as maxWidth without a 100% element wrapper, then re-enable the handle; must stay performant, flicker-free, and look natural when horizontal_alignment is center/right. A lesser-impact alternative is to re-enable resize + 100% wrap only when the parent alignment is default left. No public API change. Not a glide-data-grid / re-resizable upstream bug. Complexity 3: localized but layout-sensitive; do not ship the #13775 revert. Fix not prototyped.


</details>

### [#12865](https://github.com/streamlit/streamlit/issues/12865): Fullscreen menu partially hidden in fixed height containers.

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

The hover toolbar is position:absolute at top:-2.65rem, so any pixel-height ancestor with overflow:auto (st.container(height=N), st.form(height=N), etc.) clips it. The bug is still on develop; two prior PRs (#11748 portal draft, #14471 closed fixed-overlay) did not land.

<details>
<summary>Root-cause notes</summary>


Confirmed open P3 (assigned sfc-gh-lwilby). StyledToolbarWrapper uses position:absolute; top:-2.65rem (TOP_DISTANCE) inside the element. useLayoutStyles sets overflow:auto only for pixel heights; StyledFlexContainerBlock and StyledForm apply that overflow, creating a scrollport that cannot paint overflowing descendants. Bordered padding is only ~1rem, so ~1.65rem of the toolbar is clipped; scrolling makes any toolbar-bearing element at the scrollport top fail the same way. CSS cannot combine overflow-y:auto with overflow:visible. #11704 (form toolbar cutoff) was mitigated for unbounded forms by #11764; Form.tsx still has a TODO that the overflow drill-down goes away once toolbars portal. Intended fix is a shared portal (resume #11748, mount into FLOATING_OVERLAY_PORTAL_ID, not document.body) covering DataFrame, Vega, Image, DeckGL/map, GraphViz, Mermaid. Rejected/insufficient: overflow:visible (breaks scroll), extra padding (fails after scroll), per-instance position:fixed + React state (#14471, scroll jank). Not prototyped: needs hover/position sync, rAF, fullscreen, mobile, React Aria inert, and e2e. No product/API change.


</details>

### [#13009](https://github.com/streamlit/streamlit/issues/13009): Dialog is re-executed if `st.rerun` is triggered in an `if` statement that uses the return val from an `st.button`.

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** True
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Still reproduces on develop: clicking Close inside a @st.dialog re-runs the dialog body once as a fragment before st.rerun() closes it. That is fragment-widget semantics, not a broken rerun/trigger-reset path; AppTest cannot see it, and any real change needs a product call on dialog close vs fragment rerun.

<details>
<summary>Root-cause notes</summary>


Root cause: @st.dialog wraps the body in _fragment() (dialog_decorator.py). A live click on any dialog widget (including Close) is sent by WidgetStateManager with that fragmentId, so AppSession starts a fragment-scoped ScriptRunner run that re-executes the entire dialog body. Only after that second execution does `if st.button(): st.rerun()` request RerunData(fragment_id_queue=[]), which closes the dialog on the following full-app run because the open-button trigger is False. st.rerun() is not what causes the extra run: the same 1→2 body-run delta happens with `if st.button(): pass`. AppTest.from_string().button().click().run() always builds RerunData without fragment_id_queue on a fresh LocalScriptRunner (empty fragment_storage), so body_runs stays 1 and the dialog vanishes — a vacuous pass. PR #16287 added those AppTest cases, then closed unmerged after that was recognized. e2e st_dialog_test.test_dialog_with_rerun_closes_even_if_button_is_clicked_multiple_times only asserts close, not body-run count. Workarounds that avoid the extra body run: session-state sentinel/early-exit (reporter + nbellante), or on_click=st.rerun (callbacks run before the fragment body; probe delta=0). A true 'close without re-executing work above the button' cannot skip the fragment rerun without knowing the body will call st.rerun(), which is not knowable beforehand. Product must choose: document that dialog bodies must be re-entrant (and tighten st.dialog docs), add a dedicated close/frozen API, or change fragment semantics for dialogs. No fix prototyped (complexity 3, product-gated).


</details>

### [#13963](https://github.com/streamlit/streamlit/issues/13963): Back button changes URL query params but not `st.query_params` until user leaves page and comes back

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 2
- **Requires/preferred upstream fix:** False

Same-page browser back/forward fires popstate and reruns the script, but App.getQueryString() prefers this.state.queryParams over document.location.search, so the BackMsg sends the last server-set query string. Passing location.search into onPageChange (and syncing React state) makes st.query_params match the URL; unit tests for that path pass locally.

<details>
<summary>Root-cause notes</summary>


Issue is OPEN (P3, status:confirmed). Reported on 1.54.0; a user confirmed it still on 1.56.0. develop still had the bug before this local prototype. Related: #9279 (closed, cross-page params dropped; fixed by merged PR #13129 preserveQueryParams), #13853 (open, single-page back does not rerun at all), #9878 (open, widget interactions pollute history). Two community fix PRs exist but never landed: draft #13984 and stale-closed #14208.

Root cause is frontend-only. handlePageInfoChanged pushStates on every st.query_params write and stores the string in this.state.queryParams. onHistoryChange then calls onPageChange(hash, undefined, preserveQueryParams=true). sendRerunBackMsg does queryString = queryStringOverride ?? this.getQueryString(), and getQueryString returns state.queryParams whenever it is non-empty. After popstate, location.search is already the restored URL, but React state is still the last PageInfo value, so the rerun BackMsg carries stale params. Backend ScriptRunContext.reset() already calls populate_from_query_string() on same-page reruns, so a correct queryString is sufficient for st.query_params. Leaving the page clears state.queryParams (page-change filter), which is why coming back then works: getQueryString falls through to location.search.

#13853 is a sibling, not a duplicate: without st.navigation, AppNavigation.mainPage is unset, findPageByUrlPath returns null, and onHistoryChange returns before any rerun. Same-page URLs that contain a hash are also skipped (PR #6834), so query-param history with an anchor still would not rerun.

Local prototype in frontend/app/src/App.tsx passes document.location.search into onPageChange, syncs queryParams / SET_QUERY_PARAM, and adds App.onHistoryChange unit tests. Not committed. Remaining production work: e2e for the reporter repro, and optionally the #13853 no-rerun path.


</details>

### [#14290](https://github.com/streamlit/streamlit/issues/14290): Regression in `st.login()` / `st.logout()` Behavior Since Streamlit 1.53

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** True
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Real 1.53 regression: login can 502 behind default NGINX because Streamlit always persists a chunked `_streamlit_user_tokens` cookie (id+access), and logout now RP-redirects with only id_token_hint so Microsoft Entra shows an account picker. Develop has not landed cookie-policy (#14331 draft) or auth.logout_params (#16297); the 502 is operator-workaroundable, the logout UX needs the spec'd secrets config.

<details>
<summary>Root-cause notes</summary>


Three symptoms, two Streamlit workstreams. (1) Cookie/502: oauth callback in starlette_auth_routes.py copies id_token and access_token whenever present and always Set-Cookies `_streamlit_user_tokens`, ignoring expose_tokens (filtering happens only on WebSocket connect). Chunking at INFO produces the reported log. Default NGINX proxy_buffer_size/large_client_header_buffers 502; reporter later succeeded after 16k/32k buffers plus deleting stale pre-1.53 cookies. Duplicate #14960. #14331 would skip storing access_token unless expose_tokens includes access, but ID tokens can still be huge (#12518) and token refresh will need tokens stored; velochy argues docs/proxy config is the real fix. Tornado files in that draft are gone after #14553. (2) Logout picker: #12693 made st.logout 302 to end_session_endpoint with hardcoded client_id, post_logout_redirect_uri, id_token_hint. Entra wants logout_hint; Cognito wants redirect_uri (#14601 closed as duplicate). Spec 2026-05-18-auth-logout-config (PR #15234) and open #16297 add [auth].logout_params templates; Entra {email} vs {login_hint} is unverified. Pre-1.53 cookie-only logout is explicitly out of spec scope. Outlook SSO-wide logout is provider-dependent. (3) Split-cookie log is expected, not a bug. Product still must choose cookie policy, whether to offer local-only logout, and the Entra hint recipe. Not complexity 1-2; no fix prototyped. Live Entra/NGINX not exercised; demonstrate_current_behavior.py confirms logout URL has id_token_hint and no logout_hint.


</details>

### [#14782](https://github.com/streamlit/streamlit/issues/14782): `LinkColumn(width=..., display_text=":material/...` fails to render the icon when the width is less than 4 times the length of the icon's name

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** True

Confirmed on develop: LinkColumn material icons are canvas ligatures, and glide-data-grid slices display text with truncateString(max = width/4) before fillText, breaking the ligature so raw icon-name fragments appear. The right general fix is in glide (skip slice / clip instead); Streamlit can ship that via the existing yarn patch, or add a custom icon-aware Uri renderer.

<details>
<summary>Root-cause notes</summary>


Issue is OPEN, labeled type:bug + status:confirmed + priority:P3 + feature:st.dataframe + feature:st.column_config + upstream. No linked fix PR; develop still extracts the icon name (e.g. open_in_new) and passes it as UriCell.displayData with themeOverride.fontFamily = Material Symbols Rounded (LinkColumn.ts). Glide uri-cell.js draws via drawTextCell → truncateString in data-grid-lib.js, which does data.slice(0, w/4). That matches the reporter's thresholds exactly: open_in_new (11 chars) fails below 44px; signal_cellular_connected_no_internet_0_bar (43 chars) fails below 172px and at width=small (75px). Emojis are one codepoint so they survive the slice. Team discussion (lwilby, lukasmasuch) prefers a glide-side change; Streamlit already yarn-patches @glideapps/glide-data-grid 6.0.4-alpha24. Alternatives: custom LinkColumn cell (like ButtonCell/MediaCell, which fillText the full ligature), icon-name→codepoint map (~15–20kb), or a special-case for :material/open_in_new: (incomplete). Not prototyped: complexity 3 and not a safe one-liner (naive skip-truncate overflows regular text into neighboring cells).


</details>

### [#14837](https://github.com/streamlit/streamlit/issues/14837): `st.dataframe` horizontal scroll bar sometimes not working custom indices

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Confirmed: in a column, width="content" plus a long frozen index makes the horizontal scrollbar look dead because the pinned index overlays the viewport. The real causes are missing available-width for nested content-width dataframes (maxWidth disabled; obvious clamp collapses to ~52px) and useColumnPinning underestimating auto-sized index width as minColumnWidth*2 vs the content-grown containerWidth. PR #15314 (stale, unmerged) fixed the wrong scrollbar-detection theory; this shares a root with #12683.

<details>
<summary>Root-cause notes</summary>


Issue is OPEN/confirmed on develop. Repro is st.columns + st.dataframe(df, width="content") with a long custom index. Lukas: underlying scroll works; the pinned index overlays everything. Automated triage blamed measureTableScrollbars reporting hasHorizontalScroll=false; Playwright on develop (issue comment) measured dvn-stack 550 vs container 344 so detection is true and onPointerDown stopPropagation does run. Real layout: nested content-width dataframes use CSS fit-content and LARGE_OVERFLOW_VISIBLE (root-only width:100% wrapper is skipped). disableResize is true via (useContent && !isInRoot) — the column FlexContext is vertical, not isInHorizontalLayout — so Resizable maxWidth is omitted and the grid lays out at content width inside a ~344px column with overflow visible. Glide's viewport is then the unclipped content width. Passing maxWidth unconditionally collapses to ~52px because ElementFullscreenContext containerWidth is the ResizeObserver of StyledFullScreenFrame (width 100%) inside a fit-content parent, which reports 0/-1; useTableSizer then uses minColumnWidth+borders. Pinning: index columns are isPinned true; freezeColumns becomes 0 only if pinned width > 60% of containerWidth, but auto-sized col.width is undefined so the heuristic uses minColumnWidth*2 (~100px) while actual auto width can reach maxColumnAutoWidth (~500px). After the fit-content parent grows, containerWidth is the content size not the visible column, so the 60% check never fires and the frozen index covers the column. PR #15314 closed stale without merge (wrong scrollbar theory plus a getBounds unpin guard with width=content feedback-loop risk). Same missing available-width as #12683. Fix is Streamlit-side: stable ancestor available-width, re-enable maxWidth, measure real pinned widths vs visible viewport, e2e the repro plus stretch/root/hide_index controls. Not prototyped (complexity 3; one-liners already shown to fail).


</details>

### [#15001](https://github.com/streamlit/streamlit/issues/15001): `st.vega_lite_chart` - width="stretch", behaves differently versions x>1.52.2

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** True

1.53.0 PR #13423 stopped forcing container width onto nested vconcat children (hconcat/facet/repeat) and switched those specs to autosize pad to avoid Vega-Lite infinite-extent crashes. Explicit width="stretch" therefore renders nested dashboard specs at natural size and overflows a default dialog; simple vconcat still uses fit-x. Develop is unchanged; the team is waiting on vega/vega-lite#9769 rather than CSS-scaling.

<details>
<summary>Root-cause notes</summary>


Issue OPEN (confirmed P3 regression, upstream). Reporter's table_data['dashboard'] spec was never shared; layout is st.dialog + st.tabs + st.vega_lite_chart(..., width='stretch'). Last good release 1.52.2; broken from 1.53.0. No linked Streamlit fix PR. Brian reproduced nested vconcat/hconcat outside Streamlit: pad overflows, fit-x collapses; plan is wait for Vega. Code path: lib/streamlit/elements/vega_charts.py _has_nested_composition / _prepare_vega_lite_spec, frontend ArrowVegaLiteChart.tsx hasNestedComposition, useVegaElementPreprocessor.ts generateSpec. On 1.52.2 every vconcat stretch child got spec.width=containerWidth and autosize fit-x. PR #13423 skipped nested composition children and used pad (documented overflow vs empty-chart trade-off, cites vega-lite#5219 / Streamlit #13410). #13980 restored width only for layer children (#13974); #14065 only makes faceted/repeated vconcat children render. Nested vconcat+hconcat still defaults to width=content when omitted, but explicit stretch maps to width_config use_stretch with autosize pad. AppTest 2026-08-28: simple vconcat stretch → fit-x; nested stretch → pad; omitted nested width → pad + content default. Dialog (31.25rem) amplifies overflow; StyledDialogPanel overflow:hidden does not fulfill stretch. Related open #9091/#8531 (facet stretch, same Vega limitation). vega-lite 6.4.3; upstream PR 9769 still open (2026-02-25) and only adds 1D directional fit, not a full 2D vconcat-of-hconcat fit-x. Reverting the #13423 skip would re-break #13410. CSS scale/clip rejected by team. Complexity 3; no prototype. Workaround: width='content' or dialog width='large', or flatten to simple vconcat. Repro: work-tmp/p3-bugs/15001/repro_app.py.


</details>

### [#15022](https://github.com/streamlit/streamlit/issues/15022): Intermittent `OSError: [WinError 121]` in logs since upgrading to `v1.57.0`

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** True

v1.57 replaced Tornado (Selector loop) with Uvicorn on Windows ProactorEventLoop; idle WebSocket reads raise OSError WinError 121, which websockets.legacy logs as 'data transfer failed' even though the client reconnects. develop since 1.58 uses websockets-sansio (#15137), which should drop that exact traceback on default uvicorn, but the OS error is still upstream and leftover paths are unverified on Windows.

<details>
<summary>Root-cause notes</summary>


Not a file-watcher/watchdog bug: the traceback is websockets.legacy.protocol.transfer_data on a Proactor socket read. 1.57.0 (#14553) removed Tornado and _fix_tornado_crash(), so Windows uses ProactorEventLoop. WinError 121 (ERROR_SEM_TIMEOUT) is a generic OSError, not ConnectionError/TimeoutError, so transfer_data's except Exception logs ERROR via uvicorn.error. UI impact is none (reconnect). #15137 (1.58.0) sets ws=websockets-sansio for uvicorn>=0.44; that Protocol path logs connection_lost at TRACE, so the reported traceback should be gone on default develop (uvicorn 0.52.4). Remaining: uvicorn<0.44 still uses auto/legacy; StarletteSessionClient._sender logs any send OSError as 'Error sending websocket payload'; no WinError-121 filter in init_uvicorn_logs(). AJ-ing fork has a logging filter but no streamlit/streamlit PR. Do not restore SelectorEventLoop (#7825 Playwright). Preferred upstream fix: websockets.legacy (and/or CPython) treat OSError 121 as a normal disconnect. Streamlit-side mitigation is a narrow log filter plus treating 121 as WebSocketDisconnect on send. Intermittent (1-2x/day), Windows-only; no deterministic repro on macOS.


</details>

### [#15378](https://github.com/streamlit/streamlit/issues/15378): Running Streamlit with Starlette in Corporate Network

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

The original localhost-vs-127.0.0.1 IPv4-only bind is already fixed on develop (#15400). The remaining confirmed regression is the Starlette/uvicorn WebSocket handshake 8 KiB header-line limit (websockets.http11.MAX_LINE_LENGTH), which hangs /_stcore/stream after st.login() or reverse-proxy cookies; PR #15492 that raised it to 64 KiB was closed stale and never merged.

<details>
<summary>Root-cause notes</summary>


Issue #15378 is a 1.57 Starlette-migration cluster around /_stcore/stream never completing, leaving the loading spinner. Cause 1 (fixed): default server.address 0.0.0.0 bound AF_INET only, so Windows localhost->::1 WebSockets reset (WinError 10054). #15400 binds implicit default to dual-stack ::. The reporter said that did not help. Cause 2 (unfixed, primary remaining bug): uvicorn ws=websockets-sansio parses the handshake with websockets.http11.MAX_LINE_LENGTH=8192; Tornado allowed ~64KiB. A Cookie or X-Forwarded-* line over 8KiB hangs with no response (reproduced locally: 100B cookie -> 101; 8256B cookie -> timeout). That matches the reporter’s later finding that st.login() Microsoft cookies broke even a hello-world app until cookies were cleared (localhost vs 127.0.0.1 are different cookie jars), JSCU-CNI confirming closed-stale #15492 fixed their deploy, and sibling OIDC cookie issues #16569/#14290/#14960. HTTP_PROXY is only for outbound OIDC, not inbound WS. Cause 3 (unfixed, env-specific): Caddy/reverse-proxy Host rewrite can fail _is_origin_allowed (no X-Forwarded-Host on develop; that was in stale #15530). Recommended fix: set MAX_LINE_LENGTH to 65536 at uvicorn startup (optionally server.maxWebsocketHeaderSize) and log oversized handshakes instead of hanging. Cookie-payload and proxy-origin work belong in existing follow-up issues.


</details>

### [#15549](https://github.com/streamlit/streamlit/issues/15549): Stucked Hover in streamlit-bokeh charts

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** False
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** True

Confirmed leftover Bokeh HoverTool tooltip after Streamlit reruns. st.bokeh_chart is gone; streamlit-bokeh CCv2 re-embeds by emptying the chart div while BokehJS appends .bk-Tooltip popovers to document.body, so they survive reruns and page changes until a hard refresh. Fix in streamlit-bokeh (destroy Bokeh views + remove body-level tooltips), not streamlit/streamlit.

<details>
<summary>Root-cause notes</summary>


Issue OPEN (P3, status:confirmed, feature:custom-components / feature:st.bokeh_chart). Reporter on Streamlit 1.55.0: hover a streamlit_bokeh chart, trigger a widget rerun while the tooltip is visible, leftover overlay stays (often left-stacked) across Streamlit page navigation until Ctrl+F5. No linked PRs; bot comment only; not a duplicate of #11346 (caliber tick theme, also streamlit-bokeh / upstream). develop has no st.bokeh_chart — only metrics extra + CCv2 manifest example. streamlit-bokeh on Streamlit>=1.51 uses CCv2 (isolate_styles=False) so BokehJS runs in the parent document; popular-components e2e asserts CCv2. Bokeh 3.8–3.10 TooltipView._reposition appends the tooltip to document.body (or body.shadowRoot), sets popover=manual, and showPopover(); streamlit-bokeh v2 updateChart only removeAllChildNodes(chart) then embed_item, and unmount cleanup only deletes a WeakMap — so body-level popovers are never destroyed. CCv2 not calling JS cleanup on data change is intentional (BidiComponent test) and not the right core change. isolate_styles would not contain body-appended popovers. CCv1 iframe would at least confine leftovers to the iframe. Recommended streamlit-bokeh fix: retain embed handles, view.remove()/document destroy before re-embed and on unmount, plus a defensive querySelectorAll('.bk-Tooltip') sweep; e2e hover+rerun and page navigation. Optional later Bokeh bump if PR 14955 (attach tooltip to target, not document) ships. Complexity 3; no prototype in this repo. Repro: work-tmp/p3-bugs/15549/repro_app.py (code inspection only, make debug not run).


</details>

### [#15568](https://github.com/streamlit/streamlit/issues/15568): "OAuthError: invalid_grant: Invalid authorization code" with Opera browser (mobile)

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Opera mobile fails Auth0 token exchange with invalid_grant: Invalid authorization code while Chrome works on the same Community Cloud app. The traceback reaches authorize_access_token, so the PKCE session cookie was present and Auth0 rejected a reused or invalid authorization code. Current develop has no prefetch guard; draft PR 15589 implements the standard 204 short-circuit but is unmerged, and Opera Turbo/proxy fetches might still slip through.

<details>
<summary>Root-cause notes</summary>


Open confirmed regression on Streamlit 1.58.0 / Community Cloud / Auth0. Chrome mobile+desktop succeed; Opera mobile fails in _auth_callback -> Authlib authorize_access_token. That call only happens after provider lookup from the Starlette session (_streamlit_session, SameSite=Lax), so this is not the missing-cookie / PKCE-verifier class (#15115, error 'Invalid code verifier', fixed by #15048+#15282). Auth0's 'Invalid authorization code' means expired, malformed, or already-exchanged code. OAuth codes are single-use; Chromium Opera can speculatively GET the Auth0 redirect target /oauth2callback?code=... with cookies, consume the code, then the real navigation fails. The except path also clears auth cookies, undoing a successful prefetch. develop still has no Sec-Purpose/Purpose/X-Moz handling and no Cache-Control: no-store on auth routes. Draft PR #15589 (unmerged, needs rebase) returns 204 for prefetch and sets no-store. Residual risk: Opera Turbo/data-saver may fetch without prefetch headers; a robust follow-up is ignoring non-navigate Sec-Fetch-Mode and/or making the callback idempotent. #14290 is a separate login/logout regression. No product API change. Not upstream-only: apps are expected to ignore speculative OAuth callbacks. Live Opera+Auth0 was not run; sketch app is work-tmp/p3-bugs/15568/app.py.


</details>

### [#16069](https://github.com/streamlit/streamlit/issues/16069): Reduced number of supported options in selectbox while in Popover

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Confirmed remount-cost regression: st.popover still mounts children only while open, so a large selectbox rebuilds its React Aria collection on every reopen. Dropdown virtualization (#15870) windows DOM rows but does not skip that O(n) remount work, and the keep-mounted attempt (#16169) was closed unmerged.

<details>
<summary>Root-cause notes</summary>


Issue is OPEN, labeled status:confirmed / priority:P3. Reporter (1.59.2, Firefox/Win11) says the 1.59 freeze for ~10k-option selectboxes was fixed at top level in 1.59.2 (#15870 virtualized ListBox) but opening a popover that hosts the same widget is still slow and worsens across close/reopen. Maintainer timings on a local build: ~160ms / 290ms / 700ms / 1.1s for 1k / 3k / 10k / 16k options, paid on every popover open; memory also climbed across cycles. Current develop still uses `{open && <FloatingPortal>…{children}…}` in frontend/lib/src/components/elements/Popover/Popover.tsx (line ~476). Backend already serializes popover children regardless of open state (layouts.py: default on_change='ignore'). Expander keep-mounts collapsed children (inert); dialog unmounts when closed. Selectbox maps options to ComboOption[] and feeds the full list to RAC ComboBox/ListBox items=; Virtualizer only windows rendered rows. RAC Popover portals the listbox (e2e note in st_popover_test.py), so this is not overflow-clip of StyledPopoverBody (maxHeight 70vh; overflow auto). A later Floating UI boundary/virtualizer-measurement hypothesis was withdrawn — it cannot explain linear-in-n open cost. PR #16169 (keep children after first open via display:none + aria-hidden) measured reopen ~650ms → ~2ms but was self-closed unmerged; that approach still leaves first-open slow, keeps hidden widgets/observers alive, and can leave Floating UI autoUpdate running while the portal stays mounted (useFloatingOverlay uses whileElementsMounted: autoUpdate). Fix is feasible in-repo (keep-mounted after first open, or lazy/cheaper RAC collection) but not a 1–2 line change: need to handle a11y, dismissal, hidden media/camera/charts, unit tests that assert not.toBeInTheDocument, and first-open cost. Related: #15863/#15870 (parent), #7104/#7807 (large-list product features), not duplicates.


</details>

### [#16388](https://github.com/streamlit/streamlit/issues/16388): Deleting a widget's session_state key leaves the frontend showing the stale value (backend/frontend divergence for one rerun)

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

Deleting a keyed widget from st.session_state restores the Python default for that run but never sets proto set_value, so the frontend keeps the old value and the next rerun's set_widgets_from_proto undoes the delete. Confirmed on develop via AppTest; not fixed. Open unmerged PR #16453 implements the full reset; complexity 3 because a correct fix needs pending-reset tracking, stale-resend vs newer user edit, fragments, query-param bind, and widgets without set_value.

<details>
<summary>Root-cause notes</summary>


Issue OPEN (confirmed P3). Develop still reproduces: SessionState.__delitem__ clears _new_session_state/_old_state/_new_widget_state and the key-id map but records no frontend reset. Callbacks run before the script, so register_widget treats the widget as first-time, writes deserializer(None) (the default), and returns that to Python. widget_value_changed is only True for is_new_state_value (programmatic sets), bound/persist restores, page-scoped drops, and disabled-value discards — not deletes — so text_input (and other set_value widgets) leave proto.set_value False. useBasicWidgetState then keeps WidgetStateManager's stale value. The next BackMsg's set_widgets_from_proto re-imports that value and undoes the delete. AppTest on 2026-08-28: Populate sets set_value True; Delete returns 'default' with set_value False; simulating a frontend resend of 'hello' restores hello. AppTest's TextInput.value reads session_state, so a real-frontend resend must be modeled with set_value(). Near-duplicate #5442 is the script-body form of the same loop. Open PR #16453 (stale, merge-conflicting, last push 2026-08-10) implements _pending_delete_resets: record deleted value, compare to frontend resend, drop matches and set value_changed, let mismatches (newer user edits) win, prune on stale widgets, clear bind query params, suppress spurious Path-1 on_change. Not in develop. A naive widget_value_changed=True on missing key would fire on first registration and overwrite post-delete user edits, so this is complexity 3 not 1-2. Widgets without a set_value proto field (file_uploader, camera_input, audio_input, data_editor, chart on_select, custom components) still cannot sync the browser without proto work. Workaround: assign the default explicitly instead of del, which already takes the is_new_state_value path. No product-API change: expected behavior is FE/BE agreement at the widget default. The every-run script-body pop/clear behavior change is a release-note concern for the comprehensive fix, not a blocker for this issue. Fix not prototyped.


</details>

### [#16569](https://github.com/streamlit/streamlit/issues/16569): OIDC payload breaks streamlit

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

After Authentik 2026.08, some users' OIDC id+access tokens make _streamlit_user_tokens 4672 bytes signed. Streamlit splits that into 5 cookies because chunking uses compressed signed size then slices uncompressed JSON, and the post-login WebSocket reconnect dies on the spinner. develop still stores both tokens unconditionally; draft PR #14331 would drop access tokens by default but is not merged.

<details>
<summary>Root-cause notes</summary>


Confirmed on current develop. _auth_callback always persists id_token and access_token into _streamlit_user_tokens regardless of expose_tokens. set_cookie_with_chunks splits when the itsdangerous/zlib signed cookie exceeds 4096, then chunks the raw JSON at ~2954 bytes (4/3 base64 assumption plus a 1-byte signing probe). Authentik-style JWTs with shared group claims compress well, so a ~4.6KB signed cookie unpacks into 5+ independently signed cookies. Reporter logs match this exactly; working users never hit the split. Same class as #14290 / #14960 / closed #12518. #15568 is a different Opera invalid_grant bug. Fix: store access tokens only when expose_tokens includes access (spec + draft #14331), and fix chunking to budget total Cookie-header size rather than per-cookie compressed size.


</details>

### [#16608](https://github.com/streamlit/streamlit/issues/16608): A custom component cannot own the `r` or `c` keys: the app-level shortcuts fire regardless

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** True
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

App-level r/c still fire unless focus is in INPUT/TEXTAREA/SELECT/contenteditable, so iframe-free custom components cannot keep those keys. PR #16655 replaced react-hot-keys with bubble-phase GlobalHotkeys, so capture-phase stopPropagation now works, but defaultPrevented is still ignored and there is no component-owned-region exemption. A correct fix needs a policy for who owns single-letter keys across v2 shadow DOM, widgets, and the advertised menu shortcuts.

<details>
<summary>Root-cause notes</summary>


Issue is OPEN (confirmed P3). handleKeyDown in App.tsx binds r (rerunScript) and c (openClearCacheDialog) via GlobalHotkeys keyName="r,c,esc". Both GlobalHotkeys and App.handleKeyDown bail only when isKeyboardEventFromEditableTarget is true — that helper recognizes INPUT/TEXTAREA/SELECT/contenteditable (including composedPath for shadow DOM), not a tabindex=0 host, button, or stBidiComponent wrapper. GlobalHotkeys listens on document keydown in the bubble phase and does not check event.defaultPrevented. v1 custom components are iframes so their keystrokes never reach the parent document; v2 IsolatedComponent is Shadow DOM only, and composed events still hit GlobalHotkeys. The reporter's capture-phase keydown experiment failing was specific to react-hot-keys also invoking the handler on keyup; that path is gone after merged PR #16655 (2026-08-27), so stopPropagation/stopImmediatePropagation on keydown can now swallow r/c (Dialog.tsx handleRKeySuppress already does this). preventDefault alone still does not, which is what typical viz libraries do. Honouring defaultPrevented is a small code change but does not fix the primary repro (focused host with no handler). Auto-exempting all custom-component subtrees, or adding a public data-* opt-out, would change when documented r/c fire and needs the same ownership policy as open #13112. Related: #16607 (iframe title), closed #4048 (disable c). No linked fix PR. Fix not prototyped.


</details>

### [#16611](https://github.com/streamlit/streamlit/issues/16611): `AppTest.switch_page()` cannot navigate to an `st.navigation` page that sets a custom `url_path`

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 3
- **Requires/preferred upstream fix:** False

AppTest.switch_page hashes the file-name slug, but st.Page._script_hash hashes url_path, so a custom url_path never matches a registered page and navigation silently stays on the default page. Confirmed on current develop with a local AppTest repro; no linked PR or develop fix. A correct fix must resolve by script path the way st.switch_page already does, while keeping MPA v1 filename-hash behavior and handling AppTest's per-run PagesManager reset.

<details>
<summary>Root-cause notes</summary>


Issue is OPEN (labels: type:bug, status:confirmed, priority:P3, feature:app-testing, feature:st.navigation). No linked PRs; git history has no 16611 commits. Related: #9446 (closed; AppTest + callable st.navigation pages, PR #14217) is a predecessor, not a duplicate. #10572 (closed) is the same identity/fallback pattern for st.switch_page/st.page_link. #8154 (closed) is AppTest relative page_link paths.

Root cause: AppTest.switch_page (lib/streamlit/testing/v1/app_test.py) does page_icon_and_name(full_path) then self._page_hash = calc_hash(page_name). Page._script_hash (lib/streamlit/navigation/page.py) is calc_hash(self._url_path). Those match only when url_path is the inferred filename slug. Local repro hashes: calc_hash('other')=305257bf... vs calc_hash('custom')=634063bc....

Resolution path: LocalScriptRunner.run passes _page_hash as RerunData.page_script_hash. ScriptRunner.set_script_intent stores it. st.navigation -> PagesManager.set_pages_and_resolve looks up intended_page_script_hash; on miss it returns fallback_page_hash (default page) and send_page_not_found only enqueues a proto. AppTest never raises. AppTest._run also constructs a fresh PagesManager every run, so switch_page cannot query the live registry.

Control: st.Page('other.py') without url_path — switch_page('other.py') correctly shows OTHER PAGE. Workaround from the issue (at._page_hash = calc_hash('custom')) works. MPA v1 pages/ still works because _mpa_v1 builds Pages with inferred url_path == filename slug.

Production st.switch_page already matches os.path.realpath(script) against pages_manager.get_pages()[*].script_path and uses that page_script_hash. AppTest should do the same, but must cache the last run's page registry (or persist PagesManager) because the manager is discarded after _run(). Remaining design work that keeps this at complexity 3: switch_page before the first run (no cache yet), keep filename-hash fallback for MPA v1 / inferred paths, path realpath vs resolve, ambiguous same-file/two-url_path pages (st.switch_page takes the first match), and optionally raise StreamlitPageNotFoundError instead of silent default fallback. Expected behavior is already documented (file path relative to the main script); no product API change. Not an upstream issue.


</details>

### [#16631](https://github.com/streamlit/streamlit/issues/16631): st.download_button: a filename containing a double quote produces a malformed Content-Disposition header

- **Already closed/fixed:** True
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 2
- **Requires/preferred upstream fix:** False

Closed on origin/develop by merged PR #16646 (quoted-string-safety gate plus `quote(..., safe="")` for names with `"`, `\`, or controls). GitHub issue closed 2026-09-04.

<details>
<summary>Root-cause notes</summary>


Root cause is in lib/streamlit/web/server/starlette/starlette_routes.py _media_endpoint (unchanged since Starlette media routes landed in #13370). DOWNLOADABLE files take filename.encode("latin1") success as the signal to emit attachment; filename="{filename}". A double quote is latin-1, so names like 5" x 7" print.jpg produce attachment; filename="5" x 7" print.jpg". email.message.EmailMessage.get_filename() recovers 5. The same branch also corrupts a backslash (a\b.txt parses as ab.txt via quoted-pair) and emits café.pdf as raw latin-1 bytes that fail UTF-8 header decode. Spaces and semicolons are legal qdtext and already round-trip; the issue writeup is wrong that a lone ; introduces extra parameters. Filename reaches this sink from st.download_button(file_name=...) and, since 1.61.0 / #14159, from inferred file-object names. The frontend always sets an empty HTML download attribute (DownloadButton.tsx), so the header is the saved-name source of truth, and SiS omits the attribute entirely. This is not a duplicate of #5434/#5465 (non-latin-1 crash); that PR added the latin-1 vs filename* split that is too narrow. Issue is OPEN; develop is not fixed. #16646 (open, CI green) selects quoted form only for ASCII names without ", \, or controls, and encodes the rest with quote(filename, safe="") so / cannot truncate filename*. Do not adopt the issue's quote(name)==name suggestion: it would re-encode every spaced name (fancy name.bin) for no correctness gain. No source fix prototyped here because that PR is the complete implementation.


</details>

### [#16674](https://github.com/streamlit/streamlit/issues/16674): is_mem_address_str() fails on uppercase hex addresses, breaking st.write() and st.help() object rendering on Windows

- **Already closed/fixed:** True
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 1
- **Requires/preferred upstream fix:** False

is_mem_address_str() in string_util.py used [0-9a-f]+, so Windows/MSVC %p addresses (0x0000027B0C1B1550) were rejected and st.write/st.help took the wrong branch. Closed and fixed on origin/develop by merged PR #16683 ([0-9a-fA-F]+ plus host-independent tests). This workspace branch still has the old regex.

<details>
<summary>Root-cause notes</summary>


Issue CLOSED 2026-08-28 via PR #16683 (54a80ef0e2). Helper is lib/streamlit/string_util.py:_OBJ_MEM_ADDRESS / is_mem_address_str, not type_util. Callers: write.py (str(arg) matching routes to st.help) and help.py _get_human_readable_value (address-like repr is treated as not human-readable so the value is hidden and the docstring is kept). CPython formats the pointer with the platform C runtime %p: glibc lowercase, MSVC uppercase and typically zero-padded. Existing write_test.test_obj_instance and help_test.test_class_members used live host reprs, so they failed only on Windows. For st.help(SomeClass), _is_computed_property walks obj.__class__ (type) and misses user @property members, so it reprs the raw property object; on Windows that leaked as value='<property object at 0x...>' with doc=''. Fix is [0-9a-fA-F]+ rather than re.IGNORECASE so ' AT 0X' still fails. Reporter posted a ready patch; maintainers landed it in #16683 with parameterized string_util tests, a live-host repr pin, and write_test.test_obj_instance_with_uppercase_hex_repr. Related but not duplicates: #16679/#16685 (other Windows unit-test portability), #16677 (exception markdown bullets, same PR), #8850 (st.help RST). No library fix prototyped on this branch because develop already contains it. Repro: work-tmp/p3-bugs/16674/repro_test.py — uppercase cases fail here, pass on origin/develop.


</details>

### [#16675](https://github.com/streamlit/streamlit/issues/16675): st.slider corrupts min_value/max_value when bounds are reversed, silently producing a wrong range

- **Already closed/fixed:** False
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 1
- **Requires/preferred upstream fix:** False

Confirmed backend bug in `_slider()` bound normalization: sequential `min_value = min(...)` then `max_value = max(min_value, max_value)` overwrites min first, so the original min can never become the upper bound. [PR #16716](https://github.com/streamlit/streamlit/pull/16716) swaps with `if min_value > max_value: min_value, max_value = max_value, min_value` (same intent as the neighboring range-handle swap and `test_max_min`), uses `abs()` for the default date/datetime step so reversed multi-day ranges keep a 1-day step, and leaves #5099 expand-to-include-value unchanged. Closed/fixed stays False until that PR lands on `develop`.

<details>
<summary>Root-cause notes</summary>


Issue #16675 is OPEN (labels type:bug, status:confirmed, priority:P3, feature:st.slider). No linked fix PR in streamlit/streamlit; reporter posted a ready patch on rajarshidattapy/streamlit@fix/slider-reversed-bounds-normalization. The two-line swap at lib/streamlit/elements/widgets/slider.py:1081-1083 dates to Austin Chen 2020-08-10 and was still sequential on develop before this local prototype. After min_value = min(a, b), max_value = max(min_value, max_value) is always the original max (max(min(a,b), b) == b). The following expand-to-include-value path (same function, the #5099 behavior) then either invents an upper bound from value (min=10, max=1, value=5 -> 1..5) or collapses both bounds to value and raises StreamlitAPIException quoting numbers the caller never passed (value=1 -> 'The values were 1 and 1'). Case A (value omitted) looks correct only because the default value is the original min_value, which then expands max back. Existing test_max_min uses value equal to the original min and therefore never caught this. JSNumber/JSBounds validation runs after this block and is unrelated. st.date_input / st.datetime_input reject reversed bounds instead; choosing reject here would break test_max_min and the documented-by-test swap, so it is a separate product question, not required to fix this bug. Related open #5099 is the neighboring expand-bounds path, not a duplicate. Fix prototyped locally (uncommitted): simultaneous assignment plus slider_test coverage for omitted / at-min / inside / at-max / float collapse.


</details>

### [#16677](https://github.com/streamlit/streamlit/issues/16677): StreamlitInvalidColorError message renders as one run-on line because bullets lack newlines

- **Already closed/fixed:** True
- **Valid bug and feasible to fix in Streamlit:** True
- **Requires product decisions:** False
- **Complexity of fix:** 1
- **Requires/preferred upstream fix:** False

Confirmed display-only bug: implicit concatenation of StreamlitInvalidColorError string literals omits newlines before Markdown bullets, so ExceptionElement renders literal asterisks. Already fixed on develop by PR #16683 (commit 54a80ef); this workspace branch does not contain that commit.

<details>
<summary>Root-cause notes</summary>


Root cause is in lib/streamlit/errors.py StreamlitInvalidColorError.__init__. Adjacent string literals are implicitly concatenated. The first line ends with \n\n, but the next three literals have no trailing newlines, so Python produces '...formats:* Hex string...`* List or tuple...'. StreamlitAPIException subclasses MarkdownFormattedException; exception.py sets message_is_markdown, and ExceptionElement renders the message via StreamlitMarkdown. A '*' only starts a list when it begins a line, so the UI shows a run-on sentence with literal asterisks. Reproduced with StreamlitInvalidColorError('red') and color_util.to_int_color_tuple('red') (same class used by st.map color validation). A second StreamlitInvalidColorError in built_in_chart_utils.py already uses a correctly formatted triple-quoted string; st.scatter_chart / Altair color errors hit that class, not the buggy shared one. No duplicates. Related: #12868 (wrong validation copy), #12681/#12694 (named/CSS colors; 'red' is invalid for to_int_color_tuple by design). Adjacent StreamlitBadTimeStringError missing-space concat was fixed in the same PR (#16674). Fix is add \n\n after 'formats:' and \n after the first bullet (or a triple-quoted string). No product decision and no upstream dependency. Did not prototype a local source change because develop already merged the fix.


</details>
