# Implementation Plan: Fix `unsafe_allow_html=True` + `help` regression in `st.markdown`

GitHub issue: streamlit/streamlit#15211

## Summary

When a user calls `st.markdown("<p>an example</p>", unsafe_allow_html=True, help="test")`, the rendered output shows the literal string `:help[]` next to the HTML instead of an inline help tooltip icon. This happens because the frontend appends a ` :help[]` text directive to the body and relies on a remark plugin to swap it for an `InlineTooltipIcon`. CommonMark's HTML-block rule treats the entire single-line `<p>...</p>` line as a raw HTML block, which swallows the trailing ` :help[]` so it never makes it to the directive parser.

The fix mirrors what we already do for `isLatex && help`: when `allowHtml && help` (and we are not in the LaTeX or single-badge special case), render the body via `<StreamlitMarkdown>` and place an `<InlineTooltipIcon>` next to it inside `<StyledLabelHelpWrapper>`, instead of injecting a `:help[]` directive into the source.

## Root cause analysis

In `frontend/lib/src/components/elements/Markdown/Markdown.tsx`, the default branch builds the source for `StreamlitMarkdown` like this:

```ts
const source = help ? `${body} :help[]` : body
```

A custom remark plugin (`createRemarkHelpIcon` in `StreamlitMarkdown.tsx`) walks the mdast and rewrites text directives whose name is `help` into a `<streamlit-help-icon>` hast node, which the `CustomHelpIcon` component renders as an `InlineTooltipIcon`. The actual help text is delivered via `HelpTextContext` (so newlines, brackets, etc. are not stuffed into the directive label).

This works for plain markdown because the directive remains an inline node in the same paragraph as the body text. It fails when `unsafe_allow_html=True` and the body is a single-line block-level HTML element such as `<p>...</p>`:

- CommonMark spec: HTML blocks (rule 6/7) start at a line that begins with a recognized block-level tag and end at a blank line. The remark/micromark parser used by `react-markdown` therefore consumes the entire input line (`<p>an example</p> :help[]`) as a single raw HTML block.
- Once it is a raw HTML block, no inline parsing happens. The trailing `:help[]` is preserved as raw text inside the HTML block, so the directive plugin never sees a `textDirective` node, and the cleanup plugin never runs on it either. `rehype-raw` then re-parses the HTML, and the literal characters `:help[]` are output as text.

This also explains why "adding a blank line after the HTML works": the blank line terminates the HTML block, and `:help[]` becomes a regular paragraph where directive parsing applies — at the cost of the icon dropping to a new line.

The LaTeX branch already avoids this entire problem because LaTeX is parsed by `remark-math` and is also incompatible with the `:help[]` injection. The same reasoning applies to HTML: don't try to splice a directive into content the parser will not parse.

## Files to modify

1. `frontend/lib/src/components/elements/Markdown/Markdown.tsx`
   - Add an `allowHtml && help` branch that renders body + `InlineTooltipIcon` inside `StyledLabelHelpWrapper`, reusing the same shape as the existing `isLatex && help` branch. Keep precedence: single-badge first, then LaTeX, then HTML, then default. (LaTeX uses `MarkdownProto.Type.LATEX` so `allowHtml` cannot be true at the same time in practice; ordering still matters for clarity.)

2. `frontend/lib/src/components/elements/Markdown/Markdown.test.tsx`
   - Add unit tests covering the new branch (single-line HTML + help renders an icon and not a literal `:help[]`; tooltip text resolves correctly).

3. `e2e_playwright/st_markdown.py`
   - Add a small block (probably wrapped in `st.container(key="markdown_html_help")`) that exercises `st.markdown("<p>an example</p>", unsafe_allow_html=True, help="...")`, plus a multi-line HTML variant for regression coverage.

4. `e2e_playwright/st_markdown_test.py`
   - Add a test that asserts the icon is present, the literal `:help[]` is not, and `expect_help_tooltip` resolves the configured tooltip text. Optionally add a snapshot named `st_markdown-unsafe_allow_html_with_help` to lock in icon placement.
   - If existing tests count `stMarkdown` elements, update counts to reflect the new entries (search for `to_have_count` in the test file before submitting).

## Implementation steps

### 1. Update `Markdown.tsx`

Inside `Markdown` (after computing `isCaption`, `isLatex`, `isSingleBadgeOnly`):

- Keep the existing `help && isSingleBadgeOnly` branch.
- Keep the existing `help && isLatex` branch.
- Add a new branch: `help && allowHtml`.
- Default branch (the one that injects ` :help[]`) is unchanged.

Code shape:

```tsx
} else if (help && allowHtml) {
  // For raw HTML with help, append an inline tooltip icon next to the
  // rendered HTML. CommonMark's HTML-block rule consumes single-line
  // block-level HTML (e.g. "<p>...</p>") as a raw HTML block, which
  // swallows any trailing ` :help[]` directive we would otherwise rely on.
  // Mirror the LaTeX branch and render the icon as a sibling instead.
  content = (
    <StyledLabelHelpWrapper>
      <StreamlitMarkdown
        isCaption={isCaption}
        source={body}
        allowHTML={allowHtml}
        unterminatedParsing={unterminatedParsing}
      />
      <InlineTooltipIcon content={help} />
    </StyledLabelHelpWrapper>
  )
}
```

Notes:

- Do not pass `isLatex={isLatex}` to `StyledLabelHelpWrapper` here — `isLatex` is always false on this branch (LaTeX/HTML are mutually exclusive elementTypes), and the LaTeX styling (`width: fit-content`, `margin-inline: auto`, etc.) is undesirable for HTML which we want to span the full block width like the default branch.
- Do not pass `isLatex` to `InlineTooltipIcon` for the same reason; default `isLatex={false}` is correct so the tooltip wrapper does not get the LaTeX `marginTop`.
- Do not pass `helpText`; the tooltip content is supplied directly via `content={help}` to `InlineTooltipIcon`. The body must not contain `:help[]` because the directive would survive when the HTML is *not* a block-level HTML block (e.g. inline HTML like `<b>foo</b>` followed by text), and we'd end up with two icons.
- Imports already include `StreamlitMarkdown`, `StyledLabelHelpWrapper`, and `InlineTooltipIcon`. No new imports required.

### 2. Verify branch precedence

Final order in `Markdown.tsx`:

1. `help && isSingleBadgeOnly` → `BaseButtonTooltip`
2. `help && isLatex` → `StyledLabelHelpWrapper` + `InlineTooltipIcon`
3. `help && allowHtml` → `StyledLabelHelpWrapper` + `InlineTooltipIcon` (new)
4. else → `:help[]` directive injection (existing default)

`MarkdownProto.Type.LATEX` is set server-side for `st.latex` only and never combines with `unsafe_allow_html=True`, so 2 vs. 3 ordering is for code clarity, not correctness.

### 3. Add unit tests in `Markdown.test.tsx`

Add a new `describe` block (or extend the existing "Markdown element with help" block) covering `unsafe_allow_html` paths. Use `MarkdownProto.create({ ..., allowHtml: true })`:

- **single-line HTML body + help shows icon, not literal text**
  - body: `<p>an example</p>`, allowHtml: true, help: `tooltip text`.
  - Assert `stTooltipHoverTarget` is present.
  - Assert `stMarkdownContainer` does **not** have text content `:help[]` (this is the regression we are fixing).
  - Hover the tooltip target and assert the tooltip text appears.
  - Assert the rendered HTML (`<p>an example</p>`) is in the document (e.g. `screen.getByText("an example")`).

- **multi-line HTML body + help still shows the icon**
  - body: `<div>\n<p>line 1</p>\n<p>line 2</p>\n</div>`, allowHtml: true, help: `tooltip text`.
  - Confirms the new branch fires regardless of the inner HTML shape (it is gated only on `help && allowHtml`).

- **non-HTML + help still uses the directive path**
  - Existing `getProps({ help: ... })` test already covers this; add a positive assertion that with `allowHtml: false`, the icon and tooltip still render correctly (anti-regression for the default path).

- **LaTeX + help still uses the LaTeX branch (anti-regression)**
  - Body: `\KaTeX`, elementType: LATEX, allowHtml: false, help: `tooltip`.
  - Assert tooltip target exists; do not regress the LaTeX layout.

For each new positive assertion, add a complementary negative one consistent with the test guide (e.g. `expect(markdown).not.toHaveTextContent(":help[]")`).

### 4. Add e2e coverage in `st_markdown.py` / `st_markdown_test.py`

In `st_markdown.py`, near the existing `unsafe_allow_html=True` block (around line 26–29) or the help tooltip section (around line 500+), add:

```python
st.container(key="markdown_html_help").markdown(
    "<p>an example</p>",
    unsafe_allow_html=True,
    help="HTML help tooltip!",
)

st.container(key="markdown_multiline_html_help").markdown(
    "<div><p>line one</p><p>line two</p></div>",
    unsafe_allow_html=True,
    help="HTML help tooltip!",
)
```

In `st_markdown_test.py`, add a test:

