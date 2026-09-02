# Scoped and Runtime Theme Overrides — Implementation Plan

Author: research pass against `lukasmasuch/scoped-runtime-themes` (based on `origin/develop`).
Specs: `work-tmp/product-spec.md`, `work-tmp/tech-spec.md`.
Status: research only — do not implement from this document without a follow-up implementation task.

---

## 1. Feature requirements (from specs)

Add one typed mapping, `ThemeConfig`, to two existing commands:

- `st.container(theme=...)` — scoped override for that container subtree (surface + descendants).
- `st.set_page_config(theme=...)` — session-local runtime overlay on the selected app theme.

Both use the same audited subset of `config.toml` tokens (snake_case Python keys), optional `light`/`dark` sections, and `base` of `"inherit"` | `"light"` | `"dark"`. Invalid keys/values raise `StreamlitAPIException` subclasses (fail-fast). No raw CSS, no fonts, no sidebar section, no recursive variants.

### Behavior that must be preserved

| Value | `st.set_page_config` | `st.container` |
|---|---|---|
| `None` (default) | Keep previous runtime overlay | No scoped override |
| `{}` | Clear runtime overlay | No scoped override |
| `{...}` non-empty | Replace overlay entirely | Apply scoped override |

- Theme changes must not reset widget identity or state.
- `st.context.theme.type` reflects the effective page theme on the **next** client-originated rerun, not the current Python run.
- Runtime overlay is session-local (websocket lifetime), not written to `config.toml`, not persisted by Streamlit.
- Navigation inherits the overlay until a page replaces or clears it (same as other additive `set_page_config` fields).
- A primary-only scoped override must not paint an opaque container background.
- Portaled descendants (select menus, tooltips, popover bodies) keep the scoped Emotion theme.

### Out of scope (do not implement)

Fonts/`base_font_size`, sidebar sections, recursive light/dark, `theme=` on columns/tabs/expander/every widget, toast/balloons/snow, arbitrary CSS, WCAG auto-warnings, `st.theme(...)`.

---

## 2. Relevant existing patterns

### Protobuf

- `proto/streamlit/proto/NewSession.proto`
  - `CustomThemeConfig` lives here and **must stay here**. Comment at top: external services consume `NewSession`; do not move the message.
  - `base` is a **non-optional** proto3 enum (`LIGHT = 0`, `DARK = 1`). Unset is indistinguishable from `LIGHT`. This is why the spec introduces `ThemeOverride` with `optional CustomThemeConfig.BaseTheme base`.
  - Visual tokens used by this feature are already `optional` (`show_widget_border`, `link_underline`, `base_radius`, color strings, chart arrays). Explicit `false`/empty is distinguishable from omitted.
  - Nested `optional CustomThemeConfig light = 60` / `dark = 61` already exist — reuse for one-level variant sections.
  - Comment: `// Next ID: 66` (no new field on `CustomThemeConfig` itself).
- `proto/streamlit/proto/Block.proto`
  - `st.container` writes `flex_container` (field 13) plus `id` (12), `height_config` (14), `width_config` (15), `autoscroll` (16).
  - Comment: `// Next ID: 18` → **`theme = 18`**, then next ID 19.
- `proto/streamlit/proto/PageConfig.proto`
  - Additive presence already uses sentinels (`LAYOUT_UNSET = 2`, `SIDEBAR_UNSET = 3`) and optional messages (`optional SidebarWidthConfig initial_sidebar_width = 6`).
  - Next field number is **7** → **`ThemeOverride theme = 7`**.
- `proto/streamlit/proto/ForwardMsg.proto` already imports both `NewSession.proto` and `PageConfig.proto`. `Delta.proto` imports `Block.proto`. Adding `import "streamlit/proto/NewSession.proto"` to `Block.proto` and `PageConfig.proto` does **not** create a cycle.
- Do **not** extract `Theme.proto` in this iteration (spec: would change `CustomThemeConfig` wire location).

### Backend — container

- `LayoutsMixin.container` in `lib/streamlit/elements/layouts.py` (`@gather_metrics("container")`).
  - Signature is already keyword-only after `*`.
  - Builds `BlockProto()`, sets `flex_container`, width/height, optional `autoscroll`.
  - ID (only when `key` is set):

    ```python
    block_proto.id = compute_and_register_element_id(
        "container", user_key=key, dg=None, key_as_main_identity=False
    )
    ```

    No extra kwargs today, so ID is `element_type + user_key + active_script_hash`. **Do not pass `theme` into this call.**
  - Returns `self.dg._block(block_proto)`.

### Backend — page config

- `set_page_config` in `lib/streamlit/commands/page_config.py` (`@gather_metrics("set_page_config")`).
  - Builds `ForwardProto()`, writes only provided fields, `ctx.enqueue(msg)`.
  - Additive presence:
    - `layout is None` → `LAYOUT_UNSET`
    - `initial_sidebar_state is None` → `SIDEBAR_UNSET`
    - `page_title`/`page_icon`/`menu_items` omitted unless not `None`
  - Empty-but-present pattern already used for menu items: `menu_items_proto.clear_about_md = True` and `block_proto.tab_container.SetInParent()` in `layouts.py`.
  - `theme=None` must follow the “omit field” pattern; `theme={}` must follow `SetInParent()` so the frontend sees a present empty message.
  - All current parameters are positional-or-keyword. Add `theme` as **keyword-only** (`*` before it, after existing params) per the product spec, without making existing params keyword-only.

### Backend — public exports

- `lib/streamlit/__init__.py` re-exports commands with `from x import y as y` so mypy `--strict` (no implicit reexport) works. Same pattern for `ThemeConfig` / `ThemeVariantConfig`.
- `lib/streamlit/typing.py` is the curated public annotation namespace (`from streamlit.typing import UploadedFile`). Today it only re-exports **runtime return/state classes**, not input TypedDicts. Product spec wants `from streamlit import ThemeConfig`; agent-skill AGENTS.md also requires the public-annotation-types table. Export from **both** places.
- `lib/streamlit/column_config.py` is the closest TypedDict-adjacent public module, but those TypedDicts are **not** re-exported at the top level. Do not put `ThemeConfig` only under a subpackage — the spec is explicit about top-level import.

### Backend — theme validation (config.toml path — reuse rules, not warn-and-continue)

