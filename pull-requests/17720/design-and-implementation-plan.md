# `st.radio(type="cards")` — design doc and implementation plan

Issue: [#16495](https://github.com/streamlit/streamlit/issues/16495) (related: #2325, #7184, #11959, #12255, #16481)

Status: implemented in [#17720](https://github.com/streamlit/streamlit/pull/17720). Sections 1–9 are the original design and plan. §10 records what changed after QA and review (content-width horizontal layout, links inside cards, and the dot moving to the top-right corner).

---

## 1. Requirements summary

- Add a `type` parameter to `st.radio` with a `"cards"` variant. Each option renders as a
  bordered, selectable card; the selected card is highlighted. `"default"` keeps today's
  radio-button list.
- **Only the presentation changes.** Value, return type, session state, callbacks,
  `on_change="ignore"`, `bind`, `persist_state`, forms, fragments, keyboard navigation and
  the agent API stay the same.
- All existing params keep working: `captions` (the description line inside each card),
  `horizontal` (row of cards), `format_func`, `index=None`, `disabled`, `width`,
  `label_visibility`, `help`, markdown in labels and captions.
- The design must feel native to Streamlit (theme tokens only, light/dark/custom themes)
  and look modern. The whole card is the click target and is touch-friendly.
- Reference designs: Tremor Radio Card Group, Tailwind Plus card radio groups, the
  streamlit-extras Card Selector.

---

## 2. Design research

### 2.1 Reference libraries

| Library | Card base | Selected state | Indicator | Hover / focus / disabled | Typography | Group layout |
|---|---|---|---|---|---|---|
| **Tremor** RadioCardGroup (Radix primitive) | `rounded-md border p-4 shadow-xs`, gray-300 border, white bg | Only `border-blue-500`. No tint, no ring | Dot (blue filled circle with a white center), **leading**, `mt-1` to align with the title | No hover. Focus uses a shared ring utility. Disabled: gray-100 border, gray-50 bg, no shadow | Title `text-sm` (no weight). Desc `text-xs text-gray-500 mt-1` | `grid gap-2`. `grid-cols-1 md:grid-cols-2` for responsive |
| **Radix Themes** RadioCards | 1px surface border, `radius-3`, padding 16px x / 14px y (size 2) | **2px accent outline** on `::after` with `outline-offset:-1px`, so no layout shift. No tint | **None** | Hover shadow only when unchecked. Focus: 2px focus outline (checked+focus adds a focus tint). Disabled: gray text, gray-a2 bg, gray outline | Docs examples use a bold title + regular second line | `grid`, default `repeat(auto-fit, minmax(160px, 1fr))`, gap 16px |
| **Mantine** Radio.Card (`role="radio"`) | `padding: md` (16px), default border and radius | Only `border-color: primary-filled` | `Radio.Indicator` (dot), **leading**, `align="flex-start"` | Hover: gray-0 bg (dark-6 in dark mode) | Bold title. Desc `xs`, dimmed, `margin-top: 8px` | `Stack gap="xs"` (10px) |
| **Chakra v3** RadioCard | 1px border, radius `l2`, `padding: 4` (md) | Default `outline` variant: primary border **plus `inset 0 0 0 1px`** (2px look, no shift). `surface` variant: subtle tint + muted border | Radiomark. `indicatorPlacement` defaults to **end**; also `start`, `inside`, or hidden | Focus: bg tint. Disabled: `opacity 0.5` | Title `medium`. Desc `sm`, `opacity 0.64` | Horizontal orientation by default |
| **shadcn/ui** Choice Card (FieldLabel wraps Field) | `rounded-md border p-4`; the whole card is a `<label>` | `border-primary bg-primary/5` (dark: `/10`) | RadioGroupItem dot, **trailing**, top-aligned | Item ring on focus-visible. Disabled `opacity-50` | Title `text-sm font-medium`. Desc `text-sm text-muted-foreground` | Vertical stack, `max-w-md` |
| **Tailwind Plus** "Cards" (paywalled; from memory, unverified) | `rounded-lg border border-gray-300 bg-white p-4` | `outline-2 -outline-offset-2 outline-indigo-600` (older: `ring-2`) | Check-circle icon top-right, shown only when selected | `outline-3` on focus-visible. Disabled: gray bg, low opacity | Title `text-sm font-medium`. Desc `text-sm text-gray-500` | `grid-cols-1 sm:grid-cols-3 gap-4` |
| **Vercel Geist** Choicebox | Not documented | Highlighted border plus a corner dot/check. *"Color is not the selection signal"* | Dot (single) / check (multi), in the corner | Whole tile focusable. Avoid nested links/buttons. Faded when disabled, with a tooltip explaining why | Title-case title + one-sentence description | 4–6 tiles max. Side-by-side examples |
| **streamlit-extras** card_selector | 1.5px border, base radius, 16px padding | Primary border + 8% primary tint + 1px primary ring | None (the icon recolors) | Hover: 50% primary border + 4% tint | Title 0.875rem/600. Desc 0.8125rem at 65% | `flex-wrap`, `flex: 1 1 0`, min 120px / max 280px, gap 10px |

**Takeaways**

1. **The whole card is the click target** in every library: a `<label>`, a `<button role=radio>`, or a Radix item.
2. **Base:** a 1px neutral border, about 16px padding (sometimes less vertically), and the default radius.
3. **Selected:** the border always turns the accent color. Some add a light accent tint (shadcn, extras), others a 2px effect without layout shift (Radix outline, Chakra inset shadow, Tailwind outline).
4. **Indicator:** most libraries keep a radio dot (Tremor, Mantine, Chakra, shadcn, Geist). Geist states the reason: color alone is not a selection signal (WCAG 1.4.1). A check icon (Tailwind) reads as multi-select.
5. **Typography:** a medium or semibold title over a smaller or dimmed description.
6. **Horizontal layout:** equal-width grid columns with a minimum width that wrap responsively (Radix `auto-fit minmax(160px, 1fr)`, Tailwind `sm:grid-cols-3`).

### 2.2 How Streamlit styles related things (tokens to reuse)

| Pattern | Tokens | Ref |
|---|---|---|
| Bordered container / form / metric | `border: ${sizes.borderWidth} solid ${colors.borderColor}`, `radii.default`, `padding: calc(${spacing.lg} - ${sizes.borderWidth})` | `frontend/lib/src/components/core/Block/styled-components.ts:232-234, 336-339`; `elements/Metric/styled-components.ts:37-47`; `widgets/Form/styled-components.ts:31-34` |
| Pills / segmented selected | bg `transparentize(primary, 0.9)`, border `primary`, text `primary`. Selected+hover → `transparentize(primary, 0.8)`. Disabled+selected → border `borderColor`, bg `fadedText05`, text `fadedText40` | `shared/BaseButton/styled-components.ts:732-760` (RAC ToggleButton), `:308-327` |
| Toggle-button base (RAC) | border `borderColor`, bg `bgColor`, hover/focus-visible bg `darkenedBgMix15`, focus-visible `boxShadow: shadows.focusRing`, disabled bg `transparent` + `fadedText40` + `not-allowed` | `shared/BaseButton/styled-components.ts:689-731` |
| Buttons | focus-visible = hover style + `shadows.focusRing`. Secondary hover `darkenedBgMix15`, active `darkenedBgMix25` | `shared/BaseButton/styled-components.ts:105-176` |
| Radio indicator | outer 1rem (`sizes.checkbox`): unselected `bgColor` + `borderColor` stroke, hover `darkenedBgMix15`, selected `primary` fill with a 37.5% white dot, disabled `borderColor` disk | `shared/Radio/styled-components.tsx:148-222` |
| Checkbox / radio row focus | label row bg `darkenedBgMix25` on `[data-focus-visible]` | `widgets/Checkbox/styled-components.tsx:126-128`; `shared/Radio/styled-components.tsx:105-107` |
| Focus ring | `focusRing = 0 0 0 0.2rem transparentize(primary, 0.5)` | `theme/getShadows.ts:74` |
| Colors | `borderColor = fadedText10` (translucent body text, adapts to dark mode); `darkenedBgMix15` (hover); `fadedText05/40` | `theme/getColors.ts:47, 92` |
| Radii | `radii.default = 0.5rem`. `baseRadius` scales sm/md2/xl/xxl. `buttonRadius` overrides `radii.button` only | `theme/primitives/radii.ts`; `theme/utils.ts:1022-1068` |
| Spacing | `threeXS 2px, twoXS 4px, xs 6px, sm 8px, md 12px, lg 16px, xl 20px` | `theme/primitives/spacing.ts` |
| Type | Labels and captions `fontSizes.sm` (14px). Captions `opacities.secondary` (0.6). `fontWeights.semiBold = baseFontWeight + 100` (theme-relative). Source Sans is a variable font, so 500 renders | `shared/StreamlitMarkdown/styled-components.ts:216-229`; `theme/primitives/typography.ts:62`; `theme/utils.ts:714-717`; `app/src/assets/css/fonts.css:45-53` |
| Mobile stacking | `st.columns` stack at `breakpoints.columns` (640px) | `core/Block/styled-components.ts:202-206` |
| Width mode in widget | `shouldWidthStretch(widthConfig)` (stretch or pixel); `widthConfig` already reaches every widget via `widgetProps` | `core/Layout/utils.ts:42-48`; `core/Block/ElementNodeRenderer.tsx:242-250`; `widgets/ButtonGroup/ButtonGroup.tsx:208` |

### 2.3 Current `st.radio` frontend (important constraints)

- `st.radio` uses **React Aria Components**, not BaseWeb: `RadioGroup` → `RadioField` (a `<div>`, owns the
  `description` slot) → `RadioButton` (a `<label>` wrapping a visually hidden `<input>`, which
  owns `data-hovered`, `data-focus-visible`, `data-pressed`, `data-selected`, `data-disabled`).
  See `frontend/lib/src/components/shared/Radio/Radio.tsx:122-197` and RAC
  `react-aria-components/dist/private/RadioGroup.mjs:143-257`.
- Captions sit **outside** the `<label>` on purpose (#16811). They are exposed as
  `aria-describedby`, and links in them stay navigable. The cost was that clicking a caption doesn't select. React Aria's
  `useRadio` adds `onClick: preventDefault` and `onMouseDown: preventDefault` to the label
  (`react-aria/dist/private/radio/useRadio.mjs:84-89`). Anchors inside the label therefore can't navigate,
  and you can't start a text selection inside it.
- `RadioField` forwards `aria-labelledby` to the `<input>`. `useRadio` uses
  `filterDOMProps(props, {labelable: true})`, and the `RadioField` `<div>` itself does not receive it
  (`useRadio.mjs:25-110`; types: `AriaRadioProps extends AriaLabelingProps`).
- Horizontal groups use flex-wrap with natural widths and `gap: spacing.lg`. A caption spacer
  keeps uncaptioned options aligned (`styled-components.tsx:40-57`, `Radio.tsx:135-193`).

---

## 3. Final visual design for `type="cards"`

### 3.1 Anatomy and DOM structure

```
RadioGroup (StyledRadioGroup, $isCards)               role=radiogroup
└─ RadioField  (StyledRadioField)  aria-labelledby={titleId}   ← grid/flex item
   └─ RadioButton = <label> (StyledRadioCard)  data-testid="stRadioOption"   ← THE CARD
      ├─ <input type=radio> (visually hidden, RAC)
      ├─ StyledRadioRow (existing: flex, align-items:center, gap sm)
      │   ├─ StyledRadioOuter/Inner (existing radio dot, unchanged)
      │   └─ StyledRadioCardTitle id={titleId}  → StreamlitMarkdown isLabel
      └─ StyledRadioCaption slot="description" (existing, indented under title)
          → StreamlitMarkdown isCaption isLabel
```

**Decision: the `<label>` is the card, and the caption moves inside it, in cards mode only.**

- The whole card, caption included, is a native label click target. Hover and focus states use
  flat data-attribute selectors on one styled component, with no `:has()` and no overlays.
- The accessible name stays the option text only. `aria-labelledby` on the `RadioField` points
  to the title element. The caption stays the **description**: the RAC `Text slot="description"`
  still gets its id, because the slot context is provided by `RadioField`, which wraps the label.
  #16811's a11y contract (name = option, description = caption) is preserved.
- IDs: one `useId()` per group, `${baseId}-title-${index}`.
- Trade-offs, accepted for cards only:
  - Links in card captions don't navigate. RAC cancels clicks inside the label, which is how
    option-label links already behave today. Geist's guidance is to avoid nested links in choice tiles.
  - Caption text can't be drag-selected (RAC `onMouseDown: preventDefault`).
- Rejected alternative: keep the caption outside the label and stretch the label with a
  `::after` overlay. Card visuals would then need `:has([data-hovered])` etc. on the field, the
  overlay would block caption text selection anyway, and links would need a
  `z-index` hack into markdown output. It is more fragile CSS for little gain.

### 3.2 Indicator

Keep the existing radio dot (`StyledRadioOuter`/`StyledRadioInner`, unchanged) at the
**leading** edge, centered on the title line (the existing `StyledRadioRow`, `align-items: center`).

- It is recognizably a single-select radio. A check icon reads as multi-select, which is
  reserved for a possible future multi-select card widget.
- It gives a non-color selection cue (WCAG 1.4.1, Geist's guidance). The filled primary dot provides ≥3:1
  non-text contrast.
- The leading position matches default `st.radio`, so switching `type` doesn't move the control. It also
  works for content-width horizontal cards, where a trailing dot would float.
- It reuses the existing hover, disabled and disabled+selected indicator styles.

### 3.3 Token mapping per state

The card is `StyledRadioCard`, i.e. `styled(RARadioButton)`. All values are theme tokens.

| Property / state | Value |
|---|---|
| Layout | `display:flex; flex-direction:column; flex:1 1 auto; box-sizing:border-box; min-width:0` |
| Padding | `calc(${spacing.md} - ${sizes.borderWidth}) calc(${spacing.lg} - ${sizes.borderWidth})`, i.e. 12px × 16px outer, border included. The 12px/16px pair places the 16px dot about 15–16px from both the top and left edges. |
| Border (default) | `${sizes.borderWidth} solid ${colors.borderColor}`, same as `st.container(border=True)` |
| Radius | `radii.default` (follows `baseRadius`, like containers, forms and metrics) |
| Background (default) | `colors.bgColor` (same base as pills / segmented control) |
| Text | Inherited from `StyledRadioField` (`bodyText`; `fadedText40` when disabled) |
| Transition | `background-color 100ms ease, border-color 100ms ease` (matches the indicator) |
| Cursor | `pointer`; disabled `not-allowed` |
| **Hover** (enabled, unselected) `&[data-hovered]:not([data-selected])` | bg `colors.darkenedBgMix15`. The dot also takes its existing hover fill. |
| **Selected** `&[data-selected]:not([data-disabled])` | `borderColor: colors.primary`, bg `transparentize(colors.primary, 0.9)`. Pills parity. Text colors unchanged so captions stay legible. Border stays 1px, so nothing shifts. |
| **Selected + hover** | Unchanged from selected. No hover feedback because clicking a selected radio does nothing (same choice as Radix). |
| **Focus-visible** `&[data-focus-visible]` | `boxShadow: shadows.focusRing` (outer 0.2rem ring, no layout shift). If also unselected (only happens with `index=None`, since arrows select): bg `darkenedBgMix15`, as buttons do. |
| **Disabled** `&[data-disabled]` | border `borderColor`, bg `colors.transparent`, text `fadedText40`, cursor `not-allowed`; RAC suppresses hover |
| **Disabled + selected** `&[data-selected][data-disabled]` | border `borderColor` (not primary), bg `colors.fadedText05`. The dot shows the existing disabled-selected disk. Pills parity. |
| `index=None` | All cards in the default state. The first card is the tab stop. |
| No options | Existing placeholder ("No options to select.") rendered as one disabled card |
| Title | `StyledRadioCardTitle` → `StreamlitMarkdown isLabel` (`fontSizes.sm`, `bodyText`). `fontWeight: fontWeights.semiBold` **when the group has any caption**, so a title/description hierarchy exists. Otherwise normal weight, like pills and option labels. |
| Caption | Existing `StyledRadioCaption` (indent `calc(${sizes.checkbox} + ${spacing.sm})`, so it aligns under the title) → `StreamlitMarkdown isCaption isLabel` (sm, opacity 0.6). No extra gap: line-height provides it. |
| Caption spacer | Not rendered in cards mode. Equal-height cards top-align their content instead. |

Dark mode and custom themes need nothing special. `borderColor`, `darkenedBgMix15`,
`fadedText*` and `primary` are already theme-derived. `baseRadius`, `baseFontSize` (rem),
`baseFontWeight` (`semiBold` is relative) and `primaryColor` all flow through.
`showWidgetBorder` doesn't apply because cards always have a border.

### 3.4 Layout

Group container in cards mode (`StyledRadioGroup` with `$isCards`, `$horizontal`, `$containerWidth`):

| Mode | CSS | Result |
|---|---|---|
| Vertical (any width) | `display:flex; flex-direction:column; align-items:stretch; gap: spacing.sm` | Full stack. **All cards share the group width.** `content` → widest card (capped at the parent), `stretch` → parent width, px → that width. |
| Horizontal + `width="stretch"` or px (`shouldWidthStretch`) | `display:grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, ${sizes.radioCardMinWidth}), 1fr)); gap: spacing.sm` | Equal-width columns fill the row (#7184). They wrap into more rows when a card would be narrower than 10rem, and stay equal width across rows. On phones, about two per row. Equal heights per row (grid `stretch`). |
| Horizontal + `width="content"` (default) | `display:grid; grid-auto-flow:column; grid-auto-columns: minmax(0, 1fr); gap: spacing.sm` plus `@media (max-width: ${breakpoints.columns}) { grid-auto-flow: row }` | One row, **every column as wide as the widest card**. With `fr` under max-content sizing, the fit-content element width becomes n × widest. When the parent is narrower, cards shrink equally and text wraps. Below 640px viewport they stack vertically, like `st.columns`. Equal heights. |

- A new token, `sizes.radioCardMinWidth = "10rem"` (160px at a 16px root), matches the Radix
  default. With the 704px default content width, up to four cards fit per row.
- The gap is `spacing.sm` (8px) on both axes, which keeps the group cohesive as one widget.
  It leaves room for the 0.2rem focus ring without overlapping a neighbor.
- `RadioField` keeps `min-width: 0` so grid tracks can shrink. The card uses `flex: 1` inside the
  field, so it fills the stretched grid cell and heights come out equal.
- Keyboard: unchanged RAC semantics. Tab enters on the selected card (or the first one), arrows move and select
  in linear order (also across wrapped rows), and `orientation` follows `horizontal`.
- The click target is the whole card. Single-line cards are about 46px tall (≥ 44px touch target).

Why two horizontal strategies: an `auto-fit` grid inside a fit-content (`width="content"`)
element resolves to **one** repetition, because the size is indefinite during intrinsic sizing. That
would stack the cards vertically. The column auto-flow grid gives "equal to widest" for content
mode, and `auto-fit` gives responsive wrapping when the width is definite.

### 3.5 ASCII mockups

Vertical, `width="content"`, captions, "Pro" selected:

```
Choose a plan
┌────────────────────────────────────┐
│ ◯  Starter                         │   default: 1px borderColor, bgColor
│    For individuals getting started │
└────────────────────────────────────┘
┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ ◉  Pro                             ┃   selected: primary border, 10% primary tint,
┃    For growing teams               ┃             filled primary dot
┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛
┌────────────────────────────────────┐
│ ◯  Enterprise                      │   hover: darkenedBgMix15
│    Advanced controls & support     │
└────────────────────────────────────┘
```

Horizontal, `width="stretch"` (equal widths and heights, wraps below 10rem per card):

```
Choose a plan
┏━━━━━━━━━━━━━━━━━━━━┓ ┌────────────────────┐ ┌────────────────────┐
┃ ◉  Starter         ┃ │ ◯  Pro             │ │ ◯  Enterprise      │
┃    For individuals ┃ │    For growing     │ │    Advanced        │
┃    getting started ┃ │    teams           │ │    controls &      │
┃                    ┃ │                    │ │    support         │
┗━━━━━━━━━━━━━━━━━━━━┛ └────────────────────┘ └────────────────────┘
```

Focus-visible (keyboard) = the card above with an outer translucent primary ring of 0.2rem.
Disabled = faded text, transparent bg, neutral border. Disabled + selected adds a `fadedText05` bg and a gray dot.

---

## 4. API decision

### 4.1 Recommendation: `type: Literal["default", "cards"] = "default"` (keyword-only)

- **Enum over boolean** (spec principle 16). Room for future presentations such as `"pills"`
  (#11959, #16481 proposes `st.tabs(type="pills")`).
- **`type` is the established name for visual variants.** `st.button`, `st.form_submit_button`,
  `st.popover` and `st.menu_button` use `type="primary"|"secondary"|"tertiary"`
  (`elements/form.py:242`, `elements/layouts.py:1909`, `widgets/menu_button.py:123`), and
  `st.text_input` uses `type="default"|"password"|…` with **`"default"` as the default**
  (`widgets/text_widgets.py:269-271`). `st.tabs` has no `type` on develop yet
  (`elements/layouts.py:998-1010`).
- **`"cards"` (plural) over `"card"`.** The value describes how the whole option set renders,
  like `st.feedback("thumbs"|"faces"|"stars")` and the proposed `type="pills"` (which mirrors `st.pills`). Radix also names
  its component `RadioCards`.
- **`border=True` rejected.** In Streamlit, `border` means "frame this element" (`st.container`,
  `st.form`, `st.metric`, `st.columns`, `st.table`), so users would expect one border around the
  group. Cards are also more than a border: a whole-card hit target, a selected tint, padding,
  and equal-width layout. It can't grow into other variants either.
- **Parameter position:** keyword-only, after `captions`, before `label_visibility`
  (it groups the presentational params `horizontal`, `captions`, `type`).

### 4.2 Proto

Follow `TextInput.proto` (`enum Type` + `Type type`, zero = `DEFAULT`):

```proto
message Radio {
  enum Type {
    // A vertical or horizontal list of radio buttons.
    DEFAULT = 0;
    // Each option is a bordered, selectable card.
    CARDS = 1;
  }
  ...
  // The visual style of the options.
  Type type = 16;
  // Next: 17
}
```

Other precedents: `Checkbox.StyleType {DEFAULT, TOGGLE}` (`Checkbox.proto:22-25`) and
`ButtonGroup.Style` (`ButtonGroup.proto:46-50`).

### 4.3 Identity, validation, agent API, AppTest

- **Element ID:** pass `type=radio_type` to `compute_and_register_element_id`. Radio uses
  `key_as_main_identity=True`, so this only affects **unkeyed** widgets, exactly like
  `horizontal`, `captions` and `width` today (`radio.py:519-531`; pills/segmented hash `style`,
  `button_group.py:1443-1468`; text_input hashes `type`). Keyed widgets keep state when `type`
  changes. Per `element-identity.md`, pass it always.
- **Validation:** raise `StreamlitValueError("type", ["'default'", "'cards'"])` for anything else,
  as text_input does at `text_widgets.py:785-789`. Use a membership test on a tuple, or check
  `isinstance(str)` first, so an unhashable value gets the friendly error instead of a `TypeError` from `dict.get`.
- **Agent API:** don't report it. It is pure presentation, like `horizontal`. Add
  `"type": _PRESENTATION` to `_OMITTED["radio"]` in
  `lib/tests/streamlit/elements/lib/agent_spec_coverage_test.py:157`.
- **AppTest:** no new accessor in v1. `Element.type` is reserved for the element kind
  (`self.type = "radio"`, `element_tree.py:2709`) and appears in interaction errors.
  `TextInput` and `Button` don't expose their `type` param either (`element_tree.py:713-728,
  3036-3054`). Interactions are identical for both styles, so coverage is a test that a
  `type="cards"` radio reads and sets values. The raw value stays reachable as
  `at.radio[0].proto.type`. Open question: add a renamed accessor, as FileUploader exposes proto
  `type` as `allowed_type` (`element_tree.py:2231-2234`).

### 4.4 Exact docstring text

New parameter, inserted after `captions`:

```
        type : "default" or "cards"
            The visual style of the radio options. This can be one of the
            following:

            - ``"default"`` (default): Each option is a radio button followed
              by its label, with its caption (if any) below the label.
            - ``"cards"``: Each option is a bordered card that contains a radio
              button, the option's label, and its caption (if any). The whole
              card is clickable, and the selected card is highlighted with the
              theme's primary color.

            The style only changes how the options look. The options,
            keyboard navigation, and return value are the same for both
            styles.

            When ``type="cards"`` and ``horizontal=True``, the cards are
            arranged in a row with equal widths and heights. If ``width`` is
            ``"stretch"`` or an integer, the cards fill the widget's width and
            wrap into more rows when they don't fit.
```

New example, appended to `Examples` after the `index=None` example (it follows the
existing `>>>` doctest style of this docstring):

```
        To display the options as selectable cards, set ``type="cards"``.
        Captions are shown inside each card, below the option's label:

        >>> import streamlit as st
        >>>
        >>> plan = st.radio(
        ...     "Choose a plan",
        ...     ["Starter", "Pro", "Enterprise"],
        ...     captions=[
        ...         "For individuals getting started.",
        ...         "For growing teams.",
        ...         "Advanced controls and support.",
        ...     ],
        ...     type="cards",
        ...     horizontal=True,
        ...     width="stretch",
        ... )
        >>>
        >>> st.write("You selected:", plan)

        .. output::
           https://doc-radio-cards.streamlit.app/
           height: 250px

```

The `captions` and `horizontal` docstrings need no change. They stay correct for both styles.

---

## 5. Relevant existing patterns (file:line)

**Backend**

- `lib/streamlit/elements/widgets/radio.py`
  - Overloads: 143-207. Implementation signature: 209-229.
  - Docstring: 230-453 (`horizontal` 333-335, `captions` 337-344, `width` 352-364, Examples 414-452).
  - `_radio`: 475-657. `compute_and_register_element_id`: 519-531.
  - Proto fill: 558-582. Agent props: 636-655.
  - ⚠️ `type(index).__name__` at 534-538 and `type(caption).__name__` in `handle_captions` at 543-552 use the builtin `type`. A parameter named `type` inside `_radio` would shadow it. Name the internal parameter `radio_type`. Ruff `A002` is ignored in `pyproject.toml:258`, so nothing flags this.
- `text_widgets.py`: type validation map 208-260, Literal 269-271, docstring 400-437, validation 785-789, ID 805-821, agent 935-955.
- `checkbox.py:534-543`: the toggle `StyleType` choice drives the ID command name.
- `button_group.py:1443-1468`: `style` is in the ID kwargs.
- `proto/streamlit/proto/Radio.proto:21-45` (next field 16). `TextInput.proto:22-46`. `Checkbox.proto:22-25`.
- `lib/streamlit/testing/v1/element_tree.py`: Radio 2694-2749. `Element.__getattr__` falls back to proto (446-454).
- Tests:
  - `lib/tests/streamlit/elements/radio_test.py`: horizontal 80-92, stable ID with key 331-376, unstable ID 378-396, AppTest interaction 398+.
  - `lib/tests/streamlit/typing/radio_types.py`: 64-84 combined params.
  - `lib/tests/streamlit/elements/lib/agent_spec_coverage_test.py:157`.

**Frontend**

- `frontend/lib/src/components/widgets/Radio/Radio.tsx`
  - Props: 32-37 (no `widthConfig` yet).
  - Render: 75-108. Proto import is `import type` (19) and must become a value import to read `RadioProto.Type.CARDS`.
- `frontend/lib/src/components/shared/Radio/Radio.tsx`
  - Props: 42-52. Captions logic: 90-102. Group: 122-131. Option render: 132-195.
- `frontend/lib/src/components/shared/Radio/styled-components.tsx`
  - Group: 40-57. Field: 73-80. Button: 98-111. Row: 119-123. Outer: 148-180. Inner: 198-222.
  - Caption box: 229-257.
- `frontend/lib/src/components/core/Block/ElementNodeRenderer.tsx`: radio case 1145-1157, `widgetProps.widthConfig` 242-250.
- `frontend/lib/src/components/core/Layout/utils.ts:42-48` (`shouldWidthStretch`).
- `frontend/lib/src/theme/primitives/sizes.ts` (the new token goes here).

**E2E and skills**

- `e2e_playwright/st_radio.py`: 258 lines. `st_radio_test.py`: `NUM_RADIO_ELEMENTS = 23` (38), themed snapshots 41-92, caption a11y test 136-221.
- `e2e_playwright/shared/app_utils.py:562-605`: `get_radio_option` filters `stRadioOption` by text. In cards mode the card text includes the caption, so use labels that aren't substrings of each other, or a regex anchored at `^`.
- Embedded skill `lib/streamlit/.agents/skills/developing-with-streamlit/references/selection-widgets.md:9-32`: the "When to use what" table and the segmented control section.

---

## 6. Files to create or modify

No new source files are needed.

| Area | File | Change |
|---|---|---|
| Proto | `proto/streamlit/proto/Radio.proto` | `enum Type {DEFAULT, CARDS}`, `Type type = 16`, "Next: 17" |
| Backend | `lib/streamlit/elements/widgets/radio.py` | Add the param to 3 overloads, the implementation, and `_radio` (as `radio_type`). Add the docstring and example, validation, the `_RADIO_TYPE_TO_PROTO` map, `radio_proto.type`, and the ID kwarg |
| Python tests | `lib/tests/streamlit/elements/radio_test.py` | Proto value per type, invalid type error, ID stability with key, ID changes without key, AppTest set/get with cards |
| Agent coverage | `lib/tests/streamlit/elements/lib/agent_spec_coverage_test.py` | `"radio": {"horizontal": _PRESENTATION, "type": _PRESENTATION}` |
| Typing | `lib/tests/streamlit/typing/radio_types.py` | `type="cards"` / `"default"` with each overload, `index=None`, an invalid literal with suppressions, and `type` added to the combined-params call |
| Theme | `frontend/lib/src/theme/primitives/sizes.ts` | `radioCardMinWidth: "10rem"` with a comment |
| Shared UI | `frontend/lib/src/components/shared/Radio/styled-components.tsx` | Cards layout in `StyledRadioGroup` (`$isCards`, `$containerWidth`). New `StyledRadioCard` and `StyledRadioCardTitle`. `min-width: 0` on the field in cards mode |
| Shared UI | `frontend/lib/src/components/shared/Radio/Radio.tsx` | Props `type?: "default" \| "cards"` and `containerWidth?: boolean`. Card render path (caption inside the label, `aria-labelledby`, `useId`). No spacer in cards mode |
| Widget | `frontend/lib/src/components/widgets/Radio/Radio.tsx` | Map `element.type` to `"cards"`/`"default"` via a module-level map. Accept `widthConfig` and pass `containerWidth={shouldWidthStretch(widthConfig)}` |
| FE tests | `shared/Radio/Radio.test.tsx`, `widgets/Radio/Radio.test.tsx` | See §9 |
| E2E | `e2e_playwright/st_radio.py`, `st_radio_test.py` | 4 new radios. Update the count to 27. New tests and snapshots (§9) |
| Skill | `lib/streamlit/.agents/skills/developing-with-streamlit/references/selection-widgets.md` | One table row and a short "Radio cards" section (few options with descriptions: plans, modes, layouts) |

---

## 7. Ordered implementation steps

1. **Prototype the CSS first** (half a day). Build a scratch app in `work-tmp/` and run it with `make debug`. Cover:
   - vertical, horizontal × content, stretch and 300px
   - all captions, some captions, and none
   - long titles, markdown and material icons in titles
   - `index=None`, disabled, disabled+selected
   - sidebar, bordered container, and a `st.container(horizontal=True)` parent
   - light and dark themes, plus a custom theme (`primaryColor`, `borderColor`, `baseRadius="full"` / `"none"`, `baseFontSize=14`, `baseFontWeight=300`)

   Check the content-width horizontal grid in Chromium, Firefox and WebKit. This is the main layout risk. Settle the tint strength and title weight here.
2. **Proto:** edit `Radio.proto`, then run `make protobuf`. Locally, use the grpcio-tools protos and Node 24 PATH quirk.
3. **Backend** (`radio.py`):
   - Add `type: Literal["default", "cards"] = "default"` to all 3 overloads and the implementation. Pass `radio_type=type` to `_radio`.
   - In `_radio`, validate early (next to `validate_on_change_mode`) and map to the proto enum.
   - Add `type=radio_type` to the ID kwargs and set `radio_proto.type`.
   - Leave agent props unchanged.
   - Add the docstring and example.
4. **Python tests:** add the unit, AppTest, coverage-omission and typing tests. Then run
   `uv run pytest lib/tests/streamlit/elements/radio_test.py lib/tests/streamlit/elements/lib/agent_spec_coverage_test.py` and `make python-types`.
5. **Frontend:**
   - Add the size token.
   - Styled components: add the cards branch of `StyledRadioGroup`, plus `StyledRadioCard` and `StyledRadioCardTitle`.
   - Shared `Radio.tsx`: add the cards render path. Extract a small internal `RadioCardOption` component if the map body gets long.
   - Widget `Radio.tsx`: add the enum mapping and `widthConfig`.
   - Keep the **default path's emitted CSS byte-identical**, so emotion class hashes and all 105 existing radio snapshots stay unchanged.
6. **Frontend tests**, then `make frontend-types`, `make frontend-lint`, and `yarn test` on the two radio test files.
7. **E2E:**
   - Add the app elements and tests.
   - Run `make frontend-fast`, then `make run-e2e-test e2e_playwright/st_radio_test.py`.
   - Generate snapshots through the `update-snapshots` CI label. Don't hand-edit them.
8. **Embedded skill** doc update.
9. Run `make autofix` and `make check`. Optionally run the `qa-testing-feature` agent against the prototype matrix from step 1.

Code sketches (guidance, not final):

```python
# radio.py (module level)
_RADIO_TYPES: Final = ("default", "cards")
_RADIO_TYPE_TO_PROTO: Final[dict[str, RadioProto.Type.ValueType]] = {
    "default": RadioProto.Type.DEFAULT,
    "cards": RadioProto.Type.CARDS,
}
# in _radio(...)
if radio_type not in _RADIO_TYPES:  # tuple membership: safe for unhashable input
    raise StreamlitValueError("type", [repr(t) for t in _RADIO_TYPES])
```

```ts
// shared/Radio/styled-components.tsx (sketch)
export const StyledRadioCard = styled(RARadioButton)(({ theme }) => ({
  display: "flex",
  flexDirection: "column",
  flex: "1 1 auto",
  minWidth: 0,
  boxSizing: "border-box",
  padding: `calc(${theme.spacing.md} - ${theme.sizes.borderWidth}) calc(${theme.spacing.lg} - ${theme.sizes.borderWidth})`,
  border: `${theme.sizes.borderWidth} solid ${theme.colors.borderColor}`,
  borderRadius: theme.radii.default,
  backgroundColor: theme.colors.bgColor,
  cursor: "pointer",
  transition: "background-color 100ms ease, border-color 100ms ease",
  "&[data-hovered]:not([data-selected]), &[data-focus-visible]:not([data-selected])":
    { backgroundColor: theme.colors.darkenedBgMix15 },
  "&[data-selected]:not([data-disabled])": {
    borderColor: theme.colors.primary,
    backgroundColor: transparentize(theme.colors.primary, 0.9),
  },
  "&[data-focus-visible]": { boxShadow: theme.shadows.focusRing },
  "&[data-disabled]": { cursor: "not-allowed", backgroundColor: theme.colors.transparent },
  "&[data-selected][data-disabled]": { backgroundColor: theme.colors.fadedText05 },
}))
```

---

## 8. Key decisions, trade-offs and open questions

**Decisions**

- The API is `type="cards"` with `"default"` as the default. A proto enum, `Radio.Type`.
- The card is the `<label>`. In cards mode only, the caption moves inside it, and the name and description are preserved via `aria-labelledby` and the description slot. This deliberately departs from #16811's "caption outside the label" layout, because a whole-card click target is the point of the feature.
- Keep the leading radio dot as a non-color cue and for recognizability.
- Selected state uses pills parity: a 1px primary border plus a 10% primary tint. There is no 2px effect and no text recolor.
- Hover is only shown on unselected cards. Focus-visible uses `shadows.focusRing`.
- Equal-width cards in every mode. The horizontal layout is a grid: column auto-flow for content width, `auto-fit` with a 10rem minimum for stretch and pixel widths. Below 640px, content-mode cards stack like `st.columns`.
- `type` is part of the unkeyed ID, but not for keyed widgets. It is omitted from the agent API. AppTest gets no new accessor.

**Trade-offs**

- In cards mode, caption links don't navigate and caption text can't be drag-selected. This matches how option-label text behaves today.
- In content mode, the horizontal row doesn't wrap by container width. It shrinks equally, then stacks by viewport width. A narrow desktop parent, such as the sidebar, gets squeezed cards. The workaround is `width="stretch"`, which wraps by container.
- One new theme size token.

**Open questions (to settle in the prototype or with PM/design)**

1. Title weight: `semiBold` only when the group has captions (proposed), or always, or never?
2. Tint strength: 10% (pills parity, proposed) or a lighter 5%, as shadcn uses? Also: use an opaque `mix(primary, bgColor)` so a selected card in the sidebar doesn't pick up the gray?
3. Min card width: 10rem (proposed) or the grid spec's ~12.5rem?
4. Should content-mode horizontal cards stack below the `columns` breakpoint (proposed), or only shrink?
5. Card caption links: keep them link-styled but non-navigable (as in option labels, proposed), or render them as plain text via `StreamlitMarkdown disableLinks` so they don't look clickable?
6. AppTest: add a renamed accessor (e.g. `Radio.display_type`), or leave `proto.type`?
7. Forced-colors (Windows High Contrast): add `@media (forced-colors: active)` with a selected `outline: 2px solid Highlight`? The existing radio indicator also lacks this, so it is optional.
8. Out of scope: per-option icons/badges as separate params (markdown already supports `:material/...:` in titles), a multi-select cards widget, and `type="pills"`.

---

## 9. Test strategy

**Python unit** (`radio_test.py`; new tests as pytest functions where practical)

- `@pytest.mark.parametrize("type_, expected", [("default", DEFAULT), ("cards", CARDS)])`: check `proto.type`. Also check the default when omitted.
- An invalid `type="pills"` raises `StreamlitValueError`. Also pass an unhashable value such as `type=["cards"]`, which must give the same error and not a `TypeError`.
- Extend `test_stable_id_with_key` to switch `type` between renders, so the ID stays equal.
- Add an unkeyed test where changing `type` changes the ID.
- Regression for the builtin shadowing: `st.radio(..., type="cards", index="1")` still raises `StreamlitInvalidParameterTypeError`. Do the same for a non-str caption.
- AppTest: a script with `type="cards"`. `at.radio[0].set_value("Pro").run()` must return "Pro", and `at.radio[0].proto.type == CARDS`.
- Agent coverage test passes with the `_OMITTED` entry. A radio agent snapshot must not report `type`.

**Typing** (`radio_types.py`)

- `assert_type(radio("foo", ["a", "b"], type="cards"), str)`
- `assert_type(radio("foo", ["a", "b"], index=None, type="cards"), str | None)`
- `assert_type(radio("foo", [], type="default"), None)`, with the existing ty suppression
- An invalid literal `type="pills"` with the mypy `# type: ignore[call-overload]` and ty `# ty: ignore[no-matching-overload]` suppressions. Confirm the actual codes.
- Add `type="cards"` to the combined-params call.

**Frontend unit** (`shared/Radio/Radio.test.tsx`)

- Cards render path: each `stRadioOption` label contains its title and caption. The default type renders no card styles, and the caption stays outside the label (negative check).
- Clicking a caption selects the option in cards mode (inverse of the existing default-mode test at 255) and calls `onChange` with the index.
- Accessibility: `getByRole("radio", {name: "Pro"})` passes `toHaveAccessibleName("Pro")` and `toHaveAccessibleDescription("For growing teams")`. The name doesn't contain the caption. An option without a caption has no `aria-describedby`.
- Arrow-key navigation works in cards mode, horizontal and vertical.
- Disabled cards don't call `onChange`. Disabled + selected stays checked.
- No caption spacer in horizontal cards mode, even when captions are mixed.
- Generated title ids are unique across two radio groups on one page.

**Frontend unit** (`widgets/Radio/Radio.test.tsx`)

- Proto `type: CARDS` reaches the UI and renders cards. `widthConfig {useStretch: true}` and pixel widths set the stretch layout; content width doesn't. Use one parametrized test.

**E2E** (`st_radio.py` / `st_radio_test.py`)

App additions (`NUM_RADIO_ELEMENTS` 23 → 27):
- `radio 16 (cards)`: vertical, `index=1`, three captions of different lengths.
- `radio 17 (cards, horizontal, stretch)`: `width="stretch"`, the middle caption empty and one caption long.
- `radio 18 (cards, disabled)`: `index=2`, captions.
- `radio 19 (cards, horizontal, empty)`: content width, `index=None`, no captions.

Snapshots. There are only four names, about 18 images across 3 browsers:
- themed (light + dark): `st_radio-cards` (16) and `st_radio-cards_horizontal` (17)
- light only: `st_radio-cards_disabled` (18) and `st_radio-cards_states` (19). For the states snapshot, Tab-focus the first card (focus-visible on an unselected card) and hover the third card, so default, focus and hover are captured in one image.

One aggregated behavior test (no snapshots):
- **Caption click:** clicking a caption selects (assert the input's `checked`, then the written value).
- **Accessibility:** `to_match_aria_snapshot`: names exclude captions. `to_have_accessible_description` holds the caption.
- **Keyboard:** ArrowRight in radio 19 after Tab selects the next card and reruns.
- **Disabled:** radio 18 radios are `to_be_disabled()`, and a click leaves the value unchanged.
- **Layout invariants via bounding boxes:** card widths in radios 17 and 19 are equal within 1px, and heights within 1px per row. A must-not-happen check: in radio 16 no card is narrower than another.
- **Narrow viewport:** `set_viewport_size(480, …)` stacks radio 19's cards vertically (each card's `y` > the previous card's bottom). Radio 17 wraps to more than one row. Restore the viewport afterwards.

Existing radio snapshots must stay byte-identical. This guards against regressions in the default path.

**Manual QA:** run the step 1 prototype matrix, including a custom theme (`baseRadius`, `primaryColor`, `borderColor`) and the sidebar.

---

## 10. Divergences after QA

QA report: `work-tmp/radio-cards-qa-report.md`.

1. **Content-width horizontal cards are a wrapping flex row, not an equal-width grid.**
   - The column auto-flow grid (`grid-auto-columns: minmax(0, 1fr)`) had no floor. In narrow parents (the sidebar, `st.columns(3)`, 8 options in main) the tracks shrank to about 70-80px. Titles inherit `word-break: break-word`, so words broke letter by letter ("Sm/all", "O/n/e").
   - The fit-content element container can't give both equal widths and wrapping by container width, so content mode now follows Mantine, Chakra, default horizontal radio and `st.pills`. The group is `display: flex; flex-wrap: wrap; align-items: stretch; gap: spacing.sm`.
   - Each card field (`StyledRadioCardField`, cards only) has `flex: 0 0 auto; max-width: 100%`. Cards keep their content width and never shrink, and a card wider than the row wraps its text at word boundaries.
   - The 640px media query was dropped: wrapping now follows the container.
   - The vertical stack and the stretch/pixel `auto-fit` grid are unchanged, so equal widths remain there.
   - Docstring: "When `type="cards"` and `horizontal=True`, the cards are arranged in rows and wrap into more rows when they don't fit. If `width` is `"stretch"` or an integer, the cards in a row have equal widths and fill the widget's width. Otherwise, each card is as wide as its content."
   - E2E: the radio 19 equal-width invariant and the viewport-stacking check were removed. A new radio 20 places content-width cards in a narrow `st.columns(3)` column, and the test asserts that the cards wrap into more than one row and that each title renders on exactly one line.
2. **Links in card titles and captions render as plain text (`disableLinks`).**
   - In cards mode, React Aria cancels clicks inside the label, and Enter on a focused caption link selected the card instead of opening the link. This answers open question 5.
   - Following Streamlit's convention for markdown inside clickable controls (button labels, `st.page_link`, `st.menu_button`), cards render both the title and the caption with `disableLinks`. Links are not styled as links and are not focusable.
   - Default mode is unchanged: caption links still navigate.
   - Covered in the docstring, the embedded skill, a vitest (cards render 0 links vs 2 in default) and the E2E behavior test.
3. **The dot aligns with the first title line.**
   - Cards use `StyledRadioCardRow` (`align-items: flex-start`). The dot is wrapped in `StyledRadioCardIndicator`, a flex box `calc(fontSizes.sm * lineHeights.base)` tall that centers the dot.
   - Single-line cards are pixel-identical to before (row height 22.39px = title height; dot center at 11.19px). Wrapped titles keep the dot on line 1.
4. **Forced colors** (open question 7): a 2px `Highlight` outline on the selected card, since fills and the inset ring disappear in forced-colors mode.
5. **Selected state** (open question 2): a 1px primary border, plus an `inset 0 0 0 1px primary` ring (a 2px look without layout shift), plus the pills tint `transparentize(primary, 0.9)`. The 1px-only variant was too faint at card size, especially in dark mode.

6. **The dot moved to the top-right corner (PR review feedback).** This supersedes §3.2's leading placement and item 3's `StyledRadioCardRow`.
   - The card is a flex row (`align-items: flex-start; gap: spacing.md`): `StyledRadioCardContent` (title with the caption below it, `flex: 1 1 auto; min-width: 0`), then `StyledRadioCardIndicator`, which is still one title line tall, so the dot centers on the first line.
   - Why: the dot sits at the same spot in every card, the same distance from the top and right edges, however long the title is or whether there is a caption. With the 12px × 16px padding, the dot is about 15px from the top and 16px from the right, so it reads as a corner badge (shadcn, Tailwind, Geist).
   - Neither the title nor the caption runs underneath the dot, and card captions drop the default style's indent past a leading circle (`RadioCaption isCard` renders a plain React Aria `Text`).
   - Trade-off: switching `type` now moves the control from the left to the right. With content-sized cards (item 1), the trailing dot doesn't float far from short titles.
   - Tests: a vitest checks the DOM order and the missing caption indent. The E2E behavior test gives radio 17 a wrapping title ("Premium with priority support") and asserts each dot's top and right offsets match across the cards of radio 16 and radio 17 within 1px.

Default-mode emitted CSS is still identical to `develop`. The style-hash class names of 7 default variants, including option and caption links, match HEAD.
