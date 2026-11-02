# Implementation plan: `help` on `st.Page`

Spec: `specs/2026-10-08-page-help/product-spec.md` (spec PR #17332, branch
`lukasmasuch/meta-tags-description`, head 9407b8b064). The old path
`specs/2026-10-08-page-description/` no longer exists. Implementation goes on a
stacked branch `lukasmasuch/page-help` based on the spec branch.

Related: `specs/2026-08-28-agent-app-interface/product-spec.md` follow-up #2
(L1302-1312) names "one sentence per page as `help` on `st.Page`".

## 1. Requirements (from the spec)

- **API.** New keyword-only `help: str | None = None` on `st.Page`, after
  `visibility`. Markdown, like other `help` params. Dedented (`to_help_str`).
  `None`, `""`, and a value that is empty after dedenting **and stripping** set
  nothing. `Page.help` returns `""` when unset. Nothing is inferred (unlike
  `icon`).
- **Nav tooltip.** The built-in nav item (sidebar, top nav, top-nav dropdown /
  overflow menu) shows `Page.help` as a tooltip, also on the open page and for
  pages that have not run. Help therefore travels in the `Navigation` message
  (new `AppPage` field). External-URL `st.Page` can set help (tooltip on its nav
  item). Hidden pages have no nav item, so no tooltip, but the snapshot and
  inheriting `st.page_link` still use their help. `pages/` apps get nothing.
- **Tooltip behavior.** Hover on the item itself, no question-mark icon. Hover
  delay 1000ms (page_link/button help keep 500ms). Shared tooltip warm-up opens
  the next item immediately once one has opened. Keyboard focus opens it
  immediately. Touch shows no popup.
- **Accessibility.** The nav link always exposes the sentence as its accessible
  description, at every breakpoint and while the popup is closed: `help` is
  rendered with the help Markdown renderer into a **hidden** element that the
  link's `aria-describedby` references (links in it add no tab stops). That
  render is reused until `help` changes. The popup is hidden from assistive
  tech, so focus announces the sentence once. No backend Markdown stripping.
- **`st.page_link`.** Keeps today's `BaseButtonTooltip` behavior; only the text
  changes. Omitted `help` inherits the target page's `Page.help` when the
  argument is a `Page` **or a path to a registered page** (wider than icon
  inheritance). For a path shared by several `st.Page` objects, inherit from the
  same first-registered page the label already comes from. External URL strings
  inherit nothing. `help=""` shows no tooltip even when the page has help.
- **Agent snapshot.** Optional `help` (dedented Markdown) on each `pages` entry
  and on `page`; omitted when unset. Add it to the published `Page` schema.
- **Host.** `SET_APP_PAGES` forwards the page list unchanged, so hosts receive
  `help` automatically. Accepted by the spec; no stripping, no host UI.
- **Not:** document text, meta description, `menu_items["About"]`, tab title,
  nav label. No length limit.
- **Docs.** `st.Page` docstring, `st.page_link` inheritance note, and the
  `st.Page` examples in the bundled skill
  `lib/streamlit/.agents/skills/developing-with-streamlit/references/multipage-apps.md`.

## 2. Existing patterns (file:line)

### Backend

- `lib/streamlit/navigation/page.py`
  - Class docstring with `Parameters` (L108-220) and `Attributes` (L222-266),
    example L268-287.
  - `@gather_metrics("Page", _positional_arg_offset=1)` on `__init__` (L290-300).
    String args record length only, so help content is not sent.
  - `_default` and `_visibility` are set **before** the `if not ctx: return`
    early return (L301-313); `title`/`icon` after it. External-URL branch
    L316-353 returns early; internal branch L355-416.
  - Properties `title`, `icon`, `url_path`, `visibility`, `is_external`,
    `external_url` at L418-482, each with a short user-facing docstring.
  - `_create_page` (L534-542) builds internal pages for the `pages/` directory
    (calls `__init__.__wrapped__` with no `help`), so `pages/` apps never get help.
- `lib/streamlit/string_util.py:56-58` `to_help_str` = `textwrap.dedent(to_str(help))`,
  no strip.
- `lib/streamlit/source_util.py:31-36` `PageInfo` TypedDict (`script_path`,
  `page_script_hash`, `icon?`, `page_name?`, `url_pathname?`).