- `lib/streamlit/runtime/app_session.py`
  - `_populate_theme_msg(msg, section="theme")` copies config options onto `CustomThemeConfig` via `setattr(msg, to_snake_case(option_name), option_val)`.
  - `_parse_and_populate_chart_colors(..., required_length=10)` for sequential and diverging; categorical has no required length. Invalid length **logs and skips** — API path must **raise** instead.
  - `base` map: `{"light": LIGHT, "dark": DARK}`; invalid base logs and falls back to LIGHT. API path must raise. `"inherit"` does not exist in config.toml.
- `lib/streamlit/config.py` documents radius literals (`none/small/medium/large/full` or `px`/`rem`) and chart palette lengths.
- `lib/streamlit/config_util.py` `_validate_color_value` uses `is_css_color_like` and **warns** on named colors like `"green"` (that helper is hex/`rgb()`/`rgba()` only). API path must **accept** CSS named colors and reject everything else.
- `lib/streamlit/runtime/theme_util.py` is font-source parsing only — not relevant (fonts are out of scope).
- `lib/streamlit/elements/lib/color_util.py`
  - `is_hex_color_like`, `_is_cssrgb_color_like`, `is_css_color_like` — reuse for hex/`rgb()`/`rgba()`.
  - `BUILTIN_COLOR_NAMES` is Streamlit’s **semantic** palette (`red`/`green`/`primary`). Product spec: `"green"` is a **W3C/CSS named color**, not this palette. Do not treat semantic names as a special case.
  - `StreamlitInvalidColorError` currently documents hex and RGB tuples only — too narrow for this API. Prefer `StreamlitValueError` with an explicit format list.
- `lib/streamlit/string_util.py` `to_snake_case` — use to suggest `primaryColor` → `primary_color`.
- Errors: prefer `StreamlitValueError` / `StreamlitInvalidParameterTypeError` over a new theme-exception type. `StreamlitInvalidThemeOptionError` is for `config.toml` files; do not reuse it for `st.*` validation.

### Backend — identity

- `compute_and_register_element_id` in `lib/streamlit/elements/lib/utils.py`. Widget IDs include element type, key, `active_script_hash`, optionally form/sidebar and command kwargs. **Parent container theme is not an input.** Changing a container’s theme cannot change descendant widget IDs as long as the container ID stays stable.
- Architecture reference: `.claude/skills/understanding-streamlit-architecture/references/element-identity.md`.

### Frontend — theming (important spec drift)

The tech spec describes `ThemeProvider` nesting Emotion **and BaseWeb**, and `createTheme` returning `basewebTheme`. **That is stale.** Current code:

- `frontend/lib/src/components/core/ThemeProvider.tsx` — Emotion `ThemeProvider` only.
- `frontend/lib/src/RootStyleProvider.tsx` — Emotion cache + `EmotionThemeProvider` + `Global` (`globalStyles`). No BaseWeb.
- `frontend/lib/src/theme/types.ts` `ThemeConfig` is `{ name, displayName?, emotion, themeInput? }` — **no `basewebTheme`**.
- Repo-wide search: **no `baseui` / `BaseProvider` / `basewebTheme`**.

Implement nested providers as **Emotion only**, matching `ThemedSidebar`.

Other frontend primitives to reuse:

- `ThemedSidebar` (`frontend/app/src/components/Sidebar/ThemedSidebar.tsx`): `createSidebarTheme(activeTheme)` then `<ThemeProvider theme={sidebarTheme.emotion}>`. Proof that a derived theme can be confined to a subtree. Nested scoped containers inside the sidebar must use `useEmotionTheme()` (the sidebar emotion), **not** `ThemeContext.activeTheme`.
- `createTheme(themeName, themeInput, baseThemeConfig?, inSidebar=false)` in `frontend/lib/src/theme/utils.ts` (~line 1131). Completes a partial `CustomThemeConfig` from `toThemeInput(base.emotion)` (only 4 colors + bodyFont) then `createEmotionTheme(completed, startingTheme)` which overlays onto the **full parent emotion**. Unspecified tokens therefore inherit from `baseThemeConfig.emotion`. Pass `inSidebar` through (`{ emotion: { inSidebar } }`).
- `createEmotionTheme(themeInput, baseThemeConfig)` (~line 696). Parses colors via private `parseColor` → `isColor` (browser `Option().style`, accepts `hsl()`, `currentColor`, `transparent`). **Do not use `isColor` for this API’s allowlist.**
- `parseRadius(radius)` (exported, ~line 416): `none/small/medium/large/full` or `rem`/`px`/bare number-as-px. Invalid → `[undefined, unit]`; `createEmotionTheme` logs and falls back. API path must reject before enqueueing; frontend overlay path can still log-and-fallback as defense in depth.
- `handleSectionInheritance(themeInput, "light"|"dark")` (~line 1418): merge shared + variant with `mergeWith(..., skipProtobufDefaults)`, set `base` last.
- `skipProtobufDefaults` (~line 1388): **not exported**. Skips `""`, `null`, empty arrays; replaces non-empty arrays atomically; does **not** skip `false`. Export it (or a shared helper) for override merges.
- `hasThemeSectionConfigs` (~line 1465): treat empty arrays as “no config”.
- `createCustomThemes` / `createSidebarTheme` — static NewSession path. Runtime overlay must **not** go through `App.processThemeInput`.
- `useEmotionTheme()` in `frontend/lib/src/hooks/useEmotionTheme.ts`.
- `ThemeContext` in `frontend/lib/src/components/core/ThemeContext.tsx`: `activeTheme`, `setTheme`, `availableThemes`. Consumed by `ThemedSidebar`, `MainMenu`, `AppView`.
- `useThemeManager` in `frontend/app/src/util/useThemeManager.ts`: single `theme` state (this becomes `selectedTheme`). `applyTheme` persists via `setCachedThemeSelection`. Auto/system listeners update that state. Returns `ThemeManager { activeTheme, availableThemes, setTheme, addThemes, setFonts, setImportedTheme }`.
- `getThemeSelectionFromThemeConfig` maps **theme `name`** (`Light` / `Dark` / `Custom Theme Light` / `CUSTOM_THEME_AUTO_NAME` / …) to the menu radio. Runtime overlay **must preserve `name` and `displayName`** from `selectedTheme` or the menu will show the wrong selection.
- `App.handlePageConfigChanged` (`frontend/app/src/App.tsx` ~1166): additive updates; ignores `LAYOUT_UNSET` / `SIDEBAR_UNSET`; `initialSidebarWidth?.pixelWidth !== undefined` for optional-message presence.
- `App.processThemeInput` (~1888): rebuilds available/custom themes from `NewSession.customTheme`. Runs on **every** `handleNewSession` (~1530). Do not feed runtime overlays through this.
- `App.setAndSendTheme` (~1859): `setTheme` + immediate `SET_THEME_CONFIG` using the **argument’s** emotion (not a derived overlay). Must be updated to send the **effective** theme.
- `App.getThemeColorScheme` (~2631): `hasLightBackgroundColor(activeTheme.emotion)` → `"light"`/`"dark"`, sent on rerun as `contextInfo.colorScheme` (~2333). `st.context.theme` in `lib/streamlit/runtime/context.py` reads `ctx.context_info.color_scheme`.
- Charts / components already consume local Emotion:
  - Plotly: `frontend/lib/src/components/elements/PlotlyChart/CustomTheme.tsx`
  - Vega: `frontend/lib/src/components/elements/ArrowVegaLiteChart/CustomTheme.tsx`
  - DataFrame: `useCustomTheme`
  - CCv1: `sendRenderMessage(..., theme)` uses `toExportedTheme(theme)` from the rendering Emotion theme
  - CCv2: `extractComponentsV2Theme(theme)` + `ThemeCssProvider`
