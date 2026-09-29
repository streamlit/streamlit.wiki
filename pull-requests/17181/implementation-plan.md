# Implementation plan: `dataframeHeaderTextColor` theme option

GitHub issue: https://github.com/streamlit/streamlit/issues/16478
Branch: `feature/dataframe-header-text-color`
Do not implement in this document — this is the research-backed plan only.

---

## Summary of the feature requirements

Add a `dataframeHeaderTextColor` theme option that controls the foreground (text) color of `st.dataframe` / `st.data_editor` column headers.

Today:

- `dataframeHeaderBackgroundColor` already exists and is wired end-to-end (config → proto → Emotion theme → glide-data-grid `bgHeader`).
- Header **text** is not configurable. `useCustomTheme` hardcodes it to `theme.colors.fadedText60` (body `textColor` at 40% transparency).
- A custom, tinted, or dark header background therefore often yields weak or unreadable header text.

Desired usage:

```toml
[theme]
dataframeHeaderBackgroundColor = "#1f2937"
dataframeHeaderTextColor = "#ffffff"
```

Requirements from the issue:

1. Wire the option through the dataframe custom theme so it overrides header text color instead of the hardcoded default.
2. Map it to glide-data-grid `textHeader` and `textGroupHeader` (today both are `theme.colors.fadedText60`).
3. If unset, fall back to today’s derived default (`fadedText60`) so existing apps do not change.
4. Complement `dataframeHeaderBackgroundColor`; follow that option’s pattern everywhere it is defined, documented, validated, serialized, tested, and applied.

Out of scope (issue + codebase evidence):

- `st.table` / markdown HTML tables. `st.table` headers independently use `theme.colors.fadedText60` in CSS and do **not** consume `dataframeHeaderBackgroundColor`. Do not apply the new option there.
- A dedicated theme-editor UI (none exists in `frontend/app`).
- Public `st.*` API / typing tests (`lib/tests/streamlit/typing/`). This is a config option, not a command.

---

## Relevant existing patterns

### Architecture (from skills + new-feature guide)

- Theming is a config concern, not an element proto. Glossary in `.claude/skills/understanding-streamlit-architecture/SKILL.md`: config lives in `lib/streamlit/config.py`; theming in `lib/streamlit/runtime/theme_util.py` and `frontend/lib/src/theme/`.
- `references/frontend.md` does **not** document theming. No architecture-skill update is required for this option.
- `wiki/new-feature-guide.md` order: protobuf → `make protobuf` → backend → Python tests → frontend → Vitest → E2E → `make autofix` → `make check` → bundled agent skill.
- Layout/theming calculations stay on the frontend (`lib/streamlit/AGENTS.md`). Backend only serializes the configured string onto `CustomThemeConfig`.

### End-to-end pipeline for `dataframeHeaderBackgroundColor`

This is the exact pattern to copy.

```
config.toml / env / CLI
  → _create_theme_options("dataframeHeaderBackgroundColor", ...)
  → config.get_options_for_section("theme" | "theme.sidebar" | "theme.light" | ...)
  → app_session._populate_theme_msg()
       setattr(msg, to_snake_case(option_name), option_val)
       # "dataframeHeaderBackgroundColor" → proto field dataframe_header_background_color
  → NewSession.custom_theme (and nested light/dark/sidebar messages)
  → frontend CustomThemeConfig (protobufjs camelCase: dataframeHeaderBackgroundColor)
  → createEmotionTheme() in frontend/lib/src/theme/utils.ts
       parseColor() → colors.dataframeHeaderBackgroundColor
  → useCustomTheme() → glide-data-grid bgHeader
```

Nested sections are populated independently in `AppSession` (`lib/streamlit/runtime/app_session.py` around the `_populate_theme_msg` calls):

| Config section | Proto target |
|---|---|
| `[theme]` | `msg.new_session.custom_theme` |
| `[theme.light]` | `custom_theme.light` |
| `[theme.dark]` | `custom_theme.dark` |
| `[theme.sidebar]` | `custom_theme.sidebar` |
| `[theme.light.sidebar]` | `custom_theme.light.sidebar` |
| `[theme.dark.sidebar]` | `custom_theme.dark.sidebar` |

