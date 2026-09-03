# Spec divergences: #8686 button help tooltip delay

**Issue:** https://github.com/streamlit/streamlit/issues/8686
**Branch:** `lukasmasuch/default-delay-8686`

## Intentional divergences

1. **No public `tooltip_delay` parameter.** The issue asked for a per-widget delay (0 = immediate). This implementation uses a fixed 500ms hover delay on `BaseButtonTooltip` instead, per the explicit product override: add a reasonable default delay and do not add a new parameter.

2. **No tooltip placement parameter.** The issue suggested an optional above/below/left/right control. Out of scope for this papercut.

3. **Applies to all `BaseButtonTooltip` consumers, not only `st.button`.** Same wrapper is used by download/link/page_link, form submit, popover, menu button, and markdown badges. Help-icon tooltips stay at the global 200ms default.

4. **Keyboard/focus still opens immediately.** The issue is pointer hover covering nearby widgets. Existing `Tooltip` focus behavior is unchanged.

## Requirements met

- Hovering a button with `help=` does not show the tooltip immediately.
- The tooltip appears after 500ms of continuous hover (matches `ChatFileUploadButton`).
- Leaving the pointer before the delay elapses cancels the tooltip (existing `useTooltipTriggerState` behavior).
