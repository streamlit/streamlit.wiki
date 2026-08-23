---
author: lukasmasuch
created: 2026-08-23
---

# `st.card` — a layout container for cards

## Summary

Add `st.card`, a layout container with a deliberately opinionated card appearance and a
small set of built-in content slots: an optional full-bleed cover image at the top, and a
header row with an icon, title, caption, and help tooltip. Everything else is added to the
returned container like any other Streamlit container.

`st.card` has no `border`, `background`, or `shadow` parameters. A card always looks like a
card; global appearance is controlled through the theme, not per call. `st.container` remains
the neutral, unstyled container.

## Problem

### Current state

Cards are one of the most common building blocks in dashboards, galleries, and BI apps
(see the [Material design guide](https://m3.material.io/components/cards/overview)).
Streamlit has no card element. The closest approximation is `st.container(border=True)`,
which gets the frame right but has no support for the two things that make a card a card:

**A full-bleed cover image.** An image inside a bordered container is inset by the
container's padding and has square corners, so it reads as "an image in a box" rather than
a card. Getting an edge-to-edge image requires negative margins injected via `st.html`,
which depends on Streamlit's private DOM and breaks between releases:

```python
st.html("""
    <style>
      .stImage img {
        margin: -1rem -1rem 0 -1rem;
        border-radius: 0.5rem 0.5rem 0 0;
        width: calc(100% + 2rem) !important;
      }
    </style>
""")
```

![Cards built with st.container(border=True) plus a CSS workaround](./reference-css-workaround.png)

**A coherent header.** Today every app author picks their own heading level and spacing for
the card title, so cards look different from app to app, and titles of different lengths
cause cards in a row to misalign.

The card image also carries UI that does not belong in a card: `st.image` renders a
fullscreen toolbar on hover, and headings render an anchor link.

### User requests

**Primary:**

- [#16379](https://github.com/streamlit/streamlit/issues/16379) — Add a `st.card` layout
  container (7 👍)
- [#12418](https://github.com/streamlit/streamlit/issues/12418) — Ability to set background
  of `st.container` (or perhaps support for cards) (14 👍). Its first proposed idea is
  exactly this: an `st.card` command whose fill is set through a theme option.

**Related:**

- [#10531](https://github.com/streamlit/streamlit/issues/10531) — Background color for
  `st.container` (17 👍) — see "No `border`, `background`, or `shadow` parameters"
- [#12301](https://github.com/streamlit/streamlit/issues/12301) — Add shadow around
  `st.container` (4 👍) — out of scope, theme-level follow-up
- [#10678](https://github.com/streamlit/streamlit/issues/10678) — Clickable container
  (9 👍) — out of scope
- [#4175](https://github.com/streamlit/streamlit/issues/4175) — Border around
  `st.container` / card component (15 👍, closed by `st.container(border=True)`) and
  [#3210](https://github.com/streamlit/streamlit/issues/3210) — the original card requests

### Use cases

1. **Galleries** — a grid of similar items with a thumbnail, title, and a few facts:
   app catalogs, model registries, product listings, document lists.
2. **Dashboard tiles** — a titled surface around a chart, metric, or table, where the
   title and its help tooltip belong to the tile rather than the chart.
3. **Entity summaries** — one card per record with a small amount of detail and a "view
   details" action, which today requires fiddly nesting of columns and Markdown.
4. **Profile and object cards** — an avatar or logo next to a name and a short
   description.

### Goals

- Make a polished, conventional card a one-liner.
- Give the full-bleed cover image first-class support so no CSS is required.
- Standardize card header structure so cards look consistent across apps and align when
  placed side by side.
- Keep the body fully general: any Streamlit element can go inside.

### Non-goals

- Replace `st.container`. A card is a styled container for a specific visual pattern;
  `st.container` stays neutral.
- Provide a general per-element styling API for borders, fills, shadows, or radii.
- Solve grid layout. Cards compose with `st.columns` and `st.container(horizontal=True)`.

## Proposal

### API

```python
st.card(
    title: str | None = None,
    image: AtomicImage | None = None,
    *,
    icon: str | None = None,
    caption: str | None = None,
    help: str | None = None,
    width: Width = "stretch",
    height: Height = "content",
    key: Key | None = None,
) -> DeltaGenerator
```

```python
# Simplest useful call
with st.card("Matterhorn", "mountain.jpg"):
    st.write("4,478 m — Pennine Alps, on the border between Switzerland and Italy.")
```

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `title` | `str \| None` | `None` | Card title, rendered as a heading in the card header. Supports inline Markdown. Truncated to a single line with an ellipsis. |
| `image` | `AtomicImage \| None` | `None` | Cover image rendered full-bleed at the top of the card. Accepts the same types as a single `st.image` image (PIL image, NumPy array, `BytesIO`, `bytes`, URL string, or `Path`). |
| `icon` | `str \| None` | `None` | Icon shown before the title. An emoji or a Material icon such as `":material/insights:"`, following `st.expander`. |
| `caption` | `str \| None` | `None` | Secondary text below the title, styled like `st.caption`. Supports inline Markdown. Truncated to a single line with an ellipsis. |
| `help` | `str \| None` | `None` | Tooltip shown on a help icon after the title. |
| `width` | `int \| "stretch" \| "content"` | `"stretch"` | Same semantics as `st.container`. |
| `height` | `int \| "stretch" \| "content"` | `"content"` | Same semantics as `st.container`. Use `"stretch"` to align cards placed side by side. |
| `key` | `str \| None` | `None` | Stable identity for the element, and a `st-key-<key>` CSS class. Same semantics as `st.container`. |

`st.card` returns a `DeltaGenerator`, so it works with `with` notation and with method
chaining, like every other Streamlit container.

### Anatomy

The card has three regions. Only the body is general-purpose; the media and header regions
are driven entirely by parameters.

![Card anatomy: media, header, body](./reference-card-anatomy.png)

- **Media** — the `image`, edge to edge, with the card's top corners rounded. Omitted when
  `image` is `None`.
- **Header** — `icon`, `title`, `help` on one line; `caption` on the line below. Omitted
  entirely when `title` is `None`.
- **Body** — everything added to the returned container, with the card's normal padding
  and the same default vertical spacing as `st.container`.

The header exists to make cards consistent and alignable, which is why it is fixed:

- The title renders at a fixed heading level and size (proposed: the same size as
  `st.subheader`), so cards do not vary by author choice.
- The title and caption are each limited to one line and ellipsize on overflow. This keeps
  the header a fixed height, so cards in a row line up even when their titles differ in
  length. The full text is available as the element's accessible name and via hover.
- The title does not render a heading anchor link, and the card image does not render the
  fullscreen toolbar or an image caption. Both are visual clutter at card scale.

`icon`, `caption`, and `help` decorate the title, so they require `title`. Passing any of
them without a title raises a `StreamlitAPIException` explaining that there is no title to
attach them to.

Every parameter is optional. `st.card()` with no arguments renders an empty card frame,
which is equivalent to `st.container(border=True)` and useful when a title or image is
computed and may be absent.

### Image behavior

The cover image is rendered at the full width of the card, keeping its natural aspect
ratio — the equivalent of `width="stretch"` on `st.image`. Its height therefore follows
from the card width and the image's aspect ratio.

This means app authors are responsible for using images with a consistent aspect ratio if
they want the headers of adjacent cards to align. In practice, gallery images usually come
from the same source and already share dimensions. The alternative — cropping every image
into a fixed-height band with `object-fit: cover` — guarantees alignment but silently cuts
content and looks wrong across different card widths, so it is not the default. An explicit
`image_height` parameter is the natural escape hatch and is listed as a follow-up.

`image` accepts a single image, not a sequence. Passing a list or tuple raises a
`StreamlitAPIException` pointing at `st.image` for multi-image display.

### Appearance and theming

A card always renders with the same opinionated surface: a border, the theme's base radius,
the card's internal padding, and a filled background. There are no parameters to turn
these off.

The fill follows the same theme-aware color swap proposed for
[`st.container(background=True)` in #14683](https://github.com/streamlit/streamlit/pull/14683):

- The card surface uses `secondaryBackgroundColor`.
- Within the card, elements that normally use `backgroundColor` use
  `secondaryBackgroundColor`, and elements that normally use
  `secondaryBackgroundColor` use `backgroundColor`.
- The swap is applied through a nested theme context, so Streamlit buttons, inputs,
  charts, and other theme-aware children adapt to the card surface.

This produces white cards on a gray page through the existing theme colors, without a
card-specific color:

```toml
[theme]
backgroundColor = "#f0f2f6"
secondaryBackgroundColor = "#ffffff"
```

Nested cards apply the swap again and therefore return to the parent theme colors. A card
in the sidebar likewise uses `backgroundColor` as its surface, creating a distinct surface
within the sidebar. This matches the intentional nesting behavior in #14683. Third-party
components that do not consume Streamlit's theme context may not adapt automatically.

Shadows (#12301) are deliberately excluded from this spec. If Streamlit adds shadow
support, it should be a theme option applying to card-like surfaces generally, not a card
parameter.

Design sign-off is needed for the exact card padding, radius, header spacing, title size,
and icon size, and for how the media region's rounded corners interact with the border.
Reference implementations for the layout above:

| Media, icon, title, caption, and footer actions | Avatar-style card |
| --- | --- |
| ![App gallery card](./reference-app-gallery-card.png) | ![Avatar card](./reference-avatar-card.png) |

### Sizing and alignment

`width` and `height` behave exactly as they do on `st.container`, including the
documented caveat that `height="stretch"` only has an effect inside a parent whose height
is already determined.

The intended pattern for a row of equal-height cards is `height="stretch"` on cards inside
`st.columns`, since columns stretch their children to the tallest column:

```python
for column, item in zip(st.columns(3), items):
    with column.card(item.name, item.thumbnail, height="stretch"):
        st.write(item.description)
```

This needs to be verified during implementation and covered by an E2E test; it is the main
reason a card gets a `height` parameter at all.

When `height` is a fixed pixel value and the content overflows, the media and header
regions stay in place and only the body scrolls. Scrolling a card's title out of view would
make the card look broken.

### Behavior details

- **Markdown.** `title` and `caption` support the same inline Markdown as other labels
  (bold, italics, code, links, emoji, Material icons). Block elements are not supported,
  consistent with other single-line labels.
- **Nesting.** Cards can be placed anywhere a container can: columns, horizontal
  containers, tabs, expanders, forms, dialogs, and the sidebar. Nesting a card in a card
  is permitted but discouraged; the docs will not show it.
- **Empty cards.** A card always renders its frame, even with no content, so a card whose
  body is conditionally empty does not disappear.
- **Metrics.** Collected via `@gather_metrics("card")`.
- **Mobile.** A card is a normal block-level container, so it follows the surrounding
  layout. Cards in `st.columns` stack on narrow viewports like any other column content.

### Examples

**A gallery of cards:**

```python
import streamlit as st

st.title("Model registry")

for column, model in zip(st.columns(3), models):
    with column.card(model.name, model.preview_url, height="stretch"):
        with st.container(horizontal=True):
            st.badge(model.task, icon=":material/category:")
            st.badge(model.license)
        st.write(model.summary)
        st.link_button("Open", model.url, width="stretch")
```

**A dashboard tile without an image:**

```python
import streamlit as st

with st.card(
    "Weekly revenue",
    icon=":material/trending_up:",
    caption="Rolling 7-day window, excluding refunds",
    help="Sourced from the `finance.orders` table, refreshed hourly.",
):
    st.line_chart(revenue, x="date", y="amount")
```

**An entity card with a right-aligned action, using method chaining:**

```python
import streamlit as st

card = st.card("Acme Corp", icon=":material/business:", caption="Enterprise · EMEA")
card.write("Renewal in 42 days. Three open support tickets.")
with card.container(horizontal=True, horizontal_alignment="right"):
    if st.button("View account"):
        st.switch_page("pages/account.py")
```

## API decisions

These are the choices most worth a reviewer's attention.

### No `border`, `background`, or `shadow` parameters — preferred

**Option A: opinionated appearance, no styling parameters** ✅ PREFERRED

- **Pros:** A card without a border, fill, or shadow is not a card — it is
  `st.container()`, which already exists. Keeping the appearance fixed means one command,
  one look, and one set of design and snapshot decisions. Appearance that should apply to
  every card in an app belongs in the theme, so it can be shared across an app and across
  a company's apps. Three booleans would be eight visual combinations to design, document,
  and test. Adding a parameter later is non-breaking; removing one is not.
- **Cons:** Authors who want a card-like structure with a different frame have to fall
  back to `st.container` plus CSS, and cannot vary appearance between cards on one page.

**Option B: styling parameters on the card**

```python
st.card("Title", border=False, background="secondary", shadow=True)
```

- **Pros:** Maximum per-call control; directly satisfies requests for fills and shadows
  without waiting for theme work.
- **Cons:** Lets users configure a "card" into something that is not a card; duplicates
  what a theme should own; multiplies the design surface; and the same parameters would
  immediately be requested on `st.container`, so the API would grow in two places.

**Option C: styling on `st.container` only, no `st.card`**

- **Pros:** One container concept; fills and shadows land where they were requested
  (#10531, #12418, #12301).
- **Cons:** Does not solve the actual gap. The unsolvable part today is the full-bleed
  image and a standardized header, not the frame.

**Recommendation:** Option A. The card's filled surface uses the existing
`secondaryBackgroundColor` theme swap described in "Appearance and theming"; shadows
remain a separate theme or container concern.

### `title` vs `label`

The repo's API principles reserve `label` as the standard vocabulary, and
`st.expander`, `st.popover`, `st.status`, and `st.metric` all use `label` for their header
text. `title` is nonetheless preferred here:

- The card title renders as a heading in a header region, not as text attached to a
  control. Streamlit already uses "title" for heading text (`st.title`,
  `st.set_page_config(page_title=...)`).
- `title` is what the earlier internal spec and the public issue (#16379) propose, so it
  is what users who found the issue will look for.

If reviewers prefer strict vocabulary consistency, `label` is the alternative and the rest
of the spec is unaffected. This should be settled before implementation, since renaming a
positional parameter after release is a breaking change.

### `caption` vs `subtitle`

`caption` is preferred because Streamlit already has `st.caption` with exactly the visual
treatment this slot needs — small, muted secondary text — so the name predicts the
rendering. The risk is that `st.card(image=..., caption=...)` can be misread as a caption
for the image, in the way `st.image(caption=...)` works. The card image never renders a
caption, and the docstring will say so explicitly.

`subtitle` (Thiago's suggestion on the earlier spec, and the term used by most design
systems) avoids that ambiguity but introduces vocabulary Streamlit does not use anywhere
else.

This is also the most cuttable parameter in the proposal. If reviewers want the smallest
possible v1, drop it: users can put an `st.caption` in the body, at the cost of slightly
different spacing and no ellipsizing.

### `icon` accepts strings only, for now

`icon: str | None` follows `st.expander`, `st.popover`, `st.metric`, and `st.badge`:
an emoji or a `":material/...:"` icon.

The richer alternative is `st.chat_message`'s `avatar` pattern,
`str | AtomicImage | None`, which would additionally allow a logo or profile picture —
the pattern in the avatar-style reference above, and the behavior both reviewers of the
earlier spec asked for. Starting with `str` and widening to `str | AtomicImage` later is
backward compatible, so the narrow type is the lower-risk starting point. Reviewers who
consider logo and avatar cards a launch requirement should say so now, since it changes
the design work.

Note that the earlier internal spec left `icon` out entirely on design grounds. Including
it here is a deliberate change, driven by how common icon-and-title card headers are in
the reference designs.

### `st.card` vs extending `st.container`

Streamlit's principles favor extending an existing command over adding a new one, which
would suggest `st.container(border=True, image=..., title=...)`. A separate command is
preferred:

- `st.container` already has ten parameters. Cards would add four content slots that are
  meaningless without the card appearance.
- A card is a distinct, nameable UI concept that users search for by name. It is not
  discoverable as a combination of container keywords.
- Keeping the opinionated appearance out of `st.container` preserves `st.container` as the
  neutral primitive.

## Out of scope (future work)

- **`image_height`** — presets or pixel values for a fixed media height, guaranteeing
  alignment across cards with differently shaped images. The most likely first follow-up;
  the natural-aspect-ratio default is chosen partly because it leaves room for this.
- **A general media slot** — allowing a chart or arbitrary element in the full-bleed media
  region (for example by returning a media container alongside the body). Powerful, but it
  complicates the return type, which is why v1 accepts an image only.
- **Clickable cards** — [#10678](https://github.com/streamlit/streamlit/issues/10678).
  Should be designed together with clickable containers, and needs an answer for cards
  that contain their own interactive elements.
- **Footer actions** — a dedicated footer region for buttons, as in the reference designs.
  Users can already get this by composing
  `st.container(horizontal=True, horizontal_alignment="right")` in the body, and a `footer`
  parameter would have to return both a container and button values.
- **Shadows** — [#12301](https://github.com/streamlit/streamlit/issues/12301), as a theme
  option for card-like surfaces.
- **Image avatars for `icon`** — widening `icon` to `str | AtomicImage`, per the decision
  above.
- **Grid layout** — cards become substantially more useful with a real grid command. Not a
  dependency: `st.columns` plus `height="stretch"` covers the common gallery today.

## Documentation and testing

- Add `st.card` to the layout section of the API reference, with a gallery example and a
  no-image dashboard-tile example.
- Update the bundled `developing-with-streamlit` skill (`references/layouts.md`,
  `references/design.md`, and the dashboard templates), which currently teaches users to
  build card-like UI from `st.container(border=True)` plus CSS.
- Python unit tests for parameter validation: the `title`-required rule for `icon`,
  `caption`, and `help`; rejection of image sequences; and `width`/`height` validation.
- Typing test in `lib/tests/streamlit/typing/card_types.py`.
- Frontend unit tests for the header layout, single-line ellipsis on title and caption,
  absence of the heading anchor and the image fullscreen toolbar, and the pinned
  media/header with a fixed card height.
- E2E tests covering: a card with and without an image; long titles and captions;
  `height="stretch"` alignment inside `st.columns`; cards in the sidebar, tabs, and
  dialogs; light and dark themes; and a narrow viewport.
- Add theme E2E cases for cards containing charts, inputs, and nested surfaces in the main
  app, sidebar, and another card to verify the expected color swaps.

## Checklist

| Item | ✅ or comment |
| --- | --- |
| Works on SiS, Cloud, etc? | ✅ New block element; no platform-specific behavior |
| No breaking API changes | ✅ Additive command; `st.container` unchanged |
| No new dependencies | ✅ Reuses the existing image and flex-container infrastructure |
| Metrics collected | ✅ Via `@gather_metrics("card")` |
| Any security/legal impact? | ✅ None; the image uses the existing `st.image` marshalling and media storage |
| Any docs changes needed? | ✅ API reference entry, layout guide, and the bundled agent skill |
