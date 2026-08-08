# QA Report: Heading Icons

## Summary
- **Date:** 2026-08-08
- **Branch:** `add-heading-icons` (uncommitted changes vs `origin/develop`; no PR yet)
- **Total tests:** 29
- **Passed:** 29
- **Failed:** 0
- **Blocked:** 0

## Overall status
**PASS**

No must-fix issues found before merge. Functional, visual, accessibility, and interaction checks all passed against a live `make debug` session.

## Feature under test
Optional keyword-only `icon` on `st.title` / `st.header` / `st.subheader` supporting emoji, Material Symbols (`:material/name:`), and `"spinner"`. Icons render left of heading text via `DynamicIcon`, scale with heading size, and must not pollute accessible names or auto-generated anchors.

## Environment
- App URL: `http://localhost:3002`
- Debug session: `work-tmp/debug/20260808-140246-test_app.py-73325/`
- Artifacts: `work-tmp/qa-add-heading-icons/`

## Test results

### Passed tests
| ID | Scenario | Notes |
|----|----------|-------|
| F1 | Title with Material icon | Icon left of text; dashboard glyph visible |
| F2 | Header with emoji icon | 🚀 rendered in `stHeadingIcon` |
| F3 | Subheader with Material icon | Bolt icon visible |
| F4 | Spinner on all heading levels | Border spinner visible; sizes scale (title≈62px box, header≈50, sub≈37) |
| F5 | No icon (default) | Zero `stHeadingIcon` nodes |
| F6 | Icon + help tooltip | Icon + help coexist; tooltips work |
| F7 | Icon + divider | Icon and colored divider both present |
| F8 | Body-markdown icons coexist | Body `:material:` does not use `stHeadingIcon`; `icon=` still works |
| F9 / F9b | Auto + custom anchors | Auto slug `auto-anchor-title`; custom `custom-icon-anchor` |
| F10 | `anchor=False` | Icon present; no anchor link |
| F_combined | icon+help+divider+center | All params together work |
| E1 | Invalid icon | `StreamlitAPIException` raised as expected |
| E2 | Empty string icon | Rejected by `validate_emoji` (same as other elements) |
| E3 | Center text_alignment | Icon moves with centered text (not left-pinned) |
| E4 | Right text_alignment | Icon moves with right-aligned text |
| E5 | Auto-anchor ignores icon | Confirmed via F9 |
| E6 | Icon + markdown body | Italic/bold/code/color preserved |
| I1 | Accessible name excludes icon | Name = `"Material title"` only |
| I2 | Icon wrapper aria-hidden | Decorative wrapper correctly hidden |
| I3 | Anchor link with icon | Click updates URL to `#custom-icon-anchor` |
| I4 | Help with icon | Covered by F6 |
| V1 | Icon sizing vs heading | Material icon font-size 44px = heading 44px (ratio 1.00) |
| V2 | Emoji layout | Left of text; ~8px gap |
| V3 | Spinner visible/animated | Border spinner with CSS animation |
| V4 | Sidebar scaling | Sidebar icon 24px vs main 44px |
| V5 | Icon left / actions right | Layout correct with help+anchor |
| V6 | Full-page screenshots | Captured top/bottom overview |
| LOG | Log review | No feature-related backend/frontend errors |

### Failed tests
None.

### Blocked tests
None.

## Issues found

### No must-fix issues
All high-priority functional, a11y, and visual scenarios passed. Screenshots confirm Material, emoji, and spinner icons render left of text, scale by heading level (including sidebar), and coexist with help, anchors, dividers, and alignment.

### Observations (non-blocking)
1. **Empty string `icon=""` raises** — Same `validate_icon_or_emoji` path as metric/button; docs only advertise `None` as the no-icon default. Expected.
2. **Spinner vs Material measured size** — Spinner bounding boxes can read larger than Material glyphs (CSS border circle), but screenshots show visually appropriate scaling per heading level.
3. **No PR / agent-wiki docs yet** — Test plan derived from implementation plan + API/frontend/E2E sources.

## Recommendations
- Safe to proceed with PR finalization from a QA perspective.
- Ensure E2E snapshot images for `st_title-with_icon_param` / `st_header-with_emoji_icon_param` are updated in CI when snapshots are regenerated.
- Optional follow-up: add an explicit unit/E2E case for `icon=""` if product wants a friendlier empty-string message (not required for parity).

## Notes
- Source docs: `work-tmp/add-heading-icons-implementation-plan.md`, `lib/streamlit/elements/heading.py`, frontend Heading/StreamlitMarkdown, `e2e_playwright/st_heading*.py`
- Screenshots under `work-tmp/qa-add-heading-icons/screenshots/`
- Machine results: `work-tmp/qa-add-heading-icons/results.json`
- Test app / plan / runner: `test_app.py`, `test-plan.md`, `qa_test.py`