Frontend inheritance (`handleSectionInheritance` in `frontend/lib/src/theme/utils.ts`):

- Custom light = Streamlit light base + `[theme]` + `[theme.light]`
- Custom dark = Streamlit dark base + `[theme]` + `[theme.dark]`
- Sidebar = active main theme + `[theme.sidebar]` + `[theme.<variant>.sidebar]`
- `skipProtobufDefaults` treats empty string / null / `[]` as unset, so an unset nested field does **not** wipe the parent `[theme]` value.

No extra inheritance code is needed for the new option. Register it in the same `_create_theme_options` categories as `dataframeHeaderBackgroundColor`, add the proto field, and inheritance works automatically.

### Proto: `CustomThemeConfig` (`proto/streamlit/proto/NewSession.proto`)

```
optional string dataframe_header_background_color = 31;
```

Comment on the message: **this proto is also sent as JSON in a host-to-guest postMessage — do not rename existing fields.** Adding a new optional field is fine. Hosts that omit it keep current behavior.

Next unused field ID is **66** (`// Next ID: 66`).

Python populate does not special-case this field. `_populate_theme_msg` skips only `base`, fonts, `fontFaces`, heading size/weight lists, and chart color arrays. Any other non-`None` option is `setattr(msg, to_snake_case(name), value)`. Once the proto field exists, the config option serializes with no `app_session.py` production-code change.

Protobufjs on the frontend exposes the field as camelCase `dataframeHeaderTextColor` on `CustomThemeConfig.$Properties`. Host JSON (`window.__streamlit.LIGHT_THEME` / `SET_CUSTOM_THEME_CONFIG`) uses the same camelCase names.

### Python config: `_create_theme_options` (`lib/streamlit/config.py`)

`dataframeHeaderBackgroundColor` is registered for all six theme categories:

- `"theme"`
- `CustomThemeCategories.SIDEBAR`
- `CustomThemeCategories.LIGHT`
- `CustomThemeCategories.DARK`
- `CustomThemeCategories.LIGHT_SIDEBAR`
- `CustomThemeCategories.DARK_SIDEBAR`

Description explains what it paints and the unset fallback (mix of `backgroundColor` and `secondaryBackgroundColor`).

Env var naming (`ConfigOption.env_var`): `STREAMLIT_{to_snake_case(key).upper()}`. Existing e2e already uses:

```
STREAMLIT_THEME_DATAFRAME_HEADER_BACKGROUND_COLOR
```

The new option’s env vars will be:

```
STREAMLIT_THEME_DATAFRAME_HEADER_TEXT_COLOR
STREAMLIT_THEME_SIDEBAR_DATAFRAME_HEADER_TEXT_COLOR
STREAMLIT_THEME_LIGHT_DATAFRAME_HEADER_TEXT_COLOR
STREAMLIT_THEME_DARK_DATAFRAME_HEADER_TEXT_COLOR
STREAMLIT_THEME_LIGHT_SIDEBAR_DATAFRAME_HEADER_TEXT_COLOR
STREAMLIT_THEME_DARK_SIDEBAR_DATAFRAME_HEADER_TEXT_COLOR
```

Place the new `_create_theme_options("dataframeHeaderTextColor", ...)` block immediately after `dataframeHeaderBackgroundColor` so the pair stays together in `streamlit config show`.

Suggested description (match the background option’s style):

- The text color of the dataframe’s header.
- Applies to the same non-interior header cells as `dataframeHeaderBackgroundColor` (header row, row-selection column if present, grouped column headers).
- If unset, Streamlit uses a faded version of `theme.textColor` (today’s `fadedText60`).

### Frontend Emotion theme

**Types** (`frontend/lib/src/theme/types.ts`, `SpecialEmotionColors`):

```
dataframeHeaderBackgroundColor: string
```

Add `dataframeHeaderTextColor: string` next to it.

**Default** (`frontend/lib/src/theme/getColors.ts`, `createEmotionColors`):

```
dataframeHeaderBackgroundColor: derivedColors.bgMix,
```

Add:

```
dataframeHeaderTextColor: derivedColors.fadedText60,
```