- `lib/streamlit/commands/navigation.py`
  - Registry entries built at L475-481 (`page_name`, `icon`, `script_path`,
    `url_pathname`); passed to `pages_manager.set_pages_and_resolve` L541-544.
  - `AppPage` protos built at L528-538 (`page_name`, `icon` with `emoji:`
    prefix, `is_default`, `section_header`, `url_pathname`, `is_hidden`,
    `external_url` via `_set_external_url` L149-153).
- `lib/streamlit/runtime/pages_manager.py:115-136` `get_pages()` returns a
  shallow copy of the registry (default single-page payload has no
  `url_pathname`/`help`).
- `lib/streamlit/elements/widgets/button.py`
  - `page_link` docstring `help` param L1276-1282; `icon` param already
    documents inheritance and `icon=""` L1251-1255.
  - `_page_link` L1661-1782: explicit `help` → `to_help_str` L1699-1700;
    `Page` branch copies `label`/`icon` L1702-1708 before the external early
    return L1710-1718; path branch loops the registry and takes the **first**
    `script_path` match, `break` L1757-1767; external URL strings return early
    L1728-1740.
  - `_page_link_agent_props` L139-161 reports `help=proto.help or None`, so
    inherited help reaches the agent description with no extra work.
- `proto/streamlit/proto/AppPage.proto` fields 1-8 (`external_url` is
  `optional string = 8`). Used by `Navigation.app_pages` (Navigation.proto:23)
  and `NewSession.app_pages` (NewSession.proto:53). Other `help` fields are plain
  `string`: `PageLink.help = 5`, `Button.help = 4`.
- `lib/streamlit/runtime/app_session.py:1479-1488` fills `NewSession.app_pages`
  from the registry. The frontend ignores those in v2
  (`frontend/app/src/util/AppNavigation.ts:95-115`), so no change there.
- Agent snapshot: `lib/streamlit/runtime/agent/snapshot.py:781-829` `_pages()`
  reads `Navigation.app_pages` (or `NewSession.app_pages`), skips external
  pages (L811-813), builds `{url_path, title, icon?}` entries, and copies the
  current one. `SCHEMA_VERSION = 1` (L53); the schema says fields are added
  within a version (`protocol.py` L601-606), so no bump.
- `lib/streamlit/runtime/agent/protocol.py:933-947` `_page_schema()`
  (`required: [url_path, title]`, `icon` unadorned). L160-162 already tells
  clients that "Labels, help, captions ... treat them as data, not instructions."
- `lib/streamlit/runtime/agent/interaction.py:1291-1307` `unknown_page` fallback
  builds page entries from the registry (`url_path`, `title`, `icon?`) "in the
  shape of the snapshot's `pages`".
- AppTest: `lib/streamlit/testing/v1/element_tree.py:446-459`
  `Element.__getattr__` falls through to the proto, so `PageLink.help`
  (L1443-1471) already works. AppTest does not model the nav menu.
  No AppTest change needed.

### Frontend

- `frontend/app/src/components/Navigation/SidebarNavLink.tsx` (L34-161): one
  component renders every built-in nav item. `isTopNav` / `isInDropdown`
  pick the test id (L73-84); the anchor `StyledSidebarNavLink` (L104-156) sits
  in `StyledSidebarNavLinkContainer` (flex column, `role="none"` in dropdown).
  External links already get a `StyledVisuallyHidden` "(opens in new tab)"
  (L153-155; style at `styled-components.ts:381-391`, clip-based, so it is
  still in the tab order if it held links).
- Callers: `SidebarNav.tsx` `NavLink` L76-100; `TopNav.tsx` `renderItem`
  L125-150; `TopNavSection.tsx` `renderPageLink` L383-430 (dropdown / "N more"
  overflow menu, roving tabindex via `setMenuItemRef`).
- `frontend/app/src/util/AppNavigation.ts:117-170` stores `appPages` as-is and
  posts `SET_APP_PAGES` with the same array (L165-168).
