# Root cause: issue #17107

**Title:** Dialog crashes on keydown events without a key
**Date:** 2026-09-24
**Issue:** https://github.com/streamlit/streamlit/issues/17107

## Summary

While a non-dismissible `st.dialog` is open, `Dialog.tsx` `handleRKeySuppress`
calls `e.key.toLowerCase()` on every capture-phase document `keydown`. A
synthetic `keydown` with no string `key` throws
`TypeError: Cannot read properties of undefined (reading 'toLowerCase')`.

## Affected components

- **API:** `st.dialog` in `lib/streamlit/elements/lib/dialog.py`
- **Frontend:** `frontend/lib/src/components/elements/Dialog/Dialog.tsx`
  (`handleRKeySuppress`)

## Root cause

`handleRKeySuppress` is attached to `document` with `capture=true` only while a
non-dismissible dialog is open, so the app-level R shortcut cannot rerun and
close the dialog. The handler assumes every event is a `KeyboardEvent` with a
string `key`:

```ts
if (isOpen && e.key.toLowerCase() === "r" && !element.dismissible) {
```

Real `KeyboardEvent`s always have a string `key`, so typing is fine. A plain
`Event("keydown")` (hosts, extensions, test harnesses) has `key === undefined`,
so `toLowerCase()` throws before the `"r"` comparison.

This is the same event class as #17082 (`GlobalHotkeys`), but a separate
listener. PR #17105 only guards `GlobalHotkeys`.

## Evidence

- **Code path:** `st.dialog(dismissible=False)` → `Dialog` mounts capture-phase
  `keydown` listener → `handleRKeySuppress` → `e.key.toLowerCase()` throws
- **Git history:** `e.key.toLowerCase()` has been in this handler since
  `8c8199f498b` (non-dismissible dialog, #9504). Capture-phase
  `stopImmediatePropagation` was added in #16655 / #16511 alongside
  `GlobalHotkeys`.
- **Triage comment accuracy:** None posted. Issue description matches the code.

## Confidence

**Level:** High
**What would increase confidence:** A failing unit test that dispatches a
keyless `keydown` with a non-dismissible dialog open.