- Portals: `FloatingPortal` with `FLOATING_OVERLAY_PORTAL_ID`. React context still follows the creating tree (feasibility spike already verified this).

### Frontend — layout / blocks

- `BlockNodeRenderer` in `frontend/lib/src/components/core/Block/Block.tsx` (~252). Flex containers assigned at ~343:

  ```tsx
  if (checkFlexContainerBackwardsCompatibile(node.deltaBlock)) {
    containerElement = <FlexBoxContainer {...childProps} />
  }
  ```

  Then wrapped in `StyledLayoutWrapper` (~475). Wrap **`FlexBoxContainer`**, not `ChildRenderer` and not only the layout wrapper, so border/radius/gap/surface use the scoped theme.
- `FlexBoxContainer` (~160) renders `StyledFlexContainerBlock` with `border`, `gap`, `align`, `justify`. **No background/color today.**
- `StyledFlexContainerBlock` in `frontend/lib/src/components/core/Block/styled-components.ts` (~288). Border uses `theme.colors.borderColor` and `theme.radii.default`. Add optional surface props; do not change default padding (border path already pads).
- `RenderNodeVisitor` keys blocks by `node.deltaBlock.id` when present, else index. Widgets key by `getElementId`. Stable IDs survive remounts via `WidgetStateManager`.

### Tests already in tree

- Python: `lib/tests/streamlit/elements/layouts_test.py` (container proto, keyed ID), `lib/tests/streamlit/commands/page_config_test.py` (unset sentinels, empty menu dict).
- Typing: `lib/tests/streamlit/typing/columns_types.py` (`LayoutsMixin().container(...)`), `lib/tests/streamlit/typing/set_page_config_types.py`.
- Frontend: `frontend/lib/src/theme/utils.test.ts` (createTheme / inheritance / radius / charts), `frontend/app/src/util/useThemeManager.test.ts`, `frontend/lib/src/components/core/Block/Block.test.tsx`, `frontend/app/src/components/Sidebar/ThemedSidebar.test.tsx`, `frontend/app/src/App.test.tsx` (`handlePageConfigChanged`, `processThemeInput`).
- E2E: `e2e_playwright/st_container.py` + `_test.py`, `e2e_playwright/st_set_page_config.py` + `_test.py`, `e2e_playwright/theming/*`.

### Agent skills (must update)

- `lib/streamlit/.agents/skills/developing-with-streamlit/references/theme.md` — currently config.toml-only; “no CSS unless asked”; `st.context.theme.type`.
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/api-reference.md` — public `st` table (no per-parameter detail) + **Public annotation types**.
- `lib/streamlit/.agents/skills/developing-with-streamlit/SKILL.md` — routing already points theming to `theme.md`.
- Optional: architecture skill theming glossary line in `.claude/skills/understanding-streamlit-architecture/SKILL.md`.

---

## 3. Files to create or modify

### Protobuf

| File | Change |
|---|---|
| `proto/streamlit/proto/NewSession.proto` | Add `message ThemeOverride` next to `CustomThemeConfig`. |
| `proto/streamlit/proto/Block.proto` | `import "streamlit/proto/NewSession.proto"`; `ThemeOverride theme = 18`; next ID 19. |
| `proto/streamlit/proto/PageConfig.proto` | Same import; `ThemeOverride theme = 7`; add `// Next ID: 8`. |
| Generated | `make protobuf` → `lib/streamlit/proto/*_pb2.py(.pyi)`, `frontend/protobuf/proto.js` + `proto.d.ts`. Do not hand-edit generated files. |

### Backend (create)

| File | Purpose |
|---|---|
| `lib/streamlit/elements/lib/theme_utils.py` | `ThemeVariantConfig` / `ThemeConfig` TypedDicts, allowlists, validators, `populate_theme_override(proto, mapping) -> ThemeOverride \| None`. |

### Backend (modify)

| File | Change |
|---|---|
| `lib/streamlit/elements/layouts.py` | Keyword-only `theme: ThemeConfig \| None = None`; serialize onto `block_proto.theme`; docstring. |
| `lib/streamlit/commands/page_config.py` | Keyword-only `theme`; presence semantics; docstring. |
| `lib/streamlit/__init__.py` | `from streamlit.elements.lib.theme_utils import ThemeConfig as ThemeConfig, ThemeVariantConfig as ThemeVariantConfig`. |
| `lib/streamlit/typing.py` | Re-export both types; add to `__all__`. |
| `lib/streamlit/elements/lib/color_util.py` | Add CSS named-color frozenset + `is_theme_api_color(value) -> bool` (hex / rgb() / rgba() / named). Do not change `is_css_color_like` (config.toml path). |

### Frontend (create)