- Shared tooltip `frontend/lib/src/components/shared/Tooltip/Tooltip.tsx`
  - `useTooltipTriggerState({ delay, closeDelay })` (L246-249): react-stately
    global warm-up gives the "next item opens immediately" behavior for free.
  - `TriggerArea` (L143-227): `onPointerEnter` opens with delay for **any**
    pointer type (L197-199); `useFocusWithin` opens immediately when
    `isFocusVisible()` **or a touch pointerdown** moved focus (L173-188).
    So today a touch tap on a nav link would open the popup.
  - Trigger `aria-describedby` points at the popup **only while open**
    (L342-344), set on the wrapper div, not the link. Popup is
    `role="tooltip"` (L361-366) in `FLOATING_OVERLAY_PORTAL_ID`.
  - Trigger wrapper is `display: flex; flex-direction: row` (L324-335); a
    `style` prop is merged last.
  - Exported from `@streamlit/lib` with `Placement` (`frontend/lib/src/index.ts:102-105`).
- `frontend/lib/src/components/shared/BaseButton/BaseButtonTooltip.tsx:31`
  `HELP_TOOLTIP_HOVER_DELAY_MS = 500`; mobile handled by rendering children
  twice behind breakpoint CSS (L53-67, `StyledTooltipNormal/Mobile`). Not
  usable for the nav (duplicate anchors would break roving focus).
- `frontend/lib/src/components/shared/TooltipIcon/TooltipIcon.tsx:141-157`:
  help Markdown is `<StreamlitMarkdown source={content} allowHTML={false} />`
  inside `Tooltip`. `StreamlitMarkdown` is `memo`-wrapped (L1586).
- `frontend/lib/src/components/elements/PageLink/PageLink.tsx:107-148` uses
  `BaseButtonTooltip help={element.help}`: no change needed.
- Pattern for accessible descriptions in tests:
  `frontend/lib/src/components/shared/Radio/Radio.test.tsx:137-139`
  (`toHaveAccessibleDescription`).

## 3. Files to change

| Area | File | Change |
| --- | --- | --- |
| Proto | `proto/streamlit/proto/AppPage.proto` | `string help = 9;` |
| Backend | `lib/streamlit/navigation/page.py` | `help` param, normalization, `help` property, docstrings |
| Backend | `lib/streamlit/source_util.py` | `PageInfo.help: NotRequired[str]` |
| Backend | `lib/streamlit/commands/navigation.py` | registry `"help"`, `AppPage.help` |
| Backend | `lib/streamlit/elements/widgets/button.py` | `_page_link` inheritance; `page_link` docstring |
| Backend | `lib/streamlit/runtime/agent/snapshot.py` | `help` on page entries |
| Backend | `lib/streamlit/runtime/agent/protocol.py` | `help` in `_page_schema` |
| Backend | `lib/streamlit/runtime/agent/interaction.py` | `help` in `unknown_page` fallback entries (parity) |
| Frontend | `frontend/lib/src/components/shared/Tooltip/Tooltip.tsx` | two opt-in props (AT-hidden popup, no touch) |
| Frontend | `frontend/app/src/components/Navigation/SidebarNavLink.tsx` | `help` prop, tooltip, hidden description, delay constant |
| Frontend | `SidebarNav.tsx`, `TopNav.tsx`, `TopNavSection.tsx` | pass `help={page.help}` |
| Tests (py) | `lib/tests/streamlit/navigation/page_test.py` | signature + help cases |
| Tests (py) | `lib/tests/streamlit/commands/navigation_test.py` | proto + registry |
| Tests (py) | `lib/tests/streamlit/elements/page_link_test.py` (and/or `button_test.py` mock-ctx tests) | inheritance |
| Tests (py) | `lib/tests/streamlit/runtime/agent/snapshot_test.py`, `protocol_test.py`, `interaction_test.py` | snapshot / schema / fallback |
| Tests (py) | `lib/tests/streamlit/runtime/metrics_util_test.py` (optional) | `help` recorded as length |
| Typing | `lib/tests/streamlit/typing/navigation_types.py` | `help` arg and `Page.help: str` |
| Tests (fe) | `Tooltip.test.tsx`, `SidebarNavLink.test.tsx`, `SidebarNav.test.tsx`, `TopNav.test.tsx`, `TopNavSection.test.tsx`; optional `AppNavigation.test.ts` | |
| E2E | new `e2e_playwright/st_navigation_help.py` + `_test.py`; extend `agent_api_interact.py` / `_test.py` | |
| Docs | `lib/streamlit/.agents/skills/developing-with-streamlit/references/multipage-apps.md` | `help=` in the main example + one sentence |

