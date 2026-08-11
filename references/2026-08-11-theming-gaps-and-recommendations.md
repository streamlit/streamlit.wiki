# Streamlit theming: gaps and ranked recommendations

A combined, evidence-backed audit of what the Streamlit native theming system
(`[theme]` in `config.toml`) can and cannot express today, and a **ranked list
of additions** that would unlock genuinely modern, brand-accurate design systems
(Linear / Stripe / Apple / Vercel-class), not just recolored defaults.

This synthesizes three independent reviews (Opus, Grok, GPT-5.6) plus a live
stress test, and reconciles them into one prioritized backlog. It supersedes the
older external note
[`theming-next-steps.md`](https://github.com/lukasmasuch/st-theme-gallery/blob/main/specs/theming-next-steps.md),
much of which has since shipped.

## Bottom line

Streamlit's theming is **palette-rich but material-, behavior-, and layout-poor.**
Of the ~50 configurable options today, the large majority are color/palette
related. Branding varies enormously across the
[72-theme gallery](https://github.com/lukasmasuch/st-theme-gallery/tree/main/themes)
(distinct primary colors, fonts, radii), yet the **component anatomy is identical**
in every theme. The four axes that separate a modern product UI from a "Streamlit
skin" are exactly the ones that are not themeable:

1. **Elevation / surfaces** (depth, cards, glass, overlays)
2. **Interaction state & control roles** (button/input/hover/active/disabled/focus)
3. **Density / spacing** (compact cockpits vs. editorial air)
4. **Foreground hierarchy & type micro-rhythm** (muted text, tracking, line-height, transform)

Two of these (shadows, spacing) already exist as internal design tokens, so
exposing them is comparatively cheap. There are also **two outright accessibility
bugs** (below) that are the cheapest, highest-value wins.

## Methodology / evidence base

- **Option inventory:** current options enumerated from `lib/streamlit/config.py`
  and the authoritative proto contract `proto/streamlit/proto/NewSession.proto`
  (`message CustomThemeConfig`).
- **Gallery analysis:** option-usage frequency across all 72 gallery themes; none
  use custom CSS, so the gallery is a clean signal of native-only expressiveness.
- **Live stress test:** limit-push themes (glass/aurora, dense BI cockpit,
  editorial serif, pastel SaaS, neon cyber) rendered against a widgets / metrics /
  tables / charts showcase via `make debug` + Playwright screenshots.
- **Code anchors verified** (paths + behavior confirmed in this branch):
  - Primary button hardcodes white text and a fixed 15% hover-darken:
    `frontend/lib/src/components/shared/BaseButton/styled-components.ts` — `StyledPrimaryButton` (`color: theme.colors.white`, `darken(theme.colors.primary, 0.15)`).
  - Dataframe header text is derived faded body text, independent of header bg:
    `frontend/lib/src/components/widgets/DataFrame/hooks/useCustomTheme.ts` — `textHeader: theme.colors.fadedText60`.
  - Elevation shadows are fixed and auto-selected by background luminance; only
    focus-ring shadows are color-derived; nothing is user-configurable and normal
    bordered containers get no elevation:
    `frontend/lib/src/theme/getShadows.ts` + `frontend/lib/src/theme/emotionBaseTheme/elevationShadows.ts`.
  - Content width and control heights are fixed and do not scale with
    `baseFontSize`: `frontend/lib/src/theme/primitives/sizes.ts` (`contentMaxWidth: "736px"`, `minElementHeight: "2.5rem"`).
  - Spacing / line-height tokens exist but are fixed:
    `frontend/lib/src/theme/primitives/spacing.ts`, `.../primitives/typography.ts`
    (`lineHeights`). `letterSpacing` does not exist anywhere in the theme (net-new).

## What already works well (don't re-propose)

The system has advanced substantially since the old note. Already shipped and
solid:

- **Color + semantic palette:** `primaryColor`, `background/secondaryBackground/text`,
  `red/orange/yellow/green/blue/violet/gray` each with `…BackgroundColor` and
  `…TextColor` variants, `linkColor`, `linkUnderline`, `codeTextColor`,
  `codeBackgroundColor`, `borderColor`.
- **Typography:** `font` / `headingFont` / `codeFont` (built-in, Google Fonts, or
  self-hosted `fontFaces`), `baseFontSize`, `baseFontWeight`, `headingFontSizes`,
  `headingFontWeights`, `codeFontSize`, `codeFontWeight`, `metricValueFontSize`,
  `metricValueFontWeight`.
- **Shape:** `baseRadius`, `buttonRadius`, `showWidgetBorder`, `showSidebarBorder`.
- **Data/charts:** `dataframeHeaderBackgroundColor`, `dataframeBorderColor`,
  `chartCategoricalColors`, `chartSequentialColors`, `chartDivergingColors`.
- **Structure:** theme inheritance (`base` = built-in / file / URL), independent
  `[theme.sidebar]`, and full `[theme.light]` / `[theme.dark]` (+ their sidebars).

Gallery under-use worth noting (docs/education opportunity, not a gap):
`metricValueFontSize/Weight` and `chartDivergingColors` are barely used.

---

## Ship-first: two accessibility correctness bugs

These are small, self-contained, and fix real WCAG failures across existing
themes. They should precede the larger epics.

### QW-1 — On-primary foreground + hover/active (`primaryForegroundColor`)

Primary buttons always render **white** text and a fixed 15% hover-darken. Auto
white text fails contrast for any light/mid-tone primary.

- Evidence: in the gallery, a large share of primary colors fall below 4.5:1
  against white and many below 3:1 (e.g. Hugging Face yellow ≈1.45:1, Power BI
  gold ≈1.6:1; neon/pastel primaries measured ~1.8–2.7:1). Verified in
  `BaseButton/styled-components.ts`.
- Scope: the token should apply to **every "on-primary" surface** — primary
  buttons, selected multiselect/pills, calendar selection, etc. — not just buttons.

```toml
primaryForegroundColor = "#111827"   # text/icon color on primary surfaces
primaryHoverColor      = "#EAB308"   # optional explicit hover bg
primaryActiveColor     = "#CA8A04"   # optional explicit active bg
```

### QW-2 — Dataframe header foreground (`dataframeHeaderTextColor`)

`dataframeHeaderBackgroundColor` exists, but header text is always
`fadedText60` derived from body `textColor`, so a custom/tinted/dark header
background often has weak or unreadable header text (Windows-95 theme is the
clearest failure). Verified in `DataFrame/hooks/useCustomTheme.ts`.

```toml
dataframeHeaderTextColor  = "#ffffff"
dataframeHeaderFontWeight = 600
```

---

## Ranked epics

Effort key: **Low** = internal token already exists, mostly plumb to config;
**Med** = new tokens + apply across components; **High** = new structural concept.

| Rank | Epic | Effort | Why it matters (unlocks) |
|------|------|--------|--------------------------|
| 1 | Surface & elevation system | Med (shadow tokens exist) | Bento/card dashboards, Material depth, floating cards, modals, glassmorphism |
| 2 | Control roles & interaction states | Med | Brand-accurate buttons/inputs, hover/active/disabled, accessible focus rings |
| 3 | Density & spacing scale | High (spacing tokens exist, sizes fixed) | Dense BI cockpits, spacious editorial apps, compact admin tools |
| 4 | Foreground hierarchy & type rhythm | Low–Med (line-height exists; letter-spacing net-new) | Modern SaaS type, luxury/editorial, clear info hierarchy |
| 5 | Component appearance variants | Med–High | Pill/filled tabs, outlined inputs, card containers, distinct nav |
| 6 | Shape & detail decoupling | Low–Med | Per-component radius, border width/style, dividers |
| 7 | Dataframe & chart chrome | Med | Designed data products vs. recolored default tables/charts |
| 8 | Layered / gradient / image backgrounds | Med | Aurora/sunset/hero surfaces, subtle app-level depth |

### 1. Surface & elevation system — biggest single visual-variety win

Today there is effectively only "page" and "widget" background; there is no
distinct **card/elevated/overlay** surface and no configurable shadow. The glass
test stayed a flat, rounded-border dark UI. Internal elevation tokens exist but
are fixed and unexposed.

```toml
surfaceColor          = "#ffffff"              # cards / bordered containers
elevatedSurfaceColor  = "#ffffff"              # popovers / raised cards
overlaySurfaceColor   = "rgba(255,255,255,0.85)"   # dialogs / menus
containerBorderColor  = "#e5e7eb"              # decouple from global borderColor
surfaceShadow         = "medium"               # none | low | medium | high
overlayShadow         = "high"
surfaceBackdropBlur   = "12px"                 # enables true glass
# Simple alternative: shadowColor + elevation = "none|sm|md|lg"
```

### 2. Control roles & interaction states

`primaryColor` is overloaded (buttons, focus, selection, tabs, chart accents) and
`secondaryBackgroundColor` drives inputs, menus, selection regions, and fallbacks.
There is no input-specific surface, no placeholder color, and focus rings derive
only from `primaryColor` (weak/garish for pastel/neon primaries). Inputs disappear
into forms/sidebars because inputs and their container share one color.

```toml
inputBackgroundColor       = "#ffffff"
inputTextColor             = "#111827"
inputPlaceholderColor      = "#6b7280"
inputBorderColor           = "#d1d5db"
inputHoverBorderColor      = "#9ca3af"
inputFocusBorderColor      = "#2563eb"

focusRingColor             = "#2563eb"
focusRingWidth             = "2px"
focusRingOffset            = "2px"

secondaryButtonBackgroundColor      = "#ffffff"
secondaryButtonHoverBackgroundColor = "#f3f4f6"
disabledForegroundColor    = "#9ca3af"
disabledBackgroundColor    = "#f3f4f6"
```

Design guidance: prefer a semantic default that derives sensibly, with these as
**optional overrides**, to avoid an explosion of required flat options.

### 3. Density & spacing scale

The dense-cockpit test could only shrink via `baseFontSize`, which scales text and
some spacing together while `contentMaxWidth: 736px` and fixed control heights stay
put. No lever tightens block gaps or widget padding.

```toml
density           = "compact"   # compact | comfortable | spacious  (approachable preset)
spacingScale      = 0.875       # advanced multiplier over the spacing scale
controlHeight     = "2rem"
contentMaxWidth   = "90rem"
dataframeRowHeight = "1.75rem"
```

### 4. Foreground hierarchy & typographic rhythm

Typography is strong, but secondary text is a derived `fadedText60` (not settable),
and headings can't be tracked, tightened, or uppercased — blocking Linear-tight and
IBM/Blackstone-uppercase looks. `letterSpacing` is net-new; line-height tokens exist
but are fixed.

```toml
headingColor         = "#111827"
mutedTextColor       = "#6b7280"   # captions, help, secondary labels
captionTextColor     = "#9ca3af"
placeholderTextColor = "#9ca3af"

baseLineHeight        = 1.55
baseLetterSpacing     = "-0.005em"
headingLineHeight     = 1.1
headingLetterSpacing  = "-0.025em"
headingTextTransform  = "none"     # none | uppercase | capitalize | lowercase
```

### 5. Component appearance variants

Color alone can't make tabs/nav/containers/inputs belong to different design
systems. A few appearance enums add more variety than dozens of extra colors.

```toml
tabStyle       = "pill"      # underline | pill | filled
inputStyle     = "outlined"  # filled | outlined | underlined
containerStyle = "elevated"  # plain | outlined | filled | elevated
navigationStyle = "pill"     # plain | pill | filled
```

### 6. Shape & detail decoupling

`baseRadius` affects many unrelated elements; `buttonRadius` is the only exception.
There is no border-width/style or divider control.

```toml
borderWidth   = "1px"
dividerColor  = "#e5e7eb"
dividerWidth  = "1px"
inputRadius   = "6px"        # decouple inputs/alerts/pills from baseRadius
surfaceRadius = "12px"       # card radius distinct from control radius
```

### 7. Dataframe & chart chrome

Beyond the QW-2 header fix, tables and charts still read as recolored defaults.

```toml
dataframeAlternateRowColor = "#f8fafc"   # zebra
dataframeRowHoverColor     = "#f1f5f9"
dataframeCellPadding       = "8px 12px"
dataframeGridColor         = "#e5e7eb"

chartBackgroundColor       = "transparent"
chartGridColor             = "#e5e7eb"
chartAxisTextColor         = "#64748b"
chartTooltipBackgroundColor = "#111827"
chartTooltipTextColor      = "#ffffff"
```

### 8. Layered / gradient / image backgrounds

`backgroundColor` is a single solid; there is no gradient, image, or app-level
accent, so aurora/sunset/hero surfaces and subtle depth are impossible natively.
Lower priority than the above but the clearest blocker for "wow" landing surfaces.

---

## Medium / long-tail items (lower priority)

- Hover system beyond buttons: link hover, table row hover, generic surface hover.
- Chat / toast / metric-delta surfaces still read as "default Streamlit" even in
  strong themes (give them themeable surfaces).
- Scrollbar styling (track/thumb/hover/width).
- Transition duration + `prefers-reduced-motion` respect.
- Explicit `success/warning/info/error` aliases decoupled from the red/green/blue/
  yellow palette.

---

## Recommended sequencing

1. **Quick wins first:** QW-1 (`primaryForegroundColor` + hover/active) and QW-2
   (`dataframeHeaderTextColor` + weight). Small, fixes real WCAG failures, high
   visible payoff.
2. **Then the three flagship epics** (consensus across all three reviews) that move
   Streamlit from "many recolorings of one design system" to genuinely different
   modern design systems:
   - Epic A: **Surfaces + elevation** (rank 1)
   - Epic B: **Semantic foregrounds + full interaction states** (ranks 2 & 4-foreground)
   - Epic C: **Density/spacing + typographic rhythm** (ranks 3 & 4-rhythm)
3. **Then** component variants, shape decoupling, and data/chart chrome as
   follow-ups.

## Appendix: reconciliation of the three reviews

- **High agreement** across all three on: on-primary foreground/hover, dataframe
  header text, elevation/shadows, input surface + focus tokens, density/spacing,
  and letter-spacing/line-height/text-transform. These form the ranked epics above.
- **Grok** contributed the WCAG contrast measurements on gallery primaries and the
  tab-chrome (pill/segmented) gap.
- **GPT-5.6** contributed the "surface vs. control vs. density vs. foreground"
  framing, exact code anchors for the two correctness bugs, and the
  component-variant enums.
- **Opus** contributed the internal-token audit (shadows/spacing/line-height exist
  but are fixed/unexposed; `letterSpacing` is net-new), which sets the effort
  ratings, plus the layered/gradient background gap.
- **Vs. the old `theming-next-steps.md`:** its direction still holds, but semantic
  status colors, heading/code/metric typography, button radius, dataframe header
  background, chart palettes, inheritance, light/dark, and sidebar variants are now
  **done**. The still-open asks — button foreground/states, dataframe header
  foreground, elevation, input states, focus rings, letter-spacing/line-height/
  transform, tabs, density, hover — remain the real ceiling.
