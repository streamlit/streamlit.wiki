# QA Test Plan: Heading Icons

## Feature summary

Optional keyword-only `icon` parameter on `st.title`, `st.header`, and `st.subheader`. Supports emoji, Material Symbols (`:material/name:`), and `"spinner"`. Icon renders to the left of heading text via `DynamicIcon`, scales with heading font size, and must not pollute accessible names or auto-generated anchor slugs.

## Source documentation

- Spec: none (implementation plan used)
- Implementation plan: `work-tmp/add-heading-icons-implementation-plan.md`
- Agent-wiki docs: none (no PR yet)
- API docstrings: `lib/streamlit/elements/heading.py`
- Frontend: `frontend/lib/src/components/shared/StreamlitMarkdown/Heading.tsx`, `StreamlitMarkdown.tsx`, `styled-components.ts`
- Related tests: `e2e_playwright/st_heading.py`, `e2e_playwright/st_heading_test.py`, `Heading.test.tsx`, `heading_test.py`

## Test scenarios

### Functional tests

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| F1 | Title with Material icon | `stHeadingIcon` visible left of text | High |
| F2 | Header with emoji icon | Emoji visible in `stHeadingIcon` | High |
| F3 | Subheader with Material icon | Icon visible left of text | High |
| F4 | Title/header/subheader with spinner | Spinner icon rendered | High |
| F5 | No icon (default) | No `stHeadingIcon` present | High |
| F6 | Icon + help tooltip | Both icon and help coexist | High |
| F7 | Icon + divider | Icon and colored divider both present | Medium |
| F8 | Body-markdown `:material:` still works | Separate from `icon=` param; still renders | High |
| F9 | Icon + custom anchor | Custom anchor id preserved; icon present | Medium |
| F10 | Icon with `anchor=False` | Icon present; no anchor link | Medium |

### Edge cases

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| E1 | Invalid icon string | Backend raises StreamlitAPIException (exception UI) | High |
| E2 | Empty string icon | No icon rendered (empty = no icon) | Medium |
| E3 | Icon + center text_alignment | Icon stays inline with centered text | Medium |
| E4 | Icon + right text_alignment | Icon stays inline with right-aligned text | Medium |
| E5 | Icon does not change auto-anchor | Slug based on body text only | High |
| E6 | Icon + markdown in body | Markdown formatting + icon both work | Medium |
| E7 | Multi-codepoint emoji | Renders if validation accepts; else API error | Low |

### Visual/UI tests

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| V1 | Material icon sizing vs heading | Icon roughly matches heading font size | High |
| V2 | Emoji icon layout | Icon left of text with gap | High |
| V3 | Spinner animation visible | Spinner present and animating | Medium |
| V4 | Icon in sidebar (reduced heading size) | Icon scales down with heading | Medium |
| V5 | Icon + help + anchor layout | Icon left; actions right | High |
| V6 | Full-page overview screenshot | All icon variants visible and aligned | High |

### Interaction / a11y tests

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| I1 | Accessible name excludes icon | Heading accessible name = body text | High |
| I2 | Icon wrapper is aria-hidden | Decorative icon not announced | High |
| I3 | Anchor link still works with icon | Click/hover anchor updates URL | High |
| I4 | Help tooltip works with icon | Tooltip appears on hover | High |
