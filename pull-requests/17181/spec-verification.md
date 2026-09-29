# Spec verification: `dataframeHeaderTextColor`

Issue: https://github.com/streamlit/streamlit/issues/16478

## Requirements vs implementation

| Requirement | Status | Notes |
|---|---|---|
| Theme option `dataframeHeaderTextColor` | Met | `lib/streamlit/config.py`, all six theme sections |
| Complements `dataframeHeaderBackgroundColor` | Met | Same wiring path: config → proto field 66 → Emotion → glide |
| Override glide `textHeader` | Met | `useCustomTheme.ts` |
| Override glide `textGroupHeader` | Met | `useCustomTheme.ts` |
| Leave `textHeaderSelected` white | Met | Unchanged |
| Unset fallback = today's `fadedText60` | Met | `getColors.ts` default + `??` override |
| Existing apps unchanged when unset | Met | Optional proto field; empty/null skipped |
| Example TOML usage | Met | Documented in `theme.md` and config description |
| `st.table` out of scope | Met | Not changed |

## Divergences

None required. Scope followed the issue: header text only, not selected-header chrome, icons, or `st.table`.