```python
def test_unsafe_allow_html_with_help(
    app: Page, assert_snapshot: ImageCompareFunction
):
    """Regression test for gh-15211: help icon must render next to single-line HTML."""
    container = get_element_by_key(app, "markdown_html_help")
    expect(container).to_be_visible()

    # The literal ":help[]" must not leak into the rendered output.
    expect(container).not_to_contain_text(":help[]")

    # An inline help tooltip target must be present and resolve to the help text.
    expect_help_tooltip(app, container, "HTML help tooltip!")

    # Lock the visual placement to avoid future regressions (icon stays inline).
    container.scroll_into_view_if_needed()
    assert_snapshot(container, name="st_markdown-unsafe_allow_html_with_help")
```

A second, lighter test for the multi-line case can skip the snapshot and only assert tooltip + absence of `:help[]`.

If `to_have_count` is asserted on `stMarkdown` elements anywhere in the test file or related tests (`grep -n to_have_count e2e_playwright/st_markdown_test.py`), update those counts to reflect the two added markdown elements.

### 5. Snapshot updates

- Snapshots are stored under `e2e_playwright/__snapshots__/<os>/st_markdown_test/`.
- The new snapshot `st_markdown-unsafe_allow_html_with_help` will need to be generated by CI on the relevant OS targets (linux-only at the moment; per AGENTS.md, missing/mismatched snapshots are acceptable in agent runs and updated manually).
- Existing snapshots should not change (we are not touching the default or LaTeX branches).

### 6. Local verification

- `make frontend-fast`
- Frontend unit tests: `cd frontend && yarn test lib/src/components/elements/Markdown/Markdown.test.tsx`
- Run the existing E2E suite for markdown: `make run-e2e-test st_markdown_test.py`
- Ad-hoc: `make debug work-tmp/repro_15211.py` with the issue's repro, confirm the icon renders inline.

## Test strategy summary

| Test | File | What it asserts |
|---|---|---|
| Unit: single-line HTML + help renders icon and no literal `:help[]` | `Markdown.test.tsx` | New branch fires; `HelpTextContext`/directive path is bypassed |
| Unit: multi-line HTML + help renders icon | `Markdown.test.tsx` | Branch is gated on `allowHtml && help`, not body shape |
| Unit: non-HTML + help unchanged | `Markdown.test.tsx` | Default `:help[]` directive path still works |
| Unit: LaTeX + help unchanged | `Markdown.test.tsx` | `isLatex && help` precedence preserved |
| E2E: `test_unsafe_allow_html_with_help` | `st_markdown_test.py` | Tooltip resolves end-to-end; `:help[]` not leaked; snapshot locks placement |
| E2E (light): multi-line HTML + help | `st_markdown_test.py` | Same checks without snapshot, anti-regression |

## Risks / open questions

- **Visual alignment of icon vs. block-level HTML.** `StyledLabelHelpWrapper` uses `display: flex; flex-direction: row; align-items: center`. For a single-line `<p>` this should produce the same visual alignment as the default branch (icon vertically centered next to the line). For HTML containing block-level content (e.g. `<div>` with multiple `<p>`s), the icon will be vertically centered against the entire HTML block — which is the same behavior as LaTeX with help. We accept this; there is no obvious better alternative without major restyling.
- **`width: 100%` on the wrapper.** The default `StyledLabelHelpWrapper` already uses `width: 100%` (since we will not pass `isLatex`). This matches the default branch behavior in production today, so no regression for the common case.
- **Inline vs. block HTML.** If a user passes inline-only HTML (e.g. `<b>bold</b>`), the directive path actually works today because micromark only treats *block-level* HTML as raw blocks. Routing inline HTML through the new branch is still correct — it produces the same icon — but it is a slight behavior unification rather than strictly necessary. Worth calling out in PR description.
- **Empty HTML body.** `st.markdown("", unsafe_allow_html=True, help="x")`: behavior in the new branch is "render an empty `StreamlitMarkdown` and an icon". This matches the LaTeX branch's behavior with empty source and is acceptable.
- **HTML body that contains LaTeX.** Server-side, `elementType` is `NATIVE` for `st.markdown`, never `LATEX`. So the LaTeX branch never fires for `st.markdown` regardless of body content. Inline math inside HTML would still be parsed by `remark-math` inside `StreamlitMarkdown` and rendered correctly; the icon comes from the wrapper, not the directive plugin.
- **Snapshot platform coverage.** Snapshots only exist for `linux/` today. New snapshot will be generated there only.
- **Could not verify visually without running the app.** The plan assumes the LaTeX branch's visual output is the desired baseline for the HTML+help case; if reviewers want different icon placement (e.g. top-right floating), we would extend `StyledLabelHelpWrapper` with a new variant. This is captured as a risk rather than a blocker.
