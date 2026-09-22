# gh-17074: Safari pills selected style on fresh load

## Summary

`st.pills` in multi-select mode with `default=None` is reported to paint every option with the selected (primary) chrome on a fresh Safari load, while the widget value stays `[]`. On Streamlit 1.64.0 this did not reproduce in Playwright Chromium, Playwright WebKit, or a real Safari screenshot of the repro app.

## Finding

**Cannot reproduce.** On the reported version (1.64.0), unselected pills keep the plain border, `data-selected` is omitted, `aria-pressed="false"`, and the printed value is `[]`. A Safari screenshot of this same app also shows unselected chrome.

## Reproduction

| Environment | Result |
| --- | --- |
| Streamlit 1.64.0, Playwright Chromium (headless) | No bug. 0/3 pills selected. Border `rgba(49, 51, 63, 0.2)`. |
| Streamlit 1.64.0, Playwright WebKit (headless) | No bug. Same DOM/style as Chromium. |
| Streamlit 1.64.0, real Safari (user screenshot of `http://localhost:8600`) | No bug. Option A/B/C use the unselected outline; value is `[]`. |

Playwright DOM dump (both engines, after `wait_for_app_loaded`):

```text
data-selected: None
aria-pressed: false
border-color: rgba(49, 51, 63, 0.2)
background-color: rgb(255, 255, 255)
color: rgb(49, 51, 63)
```

The reporter’s steps were followed: `selection_mode="multi"`, `default=None`, no clicks. Playwright WebKit matching Chromium is consistent with the issue text. Real Safari on this machine did not show the all-selected chrome.

A first-paint-only flash that clears before the screenshot could still exist; nothing in the settled DOM/CSS on 1.64.0 supports a persistent selected style.

## Root cause

Unknown — the reported behavior was not observed here.

The style path the reporter pointed at is real: pills are React Aria `ToggleButton`s, selected chrome is `&[data-selected]:not([data-disabled])` in `StyledPillsToggleButton`, and react-aria sets `"data-selected": isSelected || undefined` (attribute omitted when unselected). `st.segmented_control` uses the same data-attribute pattern.

If this later reproduces on another Safari/iOS version, the first fix to try is styling `[data-selected='true']` (or a class from the `isSelected` render prop) instead of a presence selector, in case Safari treats `data-selected` like a boolean HTML attribute.

## Classification

- **Type:** Bug report — not reproduced on the reported version in this environment
- **Status:** Cannot reproduce on 1.64.0 (Chromium, Playwright WebKit, Safari screenshot)
- **Areas:** frontend, `st.pills` / `ButtonGroup` / React Aria `ToggleButtonGroup`
- **Priority:** P3 — Safari-only visual mismatch with correct state, hard to reproduce; not scheduled until it can be shown on a specific Safari version
- **Fix complexity:** Small — if confirmed, tighten the selected CSS selector or drive selected chrome from `isSelected` rather than attribute presence
