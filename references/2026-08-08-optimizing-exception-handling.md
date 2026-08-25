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

**Authoritative guidance for new code:** `lib/streamlit/AGENTS.md` → Exception handling.

**Telemetry addendum (2026-08-25):** production uncaught-exception × command
combinations (below) are used to rank which bare `StreamlitAPIException` /
builtin `TypeError` clusters are worth splitting first, and which failures
could coerce or warn instead of halting the script.

---

## Goals

1. Prefer reusable exception types over one-off `StreamlitAPIException` messages.
   Specific types also make page-profile telemetry countable (`type(exc).__name__`).
2. Keep user-facing messages clear; prefer message-stable migrations when folding types.
3. Preserve backwards compatibility for imports and `isinstance` checks (aliases /
   subclasses), matching the pattern already used for folded enum errors.
4. Centralize validation in shared helpers (`layout_utils`, `policies`, etc.) so new
   commands inherit consistent errors automatically.
5. Enrich `format_uncaught_exception` with stable, low-cardinality suffixes
   (`TypeError:<param>`, `ImportError:pyarrow`) when a full type split is not ready.
6. Coerce or warn instead of raising only when there is a unique recovery and
   continuing does not hide missing data or corrupt widget state.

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

## Production telemetry (hottest uncaught exception × command)

Page-profile telemetry records `uncaught_exception` via
`format_uncaught_exception` in `lib/streamlit/runtime/metrics_util.py` and
attributes it to the last `gather_metrics` command on that run.

**How to read the labels:**

- The exception string is `type(exc).__name__`, optionally `:<param>`.
  Subclasses are **not** rolled up: `StreamlitDuplicateElementKey`,
  `StreamlitValueError`, `StreamlitPageNotFoundError`, `ArrowTypeError` are
  separate buckets. A `StreamlitAPIException` row is specifically a **bare**
  `raise StreamlitAPIException(...)`.
- Already shipped enrichment (same helper):
  - unexpected-keyword `TypeError` → `TypeError:<param>`
    (e.g. `TypeError:use_container_width`)
  - `StreamlitValueError` → `StreamlitValueError:<parameter>`
- `TypeError` / `ValueError` / `KeyError` / `ImportError` on high-frequency
  commands (`markdown`, `dataframe`, `button`, …) are **noisy**: they include
  failures **inside** the command **and** user-code errors after it (last
  command still in the tracked list). `StreamlitAPIException` and
  `MediaFileStorageError` are much more likely to originate in the command.

### Likely causes for the top combinations

