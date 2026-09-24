# Fix plan: issue #17082

**Root cause:** `GlobalHotkeys` calls `toLowerCase` on `event.key` without checking it is a string.
**Approach:** Return early in both handlers when `typeof event.key !== "string"`. Do not preventDefault or stopPropagation, and do not treat the event as a shortcut.
**Complexity:** Simple
**Breaking changes:** No

## Alternatives considered

### Alternative 1: Coerce with `event.key ?? ""`
- **Approach:** `normalizeKey(event.key ?? "")`, matching `useRegisterShortcut.ts`. Empty string would not match `r` / `c` / `esc`, so no shortcut would fire.
- **Why not chosen:** Equivalent for shortcut matching, but a non-string (not just nullish) `key` would still throw. An early `typeof` return is the smallest change that matches the required behavior exactly: no throw, no shortcut, no preventDefault/stopPropagation.

### Alternative 2: Make `normalizeKey` accept unknown
- **Approach:** Return a sentinel for invalid values and have callers return early.
- **Why not chosen:** More surface area than a two-line guard in each handler. `normalizeKey` is also used for the configured `keyName` prop, which is always a string.

### Alternative 3: Also guard `Dialog.tsx`
- **Approach:** Fix the related unguarded `e.key.toLowerCase()` in `Dialog.tsx` in this PR.
- **Why not chosen:** Out of scope for #17082. Mention as a follow-up in the PR.

## Files to modify

### Frontend
- `frontend/app/src/components/GlobalHotkeys/GlobalHotkeys.tsx`
  - Component: `GlobalHotkeys`
  - Change: At the start of `handleKeyDown` and `handleKeyUp`, return if `typeof event.key !== "string"`.

## Tests to add or update

### Frontend tests
- `frontend/app/src/components/GlobalHotkeys/GlobalHotkeys.test.tsx`
  - Dispatch keyless `keydown` and `keyup` (`new Event(...)`), assert no throw and that neither shortcut callback runs.

### E2E tests
- Not needed. This is a document-listener TypeError covered cleanly by a frontend unit test. Existing tests already cover real keyboard shortcuts.

## Edge cases

- Empty-string `key` is a valid KeyboardEvent and still goes through matching; it cannot match `r`/`c`/`esc`.
- Real shortcuts continue to work; existing tests cover `r`, `c`, `esc`, modifiers, repeat, blur, and editable targets.
- Keyless events must not `preventDefault` or `stopPropagation`.

## Backward compatibility

No public API change. Spec-compliant keyboard events are unchanged. Only previously crashing synthetic events become no-ops.