Not changed: `PageLink.proto`, `PageLink.tsx`, `BaseButtonTooltip.tsx`,
`app_session.py` (`NewSession.app_pages`), `AppNavigation.ts`, AppTest,
`lib/tests/streamlit/typing/button_types.py` (page_link signature unchanged,
`help` already covered at L342-343).

## 4. Implementation steps

### Step 1: Proto

`proto/streamlit/proto/AppPage.proto`, after `external_url`:

```proto
  // Markdown from `st.Page(help=...)` that says what the page is. The nav shows
  // it as the item's tooltip and accessible description. Empty when unset.
  string help = 9;
```

Run `make protobuf`. Local toolchain caveat (memory note): Homebrew protoc 35.1
produces Python gencode the locked runtime rejects. If `uv run python -c
"import streamlit"` fails afterwards, regenerate Python protos with
`uv run --no-project --with grpcio-tools==1.78.0 python -m grpc_tools.protoc
--proto_path=proto --python_out=lib
--plugin=protoc-gen-mypy=<worktree>/.venv/bin/protoc-gen-mypy --mypy_out=lib
proto/streamlit/proto/*.proto`, and use node 24 from mise for the frontend
generation. Fresh worktrees also need `frontend-init` plus `yarn build` in
`frontend/utils` and `frontend/component-v2-lib` before `frontend-types/lint`.

### Step 2: `st.Page`

`lib/streamlit/navigation/page.py`

1. Import `to_help_str` alongside `validate_icon_or_emoji` (L34).
2. Signature: add `help: str | None = None` after `visibility` (L299).
3. Normalize right after the visibility check, **before** the `ctx` early
   return (L309-313), so `Page.help` works in bare Python too and both the
   external and internal branches share it:

   ```python
   def _normalize_page_help(help: str | None) -> str:
       """Dedent ``help``; blank text, including whitespace only, means none."""
       if help is None:
           return ""
       dedented = to_help_str(help)
       return dedented if dedented.strip() else ""
   ```

   `self._help: str = _normalize_page_help(help)`. Store the dedented value
   unstripped, identical to what every other `help` sends (see decision 3).
4. Property (alphabetical placement next to `icon` is fine; existing order is
   title, icon, url_path, visibility):

   ```python
   @property
   def help(self) -> str:
       """The page's help text, as Markdown.

       If no help was declared in ``st.Page``, this property returns ``""``.
       """
       return self._help
   ```
5. Docstring:
   - `Parameters`, after `visibility`:

     ```
     help : str or None
         A short description of the page, such as one or two sentences. If
         this is ``None`` (default), the page has no description. The
         description is the tooltip on the page's item in the navigation
         menu and the default tooltip of ``st.page_link`` for this page. It
         is also the page's description in the snapshot of Streamlit's agent
         API. It is not shown on the page and does not set the page's meta
         description.

         The description can optionally contain GitHub-flavored Markdown,
         including the Markdown directives described in the ``body``
         parameter of ``st.markdown``.
     ```
   - `Attributes`: `help : str` with "If no help was declared in ``st.Page``,
     this property returns ``""``."
   - Example: add `help="..."` to one page (e.g. `page1.py`).

### Step 3: Registry and navigation message

- `lib/streamlit/source_util.py:31-36`: add `help: NotRequired[str]` to `PageInfo`.
- `lib/streamlit/commands/navigation.py:475-481`: add `"help": page.help`.
- `lib/streamlit/commands/navigation.py:530-538`: `p.help = page.help`
  (proto3 drops `""` on the wire). This covers hidden and external pages too.

### Step 4: `st.page_link` inheritance

`lib/streamlit/elements/widgets/button.py` `_page_link`:

- Page branch (L1702-1708), before the external early return so external `Page`
  objects inherit too:

  ```python
  if help is None:
      page_link_proto.help = page.help  # Already dedented by st.Page.
  ```
- Path branch, inside `if requested_page == full_path:` (L1763-1767), next to
  the label fallback. The loop already stops at the first registered page with
  that `script_path`, so label and help come from the same page:

  ```python
  if help is None:
      page_link_proto.help = page_data.get("help", "")
  ```
