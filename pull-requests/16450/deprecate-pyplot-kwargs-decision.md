# Deprecate `st.pyplot` savefig kwargs

## Usage (from telemetry)

| Kwarg | Share of apps | Notes |
|---|---|---|
| `bbox_inches` | 0.55% | ~64% of those pass `"tight"` |
| `transparent` | 0.27% | |
| `dpi` | 0.21% | |

## Decision

**Do not add explicit API parameters** for these kwargs. Usage is too low to justify API surface.

**Keep existing out-of-the-box defaults** (already in place):

- `bbox_inches="tight"` — covers the majority of `bbox_inches` callers
- `dpi=200` — sharper than Matplotlib's ~100 figure default on high-DPI displays
- `format="png"` — stable raster path for image marshalling

**Do not default `transparent=True`.** Alone it does not fix dark-theme readability (tick/label colors stay dark), and flipping it would change the look of existing apps.

**Migration path** for niche savefig options: `fig.savefig(buf, ...)` + `st.image(buf)`.

## Implementation

- Deprecate `**kwargs` with removal after `2026-11-15`
- Still forward kwargs during the deprecation window
- Warning is console-only (`show_in_browser=False`), matching other parameter deprecations
