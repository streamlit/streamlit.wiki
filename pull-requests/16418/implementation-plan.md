# Implementation plan: `icon` parameter for `st.title`, `st.header`, and `st.subheader`

## Feature requirements

Add an optional, keyword-only `icon` parameter to Streamlit’s heading commands so users can attach a leading emoji or Material icon without embedding it in the markdown body:

```python
st.title("Dashboard", icon=":material/dashboard:")
st.header("Alerts", icon="🚨")
st.subheader("Details", icon=":material/info:")
```

Requirements:

- Match existing icon support used by buttons, badge, alerts, metric, expander, toast, text/number inputs, etc.
- Accept:
  - `None` (default) → no icon
  - Single-character emoji (no shortcodes)
  - Material Symbols shortcode `:material/icon_name:`
  - `"spinner"` (supported by `validate_icon_or_emoji`; consistent with metric/button)
- Validate on the Python backend; serialize via protobuf; render on the frontend with `DynamicIcon`.
- Place the icon to the **left** of the heading text, inline with the heading (before help/anchor action elements).
- Do **not** remove or change existing body-markdown icon support (`:material/...:` already works inside heading `body` via StreamlitMarkdown). The new parameter is an additive, first-class API.
- Keyword-only (after `*`), consistent with `help`, `divider`, `width`, `text_alignment`.
- Docs, typing tests, Python unit tests, frontend unit tests, and E2E coverage.

Out of scope (unless product later requests them):

- `icon_position` (buttons have left/right; headings should stay left-only)
- Extracting a leading icon from `body` when `icon` is omitted (alert-style); keep body icons as markdown content

---

## Relevant existing patterns

### Backend validation

| Piece | Location |
| --- | --- |
| `validate_icon_or_emoji(icon)` | `lib/streamlit/string_util.py` — returns `""` for `None`; accepts emoji, `:material/...:`, `"spinner"` |
| `validate_material_icon` / `is_material_icon` / `validate_emoji` | Same module |
| Canonical usage | `metric_proto.icon = validate_icon_or_emoji(icon)` in `lib/streamlit/elements/metric.py` |
| Also used by | `button.py`, `alert.py`, `toast.py`, `layouts.py` (expander/popover), `text_widgets.py`, `number_input.py`, `menu_button.py`, `markdown.py` (`st.badge`) |

**Docstring pattern** (copy from metric/button; adapt “next to the metric label” → “next to the title/header/subheader”):

- `icon : str or None`
- Explain `None` default
- Bullets for emoji, Material Symbols (with Google Fonts link), and `"spinner"` (include spinner for parity with metric/button; badge omits spinner because it embeds into a markdown directive)

### Protobuf

Existing elements use a plain `string icon` field (empty string = no icon):

- `Metric.proto` → `string icon = 13;`
- `Alert.proto` → `string icon = 3;`
- `Button.proto` → `string icon = 10;`
- `Block.proto` Expandable/Popover/Dialog → `string icon = ...`

`Heading.proto` currently has fields 1–6 (`tag`, `anchor`, `body`, `help`, `hide_anchor`, `divider`). Next field: **`string icon = 7;`**.

### Frontend rendering

| Piece | Location |
| --- | --- |
| Shared renderer | `frontend/lib/src/components/shared/Icon/DynamicIcon.tsx` — `parseIconPackEntry`, emoji / material / spinner |
| Metric (good layout analog: leading icon + text) | `Metric.tsx` — `{icon && <DynamicIcon iconValue={icon} size="lg" testid="stMetricIcon" />}` beside label |
| Alert | `AlertElement.tsx` — `DynamicIcon` size `"lg"`, testid `stAlertDynamicIcon` |
| Button | `DynamicButtonLabel.tsx` — `DynamicIcon` size `"base"` (default) |
| Expander | `Expander.tsx` — `DynamicIcon` size `"base"` |
| Heading UI today | `frontend/lib/src/components/shared/StreamlitMarkdown/Heading.tsx` → `HeadingWithActionElements` in `StreamlitMarkdown.tsx` |
| Element wiring | `ElementNodeRenderer.tsx` case `"heading"` → `<Heading element={...} />` (no change needed beyond proto field flowing through) |

**Important layout note:** `HeadingWithActionElements` puts children (markdown heading text) inside `<h*>`, then appends help/anchor action elements. The new icon should be a **sibling before the text** inside the heading tag (or passed into `Heading` and composed there), so accessible name logic still wraps only text when `aria-labelledby` is used.

### Current heading stack