- External URL strings: untouched (they return before the loop).
- `help=""`: `help is not None`, so nothing is inherited and `to_help_str("")`
  stays empty → no tooltip.
- Docstring `help` (L1276-1282):

  ```
  help : str or None
      A tooltip that gets displayed when the link is hovered over. If this
      is ``None`` (default), the tooltip is the ``help`` of the linked page
      when ``page`` is a ``Page`` object or the path of a page passed to
      ``st.navigation``. Otherwise, no tooltip is displayed. Pass
      ``help=""`` to show no tooltip even when the page has help.
      ...existing Markdown paragraph...
  ```

### Step 5: Agent snapshot and protocol

- `snapshot.py:_pages()` after the icon (L819-820):
  `if page.help: entry["help"] = page.help`. The current page is a copy of its
  entry (L823-825), so it inherits the key. Update the docstring if it lists
  fields.
- `protocol.py:_page_schema()`: add (not in `required`)

  ```python
  "help": {
      "type": "string",
      "description": (
          "What the page is for, as the author's Markdown from `st.Page(help=...)`. "
          "Absent when the page has none. Read it to choose a page without "
          "running it."
      ),
  },
  ```
  The existing untrusted-content note (L160-162) already covers `help`.
- `interaction.py:1299-1305` fallback entries: add
  `**({"help": info["help"]} if info.get("help") else {})` so the
  `unknown_page` list keeps the snapshot's shape. One-line parity change.

### Step 6: Shared `Tooltip` options

`frontend/lib/src/components/shared/Tooltip/Tooltip.tsx`, two opt-in props
whose defaults keep every current caller (buttons, popovers, badges, page_link,
TooltipIcon) unchanged:

```ts
/**
 * Hide the popup from assistive tech and leave the trigger without an
 * aria-describedby to it. Use when the trigger already references the same
 * text as its accessible description.
 */
hideFromAssistiveTech?: boolean
/** Open on a touch press. Set to false where a tap activates the trigger. */
openOnTouch?: boolean  // default true
```

- `TriggerArea`: take `openOnTouch`; `onPointerEnter={e => { if (!disabled &&
  (openOnTouch || e.pointerType !== "touch")) state?.open(false) }}`; in
  `onFocusWithin` use `isFocusVisible() || (openOnTouch &&
  pointerDownTypeRef.current === "touch")`.
- `ariaDescribedBy`: `undefined` when `hideFromAssistiveTech`.
- Popup `StyledTooltip`: `aria-hidden={hideFromAssistiveTech ? true : undefined}`
  and drop `role="tooltip"` in that mode.

### Step 7: Nav item

`frontend/app/src/components/Navigation/SidebarNavLink.tsx`:

```tsx
/**
 * Hover delay for page help on nav items. The pointer crosses the nav on the
 * way to most clicks, so this waits longer than the 500ms help delay of
 * buttons and page links.
 */
export const NAV_HELP_TOOLTIP_HOVER_DELAY_MS = 1000

/** Keeps the tooltip trigger a column, like the link container, so the link fills the row. */
const NAV_HELP_TRIGGER_STYLE: CSSProperties = { flexDirection: "column" }
```

- New prop `help?: string | null`.
- `const helpDescriptionId = useId()`.
- `const helpMarkdown = useMemo(() => isNullOrEmptyString(help) ? null :
  <StreamlitMarkdown source={help} allowHTML={false} />, [help])`: one element,
  reused for the popup content and the hidden description, so nav updates with
  unchanged help skip the Markdown render (StreamlitMarkdown is also memoized).
- Anchor: `aria-describedby={helpMarkdown ? helpDescriptionId : undefined}`.
- When `helpMarkdown`:

  ```tsx
  <StyledSidebarNavLinkContainer ...>
    <Tooltip
      content={helpMarkdown}
      placement={isTopNav && !isInDropdown ? Placement.BOTTOM : Placement.RIGHT}
      onMouseEnterDelay={NAV_HELP_TOOLTIP_HOVER_DELAY_MS}
      style={NAV_HELP_TRIGGER_STYLE}
      hideFromAssistiveTech
      openOnTouch={false}
    >
      {link}
    </Tooltip>
    <div hidden id={helpDescriptionId}>{helpMarkdown}</div>
  </StyledSidebarNavLinkContainer>
  ```
  Without help, render exactly today's DOM (no wrapper, no hidden div), so
  existing nav snapshots and DOM-count assertions don't move.