| File | Purpose |
|---|---|
| `frontend/lib/src/theme/cssNamedColors.ts` | CSS Color Module Level 4 name set (case-insensitive). Mirror Python. Exclude `transparent` / `currentColor`. |
| `frontend/lib/src/theme/createThemeFromOverride.ts` | Pure `createThemeFromOverride(override, parentEmotion, availableThemes, options?: { inSidebar?, preserveName? })`. |
| `frontend/lib/src/theme/createThemeFromOverride.test.ts` | Merge, explicit base, inSidebar, skip defaults, light/dark switch. |
| `frontend/lib/src/components/core/ScopedThemeProvider.tsx` | Nested Emotion `ThemeProvider`. |
| `frontend/lib/src/components/core/ScopedThemeProvider.test.tsx` | Sibling isolation, portal child, inherit vs explicit base. |

No barrel `index.ts` (frontend AGENTS.md). Export new helpers from `frontend/lib/src/index.ts` only if `app/` needs them (`createThemeFromOverride` is needed by `useThemeManager`).

### Frontend (modify)

| File | Change |
|---|---|
| `frontend/lib/src/theme/utils.ts` | Export `skipProtobufDefaults` (or move it next to `createThemeFromOverride`). Optionally export a stricter `isThemeApiColor` that does **not** call `isColor`. |
| `frontend/lib/src/components/core/Block/Block.tsx` | Wrap themed `FlexBoxContainer` in `ScopedThemeProvider`; pass surface-gating flags into `FlexBoxContainer`. |
| `frontend/lib/src/components/core/Block/styled-components.ts` | Optional `backgroundColor` / `color` on `StyledFlexContainerBlock`. |
| `frontend/lib/src/components/core/Block/Block.test.tsx` | Surface gating + provider wrap. |
| `frontend/app/src/util/useThemeManager.ts` | Split `selectedTheme` vs `runtimeOverride`; derive `activeTheme`; `setRuntimeOverride`. |
| `frontend/app/src/util/useThemeManager.test.ts` | Overlay replace/clear, menu selection, static refresh, name preservation. |
| `frontend/app/src/App.tsx` | Handle `pageConfig.theme` presence; send `SET_THEME_CONFIG` from **effective** theme; do not call `processThemeInput` for runtime overlays. |
| `frontend/app/src/App.test.tsx` | PageConfig theme cases + host message uses overlay. |
| `frontend/lib/src/index.ts` | Export `createThemeFromOverride` (and types if needed). |

`ThemedSidebar`, charts, CCv1/v2, and `getThemeColorScheme` need **no structural change** if they already read `ThemeContext.activeTheme` / `useEmotionTheme()`. Verify with tests.

### Tests (create)

| File | Layer |
|---|---|
| `lib/tests/streamlit/elements/lib/theme_utils_test.py` | Serializer / validation. |
| `lib/tests/streamlit/typing/theme_config_types.py` | `from streamlit import ThemeConfig` and `from streamlit.typing import ThemeConfig`. |
| `e2e_playwright/st_theme_overrides.py` | Aggregated app. |
| `e2e_playwright/st_theme_overrides_test.py` | Playwright scenarios. |

### Tests (modify)

| File | Change |
|---|---|
| `lib/tests/streamlit/elements/layouts_test.py` | Theme proto, `None`/`{}` omit, keyed ID stability. |
| `lib/tests/streamlit/commands/page_config_test.py` | `HasField("theme")` for None / {} / mapping. |
| `lib/tests/streamlit/typing/columns_types.py` | `container(theme={...})` accepted. |
| `lib/tests/streamlit/typing/set_page_config_types.py` | `theme=` accepted; positional `theme` rejected. |

### Agent skills

| File | Change |
|---|---|
| `lib/streamlit/.agents/skills/developing-with-streamlit/references/theme.md` | New “Runtime and scoped overrides” section; keep “no CSS unless asked”; contrast note. |
| `lib/streamlit/.agents/skills/developing-with-streamlit/references/api-reference.md` | Add `ThemeConfig` / `ThemeVariantConfig` to Public annotation types. Do **not** expand the command table with parameters. |
| `.claude/skills/understanding-streamlit-architecture/SKILL.md` | One-line theming glossary update (optional but in scope for architecture accuracy). |

Do **not** add a new skill page unless instructed.

---

## 4. Exact API signatures, TypedDicts, proto field numbers

### Proto (verified against current files)

```protobuf
// NewSession.proto — new message, not a new CustomThemeConfig field.
// CustomThemeConfig next ID remains 66.

message ThemeOverride {
  // Presence distinguishes inherited mode from an explicit LIGHT value.
  optional CustomThemeConfig.BaseTheme base = 1;
  // Flat values are shared; values.light/dark are optional mode overrides.
  // Message field has proto3 presence even without `optional`.
  CustomThemeConfig values = 2;
}

// Block.proto
// import "streamlit/proto/NewSession.proto";
// existing fields ...
ThemeOverride theme = 18;
// Next ID: 19

// PageConfig.proto
// import "streamlit/proto/NewSession.proto";
ThemeOverride theme = 7;
// Next ID: 8
```

### Python TypedDicts (`lib/streamlit/elements/lib/theme_utils.py`)

```python
from typing import Literal, TypedDict
from collections.abc import Sequence

class ThemeVariantConfig(TypedDict, total=False):
    primary_color: str
    background_color: str
    secondary_background_color: str
    text_color: str
    link_color: str
    link_underline: bool
    code_text_color: str
    code_background_color: str
    border_color: str
    dataframe_border_color: str
    dataframe_header_background_color: str
    show_widget_border: bool
    base_radius: str
    button_radius: str
    chart_categorical_colors: Sequence[str]
    chart_sequential_colors: Sequence[str]
    chart_diverging_colors: Sequence[str]

class ThemeConfig(ThemeVariantConfig, total=False):
    base: Literal["inherit", "light", "dark"]
    light: ThemeVariantConfig
    dark: ThemeVariantConfig
```

Allowed variant keys = `ThemeVariantConfig` keys. Allowed root-only keys = `base`, `light`, `dark`. Reject everything else, including config.toml-only tokens (`heading_font`, `base_font_size`, `sidebar`, `red_color`, …) and camelCase (`primaryColor`).

### Command signatures