| Exception | Command | Most likely in-command cause(s) |
|---|---|---|
| `StreamlitAPIException` | `session_state.set_item` / `set_attr` | Write after the widget with that key is instantiated this run. Also empty / reserved keys. |
| `MediaFileStorageError` | `image` | Local path Streamlit cannot open (`Error opening '…'`). Wrong cwd-relative path, missing file, permissions. |
| `TypeError` | `image` | Unsupported type (matplotlib `Figure`, Plotly, tensor) falling through to `BytesIO` / PIL; bad numpy dtype; unexpected kwargs (`width`, `link`, removed `use_column_width`); missing `image`. |
| `StreamlitAPIException` | `Page` | File not found; callable with no inferable title; empty / nested `url_path`; external URL missing title or `default=True`. (`Page.run()` is **not** tracked as `Page` — see `navigation`.) |
| `StreamlitAPIException` | `switch_page` | Path not in the registered page set; external URL page; `st.Page` object that is not the one `st.navigation` registered. |
| `ImportError` | `dataframe` | `import pyarrow` / pandas ABI mismatch; `.to_pandas()` of Snowpark/Polars/Dask pulling a missing extra. Also last-command user `import`. |
| `StreamlitAPIException` | `slider` | Mixed int/float/datetime types; `value` not scalar or 0–2 length sequence; `step=0`; JS number bounds; datetimes too far from 1970. (Out-of-range after serialize is already `ValueBelowMin` / `AboveMax`.) |
| `ValueError` | `dataframe` | Not the pandas constructor (that is wrapped as `StreamlitAPIException`). More likely `.to_pandas()` / interchange / Styler `_compute`, or last-command user code. Arrow leftovers would be `ArrowInvalid`, not `ValueError`, unless analytics roll up bases. |
| `TypeError` | `markdown` | Missing `body` (`st.markdown(unsafe_allow_html=True)`); unexpected kwargs (`width`, `help`, `text_alignment`, `anchors`); non-string `help=` into protobuf; last-command bleed. `body` itself is `str()`'d. |
| `TypeError` | `columns` | `spec` is `float` / numpy integer / list of strings (`(1,) * 2.0`, `len(np.int64(3))`); extra positional after `gap` became keyword-only (`st.columns(2, "small")`); unexpected kwargs. Invalid 0 / negative spec is `StreamlitInvalidColumnSpecError`. |
| `TypeError` | `selectbox` | Missing `options`; swapped args (`selectbox(options, "label")` → non-string label → protobuf); unexpected kwargs (`placeholder`, `accept_new_options`, `width`). Invalid index / incomparable options are already `StreamlitAPIException`. |
| `StreamlitAPIException` | `multiselect` | `default` not in `options` (stale default vs API-loaded options). Also incomparable option types; `filter_mode=None` + `accept_new_options`. Count vs `max_selections` is `StreamlitSelectionCountExceedsMaxError`. |
| `TypeError` | `button` | Missing / non-string `label` (protobuf); unexpected kwargs (`icon`, `type`, `shortcut`, `width`); `icon` not a str (`.startswith`). |
| `TypeError` | `dataframe` | Unexpected kwargs on older versions (`on_select`, `column_config`, `hide_index`, `width="stretch"`); pandas/Arrow conversion TypeError after the auto-fix retry; `column_order` not iterable. |
| `StreamlitAPIException` | `data_editor` | Unsupported input type; unsupported index (`MultiIndex`, …); duplicate column names; column named `_index`; `column_config` type incompatible with dtype. |
| `StreamlitAPIException` | `dataframe` | Wrapped “unable to convert to DataFrame”; invalid `on_select` / `selection_mode` combo; `selection_default` while `on_select="ignore"`; Styler above `styler.render.max_elements`; invalid `column_config`. |
| `TypeError` | `metric` | Explicit raise: non-string `label` (swapped args `st.metric(1234, "Revenue")`). Also `from_number()` on `value`/`delta`; unexpected kwargs (`chart_data`, `border`, `gauge`). |
| `StreamlitAPIException` | `button` | `st.button()` inside `st.form()`. Also invalid `shortcut` / icon. Duplicate keys are `StreamlitDuplicateElementKey`. |
| `StreamlitAPIException` | `date_input` | `value` / min / max type; min > max; default outside range; invalid `format` string. |
| `StreamlitAPIException` | `logo` | **Any** image-load failure is caught and re-raised as “image passed to st.logo is invalid” (so missing files show up here, not as `MediaFileStorageError`). Also `link` not http(s). Invalid `size` is `StreamlitValueError`. |
| `TypeError` | `text_input` | Missing / non-string `label`; unexpected kwargs (`icon`, `width`, `validate`, newer `type=` values). `value` is already `str()`'d. |
| `StreamlitAPIException` | `navigation` | Empty page list; duplicate URL pathnames; multiple `default=True`; only external pages; invalid page type; invalid `expanded`. Plus last-command bleed from `pg.run()` (“This page cannot be called directly”). |
| `KeyError` | `dataframe` | No dedicated raise. Styler internals, conversion indexing, or last-command `df[col]`. |
| `KeyError` | `page_link` | **Bug, not user error:** `page_data["url_pathname"]` while `url_pathname` is `NotRequired` and omitted from `PagesManager.get_pages()` until `st.navigation` registers pages. Should have been `StreamlitPageNotFoundError`. |
| `StreamlitAPIException` | `form` | Nested forms; duplicate form key (bare APIException, **not** `StreamlitDuplicateElementKey`). |
| `StreamlitAPIException` | `form_submit_button` | Used outside a form. Also invalid `shortcut` / icon. |
| `StreamlitAPIException` | `download_button` | Used inside a form; `data` not str/bytes/file/callable (`Invalid binary data format`); invalid `shortcut` / icon. |

### Mapping onto the clusters above