- Callers pass `help={page.help}` / `help={item.help}`:
  `SidebarNav.tsx` `NavLink` (L87-97), `TopNav.tsx` (L128-149),
  `TopNavSection.tsx` (L411-427).

## 5. Key decisions and trade-offs

1. **Proto field.** `string help = 9` (plain, not `optional`): empty means unset,
   same as `PageLink.help` / `Button.help`; the snapshot tests truthiness. Adding
   a field is compatible with the "external services" warning in `AppPage.proto`.
   `SET_APP_PAGES` forwards it with no code (spec-accepted).
2. **Registry.** Store `help` in `PageInfo` (written for every page by
   `st.navigation`), read with `.get("help", "")` because the default
   single-page payload (`pages_manager.py:129-136`) and tests' hand-built
   registries lack it.
3. **Normalization.** Dedent with `to_help_str`, blank check with `.strip()`, and
   keep the dedented text unstripped. This keeps nav, page_link and snapshot
   identical to what every other `help` sends. A triple-quoted value keeps its
   surrounding newlines in the snapshot, as widget `help` already does.
4. **Where help is set in `Page.__init__`.** Before the `ctx` early return, like
   `_visibility`, so it is shared by both branches and `Page.help` never raises.
5. **page_link inheritance** is a two-line change in `_page_link`; inherited help
   also shows up in `_page_link_agent_props` (reads the proto).
6. **One frontend owner.** All three nav placements already render
   `SidebarNavLink`, so the tooltip, description and delay live there.
7. **Tooltip extension over a fork.** Two opt-in props keep the shared warm-up,
   Escape handling, scroll-hide, and portal. Pointer-type gating instead of the
   breakpoint-CSS trick in `BaseButtonTooltip`, which would duplicate the anchor.
8. **Accessible description element.** A `hidden` (display: none) sibling of the
   anchor, referenced by `aria-describedby`: links inside are not tabbable and
   it is present at every breakpoint and while the popup is closed. Not the
   existing clip-based `StyledVisuallyHidden`, which would keep help links in the
   tab order and expose the text twice in browse mode.
9. **Delay constant.** `NAV_HELP_TOOLTIP_HOVER_DELAY_MS = 1000` exported from
   `SidebarNavLink.tsx` (tests import it). `HELP_TOOLTIP_HOVER_DELAY_MS` stays 500.
10. **Placement.** Sidebar and dropdown items: `RIGHT` (does not cover
    neighboring items while scanning the list). Top bar: `BOTTOM`. Floating UI
    flip/shift handles edges.
11. **Layout.** Pass a module-level `{ flexDirection: "column" }` style so the
    tooltip wrapper behaves like `StyledSidebarNavLinkContainer` (flex column)
    and the anchor keeps the full row width (active/hover background, label
    truncation). Module-level constant keeps the memoized `Tooltip` stable.
12. **AppTest / NewSession.** No change (see section 2).

## 6. Test strategy

### Python unit tests

`lib/tests/streamlit/navigation/page_test.py`

- Update `test_page_constructor_signature` (L54-73): add `"help"` last,
  keyword-only, default `None`.
- `@parameterized.expand([None, "", "   ", "\n    \n"])` → `page.help == ""`.
- Dedent: `st.Page("foo.py", help="\n    Line one.\n    Line two.\n")` →
  `"\nLine one.\nLine two.\n"` (first-line indentation removed).
- Markdown kept verbatim (`"**Bold**"`), not stripped.
- External URL page with help keeps it; callable page with help keeps it.
- Negative: `help` does not change `title`, `icon`, or `url_path`.

`lib/tests/streamlit/commands/navigation_test.py`

- `AppPage.help` set for pages with help, `""` for pages without, including a
  hidden page and an external page (extend near
  `test_external_page_proto_fields` L707-721).
- Registry: `ctx.pages_manager.get_pages()[page._script_hash]["help"]`.

