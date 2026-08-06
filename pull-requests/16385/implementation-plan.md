# Implementation plan: specialized `type` values for `st.text_input`

Feature: extend `st.text_input(type=...)` beyond `"default"` / `"password"` to add
`"email"`, `"url"`, `"phone"` (native HTML `tel`), and `"search"`, each with a native
HTML input `type` and overridable smart defaults for `icon`, `placeholder`, `validate`,
and `autocomplete`.

Authoritative product spec already exists in-repo:
`specs/2026-06-29-text-input-types/product-spec.md`. This plan turns it into concrete code
changes. It builds directly on the already-shipped client-side `validate` feature
(PR #15714, commit `58a0e8b369`).

---

## 1. Summary of requirements

- New `type` values map to a native `<input type>`:
  `email→email`, `url→url`, `phone→tel`, `search→search`, `default→text`, `password→password`.
- Overridable smart defaults per type:

  | type | Default icon | Default validation | Default placeholder | Default autocomplete |
  |------|--------------|--------------------|---------------------|----------------------|
  | email  | `:material/mail:`   | Email-format regex | `you@example.com`     | `email` |
  | url    | `:material/link:`   | URL-format regex   | `https://example.com` | `url`   |
  | phone  | `:material/call:`   | none               | `+1 234 567 8900`     | `tel`   |
  | search | `:material/search:` | none               | `Search`              | `off`   |

- Opt-out / precedence (per property): **user value → type default → existing default**.
  - `None` (or omission) = use the type's default.
  - Explicit non-empty value = use the user's value.
  - `""` (empty string) = force OFF (no icon / no placeholder / no validation).
  - `validate` is redefined for specialized types: `validate=None` → use the type default;
    `validate=""` → off. For `default`/`password` (no type default), `None` still means no
    validation (byte-for-byte unchanged).
  - `icon=""` currently raises; must be mapped to "no icon" before icon validation.
  - `autocomplete` already uses this rule today (`None` derives from type, `""` = off); the
    same rule is extended to `icon`/`placeholder`/`validate`.
- Email strictness: require a dotted domain (accept `user@host.tld`, reject `user@host`).
- `type="password"` and `type="default"` behavior must be **byte-for-byte unchanged**
  (password keeps `autocomplete="new-password"`, no icon, no validation; same widget IDs).
- Unknown `type` string still raises `StreamlitAPIException` listing **all** valid types.
- `bind="query-params"` allowed for email/url/phone/search (only password blocked, unchanged).
- Frontend must **suppress the browser's native constraint-validation styling** (a native
  `type="email"`/`"url"` can trigger `:invalid`/`data-invalid`) so the only error UI is the
  existing `validate` tooltip mechanism.
- Empty values skip validation (already true in the `validate` feature).
- Optional (low-risk): set `enterKeyHint="search"` for `type="search"`.
- Do **not** set `inputMode` (rely on the native type).

---

## 2. Existing patterns (end-to-end: proto → backend → frontend)

### Protobuf
- `proto/streamlit/proto/TextInput.proto` — `enum Type { DEFAULT = 0; PASSWORD = 1; }`
  (lines 22-28); `Type type = 4;` (line 33). Also relevant: `string autocomplete = 10;`,
  `string placeholder = 11;`, `string icon = 14;`, `optional string validate_regex = 16;`,
  `optional string validate_message = 17;`.
- Generated code (do NOT hand-edit; regenerate with `make protobuf`):
  - Python: `lib/streamlit/proto/TextInput_pb2.py` / `.pyi`
  - Frontend: consumed via `@streamlit/protobuf` (`frontend/protobuf/`), imported as
    `TextInput as TextInputProto`, enum accessed as `TextInputProto.Type.PASSWORD`.

### Backend — `lib/streamlit/elements/widgets/text_widgets.py`
- Public overloads: lines 112-160 (`type: Literal["default", "password"]` at lines 119, 144);
  real signature `text_input` lines 162-419; docstring `type` at lines 238-241,
  `autocomplete` at 252-256, `icon` at 280-298, `validate` at 300-331.