`fadedText60` is `transparentize(bodyText, 0.4)`. If the user customizes `textColor` but not `dataframeHeaderTextColor`, header text still tracks body text at the current faded opacity. That is today’s behavior.

**Apply configured override** (`frontend/lib/src/theme/utils.ts`, `createEmotionTheme`):

1. `dataframeHeaderBackgroundColor` is pulled out of `parsedColors` (all leftover `themeInput` keys go through `parseColor`).
2. Override:

```
conditionalOverrides.colors.dataframeHeaderBackgroundColor =
  dataframeHeaderBackgroundColor ??
  conditionalOverrides.colors.dataframeHeaderBackgroundColor
```

Mirror that for `dataframeHeaderTextColor`.

`parseColor` already treats any key whose name contains `"color"` as a color config: valid CSS color as-is, else try `#` prefix, else log a warning and return `undefined` so the `??` fallback applies. No new validation helper is needed. Invalid values must not throw.

Closest text-color analog is `codeTextColor` (explicit override, fallback to a derived default, invalid-color tests in `utils.test.ts`). For the **unset default**, follow `dataframeHeaderBackgroundColor` (`fadedText60` / `bgMix` baked into `createEmotionColors`), not `codeTextColor`’s extra “fall back to `greenTextColor` even after setTextColors” reassignment.

`setTextColors` only maps the semantic palette (`redTextColor`, …). It will not pick up `dataframeHeaderTextColor` unless it is destructured and assigned explicitly — that assignment is required.

### Dataframe hook (the actual visual change)

`frontend/lib/src/components/widgets/DataFrame/hooks/useCustomTheme.ts`:

```
textHeader: theme.colors.fadedText60,
textHeaderSelected: theme.colors.white,
textGroupHeader: theme.colors.fadedText60,
```

Also nearby, **not** requested by the issue:

```
bgIconHeader: theme.colors.fadedText60,
fgIconHeader: theme.colors.white,
```

`st.dataframe` and `st.data_editor` share this hook. Changing it covers both.

### Host injection and custom components

- Hosts can inject `CustomThemeConfig` JSON via `window.__streamlit.LIGHT_THEME` / `DARK_THEME` (`frontend/utils/src/config/index.ts`) and `SET_CUSTOM_THEME_CONFIG` postMessage. New optional camelCase field; omitting it is the unset path.
- Bidi / Components v2 expose resolved theme colors through `extractComponentsV2Theme` (`frontend/lib/src/components/widgets/BidiComponent/utils/theme.ts`) and `StreamlitTheme` (`frontend/component-v2-lib/src/theme.ts`). `dataframeHeaderBackgroundColor` is already on that public theme object. A new proto field **fails compilation** of `theme.test.ts` until it is added to `allProtoFieldsGuard` and either mapped or listed in `protoFieldsToIgnore`. Map it (same as the background color), do not ignore it.

### Embedded skill

`lib/streamlit/.agents/skills/AGENTS.md`: **update `references/theme.md` when theme options change.**

Current dataframe section (`references/theme.md`):

```toml
[theme]
dataframeBorderColor = "#d0d7de"
dataframeHeaderBackgroundColor = "#f6f8fa"
```

> Ensure `textColor` is readable against `dataframeHeaderBackgroundColor`—headers use the main text color.

That sentence is already slightly wrong (headers use **faded** `textColor`, not full `textColor`) and becomes the bug this option fixes. Rewrite it to document the pair and the unset fallback.

`SKILL.md` already routes “custom themes, colors, or styling” to `references/theme.md`. No routing change.

---

## Decision: `textHeaderSelected` (and header icons)

**Override `textHeader` and `textGroupHeader` only. Leave `textHeaderSelected` as `theme.colors.white`.**

Evidence:

- The issue explicitly lists those two keys and shows `textHeaderSelected: theme.colors.white` unchanged.
- `textHeaderSelected` / `fgIconHeader` are the selected-header / selected-icon colors (row-select checkbox in the header, selection chrome). White on the accent/selection fill is independent of unselected header text.
- `textHeader` / `textGroupHeader` / `bgIconHeader` are the unselected header chrome. The issue asks for header **text**, not icons.
- Grep: these glide keys are only assigned in `useCustomTheme.ts`. Nothing else in the repo suggests selected-header text should follow the new option.