| Layer | File |
| --- | --- |
| Python API | `lib/streamlit/elements/heading.py` — `HeadingMixin.title` / `header` / `subheader` → `_create_heading_proto` |
| Proto | `proto/streamlit/proto/Heading.proto` |
| Frontend | `Heading.tsx` + `HeadingWithActionElements` + styled components |
| Python tests | `lib/tests/streamlit/elements/heading_test.py` |
| Typing tests | `lib/tests/streamlit/typing/heading_types.py` |
| Frontend tests | `Heading.test.tsx` (+ `StreamlitMarkdown.test.tsx` for action elements) |
| E2E | `e2e_playwright/st_heading.py` + `st_heading_test.py` |
| AppTest | `lib/streamlit/testing/v1/element_tree.py` — `HeadingBase` / `Title` / `Header` / `Subheader` |
| Mocks | `lib/tests/streamlit/element_mocks.py` (basic title/header/subheader entries) |

**Existing body-markdown icons:** E2E already uses `st.title(":material/info: This title is awesome!")`. Those render via markdown’s material-icon plugin (inherit heading font size). The new `icon=` API is separate and should coexist.

### New-feature guide order

From `wiki/new-feature-guide.md`: protobuf → `make protobuf` → backend → Python unit tests → frontend → Vitest → E2E → `make autofix` → `make check`.

---

## Files to create or modify

### Modify

**Protobuf**

- `proto/streamlit/proto/Heading.proto` — add `string icon = 7;`
- Regenerated outputs via `make protobuf` (Python + TS protobuf packages)

**Backend**

- `lib/streamlit/elements/heading.py`
  - Import `validate_icon_or_emoji`
  - Add `icon: str | None = None` (keyword-only) to `title`, `header`, `subheader`
  - Docstrings + examples
  - Pass `icon` into `_create_heading_proto`; set `proto.icon = validate_icon_or_emoji(icon)`

**AppTest (optional but recommended)**

- `lib/streamlit/testing/v1/element_tree.py` — expose `icon` on `HeadingBase` (from `proto.icon`) so AppTest users can assert it

**Frontend**

- `frontend/lib/src/components/shared/StreamlitMarkdown/Heading.tsx`
  - Read `element.icon`
  - Render leading `DynamicIcon` when non-empty
  - Wire sizing/layout (see decisions below)
- Possibly `styled-components.ts` (same folder) — `StyledHeadingIcon` wrapper for alignment/gap/sizing
- Possibly `HeadingWithActionElements` / its props if icon is passed through that component for correct DOM order inside `<h*>`

**Tests**

- `lib/tests/streamlit/elements/heading_test.py` — icon default, emoji, material, spinner, invalid
- `lib/tests/streamlit/typing/heading_types.py` — `icon=` assert_type cases on all three commands
- `frontend/lib/src/components/shared/StreamlitMarkdown/Heading.test.tsx` — renders / does not render icon; emoji + material
- `e2e_playwright/st_heading.py` — add dedicated `icon=` examples (keep existing body-markdown icon cases)
- `e2e_playwright/st_heading_test.py` — update counts, assertions, snapshots as needed

### Create

- None required for core feature (no new element type). Optional: small styled-component additions stay in existing files.

### Do not need changes

- `Element.proto` (heading already registered)
- `ElementNodeRenderer.tsx` (already passes full `Heading` proto)
- `lib/streamlit/__init__.py` (commands already exported)

---

## Implementation steps (in order)

### 1. Protobuf

1. Add to `Heading.proto`:

   ```protobuf
   // Optional emoji, Material icon shortcode, or "spinner". Empty = no icon.
   string icon = 7;
   ```

2. Run `make protobuf`.
3. Confirm generated Python (`Heading_pb2`) and TS (`Heading` type) include `icon`.

### 2. Backend API

1. In `heading.py`, import `validate_icon_or_emoji` from `streamlit.string_util`.
2. Add keyword-only `icon: str | None = None` to `title`, `header`, and `subheader` signatures (after `*`, alongside `help` / `divider` / etc.).
3. Extend `_create_heading_proto(..., icon: str | None = None)`:

   ```python
   proto.icon = validate_icon_or_emoji(icon)
   ```

4. Docstrings: reuse metric/button icon wording; include `"spinner"`; add a short example with `icon=` in Examples.
5. Prefer importing the module or the existing function the same way neighbors do (`from streamlit.string_util import clean_text, validate_icon_or_emoji`).

### 3. Python unit tests

In `heading_test.py` (follow `metric_test.py` icon tests):

- Default / `icon=None` → `el.heading.icon == ""`
- Emoji → forwarded as-is
- `:material/thermostat:` (or similar) → normalized shortcode on proto
- `"spinner"` → `"spinner"`
- Invalid string → `StreamlitAPIException`
- Cover at least one command fully; lightly parametrize or duplicate for `header`/`subheader` if cheap (or one shared helper covering all three tags)