```python
# layouts.py — all existing params stay keyword-only
def container(
    self,
    *,
    border: bool | None = None,
    key: Key | None = None,
    width: Width = "stretch",
    height: Height = "content",
    horizontal: bool = False,
    wrap: bool = True,
    horizontal_alignment: HorizontalAlignment = "left",
    vertical_alignment: VerticalAlignment = "top",
    gap: Gap | None = "small",
    autoscroll: bool | None = None,
    theme: ThemeConfig | None = None,
) -> DeltaGenerator: ...

# page_config.py — existing params stay positional-or-keyword; theme is keyword-only
def set_page_config(
    page_title: str | None = None,
    page_icon: PageIcon | None = None,
    layout: Layout | None = None,
    initial_sidebar_state: InitialSideBarState | None = None,
    menu_items: MenuItems | None = None,
    *,
    theme: ThemeConfig | None = None,
) -> None: ...
```

Unrelated: chart `theme: Literal["streamlit"] | None` on `st.plotly_chart` / `st.altair_chart` stays as-is.

### Exports

```python
# lib/streamlit/__init__.py (explicit re-export)
from streamlit.elements.lib.theme_utils import (
    ThemeConfig as ThemeConfig,
    ThemeVariantConfig as ThemeVariantConfig,
)

# lib/streamlit/typing.py
from streamlit.elements.lib.theme_utils import ThemeConfig, ThemeVariantConfig
__all__ = [..., "ThemeConfig", "ThemeVariantConfig"]
```

Users can write `from streamlit import ThemeConfig` (product spec) and `from streamlit.typing import ThemeConfig` (annotation namespace).

---

## 5. Implementation steps (order)

### Step 0 — Protobuf

1. Add `ThemeOverride` to `NewSession.proto`.
2. Import it from `Block.proto` (`theme = 18`) and `PageConfig.proto` (`theme = 7`).
3. Run `make protobuf`.
4. Confirm generated Python: `Block.theme`, `PageConfig.theme`, `ThemeOverride`, `HasField("theme")`, `HasField("base")`.
5. Confirm generated TS: `IThemeOverride`, `IBlock.theme?`, `IPageConfig.theme?`. protobufjs optional enum: unset is omitted/`null`; `LIGHT = 0` is a real value.

### Step 1 — Shared Python serializer (`theme_utils.py`)

`populate_theme_override(mapping) -> ThemeOverride | None`:

1. If `mapping is None` or `len(mapping) == 0`: return `None`.
2. Require `collections.abc.Mapping`; else `StreamlitInvalidParameterTypeError("theme", ...)`.
3. Reject unknown keys. If `to_snake_case(key) != key` and the snake form is allowed, mention that in `detail` (e.g. `primaryColor` → `primary_color`).
4. `base`: omit wrapper `base` when missing or `"inherit"`; `"light"`/`"dark"` → optional enum; else `StreamlitValueError("base", ["'inherit'", "'light'", "'dark'"])`.
5. Populate shared visual keys onto `override.values` (proto snake_case field names match Python keys).
6. For `light`/`dark`: require a mapping; reject nested `base`/`light`/`dark`; populate `values.light` / `values.dark`.
7. Validate every color, radius, and chart palette (see §6).
8. Return the `ThemeOverride` message.

Do **not** reuse `_populate_theme_msg` (warn-and-continue, camelCase config keys, fonts).

### Step 2 — `st.container`

In `container()` after existing proto setup:

```python
if theme:
    override = populate_theme_override(theme)
    if override is not None:
        block_proto.theme.CopyFrom(override)
```

`theme=None` and `theme={}` both skip the field (`HasField("theme") is False`).

**Identity:** keep the existing `compute_and_register_element_id("container", user_key=key, dg=None, key_as_main_identity=False)` call unchanged. Never pass `theme=`.

Docstring: Numpydoc `theme` parameter; `None` vs `{}` both mean no scoped override; note chart-`theme` is unrelated; include a short example; note apps are responsible for contrast.

### Step 3 — `st.set_page_config`

After menu-items handling:

```python
if theme is not None:
    override = populate_theme_override(theme)
    if override is None:
        # theme={} → present empty message (clear)
        msg.page_config_changed.theme.SetInParent()
    else:
        msg.page_config_changed.theme.CopyFrom(override)
```

`theme is None`: do not touch `theme` (absent → keep). Multiple calls in one run already last-write-wins via separate ForwardMsgs.

Docstring: additive None vs empty vs mapping table; may be called after other commands; not persisted; `st.context.theme.type` lag; page-navigation inherit/clear with `theme={}`.

### Step 4 — Frontend override → Emotion theme

`createThemeFromOverride(override, parentEmotion, availableThemes, { inSidebar, name, displayName })`:

1. Determine mode:
   - Wrapper `base` present (`light`/`dark`) → that mode. Resolve configured theme from `availableThemes` by `CUSTOM_THEME_LIGHT_NAME` / `CUSTOM_THEME_DARK_NAME`, else presets `lightTheme` / `darkTheme`. **Do not use `parentEmotion` as the token source.**
   - Wrapper `base` absent → inherit parent mode via `hasLightBackgroundColor(parentEmotion)` (or equivalent). Token source is a synthetic `ThemeConfig` whose `emotion` is `parentEmotion` (preserve `inSidebar`).
2. Merge `values` with `values.light` or `values.dark` using `mergeWith(..., skipProtobufDefaults)`. Strip `light`, `dark`, `sidebar`, and other section fields before `createTheme`.
3. Select variant **before** applying color overrides so a mode-dependent color cannot flip `getLuminance` selection (spec).
4. `createTheme(name, mergedInput, baseThemeConfig, inSidebar)`.
5. For the **runtime** layer, pass `name`/`displayName` from `selectedTheme` so `getThemeSelectionFromThemeConfig` and `createSidebarTheme`’s `CUSTOM_THEME_LIGHT_NAME` / `DARK_NAME` checks keep working.
6. For scoped themes, a dummy name (`"Scoped"`) is fine.

`completeThemeInput` only copies four colors + bodyFont from the base; `createEmotionTheme` then overlays onto the full `startingTheme.emotion`. That is enough for inherit, **provided** `baseThemeConfig` is the parent (inherit) or the configured/preset variant (explicit base).

Frontend color check: hex + `rgb()`/`rgba()` + `cssNamedColors`. **Do not call `isColor`.** Invalid colors in an overlay should not crash the app (log + skip that token) because backend already rejected them; keep defense in depth.

### Step 5 — `ScopedThemeProvider` + flex surface