Telemetry says the **highest-volume bare `StreamlitAPIException` clusters** to
split first are:

| Cluster (this doc) | Telemetry evidence |
|---|---|
| Policy / identity | `session_state.*` write-after-widget (single hottest APIException) |
| B. Nesting / placement | `button` in form, `form` nested / dup key, `form_submit_button` outside, `download_button` in form |
| D. Type mismatches | `slider`, `date_input`, `Page`, `data_editor` unsupported type |
| J. Default not in options | `multiselect` |
| Page resolve | `Page` file missing, `switch_page`, `navigation` (plus the `page_link` KeyError bug) |
| Conversion / media | `dataframe` convert-to-DataFrame; `logo` wrapping every image failure |

---

## Finer-grained tracking (like `TypeError:<param>`)

Splitting exception **types** is the highest-leverage tracking change: telemetry
already stores `type(exc).__name__`. Converting a bare
`raise StreamlitAPIException("cannot be modified after…")` into
`StreamlitWidgetAlreadyInstantiatedError` turns an opaque bucket into a
countable one with no extra metrics work.

Two complementary layers:

### 1. Specific exception types (preferred)

Match the clusters already proposed, prioritized by telemetry. Suggested
**stable type names** (page-profile labels in parentheses):

| New / adopted type | Label | Covers |
|---|---|---|
| `StreamlitWidgetAlreadyInstantiatedError` | same | session_state set after widget |
| `StreamlitInvalidContextError` | `StreamlitInvalidContextError:<command>` | button/download in form, submit outside form, nested forms/dialogs |
| `StreamlitDefaultNotInOptionsError` | same | multiselect / select default, tabs `default` |
| `StreamlitInvalidParameterTypeError` | `StreamlitInvalidParameterTypeError:<parameter>` | slider/date/selectbox value types, metric/button label type, columns `spec` |
| `StreamlitPageNotFoundError` (adopt) | same | `Page` file missing, `switch_page`, `page_link` path miss (replace KeyError) |
| `StreamlitMissingRequiredParameterError` | `StreamlitMissingRequiredParameterError:<parameter>` | `Page` title, missing labels |
| `StreamlitInvalidRangeError` | same | date_input / slider min ≥ max |
| `StreamlitMediaNotFoundError` (or wrap `MediaFileStorageError`) | `StreamlitMediaNotFoundError` | `st.image` unreadable path |
| `StreamlitDataframeConversionError` | `StreamlitDataframeConversionError:<kind>` | convert-to-DataFrame / Arrow serialize (`kind`: `pandas`, `arrow`, `import`) |
| `StreamlitUnsupportedDataFormatError` | same | data_editor unsupported type / index |

`LocalizableStreamlitException.exec_kwargs` is already the hook
`format_uncaught_exception` uses for `StreamlitValueError:<parameter>`. New
types should put `parameter`, `command`, or `kind` in `exec_kwargs` and extend
the helper once:

```python
# format_uncaught_exception — generalize the StreamlitValueError branch
if isinstance(exc, LocalizableStreamlitException):
    for key in ("parameter", "command", "kind", "reason"):
        value = exc.exec_kwargs.get(key)
        if isinstance(value, str) and value:
            return f"{type(exc).__name__}:{value}"
```

### 2. Enrich remaining builtins (fast, no API change)

Extend `format_uncaught_exception` the same way unexpected-kwargs were added.
Keep labels short and cardinality-bounded (no file paths, no user values).

| Today | Proposed label | Regex / signal |
|---|---|---|
| `TypeError:use_container_width` | (already shipped) | `unexpected keyword argument 'X'` |
| `TypeError` | `TypeError:missing:<param>` | `missing \d+ required positional argument: 'X'` |
| `TypeError` | `TypeError:positional` | `takes \d+ positional arguments but \d+ were given` |
| `TypeError` | `TypeError:proto` | protobuf “bad argument type” / “expected … str” when assigning `label`/`help`/`body` |
| `TypeError` | `TypeError:byteslike` | `a bytes-like object is required, not 'X'` (`st.image` figures) |
| `ImportError` / `ModuleNotFoundError` | `ImportError:<module>` | first module name (`pyarrow`, `pandas`, `polars`, …); allowlist to cap cardinality |
| `MediaFileStorageError` | `MediaFileStorageError:open` | message starts with `Error opening` |
| Bare `StreamlitAPIException` | `StreamlitAPIException:<reason>` | optional stable `reason=` (bridge until the type exists) |

