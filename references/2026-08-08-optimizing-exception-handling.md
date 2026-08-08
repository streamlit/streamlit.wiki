# Optimizing exception handling (public API)

Research notes on unifying Streamlit public-API exceptions into shared types.
Intended as a follow-up roadmap after introducing `StreamlitValueError` and folding
several enum-like specialized errors into it.

**Scope:** user-facing `st.*` surface — `lib/streamlit/elements/`, `commands/`,
`navigation/`, `runtime/caching/`, plus shared helpers like `runtime/state/widgets.py`
and layout validators. Internal runtime / server errors are out of scope unless they
leak into the public API.

**Snapshot (2026-08-08, current branch):**

| Metric | Approx. |
|---|---|
| Bare `raise StreamlitAPIException` in public-API dirs | ~176 |
| `raise StreamlitValueError` | ~55 |
| Specialized localizable types in `errors.py` | ~40 public-API-related |
| Hottest bare-raise files | `time_widgets.py` (16), `navigation/page.py` (15), `slider.py` (8), `media.py` (8) |

**Authoritative guidance for new code:** `lib/AGENTS.md` → Exception handling.

---

## Goals

1. Prefer reusable exception types over one-off `StreamlitAPIException` messages.
2. Keep user-facing messages clear; prefer message-stable migrations when folding types.
3. Preserve backwards compatibility for imports and `isinstance` checks (aliases /
   subclasses), matching the pattern already used for folded enum errors.
4. Centralize validation in shared helpers (`layout_utils`, `policies`, etc.) so new
   commands inherit consistent errors automatically.

---

## Current shared exception inventory

Definitions live in `lib/streamlit/errors.py`.

### Base / infrastructure

| Type | Role |
|---|---|
| `Error` | Root for Streamlit errors |
| `MarkdownFormattedException` | Markdown-capable messages |
| `StreamlitAPIException` | Public API malformed-use base |
| `LocalizableStreamlitException` | Template `.format(**kwargs)` + `exec_kwargs` |
| `StreamlitAPIWarning` / `StreamlitModuleNotFoundError` | Warning path (not typical raises) |

### Value / enum validation

| Type | Role |
|---|---|
| **`StreamlitValueError(parameter, valid_values)`** | Finite Literal / enum-like sets |
| Aliases → `StreamlitValueError` | `StreamlitInvalidPageLayoutError`, `StreamlitInvalidTextAlignmentError`, `StreamlitInvalidBindValueError`, `StreamlitInvalidPersistStateError` |
| `StreamlitInvalidSidebarStateError` | Enum **or** positive int (pixel width) |
| `StreamlitInvalidVerticalAlignmentError` / `HorizontalAlignmentError` / `ColumnGapError` | Enum-like with `element_type` (gap also allows int / `None`) |
| `StreamlitInvalidMenuItemKeyError` | Closed menu-item key set |
| `StreamlitInvalidColorError` | Color format validation |
| `StreamlitInvalidNumberFormatError` | `st.number_input` format string |

### Layout dimensions

| Type | Role |
|---|---|
| `StreamlitInvalidWidthError` / `HeightError` / `SizeError` | Positive pixels + semantic strings |
| `StreamlitInvalidColumnSpecError` | `st.columns` spec shape |

### Bounds / numeric constraints

| Type | Role |
|---|---|
| `StreamlitValueBelowMinError` / `ValueAboveMaxError` | `value` vs min/max |
| `StreamlitInvalidMaxError` | Positive-int “max_*” params (currently only `max_selections`) |
| `StreamlitSelectionCountExceedsMaxError` | Multiselect default/state vs `max_selections` |
| `StreamlitMixedNumericTypesError` | int/float mixing in number_input |
| `StreamlitJSNumberBoundsError` | JS numeric limits |

### Policy / identity

| Type | Role |
|---|---|
| `DuplicateWidgetID` → `StreamlitDuplicateElementId` / `Key` | Duplicate auto-ID vs user key |
| `StreamlitInvalidFormCallbackError` | `on_change` inside forms |
| `StreamlitValueAssignmentNotAllowedError` | Session-state write forbidden |
| `UnserializableSessionStateError` | Session state serialization |

### Pages / navigation / query params

| Type | Role |
|---|---|
| `StreamlitMissingPageLabelError` | External `st.page_link` needs label |
| `StreamlitPageNotFoundError` | Missing page path |
| `StreamlitInvalidURLError` | Menu / page-config URLs |
| `StreamlitQueryParamDictValueError` | Query param value is a dict |

### Theme / auth / secrets / time strings / bidi