```tsx
function ScopedThemeProvider({ override, children }) {
  const parentEmotion = useEmotionTheme()
  const { availableThemes } = useContext(ThemeContext)
  const scopedTheme = useMemo(
    () =>
      createThemeFromOverride(override, parentEmotion, availableThemes, {
        inSidebar: parentEmotion.inSidebar,
      }),
    [override, parentEmotion, availableThemes]
  )
  return <ThemeProvider theme={scopedTheme.emotion}>{children}</ThemeProvider>
}
```

In `BlockNodeRenderer`, only wrap flex containers that have a theme:

```tsx
if (checkFlexContainerBackwardsCompatibile(node.deltaBlock)) {
  const flexContainer = <FlexBoxContainer {...childProps} />
  containerElement = node.deltaBlock.theme ? (
    <ScopedThemeProvider override={node.deltaBlock.theme}>
      {flexContainer}
    </ScopedThemeProvider>
  ) : (
    flexContainer
  )
}
```

**Surface gating:** compute from the **merged** override for the active parent mode (a color only in `light` still paints in light mode):

- If merged override has `backgroundColor` → `backgroundColor: theme.colors.bgColor` on `StyledFlexContainerBlock`.
- If merged override has `textColor` → `color: theme.colors.bodyText`.
- Primary-only → neither. No extra padding/border beyond existing `border` behavior.

Pass booleans into `FlexBoxContainer` rather than painting unconditionally from `useEmotionTheme()` (the provider would otherwise always expose a background color, even when the scope did not set one).

`StyledLayoutWrapper` does not use theme colors; wrapping `FlexBoxContainer` is enough.

**Remount note:** adding/removing `ScopedThemeProvider` changes the React parent of `FlexBoxContainer`. Widget **IDs** stay stable, so `WidgetStateManager` restores values. Toggling `theme=None` ↔ mapping can remount view state (Plotly zoom). Changing mapping while keeping a themed container mounted does not remount. Spec’s main case is “change the mapping on a rerun”. Optional hardening: always wrap flex containers in a provider that no-ops without an override — **not** required by spec (`theme=None` adds no provider).

### Step 6 — Runtime layer in `useThemeManager`

Replace the single `theme` state with:

- `selectedTheme` — current `useState` (`theme`). Menu, auto/system, `setImportedTheme`, cache (`setCachedThemeSelection`) touch **only** this.
- `runtimeOverride: IThemeOverride | undefined`
- `setRuntimeOverride(next)`

```tsx
const activeTheme = useMemo(
  () =>
    runtimeOverride
      ? createThemeFromOverride(
          runtimeOverride,
          selectedTheme.emotion,
          availableThemes,
          {
            inSidebar: false,
            name: selectedTheme.name,
            displayName: selectedTheme.displayName,
          }
        )
      : selectedTheme,
  [runtimeOverride, selectedTheme, availableThemes]
)
```

Export `activeTheme` as the derived value (RootStyleProvider, ThemeContext, ThemedSidebar, `getThemeColorScheme`, CCv1/v2).

`NewSession` / `processThemeInput` updates `selectedTheme` + `availableThemes` and **must not** clear `runtimeOverride` (avoids static→runtime flash on reruns). Disconnect/unmount drops the hook state.

`ThemeManager` interface gains `setRuntimeOverride`. `ThemedApp` already passes the whole manager into `App`.

**Host messages:** `setAndSendTheme` currently sends `themeConfig.emotion` **without** the overlay. Change so `SET_THEME_CONFIG` uses derived `activeTheme`:

- Preferred: `App.componentDidUpdate` sends when `props.theme.activeTheme` identity/emotion changes; stop sending inside `setAndSendTheme` (keep `setTheme` there). Mount already sends.
- `handlePageConfigChanged` calls `this.props.theme.setRuntimeOverride(...)`. The following render’s derived `activeTheme` triggers the host update.

`MainMenu.buildThemeSection(activeTheme, ...)` keeps working if `name`/`displayName` are preserved.

### Step 7 — `handlePageConfigChanged`

After existing layout/sidebar/menu handling:

```text
theme == null / undefined     → no-op (keep)
isEmptyThemeOverride(theme)   → setRuntimeOverride(undefined)
else                          → setRuntimeOverride(theme)
```

`isEmptyThemeOverride`: no `base` presence **and** `values` missing/empty (no visual tokens, no light/dark). Encoded `theme={}` from `SetInParent()` must match this. `{base: "inherit"}` with no visual keys also serializes to an empty wrapper — treat as clear (visually identical to no overlay).

protobufjs presence: follow `initialSidebarWidth?.pixelWidth !== undefined`. Add a unit test that round-trips Python `SetInParent()` vs omitted field vs `{primary_color}` so the helper matches real payloads.

Do **not** trigger a script rerun.

### Step 8 — Tests, autofix, check

See §8. Then `make autofix` and `make check`.

### Step 9 — Agent skills

Update `theme.md` and public annotation types. Keep `theme.md` as the theming routing target in `SKILL.md`.

---

## 6. Color / radius / chart-palette validation

### Colors

**Do not** reuse:

- config.toml `_validate_color_value` (warn-and-continue; no named colors)
- frontend `isColor` (`hsl()`, `currentColor`, `transparent`)
- `BUILTIN_COLOR_NAMES` / `NAMED_COLORS` (Streamlit semantic palette)

**Do** reuse/extend:

- Python `is_hex_color_like` + `_is_cssrgb_color_like`
- New `CSS_NAMED_COLORS` frozenset (CSS Color Module Level 4, ~148 names including `rebeccapurple`; case-insensitive). Frontend mirror in `cssNamedColors.ts`.

Accept: `#RGB` / `#RGBA` / `#RRGGBB` / `#RRGGBBAA`, `rgb()`/`rgba()`, CSS named colors (`"green"` is CSS `#008000`, not `theme.greenColor`).

Reject: `hsl()`, `hwb()`, `lab()`, `transparent`, `currentColor`, empty string, non-strings, Streamlit-only names that are not CSS names (`primary` is **invalid** here).

Raise `StreamlitValueError("theme", ..., detail="Invalid color for 'primary_color': ... Accepted: hex, rgb()/rgba(), CSS named colors.")` (or per-key parameter name). Fail the whole mapping; do not skip invalid entries.

### Radii

Mirror `parseRadius` (`frontend/lib/src/theme/utils.ts`):