`lib/tests/streamlit/elements/page_link_test.py` (patch `Path.is_file` as the
file does) and the mock-ctx style of `button_test.py:659-708` for registry paths:

- `st.page_link(page)` inherits `page.help`; explicit `help="Local"` wins;
  `help=""` → `c.help == ""` even when the page has help.
- External `st.Page` with help → `c.external` and inherited help.
- External URL string → `c.help == ""` (existing `test_help` covers explicit).
- Path to a registered page with `"help"` in its `PageInfo` → inherited.
- Two registry entries with the same `script_path`, different `page_name`/`help`
  → label **and** help come from the first.
- Registry entry without a `help` key → `c.help == ""` (no `KeyError`).

`lib/tests/streamlit/runtime/agent/snapshot_test.py`

- Extend `test_pages_come_from_navigation_or_the_single_script` (L587-630) or add
  a sibling: a navigation page with `help` gets `"help"`, one without has no key,
  and the current page's entry carries it.

`lib/tests/streamlit/runtime/agent/protocol_test.py`

- `Page` schema has a `help` string property and `required` stays
  `["url_path", "title"]`.

`lib/tests/streamlit/runtime/agent/interaction_test.py`

- Extend `_page()` helper (L640-651) with `help`; the `unknown_page` fallback
  test (L696-708) lists `help` for that page only.

Optional: `metrics_util_test.py:300-328` add `help="Text"` and assert
`k: "help" t: "str" m: "len:4"` (confirms length, not content, is recorded).

AppTest (optional, cheap): one test that `at.page_link[0].help` returns the
inherited help through `Element.__getattr__`.

### Typing tests

`lib/tests/streamlit/typing/navigation_types.py`: `Page("page.py", help="Text")`,
`Page("page.py", help=None)`, `Page("https://example.com", title="Ext", help="x")`
→ `Page`; `assert_type(page.help, str)`.

### Frontend unit tests (Vitest, fake timers like `Tooltip.test.tsx:66-92`)

`Tooltip.test.tsx`

- `hideFromAssistiveTech`: open by hover → popup `aria-hidden="true"`, no
  `role="tooltip"`, trigger has no `aria-describedby`. Default still sets them.
- `openOnTouch={false}`: `user.pointer({ keys: "[TouchA]", target })` → no
  popup; mouse hover still opens. Default touch behavior unchanged.

`SidebarNavLink.test.tsx`

- With help: link `toHaveAccessibleDescription("Net revenue by region.")`
  while the popup is closed; `help="**Bold** text"` → description `"Bold text"`
  (rendered, not raw `**`).
- Hover: absent at `NAV_HELP_TOOLTIP_HOVER_DELAY_MS - 1`, present at the delay.
- Keyboard: `user.tab()` → popup immediately; `aria-describedby` has a single
  id (the hidden element), popup `aria-hidden`.
- Touch tap → no popup.
- Help with a Markdown link: tabbing from the nav link skips it.
- No help / `""` → no `stTooltipHoverTarget`, no `aria-describedby`.

`SidebarNav.test.tsx`, `TopNav.test.tsx`, `TopNavSection.test.tsx`

- Page help from `AppPage` reaches the link: sidebar link, top-bar link, and
  dropdown `menuitem` have the accessible description; a page without help has
  none. One keyboard case in `TopNavSection`: ArrowDown into the menu opens the
  focused item's tooltip.

Optional `AppNavigation.test.ts` (~L518-523): give one fixture page `help` so
the `SET_APP_PAGES` assertion documents that help is forwarded unchanged.

### E2E

New `e2e_playwright/st_navigation_help.py` / `st_navigation_help_test.py`. A
separate app keeps the new tooltip DOM out of snapshot-bearing nav apps. App
sketch:

```python
position = st.radio("Position", ["sidebar", "top"])
home = st.Page(home_fn, title="Home")                       # no help
revenue = st.Page(revenue_fn, title="Revenue",
                  help="Net revenue by **region**.")
docs = st.Page("https://docs.streamlit.io", title="Docs",
               help="Opens the Streamlit docs.")
costs = st.Page(costs_fn, title="Costs", help="Operating costs by team.")
# home_fn body: st.page_link(revenue); st.page_link(revenue, label="Plain", help="")
st.navigation({"": [home, revenue], "More": [costs, docs]}, position=position).run()
```