Follow-up (do not implement unless a reviewer asks): `bgIconHeader` stays `fadedText60`. On a very dark header, sort/edit icons could stay low-contrast even after text is fixed. Call that out in the PR, do not expand scope.

---

## Files to create or modify

No new production files. New E2E files are optional; prefer extending the existing custom-theme e2e (see Test strategy).

### Proto

| File | Change |
|---|---|
| `proto/streamlit/proto/NewSession.proto` | Add `optional string dataframe_header_text_color = 66;` next to `dataframe_header_background_color`. Bump `// Next ID:` to 67. |

Then run `make protobuf` (do not hand-edit generated Python/TS protobuf outputs).

### Backend

| File | Change |
|---|---|
| `lib/streamlit/config.py` | `_create_theme_options("dataframeHeaderTextColor", ...)` immediately after `dataframeHeaderBackgroundColor`, same six categories. |

No change to `app_session._populate_theme_msg` or `theme_util.py` (font parsing only).

### Frontend — theme mapping

| File | Change |
|---|---|
| `frontend/lib/src/theme/types.ts` | Add `dataframeHeaderTextColor` to `SpecialEmotionColors`. |
| `frontend/lib/src/theme/getColors.ts` | Default `dataframeHeaderTextColor: derivedColors.fadedText60` in `createEmotionColors`. |
| `frontend/lib/src/theme/utils.ts` | Destructure `dataframeHeaderTextColor` from `parsedColors`; assign `??` fallback onto `conditionalOverrides.colors`. |
| `frontend/lib/src/components/widgets/DataFrame/hooks/useCustomTheme.ts` | `textHeader` and `textGroupHeader` → `theme.colors.dataframeHeaderTextColor`. Leave `textHeaderSelected` white. |

### Frontend — Components v2 theme surface

| File | Change |
|---|---|
| `frontend/component-v2-lib/src/theme.ts` | Add `dataframeHeaderTextColor: string` next to `dataframeHeaderBackgroundColor`. |
| `frontend/lib/src/components/widgets/BidiComponent/utils/theme.ts` | Map `dataframeHeaderTextColor: theme.colors.dataframeHeaderTextColor` in `extractComponentsV2Theme`. |

### Tests (required inventories — they will fail if skipped)

| File | Change |
|---|---|
| `lib/tests/streamlit/proto_compatibility_test.py` | Add `("dataframe_header_text_color", FD.LABEL_OPTIONAL, FD.TYPE_STRING)` to the `CustomThemeConfig` field set. |
| `lib/tests/streamlit/config_test.py` | Add `"dataframeHeaderTextColor"` to `valid_section_config_options`; add the key to default-`None` and expected dicts; `_set_option` in `test_with_theme_options` and `test_with_sidebar_theme_options`. |
| `lib/tests/streamlit/runtime/app_session_test.py` | Add the key to `_mock_get_options_for_section` defaults (`theme_default_opts` **and** `section_default_opts`) and every exhaustive `None` dict; `HasField("dataframe_header_text_color")` when unset; assert `"white"` (or whatever mock value) when all options are set, including sidebar. |
| `frontend/lib/src/theme/utils.test.ts` | Configured / unset / invalid-color tests, modeled on `dataframeHeaderBackgroundColor` + `codeTextColor`. Do **not** add this key to the `it.each(["codeBackgroundColor", "dataframeHeaderBackgroundColor"])` bgMix derivation test. |
| `frontend/lib/src/components/widgets/DataFrame/hooks/useCustomTheme.test.tsx` | Assert configured color flows to `textHeader` and `textGroupHeader`; unset still equals `fadedText60`; `textHeaderSelected` stays white. |
| `frontend/lib/src/components/widgets/BidiComponent/utils/theme.test.ts` | Add `dataframeHeaderTextColor` to the expected extracted theme object, the `null` mock, and `allProtoFieldsGuard`. |

### Embedded skill (required)

| File | Change |
|---|---|
| `lib/streamlit/.agents/skills/developing-with-streamlit/references/theme.md` | Document `dataframeHeaderTextColor` in the dataframe styling example; replace the “headers use the main text color” note with: set this when the header background is dark/tinted; if unset, header text uses a faded `textColor`. |

