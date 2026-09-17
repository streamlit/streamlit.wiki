# Spec divergences: callable autocomplete for `st.text_input`

Verified against `specs/2026-09-17-text-input-suggestions/product-spec.md` and
`tech-spec.md` after implementation on `feature/text-input-suggestions`.

## Product contract (met)

- `autocomplete: str | Callable[[str], Sequence[str]] | None` overload; return type unchanged.
- 300ms debounce, independent of `live`; fetch on focus (including empty text).
- IME: no request while composing.
- Empty results close the list; no chevron; no match highlighting.
- Hover does not arm a row; only ↑/↓ arms; pointer selection is a click.
- Selection commits once via the existing commit path (not a synthetic Enter).
- Form: fill/stage, no submit. `Esc` closes the list only.
- Fail closed (empty list, no user-facing error).
- `type="password"` + callable raises. Native autofill token is `st-suggestions`.
- Worker-thread constraints: `st.session_state` raises; display commands already raise.

## Necessary implementation divergences

1. **Keyboard navigation is Streamlit-owned** (`armedKey` + capture-phase `keydown` on the
   real `<input>`). RAC `useComboBoxState.setFocusedKey` with controlled `selectedKey: null`
   closed the menu. React `onKeyDown` on RAC Input was swallowed. `useComboBox` still supplies
   combobox ARIA (`role`, `aria-expanded`, `aria-controls`); `aria-activedescendant` is driven
   from `armedKey`. Product keyboard contract is unchanged.

2. **`shouldFocusOnHover: false` is passed to `useListBox` / `useOption`**, not `useComboBox`.
   That option is not on `AriaComboBoxOptions` in the installed react-aria version.

3. **`shouldCloseOnBlur: false`** on `useComboBoxState` so portaling / `ariaHideOutside` does
   not look like a blur and close the list.

4. **No `Virtualizer` + `ListLayout`.** Results are capped at 50 server-side, so virtualizing
   the list is not needed for the v1 contract. Selectbox still virtualizes its (unbounded)
   static options. Visual styling is shared via `dropdownStyles.ts`.

5. **`DataframeSourceManager` skeleton is copied, not extracted.** Matches the implementation
   plan; the spec preferred factoring, but the stable `element_id` key is a load-bearing
   departure from dataframe's delta-path + fresh-id model.

6. **`ty` narrowing** uses `callable(autocomplete) and not isinstance(autocomplete, str)`
   because `str` is callable.

## QA follow-up (2026-09-17)

Fixed after QA (`work-tmp/text-input-suggestions-qa-report.md`):

1. **Dropdown positioning race** — register Floating UI's `setReference` on the input
   root via a callback ref (same pattern as Selectbox's `StyledGroup`), keep overlay
   `open` while focused, and `update()` in `useLayoutEffect` before paint. `menuTrigger`
   is `"manual"` so the list is not already open when the popover first mounts.
2. **Esc trapped after the list closes** — the capture-phase handler now swallows Esc
   only while `state.isOpen` and there are items, and Esc clears the suggestion list so
   a later Esc can dismiss `st.dialog`.
3. **Hover highlight** — spread `hoverProps` after `optionProps` so `data-hovered` is
   not overwritten; shared dropdown styles also honor `:hover` for the highlight pill
   without arming a row.

## Deferred / not in this PR
 `st_text_input_suggestions-open_dropdown` (darwin snapshots are gitignored;
  CI on linux writes it).
- Spec files themselves (`specs/2026-09-17-text-input-suggestions/`) stay on spec PR #17007.
- Selectbox/multiselect async options (other half of #7807).
- Registration generation to avoid one round trip of stale hints when the bound callable
  changes mid-flight (explicitly accepted in the tech spec).
