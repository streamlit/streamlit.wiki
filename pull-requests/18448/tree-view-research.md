# `st.tree` research: demand and prior art

Background research for the `st.tree` product spec
(`specs/2026-12-18-tree-view/product-spec.md`, issue
[#7947](https://github.com/streamlit/streamlit/issues/7947)). Download counts are pypistats
`last_month`, and stars come from the GitHub API. Both were fetched on 2026-12-18.

## 1. Demand

### Issue #7947 (open, 34 👍, 8 human comments)

| Capability | People asking |
| --- | --- |
| Checkboxes / multi-select | 2 |
| Unique ID or path in the return value (labels repeat under different parents) | 2 |
| Drag and drop | 1 |
| Per-node expand/collapse (instead of all-or-nothing `st.json`) | 1 |
| Disabled nodes (bug report against `sac.tree`) | 1 |

### Related issues

| # | Title | State | 👍 | Gist |
| --- | --- | --- | --- | --- |
| [5889](https://github.com/streamlit/streamlit/issues/5889) | Hierarchical multipage navigation | open | 58 | Submenus in `st.navigation`. Out of scope for `st.tree`. |
| [7624](https://github.com/streamlit/streamlit/issues/7624) | Simple sidebar file tree explorer | open | 9 | VS Code-like explorer to pick files. |
| [8663](https://github.com/streamlit/streamlit/issues/8663) | Nested selectbox component | open | 5 | `st.selectbox(options={"A": [...]})`. |
| [8272](https://github.com/streamlit/streamlit/issues/8272) | Expanded `st.selectbox` | open | 6 | Always-visible listbox. |
| [10814](https://github.com/streamlit/streamlit/issues/10814) | Checkbox group widget | open | 4 | Flat checkbox list. |
| [13147](https://github.com/streamlit/streamlit/issues/13147) | Breadcrumbs widget | open | 10 | Position in a hierarchy. |
| [8825](https://github.com/streamlit/streamlit/issues/8825) | `st.json` expanded to levels | closed | 10 | Partly addressed by `expanded=int`. |

No open or closed `[spec]` PR covers trees, lists, or navigation lists.

### Forum threads (discuss.streamlit.io)

| Thread | Views | What people want and use |
| --- | --- | --- |
| [File browser to select a folder or a file](https://discuss.streamlit.io/t/file-browser-to-select-a-folder-or-a-file/49325) | 30.4k | `os.listdir` + `st.selectbox`, or a wxPython dialog |
| [streamlit-tree-select launch](https://discuss.streamlit.io/t/new-component-streamlit-tree-select-a-simple-and-elegant-checkbox-tree/30195) | 24.8k | Asks for single-select, unique IDs, dark mode, per-leaf counts |
| [Chat history in the sidebar like ChatGPT](https://discuss.streamlit.io/t/how-to-create-a-chat-history-on-the-side-bar-just-like-chatgpt/59492) | 21.9k | A button per chat, or `st.radio` |
| [Streamlit file explorer](https://discuss.streamlit.io/t/streamlit-file-explorer/16031) | 17.1k | Hand-rolled `os.walk` managers |
| [streamlit-antd-components launch](https://discuss.streamlit.io/t/new-component-streamlit-antd-components-more-widgets-to-extend-streamlit/43313) | 13.5k | `open_all`, `checkbox_strict` |
| [Tree Select (st_ant_tree)](https://discuss.streamlit.io/t/new-component-tree-select/36455) | 10.4k | A default doesn't show until a rerun, search clears, styling doesn't look native |
| [Tree grid component](https://discuss.streamlit.io/t/tree-grid-component-in-streamlit/55050) | 7.3k | Collapsible rows |

### Community components

| Package | Stars | Last release | Downloads/month | API notes |
| --- | --- | --- | --- | --- |
| [streamlit-antd-components](https://github.com/nicedouble/StreamlitAntdComponents) (`sac.tree`) | 558 | 2024-01 | 81.7k (whole library) | Returns labels, or flat DFS indices with `return_index=True`. `checkbox`, `checkbox_strict`, `open_all`. Reruns on every click. |
| [streamlit-tree-select](https://github.com/Schluca/streamlit_tree_select) | 122 | 2022-09 | 63.3k | Nodes `{label, value, children, disabled, showCheckbox}`. Returns `{checked, expanded}`. `check_model="all"\|"leaf"`, `no_cascade`. No single-select. |
| [st-ant-tree](https://github.com/flucas96/st_ant_tree) | 35 | 2026-04 | 18.1k | Ant TreeSelect dropdown with camelCase props and JS-string callbacks. |
| [streamlit-file-browser](https://github.com/pragmatic-streamlit/streamlit-file-browser) | 146 | 2024-04 | 8.7k | Returns events (`SELECT_FILE`, `DELETE_FILE`, `RENAME_FILE`, …): effectively per-node actions. |
| [streamlit-arborist](https://github.com/gabriel-msilva/streamlit-arborist) | 10 | 2026-10 | 2.1k | Virtualized. Nodes `{id, name, children}`. `tree_checkbox` returns fully checked IDs and excludes partly checked parents. |
| [streamlit-listview](https://github.com/LelandGrunt/streamlit-listview) | 1 | 2026-11 | 0.9k | Flat grouped list with `selection_mode="single"\|"multi"` and search. |
| [streamlit-option-menu](https://github.com/victoryhb/streamlit-option-menu) | 703 | – | 289k | Flat single-select menu with icons (comparison point). |

Recurring requests on the component trackers: lazy-loading children, returning or keeping
expanded state, drag and drop, separate callbacks per event, `max_selections`, preselected
nodes, dark mode, and AppTest support.

### What real apps use trees for

- Picking repository files for LLM review or coding assistants.
- Browsing catalogs and schemas (database → schema → table → column).
- Taxonomy filters: literature reviews, brain regions, transaction categories, ICD-10.
- Content hierarchies (Confluence export, course modules) and org structures.
- Navigation and chat history.

## 2. Prior art

### Python frameworks

- **NiceGUI `ui.tree`** (Quasar QTree): `on_select` (one key), `on_tick` (list), and
  `on_expand` are separate states. `tick_strategy`: `'leaf'` cascades and returns leaves,
  `'strict'` is independent. Per-node `selectable`, `tickable`, `disabled`, `lazy`.
  [docs](https://nicegui.io/documentation/tree)
- **Taipy `tree`:** selector without checkboxes. `multiple`, `select_leafs_only`,
  `expanded: bool | list`, `value_by_id`.
  [docs](https://docs.taipy.io/en/latest/refmans/gui/viselements/generic/tree/)
- **Dash Mantine `Tree`:** `{value, label, children}` with path values recommended.
  `checked` holds leaves only. Upstream Mantine cascades by default (`checkStrictly`).
  [docs](https://www.dash-mantine-components.com/components/tree)
- **feffery-antd-components `AntdTree`:** separate `selectedKeys` and `checkedKeys`,
  `checkStrictly`, async loading, drag and drop, context menu events
  `{nodeKey, menuKey}`.
- **Panel `pn.ui.Tree`** (MUI): items carry `actions`, `selectable`, `disabled`.
  `checkboxes` imply multi-select, with `propagate_to_child` / `propagate_to_parent`, and
  `on_action(name, cb)`. [docs](https://panel.holoviz.org/en/docs/latest/reference/widgets/Tree.html)
- **Gradio `gr.FileExplorer`:** filesystem only. Returns paths.
- **shinyWidgets `treeInput`** (R): `create_tree(data, levels)` builds a tree from data
  frame columns.
- **Textual `Tree`:** imperative node building, one cursor, no multi-select.

### Design systems

- **React Aria `Tree`:** `selectionMode` none, single, or multiple, with checkboxes as
  `slot="selection"`. `expandedKeys`, `disabledKeys`, `onAction`, drag and drop via
  `useDragAndDrop`, and `Virtualizer`. Follows the ARIA treegrid pattern. **No cascading
  selection** ([#6589](https://github.com/adobe/react-spectrum/issues/6589) open, low
  priority), so Streamlit must compute cascade and partly checked states itself.
  `GridList` is the flat equivalent. [docs](https://react-aria.adobe.com/Tree)
- **MUI X `RichTreeView`:** checkboxes are a view of selection. `selectionPropagation`
  `{descendants, parents}` is opt-in. Lazy loading and reordering are Pro features.
- **Ant Design `Tree` / `TreeSelect`:** selection and checking are separate. Checks
  cascade by default and stop at disabled nodes. `TreeSelect` `showCheckedStrategy`
  defaults to `SHOW_CHILD` (leaves), with `SHOW_PARENT` / `SHOW_ALL` as options.
- **Fluent UI v9 `Tree`:** `selectionMode: 'single'` renders radios and
  `'multiselect'` renders checkboxes. Has an `actions` slot that shows while the item is
  active.
- **Primer `TreeView`:** for file-browser-style navigation only. One action per node, and
  no checkboxes yet. [guidelines](https://primer.style/product/components/tree-view/guidelines/)
- **Carbon `TreeView`:** file-system and on-page navigation. No checkboxes.
- **Base Web `TreeView`:** expansion only, no selection API.
- **WAI-ARIA APG Tree View:** use `aria-selected` or `aria-checked`, not both. Multi-select
  sets `aria-multiselectable`. Typeahead is recommended. `aria-level` / `aria-setsize` /
  `aria-posinset` are needed when not every node is in the DOM.
  [pattern](https://www.w3.org/WAI/ARIA/apg/patterns/treeview/)

### Where prior art converges and diverges

| Question | Converges on | Diverges |
| --- | --- | --- |
| One component for flat lists and trees? | Python frameworks use one tree | Design systems split list vs. tree by purpose |
| Selection vs. checking | One selection state, with checkboxes as its view (APG, RAC, MUI, Fluent) | Separate states in Ant, Quasar, Dash |
| Cascading | Common (Ant, Quasar, Mantine on by default) | Opt-in in MUI and Panel, absent in RAC |
| Returned value with cascade | – | Leaves (Quasar, DMC, `SHOW_CHILD`), all checked (Ant Tree, arborist, tree-select default), topmost (`SHOW_PARENT`) |
| Expansion | Exposed as controlled and default keys | Default collapsed (Ant, DMC, Quasar) vs. expanded (Taipy) |
| Per-item actions | Secondary actions exist (Panel, Fluent, FAC context menu) | Primer forbids them |
| Data format | Nested dicts with `id` / `label` / `children`, IDs unique across the tree | Flat parent-ID lists, paths, data frames |
| Large data | Virtualization, lazy loading per node | Only FAC exposes lazy loading among Python frameworks |