| Type | Role |
|---|---|
| `StreamlitInvalidThemeError` / `ThemeOptionError` / `ThemeSectionError` | Theme config (mostly non-`st.*`) |
| `StreamlitAuthError` / `StreamlitMissingAuthlibError` | Auth |
| `StreamlitSecretNotFoundError` | Secrets |
| `StreamlitBadTimeStringError` | TTL / duration string parse |
| `BidiComponent*` (4 types) | CCv2 bidirectional components |

---

## Already done (recent)

Enum-like bare `StreamlitAPIException` raises were migrated to `StreamlitValueError`
for parameters such as:

- `label_visibility`, button `type` / `icon_position`, button-group `selection_mode` / `style`
- chart `on_select` / `theme` / `stack`, dialog `on_dismiss`
- cache `persist` / `scope`, nav `position`, rerun `scope`, logo `size`
- chat `accept_file` / `submit_mode` / sample rates, camera `resolution`
- metric `delta_color` / `delta_arrow`, feedback `options`, status `state`
- dataframe / plotly / pydeck invalid `selection_mode` membership

Specialized near-duplicates were folded into `StreamlitValueError` with **aliases**
kept at the bottom of `errors.py` for import / `isinstance` compatibility:

- `StreamlitInvalidPageLayoutError`
- `StreamlitInvalidTextAlignmentError`
- `StreamlitInvalidBindValueError`
- `StreamlitInvalidPersistStateError`

**Note on aliases:** because they point at the same class, `isinstance(exc, OldName)`
is true for *any* `StreamlitValueError`. Prefer empty subclasses + raising the
subclass at former call sites if finer-grained checks are needed later.

---

## Unification candidates among existing specialized classes

### 1. Alignment / gap / sidebar → `StreamlitValueError` (or extended)

| Classes | VerticalAlignment, HorizontalAlignment, ColumnGap, SidebarState |
|---|---|
| Why | All are “parameter ∉ allowed set”; `text_alignment` already uses `StreamlitValueError` |
| Call sites | Vertical 2, Horizontal 1, Gap 1, Sidebar 2 |
| Proposal | Fold pure string enums (vertical / horizontal) into `StreamlitValueError` with aliases. For gap / sidebar (int / `None` mixed), either keep specialized **or** extend ValueError: |

```python
class StreamlitValueError(LocalizableStreamlitException):
    def __init__(
        self,
        parameter: str,
        valid_values: list[str],
        *,
        element_type: str | None = None,
        got: object | None = None,
        extra_hint: str | None = None,
    ) -> None: ...
```

| Priority | P2 — few raises; message / `isinstance` tradeoffs |
|---|---|

### 2. Width / Height / Size → shared dimension base

| Classes | `StreamlitInvalidWidthError`, `HeightError`, `SizeError` |
|---|---|
| Why | Near-identical messages; validators already centralized in `layout_utils.py` |
| Call sites | 3 raises each (all in `layout_utils`); **many** tests assert concrete Width/Height types |
| Proposal | Introduce `StreamlitInvalidDimensionError` as a **base**; keep Width/Height/Size subclasses so `pytest.raises(StreamlitInvalidWidthError)` keeps working. Also fix Size allowed-values message drift vs `validate_space_size` (xxsmall…xxlarge). |
| Priority | **P1** — high conceptual reuse, low risk if subclasses remain |

### 3. ThemeError / ThemeOptionError / ThemeSectionError

| Classes | Three theme exceptions |
|---|---|
| Why | Theme + ThemeOption are free-form message wrappers; Section is structured |
| Call sites | Mostly `config_util.py` (not `st.*`) |
| Proposal | Soft-merge Theme ∪ ThemeOption; keep Section |
| Priority | P3 — outside public `st.*` focus |

### 4. ValueBelowMin / ValueAboveMax

| Classes | Symmetric bounds pair |
|---|---|
| Call sites today | `number_input` (2), `slider` (2). **time_widgets still uses bare APIException** for the same idea |
| Proposal | Keep two types (clear names) or add a shared base. Bigger win: **adopt** them in time/date paths rather than merging the pair |
| Priority | **P1** (adoption) over merging |

### 5. DuplicateElementId / Key / DuplicateWidgetID

Already unified under `DuplicateWidgetID`. Do **not** flatten further. Optional:
route form duplicate-key raises through `DuplicateWidgetID` instead of bare APIException.

### 6. PageNotFound vs MissingPageLabel

Different failure modes (resolve vs required arg). Do **not** merge. Instead, route
parallel bare “Could not find page” raises (`execution_control.switch_page`,
`navigation/page.py`) through `StreamlitPageNotFoundError`.

### 7. BidiComponent* errors

Keep specialized (domain vocabulary, one module, clear names). Optional shared
`BidiComponentError` base only.

### 8. `StreamlitInvalidMaxError` vs bare positive-int patterns