Optional bridge on the base class, for call sites not yet migrated:

```python
raise StreamlitAPIException(
    "`st.session_state.x` cannot be modified after the widget …",
    reason="widget_already_instantiated",
)
# → page profile: StreamlitAPIException:widget_already_instantiated
```

Do **not** put free-text messages or user values into the label.

Suggested `reason` codes for the hottest bare raises (until they get types):

| `reason` | Call site |
|---|---|
| `widget_already_instantiated` | `session_state.__setitem__` |
| `nested_form` / `duplicate_form` | `st.form` |
| `button_in_form` / `download_in_form` / `submit_outside_form` | button family |
| `default_not_in_options` | `options_selector_utils` |
| `mixed_slider_types` / `slider_step_zero` / `slider_js_bounds` | `slider.py` |
| `page_file_missing` / `page_title_required` / `url_path_nested` | `st.Page` |
| `unsupported_data_format` / `unsupported_index` / `duplicate_columns` | `data_editor` |
| `dataframe_convert` | `convert_anything_to_pandas_df` |
| `logo_invalid_image` / `logo_invalid_link` | `st.logo` |
| `date_invalid_format` / `date_invalid_range` | `date_input` |

---

## Warn / coerce instead of raising

Fail-fast stays the default (`lib/streamlit/AGENTS.md`, principle 23). A warning
or coerce is reasonable only when **all** of these hold:

1. There is a **single obvious recovery** (stringify, drop the bad default, skip
   a decorative media element).
2. Continuing does **not** silently corrupt widget/session state or hide missing
   data the user asked to see as a table.
3. The rest of the script can still produce a useful UI.

Precedent already in tree: empty widget labels warn; session-state + default
duplication warns; query-param values not in `options` are **dropped**; slider
**expands** min/max to include `value`; markdown `body` and text_input `value`
are `str()`'d.

Use `st.exception(StreamlitAPIWarning(…))` when a stack in the app is useful
(cached-widget warning), otherwise `st.warning` + logger. Prefer `show_once`
for high-frequency paths.

### Do coerce / warn (high confidence)

| Situation | Recovery | Why it is safe |
|---|---|---|
| Non-string `label` / `help` / `placeholder` (protobuf `TypeError` on button, selectbox, text_input, markdown help, …) | `str(label)` like markdown `body` and text_input `value`. Metric already raises a custom TypeError — align it. | Display-only; users already pass ints/f-strings by accident. |
| `st.columns(np.int64(3))` / pandas integer `spec` | Treat `numbers.Integral` as `int` before `(1,) * spec`. | Unique recovery; numpy scalars from widgets are common. No warning required. |
| `st.columns(["1", "2"])` numeric strings | Optional: parse to float. Weaker; could stay a TypeError wrapped as `InvalidParameterType`. | Only if we want extra leniency. |
| Slider mixed int/float | Promote to float (number_input already errors on mixed types — decide per widget; slider users hit this constantly). | UI still valid; JS slider is float anyway. Warn once. |
| Multiselect / select `default` not in `options` | Drop invalid entries, keep the rest; warn. | Query-param binding already sanitizes this way. Stale defaults vs API options should not halt the app. |
| `st.image` missing / unreadable file | Show a placeholder (or skip) + warning; do not halt. | Decorative; the rest of the app should run. Today this is `MediaFileStorageError`. |
| `st.logo` invalid image | Skip logo + warning (stop wrapping every inner exception as a fatal APIException). | Decorative chrome. |
| `date_input` default outside min/max | Clamp to range (slider already expands bounds to include `value`). | Inconsistent with slider today. Warn once. |
| Slider datetime too far from 1970 | Clamp to `_MIN_SAFE_DAY` / `_MAX_SAFE_DAY` + warning. | Extreme values are almost always mistakes; clamping preserves the widget. |

### Maybe (product call)

