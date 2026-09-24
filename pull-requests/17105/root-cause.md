# Root cause: issue #17082

**Title:** GlobalHotkeys crashes on keydown/keyup events without a key
**Date:** 2026-09-24
**Issue:** https://github.com/streamlit/streamlit/issues/17082

## Summary

`GlobalHotkeys` document listeners call `normalizeKey(event.key)` immediately. `normalizeKey` does `key.toLowerCase()`, so a synthetic `keydown`/`keyup` with no string `key` throws `TypeError: Cannot read properties of undefined (reading 'toLowerCase')`.

## Affected components

- **API:** App-level `r` / `c` / `esc` shortcuts (not a public `st.*` command)
- **Frontend:** `frontend/app/src/components/GlobalHotkeys/GlobalHotkeys.tsx`

## Root cause

`handleKeyDown` and `handleKeyUp` assume every dispatched event is a spec-compliant `KeyboardEvent` with a string `key`. TypeScript types the listener as `KeyboardEvent`, but `document.addEventListener("keydown", ...)` also receives plain `Event` objects.

A spec-compliant `KeyboardEvent` always has a string `key` (empty string if unspecified), so normal typing is fine. Chrome/Edge autofill and similar hosts dispatch synthetic `keydown` with no `key`. The issue's `new Event("keydown")` stands in for that class of event.

`normalizeKey` then calls `undefined.toLowerCase()` and the error is uncaught on a document listener installed for every app.

## Evidence

- **Code path:** `document` `keydown`/`keyup` → `handleKeyDown`/`handleKeyUp` → `normalizeKey(event.key)` → `key.toLowerCase()` throws
- **Git history:** Introduced in `50a7e8c4a161dad3b2c88e4631d201c994428233` ([chore] Replace several frontend deps with in-house code (#16655)), first released in 1.63.0. 1.62.0 does not throw.
- **Triage comment accuracy:** Confirmed — unguarded `normalizeKey(event.key)`, synthetic events without `key`, widget shortcut code uses `event.key ?? ""`, `Dialog.tsx` has a related unguarded `e.key.toLowerCase()`.
- **Reproduction:** Confirmed on 1.63.0 and 1.64.0; still present on develop. Repro: https://issues.streamlit.app/?issue=gh-17082

## Confidence

**Level:** High
**What would increase confidence:** None needed; the throw site and repro are unambiguous.
