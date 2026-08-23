# QA Report: Text wrap control

## Summary
- **Date:** 2026-08-23
- **Branch:** `lukasmasuch/istanbul-v3`
- **App URL:** `http://localhost:3004`
- **Debug session:** `work-tmp/debug/20260823-214620-test_app.py-4866/`
- **Total tests:** 14
- **Passed:** 14
- **Failed:** 0
- **Blocked:** 0

## Overall status
**PASS**

Keyword-only `wrap: bool = True` on `st.markdown`, `st.title`, `st.header`, `st.subheader`, `st.badge`, `st.caption`, and `st.text` matches the spec. Default wrapping is unchanged. `wrap=False` ellipsizes to one line, sets a native `title` when `help` is unset, and defers to the help tooltip when `help` is set. `st.latex` and `st.divider` reject `wrap`. Invalid values raise `StreamlitValueError`.

No library code was changed. Two first-run failures were QA-app mistakes (content-width `st.text` inside a 200px box; sidebar assertions targeting the section heading) and were fixed in the test app/runner only.

## Test results

### Passed tests
| ID | Scenario | Notes |
|----|----------|-------|
| F1 | Default wrap still wraps | All commands except badge are much taller with omitted wrap than `wrap=False`. No native `title` on wrap-on. |
| F2 | Explicit `wrap=True` | Heights match omitted wrap (within 8px). |
| F3 | `wrap=False` in 200px | One line + overflow ellipsis for markdown, headings, caption, text, badge. |
| F4 | Native `title` when `help` unset | Plain text (markdown `**` stripped). Headings included. |
| F5 | `help` + `wrap=False` | No native `title`. 7 help targets. Streamlit tooltip visible, 455×34, not clipped. |
| F6 | Label-mode markdown | `wrap=False` has 0 heading/list blocks; `wrap=True` has 2. Markdown 16px / caption 14px unchanged. |
| F7 | Heading extra lines + icons | Extra body line hidden when `wrap=False`, visible when `wrap=True`. Help and anchor icons remain. |
| F8 | `st.text` width | Content-width grew to 908px (main column). Stretch/pixel 200px ellipsize. Newlines collapsed when `wrap=False` (25.6 vs 281.5px). |
| F9 | `st.latex` / `st.divider` | `TypeError: unexpected keyword argument 'wrap'`. No `wrap` in signature. |
| F10 | Invalid wrap | `wrap='yes'` and `wrap=None` raise `StreamlitValueError` on all 7 commands. |
| F11 | Keyword-only default True | `KEYWORD_ONLY` default `True`. Extra positionals are `TypeError`. |
| F12 | Short `wrap=False` title | Native `title` still set when text is not clipped. |
| E4 | Badge chrome | Label ellipsizes; blue badge chrome remains. |
| E6 | Sidebar headings | Title/header/subheader overflow and expose native `title` in the sidebar. |

### Failed tests
None.

### Blocked tests
None.

## Issues found

No product bugs that clearly violate the spec.

## Observations (not failures)

1. **`st.badge` already ellipsizes at `wrap=True`.** Existing `span.stMarkdownBadge` CSS is `white-space: nowrap` + ellipsis. `wrap=True` height matches `wrap=False` (25.6px). That is today's badge behavior; `wrap=False` still adds the native `title` and label-mode. Changing `wrap=True` badges to wrap would be a behavior change, not this feature's default.

2. **Label-mode shows heading/list markers as inline text.** `# Heading…` and `- list item…` appear as escaped inline copy, not as `<h1>` / `<ul>`. Spec allows “unwrapped or omitted”; this is the widget-label `isLabel` path.

3. **`st.text(wrap=False)` with `width="content"` still ellipsizes if the parent is narrower than the string.** In the main column the element grew to 908px and still overflowed. A 200px parent will also ellipsize content-width text. The docstring is right that stretch/pixel width is what you want for a *chosen* ellipsis width; parent capping still applies.

4. **Single-badge `help` uses `BaseButtonTooltip` (hover the badge), not a sibling `?` icon.** That matches existing badge-help UX. Markdown/caption/text/headings keep the `?` icon as a sibling so it is not clipped by ellipsis.

5. **Very large headings in 200px truncate aggressively** (title down to `Qu…`) because the help icon stays visible. Expected at title font size.

## Recommendations
- Keep `st.badge(wrap=True)` as today's nowrap badge unless product explicitly wants badges to wrap when `wrap=True`.
- Docs already warn that `st.text` needs a bounded width for ellipsis; worth a one-line note that `width="content"` is still capped by the parent.
- No code change required for merge from this QA pass.

## Notes
- Debug logs had no Python exceptions. Frontend `console.error` lines were Vite websocket disconnects from Playwright page close.
- Screenshots live next to this report in `work-tmp/qa-istanbul-v3/` (`f1_*`, `f4_native_title.png`, `f5_help_tooltip.png`, `f6_label_mode_*.png`, `f7_heading_extra_*.png`, `f8_text_*.png`, `e4_badge_chrome.png`, `e6_sidebar.png`, `overview_full.png`).
- Exception type verified: `StreamlitValueError` (subclass of `StreamlitAPIException`), as implemented and as requested.

## Follow-up after this QA pass

Two layout bugs found after the pass above were fixed on the branch:

1. **`st.badge(wrap=False, help=...)` overflow.** Hover-on-chip tooltip used `width: auto`, so `max-width: 100%` resolved against the full label and the chip escaped a 200px parent. `wrap=False` now uses a sibling help icon; default badge+help caps the tooltip trigger to the parent.
2. **Sidebar/dialog headings clipped without ellipsis.** Truncated headings skipped `StyledHeadingWithActionElements`, so overflow clipped at the sidebar edge. `wrap=False` now keeps that wrapper so title/header/subheader ellipsize.
