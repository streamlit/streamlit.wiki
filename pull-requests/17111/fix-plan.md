# Fix plan: issue #17107

**Root cause:** `handleRKeySuppress` calls `e.key.toLowerCase()` without checking that `key` is a string.
**Approach:** Return early when `typeof e.key !== "string"`, matching the `GlobalHotkeys` guard in #17105.
**Complexity:** Simple
**Breaking changes:** No

## Alternatives considered

### Alternative 1: Coerce with `e.key ?? ""`
- **Approach:** ` (e.key ?? "").toLowerCase() === "r"`
- **Why not chosen:** Would treat a missing key as not-R (same outcome) but still
  enter matching. The GlobalHotkeys pattern is an explicit early return so
  non-string keys never enter the suppress path.

### Alternative 2: Optional chaining `e.key?.toLowerCase() === "r"`
- **Approach:** `undefined === "r"` is false, so no throw and no suppress
- **Why not chosen:** Less explicit than the established GlobalHotkeys guard, and
  slightly easier to miss when scanning for the same class of bug.

## Files to modify

### Frontend
- `frontend/lib/src/components/elements/Dialog/Dialog.tsx`
  - Function: `handleRKeySuppress`
  - Change: return early when `typeof e.key !== "string"` so a keyless
    `keydown` neither throws nor is treated as an R-key suppress (no
    `preventDefault` / `stopImmediatePropagation`).

Do not change `GlobalHotkeys` or `Multiselect.tsx`.

## Tests to add or update

### Frontend tests
- `frontend/lib/src/components/elements/Dialog/Dialog.test.tsx`
  - `ignores keydown events without a string key when dialog is non-dismissible`
    — dispatch a plain `Event("keydown")` with a non-dismissible dialog open;
    assert no listener error and that `preventDefault` /
    `stopImmediatePropagation` were not called.

### E2E tests
Not needed. This is a document-listener TypeError on a synthetic event; the
existing Dialog keyboard unit tests already cover the R-key suppress path.

## Edge cases

- Keyless `keydown` must not suppress the app rerun shortcut (do not
  `preventDefault` / `stopImmediatePropagation`).
- Normal `"r"` / `"R"` keydowns on a non-dismissible dialog still suppress.
- Typing R in inputs/textareas/selects is unchanged.
- Dismissible dialogs still do not attach this listener.

## Backward compatibility

No public API change. Real keyboard events always have a string `key`.