- Internal impl `_text_input`: lines 421-581. Key spots:
  - `_parse_text_input_validate(validate)` (module fn, lines 89-108): `None`→`(None, None)`;
    a `str` (incl. `""`)→`(str, None)`; a `(regex, message)` tuple→passthrough; else raises.
  - Called at line 456 to produce `validate_regex`/`validate_message`.
  - `validate_identity_kwarg` (line 468): only truthy regex contributes to identity.
  - `compute_and_register_element_id(...)` (lines 470-489) — identity uses `type=type`,
    `autocomplete=autocomplete` (**raw**, typically `None`), `placeholder=str(placeholder)`,
    `icon=icon` (**raw**), plus `validate` only if the raw regex is truthy.
  - placeholder marshalling: lines 512-513 `if placeholder is not None: proto.placeholder = str(placeholder)`.
  - icon marshalling: lines 515-516 `if icon is not None: proto.icon = validate_icon_or_emoji(icon)`.
  - validate marshalling: lines 518-522.
  - **type → enum** mapping: lines 524-531 (`"default"`→`DEFAULT`, `"password"`→`PASSWORD`,
    else raise `"'{type}' is not a valid text_input type. Valid types are 'default' and 'password'."`).
  - **autocomplete** default: lines 533-537 `if autocomplete is None: autocomplete = "new-password" if type == "password" else ""`.
  - password + query-params block: lines 539-544.
- `validate_icon_or_emoji` (`lib/streamlit/string_util.py` lines 67-90): `None`→`""`;
  `"spinner"`→`"spinner"`; `":material..."`→`validate_material_icon`; else `validate_emoji`.
  **`icon=""` → `validate_emoji("")` → `is_emoji("")` is False → raises `StreamlitAPIException`.**
  Confirmed valid Material icon names exist: `mail`, `link`, `call`, `search`
  (and `alternate_email` as an email alternative) in `lib/streamlit/material_icon_names.py`.

### Frontend — `frontend/lib/src/components/widgets/TextInput/`
- `TextInput.tsx`:
  - `isPassword = element.type === TextInputProto.Type.PASSWORD` (line 160); drives the
    password show/hide toggle (lines 437-455) and instruction offsets.
  - Input rendered by React Aria: `<TextField isDisabled={disabled}>` (line 394) wrapping
    `<StyledInputElement ... type={showPassword ? "text" : getTypeString(element)}
    autoComplete={element.autocomplete} placeholder={placeholder} .../>` (lines 410-424).
  - `getTypeString(element)` (lines 514-516): returns `"password"` for PASSWORD, else `"text"`.
  - `icon` reaches the input via `element.icon` → `StyledStartEnhancer` + `DynamicIcon`
    (lines 401-409); `placeholder`/`autocomplete` are plain proto strings.
  - **Validation/error UI** is entirely regex-driven: `compileTextInputValidationRegex`
    (memo, lines 162-165), `hasValidationConfig = Boolean(element.validateRegex)` (line 174),
    `displayedError` (lines 185-187), error tooltip + visually-hidden alert (lines 425-466),
    `validateBeforeCommit` + form submit validator (lines 211-374).
  - `<TextField>` currently does **not** set `validationBehavior` → react-aria-components
    defaults to `"native"`. With a native `type="email"`/`"url"`, React Aria reflects the
    input's `ValidityState` (`typeMismatch`) into `aria-invalid`/`data-invalid`, producing a
    second (browser) error state on top of our regex tooltip.
- `validation.ts`: `INVALID_TEXT_INPUT_MESSAGE`, `getInvalidTextInputMessage`,
  `compileTextInputValidationRegex` (flags `"us"`), `passesTextInputValidation` (empty
  values always pass). No change needed for this feature.
- `styled-components.tsx`: `StyledInputElement = styled(RAInput)` (react-aria `Input`,
  line 76). No `:invalid` selectors today, so double styling comes from React Aria's
  `data-invalid`, not our CSS.

### The canonical suppression pattern (reuse it)
`frontend/lib/src/components/widgets/NumberInput/NumberInput.tsx` lines 487-500 already
solves the exact "native constraint validation causes a second invalid state" problem:

```tsx
// `validationBehavior="aria"` disables React Aria's native constraint validation ...
<TextField
  isDisabled={disabled}
  aria-label={element.label}
  validationBehavior="aria"
  isInvalid={!!validationError}
>
```

`react-aria-components` is `^1.20.0` (`frontend/lib/package.json` line 98), which supports
`validationBehavior`.