| Today | Only `multiselect.max_selections` uses `StreamlitInvalidMaxError` |
|---|---|
| Bare near-duplicates | `file_uploader` / `chat` `max_upload_size`; `pagination` `num_pages` / `max_visible_pages`; `iframe` / custom component `tab_index` (allows -1) |
| Proposal | Expand to a small integer-constraint helper (positive / non-negative / custom prose), keep `StreamlitInvalidMaxError` as the positive “max_*” facade |

```python
class StreamlitInvalidIntegerConstraintError(LocalizableStreamlitException):
    def __init__(
        self,
        command: str,
        parameter: str,
        value: object,
        *,
        must_be: str,  # "a positive integer", "a non-negative integer", ...
        corrective_action: str | None = None,
    ) -> None: ...
```

| Priority | **P0** — high consistency, moderate call-site count |

---

## Recurring bare `StreamlitAPIException` clusters

Clusters of one-off raises that look like shared types. Counts are approximate.

### A. Missing required parameter / empty label (~16+)

**Examples:** expander/popover label, dialog title, chat message name, toast body,
`st.Page` title requirements.

**Proposed:**

```python
class StreamlitMissingRequiredParameterError(LocalizableStreamlitException):
    def __init__(self, command: str, parameter: str, detail: str | None = None) -> None: ...
```

`StreamlitMissingPageLabelError` could become a subclass/alias.

### B. Nesting / placement forbidden (~7–10)

**Examples:** nested forms, nested dialogs, `chat_input` in form, `st.bottom` in
sidebar/dialog, fragment container write restrictions.

**Proposed:**

```python
class StreamlitInvalidContextError(LocalizableStreamlitException):
    def __init__(
        self, command: str, disallowed_context: str, detail: str | None = None
    ) -> None: ...
```

Keep `StreamlitInvalidFormCallbackError` separate (callback policy, not nesting).

### C. Incompatible option combinations (~7+)

**Examples:** bind + password; cache `background` + `persist`; background without
`ttl`; `filter_mode=None` with `accept_new_options`; `selection_default` when
`on_select="ignore"`; `scope="fragment"` outside a fragment.

**Proposed:** `StreamlitIncompatibleParametersError(parameters, explanation)`.

### D. Type mismatches — wrong Python type, not enum (~25–33)

**Examples:** time/date/slider value types, progress types, selectbox index type,
navigation page input type.

**Proposed:** gradual `StreamlitInvalidParameterTypeError(parameter, expected, got_type)`
behind shared validators — do **not** force one mega-type overnight.

### E. Empty options / non-empty collections (~4–6)

**Examples:** `select_slider` options, `menu_button` options, `st.tabs`,
`st.navigation` pages.

**Proposed:** `StreamlitEmptySequenceError(parameter, command=None)`.

### F. Mutual exclusivity (~6+)

**Examples:** dataframe row/column/cell mode conflicts; pydeck single vs multi-object.
(Invalid unknown modes already use `StreamlitValueError`.)

**Proposed:** `StreamlitMutuallyExclusiveValuesError(parameter, values)`.

### G. Integer / index constraints (~7+)

See `StreamlitInvalidMaxError` expansion above. Index-in-range (radio/selectbox)
may want `StreamlitIndexOutOfRangeError` instead of a “positive max” type.

### H. Bounds still bare (~6)

**Examples:** `time_widgets` min/max/value; `slider` min &lt; max.

**Proposed:** reuse `ValueBelowMin` / `ValueAboveMax`; add
`StreamlitInvalidRangeError(min_value, max_value)` for min ≥ max.

### I. URL validation (~2–4)

**Examples:** `st.logo` link validation still bare; `StreamlitInvalidURLError` already
exists for page config menu items — **reuse** it.

### J. Default not in options (~2)

**Examples:** select default / default tab.

**Proposed:** `StreamlitDefaultNotInOptionsError(value)`.

---

## What should NOT be unified

| Keep specialized | Why |
|---|---|
| BidiComponent* | Domain-specific; low volume |
| Duplicate Id vs Key | Different user fixes; already share `DuplicateWidgetID` |
| PageNotFound vs MissingPageLabel | Resolve failure ≠ missing arg |
| FormCallback / ValueAssignmentNotAllowed | Unique policy semantics |
| SelectionCountExceedsMax | Runtime/state narrative, not simple param validation |
| MixedNumericTypes / JSNumberBounds / NumberFormat | number_input-specific |
| InvalidColor / BadTimeString / SecretNotFound / Auth | Format / domain specific |
| InvalidColumnSpec | Structural, not enum |
| Width / Height / Size **public names** | High test / `isinstance` surface — share a base, don’t erase |
| One-off media / map / pdf / write / parser errors | Low reuse |
| Fragment parallel-write messages | Rare runtime concurrency policy |