- Literals: `none`, `small`, `medium`, `large`, `full` (case-insensitive, trimmed)
- `Nrem` / `Npx` / bare number treated as px

Invalid → `StreamlitValueError("base_radius"|"button_radius", ["'none'", "'small'", "'medium'", "'large'", "'full'", "a px or rem size"])`.

Implement a small Python `_parse_radius` rather than importing TS. Keep the accepted set in one comment pointing at `parseRadius`.

### Chart palettes

| Key | Rule (fail-fast, unlike config.toml) |
|---|---|
| `chart_categorical_colors` | Non-empty sequence of valid colors |
| `chart_sequential_colors` | **Exactly 10** valid colors |
| `chart_diverging_colors` | **Exactly 10** valid colors |

Config path: `_parse_and_populate_chart_colors` in `app_session.py` logs and skips. API path raises.

---

## 7. Identity, presence, providers, runtime state

### Block.id / widget IDs

- Container ID is computed only when `key` is set, with **no** command kwargs. Theme is not an input. Test: keyed container ID identical for two different theme mappings.
- Descendant widgets: `compute_and_register_element_id` does not see parent theme. Test: keyed `st.button` / `st.text_input` ID unchanged when the wrapping container theme changes.
- Do not include theme in any future `key_as_main_identity` whitelist.

### PageConfig presence

| Python | Proto | Frontend |
|---|---|---|
| `theme=None` | field absent (`HasField("theme") is False`) | keep `runtimeOverride` |
| `theme={}` | `theme.SetInParent()` empty | `runtimeOverride = undefined` |
| `theme={...}` | `CopyFrom(override)` | replace `runtimeOverride` |

This matches `LAYOUT_UNSET` / omitted `title` for “keep”, and `SetInParent()` (tabs, transients) for “present empty”.

Container: both `None` and `{}` omit `Block.theme`.

Edge: `{"base": "inherit"}` with no visual keys serializes as an empty `ThemeOverride`. Page config treats that as clear; container omits or sends empty — both are no-ops visually.

### ScopedThemeProvider wrap + surface gating

Wrap `FlexBoxContainer` inside `BlockNodeRenderer` when `node.deltaBlock.theme` is set. Provider uses `useEmotionTheme()` + `ThemeContext.availableThemes`. Preserve `parentEmotion.inSidebar`.

Gate `StyledFlexContainerBlock` background/text on whether the **merged** override set those tokens. Border/radius still come from the effective Emotion theme when `border=True`.

### `useThemeManager` split

```
selectedTheme  → menu, cache, NewSession/processThemeInput, auto/system
runtimeOverride → PageConfig only
activeTheme     → derived; consumed by RootStyleProvider / ThemeContext / host / color scheme
```

Do not persist `runtimeOverride`. Do not clear it on `NewSession`. Clear on `{}` or session teardown.

---

## 8. Test strategy

### Python unit tests

`lib/tests/streamlit/elements/lib/theme_utils_test.py`

- Every supported key serializes onto the expected proto field (including `link_underline=False`, `show_widget_border=False`).
- `base` omit / `"inherit"` → no `HasField("base")`; `"light"`/`"dark"` set optional enum.
- Shared + `light`/`dark` sections; reject recursive `base`/`light`/`dark` inside a variant.
- Reject unknown keys, camelCase (message suggests snake_case), excluded tokens (`base_font_size`, `sidebar`, `red_color`).
- Reject invalid colors (`hsl()`, `transparent`, `primary`, `"not-a-color"`); accept `"green"`, `"#7C3AED"`, `"rgb(0, 128, 0)"`.
- Reject invalid radii; accept `"full"`, `"8px"`, `"0.5rem"`.
- Chart palettes: categorical empty rejected; sequential/diverging wrong length rejected.
- `None` / `{}` → serializer returns `None`.

`layouts_test.py`

- `theme=None` / `{}` → `not add_block.HasField("theme")`.
- Non-empty theme copied; keyed container ID unchanged across theme values.

`page_config_test.py`

- `theme=None` → `not HasField("theme")`.
- `theme={}` → `HasField("theme")` and empty override.
- Non-empty mapping replaces; last call in one test run wins if two messages are enqueued.
- Keyword-only: calling `set_page_config(theme=...)` works (typing test covers positional rejection).

### Typing tests

- `theme_config_types.py`: `from streamlit import ThemeConfig` and `from streamlit.typing import ThemeConfig`; assign a mapping; `ThemeVariantConfig` for nested sections.
- `columns_types.py`: `container(theme={"primary_color": "green"})` → `DeltaGenerator`.
- `set_page_config_types.py`: `set_page_config(theme={...})`; positional `set_page_config("title", "icon", "wide", "auto", None, {})` should fail ty/mypy once `theme` is after `*`.

### Frontend unit tests

`createThemeFromOverride.test.ts`

- Primary-only keeps parent background.
- Nested inherit vs explicit `base` (outer primary does not leak through explicit base).
- Light/dark sections follow parent mode; explicit base stays fixed.
- `inSidebar` preserved.
- `false` booleans not dropped by `skipProtobufDefaults`.
- Runtime overlay preserves `name`/`displayName`.

`ScopedThemeProvider.test.tsx`

- Child/portaled child get override; sibling does not.
- Matches the removed feasibility spike.

`Block.test.tsx`

- Themed flex block: `background_color`/`text_color` paint surface; primary-only does not set opaque background on `StyledFlexContainerBlock`.

`useThemeManager.test.ts`

- Replace / empty-reset / absent no-op.
- User `setTheme` keeps overlay.
- `addThemes` (static refresh) does not clear overlay; derived theme updates from new selected base.
- Cache stores selected theme, not overlay.

`App.test.tsx`

- `pageConfigChanged` theme presence matrix.
- `SET_THEME_CONFIG` payload uses overlaid colors.
- `getThemeColorScheme` uses overlaid background.

Charts/CCv1/v2: prefer one ScopedThemeProvider test that a `useEmotionTheme()` consumer sees the override. Full Plotly/Vega tests only if cheap with existing wrappers.

### E2E (`make run-e2e-test e2e_playwright/st_theme_overrides_test.py`)

One aggregated app (`st_theme_overrides.py`) with keys for locators:

1. Page-wide light/dark runtime mapping via `st.segmented_control` + `set_page_config(theme={...})`; assert app/sidebar/widget (and one chart) colors. Snapshot scoped + page-wide regions, not the whole page.
2. Inherited `base` (omit `base`): change Streamlit theme menu (or `themed_app`) and assert scoped + page-wide variants switch **without** relying on a Python rerun for the CSS (script may still rerun from menu — assert colors follow mode even if the mapping is unchanged).
3. Green/red scoped primary buttons beside an unchanged sibling button.
4. Themed popover body or select menu; one chart palette override.
5. Multipage: two pages set distinct themes; a third calls `theme={}` and restores the configured theme.
6. Keyed widget interacted before/after a scoped theme change; value retained.

Do not add these into `st_container_test.py` / `st_set_page_config_test.py` (those files are already large). Reuse `get_element_by_key` / `app_utils`.

Run focused unit tests during development; new E2E file with `make run-e2e-test`; `make check` before finalizing.

---

## 9. Key decisions and trade-offs

1. **Keep `CustomThemeConfig` in `NewSession.proto`.** Extracting `Theme.proto` would change the wire location for external `NewSession` consumers. Accept Block/PageConfig importing NewSession.
2. **`ThemeOverride` wrapper is required** because `CustomThemeConfig.base` is a non-optional enum. Do not make that field optional (external compatibility).
3. **Emotion-only nested provider.** Tech spec’s BaseWeb nesting is obsolete; follow `ThemedSidebar` + current `ThemeProvider`.
4. **Do not reuse `processThemeInput` for runtime overlays.** It rebuilds available themes and can flash the static theme. Separate `runtimeOverride` state.
5. **Preserve `selectedTheme.name` on the derived `activeTheme`.** Menu radios and `createSidebarTheme` light/dark detection key off the name, not the overlay.
6. **Fail-fast Python validation vs config.toml warn-and-continue.** Conditional runtime styling is otherwise undebuggable.
7. **CSS named colors are W3C names, not Streamlit semantic tokens.** `"green"` ≠ `theme.greenColor`. Same allowlist on backend and frontend; never `isColor`.
8. **Surface paint is opt-in per token** so primary-only scopes do not add an opaque stacking context. Gate on the merged active-mode override, not only the flat proto field.
9. **Theme is not an identity input.** Omit it from `compute_and_register_element_id`. Empty vs present `PageConfig.theme` uses proto message presence, not a new UNSET enum.
10. **Host `SET_THEME_CONFIG` must use the derived theme.** Today `setAndSendTheme` sends the selected theme’s emotion and would leave embedding hosts stale under an overlay.
11. **Metrics:** `gather_metrics` already records kwarg name + type + `len:` for mappings, not values. That matches “command/scope usage only; never collect theme values.” Do not add color strings to telemetry.
12. **`theme={}` on container vs page config** is an intentional semantic split; document it heavily (docstrings, skills, typing tests).
13. **First-paint flash** for a theme set late in a run is accepted (product spec / #11920). Do not add an extra rerun to “fix” `st.context.theme.type` in the same run.
14. **Export `ThemeConfig` from both `streamlit` and `streamlit.typing`.** Product spec vs annotation-namespace convention; both are cheap.

### Risks

- **protobufjs empty-message presence** must be verified with a real encode/decode test; do not guess `null` vs `{}`.
- **Toggling scoped theme on/off remounts `FlexBoxContainer`.** Backend widget state is safe; frontend-only view state may reset. Accept unless QA flags it.
- **Explicit `base` must not inherit unspecified tokens from `parentEmotion`.** Easy bug if `createTheme` is always passed the parent as `baseThemeConfig`.
- **`skipProtobufDefaults` vs `false`:** already correct; do not “improve” it to skip falsy values.
- **Sidebar + runtime overlay:** `createSidebarTheme(activeTheme)` uses `activeTheme.themeInput`. Derived overlay must put merged tokens on `themeInput` or the sidebar will miss the runtime colors. `createTheme` already sets `themeInput` to the partial input — pass the merged override input, not only parent `themeInput`.
- **`completeThemeInput` shallow-spreads protobuf objects.** Strip empty-string defaults before calling `createTheme`, using `skipProtobufDefaults` or a sanitize helper.

---

## 10. Agent skill updates

### `references/theme.md`

Add a section **after** config.toml / light-dark, before “Detecting current theme”:

- Prefer `st.container(theme=...)` and `st.set_page_config(theme=...)` over CSS.
- One mapping format; snake_case keys; `ThemeConfig` import.
- Short examples: scoped primary button; page-wide brand mapping with `light`/`dark`; `theme={}` to clear on a page.
- `None` vs `{}` table.
- Explicit: CSS named colors are not Streamlit semantic `red`/`green` tokens.
- Apps own WCAG contrast.
- Keep **IMPORTANT: No custom CSS unless explicitly requested**. Point scoped/runtime APIs as the native alternative.

Do not list every token (skill AGENTS.md: don’t call out parameters that belong in the docstring). Point agents at `streamlit docs st.container`.

### `references/api-reference.md`

Public annotation types — add:

| Type | Produced by |
|---|---|
| `ThemeConfig` | Input mapping for `st.container(theme=)` and `st.set_page_config(theme=)`. Import from `streamlit` or `streamlit.typing`. |
| `ThemeVariantConfig` | Nested `light` / `dark` sections of `ThemeConfig`. |

Note these are TypedDicts (constructed by the user), unlike the runtime classes in the rest of the table.

Do not add `theme=` to the `st.container` / `st.set_page_config` one-liners in the overview table.

### Architecture skill (optional, small)

`.claude/skills/understanding-streamlit-architecture/SKILL.md` theming glossary: mention session runtime overlay (`PageConfig.theme`) and scoped `Block.theme` in addition to config.toml.

---

## 11. Implementation checklist (for the implementing agent)

1. Proto + `make protobuf`
2. `theme_utils.py` + unit tests
3. `container` + `set_page_config` + exports + typing tests
4. `createThemeFromOverride` + `ScopedThemeProvider` + Block surface gating
5. `useThemeManager` split + `handlePageConfigChanged` + host `SET_THEME_CONFIG`
6. Frontend unit tests
7. E2E app + tests
8. Agent skills
9. `make autofix` && `make check`
10. Manual `make debug` pass: scoped buttons, page overlay, theme menu with overlay applied, sidebar, popover, keyed widget state
