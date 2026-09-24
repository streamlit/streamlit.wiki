# Root cause: issue #17119

**Title:** Keyed persist_state=None remount can reset the UI while st.session_state[key] still holds the previous value
**Date:** 2026-09-24
**Issue:** https://github.com/streamlit/streamlit/issues/17119

## Summary

Unmount cleanup for a previously registered `persist_state=None` keyed widget drops the widget-id entry but does not put a default under the user key. A later `setdefault` (or leftover lookup) can leave `st.session_state[key]` at the previous value while the remounted frontend widget shows the element default.

## Affected components

- **API:** keyed widgets with `persist_state=None` (e.g. `st.text_input`)
- **Runtime:** `lib/streamlit/runtime/state/session_state.py` (`_remove_stale_widgets`, `register_widget`)

## Root cause

`_remove_stale_widgets` drops stale element ids from `_old_state`. Independent pre-registration user-key entries are left alone on purpose (#17093 / #17106). A widget that **did** register on a previous run typically has no such leftover: compaction stored the live value under the widget id only.

On the next run, `"key" not in st.session_state` is then true, so a script-level `setdefault(key, ...)` writes a new user-key value. The remounted widget UI initializes at the element default (`value_changed` is false when the resolved widget-id value is already the default, or the frontend remounts at default). `st.session_state[key]` still reads the re-seeded / leftover user-key value until a follow-up rerun overwrites it. That is the one-run #3512 mismatch.

A user key written while the widget had **never** registered is different: it already lives under the user key in `_old_state` before first mount, and remount should keep adopting it (#17106).

## Evidence

- **Code path:** `on_script_finished` → `_remove_stale_widgets` (drop widget id) → next run `setdefault` / `__getitem__` (user key) vs remounted widget default
- **Git history:** #17106 taught delayed first mount to adopt leftover user keys; it did not pin a default for already-registered unmounts
- **Triage comment accuracy:** N/A (new issue from QA on #17106)
- **AppTest:** backend widget return and `session_state[key]` both stay at `"input 2"` after A→B→A because `setdefault` re-seeds. Playwright UI is empty on the sibling-edit remount, matching the official e2e assertion.

## Confidence

**Level:** High
**What would increase confidence:** Playwright confirmation after the fix that both the input 2 field and printed `st.session_state.get("input2")` are empty on the remount run.