### Embedded skill templates (recommended, not strictly required)

Templates that already set a dark or strongly tinted `dataframeHeaderBackgroundColor` should set a matching text color so they stay readable and demonstrate the pair:

| File | Why |
|---|---|
| `.../assets/templates/themes/configs/financial-dashboard.toml` | Header bg `#1E293B` (slate). Add a light `dataframeHeaderTextColor` (e.g. `#F8FAFC`). |
| `.../assets/templates/themes/configs/ubuntu.toml` | Dark sidebar header bg `#3D0028`. Add a light sidebar header text color. |

Light-header templates (fluent, jupyter, material-ui, shadcn, ubuntu main) can omit the option and keep the faded default.

### E2E

| File | Change |
|---|---|
| `e2e_playwright/theming/custom_theme_test.py` | Already sets `STREAMLIT_THEME_DATAFRAME_HEADER_BACKGROUND_COLOR`. Also set `STREAMLIT_THEME_DATAFRAME_HEADER_TEXT_COLOR` to a high-contrast color (e.g. `#ffffff` or a distinctive `#8B0000`) and update snapshots. `theme_tester_app.py` already renders `st.dataframe`. |

Optional extra: a sidebar custom-theme test if reviewers want sidebar inheritance screenshots. Not required if unit tests cover populate + Emotion mapping and the main custom-theme snapshot includes a dataframe.

Do **not** add Python typing tests.

---

## Implementation steps (in order)

### 1. Protobuf

1. In `CustomThemeConfig` (`NewSession.proto`), add:

   ```
   optional string dataframe_header_text_color = 66;
   ```

   Place it immediately after `dataframe_header_background_color = 31`. Keep field 31 unchanged. Update `// Next ID: 66` to `67`.

2. Run `make protobuf` from the repo root.

3. Confirm generated Python (`dataframe_header_text_color`) and frontend protobufjs (`dataframeHeaderTextColor`) exist.

### 2. Backend config

1. Copy the `dataframeHeaderBackgroundColor` `_create_theme_options` block in `lib/streamlit/config.py`.
2. Rename to `dataframeHeaderTextColor`.
3. Same `categories` list (all six sections).
4. Description: header **text** color; same cells as the background option; unset → faded `theme.textColor`.
5. Default remains `None` (do not set `default_val`).

No populate-path code change. `to_snake_case("dataframeHeaderTextColor")` is `dataframe_header_text_color`.

### 3. Python unit tests

Update every inventory that lists `dataframeHeaderBackgroundColor`:

- `config_test.py` subsection allowlist + theme/sidebar get_options dicts + `_set_option` calls.
- `app_session_test.py` mock option dicts (including nested `"sidebar": { ... }`), `HasField` when unset, equality when set.
- `proto_compatibility_test.py` `CustomThemeConfig` field tuple.

Run:

```
uv run pytest lib/tests/streamlit/config_test.py lib/tests/streamlit/runtime/app_session_test.py lib/tests/streamlit/proto_compatibility_test.py
```

### 4. Frontend Emotion mapping

1. `types.ts`: add `dataframeHeaderTextColor: string` on `SpecialEmotionColors`.
2. `getColors.ts`: default to `derivedColors.fadedText60`.
3. `utils.ts` `createEmotionTheme`:
   - Destructure `dataframeHeaderTextColor` from `parsedColors` next to `dataframeHeaderBackgroundColor`.
   - After the header-background override:

     ```
     conditionalOverrides.colors.dataframeHeaderTextColor =
       dataframeHeaderTextColor ??
       conditionalOverrides.colors.dataframeHeaderTextColor
     ```

`parseColor` + `??` already implement invalid-color fallback.

### 5. Dataframe glide theme

In `useCustomTheme.ts`:

```
textHeader: theme.colors.dataframeHeaderTextColor,
textHeaderSelected: theme.colors.white,  // unchanged
textGroupHeader: theme.colors.dataframeHeaderTextColor,
```

Do not change `bgIconHeader` / `fgIconHeader` / `textHeaderSelected`.

