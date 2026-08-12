# Implementation plan: theme.spacingScale

## Summary

Add a main-only theme config option `theme.spacingScale` (float multiplier) that scales all rem-based `theme.spacing` tokens in the frontend so apps can use more compact (or roomier) spacing without changing `baseFontSize` (which also scales typography).

Naming: `spacingScale` (matches theming-gaps recommendations and design-token conventions). User request described this as a "spacing factor".

## Requirements

- Config: `theme.spacingScale` — positive float; unset = default scale of 1.0
- Main-only (like `baseFontSize`), not per-sidebar/light/dark section
- Apply to all rem spacing tokens (`threeXS`…`sixXL`); leave `px` and `none` unchanged
- Flow: config → CustomThemeConfig proto → createEmotionTheme
- Unit tests (Python + frontend) + E2E snapshot

## Out of scope (follow-ups)

- `density` preset enum (`compact`/`comfortable`/`spacious`)
- Scaling fixed `sizes` like `minElementHeight`, `contentMaxWidth`, `controlHeight`
- Per-section spacing overrides

## Files to modify

### Backend
- `lib/streamlit/config.py` — add `_create_theme_options("spacingScale", ...)`
- `proto/streamlit/proto/NewSession.proto` — `optional double spacing_scale = 66;`
- Run `make protobuf`

### Frontend
- `frontend/lib/src/theme/utils.ts` — scale spacing in `createEmotionTheme`
- Optionally recompute `sizes.elementHighlightHeight` / `tagMarginInsideBorder` from scaled spacing

### Tests
- `lib/tests/streamlit/config_test.py` — option inventory / section defaults
- `lib/tests/streamlit/config_util_test.py` — main_only_options
- `lib/tests/streamlit/runtime/app_session_test.py` — populate theme msg
- `lib/tests/streamlit/proto_compatibility_test.py` — field contract
- `frontend/lib/src/theme/utils.test.ts` — scaling behavior
- `e2e_playwright/theming/theme_spacing_scale.py` + `_test.py` — snapshot

## Implementation steps

1. Add proto field + config option
2. `make protobuf`
3. Scale spacing in `createEmotionTheme` (and dependent size calcs)
4. Update Python/FE unit tests
5. Add E2E theming snapshot with `STREAMLIT_THEME_SPACING_SCALE=0.75`
6. `make check` / targeted tests

## Key decisions

- Name: `spacingScale` not `spacingFactor` / `baseSpacing`
- Type: `float` / proto `double`
- Invalid/≤0: log warning, keep default spacing
- Independent of `baseFontSize` (spacing-only lever)
