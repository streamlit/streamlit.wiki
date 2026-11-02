# Page help: divergences from the spec and plan

Spec: `specs/2026-10-08-page-help/product-spec.md`.
Plan: [implementation-plan.md](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/implementation-plan.md).

## Behavior

No divergence from the spec. The implementation follows the plan's steps and
decisions (proto `string help = 9`, `_normalize_page_help` before the ctx
early return, registry `help`, two-line `st.page_link` inheritance, optional
snapshot/schema field, `unknown_page` parity, two opt-in Tooltip props, nav
item tooltip + `hidden` description, 1000ms constant next to the nav code).

## Small implementation choices the plan left open

- The nav popup renders `<StreamlitMarkdown source={help} allowHTML={false} />`
  without the `style={{ fontSize: sm }}` that `TooltipIcon` passes. The tooltip
  content wrapper already sets `fontSize: sm` on every descendant, so it looks
  the same (checked in the browser).
- `st.Page` docstring: added `help` to `Parameters` (after `visibility`) and to
  `Attributes` (alphabetical, before `icon`), and `help=` on the first page of
  the example. The `help` property docstring also names the nav tooltip and
  page_link default.
- E2E app adds a hidden page linked with `st.page_link(Page)` and a page link
  with a local `help`, beyond the plan's sketch.

## Test-level notes

- jsdom (dom-accessibility-api) pads inline elements with spaces in computed
  accessible text ("region ." for `**region**.`), so Vitest fixtures put the
  bold word mid-sentence. Playwright computes "Net revenue by region." exactly,
  which the E2E test asserts.
- The registered-path `st.page_link` tests use the real registry via
  `st.navigation`; `setUp` patches `get_main_script_directory` because the test
  context's `main_script_path` is `""` (st.navigation resolves against the cwd,
  page_link against its parent).
- `button_test.py::test_page_link_with_streamlit_page` mocks `Page` with
  `MagicMock(spec=Page)`; it now sets `page.help` (a spec'd mock attribute
  can't be assigned to the proto) and asserts it is inherited.
- Optional AppTest check for `at.page_link[0].help` was skipped: it reads the
  proto through `Element.__getattr__`, which is existing behavior.

## Changes after QA ([qa-report.md](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17807/qa-report.md))

- **Long help at narrow widths (QA Issue 1):** new opt-in Tooltip prop
  `fitAvailableWidth` (default `false`) adds Floating UI `size` and caps the
  popup's `maxWidth` to the space on its side (8px viewport padding). The
  shared 672px content max width still applies. Only the nav passes it.
- **Help links in dropdown menus (QA Issue 2):** `TopNavSection` passes
  `excludeSelectors: [".stTooltipContent"]` to `useOverlayDismissal`. A second
  cause showed up in the browser: when the item holding the tooltip was the
  focused one (the menu focuses its first item on open), pressing the link
  moved focus into the popup, the shared Tooltip closed on blur, and the click
  was lost. The nav tooltip content now prevents the default `mousedown` on
  links only, so focus stays on the item. Shared Tooltip blur logic unchanged.
- **Description spacing (QA Issue 5):** the description element is now
  visually hidden (the nav's existing clip pattern, as a `div`) with
  `aria-hidden="true"`, instead of `hidden`. Its copy renders with
  `isLabel` + `disableLinks` (`disableLinks` only applies with `isLabel`), so
  links become text and add no tab stops. Side effect: line-start block
  Markdown (`- item`, `# heading`, `> quote`) reads literally in the
  description, as in labels; inline Markdown reads like the popup. This is
  still the spec's "hidden element" (hidden from view and from browse mode).
- **Tooltip after clicking a nav item (QA Issue 6 / R2):** nav tooltip passes
  `dismissOnClick`.
- **First keyboard open of a dropdown (QA Issue 4 / R1):** `TopNavSection`
  focuses the initial item in a layout effect once `isPositioned` is true,
  instead of in the menu's mount ref. The tooltip then opens at its final
  spot. Shared Tooltip `referenceHidden` logic unchanged.
- **Docs (QA Issue 7):** `st.Page` docstring says external-URL pages aren't in
  the snapshot; the skill says "the agent API snapshot" and the "Conditional
  pages" example (the other full `streamlit_app.py`) has `help=`. The short
  layout snippets stay without it.

