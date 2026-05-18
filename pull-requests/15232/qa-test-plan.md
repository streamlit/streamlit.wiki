# QA Test Plan: st.markdown unsafe_allow_html + help (gh-15211)

## Feature summary

Bug fix so that `st.markdown(body, unsafe_allow_html=True, help="...")` renders an
inline help tooltip icon at the end of the HTML, instead of leaking the literal
text `:help[]` into the page when the HTML is parsed as a CommonMark HTML-block.

## Source documentation

- Spec / plan: `work-tmp/markdown-help-html-implementation-plan.md`
- API docstrings: `lib/streamlit/elements/markdown.py` (st.markdown)
- Modified frontend: `frontend/lib/src/components/elements/Markdown/Markdown.tsx`
- Modified unit test: `frontend/lib/src/components/elements/Markdown/Markdown.test.tsx`
- Modified e2e: `e2e_playwright/st_markdown.py`, `e2e_playwright/st_markdown_test.py`
- Issue: https://github.com/streamlit/streamlit/issues/15211

## Test scenarios

### Functional tests (drive the new branch and the regression-check branches)

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| F1 | Primary repro: `st.markdown("<p>an example</p>", unsafe_allow_html=True, help="HTML help tooltip!")` | No `:help[]` literal anywhere; inline help icon at end of line; tooltip shows "HTML help tooltip!" | High |
| F2 | Multi-line HTML + help: `<div><p>line one</p><p>line two</p></div>` | Icon appears next to the block; tooltip resolves; no `:help[]` literal | High |
| F3 | "Workaround" case: HTML element followed by blank line + trailing text + help. With fix, icon is now inline (gating is `allowHtml && help`, not body shape) | Icon present, tooltip resolves, no `:help[]` | Medium |
| F4 | Inline HTML + help: `Hello <b>bold</b>` + help | Icon inline at end, tooltip resolves, no `:help[]` | High |
| F5 | Anti-regression: plain markdown + help (no HTML) | Existing default `:help[]` directive path still renders the icon, tooltip resolves | High |
| F6 | Anti-regression: `st.latex(r"\KaTeX", help=...)` | LaTeX branch unchanged: icon + tooltip render, layout unchanged | Medium |
| F7 | Anti-regression: HTML body, NO help (`<p>example</p>`, `unsafe_allow_html=True`) | HTML renders normally; no help icon; no `:help[]` text | Medium |

### Visual / UI checks

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| V1 | Icon vertical alignment for primary repro | Icon vertically centered against the single-line `<p>` | High |
| V2 | Icon position for multi-line HTML block | Icon vertically centered next to the block (matches LaTeX-with-help behavior) | Medium |
| V3 | No layout shift / overflow in narrow containers | Block renders cleanly | Low |

### Interaction tests

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| I1 | Hover help icon (F1) | Tooltip opens with "HTML help tooltip!" | High |
| I2 | Hover help icon (F2) | Tooltip opens with "HTML help tooltip!" | High |

### Targeted e2e

| ID | Test | Expected |
|----|------|----------|
| E1 | `make run-e2e-test st_markdown_test.py -- -k "test_unsafe_allow_html_with_help or test_unsafe_allow_html_multiline_with_help"` | Pass (snapshot mismatch on first run is acceptable; flagged not failed) |
