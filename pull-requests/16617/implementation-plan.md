# Text wrap control implementation plan

## Summary

Add keyword-only `wrap: bool = True` to `st.markdown`, `st.title`, `st.header`,
`st.subheader`, `st.badge`, `st.caption`, and `st.text`. Default wrapping is
unchanged. `wrap=False` keeps the element on one line and ellipsizes overflow.
Markdown commands use existing `StreamlitMarkdown` truncate styles plus label
mode (inline-only markdown). No auto/`None` resolution.

Spec: `specs/2026-07-23-horizontal-wrap-control/product-spec.md`
Issue: https://github.com/streamlit/streamlit/issues/12583

## Patterns

- Layout containers already use `wrap: bool = True` (`st.container`, `st.columns`).
- Controls use `wrap: bool | None = None` (auto). Text must not.
- Buttons ellipsize via `StreamlitMarkdown truncate` + `isLabel` + native
  `title` (`useLabelTitleTooltip`) when `help` is unset.
- Proto3 `bool` defaults to false, so text `wrap` is `optional bool` and the
  frontend treats absent/true as wrap (`element.wrap !== false`).

## Files

**Proto:** `Markdown.proto`, `Heading.proto`, `Text.proto` then `make protobuf`

**Backend:** `lib/streamlit/elements/markdown.py`, `heading.py`, `text.py`

**Python tests:** `markdown_test.py`, `heading_test.py`, `text_test.py`,
`lib/tests/streamlit/typing/markdown_types.py`, `heading_types.py`, `text_types.py`

**Frontend:** `Markdown.tsx`, `Heading.tsx`, `TextElement.tsx` + styled
components, `HeadingWithActionElements` truncate, `styled-components.ts` width
when truncating labels

**Frontend tests:** Markdown, Heading, TextElement unit tests

**E2E:** keyed wrap examples in existing `st_markdown`, `st_heading`,
`st_caption`, `st_text` apps + tests using `expect_label_truncated` / title

## Steps

1. Proto `optional bool wrap` on Markdown, Heading, Text. Compile.
2. Python APIs: keyword-only `wrap: bool = True`, always set proto field,
   validate bool, docstrings, examples.
3. Frontend: `wrap !== false` means wrap. `wrap=False` → truncate + label mode
   (markdown/caption/badge), heading first-line ellipsis, plain-text CSS.
   Preserve font size via `inheritFont` for markdown/badge (not caption).
   Do not pass `isLabel` to heading first-line markdown (`# ` would be escaped).
   Hide extra heading body lines. Keep help/anchor icons visible. Native title
   when `help` is unset.
4. Tests as above.

## Decisions

- Default `True` (not auto, not `False`).
- `st.latex` / `st.divider` do not take `wrap`.
- `isLabel` is for inline-only markdown, not heading tags.
- Help is a sibling of truncated text so the icon is not clipped.
- Absent proto `wrap` wraps (backward compatible).