| Situation | If we warn instead | Risk |
|---|---|---|
| `st.download_button` inside a form | Allow it (downloads are not form submit) + warning, or treat as a documented limitation and keep the raise | Changing form semantics |
| `st.button` inside a form | Auto-promote to `form_submit_button` | Too magical; can submit accidentally |
| `Page` / `switch_page` file not found | — | Navigation is broken; keep raising (but use `StreamlitPageNotFoundError`) |
| data_editor unsupported type / index | — | Return value would be wrong; keep raising |
| dataframe convert failure | — | User asked to see data; a blank table hides the bug. Keep raising, but as `StreamlitDataframeConversionError` |

### Do not warn — keep raising

- Session-state write after the widget is instantiated (would desync UI vs state).
- Nested forms; `form_submit_button` outside a form.
- Empty `st.navigation`; duplicate URL pathnames; multiple defaults.
- Incomparable select/multiselect options (numpy arrays as elements).
- `step=0` on slider.
- `download_button` `data` type we cannot serialize.

### Fix as a bug (raise the right error)

`st.page_link("pages/foo.py")` before `st.navigation` (or in a `pages/`-directory
app whose `PageInfo` omits `url_pathname`) currently `KeyError`s. Guard with
`.get("url_pathname")` and raise `StreamlitPageNotFoundError` instead.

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

Ranked by impact (call sites / consistency / reuse / **production volume**) vs
risk (message change / `isinstance` breakage / behavior change).

| Priority | Action | Impact | Risk |
|---|---|---|---|
| **P0** | `StreamlitWidgetAlreadyInstantiatedError` (+ `reason=` bridge) for session_state set-after-widget | Hottest APIException in telemetry | Low |
| **P0** | `StreamlitInvalidContextError` for button/download in form, submit outside form, nested/dup forms | Next-hottest APIException cluster | Med (wording) |
| **P0** | Extend `format_uncaught_exception`: missing-arg / positional TypeError, `ImportError:<module>`, `MediaFileStorageError:open`, generic `exec_kwargs` suffix | Tracking only; no user behavior change | Low |
| **P0** | Continue `StreamlitValueError` for remaining pure enum stragglers | High consistency | Low (aliases) |
| **P0** | Expand integer-constraint / `InvalidMaxError`; migrate `max_upload_size`, pagination counts | Medium sites, high consistency | Low–med |
| **P1** | Coerce: `numbers.Integral` in `st.columns`; `str()` labels/help (kill protobuf TypeErrors); numpy/int labels | High TypeError volume, tiny code | Low |
| **P1** | `page_link` KeyError → `StreamlitPageNotFoundError`; adopt that type in `Page` / `switch_page` | Bug + consistency | Low–med |
| **P1** | `StreamlitDefaultNotInOptionsError` **or** drop invalid defaults + warning (query-param precedent) | High multiselect volume | Med (behavior if warning) |
| **P1** | `st.image` missing file: friendly `StreamlitMediaNotFoundError` **or** placeholder + warning | High MediaFileStorageError volume | Med if we stop halting |
| **P1** | Layout dimension **base class**; keep Width/Height/Size subclasses; fix Size message drift | High reuse | Low if subclasses kept |
| **P1** | Migrate time_widgets / slider bounds onto `ValueBelowMin` / `AboveMax` (+ `InvalidRangeError`) | ~6 bare raises | Low |
| **P1** | `StreamlitDataframeConversionError` wrapping convert / Arrow / import failures | dataframe TypeError/ValueError/ImportError/APIException | Med |
| **P2** | Missing-required / empty-label shared type (`Page` title, …) | ~16 sites + Page telemetry | Med |
| **P2** | Slider mixed int/float → coerce to float + warning; datetime clamp to JS-safe range + warning | High slider APIException volume | Med (behavior) |
| **P2** | Fold vertical / horizontal alignment into extended ValueError + aliases | Few raises | Med |
| **P2** | Mutually exclusive values + incompatible param pairs | ~10 sites | Med |
| **P2** | `st.logo`: don’t wrap every image failure as fatal; skip + warning; reuse `InvalidURLError` for `link` | Logo APIException volume | Med |
| **P3** | Empty-sequence; date_input clamp-out-of-range like slider | Small | Low–med |
| **P3** | ThemeError ∪ ThemeOptionError | Config-only | Low |
| **Defer** | Merging BelowMin∪AboveMax; flattening Bidi; erasing Width/Height/Size names; auto-promoting `st.button` in forms | Low benefit / too magical | High |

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


