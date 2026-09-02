# Spec verification — scoped and runtime theme overrides

Checked against `work-tmp/product-spec.md` and `work-tmp/tech-spec.md`.

## Requirements met

- Public `ThemeConfig` / `ThemeVariantConfig` TypedDicts, snake_case keys, `base` + one-level `light`/`dark`.
- Types exported from `streamlit` and `streamlit.typing`.
- Fail-fast validation (unknown keys, camelCase hint, colors, radii, chart palettes).
- Colors: hex, `rgb()`/`rgba()`, CSS named colors. `"green"` is CSS `#008000`.
- `st.container(theme=)`: `None` and `{}` omit `Block.theme`; non-empty mapping applies.
- Surface paint: inherit scopes paint background/text only when those tokens are set. Explicit `base` paints the variant's background and body text together so ancestor CSS cannot leak and contrast stays paired.
- Nested inherit vs explicit `base` (explicit base does not take unspecified tokens from parent Emotion).
- Theme is not an identity input; keyed container IDs stay stable.
- `st.set_page_config(..., *, theme=)`: `None` omit, `{}` present-empty (clear), mapping replace; last call wins.
- Runtime overlay is session-local, not cached as the user theme, not routed through `processThemeInput`.
- Overlay preserves `selectedTheme.name` / `displayName` and parent `themeInput` (sidebar/fonts).
- Host `SET_THEME_CONFIG` uses the derived `activeTheme`.
- Portaled descendants keep the scoped Emotion theme (unit-tested).
- Agent skills: `theme.md` runtime/scoped section; public annotation types.

## Intentional divergences

- Nested providers are **Emotion-only**. The tech spec’s BaseWeb/`basewebTheme` nesting is stale; `ThemeProvider` matches `ThemedSidebar`.
- First-paint flash for a theme set late in a run is accepted (product spec / #11920). No extra rerun is triggered to refresh `st.context.theme.type` in the same Python run.
- Adding/removing a scoped override remounts `FlexBoxContainer`. Widget IDs (and session state) stay stable; frontend-only view state (e.g. Plotly zoom) may reset. Changing the mapping while a themed container stays mounted does not remount.

## Out of scope (not implemented)

Fonts/`base_font_size`, sidebar sections, recursive light/dark, per-widget `theme=`, toast/balloons/snow, arbitrary CSS, WCAG auto-warnings, `st.theme(...)`.
