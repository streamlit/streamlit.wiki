# Spec verification: text wrap control

Spec: `specs/2026-07-23-horizontal-wrap-control/product-spec.md`
Issue: https://github.com/streamlit/streamlit/issues/12583

## Requirements vs implementation

| Requirement | Status |
| --- | --- |
| Keyword-only `wrap: bool = True` on markdown, title, header, subheader, badge, caption, text | Met |
| Default wrapping unchanged (`True`, not auto/`None`) | Met |
| `wrap=False` one line, ellipsis, deterministic height | Met |
| Markdown/caption/badge: label-mode inline markdown; font size unchanged (`inheritFont` for markdown/badge; captions keep `isCaption`) | Met |
| Headings: ellipsize first line; extra body lines hidden; do not use `isLabel` | Met |
| `st.text`: CSS ellipsis only | Met |
| Native `title` when `wrap=False` and `help` unset; `help` takes precedence | Met |
| Help icons not clipped (sibling of truncated text) | Met |
| `st.latex` / `st.divider` do not take `wrap` | Met |
| Proto `optional bool wrap` so unset = wrap | Met |
| Frontend no-wrap iff `element.wrap === false` | Met |

## Notes for reviewers

- `st.text` defaults to `width="content"`. `wrap=False` only ellipsizes when the element is narrower than its text (`width="stretch"` or a pixel width). Documented in the `st.text` docstring.
- `wrap=False` headings in sidebar/dialog use `StyledHeadingWithActionElements` so ellipsis CSS applies. Non-truncated sidebar/dialog headings still skip that wrapper (no anchor chrome).
- `st.badge(wrap=False, help=...)` uses a sibling help icon so the chip can shrink; default badge+help stays hover-on-chip, with the tooltip trigger capped to the parent width.
