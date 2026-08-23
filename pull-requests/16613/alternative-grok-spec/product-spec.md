---
author: lukasmasuch
created: 2026-08-23
---

# `st.card` layout container

## Summary

Add `st.card`, a layout container with an opinionated card look: rounded corners, a
light border, and a filled surface. Built-in optional slots cover the pieces that are
awkward to assemble today — a full-bleed header image, an icon, a title, a caption, and
a help tooltip. The body is a normal container, so users compose badges, text, charts,
and actions themselves.

This is a convenience container, not a widget. It does not submit values, and the card
itself is not clickable in v1.

## Problem

Cards are the default building block for dashboards, galleries, and catalogs. Material
Design treats them as a first-class component
([Cards overview](https://m3.material.io/components/cards/overview)). Streamlit apps
already fake this look at scale: borders on `st.container` / `st.columns` show up in a
substantial share of apps.

The gap is not "a box with a border." `st.container(border=True)` already does that. The
gap is a **coherent card**: a full-bleed image that ignores container padding, a
consistent title style that ellipsizes so neighboring cards line up, and a surface that
reads as a card without per-app CSS.

**Workaround today:**

```python
with st.container(border=True):
    st.image("mountain.jpg", width="stretch")
    st.subheader("Card 1")
    st.caption("A short description")
    st.write("Body text")
```

That produces padded images, heading anchors, mixed heading levels, and titles that wrap
to different heights. The usual fix is fragile `st.html` CSS that targets private class
names.

### Requests

- [#16379](https://github.com/streamlit/streamlit/issues/16379) — Add an `st.card`
  layout container (milestone 1.65). This spec's primary issue.
- [#12418](https://github.com/streamlit/streamlit/issues/12418) — Ability to set
  background of `st.container` (or perhaps support for cards). Cards as named, filled
  surfaces are one of the proposed answers.
- [#3210](https://github.com/streamlit/streamlit/issues/3210) — Add support for Card
  component.
- [#4175](https://github.com/streamlit/streamlit/issues/4175) — Border around
  `st.container` / card component. Borders shipped; the card pattern did not.

Related, not solved here:

- [#12301](https://github.com/streamlit/streamlit/issues/12301) — Add shadow around
  `st.container`.
- [#12322](https://github.com/streamlit/streamlit/issues/12322) — Add clickable actions
  to `st.metric` (clickable surfaces).

### Use cases

1. **Galleries** — apps, datasets, components, or destinations in a grid, each with a
   cover image, title, and a few badges.
2. **Dashboard cells** — charts, metrics, or filters grouped on a shared surface so the
   grid is readable without a heavy border-on-everything look.
3. **Entity summaries** — invoices, files, people, or products: icon/logo, title,
   caption, and a short body of key-value details.
4. **Catalog / BI cards** — title + help tooltip + nested chart, used next to
   `height="stretch"` so a row of cards shares one height.

## Proposal

Add `st.card` as a dedicated container command. Keep the API small. Give the chrome a
single Streamlit look rather than exposing border, background, and shadow knobs.

### API

```python
st.card(
    title: str | None = None,
    image: ImageOrNone = None,  # same types as st.image, except lists
    *,
    icon: str | None = None,
    caption: str | None = None,
    help: str | None = None,
    width: Width = "stretch",
    height: Height = "content",
) -> DeltaGenerator
```

`title` and `image` are the only positional parameters. Everything else is keyword-only.
Every parameter is optional: `st.card()` is a valid empty card.

Returns a `DeltaGenerator`, same as `st.container`. Both `with` notation and method
chaining work.

```python
with st.card("Card 1", "mountain.jpg"):
    st.badge("Star", icon=":material/star:")
    st.write("This is a card with a border. It can also have some text.")
```

### Parameters

| Parameter | Type | Default | Description |
| --------- | ---- | ------- | ----------- |
| `title` | `str \| None` | `None` | Card title. Markdown, same subset as widget labels. Single line; overflow ellipsizes. No heading anchor. |
| `image` | image-like \| `None` | `None` | Full-bleed header image. Same types as `st.image` except lists (one image only). |
| `icon` | `str \| None` | `None` | Emoji or Material icon to the left of the title, same values as `st.expander` / `st.metric` (`"🔥"` or `":material/home:"`). |
| `caption` | `str \| None` | `None` | Secondary line under the title. Markdown. Caption/secondary styling. Single line; overflow ellipsizes. |
| `help` | `str \| None` | `None` | Tooltip on the title row, same behavior as `help` on `st.metric`. |
| `width` | `"stretch"`, `"content"`, or `int` | `"stretch"` | Same semantics as `st.container`. |
| `height` | `"content"`, `"stretch"`, or `int` | `"content"` | Same semantics as `st.container`. `"stretch"` equalizes cards in a row or grid. A pixel height enables scrolling when content overflows. |

`ImageOrNone` is whatever a single `st.image` accepts today (URL, path, `Path`, bytes,
NumPy array, SVG string). Lists are rejected with a clear error — a card has one header
image.

### Visual structure

Top to bottom, omitting any slot that is unset:

```
┌──────────────────────────────────────┐
│              image                   │  ← full bleed, no padding, no toolbar
├──────────────────────────────────────┤
│ [icon]  title                    (?) │  ← help tooltip
│         caption                      │
│                                      │
│         body (user elements)         │
│                                      │
└──────────────────────────────────────┘
```

- **Image.** Flush to the card's top and side edges. Top corners follow the card radius.
  No fullscreen/toolbar chrome, no caption of its own.
- **Header.** Icon + title + caption + help. Created only when at least one of those is
  set. Icon sits to the left of the title/caption stack and is vertically centered on
  that stack. Help stays visible when the title ellipsizes.
- **Body.** Normal vertical container. Default padding matches `st.container(border=True)`.
  Users add badges, markdown, charts, buttons, nested containers, and so on.

There is no first-class footer. Action rows (buttons, icon toolbars, links) are body
content:

```python
with st.card("App Name", "preview.png", caption="Developer"):
    st.write("A short description of the app.")
    with st.container(horizontal=True):
        st.button("Open", icon=":material/open_in_new:")
        st.button("Share", icon=":material/share:", type="secondary")
```

If `title`, `icon`, `caption`, and `help` are all `None`, there is no header. If `image`
is also `None` and the body is empty, the result is still a card-shaped surface — the
dashboard-cell case from [#12418](https://github.com/streamlit/streamlit/issues/12418).

### Opinionated chrome (border, background, shadow)

**Do not add `border`, `background`, or `shadow` parameters in v1.** A card is a visual
contract. If those knobs exist, galleries drift, and `st.card` collapses into a restyling
of `st.container`.

**Recommended look** (always on):

| Token | Source | Why |
| ----- | ------ | --- |
| Rounded corners | `theme.radii.default` | Same as bordered containers |
| 1px outline | `theme.colors.borderColor` | Same as `st.container(border=True)` / `st.metric(border=True)` |
| Fill | `theme.colors.bgColor` | Named "paper" surface; shows up if the page canvas is themed darker |
| Shadow | none | Streamlit chrome is otherwise flat; [#12301](https://github.com/streamlit/streamlit/issues/12301) can stay a container/theme discussion |

This matches the gallery and invoice mockups (outline, no prominent shadow) and Material
outlined cards. Elevation (document-card mockup) and fill-without-border ("white cells on
a gray canvas") are theme problems, not per-card parameters.

`st.container(border=True)` stays the primitive. `st.card` is the named, structured
surface. An empty `st.card()` is allowed to look almost like a bordered container; the
value is the built-in image/title slots and the guarantee that every card looks the same.

Do not add a per-card color argument. [#12418](https://github.com/streamlit/streamlit/issues/12418)
already calls out that inline colors are hard to theme and hard to keep consistent.
A later `theme.cardBackgroundColor` (or similar) is the right extension if the fill needs
to diverge from `bgColor`.

**Options considered for chrome:**

**Option A: Opinionated outlined card** ✅ PREFERRED

Always border + fill + radius. No styling parameters.

- Pros: One look, small API, matches existing Streamlit surfaces, pairs with grids.
- Cons: Does not by itself create Thiago's "white cells, no borders" dashboard; that
  still needs a distinct page/canvas background (theme), not a card flag.

**Option B: Opinionated elevated card**

Fill + shadow, no border.

- Pros: Closer to some marketing/dashboard mockups.
- Cons: Shadows are a new Streamlit pattern, theming in light/dark is fiddly, and most
  reference cards here are outlined.

**Option C: Expose `border`, `background`, and/or `shadow`**

- Pros: Maximum control; closer to a generic surface API.
- Cons: Duplicates container work, invites inconsistent apps, every parameter is
  permanent. If we want generic fill/shadow, add them to `st.container` later — not to
  `st.card`.

### Image behavior

The header image is the reason this command exists. It must ignore the card's body
padding.

**Sizing (v1):** width 100% of the card, height from the image's intrinsic aspect ratio
(`object-fit: contain` / natural height). No cropping.

- Developers who want aligned galleries should use images with the same aspect ratio
  (typical for a catalog).
- Developers who need a different display height can resize the image in Python; the
  card will follow.

**Options considered for image height:**

**Option 1: Natural aspect ratio** ✅ PREFERRED for v1

- Pros: No surprise cropping; scales with card width; Python-side resize is an escape
  hatch. Simpler API.
- Cons: Mixed aspect ratios misalign titles in a row.

**Option 2: Cover crop to a default height / aspect ratio** (Thiago's favorite in the
internal spec)

Fixed height or `16:9`, `object-fit: cover`. Titles always line up; images may crop.
Almost certainly creates an `image_height` follow-up.

v1 ships Option 1. Prototype Option 2 before locking implementation if galleries with
mixed photos look poor. `image_height` stays out of v1 either way.

Lists of images, video, and a generic "media" slot are out of scope.

Use `title` (when present) as the image's accessible name; otherwise treat the image as
decorative.

### Header behavior

- **Title** uses a dedicated card-title style (visually in the subheader range, not a
  page heading). Markdown is allowed. Overflow is ellipsis, not wrap, so side-by-side
  cards share a title-row height (Thiago's review note on the internal spec).
- **Caption** is optional. Same ellipsis rule. This is the subtitle/description line in
  the mockups, named `caption` to match `st.image` / `st.caption`.
- **Icon** is emoji or Material only in v1, so `icon` matches `st.expander` and
  `st.metric`. Image logos and circular avatars are a follow-up (they would also make
  `icon` mean something wider than it does elsewhere).
- **Help** sits on the title row. If `help` is set with no `title`, still show a header
  row with the tooltip icon.
- `title=""` is treated like `title=None`.

### Container behavior

- Vertical layout only. Horizontal body content is composed with
  `st.container(horizontal=True)` (badges, button rows).
- Does not re-export `horizontal`, `gap`, `alignment`, or `key`. Wrap in a keyed
  container if CSS targeting needs a key.
- Nesting cards is allowed. Nesting is not a recommended pattern, but it should not
  error.
- `height="stretch"` grows the body; the image keeps its natural height.
- Pixel `height` scrolls the card (image + header + body) like a fixed-height
  `st.container`.
- Not a widget: no `key`/`on_click`/return value beyond the container.

### Design

Internal Figma (from the earlier image-cards spec):
[Streamlit Open Source design system, cards](https://www.figma.com/design/svukmRMf0N9yQzdv8f7sgO/Streamlit-Open-Source-design-system?node-id=3924-321050).

Reference mockups:

**Gallery with header images** — the target look for `title` + `image` + body badges.
Same outline, no shadow, full-bleed photo, ellipsizing titles:

![Four image cards in a row](./mockups/gallery-image-cards.png)

**Entity cards without images** — `icon` + `title` + body content. Shows why icon is in
v1 even without a cover image:

![Invoice cards with logos, titles, and status](./mockups/invoice-cards.png)

**Composed actions in the body** — the footer/actions in these mocks are not parameters;
they are buttons or a horizontal container inside the card:

![Card with cover image, avatar, title, caption, and a footer of icon actions](./mockups/media-header-actions.png)

![Document card with icon, title, caption, body text, and Open/Share buttons](./mockups/document-card.png)

**Broader anatomy** (media / header / body / footer). v1 implements media, header, and
body. Footer is composition, not an API slot:

![Annotated card anatomy](./mockups/anatomy-annotated.png)

Title should not render the heading-link anchor. The header image should not render the
image toolbar.

### Examples

**Simplest — empty dashboard cell:**

```python
with st.card():
    st.line_chart(df)
```

**Title only:**

```python
with st.card("Overview"):
    st.metric("Revenue", "$1.2M", "+4%")
```

**Gallery row:**

```python
cols = st.columns(4, gap="medium")
for col, name, src in zip(cols, titles, images):
    with col:
        with st.card(name, src, height="stretch"):
            with st.container(horizontal=True):
                st.badge("Star", icon=":material/star:")
                st.badge("Home", icon=":material/home:")
            st.write("This is a card with a border. It can also have some text.")
```

**Icon + caption, no image:**

```python
with st.card(
    "Tuple",
    icon=":material/apartment:",
    caption="Workspace billing",
    help="Invoices from the last 12 months.",
):
    st.write("Last invoice: December 13, 2022")
    st.write("Amount: **$2,000.00**")
```

**Method chaining:**

```python
card = st.card("Notes", width="stretch")
card.write("Hello")
```

## Alternatives considered

### New command vs. parameters on `st.container`

**Option 1: `st.card(...)`** ✅ PREFERRED

- Pros: Discoverable; matches how people name the pattern; keeps container's API from
  growing image/title/icon slots.
- Cons: Another layout command. Empty `st.card()` overlaps `st.container(border=True)`.

**Option 2: `st.container(border=True, image=..., title=...)`**

- Pros: Extend-before-inventing.
- Cons: Easy to miss; `st.container` is already crowded; a container with an image slot
  is a card whether we name it or not.

**Option 3: Only add full-bleed images to `st.image` / containers**

- Pros: Smaller change.
- Cons: Does not give a consistent title, caption, or card surface. Users still
  hand-assemble the pattern.

### `title` vs `label`

Sacred Streamlit vocabulary prefers `label` for widget text. Cards are titled surfaces,
not labeled inputs. `st.dialog` already uses `title`. The GitHub issue and internal spec
use `title`.

**Preferred: `title`.** Alternative: `label` for vocabulary purity, at the cost of
reading like a widget.

### `caption` vs `subtitle` vs omit

- `caption` — Streamlit vocabulary (`st.caption`, `st.image(caption=)`). Preferred.
- `subtitle` — Common in design systems (Dell, Material). Clearer as "the line under the
  title," but a new word.
- Omit — users call `st.caption()` in the body. That caption wraps, does not ellipsize
  with the title row, and will not keep gallery headers aligned.

`caption` is in v1 because it is one string, it is in every mockup, and omitting it
re-creates the alignment problem we are solving for `title`.

### `icon` in v1 vs later

The internal spec left `icon` out after a design pass. Later review (and the invoice /
document mockups) argued it back in. It is cheap, already specified for expanders and
metrics, and it is what makes a card feel like an entity without a cover photo.

Image avatars (chat-message style) are **not** in v1, to keep `icon` consistent.

## Out of scope

- **`image_height` / cover crop presets** — add if galleries with mixed photos need it.
- **Image / logo `icon` (avatars)** — follow-up; may want a later unification with
  `st.chat_message` avatars.
- **`subtitle` as a second text slot** — `caption` covers the one-line case; longer
  descriptions belong in the body.
- **Footer / actions parameters** — compose with `st.button`, `st.link_button`,
  `st.container(horizontal=True)`. Returning both a container and button values is messy.
- **Clickable cards** — widget-like API, unclear hit target vs inner widgets. Revisit
  with clickable containers
  ([#10678](https://github.com/streamlit/streamlit/issues/10678) has little demand).
- **`border` / `background` / `shadow` parameters** — see chrome section.
- **Per-card background color** — theme later, not an argument.
- **Horizontal / media-on-the-side cards** — Vuetify-style landscape cards. Compose or
  do a later layout variant.
- **Video / generic media slot** — header is an image only.
- **Passing through `st.container` layout kwargs** (`horizontal`, `gap`, …) — nest a
  container in the body.
- **Generic filled/shadowed `st.container`** — still the right place to finish
  [#12418](https://github.com/streamlit/streamlit/issues/12418) and
  [#12301](https://github.com/streamlit/streamlit/issues/12301) if we want those
  primitives on every container, not only cards.

## Checklist

| Item | ✅ or comment |
| ---- | ------------- |
| Works on SiS, Cloud, etc? | ✅ Layout container + existing image pipeline |
| No breaking API changes | ✅ New command |
| No new dependencies | ✅ |
| Metrics collected | ✅ `gather_metrics("card")` |
| Any security/legal impact? | ✅ Same image handling as `st.image` |
| Any docs changes needed? | ✅ New API page; mention in layout docs; gallery example |