### Tests that exist today
- Python unit: `lib/tests/streamlit/elements/text_input_test.py`
  (`test_input_types` lines 84-101 asserts the exact old error message;
  `test_autocomplete_defaults` lines 220-230; icon tests 177-189; validate tests 113-167;
  identity tests 315-469; query-param tests 471-526).
- Typing: `lib/tests/streamlit/typing/text_input_types.py` (type-param block lines 52-58).
- Frontend unit: `frontend/lib/src/components/widgets/TextInput/TextInput.test.tsx`
  (`handles default text input type properly` lines 107-116 → asserts `type="text"`;
  password test at 118+); `validation.test.ts`.
- e2e: `e2e_playwright/st_text_input.py` (app; 236 lines) and
  `e2e_playwright/st_text_input_test.py` (tests; `TEXT_INPUT_ELEMENTS = 28` at line 39,
  used by `to_have_count` at line 47).

---

## 3. Files to create / modify

### A. Protobuf (regenerate afterward)
**Modify `proto/streamlit/proto/TextInput.proto`** — extend the `Type` enum:

```proto
enum Type {
  DEFAULT = 0;   // native <input type="text">
  PASSWORD = 1;  // native <input type="password">
  EMAIL = 2;     // native <input type="email">
  URL = 3;       // native <input type="url">
  PHONE = 4;     // native <input type="tel">
  SEARCH = 5;    // native <input type="search">
}
```

- Public API value is `"phone"`; the enum is named `PHONE` (matches the public name) and the
  frontend maps `PHONE → "tel"`. (Naming `TEL` is an alternative; `PHONE` chosen for
  alignment with the user-facing string.)
- Run `make protobuf` to regenerate Python (`TextInput_pb2.py[i]`) and the frontend protobuf
  package. No manual edits to generated files.

### B. Backend (Python) — `lib/streamlit/elements/widgets/text_widgets.py`
1. **Add a single module-level source-of-truth table** (near `_parse_text_input_validate`).
   Recommended shape — one dict keyed by the public type string, values describing all
   type-derived defaults, plus the proto enum:

```python
from typing import NamedTuple

# JS-flavored regexes (compiled with the "us" flags on the frontend). Anchored.
_EMAIL_VALIDATE: Final = (
    r"^[^\s@]+@[^\s@]+\.[^\s@]+$",
    "Enter a valid email address.",
)
_URL_VALIDATE: Final = (
    r"^https?://[^\s/.]+\.[^\s]+$",
    "Enter a valid URL starting with http:// or https://.",
)

class _TextInputTypeDefaults(NamedTuple):
    proto_type: int                      # TextInputProto.Type value
    icon: str | None                     # default icon (or None)
    placeholder: str | None              # default placeholder (or None)
    validate: tuple[str, str] | None     # default (regex, message) or None
    autocomplete: str                    # default autocomplete token

_TEXT_INPUT_TYPE_DEFAULTS: Final[dict[str, _TextInputTypeDefaults]] = {
    "default":  _TextInputTypeDefaults(TextInputProto.DEFAULT,  None, None, None, ""),
    "password": _TextInputTypeDefaults(TextInputProto.PASSWORD, None, None, None, "new-password"),
    "email":    _TextInputTypeDefaults(TextInputProto.EMAIL,  ":material/mail:",   "you@example.com",     _EMAIL_VALIDATE, "email"),
    "url":      _TextInputTypeDefaults(TextInputProto.URL,    ":material/link:",   "https://example.com", _URL_VALIDATE,   "url"),
    "phone":    _TextInputTypeDefaults(TextInputProto.PHONE,  ":material/call:",   "+1 234 567 8900",     None,            "tel"),
    "search":   _TextInputTypeDefaults(TextInputProto.SEARCH, ":material/search:", "Search",              None,            "off"),
}
```

   (`Final` is already used elsewhere; add `from typing import Final, NamedTuple`.)

2. **Update the two `@overload`s and the runtime signature docstring** so the public `type`
   accepts `Literal["default", "password", "email", "url", "phone", "search"]` (overloads at
   lines 119 & 144). Update the docstring `type` bullet (238-241) to list every value; note
   the smart defaults and the `None`/`""` opt-out rule; extend the `autocomplete`, `icon`,
   and `validate` docstrings to describe type-derived defaults and `""` = off.
   `_text_input`'s `type: str` stays `str`.