Two aggregated tests:

1. **Sidebar + page_link.** Revenue link `to_have_accessible_description(
   "Net revenue by region.")`; Home link has none. `reset_hovering`, hover
   Revenue → `stTooltipContent` with the text (not attached before hover).
   One snapshot of the tooltip (`st_navigation_help-sidebar_tooltip`). Keyboard
   focus opens it. The `st.page_link(revenue)` tooltip shows the inherited text
   (`expect_help_tooltip`-style); the `help=""` link has no
   `stTooltipHoverTarget`.
2. **Top nav.** Select "top"; hover top-bar Revenue → tooltip. Open "More" →
   Costs and Docs `menuitem`s have their accessible descriptions; the external
   Docs item keeps `target="_blank"`.

Extend `e2e_playwright/agent_api_interact.py:75-82`: add `help=` to the Report
page, and in `test_create_rerun_navigate_and_refuse_unknown_page`
(`agent_api_interact_test.py:216-232`) assert the Report entry has `help` and
Home has none. No snapshots in that file, so nothing shifts.

### Docs

`references/multipage-apps.md` "Main module" (L18-41): add `help="..."` to the
example pages and one sentence: "Give each `st.Page` a one-sentence `help`. It
is the page's nav tooltip, the default tooltip of `st.page_link`, and the page
description coding agents read." Stay well under the 500-line limit (226 now).

### Checks

`make protobuf`, `make autofix`, `make check`, `make frontend-knip` (new
export), `make run-e2e-test st_navigation_help_test.py`,
`make run-e2e-test agent_api_interact_test.py`.

## 7. Open questions and risks

1. **`aria-hidden` popup can contain links.** Help Markdown may hold links, and
   `frontend/AGENTS.md` says never put `aria-hidden` on content with focusable
   descendants (axe `aria-hidden-focus`). In practice focus cannot reach the
   popup: it lives in the portal host and closes on trigger blur
   (`Tooltip.tsx:183-187`). Mouse users can still click its links. The spec
   requires the hidden popup; call it out in the PR. Alternatives (`inert`,
   `disableLinks`) block clicks or change the Markdown, so they are not proposed.
2. **Description from a `hidden` subtree.** Chrome/Firefox/Safari and accname 1.2
   include the subtree of a hidden element referenced by `aria-describedby`;
   jsdom's `dom-accessibility-api` and Playwright's
   `to_have_accessible_description` should too. Verify early with the first
   unit test and the e2e. Fallback: a clip-hidden element with `aria-hidden`
   rendered with `disableLinks`.
3. **Description text vs. popup.** The description is the rendered text, so
   `:material/x:` contributes the icon's ligature name and images their alt
   text. Acceptable; matches "text of the rendered tooltip".
4. **Dropdown stacking.** The top-nav menu (bare `FloatingPortal`, appended to
   `body`) and the tooltip (shared overlay host) both use `zIndices.popup`, so
   the menu can paint over a tooltip that overlaps it. `Placement.RIGHT` avoids
   overlap; check visually, including the "N more" overflow menu near the
   right viewport edge where flip may move it.
5. **Escape in the dropdown** closes the tooltip and the menu in one press
   (the tooltip's capture listener does not stop propagation). Acceptable.
6. **Disabled nav (`widgetsDisabled`).** The anchor has `pointer-events: none`,
   but the tooltip wrapper still receives `pointerenter`, so help still shows
   while disconnected. Seems fine (informational); confirm.
7. **External pages in the snapshot.** External `st.Page` help shows on the nav
   item and in `st.page_link(Page)`, but external links are not snapshot
   entries (`snapshot.py:811-813`), so their help never reaches the snapshot.
   Consistent with "each `pages` entry"; no change.
8. **Strip or not.** The plan keeps help dedented but unstripped (decision 3).
   If reviewers want clean snapshot strings, strip in `_normalize_page_help`
   only; nav and snapshot then still match.
9. **Toolchain.** `make protobuf` / frontend targets need the local workarounds
   in step 1.
10. **Spec path.** The brief referenced `specs/2026-10-08-page-description/`; the
    spec now lives at `specs/2026-10-08-page-help/product-spec.md`.