class StreamlitWidgetAlreadyInstantiatedError(LocalizableStreamlitException):
    def __init__(self, key: str) -> None: ...


class StreamlitDefaultNotInOptionsError(LocalizableStreamlitException):
    def __init__(self, value: object, *, command: str | None = None) -> None: ...


class StreamlitInvalidParameterTypeError(LocalizableStreamlitException):
    def __init__(self, parameter: str, expected: str, got_type: type) -> None: ...


class StreamlitDataframeConversionError(LocalizableStreamlitException):
    def __init__(self, kind: str, detail: str) -> None: ...
```

---

## Recommended next slices (implementation-sized)

Telemetry-first slices (user-visible or tracking-only) before the original
consistency work:

1. **Tracking helper:** generalize `format_uncaught_exception` over
   `LocalizableStreamlitException.exec_kwargs`; add TypeError missing-arg /
   positional, allowlisted `ImportError:<module>`, `MediaFileStorageError:open`.
   Optional `reason=` on `StreamlitAPIException` as a bridge.
2. **Session state:** `StreamlitWidgetAlreadyInstantiatedError` (or
   `reason="widget_already_instantiated"`) — hottest APIException.
3. **Forms / buttons:** `StreamlitInvalidContextError` for in-form button,
   in-form download, submit outside form, nested + duplicate forms.
4. **Cheap coerces:** `numbers.Integral` in `st.columns`; `str()` on widget
   `label` / `help` (and metric label) to eliminate protobuf TypeErrors.
5. **page_link KeyError:** `.get("url_pathname")` + `StreamlitPageNotFoundError`;
   same type for `Page` file-missing and `switch_page`.
6. **Multiselect default:** drop values not in `options` + warning, **or**
   `StreamlitDefaultNotInOptionsError` if we want to keep fail-fast.
7. **st.image missing file:** dedicated media error **or** placeholder + warning
   so the rest of the app still runs.
8. **Integer constraints / bounds / layout base / logo URL** — original slices
   1–5 below, still worth doing.

Original consistency slices:

1. **Integer constraints:** introduce constraint helper; migrate
   `max_upload_size` (file_uploader + chat) and pagination page counts; leave
   `tab_index` (-1 allowed) as a documented special case.
2. **Bounds adoption:** replace bare min/max/value raises in `time_widgets.py` /
   remaining slider cases with `ValueBelowMin` / `ValueAboveMax` /
   `InvalidRangeError`.
3. **Layout dimension base:** add base class under Width/Height/Size without
   changing call-site exception names; fix Size allowed-values message.
4. **Context / nesting:** introduce `StreamlitInvalidContextError` for form /
   dialog / bottom / chat_input placement errors (overlaps telemetry slice 3).
5. **Page not found:** converge switch_page / Page construction onto
   `StreamlitPageNotFoundError` (overlaps telemetry slice 5).

---

## Related files

- `lib/streamlit/errors.py` — exception definitions + aliases
- `lib/streamlit/AGENTS.md` — Exception handling guidance for new code
- `lib/streamlit/runtime/metrics_util.py` — `format_uncaught_exception` (TypeError kwarg + StreamlitValueError param)
- `lib/streamlit/runtime/state/session_state.py` — write-after-widget APIException
- `lib/streamlit/elements/lib/layout_utils.py` — width/height/size/alignment validators
- `lib/streamlit/elements/lib/policies.py` — label_visibility and widget policies
- `lib/streamlit/elements/lib/options_selector_utils.py` — default-not-in-options
- `lib/streamlit/elements/widgets/button.py` — form placement + `page_link` url_pathname KeyError
- `lib/streamlit/runtime/pages_manager.py` — default `PageInfo` omits `url_pathname`
- `lib/streamlit/elements/lib/image_utils.py` / `memory_media_file_storage.py` — image open failures
- `lib/streamlit/dataframe_util.py` — convert-to-DataFrame wrapping