Header background flattening (opaque composite for canvas flicker, #11950) does not apply to text; pass the configured color through.

### 6. Components v2

1. Add the field to `StreamlitTheme` in `frontend/component-v2-lib/src/theme.ts`.
2. Map it in `extractComponentsV2Theme`.
3. Update `theme.test.ts`: expected object, null mock, and `allProtoFieldsGuard`. Do not add it to `protoFieldsToIgnore`.

CSS custom property will be `--st-dataframe-header-text-color` via existing `kebabCase` conversion.

### 7. Frontend unit tests

`utils.test.ts` (alongside the existing header-background tests ~1102):

- Configured value is used (`dataframeHeaderTextColor: "#FFC0CB"` → `theme.colors.dataframeHeaderTextColor === "#FFC0CB"`).
- Unset → equals `theme.colors.fadedText60` (and still tracks a custom `textColor`).
- Invalid value logs the `parseColor` warning and falls back to `fadedText60`.
- Hex without `#` is accepted (`"ffffff"` → `"#ffffff"`), same as `codeTextColor`.
- Do not put this key in the bgMix `it.each`.

`useCustomTheme.test.tsx`:

- Theme with `dataframeHeaderTextColor: "#00ff00"` → `glideTheme.textHeader` and `textGroupHeader` are `"#00ff00"`.
- Complementary: `textHeaderSelected` is still white; `bgHeader` is unchanged by the text-color override.
- Default theme: `textHeader === fadedText60`.

### 8. Embedded skill

Update `references/theme.md` dataframe section to show both options and the contrast rule. Optionally add text colors to financial-dashboard and ubuntu dark-sidebar templates.

No `SKILL.md` routing change.

### 9. E2E

Extend `e2e_playwright/theming/custom_theme_test.py`:

```
os.environ["STREAMLIT_THEME_DATAFRAME_HEADER_TEXT_COLOR"] = "#ffffff"
```

(or another high-contrast color vs existing `"#70aec1"` header bg). Delete the env var in teardown.

`theme_tester_app.py` already has a dataframe; no app-script change.

After `make frontend-fast` if needed:

```
make run-e2e-test e2e_playwright/theming/custom_theme_test.py
```

Ignore snapshot mismatches locally; they are updated in CI / manually.

### 10. Autofix and check

```
make autofix
make check
```

---

## Key decisions and trade-offs

1. **Mirror `dataframeHeaderBackgroundColor` into Emotion colors, not only the glide hook.**  
   Putting the color on `EmotionThemeColors` lets `createEmotionTheme` own parse/fallback, Components v2 expose it, and tests assert it without rendering a grid. Only applying it inside `useCustomTheme` would miss the v2 proto-field guard and the documented theme object.

2. **Default is `fadedText60`, not full `textColor`.**  
   The issue requires “today’s derived default.” That is faded body text, not `bodyText`. Defaulting to full `textColor` would change every existing app’s header appearance.

3. **Configured value is used as-is (no extra fade).**  
   Same as header background and `codeTextColor`. Users who want faded text omit the option; users who set it pass the exact color.

4. **`textHeaderSelected` stays white.**  
   Matches the issue. Selection chrome is a different surface (accent fill + white). Mixing it with header-text theming would regress selected-header contrast on light header text.

5. **Do not restyle `st.table`.**  
   Tables do not use `dataframeHeaderBackgroundColor`. Applying only the new text color would be inconsistent. Issue scope is dataframe / data_editor.

6. **All six theme sections.**  
   Same as header background. A dark `[theme.sidebar]` dataframe needs its own header text without forcing the main app. Inheritance via `handleSectionInheritance` + `skipProtobufDefaults` is automatic.

7. **Additive proto field 66; never rename 31.**  
   Host JSON compatibility. Optional string: unset = not `HasField` in proto3 optional semantics, empty string skipped by `skipProtobufDefaults`.

8. **No backend color validation.**  
   Invalid colors are warned and ignored on the frontend (`parseColor`), consistent with other theme colors. Do not add Python color parsing.

9. **Templates: only those with dark/tinted headers.**  
   Avoid noisy diffs in light templates. Skill `theme.md` is the required user-facing doc.

10. **E2E via existing `custom_theme_test` rather than a new script.**  
    E2E policy: expensive; extend aggregated theme tests. That test already snapshots a dataframe under a custom header background.

---

## Test strategy

### Python unit tests

| Area | File | What to assert |
|---|---|---|
| Option exists in all sections | `config_test.py` | `"dataframeHeaderTextColor"` in `valid_section_config_options` (covers `theme`, `theme.sidebar`, `theme.light`, `theme.dark`, nested sidebars). |
| Get/set | `config_test.py` | Default `None`; `_set_option("theme.dataframeHeaderTextColor", "#ffffff")` round-trips; same for `theme.sidebar`. |
| Proto populate | `app_session_test.py` | Unset → `not HasField("dataframe_header_text_color")`; set → field equals mock value on main **and** sidebar messages. |
| Proto inventory | `proto_compatibility_test.py` | New optional string field on `CustomThemeConfig`. |

No typing tests.

### Frontend unit tests (Vitest)

| Area | File | What to assert |
|---|---|---|
| Emotion mapping | `utils.test.ts` | Configured / default `fadedText60` / invalid fallback / hashless hex. Custom `textColor` still drives the unset default. |
| Glide mapping | `useCustomTheme.test.tsx` | `textHeader` + `textGroupHeader` follow Emotion color; `textHeaderSelected` remains white; `bgHeader` unaffected. |
| CCv2 mapping | `BidiComponent/utils/theme.test.ts` | Guard + extracted object include the new key. |

Commands (from `frontend/`):

```
yarn test lib/src/theme/utils.test.ts
yarn test lib/src/components/widgets/DataFrame/hooks/useCustomTheme.test.tsx
yarn test lib/src/components/widgets/BidiComponent/utils/theme.test.ts
```

### E2E (Playwright)

Primary: `e2e_playwright/theming/custom_theme_test.py` — set both header background and header text env vars; snapshot includes `st.dataframe` from `theme_tester_app.py`.

That covers config → backend populate → frontend Emotion → glide canvas in one screenshot.

Not required unless review asks:

- Dedicated dark-header `#1f2937` / white-text app (the issue example). Unit tests already lock the mapping; the custom-theme snapshot is enough visual coverage.
- Sidebar-only header text (inheritance is shared with every other color option and is unit-tested).

```
make run-e2e-test e2e_playwright/theming/custom_theme_test.py
```

### Manual / debug (after implementation)

```
make debug <sample_app.py>
```

Sample `config.toml`:

```toml
[theme]
dataframeHeaderBackgroundColor = "#1f2937"
dataframeHeaderTextColor = "#ffffff"

[theme.sidebar]
dataframeHeaderBackgroundColor = "#1f2937"
dataframeHeaderTextColor = "#ffffff"
```

Render `st.dataframe` and `st.data_editor` (including `column_order` / grouped columns if easy) in main and sidebar. Confirm unselected header text is white, selected header checkbox/icon chrome stays white-on-accent, and omitting `dataframeHeaderTextColor` restores faded body text.

### Checks before PR

```
make autofix
make check
```

---

## Inheritance cheat sheet

| User sets | Result |
|---|---|
| Nothing | `fadedText60` from body `textColor` (today). |
| Only `[theme] dataframeHeaderTextColor` | Main + sidebar + light/dark (if those sections have no override). |
| `[theme.light]` / `[theme.dark]` override | That variant only; the other variant keeps `[theme]` or default. |
| `[theme.sidebar]` override | Sidebar dataframes only. |
| `[theme.dark.sidebar]` override | Dark-mode sidebar only, on top of `[theme.sidebar]`. |
| Invalid string | Warning in frontend log; fallback `fadedText60`. |

---

## Non-goals / explicit non-changes

- `st.table` `StyledTableCellHeader` color (`fadedText60`).
- Markdown/HTML `<th>` styling.
- `textHeaderSelected`, `bgIconHeader`, `fgIconHeader`.
- `toThemeInput` / `toExportedTheme` (only the original four colors + font; header background is not exported there either).
- Architecture skill `references/frontend.md` (no theming section today).
- Docs site (config descriptions in `config.py` feed `streamlit config show` / docs.streamlit.io).