3. **Rework `_text_input` type/defaults handling.** Keep identity computation using the
   **raw** user values (this is the key backward-compat lever — see §7). Concretely:
   - Before `compute_and_register_element_id`: validate the type up front and resolve the
     enum from the table; raise a helpful error for unknown types listing all valid names:

```python
type_defaults = _TEXT_INPUT_TYPE_DEFAULTS.get(type)
if type_defaults is None:
    valid = ", ".join(repr(t) for t in _TEXT_INPUT_TYPE_DEFAULTS)
    raise StreamlitAPIException(
        f"'{type}' is not a valid text_input type. Valid types are {valid}."
    )
```

   - Compute the identity `validate_regex` from the **raw** `validate` (as today) so that a
     type-derived default regex does NOT enter the widget ID (the `type` field already
     differentiates identity). Leave the `compute_and_register_element_id(...)` call passing
     `autocomplete=autocomplete` (raw), `icon=icon` (raw), `placeholder=str(placeholder)`
     (raw) exactly as now.
   - **After** the element-ID block, resolve the effective values:

```python
# icon: None -> type default; "" -> force off (and avoid validate_icon_or_emoji("") raising)
if icon is None:
    icon = type_defaults.icon
elif icon == "":
    icon = None

# placeholder: None -> type default; "" stays "" (renders as no placeholder)
if placeholder is None:
    placeholder = type_defaults.placeholder

# validate: None -> type default; "" or explicit value -> used as-is
effective_validate = type_defaults.validate if validate is None else validate
validate_regex, validate_message = _parse_text_input_validate(effective_validate)

# autocomplete: None -> type default token; "" -> off (unchanged today)
if autocomplete is None:
    autocomplete = type_defaults.autocomplete
```

   - Set `text_input_proto.type = type_defaults.proto_type` (replaces the if/elif/else at
     524-531).
   - Keep the existing marshalling blocks for placeholder/icon/validate/autocomplete
     (they already do `if ... is not None`). The password/query-params block (539-544)
     is unchanged (only `type == "password"` is blocked).

   Note: because identity uses raw values, `icon=""` and `icon=None` produce the *same*
   widget ID for a given type (both fall back into the type default resolution). That's
   acceptable — turning an icon on/off doesn't invalidate the stored text value.

### C. Frontend (TypeScript) — `frontend/lib/src/components/widgets/TextInput/TextInput.tsx`
1. **Map the enum → DOM input type** via a module-level static map (per the
   "static data structures" rule), replacing `getTypeString`:

```tsx
const DOM_INPUT_TYPE_BY_PROTO: Record<number, string> = {
  [TextInputProto.Type.DEFAULT]: "text",
  [TextInputProto.Type.PASSWORD]: "password",
  [TextInputProto.Type.EMAIL]: "email",
  [TextInputProto.Type.URL]: "url",
  [TextInputProto.Type.PHONE]: "tel",
  [TextInputProto.Type.SEARCH]: "search",
}

function getTypeString(element: TextInputProto): string {
  return DOM_INPUT_TYPE_BY_PROTO[element.type] ?? "text"
}
```

   The existing `type={showPassword ? "text" : getTypeString(element)}` (line 418) then
   works unchanged (password toggle still overrides to `"text"`).