### 4. Typing tests

In `heading_types.py`:

```python
assert_type(title("Title", icon="🔥"), DeltaGenerator)
assert_type(title("Title", icon=":material/dashboard:"), DeltaGenerator)
assert_type(title("Title", icon="spinner"), DeltaGenerator)
assert_type(title("Title", icon=None), DeltaGenerator)
# same for header / subheader
# include icon in the “all parameters combined” asserts
```

### 5. Frontend rendering

1. In `Heading.tsx`, destructure `icon` from `element`.
2. When `icon` is truthy, render:

   ```tsx
   <DynamicIcon iconValue={icon} size={...} testid="stHeadingIcon" />
   ```

   before the markdown heading text, still inside `HeadingWithActionElements` children (so icon sits inside `<h*>` with the text).

3. Recommended DOM structure inside `<h*>`:

   ```
   [DynamicIcon?] [span#headingTextId? → markdown text] [HeaderActionElements]
   ```

4. Ensure decorative icon does not pollute accessible name:
   - Prefer keeping icon **outside** the `aria-labelledby` text span (same pattern as action elements living outside the labeled span).
   - Confirm `DynamicIcon` / emoji / material nodes are not announced as part of the heading name (use `aria-hidden` on the icon wrapper if needed).

5. Styling (`StyledHeadingIcon`):
   - `display: inline-flex`, vertical-align middle / text-top as needed
   - Gap between icon and text via `margin-inline-end: theme.spacing.sm` (or flex gap on a small inline wrapper)
   - Color: inherit heading text color (`theme.colors.bodyText` / `currentColor`) so theming stays consistent

### 6. Frontend unit tests

In `Heading.test.tsx`:

- No icon → `queryByTestId("stHeadingIcon")` not in document
- Empty string icon → no icon
- Emoji icon → visible with expected text content
- Material icon → `stHeadingIcon` present
- Icon + help → both icon and tooltip present
- Icon does not break anchor link behavior

### 7. E2E tests

1. Extend `st_heading.py` with a small, keyed or clearly labeled block, e.g.:

   ```python
   st.title("Title with icon param", icon=":material/star:")
   st.header("Header with emoji icon", icon="🚀", divider="blue")
   st.subheader("Subheader with icon", icon=":material/bolt:")
   ```

2. Update `TITLE_COUNT` / `HEADER_COUNT` / `SUBHEADER_COUNT` in `st_heading_test.py`.
3. Assert icon presence via test id / role where stable (`get_by_test_id("stHeadingIcon")` within a heading container).
4. Add 1–2 screenshot comparisons (light/dark or themed) for material + emoji; keep surface area small (single heading element).
5. Leave existing body-markdown `:material/info:` cases — they prove coexistence.

### 8. AppTest surface (recommended)

On `HeadingBase`:

```python
@property
def icon(self) -> str:
    return self.proto.icon
```

(or a dataclass field set in `__init__` matching neighboring elements).

### 9. Validate

1. `make autofix`
2. Targeted tests:
   - `uv run pytest lib/tests/streamlit/elements/heading_test.py`
   - Frontend: `yarn test lib/src/components/shared/StreamlitMarkdown/Heading.test.tsx` (from `frontend/`)
   - `make run-e2e-test e2e_playwright/st_heading_test.py`
3. `make check` (or checking-changes skill) before commit

---

## Key decisions and trade-offs

### 1. Icon placement

**Decision:** Leading (left of text), inside the heading element, before help/anchor actions.

**Rationale:** Matches metric, alert, expander, buttons (`icon_position="left"` default). Users expect section icons on the left. Right-side is already reserved for help + anchor.

### 2. Sizing per tag level

Heading font sizes (`theme.fontSizes`):

| Tag | Typical size |
| --- | --- |
| h1 (`st.title`) | `2.75rem` |
| h2 (`st.header`) | `2.25rem` |
| h3 (`st.subheader`) | `1.75rem` |

`DynamicIcon` sizes are fixed rem tokens (`base` 1rem … `threeXL` 2.3rem). Fixed `"lg"` (alerts/metrics) would look undersized next to titles.

**Recommended approach (prefer in this order):**

1. **Best visual match:** Style the icon wrapper with `font-size: 1em` (and ensure Material/emoji icons inherit that size) so the icon scales with the heading—including sidebar/dialog reduced heading sizes. May require a thin styled wrapper around `DynamicIcon` or a small extension if `DynamicIcon` only accepts named `IconSize` tokens.
2. **Fallback if inherit is hard:** Map by tag:
   - h1 → `threeXL` (2.3rem)
   - h2 → `twoXL` (1.8rem)
   - h3 → `xl` (1.5rem)