---

## Priority roadmap

Ranked by impact (call sites / consistency / reuse) vs risk (message change /
`isinstance` breakage).

| Priority | Action | Impact | Risk |
|---|---|---|---|
| **P0** | Continue `StreamlitValueError` for remaining pure enum stragglers | High consistency | Low (aliases) |
| **P0** | Expand integer-constraint / `InvalidMaxError`; migrate `max_upload_size`, pagination counts | Medium sites, high consistency | Low–med |
| **P1** | Layout dimension **base class**; keep Width/Height/Size subclasses; fix Size message drift | High reuse | Low if subclasses kept |
| **P1** | Migrate time_widgets / slider bounds onto `ValueBelowMin` / `AboveMax` (+ `InvalidRangeError`) | ~6 bare raises | Low |
| **P1** | `StreamlitInvalidContextError` for nesting / placement | ~8 user-visible sites | Med (wording) |
| **P2** | Missing-required / empty-label shared type | ~16 sites | Med |
| **P2** | Fold vertical / horizontal alignment into extended ValueError + aliases | Few raises | Med |
| **P2** | Mutually exclusive values + incompatible param pairs | ~10 sites | Med |
| **P2** | Route switch_page / Page file-missing through `StreamlitPageNotFoundError` | Consistency | Med |
| **P3** | Empty-sequence, default-not-in-options, reuse `InvalidURLError` | Small | Low |
| **P3** | ThemeError ∪ ThemeOptionError | Config-only | Low |
| **Defer** | Merging BelowMin∪AboveMax; flattening Bidi; erasing Width/Height/Size names | Low benefit | High |

---

## Backwards-compatibility playbook

Pattern already used in `errors.py`:

```python
# Backwards-compatible aliases for exceptions folded into StreamlitValueError.
StreamlitInvalidPageLayoutError = StreamlitValueError
# ...
```

Guidelines for future folds:

1. Prefer **subclass or alias** over deleting a public exception name.
2. Preserve `pytest.raises(OldName)` and external `isinstance` when practical.
3. Prefer message-stable migrations; use optional kwargs when richer prose is needed.
4. Convert at **central validators** first (`layout_utils`, `policies`,
   `options_selector_utils`) for maximum leverage.
5. Document new shared types in `lib/AGENTS.md` Exception handling when they become
   the recommended default for a class of errors.

---

## Suggested new constructors (sketches)

```python
class StreamlitInvalidIntegerConstraintError(LocalizableStreamlitException):
    def __init__(
        self,
        command: str,
        parameter: str,
        value: object,
        *,
        must_be: str,
        corrective_action: str | None = None,
    ) -> None: ...


class StreamlitInvalidContextError(LocalizableStreamlitException):
    def __init__(
        self, command: str, disallowed_context: str, detail: str | None = None
    ) -> None: ...


class StreamlitInvalidRangeError(LocalizableStreamlitException):
    def __init__(
        self,
        min_value: object,
        max_value: object,
        *,
        parameter_min: str = "min_value",
        parameter_max: str = "max_value",
    ) -> None: ...


class StreamlitMissingRequiredParameterError(LocalizableStreamlitException):
    def __init__(
        self, command: str, parameter: str, detail: str | None = None
    ) -> None: ...


class StreamlitMutuallyExclusiveValuesError(LocalizableStreamlitException):
    def __init__(self, parameter: str, values: Collection[str]) -> None: ...


class StreamlitIncompatibleParametersError(LocalizableStreamlitException):
    def __init__(self, parameters: list[str], explanation: str) -> None: ...
```

---

## Recommended next slices (implementation-sized)

1. **Integer constraints:** introduce constraint helper; migrate
   `max_upload_size` (file_uploader + chat) and pagination page counts; leave
   `tab_index` (-1 allowed) as a documented special case.
2. **Bounds adoption:** replace bare min/max/value raises in `time_widgets.py` /
   remaining slider cases with `ValueBelowMin` / `ValueAboveMax` /
   `InvalidRangeError`.
3. **Layout dimension base:** add base class under Width/Height/Size without
   changing call-site exception names; fix Size allowed-values message.
4. **Context / nesting:** introduce `StreamlitInvalidContextError` for form /
   dialog / bottom / chat_input placement errors.
5. **Page not found:** converge switch_page / Page construction onto
   `StreamlitPageNotFoundError`.

---

## Related files

- `lib/streamlit/errors.py` — exception definitions + aliases
- `lib/AGENTS.md` — Exception handling guidance for new code
- `lib/streamlit/elements/lib/layout_utils.py` — width/height/size/alignment validators
- `lib/streamlit/elements/lib/policies.py` — label_visibility and widget policies