2. **Suppress native constraint validation** by adding `validationBehavior="aria"` to the
   `<TextField>` (line 394), mirroring `NumberInput.tsx`. This prevents `type="email"`/`"url"`
   from producing a second `data-invalid`/`:invalid` state; the regex `validate` tooltip
   remains the single error source. (Do not also set `isInvalid` here — TextInput drives its
   own error UI outside React Aria's validation and must not depend on it.)

3. **(Optional) `enterKeyHint="search"`** on `<StyledInputElement>` when
   `element.type === TextInputProto.Type.SEARCH` (React Aria `Input` forwards it as a DOM
   prop). Low-risk and type-aligned; include or defer per reviewer preference.

No changes needed in `validation.ts` or `styled-components.tsx`. `isPassword` and the
password toggle are untouched.

### D. Tests
- **Python unit** — `lib/tests/streamlit/elements/text_input_test.py` (details in §6).
- **Frontend unit** — `frontend/lib/src/components/widgets/TextInput/TextInput.test.tsx`
  (details in §6).
- **e2e** — extend `e2e_playwright/st_text_input.py` + `st_text_input_test.py`
  (bump `TEXT_INPUT_ELEMENTS`; add scenarios; details in §6).
- **Typing** — `lib/tests/streamlit/typing/text_input_types.py` (details in §6).

### E. Docs (repo docstring only; external docs site is separate)
Update the `st.text_input` docstring `type`/`icon`/`placeholder`/`validate`/`autocomplete`
sections as in §3.B.2. No code behavior depends on this.

---

## 4. Proposed regexes and default messages

JS-flavored (frontend compiles with `new RegExp(pattern, "us")`), anchored with `^`/`$`.

- **Email** (requires a dotted domain; accepts `user@host.tld`, rejects `user@host`):
  - regex: `^[^\s@]+@[^\s@]+\.[^\s@]+$`
  - message: `Enter a valid email address.`
  - Matches the docstring's own example `r"^[^@\s]+@[^@\s]+\.[^@\s]+$"`. The `\.` before the
    final segment enforces the dotted domain.

- **URL** (requires an `http(s)://` scheme and a dotted host):
  - regex: `^https?://[^\s/.]+\.[^\s]+$`
  - message: `Enter a valid URL starting with http:// or https://.`
  - Accepts `https://example.com`, `http://sub.example.co.uk/path?x=1`; rejects
    `example.com` (no scheme) and `http://localhost` (no dot).
  - Trade-off: rejects non-http(s) schemes and bare hosts like `localhost`; acceptable for
    the 80% case and users can override with their own `validate` (or `validate=""`). A more
    permissive alternative is `^https?://\S+$` (scheme + any non-space) if we want to accept
    `localhost`; recommend the dotted-host version to match the `https://example.com`
    placeholder and mirror the email dotted-domain strictness.

Store both as backend constants (`_EMAIL_VALIDATE`, `_URL_VALIDATE`) as shown in §3.B.1.
They flow through the existing `validate` channel: backend sets `validate_regex` /
`validate_message` on the proto; the frontend compiles + enforces them exactly like a
user-supplied `validate`, so **no new frontend validation code** is required.

---

## 5. Enum values + mappings (precise)

- **Proto** (`TextInput.Type`): `DEFAULT=0`, `PASSWORD=1`, `EMAIL=2`, `URL=3`, `PHONE=4`,
  `SEARCH=5`.
- **Backend `type` string → enum** via `_TEXT_INPUT_TYPE_DEFAULTS`:
  `"default"→DEFAULT`, `"password"→PASSWORD`, `"email"→EMAIL`, `"url"→URL`,
  `"phone"→PHONE`, `"search"→SEARCH`; anything else → `StreamlitAPIException`.
- **Frontend enum → DOM `type`** via `DOM_INPUT_TYPE_BY_PROTO`:
  `DEFAULT→"text"`, `PASSWORD→"password"`, `EMAIL→"email"`, `URL→"url"`, `PHONE→"tel"`,
  `SEARCH→"search"`. (`PHONE` is the only name that differs from its DOM value: `"tel"`.)

---

## 6. Test strategy

### Python unit (`text_input_test.py`)
- **Enum mapping**: extend `test_input_types` — parametrize all six types → expected proto
  enum. **Update the invalid-type assertion** to the new message listing all valid types
  (e.g. `"Valid types are 'default', 'password', 'email', 'url', 'phone', 'search'."`).
- **Smart defaults per type** (email/url/phone/search): assert `proto.icon`,
  `proto.placeholder`, `proto.autocomplete`, and (email/url) `proto.validate_regex` +
  `proto.validate_message`; assert phone/search set **no** `validate_regex`.
- **Opt-out (`""`)**: `icon=""` → no icon (`proto.icon == ""`) and **does not raise**;
  `placeholder=""` → `proto.placeholder == ""`; `validate=""` on `type="email"` → no
  `validate_regex`; `autocomplete=""` → `proto.autocomplete == ""`.
- **Explicit override wins**: `type="email", icon=":material/work:", placeholder="x",
  validate=("^a$","m"), autocomplete="on"` → all user values, not defaults.
- **`validate=None` semantics split**: `type="email", validate=None` → email default regex;
  `type="default", validate=None` → no regex (unchanged).
- **Backward compat**: `type="default"` and `type="password"` produce unchanged protos
  (extend/keep `test_autocomplete_defaults`; assert password → no icon, no validate,
  `autocomplete=="new-password"`).
- **Identity stability**: add a case asserting `type="email"` keyed widget ID is unchanged
  whether `icon`/`placeholder`/`validate`/`autocomplete` are omitted vs `None`; keep
  `test_falsy_validate_preserves_backwards_compatible_id` green.
- **query-params**: `bind="query-params"` allowed for email/url/phone/search (sets
  `query_param_key`); still blocked for password.

### Frontend unit (`TextInput.test.tsx`)
- Parametrized: for each `TextInputProto.Type`, assert the rendered input's `type` attribute
  (`text`/`password`/`email`/`url`/`tel`/`search`). Extend the existing
  `handles default text input type properly` test.
- Assert `email`/`url` inputs do **not** end up in a native-invalid state for a bad value
  (i.e. no `data-invalid` from React Aria) — the negative assertion validating
  `validationBehavior="aria"`. Assert the regex tooltip still drives the error when a
  `validateRegex` is set.
- If implemented: assert `enterKeyHint="search"` on a `type="search"` input and its absence
  for other types.
- Regression: password show/hide toggle still flips `type` between `password`/`text`.

### e2e (`st_text_input.py` + `st_text_input_test.py`)
- Add four inputs to the app script (one per new type), e.g. keyed `email_input`,
  `url_input`, `phone_input`, `search_input`, plus one "override defaults" email input.
- **Bump `TEXT_INPUT_ELEMENTS`** (28 → 28 + number of new inputs) and update the
  `to_have_count` expectation.
- Scenarios (aggregate to minimize browser runs):
  - Rendering snapshot(s) showing the default icons/placeholders for email/url/phone/search.
  - `type="email"` invalid value (`abc`) → regex error tooltip appears and blocks commit;
    valid value (`a@b.co`) → commits, no error. Assert **only one** error treatment (no
    duplicate/native bubble).
  - `type="url"` valid vs invalid analogous check.
  - Assert the underlying `<input>` carries the native `type` attribute (email/url/tel/search).
  - `type="search"` with `bind="query-params"` seeds/updates the URL (reuse existing
    query-param helpers).
- Note: snapshots must be regenerated (`make frontend-fast` first for FE changes); missing
  snapshot mismatches can be ignored per repo policy and updated manually.

### Typing (`text_input_types.py`)
- Add `assert_type(text_input("Email", type="email"), str)` and the same for
  `"url"`, `"phone"`, `"search"`; add one `value=None` variant (e.g.
  `assert_type(text_input("Email", value=None, type="email"), str | None)`). These are
  mypy-only (inside `TYPE_CHECKING`).

---

## 7. Key decisions & trade-offs

1. **Single source of truth in the backend.** Centralize the whole type→defaults table
   (enum, icon, placeholder, validate, autocomplete) in one module-level dict in
   `text_widgets.py`. The frontend only needs the enum→DOM-type map because the backend
   resolves all smart defaults into concrete proto fields. This keeps the smart-default
   policy in one place and avoids duplicating regexes/icons across the FE/BE boundary.

2. **Preserve widget IDs by computing identity from RAW user values.** `compute_and_register_
   element_id` must keep receiving the raw `autocomplete`/`icon`/`placeholder`/`validate`
   (as today), and only resolve type defaults *after* the ID is computed. Rationale: today
   identity uses raw `autocomplete` (`None` for almost all inputs); resolving it first would
   change the ID of **every** existing `default`/`password` input on upgrade (widget reset).
   Since `type` is already part of identity, switching types still changes the ID, and
   type-derived regex defaults intentionally stay out of identity (the `type` differentiates
   them). This is the linchpin for the "byte-for-byte unchanged" requirement and keeps
   `test_falsy_validate_preserves_backwards_compatible_id` valid.

3. **`validate=None` is redefined only for specialized types.** For `email`/`url`,
   `validate=None` (or omission) → type default regex; `validate=""` → off. For
   `default`/`password`, `None` → no validation (unchanged). Implemented by checking
   `validate is None` against the type's default *before* `_parse_text_input_validate`, so
   `""` and explicit tuples pass straight through unchanged.

4. **`icon=""` mapped to "no icon".** Because `validate_icon_or_emoji("")` raises today,
   convert `icon == ""` → `None` before the icon-marshalling/validation block. `icon=None`
   → type default. Keeps the `None`/`""` opt-out rule uniform across properties.

5. **Suppress native constraint validation via `validationBehavior="aria"`** on the React
   Aria `<TextField>` (proven pattern from `NumberInput.tsx`). This is the minimal,
   idiomatic way to guarantee the single-error-treatment requirement without touching CSS.
   Alternative considered and rejected in the spec: using browser-native
   `ValidityState.typeMismatch` for validation (would need a second FE validation channel).

6. **Enum naming `PHONE` (not `TEL`).** Aligns the enum with the public string `"phone"`;
   only the DOM value is `"tel"`, encapsulated in the FE map. `TEL` is a viable alternative
   but adds a second name-vs-value mismatch.

7. **`enterKeyHint="search"` is optional.** Type-aligned and low-risk; recommend including it
   for `type="search"` only, and not deriving `enterKeyHint`/`inputMode` for other types (per
   spec, these depend on Streamlit's Enter-to-submit behavior, not the input type).

8. **Metrics.** `@gather_metrics("text_input")` already records that `type` was passed
   (string args log only length, not the literal value). Capturing per-type adoption would
   require explicit value tracking — out of scope for this change (noted in the spec
   checklist).

---

## 8. Implementation steps (in order)

1. **Proto**: extend the `Type` enum in `TextInput.proto`; run `make protobuf`.
2. **Backend**: add the `_TEXT_INPUT_TYPE_DEFAULTS` table + regex constants; update the two
   overloads' `Literal` and the docstring; rework `_text_input` (enum resolution + raise;
   post-ID default resolution for icon/placeholder/validate/autocomplete; `icon==""`→None).
3. **Frontend**: add `DOM_INPUT_TYPE_BY_PROTO` + updated `getTypeString`; add
   `validationBehavior="aria"` to `<TextField>`; optionally `enterKeyHint="search"`.
   Rebuild with `make frontend-fast`.
4. **Python unit tests**: extend `text_input_test.py` (§6), including the updated invalid-type
   message. Run `uv run pytest lib/tests/streamlit/elements/text_input_test.py`.
5. **Typing test**: extend `text_input_types.py` (§6). Covered by `make python-types`.
6. **Frontend unit tests**: extend `TextInput.test.tsx` (§6).
   Run `yarn test lib/src/components/widgets/TextInput/TextInput.test.tsx` from `frontend/`.
7. **e2e**: extend `st_text_input.py` + `st_text_input_test.py`; bump `TEXT_INPUT_ELEMENTS`
   and `to_have_count`. Run `make run-e2e-test st_text_input_test.py` (regenerate snapshots
   as needed).
8. **Validate**: `make check` (format/lint/types/unit on changed files). Update snapshots.

---

## 9. Files touched (checklist)

| Area | File | Change |
|------|------|--------|
| proto | `proto/streamlit/proto/TextInput.proto` | add `EMAIL/URL/PHONE/SEARCH` to `Type` |
| proto (gen) | `lib/streamlit/proto/TextInput_pb2.py[i]`, `frontend/protobuf/*` | `make protobuf` |
| backend | `lib/streamlit/elements/widgets/text_widgets.py` | defaults table, `Literal`, docstring, `_text_input` resolution/mapping |
| frontend | `frontend/lib/src/components/widgets/TextInput/TextInput.tsx` | enum→DOM map, `validationBehavior="aria"`, optional `enterKeyHint` |
| test (py) | `lib/tests/streamlit/elements/text_input_test.py` | new-type mapping, defaults, opt-out, overrides, message, query-params |
| test (ty) | `lib/tests/streamlit/typing/text_input_types.py` | `assert_type` for new type literals |
| test (fe) | `frontend/lib/src/components/widgets/TextInput/TextInput.test.tsx` | DOM type per enum, aria suppression, optional enterKeyHint |
| test (e2e) | `e2e_playwright/st_text_input.py`, `st_text_input_test.py` | new inputs, count bump, scenarios, snapshots |
