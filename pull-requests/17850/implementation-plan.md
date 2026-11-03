# Plan: `icon` parameter for `st.selectbox` (issue [#17840](https://github.com/streamlit/streamlit/issues/17840))

Implementation plan for PR [#17850](https://github.com/streamlit/streamlit/pull/17850). File paths and
line numbers refer to the `develop` branch at the time of planning.

## 1. Requirements (from the issue)

- New keyword-only parameter `icon: str | None = None` on `st.selectbox`.
- Accepts a single-character emoji, `":material/icon_name:"`, or `"spinner"`.
  Validated with `validate_icon_or_emoji` (`lib/streamlit/string_util.py:97`).
  Documented with the same docstring body as `st.text_input` / `st.number_input`.
- The icon renders at the start of the input field, before the selected value or
  placeholder. It stays visible while the user types a filter query, with
  `accept_new_options=True`, and when the widget is disabled.
- Size, spacing, and color match the start icon of `st.text_input` /
  `st.number_input` (`StyledStartEnhancer`), so the three widgets line up when
  stacked.
- `icon` is part of the widget ID only when no `key` is set.
- Scope: `st.selectbox` only. Multiselect, date_input, and time_input are out of scope.

## 2. Existing patterns

### Original PRs

- `085c6702ca` "Add `icon` to `st.text_input` (#10761)" and `f57ac726cf` "Add `icon`
  to `st.number_input` (#10711)". Both touched the same files: the proto (+1 field),
  the backend module (overloads, impl, docstring, ID kwarg, proto assignment), the
  Python unit test (emoji + material), the widget `.tsx` + its `.test.tsx` (emoji +
  material via `stIconEmoji` / `stIconMaterial` test IDs), the e2e app + test (2
  themed snapshots: `-emoji_icon`, `-material_icon`), and 12 PNG baselines each.
  Neither PR touched typing tests or AppTest. Typing tests were added later
  (`lib/tests/streamlit/typing/text_input_types.py:127-132`,
  `number_input_types.py:123`).

### Backend

- `text_widgets.py`: `icon` sits right after `label_visibility` in every signature
  (`:282`, `:311`, `:340`, internal `:769`). Docstring `:525-546`. ID kwarg
  `icon=icon` at `:825`; `key_as_main_identity={"max_chars", "validate"}` (`:815`).
  Proto assignment `if icon is not None: text_input_proto.icon = validate_icon_or_emoji(icon)` (`:876-877`).
  Agent props `icon=icon` (`:949`).
- `number_input.py`: same position after `label_visibility` (`:371`). Docstring
  `:531-549` is the generic version to copy, because text_input's mentions
  `type`-derived defaults. ID kwarg `icon=icon` (`:713`) with
  `key_as_main_identity=True` (`:703`). Proto `:882-883`. Agent props `icon=icon` (`:976`).
- `compute_and_register_element_id` (`lib/streamlit/elements/lib/utils.py:238-318`):
  with a set for `key_as_main_identity` and a user key, only the kwargs named in the set
  are hashed. So passing `icon=icon` without adding it to selectbox's
  `{"accept_new_options"}` set hashes it for unkeyed widgets only, which is what the
  issue asks for.
- `validate_icon_or_emoji` returns `""` for `None` or whitespace and `"spinner"` as-is.
  It raises `StreamlitAPIException` with error IDs `invalid-material-icon`,
  `invalid-emoji-shortcode`, `invalid-icon` (ASCII text), `invalid-emoji`, or
  `invalid-image` (URL), and `StreamlitInvalidParameterTypeError` for non-str values.
- Agent API: every parameter must be reported or listed in
  `lib/tests/streamlit/elements/lib/agent_spec_coverage_test.py` `_OMITTED`. Every
  widget with `icon` reports it (text_input, number_input, buttons, headings), so
  selectbox should report it too. Button and heading use `icon=proto.icon or None`
  (`button.py:158`, `heading.py:229`). Unset `None` props are dropped, so the
  agent-routes golden (`lib/tests/streamlit/web/server/starlette/starlette_agent_routes_test.py:1058`)
  doesn't change.

### Current `st.selectbox`

- `lib/streamlit/elements/widgets/selectbox.py`: 7 overloads (`:176`, `:200`, `:224`,
  `:248`, `:272`, `:301`, `:325`), the public impl `:350-371`, the docstring
  (`label_visibility` `:513-517`, then `accept_new_options` `:519`), the call into
  `_selectbox` `:664-684`, and `_selectbox` itself `:686-707`. Inside `_selectbox`:
  ID computation `:752-771` with `key_as_main_identity={"accept_new_options"}` (`:760`),
  proto fill `:777-801`, and agent props `:863-890`. Import:
  `from streamlit.string_util import to_help_str` (`:71`).
- Internal callers: none. `_selectbox` is only called from `selectbox`, and
  `mutable_tab_container.py` only uses it in a docstring. Column config's
  SelectboxColumn is glide-data-grid and unrelated. Runtime/web code doesn't serialize
  selectbox proto fields one by one, because agent snapshots are built from
  `agent_props`. Nothing else needs to forward `icon`.
- Proto `proto/streamlit/proto/Selectbox.proto`: the last field is
  `bool required = 17; // Next: 18`, and `reserved 7`. The new field is
  `string icon = 18;`.

### Frontend

- TextInput: `TextInput.tsx:774-784`. `StyledInputRoot $hasIcon` adds
  `paddingLeft: sm` (`TextInput/styled-components.tsx:64`). `StyledStartEnhancer`
  (`:110-124`) has `display:flex; alignItems:center; minWidth: iconSizes.base;
  flexShrink:0`, and its color is `fadedText60` for Material icons and `inherit` for
  emoji. The input itself always has `paddingLeft: md` (`:92`). Disabled doesn't
  change the icon color.
- NumberInput: `NumberInput.tsx:599-608`. Its `StyledStartEnhancer`
  (`NumberInput/styled-components.ts:125-140`) carries `paddingLeft: sm` itself, and
  the input `paddingLeft` is `md`.
- In both widgets the geometry is: inner border edge, 8px (`sm`), a 16px icon
  (`iconSizes.base`), 12px (`md`), then the text, so the text starts at 36px.
- `DynamicIcon` (`shared/Icon/DynamicIcon.tsx:200`) renders emoji, Material, or
  spinner icons, all `aria-hidden="true"` (`Icon.tsx:73,105`). `isMaterialIcon` is
  at `:51`. The `data-testid` passed to `DynamicIcon` is spread onto its wrapper
  span, as in `stTextInputIcon`.
- Widget wrapper `widgets/Selectbox/Selectbox.tsx:86-98` destructures the proto and
  renders `<UISelectbox …>` at `:193-208`.
- Shared `shared/Dropdown/Selectbox.tsx` (React Aria `ComboBox`): `Props` at `:85-104`
  and the render at `:748-787`. Inside `<StyledGroup ref={setReference}>` (an RAC
  `Group` that is the visual box and the Floating UI reference), the children are
  `StyledInput` (RAC `Input`), the optional `StyledErrorIcon`, the optional
  `StyledClearButton`, and `StyledOpenButton` (the chevron). Clicking the input opens
  the dropdown through `onPointerDown={handleInputPointerDown}` (`:546-549`) because
  `menuTrigger="manual"`. The group itself has no click handler.
- `Selectbox.styled.ts`: `StyledGroup` (`:52-80`) is `display:flex;
  alignItems:stretch; overflow:hidden`, with a fixed height and no `position`.
  `StyledInput` (`:101-127`) has `padding: sm` on all sides, so the selectbox text
  starts at 8px today, unlike text_input's 12px. Disabled is styled through
  `[data-disabled]` on the input and buttons.
- Who uses the shared UI Selectbox: it's exported as `UISelectbox` from
  `frontend/lib/src/index.ts:84`. In this repo only `widgets/Selectbox/Selectbox.tsx`
  uses it (`frontend/app/src` doesn't). Because the export is public, the new prop
  must be optional.

### AppTest

- `lib/streamlit/testing/v1/element_tree.py:2753` `Selectbox` declares
  `label/options/help/form_id`. Other proto fields resolve through `Element.__getattr__`
  (`:446`). That's how `at.selectbox[0].required` works today
  (`selectbox_test.py:496`), and text_input and number_input expose `icon` the same
  way. No AppTest code change is needed; add a test that asserts it.

### Specs and docs

- `specs/` has no icon or selectbox-icon spec. `2026-03-25-selectbox-filter-mode` is
  unrelated. The approved spec is issue #17840.
- `wiki/new-feature-guide.md` gives the order: proto, backend, Python tests, frontend,
  vitest, e2e, `make autofix`, `make check`, then embedded skills. The embedded skills
  don't need an update: `lib/streamlit/.agents/skills/AGENTS.md` says niche params
  should be found through the API reference, and none of the inputs' `icon` params
  are mentioned there today.

## 3. Files to modify

| File | Change | Reason |
| --- | --- | --- |
| `proto/streamlit/proto/Selectbox.proto` | Add `string icon = 18;`, bump `// Next: 19` | Wire field |
| `lib/streamlit/elements/widgets/selectbox.py` | `icon` param in 7 overloads, the impl, and `_selectbox`; docstring; forward it; ID kwarg; validate and set proto; agent props; import `validate_icon_or_emoji` | Element's own module |
| `frontend/lib/src/components/widgets/Selectbox/Selectbox.tsx` | Destructure `icon` and pass `icon={icon}` to `UISelectbox` | Proto → UI wiring |
| `frontend/lib/src/components/shared/Dropdown/Selectbox.tsx` | Optional `icon?: string` prop and render the icon in `StyledGroup` | See the note below |
| `frontend/lib/src/components/shared/Dropdown/Selectbox.styled.ts` | New `StyledStartEnhancer`, `position: relative` on `StyledGroup`, `$hasIcon` on `StyledInput` | Same |
| `lib/tests/streamlit/elements/selectbox_test.py` | Proto, validation, ID, and AppTest tests | |
| `lib/tests/streamlit/typing/selectbox_types.py` | `assert_type` cases with `icon` | Public API typing |
| `frontend/lib/src/components/shared/Dropdown/Selectbox.test.tsx` | Icon render tests | |
| `frontend/lib/src/components/widgets/Selectbox/Selectbox.test.tsx` | Proto pass-through test | |
| `e2e_playwright/st_selectbox.py` / `st_selectbox_test.py` | New cases at the end of the script, bump `NUM_SELECTBOXES`, snapshots plus an interaction test | |

Note on shared code: `shared/Dropdown/Selectbox.tsx` and `Selectbox.styled.ts` are
the selectbox's own rendering layer, not cross-element shared code. The folder name is
historical, and only the selectbox widget imports these files (Multiselect has its own
component). So the icon rendering belongs there; the widget wrapper only maps the
proto. No other shared code is touched: render tree, `ElementNodeRenderer`, `Block`,
and `WidgetStateManager` are unchanged. `element_mocks.py` doesn't need a change, and
AppTest needs no code.

Not shared on purpose: `StyledStartEnhancer` already exists twice
(TextInput, NumberInput), with different padding in each. The selectbox version needs
absolute positioning (see 5.1), so a third local styled component is simpler than
extracting a shared one. Consolidating the existing two is out of scope.

## 4. Implementation steps

1. **Proto**: add the field (with a one-line comment: "Emoji, Material icon, or
   'spinner' shown at the start of the input; empty means no icon.") and run
   `make protobuf`. On this machine, regenerate the Python protos with grpcio-tools
   1.78.0 and the mypy plugin if Homebrew protoc 35.1 breaks the import (see memory
   `local-node-and-protoc-quirks`).
2. **Backend** (`selectbox.py`):
   - Add `icon: str | None = None,` directly after `label_visibility` in all 7
     overloads, the impl, and `_selectbox`. This is the same position as in
     text_input and number_input. It's keyword-only, so the order is cosmetic.
   - Docstring: insert `icon : str or None` between `label_visibility` and
     `accept_new_options`. Copy the body of number_input's entry
     (`number_input.py:531-549`): "An optional emoji or icon to display within the
     input field to the left of the value. If ``icon`` is ``None`` (default), no icon
     is displayed. If ``icon`` is a string, the following options are valid: …"
     (emoji, Material, spinner bullets). The type line is `str or None`, which most
     docstrings in the codebase use; text_input and number_input use the older
     `str, None`.
   - Forward `icon=icon` in the `self._selectbox(...)` call (`:664-684`).
   - In `compute_and_register_element_id` (`:752`), add `icon=icon`. Don't add it to
     `key_as_main_identity`, and extend the inline comment to say that `icon`, like
     `required`, is hashed only for unkeyed widgets.
   - After the proto fill, add
     `if icon is not None: selectbox_proto.icon = validate_icon_or_emoji(icon)`
     (number_input pattern), and add `validate_icon_or_emoji` to the `string_util`
     import.
   - Agent props: add `icon=selectbox_proto.icon or None` after `placeholder`. This
     reports the validated value the browser receives, and drops the empty case.
3. **Frontend, shared UI** (`shared/Dropdown/Selectbox.tsx` + `.styled.ts`):
   - Props: `/** Emoji, `:material/name:`, or `"spinner"` shown at the start of the input. */ icon?: string`.
   - Styled:
     - `StyledGroup` gets `position: "relative"`.
     - New `StyledStartEnhancer<{ $isMaterialIcon: boolean }>`:
       `position: absolute; top: 0; bottom: 0; left: theme.spacing.sm; display: flex;
       alignItems: center; minWidth: theme.iconSizes.base; pointerEvents: "none";
       color: $isMaterialIcon ? theme.colors.fadedText60 : "inherit"`.
     - `StyledInput` gets `$hasIcon?: boolean`, which adds
       `paddingLeft: calc(${sm} + ${iconSizes.base} + ${md})` after the `padding`
       shorthand. The text then starts at 36px, as in text_input and number_input.
       `shouldForwardProp` already strips `$` props.
   - Render inside `<StyledGroup>`, before `<StyledInput>`:
     `{!isNullOrEmptyString(icon) && (<StyledStartEnhancer $isMaterialIcon={isMaterialIcon(icon)}><DynamicIcon data-testid="stSelectboxIcon" iconValue={icon} size="base" /></StyledStartEnhancer>)}`,
     and pass `$hasIcon={!isNullOrEmptyString(icon)}` to `StyledInput`. The icon
     doesn't depend on `inputValue`, `filterActive`, or `selectDisabled`, so it stays
     visible while typing, with new options, and when disabled.
4. **Frontend widget** (`widgets/Selectbox/Selectbox.tsx`): add `icon` to the
   destructure and pass `icon={icon}`.
5. **Tests**: see section 6.
6. Run `make autofix` and `make check`. Also run `make frontend-knip` by hand, and
   `make run-e2e-test st_selectbox_test.py` (missing snapshots are expected; use the
   `update-snapshots` PR label).

## 5. Key decisions and trade-offs

1. **Where the icon sits inside the React Aria ComboBox.** The recommendation is an
   absolutely positioned, `pointer-events: none` overlay inside `StyledGroup`, placed
   over a widened left padding of the input.
   - Why: a click anywhere on the field's value area should open the dropdown, and that
     only happens through the input's `onPointerDown`, since the RAC `Group` has no
     click handler. With `pointer-events: none`, clicks on the icon land on the real
     input. RAC's pointer, focus, and open lifecycle is then identical to clicking the
     value, with no extra handlers or refs. Previous RAC fixes show that lifecycle is
     fragile (for example, Chromium closing the combobox on synthetic pointer
     sequences). The cursor over the icon also matches the input (`text` or
     `not-allowed`).
   - Alternative: a flex sibling before the input, which mirrors text_input's DOM
     exactly. It's simpler, but clicking the icon would do nothing, unlike the rest of
     the field. text_input and number_input have the same dead zone, but there it
     costs less because the input isn't a picker. Fixing it would need a forwarding
     pointer handler and an input ref, which is more code and more risk than the
     overlay.
   - Small cost of the overlay: an emoji wider than 1rem eats into the 12px gap
     instead of pushing the text right. That's acceptable at `size="base"`.
2. **Padding.** Without an icon, the selectbox keeps its current `padding: sm` (8px),
   so no existing snapshot moves. With an icon, only the left padding widens to
   `sm + iconSizes.base + md` (36px), so the icon x-position (8px) and the text start
   (36px) match text_input and number_input exactly. A visual check of the three
   stacked is in the e2e tests.
3. **Widget ID.** `icon` is passed to `compute_and_register_element_id` but not added
   to `key_as_main_identity`. Changing the icon resets an unkeyed widget, but not a
   keyed one, the same as text_input and number_input. That's correct: an icon can't
   make a stored selection invalid.
4. **Parameter and docstring position.** Directly after `label_visibility`, the same as
   both sibling inputs. The parameter is keyword-only, so there's no compatibility risk.
5. **Optional prop on the exported `UISelectbox`.** It's optional (`icon?: string`) so
   that external consumers of the `@streamlit/lib` export keep compiling, and the
   default renders nothing.
6. **Disabled styling.** The icon color stays the same when disabled, as in text_input
   and number_input. Only the value or placeholder fades. The `required` error icon,
   clear button, and chevron are unaffected because they sit on the right.
7. **Agent props.** Report `icon` (with `selectbox_proto.icon or None`). Every widget
   with an icon reports it, so selectbox doesn't need an entry in `_OMITTED`.
8. **AppTest.** No code change. Proto fallthrough exposes `.icon`, as it already does
   for text_input and number_input; a test locks it in.

## 6. Test strategy

### Python unit tests (`lib/tests/streamlit/elements/selectbox_test.py`, `SelectboxTest`)

- `test_just_label`: add `assert c.icon == ""` to cover the default.
- A parameterized `test_icon`: `"👤"`, `":material/public:"`, and `"spinner"` each set
  `c.icon` to the same value.
- `test_invalid_icon_raises`: `icon=":material/not_a_real_icon:"` (or plain ASCII
  `"globe"`) raises `StreamlitAPIException`. This is the negative case.
- `test_stable_id_with_key`: add different `icon` values to the two calls; the ID must
  stay equal.
- A new `test_icon_changes_widget_id_only_without_key`, parameterized
  unkeyed/keyed. Use the `test_required_changes_widget_id_only_without_key` pattern
  (`:87-109`).
- `test_selectbox_icon_is_exposed_in_app_test`: `at.selectbox[0].icon == ":material/public:"`,
  and a selectbox without an icon returns `""`.
- The agent coverage test passes automatically once `icon` is reported. Optionally,
  assert `icon` in a selectbox's agent JSON if a nearby test already inspects selectbox
  agent props (none does today, so skip).

### Typing tests (`lib/tests/streamlit/typing/selectbox_types.py`)

- `assert_type(selectbox("foo", ["a", "b"], icon=":material/public:"), str)`
- `assert_type(selectbox("foo", ["a", "b"], icon=None), str)`
- `assert_type(selectbox("foo", ["a", "b"], index=None, icon="👤"), str | None)`
- `assert_type(selectbox("foo", [1, 2], accept_new_options=True, icon="👤"), int | str)`
- Add `icon=":material/public:"` to the "Common parameters combined" call.

### Frontend unit tests

- `shared/Dropdown/Selectbox.test.tsx`:
  - No icon by default: `queryByTestId("stSelectboxIcon")` is not in the document.
  - `it.each` over emoji and Material: `stSelectboxIcon` is visible, and
    `stIconEmoji` / `stIconMaterial` has the expected text.
  - The icon stays visible after typing a filter query with `acceptNewOptions: true`
    (`user.type(combobox, "zz")`, "Add: zz" shown), and when `disabled: true`.
    Negative: only one icon is rendered (`getAllByTestId` length 1).
  - Clicks passing through the icon can't be tested in JSDOM (user-event refuses
    `pointer-events: none` targets), so that's left to E2E.
- `widgets/Selectbox/Selectbox.test.tsx`: `getProps({ icon: ":material/public:" })`
  renders `stSelectboxIcon`, and the default `getProps()` doesn't.

### E2E (`e2e_playwright/st_selectbox.py` + `_test.py`)

New cases go at the end of the script, after the sidebar block, so existing snapshots
don't shift:

```python
# --- icon parameter ---
st.selectbox("selectbox 27 (material icon)", options, icon=":material/public:")
v28 = st.selectbox(
    "selectbox 28 (emoji icon, accept new options)",
    options,
    index=None,
    icon="👤",
    placeholder="Pick someone",
    accept_new_options=True,
)
st.write("value 28:", v28)
st.selectbox("selectbox 29 (icon, disabled)", options, icon=":material/lock:", disabled=True)
with st.container(key="icon_alignment"):
    st.text_input("aligned text input", "male", icon=":material/person:")
    st.number_input("aligned number input", value=1, icon=":material/tag:")
    st.selectbox("aligned selectbox", options, icon=":material/person:")
```

- Bump `NUM_SELECTBOXES` from 35 to 39 (four new selectboxes, including the aligned
  one).
- Labels were checked against the existing `filter(has_text=...)` lookups: there's no
  substring collision. The highest existing number is 26, and every lookup includes
  its parenthetical.
- Themed snapshots in `test_selectbox_widget_rendering`:
  `st_selectbox-material_icon`, `st_selectbox-emoji_icon_placeholder`, and
  `st_selectbox-icon_disabled`, which covers "visible when disabled".
- New `test_selectbox_icon_interactions(app, assert_snapshot)`:
  - Snapshot `get_element_by_key(app, "icon_alignment")` as
    `st_selectbox-icon_alignment`, light theme only. This is the stacked-alignment
    check.
  - On selectbox 28, the icon is visible. Click the icon's bounding-box center with
    `app.mouse.click(...)`, then expect `stSelectboxVirtualDropdown` to be visible,
    which proves the click passes through.
  - Type `Zed` with `keyboard.type`. The icon stays visible, and the option
    `Add: Zed` shows.
  - Press Enter: `expect_markdown(app, "value 28: Zed")`, and the icon still has
    `to_have_count(1)`.
  - Negative: `get_selectbox(app, "selectbox 1 (default)").get_by_test_id("stSelectboxIcon")`
    has `to_have_count(0)`.
- New baselines: 3 themed snapshots × 6 browser/theme combinations = 18 PNGs, plus 3
  for the alignment snapshot, so 21 in total. Generate them through the
  `update-snapshots` label; never hand-edit them.

## 7. Risks and open points

- **Spec gate.** No spec exists under `specs/`, and the issue has no approval label.
  Per memory (`ai-review-blocks-new-api-without-spec`), the AI review may return
  CHANGES_REQUESTED or `do-not-merge` for a new public param. The PR body should link
  #17840 as the maintainer-written spec and state the approval. If it's still blocked,
  a maintainer needs to record approval; don't loop the review.
- **Proto regeneration** on this machine (Homebrew protoc 35.1) and node 24 for the
  frontend make targets. See memory `local-node-and-protoc-quirks`.
- **Mobile `readOnly` path** (`inputReadOnly`) and `filter_mode=None` (`inputMode="none"`)
  are unaffected, because clicks still reach the input. Worth one manual check with
  `make debug`.
- **Baseline text offset.** Without an icon, the selectbox text starts at 8px and
  text_input's at 12px. That pre-existing difference is intentionally left alone, so
  only icon-bearing selectboxes match the input geometry exactly.