**Avoid:** Hardcoding pixel sizes; do all sizing in the frontend (per lib theming rules).

### 3. Body markdown icons vs `icon=` parameter

| Approach | Pros | Cons |
| --- | --- | --- |
| Only document embedding `:material:` in body | Already works | Not discoverable; inconsistent with other elements |
| Dedicated `icon=` (this feature) | Consistent API, validated, proper layout control | Two ways to show icons |
| Alert-style auto-extract from body | Familiar for alerts | Surprising for headings; breaks existing “icon as part of markdown text” snapshots/anchors |

**Decision:** Dedicated `icon=` only; do **not** auto-extract from body. Keep body markdown icons working unchanged.

### 4. Spinner support

Include `"spinner"` because `validate_icon_or_emoji` already allows it and metric/button document it. Low cost; useful for loading-state section headers.

### 5. Accessibility

- Icon is decorative relative to the heading text → keep accessible name = visible text only.
- Place icon outside the `aria-labelledby` labeled span when that span is used.
- Anchor generation (`createAnchorFromText(node.textContent)`) must remain stable: if icon text/content leaks into `textContent`, slug generation can change. Prefer `aria-hidden` icon content and/or excluding icon from the text-measurement node used for anchors. **Verify in unit tests** that auto-generated anchors ignore the icon.

### 6. Text alignment (`text_alignment`)

With `text_alignment="center"|"right"`, a leading icon should move with the heading content (inline inside `<h*>`), not stay pinned to the container edge. Inline placement achieves this naturally.

### 7. Proto empty string vs optional field

Follow existing convention: always set `proto.icon` via `validate_icon_or_emoji` (`""` when unset). Frontend treats empty as no icon (`if (icon)`).

---

## Test strategy

### Python unit tests (`heading_test.py`)

| Case | Expectation |
| --- | --- |
| Default | `icon == ""` |
| `icon=None` | `icon == ""` |
| Emoji | Proto equals emoji |
| Material shortcode | Proto equals normalized `:material/name:` |
| `spinner` | Proto `"spinner"` |
| Invalid | `StreamlitAPIException` |
| Still works with help/divider/anchor | Combined smoke assert on one command |

Run: `uv run pytest lib/tests/streamlit/elements/heading_test.py`

### Typing tests (`heading_types.py`)

- Valid `icon` string / `None` on title, header, subheader
- Include in combined-parameter asserts
- No need for `# type: ignore` invalid-icon cases (icons are typed as `str | None`, not a Literal)

Checked via mypy typing suite (`make python-types`), not pytest.

### Frontend unit tests (`Heading.test.tsx`)

| Case | Expectation |
| --- | --- |
| No icon | No `stHeadingIcon` |
| Emoji / material | Icon visible |
| With help + anchor | Icon + tooltip + link coexist |
| Accessible name | Heading name is body text (icon not duplicated) |
| Auto-anchor | Slug unchanged when icon present (if tested) |

Run from `frontend/`:  
`yarn test lib/src/components/shared/StreamlitMarkdown/Heading.test.tsx`

### E2E (`st_heading.py` / `st_heading_test.py`)

- Add `icon=` examples for title/header/subheader
- Update element counts
- Assert icons render (`stHeadingIcon`)
- Snapshot 1–2 variants (material + emoji)
- Regression: existing body-markdown material icons still pass

Run: `make run-e2e-test e2e_playwright/st_heading_test.py`

### Optional / nice-to-have

- AppTest assertion example if `HeadingBase.icon` is added
- No new entry required in `element_mocks.py` unless a suite iterates icons broadly

---

## Implementation checklist

- [ ] `Heading.proto` + `make protobuf`
- [ ] `heading.py` API + validation + docstrings
- [ ] Python unit tests
- [ ] Typing tests
- [ ] `Heading.tsx` (+ styles) with `DynamicIcon`
- [ ] Accessibility / anchor-slug verification
- [ ] Frontend unit tests
- [ ] E2E app + tests + snapshots
- [ ] AppTest `icon` property (recommended)
- [ ] `make autofix` + `make check`

---

## Reference snippets (for implementers)

**Backend assignment (metric pattern):**

```python
proto.icon = validate_icon_or_emoji(icon)
```

**Frontend render (metric-inspired):**

```tsx
{icon && (
  <StyledHeadingIcon>
    <DynamicIcon iconValue={icon} size={iconSizeForTag(tag)} testid="stHeadingIcon" />
  </StyledHeadingIcon>
)}
```

**Docstring bullet source of truth:** `lib/streamlit/elements/metric.py` (`icon` parameter) or `button.py`.
