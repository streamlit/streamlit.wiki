# Optimizing exception handling (public API)

Research notes on unifying Streamlit public-API exceptions into shared types.
Started as a follow-up roadmap after introducing `StreamlitValueError`; the
high-volume reusable clusters have now shipped, and remaining one-offs carry
a kebab-case `error_id` for telemetry.

**Scope:** user-facing `st.*` surface — `lib/streamlit/elements/`, `commands/`,
`navigation/`, `runtime/caching/`, plus shared helpers like `runtime/state/widgets.py`
and layout validators. Internal runtime / server errors are out of scope unless they
leak into the public API.

**Authoritative guidance for new code:** `lib/streamlit/AGENTS.md` → Exception handling.

**Snapshot (2026-08-29, after [#16702](https://github.com/streamlit/streamlit/pull/16702)
plus a native-raise inventory).**
Counts are AST `raise` sites on `origin/develop` (includes qualified names such as
`errors.StreamlitValueError(...)`). Public-API dirs = `elements/`, `commands/`,
`navigation/`, `runtime/caching/`. Custom-exception centralization and unused-class
notes: [Custom exceptions to centralize](#custom-exceptions-to-centralize-in-errorspy)
and [Unused vs keep](#unused-vs-keep). Bare `StreamlitAPIException` sites are
split into **tagged** (`error_id=`) vs **untagged** (allowlisted for a
specialized-type follow-up in `lib/tests/streamlit/errors_test.py`).
Native `ValueError` / `TypeError` / `RuntimeError` / `ImportError` leaks that
users still see from `st.*` or config: [Native and external exception types](#native-and-external-exception-types).

| Metric | Public-API dirs | All `lib/streamlit` |
|---|---|---|
| Bare `raise StreamlitAPIException` | 81 (61 tagged / 20 untagged; was ~149, originally ~176) | 131 (100 tagged / 31 untagged; +2 vs [#16701](https://github.com/streamlit/streamlit/pull/16701) from splitting `delta_generator.py` `__getattr__` into three raises) |
| `raise StreamlitValueError` | 78 (was ~57) | 84 |
| `raise StreamlitInvalidParameterTypeError` | 33 (was ~15) | 34 |
| `raise StreamlitMissingRequiredParameterError` | 20 (was ~12) | 22 |
| `raise StreamlitInvalidLayoutContextError` | 12 (was 5) | 14 |
| `raise StreamlitIncompatibleParametersError` | 8 | 9 |
| `raise StreamlitValueOutOfRangeError` | 8 | 8 |
| `raise StreamlitInvalidMinMaxError` | 3 | 3 |
| Hottest remaining **untagged** files | `arrow.py` / `vega_charts.py` (3), `deck_gl_json_chart.py` / `built_in_chart_utils.py` / `color_picker.py` / `pagination.py` (2) | plus `lazy_df_source.py` (3), `sql_connection.py` / `theme_util.py` (2) |
| Native builtin `raise` sites (excl. vendor / hello / templates) | — | **277** (`RuntimeError` 82, `NotImplementedError` 60, `ValueError` 55, `KeyError` 28, `TypeError` 27, `AttributeError` 16, plus a handful of `FileNotFoundError` / `ImportError` / `ModuleNotFoundError`). Most should stay native; the user-facing subset is the new workstream |

`time_widgets.py` has **no** remaining bare `StreamlitAPIException` (was 8).
`commands/navigation.py` leftover uniqueness / default-page policy raises now
carry `error_id` (`navigation-duplicate-url-pathname`,
`navigation-multiple-default-pages`, `navigation-external-only-pages`).

---

## Shipped PRs

| PR | Merged | What landed |
|---|---|---|
| [#16422](https://github.com/streamlit/streamlit/pull/16422) | 2026-08-11 | Enum-like bare `StreamlitAPIException` → `StreamlitValueError`. Folded four specialized names into aliases (later **deleted** in [#16656](https://github.com/streamlit/streamlit/pull/16656)). Documented preferred types in `lib/streamlit/AGENTS.md`. |
| [#16637](https://github.com/streamlit/streamlit/pull/16637) | 2026-08-25 | Telemetry-first types + cheap coerces: widget-already-instantiated, layout/form context, parameter type, default-not-in-options, page-not-found adoption, dataframe conversion wrap, label/`help` `str()` coercion, `st.columns` `numbers.Integral`, duplicate form keys → `StreamlitDuplicateElementKey`, `format_uncaught_exception` enrichment. |
| [#16508](https://github.com/streamlit/streamlit/pull/16508) | 2026-08-26 | `StreamlitMissingRequiredParameterError` for missing/empty required params; metrics suffix `:<parameter>`. Temporary `StreamlitMissingPageLabelError` alias (removed in [#16656](https://github.com/streamlit/streamlit/pull/16656)). |
| [#16668](https://github.com/streamlit/streamlit/pull/16668) | 2026-08-27 | Shared-type adoption: missing-param (no `command` arg), incompatible-param pairs, remaining layout/form/dialog/fragment context, empty collections, tabs type/`default`. Folded size / alignment / gap / sidebar / menu-key types into `StreamlitValueError` (aliases removed in the next PR). |
| [#16656](https://github.com/streamlit/streamlit/pull/16656) | 2026-08-27 | Remaining navigation / heading / media / progress / connection / runtime type+value migrations. **Deleted** unused exception classes and all deprecated identity aliases (`StreamlitInvalidPageLayoutError`, `StreamlitInvalidSizeError`, `StreamlitMissingPageLabelError`, `StreamlitModuleNotFoundError`, …) after a GitHub code-search found zero in-the-wild imports. |
| [#16690](https://github.com/streamlit/streamlit/pull/16690) | 2026-08-28 | `StreamlitInvalidRangeError` (later renamed), protocol-aware `StreamlitInvalidURLError`, `BidiComponentError` base. Adopted typed errors for URL/`logo` link, integer `max_*` constraints, slider `step=0` / date format, layout leftovers. **Removed** `StreamlitInvalidMaxError` (no alias). See [cuts](#cut-from-16690-size). |
| [#16698](https://github.com/streamlit/streamlit/pull/16698) | 2026-08-28 | Removed unused `SecretErrorMessages` hook. `StreamlitSecretNotFoundError` now takes a format template + kwargs (`LocalizableStreamlitException`). Fixed brace-in-path `KeyError` from interpolating an already-formatted f-string. Dropped dead `Secrets.set_suppress_print_error_on_exception`. |
| [#16701](https://github.com/streamlit/streamlit/pull/16701) | 2026-08-28 | Renamed unreleased `StreamlitInvalidRangeError` → **`StreamlitInvalidMinMaxError`** (no alias). Added **`StreamlitValueOutOfRangeError`** for closed `[min, max]` intervals (`progress`, `feedback`, `pagination` default, radio/selectbox `index`, time/datetime `step`). Pagination `default` type → `StreamlitInvalidParameterTypeError`. Slider equal-bounds message now says the values must not be equal. |
| [#16702](https://github.com/streamlit/streamlit/pull/16702) | 2026-08-28 | Optional kebab-case **`error_id`** on remaining one-off `StreamlitAPIException` sites (94 unique slugs; reused when the same error is raised from multiple sites). Uncaught-exception telemetry is `StreamlitAPIException:<error_id>`. Sites that already match a specialized type stay **untagged** behind `_UNTAGGED_STREAMLIT_API_EXCEPTION_SITES`. `LocalizableStreamlitException` reserves `error_id` (not interpolated; `parameter` still wins). `StreamlitSecretNotFoundError` is tagged so its four failure modes stay distinguishable. **No user-facing message-text changes.** |
| [#16707](https://github.com/streamlit/streamlit/pull/16707) | open | Leftover user-facing native `st.*` raises → existing Streamlit types (json `expanded`, metric `value`/`delta`, subtitles, media binary, dataframe leftovers, unregistered CCv2). Remaining production `StreamlitAPIException` constructors must pass `error_id` (allowlist removed). Chart-local classes folded to tagged one-offs. See [cuts](#cut-from-16707-size). |

Implementation notes that differ from the original sketches in this doc:

- Layout/form/dialog/fragment placement uses **`StreamlitInvalidLayoutContextError`**, a free-form `StreamlitAPIException` subclass (not the sketched Localizable `StreamlitInvalidContextError:<command>`). Telemetry is the type name only. Adopted for button/download/menu in form, submit outside, nested forms, `chat_input` in form, nested dialogs, `st.bottom` placement, parallel-fragment container writes, and `st.rerun(scope="fragment")` outside a fragment.
- Historical names were briefly **identity aliases**, then **deleted** in [#16656](https://github.com/streamlit/streamlit/pull/16656) (zero measured adoption). Do not resurrect them.
- `format_uncaught_exception` suffixes Localizable `parameter` (plus TypeError missing-arg, allowlisted ImportError, missing `st.*` AttributeError) and `StreamlitAPIException.error_id` when there is no `parameter` (`StreamlitAPIException:<error_id>`). `parameter` wins if both are set. No `reason=` bridge, no `command`/`kind` suffixes, no `MediaFileStorageError:open`. `StreamlitIncompatibleParametersError` is **type name only** (uses go in the message, not telemetry).
- `error_id` is keyword-only, kebab-case, unique per distinct error (reuse the same id across sites). It is reserved on `LocalizableStreamlitException` so it is not interpolated into the message or stored in `exec_kwargs`. `StreamlitSecretNotFoundError` is tagged (`failed-parsing-secrets-file`, `secrets-directory-entry-not-folder`, `invalid-secrets-path`, `no-secrets-found`). Do **not** tag sites in `_UNTAGGED_STREAMLIT_API_EXCEPTION_SITES` — migrate those to a specialized type instead.
- `StreamlitDataframeConversionError` is a plain `StreamlitAPIException` subclass (no `:<kind>`).
- `StreamlitInvalidParameterTypeError(parameter, provided_type, expected_types, *, detail=None)` takes **string** type names, not a `type` object.
- `StreamlitMissingRequiredParameterError(parameter, *, detail=None)` does **not** take a `command` name (the traceback already has it).
- `StreamlitIncompatibleParametersError(first_use, second_use, *other_uses, *, explanation=None)` takes use strings, not a mapping.
- Multiselect/select defaults that are not in `options` still **fail-fast** (`StreamlitDefaultNotInOptionsError`); they are not dropped with a warning. `st.tabs` `default` uses `StreamlitValueError` (message is worded for widget options, not tab labels).
- `StreamlitInvalidURLError(url, protocols=...)` — `protocols` is required at the type level and defaults to `("http", "https", "mailto")`. `st.logo(link=)` passes `("http", "https")`.
- `StreamlitInvalidMaxError` was removed in [#16690](https://github.com/streamlit/streamlit/pull/16690) with no alias; `max_selections` / `max_upload_size` raise `StreamlitValueError`.
- `StreamlitInvalidRangeError` never shipped under that name; [#16701](https://github.com/streamlit/streamlit/pull/16701) renamed it to `StreamlitInvalidMinMaxError` before release.

---

## Goals

1. Prefer reusable exception types over one-off `StreamlitAPIException` messages.
   Specific types also make page-profile telemetry countable (`type(exc).__name__`).
2. Keep user-facing messages clear; prefer message-stable migrations when folding types.
3. Preserve backwards compatibility for imports and `isinstance` checks only when
   there is measured adoption. Unused public names from this series were deleted
   rather than aliased ([#16656](https://github.com/streamlit/streamlit/pull/16656),
   [#16690](https://github.com/streamlit/streamlit/pull/16690),
   [#16701](https://github.com/streamlit/streamlit/pull/16701)).
4. Centralize validation in shared helpers (`layout_utils`, `policies`, etc.) so new
   commands inherit consistent errors automatically.
5. Enrich `format_uncaught_exception` with stable, low-cardinality suffixes
   (`TypeError:<param>`, `ImportError:pyarrow`, `StreamlitAPIException:<error_id>`)
   when a full type split is not ready.
6. Coerce or warn instead of raising only when there is a unique recovery and
   continuing does not hide missing data or corrupt widget state.

---

## Current shared exception inventory

Definitions live in `lib/streamlit/errors.py`. There are **no** deprecated
identity aliases left in that file.

### Base / infrastructure

| Type | Role |
|---|---|
| `Error` | Root for Streamlit errors |
| `MarkdownFormattedException` | Markdown-capable messages |
| `StreamlitAPIException` | Public API malformed-use base. Optional kebab-case `error_id` for remaining one-offs (`StreamlitAPIException:<error_id>`). Prefer a subclass when one fits. |
| `StreamlitDataframeConversionError` | Pandas / Arrow conversion leftovers (`dataframe_util`) |
| `LocalizableStreamlitException` | Template `.format(**kwargs)` + `exec_kwargs` |
| `StreamlitAPIWarning` | Warning path (not typical raises) |

### Value / enum validation

| Type | Role |
|---|---|
| **`StreamlitValueError(parameter, valid_values, *, detail=None)`** | Finite Literal / enum-like sets, or a short open-ended constraint (e.g. `"a positive duration"`). Also used for space `size`, `gap`, alignment, sidebar state, menu-item keys, `max_selections` / `max_upload_size`, slider `step=0`, date/datetime `format` |
| `StreamlitInvalidColorError` | Color format validation (`color_util`). **Name collision:** Altair helpers define a *different* class with this name — see [Custom exceptions to centralize](#custom-exceptions-to-centralize-in-errorspy) |
| `StreamlitInvalidNumberFormatError` | `st.number_input` format string |

### Required params / types / defaults / context / conflicts

| Type | Role |
|---|---|
| **`StreamlitMissingRequiredParameterError(parameter, *, detail=None)`** | Missing / `None` / empty required param, including empty sequences. Telemetry: `:<parameter>` |
| **`StreamlitInvalidParameterTypeError(parameter, provided_type, expected_types, *, detail=None)`** | Wrong Python type. Telemetry: `:<parameter>` |
| **`StreamlitDefaultNotInOptionsError(value)`** | Default / index not in widget `options` (centralized in `options_selector_utils`) |
| **`StreamlitIncompatibleParametersError(first_use, second_use, *other_uses, *, explanation=None)`** | Two or more parameter uses cannot be combined. Telemetry: type name only |
| **`StreamlitInvalidLayoutContextError`** | Command used in a disallowed layout, form, dialog, or fragment context (free-form message) |
| **`StreamlitWidgetAlreadyInstantiatedError(key)`** | Session-state write after the widget is instantiated this run |

### Layout dimensions

| Type | Role |
|---|---|
| `StreamlitInvalidWidthError` / `HeightError` | Positive pixels + semantic strings (`stretch` / `content`) |
| Size / gap / alignment | **`StreamlitValueError`** — `validate_space_size` lists `xxsmall`…`xxlarge` (former `StreamlitInvalidSizeError` message drift is fixed) |
| `StreamlitInvalidColumnSpecError` | `st.columns` spec shape (empty / non-positive weights) |

### Bounds / numeric constraints

| Type | Role |
|---|---|
| `StreamlitValueBelowMinError` / `ValueAboveMaxError` | Widget `value` vs user-configured min/max (`number_input`, slider serialized value, `date_input` / `datetime_input` defaults) |
| **`StreamlitInvalidMinMaxError(min_value, max_value)`** | Inverted bounds. Slider also rejects equal min/max; date/datetime keep single-day / single-instant ranges (`min == max`) |
| **`StreamlitValueOutOfRangeError(parameter, value, min_value, max_value, *, detail=None)`** | Closed `[min, max]` interval, including a dynamic max such as `len(options) - 1`. Telemetry: `:<parameter>` |
| `StreamlitSelectionCountExceedsMaxError` | Multiselect default/state vs `max_selections` |
| `StreamlitMixedNumericTypesError` | int/float mixing in number_input |
| `StreamlitJSNumberBoundsError` | JS numeric limits |

### Policy / identity

| Type | Role |
|---|---|
| `DuplicateWidgetID` → `StreamlitDuplicateElementId` / `Key` | Duplicate auto-ID vs user key. Form duplicate keys use `StreamlitDuplicateElementKey`. **No `Streamlit` prefix** on the base name |
| `StreamlitInvalidFormCallbackError` | `on_change` inside forms |
| `StreamlitValueAssignmentNotAllowedError` | Session-state write forbidden |
| `UnserializableSessionStateError` | Session state serialization. **No `Streamlit` prefix** |

### Pages / navigation / query params / URLs

| Type | Role |
|---|---|
| `StreamlitPageNotFoundError` | Missing page path: `st.Page` file, `switch_page`, `page_link` |
| **`StreamlitInvalidURLError(url, protocols=...)`** | `st.logo(link=)` (`http`/`https`) and page-config menu items (default `http`/`https`/`mailto`) |
| `StreamlitQueryParamDictValueError` | Query param value is a dict |

### Theme / auth / secrets / time strings / bidi

| Type | Role |
|---|---|
| `StreamlitInvalidThemeError` / `ThemeOptionError` / `ThemeSectionError` | Theme config (mostly non-`st.*`) |
| `StreamlitAuthError` / `StreamlitMissingAuthlibError` | Auth |
| `StreamlitSecretNotFoundError` | Secrets (now Localizable: template + kwargs; [#16698](https://github.com/streamlit/streamlit/pull/16698)). Distinct failure modes carry `error_id` ([#16702](https://github.com/streamlit/streamlit/pull/16702)) |
| `StreamlitBadTimeStringError` | TTL / duration string parse |
| `BidiComponentError` | Common base so `except BidiComponentError` catches all four specialized types |
| `BidiComponent*` (4 types) | CCv2 bidirectional components. **No `Streamlit` prefix**; keep specialized |

---

## Custom exceptions to centralize in `errors.py`

Scan of custom exception **classes** (rechecked 2026-08-28): user-facing `st.*`
errors belong in `lib/streamlit/errors.py` with a `Streamlit` prefix
(`lib/streamlit/AGENTS.md`). Internal runtime / server types stay local unless
they leak into the public API.

This centralization pass is **still open** — none of the PRs above moved these
classes. When renaming, prefer deletion (this series' later PRs) unless there is
measured `except OldName` / import adoption. `MarshallComponentException` is
re-exported from `streamlit.components.v1.components` and is used in the wild;
keep that name if it is moved.

### Fold chart helpers into tagged `StreamlitAPIException` (do not move)

These live in `lib/streamlit/elements/lib/built_in_chart_utils.py` and are
raised only from the built-in Altair/Vega helpers (`st.bar_chart`,
`st.line_chart`, …). They are **not** reusable catalog types: one module, one
message shape each, and `st.map` already handles a similar missing-column case
as `StreamlitAPIException(error_id="map-missing-lat-lon-column")`. Fold them
into tagged one-offs instead of moving the classes into `errors.py`:

| Type | Suggested `error_id` | Notes |
|---|---|---|
| `StreamlitColumnNotFoundError` | `chart-column-not-found` | Missing `x` / `y` / `sort` column. Dynamic column lists do not make a shared type |
| `StreamlitColorLengthError` | `chart-color-length-mismatch` | Color list length ≠ y-column list. Single-feature constraint |
| `StreamlitInvalidColorError` | `chart-invalid-color` | **Name collision** with `errors.StreamlitInvalidColorError` (hex / RGB via `color_util`). The chart message also allows a column name or a list of colors. Do not merge the classes |

Nothing in-tree imports these classes from outside `built_in_chart_utils.py`
except tests, so deletion after the fold does not need a deprecated alias.

### Move into `errors.py` and add `Streamlit` prefix

These are `StreamlitAPIException` / `StreamlitAPIWarning` /
`MarkdownFormattedException` subclasses that users can hit from `st.*`.

**Caching** (`runtime/caching/cache_errors.py`, `hashing.py`):

| Today | Suggested name |
|---|---|
| `UnhashableParamError` | `StreamlitUnhashableParamError` |
| `CacheReplayClosureError` | `StreamlitCacheReplayClosureError` |
| `UnserializableReturnValueError` | `StreamlitUnserializableReturnValueError` |
| `UnevaluatedDataFrameError` | `StreamlitUnevaluatedDataFrameError` |
| `UserHashError` | `StreamlitUserHashError` |
| `CachedStFunctionInBackgroundModeWarning` | `StreamlitCachedStFunctionInBackgroundModeWarning` |

**Widgets / components:**

| Today | Location | Suggested name |
|---|---|---|
| `CachedWidgetWarning` | `elements/lib/policies.py` | `StreamlitCachedWidgetWarning`. Passed to `st.exception(...)`, not raised |
| `MarshallComponentException` | Live: `components/v1/custom_component.py` (also re-exported). Unused duplicate: `components/types/base_custom_component.py` | `StreamlitMarshallComponentError` + alias; drop the unused copy |

**Shown to the user, currently not in `errors.py`:**

| Today | Location | Suggested name |
|---|---|---|
| `MessageSizeError` | `runtime/runtime_util.py` | `StreamlitMessageSizeError`. Constructed and marshalled onto the websocket error path (not `raise`d) |
| `WidgetStateSizeError` | same | `StreamlitWidgetStateSizeError` |
| `MediaFileStorageError` | `runtime/media_file_storage.py` | Dedicated public type (`StreamlitMediaNotFoundError`) **or** `StreamlitMediaFileStorageError` + alias. Still a top telemetry bucket for `st.image` |

`JSNumberBoundsException` in `js_number.py` should stay local. Call sites already
wrap it as `StreamlitJSNumberBoundsError`.

### Already in `errors.py`, missing `Streamlit` prefix

Worth renaming with aliases if we want a consistent public surface. Lower
leverage than the moves above.

| Type | Verdict |
|---|---|
| `DuplicateWidgetID` | Public base of `StreamlitDuplicateElementId` / `Key`. Never raised directly; tests (and likely apps) catch this name. Keep; optional `Streamlit` prefix + alias |
| `UnserializableSessionStateError` | User-facing session-state pickle failure |
| `BidiComponentInvalidIdError` / `…CallbackNameError` / `…DefaultKeyError` / `…UnserializableDataError` | Public CCv2 API. Keep specialized; they now share `BidiComponentError`. Prefix is optional (`StreamlitBidiComponent…`) |

**Deleted as unused** (this series): `CustomComponentError`, `DeprecationError`,
`NoStaticFiles`, `BadDurationStringError`, `StreamlitModuleNotFoundError`,
`StreamlitInvalidMaxError`, and all identity aliases of `StreamlitValueError` /
`StreamlitMissingRequiredParameterError` / `StreamlitAPIWarning` (page-layout,
size, alignment, gap, sidebar, menu-key, persist, bind, missing-page-label).

Leave as infrastructure (no prefix needed): `Error`, `MarkdownFormattedException`,
`LocalizableStreamlitException`, `StreamlitAPIWarning`, `FragmentStorageKeyError`,
`FragmentHandledException`, `NoSessionContext`.

### Do not move (internal)

Not malformed `st.*` use. These are internal control-flow or protocol
types: they are caught by the runtime / CLI and are not meant to surface as
an uncaught exception in the app. Leave them local (not `errors.py`).

- `UnhashableTypeError`, `CacheKeyNotFoundError`, `CacheError`, `CacheStorage*`
- `ScriptControlException` / `StopException` / `RerunException` (`ScriptControlException` is a base only)
- `RuntimeStoppedError`, `SessionClientDisconnectedError`, `SessionStorageError`
- `DataframeSourceError`, `RetriesExceededError`, `InstallError`

### Unused vs keep

Scan of custom exception **classes** excluding deleted names (2026-08-28).
A zero `raise` count is not enough — some types are constructed, used as bases,
or exist for out-of-tree protocol implementors.

**Deleted (were unused or unused-after-fold):** `CustomComponentError`,
`DeprecationError`, `BadDurationStringError`, `NoStaticFiles`,
`StreamlitModuleNotFoundError`, `StreamlitInvalidMaxError`, plus the identity
aliases listed above.

**Keep — look unused if you only count `raise`, but they are used:**

| Type | Why it still counts as used |
|---|---|
| `DuplicateWidgetID` | Base of `StreamlitDuplicateElementId` / `Key`; tests still `pytest.raises(DuplicateWidgetID)` |
| `ScriptControlException` | Base of `StopException` / `RerunException` |
| `Error` / `StreamlitAPIWarning` / `LocalizableStreamlitException` / `MarkdownFormattedException` | Bases |
| `BidiComponentError` | Base of the four specialized bidi types |
| `CachedWidgetWarning` / `CachedStFunctionInBackgroundModeWarning` | Passed to `st.exception(...)`, not raised |
| `MessageSizeError` | Constructed and marshalled onto the websocket error element, not raised |
| `MarshallComponentException` in `custom_component.py` | Raised (args / JSON marshalling). The **duplicate** class on `BaseCustomComponent` is never raised |

**Protocol types never raised in-tree** (keep for implementors; do not delete):

| Type | Role |
|---|---|
| `SessionStorageError` | Documented on the `SessionStorage` protocol; `MemorySessionStorage` never raises it |
| `InvalidCacheStorageContextError` | Caught in `cache_data_api`; only a test fake raises it. Local-disk `check_context` logs a warning instead |

### Suggested implementation order

1. Chart helpers → tagged `StreamlitAPIException` (do not add new `errors.py` types).
2. Cache user-facing types + `CachedWidgetWarning`.
3. `MarshallComponentException` (single definition in `errors.py` + alias / re-export; drop the unused `BaseCustomComponent` copy).
4. `MessageSizeError` / `WidgetStateSizeError`.
5. `MediaFileStorageError` public type (ties to the image-missing-file product call).
6. Optional prefix aliases in `errors.py` (`DuplicateWidgetID`, `UnserializableSessionStateError`, `BidiComponent*`).

---

## Already done

### Enum-like values → `StreamlitValueError` ([#16422](https://github.com/streamlit/streamlit/pull/16422), later adoption PRs)

- `label_visibility`, button `type` / `icon_position`, button-group `selection_mode` / `style`
- chart `on_select` / `theme` / `stack`, dialog `on_dismiss`
- cache `persist` / `scope`, nav `position`, rerun `scope`, logo `size`
- chat `accept_file` / `submit_mode` / sample rates, camera `resolution`
- metric `delta_color` / `delta_arrow`, feedback `options`, status `state`
- dataframe / plotly / pydeck invalid `selection_mode` membership
- space `size`, `gap`, vertical / horizontal alignment, sidebar state, menu-item keys
- `st.tabs` `default` / `on_change`; heading / table / form leftover enums
- slider `step=0` (including `timedelta(0)`); date/datetime homogeneous `format`
- `max_selections` / `max_upload_size` (positive-int constraint; `bool` rejected)

### Missing / empty required parameters ([#16508](https://github.com/streamlit/streamlit/pull/16508), [#16668](https://github.com/streamlit/streamlit/pull/16668))

`StreamlitMissingRequiredParameterError` is used for expander/popover `label`,
dialog `title`, chat-message `name`, toast `body`, `st.html` `body`, `st.pdf` `data`,
`st.Page` title / empty url path, `st.page_link` external label, `ButtonColumn`
callback `key`, empty `st.tabs`, empty `select_slider` / `menu_button` options,
empty `st.navigation` pages, and cache background-refresh missing `ttl`.
Constructor is `(parameter, *, detail=None)` — no command name.

### Telemetry-first types, coerces, page resolve ([#16637](https://github.com/streamlit/streamlit/pull/16637))

| Shipped type / change | Covers |
|---|---|
| `StreamlitWidgetAlreadyInstantiatedError` | Hottest former APIException: session_state set after widget |
| `StreamlitInvalidLayoutContextError` | Originally button/download/menu in form, submit outside, nested forms; later also `chat_input` in form, nested dialogs, `st.bottom`, fragment container writes, `st.rerun(scope="fragment")` outside a fragment |
| `StreamlitInvalidParameterTypeError` | Slider / date / time / datetime value types; `st.columns` `spec`; selectbox / radio index; progress; heading `anchor`; pagination `default`; graphviz / iframe / shortcut leftovers |
| `StreamlitDefaultNotInOptionsError` | Select / multiselect default not in `options` (`options_selector_utils`) |
| `StreamlitPageNotFoundError` adopted | `st.Page` missing file, `switch_page`, `page_link` path miss. **`page_link` KeyError bug fixed** (`url_pathname` is `NotRequired`) |
| `StreamlitDataframeConversionError` | `convert_anything_to_pandas_df` leftovers + Arrow serialize retry failure |
| `StreamlitDuplicateElementKey` for forms | Duplicate form key (was bare APIException) |
| Label / help coercion | `maybe_raise_label_warnings` returns `to_str(label)` (`None` → `""`); `to_help_str` for protobuf `help`; metric labels go through the same path. Collapsed button-group omitted labels stay empty so element IDs do not change |
| `st.columns` Integral spec | `numbers.Integral` (e.g. `np.int64`) accepted before `(1,) * spec` |

`format_uncaught_exception` now also emits:

- `TypeError:missing:<param>` for missing required positional / keyword-only args
- `ModuleNotFoundError:<module>` / `ImportError:<module>` for an **allowlist** of Streamlit-related prefixes (`pyarrow`, `pandas`, `streamlit`, …) — private app modules stay unsuffixed
- `AttributeError:<attribute>` for missing top-level `streamlit` attributes
- `LocalizableStreamlitException` with `parameter` in `exec_kwargs` → `<Type>:<parameter>` (covers `StreamlitValueError`, `StreamlitMissingRequiredParameterError`, `StreamlitInvalidParameterTypeError`, `StreamlitValueOutOfRangeError`)
- `StreamlitAPIException` with `error_id` (when there is no `parameter`) → `<Type>:<error_id>` ([#16702](https://github.com/streamlit/streamlit/pull/16702))

Not shipped from the original tracking sketch: `TypeError:positional`, `TypeError:proto`, `TypeError:byteslike`, `MediaFileStorageError:open`, generic `command`/`kind` suffixes, free-form `reason=` on `StreamlitAPIException` (kebab-case `error_id` shipped instead).

### Shared parameter types + layout fold ([#16668](https://github.com/streamlit/streamlit/pull/16668) / [#16656](https://github.com/streamlit/streamlit/pull/16656))

- `StreamlitIncompatibleParametersError` for `wrap=False`+`horizontal=False`,
  `filter_mode=None`+`accept_new_options`, `bind='query-params'`+`type='password'`,
  cache `refresh_mode='background'`+`persist`, `selection_default`+`on_select='ignore'`,
  `required=True`+`selection_mode='multi'`, widget `on_change`+`callbacks`,
  external `st.Page`+`default=True`, video `subtitles`+YouTube URL.
- Size / gap / alignment / sidebar / menu-key specialized classes folded into
  `StreamlitValueError` and then deleted (no aliases on `develop`).
- Remaining type/value migrations: navigation page input, heading `anchor`,
  progress value type, connection factory type, media leftovers.

### Range split ([#16690](https://github.com/streamlit/streamlit/pull/16690) / [#16701](https://github.com/streamlit/streamlit/pull/16701))

- Inverted `min_value` / `max_value` → `StreamlitInvalidMinMaxError`. Slider
  rejects equal bounds (message: must not be equal); date/datetime allow `min == max`.
- Closed-interval values → `StreamlitValueOutOfRangeError`: `st.progress`,
  `st.feedback` default, `st.pagination` default, radio/selectbox `index`,
  `time_input` / `datetime_input` `step`.
- Date/datetime `value` outside min/max → `StreamlitValueBelowMinError` /
  `StreamlitValueAboveMaxError`.
- `st.logo(link=)` → `StreamlitInvalidURLError`.
- `BidiComponentError` common base.

### Secrets localizable ([#16698](https://github.com/streamlit/streamlit/pull/16698))

`StreamlitSecretNotFoundError` is a `LocalizableStreamlitException`. Call sites
pass a format template and kwargs so a secrets path or TOML diagnostic containing
`{` / `}` no longer raises `KeyError`.

### One-off `error_id` telemetry ([#16702](https://github.com/streamlit/streamlit/pull/16702))

Remaining genuine one-off `StreamlitAPIException` sites pass a stable kebab-case
`error_id` (94 unique slugs). `format_uncaught_exception` emits
`StreamlitAPIException:<error_id>`. User-facing messages are unchanged.

Authoring rules (also in `lib/streamlit/AGENTS.md`):

- Unique per distinct error; reuse the same id when the same error is raised
  from multiple sites (`page-nested-url-path`, `styler-default-uuid-must-be-string`).
- Literal kebab-case only — no widget keys, file paths, or free-text values.
- Do not tag `_UNTAGGED_STREAMLIT_API_EXCEPTION_SITES` in
  `lib/tests/streamlit/errors_test.py`; those await a specialized-type migration.
- On Localizable types, `parameter` still wins over `error_id`. `error_id` is
  popped before `str.format` so it is not interpolated.

---

## Production telemetry (hottest uncaught exception × command)

Page-profile telemetry records `uncaught_exception` via
`format_uncaught_exception` in `lib/streamlit/runtime/metrics_util.py` and
attributes it to the last `gather_metrics` command on that run.

The table below was ranked from **pre-migration** production data (addendum
2026-08-25). After the shipped PRs, most of those buckets move to dedicated
types. Keep using the new labels to confirm the drop; remaining
`StreamlitAPIException` rows are mostly one-off policy / operation failures.

**How to read the labels:**

- The exception string is `type(exc).__name__`, optionally `:<param>` or
  `:<error_id>`. Subclasses are **not** rolled up.
- A bare `StreamlitAPIException` row (no suffix) is an **untagged**
  `raise StreamlitAPIException(...)` — those should be specialized-type
  follow-ups, not new slugs. Tagged one-offs appear as
  `StreamlitAPIException:<error_id>`.
- `TypeError` / `ValueError` / `KeyError` / `ImportError` on high-frequency
  commands (`markdown`, `dataframe`, `button`, …) are **noisy**: they include
  failures **inside** the command **and** user-code errors after it (last
  command still in the tracked list). Dedicated Streamlit types and
  `MediaFileStorageError` are much more likely to originate in the command.

### Likely causes for the top combinations (updated for shipped types)

| Former telemetry | Command | Now (typical) | Remaining / notes |
|---|---|---|---|
| `StreamlitAPIException` | `session_state.set_item` / `set_attr` | **`StreamlitWidgetAlreadyInstantiatedError`** | Empty / reserved keys still other errors |
| `MediaFileStorageError` | `image` | unchanged | Local path Streamlit cannot open. Still a coerce/warn candidate |
| `TypeError` | `image` | unchanged | Unsupported type falling through to `BytesIO` / PIL; unexpected kwargs |
| `StreamlitAPIException` | `Page` | **split:** missing file → `StreamlitPageNotFoundError`; missing title / empty url path → `StreamlitMissingRequiredParameterError`; external+`default` → `StreamlitIncompatibleParametersError` | Nested / null-byte / UNC path policy and `Page.run()` “cannot be called directly” now tagged (`page-nested-url-path`, `page-path-contains-null-bytes`, `page-network-path-not-supported`, `page-cannot-be-called-directly`) |
| `StreamlitAPIException` | `switch_page` | **`StreamlitPageNotFoundError`** | External URL tagged `switch-page-external-url-not-supported` |
| `ImportError` | `dataframe` | **`ImportError:pyarrow`** (allowlisted) or `StreamlitDataframeConversionError` for convert leftovers | Last-command user `import` still unsuffixed if not allowlisted |
| `StreamlitAPIException` | `slider` | **split:** mixed/wrong types → `StreamlitInvalidParameterTypeError:value`; out-of-range after serialize → `ValueBelowMin` / `AboveMax`; min ≥ max (including equal) → **`StreamlitInvalidMinMaxError`**; `step=0` → **`StreamlitValueError`** | Remaining **untagged**: datetime too far from 1970 (JS clamp) |
| `ValueError` | `dataframe` | convert leftovers → **`StreamlitDataframeConversionError`**; otherwise last-command / Styler | Unsupported format / multi-column→series in `dataframe_util.py` now use `StreamlitDataframeConversionError` ([#16707](https://github.com/streamlit/streamlit/pull/16707)) |
| `TypeError` | `markdown` | missing `body` → **`TypeError:missing:body`**; `help=` protobuf TypeError should drop after `to_help_str` | Unexpected kwargs still `TypeError:<param>` |
| `TypeError` | `columns` | numpy integer spec **coerced**; other bad spec → **`StreamlitInvalidParameterTypeError:spec`**; 0 / negative → `StreamlitInvalidColumnSpecError` | Extra positional after `gap` still TypeError |
| `TypeError` | `selectbox` | missing `options` → **`TypeError:missing:options`**; non-string label coerced | Invalid index type → `StreamlitInvalidParameterTypeError`; index out of range → **`StreamlitValueOutOfRangeError:index`** |
| `StreamlitAPIException` | `multiselect` | **`StreamlitDefaultNotInOptionsError`**. Count vs `max_selections` is `StreamlitSelectionCountExceedsMaxError`; bad `max_selections` is `StreamlitValueError` | Incomparable option types tagged `incomparable-select-options` |
| `TypeError` | `button` | missing / non-string `label` **coerced** (`None` → `""`); unexpected kwargs still `TypeError:<param>` | |
| `TypeError` | `dataframe` | convert/Arrow leftovers → **`StreamlitDataframeConversionError`** | Unexpected kwargs on older versions still TypeError |
| `StreamlitAPIException` | `data_editor` | **`StreamlitAPIException:data-editor-*`** | Duplicate columns / `_index` name / incompatible `column_config` / unsupported index. Still no dedicated type |
| `StreamlitAPIException` | `dataframe` | convert wrap → **`StreamlitDataframeConversionError`**; invalid `on_select` membership already `StreamlitValueError`; `selection_default`+`on_select='ignore'` → **`StreamlitIncompatibleParametersError`** | Row/column/cell mode exclusivity still **untagged** (cluster F) |
| `TypeError` | `metric` | non-string `label` **coerced** (custom TypeError removed) | `value`/`delta` wrap `from_number()` as `StreamlitInvalidParameterTypeError` ([#16707](https://github.com/streamlit/streamlit/pull/16707)); unexpected kwargs |
| `StreamlitAPIException` | `button` | in-form → **`StreamlitInvalidLayoutContextError`**. Invalid `type` already `StreamlitValueError` | Invalid `shortcut` / icon now tagged (`shortcut-*`, `invalid-emoji`, `invalid-material-icon`) |
| `StreamlitAPIException` | `date_input` | wrong types → **`StreamlitInvalidParameterTypeError`**; min > max → **`StreamlitInvalidMinMaxError`**; default outside range → **`ValueBelowMin` / `AboveMax`**; invalid `format` → **`StreamlitValueError`** | `min == max` remains valid |
| `StreamlitAPIException` | `logo` | invalid `size` already `StreamlitValueError`; bad `link` → **`StreamlitInvalidURLError`** | Image-load failure still fatal, now tagged `logo-invalid-image` / `logo-invalid-icon-image` |
| `TypeError` | `text_input` | missing / non-string `label` **coerced** | Unexpected kwargs |
| `StreamlitAPIException` | `navigation` | empty pages → **`StreamlitMissingRequiredParameterError`**; bad page type → **`StreamlitInvalidParameterTypeError`** | Duplicate URL pathnames / multiple `default=True` / only-external-pages now tagged (`navigation-*`). Plus last-command bleed from `pg.run()` |
| `KeyError` | `dataframe` | unchanged | Styler internals or last-command `df[col]` |
| `KeyError` | `page_link` | **fixed** → **`StreamlitPageNotFoundError`** when the default registry omits `url_pathname` | |
| `StreamlitAPIException` | `form` | nested → **`StreamlitInvalidLayoutContextError`**; dup key → **`StreamlitDuplicateElementKey`** | |
| `StreamlitAPIException` | `form_submit_button` | outside form → **`StreamlitInvalidLayoutContextError`** | Invalid `shortcut` / icon now tagged |
| `StreamlitAPIException` | `download_button` | in form → **`StreamlitInvalidLayoutContextError`** | `data` not str/bytes/file/callable tagged `download-button-invalid-binary-data-format` |
| `StreamlitAPIException` | `progress` / `feedback` / `pagination` / `radio` | **`StreamlitValueOutOfRangeError:<parameter>`** (or `StreamlitInvalidParameterTypeError` for pagination `default`) | Pagination `num_pages` / `max_visible_pages` tagged `pagination-invalid-*` ([#16707](https://github.com/streamlit/streamlit/pull/16707)); type vs value split [cut for size](#cut-from-16707-size) |

### Highest-volume remaining work (post-ship)

One-off policy / serialization failures are now tagged (`error_id`). Remaining
impact is **migrating the untagged allowlist** to existing specialized types
and the still-open product calls (image missing-file, logo wrap).

| Cluster | Why it still matters |
|---|---|
| Conversion / media | `st.image` `MediaFileStorageError` (still unsuffixed); `st.logo` still wraps every image failure (now `logo-invalid-image`); data_editor unsupported format is tagged but has no dedicated type; image clamp / subtitle / media binary payload still raise native `RuntimeError` / `ValueError` |
| Untagged specialized-type follow-ups | 31 constructions in 19 files (`_UNTAGGED_STREAMLIT_API_EXCEPTION_SITES`) — pagination integers, cluster F exclusive values, type mismatches, empty-required leftovers, theme font URL, fragment initial-load APIs |
| H. Bounds leftover | Slider datetime too far from 1970 (JS clamp) — still **untagged**. Widget min/max/value and inverted ranges are typed |
| C / F. Exclusive values of one param | Dataframe row/column/cell modes, pydeck single vs multi-object still **untagged**. Two-option *parameter* conflicts shipped |
| G. Integer constraints leftover | Pagination `num_pages` / `max_visible_pages` still **untagged** (cut from [#16690](https://github.com/streamlit/streamlit/pull/16690) for size). `max_upload_size` / `max_selections` are `StreamlitValueError` |
| Page / navigation leftover | Nested `url_path`, null-byte / UNC paths, `Page.run()`, duplicate URL paths, multiple `default=True` — tagged one-off policy; do not migrate |
| Centralize custom classes | Chart / cache / marshall / message-size types still live outside `errors.py` |
| Native / external leaks | User-facing `st.*` / config / `st.App` still raise `ValueError`, `TypeError`, `RuntimeError`, `ImportError`, `ModuleNotFoundError`, or `FileNotFoundError` instead of a Streamlit type. See [Native and external exception types](#native-and-external-exception-types) |

---

## Finer-grained tracking (like `TypeError:<param>`)

Splitting exception **types** remains the highest-leverage tracking change.
Shipped types already turn the hottest opaque buckets into countable names.

### 1. Specific exception types

| Type | Telemetry label | Status |
|---|---|---|
| `StreamlitWidgetAlreadyInstantiatedError` | type name (uses `key`, not `parameter`, so no user-key leak) | **Shipped** |
| `StreamlitInvalidLayoutContextError` | type name only (not Localizable) | **Shipped** including `chat_input` in form, nested dialogs, `st.bottom`, fragment writes, `st.rerun(scope="fragment")` |
| `StreamlitDefaultNotInOptionsError` | type name (`value` is not `parameter`) | **Shipped** (fail-fast). `st.tabs` `default` uses `StreamlitValueError` |
| `StreamlitInvalidParameterTypeError` | `StreamlitInvalidParameterTypeError:<parameter>` | **Shipped** for slider/date/time/columns/selectbox/radio/progress/heading/pagination `default` / navigation page input / tabs non-strings. **Untagged follow-up:** CCv2 `css`/`js`, chart `x`, `write_stream` generator type, color-picker value, connection class, PDF `data` type, `App.run(config=)` |
| `StreamlitPageNotFoundError` | type name (`page` is not `parameter`) | **Shipped** for Page file / switch_page / page_link |
| `StreamlitMissingRequiredParameterError` | `StreamlitMissingRequiredParameterError:<parameter>` | **Shipped** including empty sequences (`st.tabs`, `select_slider`, `menu_button`, `st.navigation`) |
| `StreamlitIncompatibleParametersError` | type name only | **Shipped** for the clear two-option conflicts (see cluster C). Cluster F (mutually exclusive values of one param) still **untagged** |
| `StreamlitDataframeConversionError` | type name (no `:<kind>`) | **Shipped** |
| `StreamlitInvalidMinMaxError` | type name | **Shipped** ([#16701](https://github.com/streamlit/streamlit/pull/16701)). Slider also rejects equal min/max; date/datetime keep `min == max` |
| `StreamlitValueOutOfRangeError` | `StreamlitValueOutOfRangeError:<parameter>` | **Shipped** ([#16701](https://github.com/streamlit/streamlit/pull/16701)) for progress / feedback / pagination default / radio+selectbox index / time+datetime step |
| `StreamlitInvalidURLError` | type name | **Shipped** for `st.logo(link=)` and page-config menu items |
| `StreamlitMediaNotFoundError` | — | **Not shipped** |
| `StreamlitAPIException` + `error_id` | `StreamlitAPIException:<error_id>` | **Shipped** ([#16702](https://github.com/streamlit/streamlit/pull/16702)) for remaining one-offs. Untagged allowlist sites must migrate to a specialized type, not gain a slug |
| `StreamlitUnsupportedDataFormatError` | — | **Not shipped** (data_editor now tagged `data-editor-*`, no dedicated type) |

`format_uncaught_exception` suffixes Localizable exceptions that put `parameter`
in `exec_kwargs`, then falls back to `error_id` when set. New types that should
appear as `<Type>:<suffix>` must use the `parameter` kwarg name (or extend the
helper). Do **not** put widget keys, file paths, or free-text messages into
`parameter` or `error_id`.

### 2. Enrich remaining builtins (fast, no API change)

| Today | Proposed / shipped | Notes |
|---|---|---|
| `TypeError:use_container_width` | **shipped** | unexpected keyword |
| `TypeError:missing:<param>` | **shipped** | missing required positional / keyword-only |
| `TypeError` | `TypeError:positional` | still unsuffixed (`takes N positional arguments but M were given`) |
| `TypeError` | `TypeError:proto` | protobuf “bad argument type” — label/`help` path should be much quieter after `to_str` / `to_help_str` |
| `TypeError` | `TypeError:byteslike` | `st.image` figures; still unsuffixed |
| `ImportError:<module>` | **shipped, allowlisted** | private app modules stay plain `ImportError` |
| `AttributeError:<attribute>` | **shipped** | missing top-level `streamlit` attrs only |
| `MediaFileStorageError:open` | **not shipped** | still the type name only |
| `StreamlitAPIException:<error_id>` | **shipped** [#16702](https://github.com/streamlit/streamlit/pull/16702) | kebab-case slug on remaining one-offs; `parameter` still wins on Localizable types. Not a free-form `reason=` |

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
**expands** min/max to include `value`; markdown `body` and widget `label` /
`help` / text_input `value` are stringified; `st.columns` accepts `Integral`.

Use `st.exception(StreamlitAPIWarning(…))` when a stack in the app is useful
(cached-widget warning), otherwise `st.warning` + logger. Prefer `show_once`
for high-frequency paths.

### Coerce / warn

| Situation | Status |
|---|---|
| Non-string `label` / `help` / `placeholder` | **Shipped:** `to_str` / `to_help_str`; metric uses `maybe_raise_label_warnings`. `None` labels become `""` (empty-label warning). Collapsed button-group omitted labels stay empty |
| `st.columns(np.int64(3))` / pandas integer `spec` | **Shipped:** treat `numbers.Integral` as `int` |
| `st.columns(["1", "2"])` numeric strings | Still optional / maybe wrap as `InvalidParameterType` |
| Slider mixed int/float | **Not coerced** — now `StreamlitInvalidParameterTypeError`. Coerce-to-float remains a product call |
| Multiselect / select `default` not in `options` | **Not coerced** — now `StreamlitDefaultNotInOptionsError` (fail-fast). Query-param binding still drops invalid values |
| `st.image` missing / unreadable file | Still `MediaFileStorageError` (placeholder + warning still proposed) |
| `st.logo` invalid image | Still wraps every inner exception as fatal APIException (now tagged `logo-invalid-image` / `logo-invalid-icon-image`) |
| `date_input` default outside min/max | **Raises** `StreamlitValueBelowMinError` / `StreamlitValueAboveMaxError` |
| Slider datetime too far from 1970 | Still raises (**untagged** APIException; JS-safe clamp) |

### Maybe (product call)

| Situation | If we warn instead | Risk |
|---|---|---|
| `st.download_button` inside a form | Allow it (downloads are not form submit) + warning, or treat as a documented limitation and keep the raise | Changing form semantics. Today: `StreamlitInvalidLayoutContextError` |
| `st.button` inside a form | Auto-promote to `form_submit_button` | Too magical; can submit accidentally. Today: `StreamlitInvalidLayoutContextError` |
| `Page` / `switch_page` file not found | — | Navigation is broken; keep raising (`StreamlitPageNotFoundError`) |
| data_editor unsupported type / index | — | Return value would be wrong; keep raising |
| dataframe convert failure | — | User asked to see data; a blank table hides the bug. Keep raising (`StreamlitDataframeConversionError`) |

### Do not warn — keep raising

- Session-state write after the widget is instantiated (would desync UI vs state).
- Nested forms; `form_submit_button` outside a form.
- Empty `st.navigation`; duplicate URL pathnames; multiple defaults.
- Incomparable select/multiselect options (numpy arrays as elements).
- `step=0` on slider.
- `download_button` `data` type we cannot serialize.

---

## Unification candidates among existing specialized classes

### 1. Alignment / gap / sidebar → `StreamlitValueError`

| Status | **Done** ([#16668](https://github.com/streamlit/streamlit/pull/16668) / [#16656](https://github.com/streamlit/streamlit/pull/16656)). Specialized classes and aliases deleted. `StreamlitInvalidColumnSpecError` stays — structural, not enum |

### 2. Width / Height / Size → shared dimension base

| Classes | `StreamlitInvalidWidthError`, `HeightError`; size is now `StreamlitValueError` |
|---|---|
| Status | **Partial.** Size message drift vs `validate_space_size` is **fixed**. Introducing `StreamlitInvalidDimensionError` as a **base** under Width/Height is still open (P1) if we want a shared `except` |

### 3. ThemeError / ThemeOptionError / ThemeSectionError

| Status | **Open (P3)** — mostly `config_util.py` / `theme_util.py`, not `st.*` |

### 4. ValueBelowMin / ValueAboveMax

| Status | Pair kept. **Adopted (P1 done):** `time_widgets` min/max/value and slider inverted/equal bounds use `ValueBelowMin` / `ValueAboveMax` / `InvalidMinMaxError` |

### 5. DuplicateElementId / Key / DuplicateWidgetID

Already unified under `DuplicateWidgetID`. Form duplicate keys now go through
`StreamlitDuplicateElementKey`. Do **not** flatten further.

### 6. PageNotFound vs missing title / empty path

Different failure modes. **Do not merge.** Page-not-found call sites converged
in [#16637](https://github.com/streamlit/streamlit/pull/16637). Missing title /
empty url path use `StreamlitMissingRequiredParameterError` directly (the
`StreamlitMissingPageLabelError` alias was deleted).

### 7. BidiComponent* errors

Keep specialized. They now share `BidiComponentError` ([#16690](https://github.com/streamlit/streamlit/pull/16690)).
Optional `Streamlit` prefix (`StreamlitBidiComponent…`) as part of the
centralize-in-`errors.py` naming pass — they already live in `errors.py`.

### 8. `StreamlitInvalidMaxError` vs bare positive-int patterns

| Status | **Mostly done.** `StreamlitInvalidMaxError` **removed** ([#16690](https://github.com/streamlit/streamlit/pull/16690)); `max_selections` / `max_upload_size` use `StreamlitValueError`. `bool` is rejected. `max_selections` accepts `numbers.Integral` (excluding `bool`); `max_upload_size` still requires a built-in `int`. **Still untagged:** pagination `num_pages` / `max_visible_pages`; `iframe` / custom component `tab_index` (allows -1) is already `StreamlitValueError` |

---

## Recurring bare `StreamlitAPIException` clusters

Most reusable clusters are typed. Remaining **untagged** sites (no `error_id`)
are the specialized-type follow-up list. Tagged one-offs are countable as
`StreamlitAPIException:<error_id>` and should stay that way.

### A. Missing required parameter / empty label — **shipped**

Includes empty sequences (`st.tabs([])`, `select_slider` / `menu_button` options,
`st.navigation` pages). Nearby remaining empties (`st.pyplot(fig)`, empty Vega
spec, SQL connection params) are still **untagged** — adopt this type when the
parameter is truly required in the active mode. Custom-component `path`/`url`
was tagged (`custom-component-path-or-url-required`) rather than migrated.

### B. Nesting / placement forbidden — **shipped**

**Shipped:** nested forms, button/download/menu in form, submit outside form,
`chat_input` in form, nested dialogs, `st.bottom` in sidebar/dialog/event
containers, fragment container write restrictions, `st.rerun(scope="fragment")`
outside a fragment.

Keep `StreamlitInvalidFormCallbackError` separate. Parallel-fragment APIs
unsafe on the initial page load (`runtime/fragment.py`) are still **untagged**
— adopt `StreamlitInvalidLayoutContextError` (same class of restriction as
container writes). Session-scoped cache reads off the app thread were tagged
(`session-scoped-cache-outside-app-thread`) rather than migrated.

### C. Incompatible option combinations — **shipped**

**Type:** `StreamlitIncompatibleParametersError(first_use, second_use, *other_uses, *, explanation=None)`.
Pass `parameter=value` when the conflict depends on a value (`wrap=False`);
otherwise the bare name (`on_change`). Telemetry is the type name only.

**Adopted:** `wrap=False` + `horizontal=False`; `filter_mode=None` +
`accept_new_options=True`; `bind='query-params'` + `type='password'`; cache
`refresh_mode='background'` + `persist`; `selection_default` + `on_select='ignore'`;
`required=True` + `selection_mode='multi'`; widget `on_change` + `callbacks`;
external `st.Page` + `default=True`; video `subtitles` + YouTube URL.

**Still untagged:** mutually exclusive *values of one param* (cluster F);
`st.pills` multiple defaults + `selection_mode='single'`; `lazy=True` with
Styler / MultiIndex / `on_select`; Vega `on_select` without spec selections;
`wrap=False` + `unsafe_allow_html=True`. Continue adopting this type for
true two-option conflicts.

### D. Type mismatches — wrong Python type, not enum (~8–12 remaining)

**Shipped:** time/date/slider value types, selectbox/radio index, `st.columns`
spec, progress, heading `anchor`, navigation page input, tabs non-strings,
pagination `default`.

**Still untagged:** CCv2 `css` / `js`, built-in chart `x`, `write_stream`
generator type, color-picker value type, connection class, PDF `data` type,
`App.run(config=)` not a mapping. `st.download_button` `data` was tagged
(`download-button-invalid-binary-data-format`) rather than migrated.

**Also still a native `TypeError` (not on the allowlist):** `st.json(expanded=…)`,
`st.metric` via `from_number()`, `st.App(secrets=)` not a mapping. See
[Native and external exception types](#native-and-external-exception-types).

Continue adopting `StreamlitInvalidParameterTypeError` behind shared validators.

### E. Empty options / non-empty collections — **folded into A**

Empty sequences use **`StreamlitMissingRequiredParameterError`**. Adopted for
`st.tabs`, `select_slider`, `menu_button`, `st.navigation`. Remaining
**untagged:** `st.pyplot(fig)`, empty Vega spec, SQL connection params.

### F. Mutual exclusivity (~6+)

**Examples:** dataframe row/column/cell mode conflicts; pydeck single vs multi-object.
(Invalid unknown modes already use `StreamlitValueError`.)

**Proposed:** reuse `StreamlitIncompatibleParametersError` (two use strings) **or**
add `StreamlitMutuallyExclusiveValuesError(parameter, values)` if telemetry needs
the parameter name.

### G. Integer / index constraints — **mostly shipped**

`max_selections` / `max_upload_size` → `StreamlitValueError`. Radio/selectbox
index and pagination `default` → `StreamlitValueOutOfRangeError`. Pagination
`num_pages` / `max_visible_pages` stay tagged one-offs
(`pagination-invalid-num-pages`, `pagination-invalid-max-visible-pages`); the
type vs value split is [cut from #16707](#cut-from-16707-size).

### H. Bounds — **mostly shipped**

`time_widgets` min/max/value and slider inverted/equal bounds use
`ValueBelowMin` / `ValueAboveMax` / `InvalidMinMaxError`. Closed intervals use
`StreamlitValueOutOfRangeError`.

**Still untagged:** slider datetime too far from 1970 (JS-safe clamp).

### I. URL validation — **shipped**

`st.logo(link=)` and page-config menu items use `StreamlitInvalidURLError`.

### J. Default not in options — **shipped**

Select / multiselect defaults go through `StreamlitDefaultNotInOptionsError`.
`st.tabs` `default` uses `StreamlitValueError`.

---

## What should NOT be unified

| Keep specialized | Why |
|---|---|
| BidiComponent* | Domain-specific; low volume; already share `BidiComponentError` |
| Duplicate Id vs Key | Different user fixes; already share `DuplicateWidgetID` |
| PageNotFound vs MissingRequiredParameter | Resolve failure ≠ missing arg |
| FormCallback / ValueAssignmentNotAllowed / WidgetAlreadyInstantiated | Unique policy semantics |
| SelectionCountExceedsMax | Runtime/state narrative, not simple param validation |
| MixedNumericTypes / JSNumberBounds / NumberFormat | number_input-specific |
| InvalidColor / BadTimeString / SecretNotFound / Auth | Format / domain specific |
| InvalidColumnSpec | Structural, not enum |
| Width / Height **public names** | High test / `isinstance` surface — share a base, don’t erase |
| One-off media / map / pdf / write / parser errors | Low replication; now tagged (`map-*`, `pdf-*`, `write-stream-*-parse-failed`, …) |
| Fragment parallel-write **thread-safety** messages | Rare runtime concurrency policy (not layout context). Initial-load API restriction in `fragment.py` is still untagged (layout-context candidate) |
| `st.Page` nested / null-byte / UNC path policy | Three distinct path-policy reasons; tagged `page-nested-url-path` / `page-path-contains-null-bytes` / `page-network-path-not-supported` |
| Navigation uniqueness / multiple-default policy | App-wide invariants, not a single parameter contract; tagged `navigation-*` |
| `JSNumberBoundsException` | Internal; already wrapped as `StreamlitJSNumberBoundsError` |
| Cache storage / hashing internals (`UnhashableTypeError`, `CacheKeyNotFoundError`, `CacheError`, `CacheStorage*`) | Not user-facing API errors |
| `SessionStorageError` / `InvalidCacheStorageContextError` | Protocol hooks for out-of-tree backends; not raised by in-tree implementations |
| Script control / runtime plumbing (`StopException`, `RerunException`, `RuntimeStoppedError`, session client errors) | Control flow, not malformed `st.*` |
| Mapping-protocol `KeyError` / `AttributeError` / `TypeError` on `st.session_state`, `st.query_params`, `st.secrets`, `st.user`, `ChatInputValue` | Python dict / attribute contract; users `except KeyError` |
| `NotImplementedError` on abstract / protocol methods | Implementor contract, not `st.*` validation |
| Internal `RuntimeError` “this should never happen” | Programmer invariant, not malformed user input |
| HTTP range-parse `ValueError` in `starlette_app_utils.py` | HTTP protocol, not `st.*` |
| `AppTest` / `testing/v1` native raises | Developer-facing test helper, not the public `st.*` surface |

---

## Priority roadmap

Ranked by remaining impact vs risk. Struck-through / **Done** items shipped in
the PRs above.

| Priority | Action | Status |
|---|---|---|
| **P0** | `StreamlitWidgetAlreadyInstantiatedError` | **Done** [#16637](https://github.com/streamlit/streamlit/pull/16637) |
| **P0** | Layout/form context type for button/download in form, submit outside, nested/dup forms | **Done** (`StreamlitInvalidLayoutContextError` + form dup → `DuplicateElementKey`) |
| **P0** | Extend `format_uncaught_exception`: missing-arg TypeError, allowlisted ImportError, Localizable `parameter` | **Done** (plus `AttributeError:<attr>` and `error_id` in [#16702](https://github.com/streamlit/streamlit/pull/16702)). Positional / proto / byteslike / MediaFileStorageError still open |
| **P0** | Continue `StreamlitValueError` for remaining pure enum stragglers | **Done** [#16422](https://github.com/streamlit/streamlit/pull/16422) + later adoption |
| **P0** | Tag remaining one-off `StreamlitAPIException` sites with kebab-case `error_id` | **Done** [#16702](https://github.com/streamlit/streamlit/pull/16702). Untagged allowlist is the specialized-type follow-up |
| **P0** | Expand integer-constraint / `InvalidMaxError`; migrate `max_upload_size`, pagination counts | **Partial** — `max_*` → `StreamlitValueError` ([#16690](https://github.com/streamlit/streamlit/pull/16690)); pagination `default` typed ([#16701](https://github.com/streamlit/streamlit/pull/16701)); `num_pages` / `max_visible_pages` tagged in [#16707](https://github.com/streamlit/streamlit/pull/16707) (`pagination-invalid-num-pages`, `pagination-invalid-max-visible-pages`); type vs value split still cut for size |
| **P1** | Coerce `numbers.Integral` in `st.columns`; `str()` labels/help | **Done** |
| **P1** | `page_link` KeyError → `StreamlitPageNotFoundError`; adopt that type in `Page` / `switch_page` | **Done** |
| **P1** | Default not in options | **Done** as fail-fast type (not drop + warning) |
| **P1** | `st.image` missing file: friendly type **or** placeholder + warning | **Open** |
| **P1** | Layout dimension **base class**; keep Width/Height subclasses; Size → ValueError | **Partial** — Size folded + message drift fixed; Width/Height base still open |
| **P1** | Migrate time_widgets / slider bounds onto `ValueBelowMin` / `AboveMax` (+ `InvalidMinMaxError`) | **Done** [#16690](https://github.com/streamlit/streamlit/pull/16690) / [#16701](https://github.com/streamlit/streamlit/pull/16701) |
| **P1** | Dataframe conversion wrap | **Done** (`StreamlitDataframeConversionError`) |
| **P2** | Missing-required / empty-label shared type | **Done** [#16508](https://github.com/streamlit/streamlit/pull/16508) / [#16668](https://github.com/streamlit/streamlit/pull/16668) |
| **P2** | Slider mixed int/float → coerce to float + warning; datetime clamp to JS-safe range + warning | **Open** (mixed types now typed-raise, not coerced; JS clamp still **untagged** raise) |
| **P2** | Fold vertical / horizontal alignment into ValueError | **Done** (also sidebar state, menu-item keys, size, gap) |
| **P2** | Mutually exclusive values + incompatible param pairs | **Partial** — incompatible pairs use `StreamlitIncompatibleParametersError`; cluster F still **untagged** |
| **P2** | `st.logo`: don’t wrap every image failure as fatal; skip + warning; reuse `InvalidURLError` for `link` | **Partial** — `link` done; image-load wrap still open (now tagged `logo-invalid-image`) |
| **P2** | Remaining `StreamlitInvalidLayoutContextError` sites (`chat_input`, dialogs, `st.bottom`) | **Done** [#16668](https://github.com/streamlit/streamlit/pull/16668) |
| **P2** | Migrate `_UNTAGGED_STREAMLIT_API_EXCEPTION_SITES` to existing specialized types | **Open** — see [Follow-ups](#follow-ups-still-open-after-the-adoption-series-2026-08-29) |
| **P2** | Centralize user-facing custom exceptions into `errors.py` + `Streamlit` prefix (chart types first, then cache / marshall / message-size) | **Open** — see [Custom exceptions to centralize](#custom-exceptions-to-centralize-in-errorspy) |
| **P2** | Replace user-facing native / external raises (`ValueError`, `TypeError`, `ImportError`, leftover `RuntimeError`) with existing Streamlit types | **Open** — see [Native and external exception types](#native-and-external-exception-types) |
| **P3** | Empty-collection adoption beyond `st.tabs`; date_input clamp-out-of-range like slider | **Partial** — empty sequences adopted; date_input out-of-range now typed-raises (not clamped) |
| **P3** | ThemeError ∪ ThemeOptionError | **Partial** — Option/section now subclass `StreamlitInvalidThemeError` ([#16656](https://github.com/streamlit/streamlit/pull/16656)); flattening not done |
| **P3** | Prefix aliases for `DuplicateWidgetID` / `UnserializableSessionStateError` / Bidi* | **Unused names deleted** rather than aliased. Optional prefix pass still open |
| **Defer** | Merging BelowMin∪AboveMax; flattening Bidi; erasing Width/Height names; auto-promoting `st.button` in forms | Unchanged |

---

## Backwards-compatibility playbook

Later PRs in this series **deleted** unused public names instead of keeping
identity aliases (GitHub code search found zero adopters):

```python
# Removed in #16656 / #16690 / #16701 — do not resurrect:
# StreamlitInvalidPageLayoutError = StreamlitValueError
# StreamlitInvalidSizeError = StreamlitValueError
# StreamlitMissingPageLabelError = StreamlitMissingRequiredParameterError
# StreamlitInvalidMaxError  # deleted; use StreamlitValueError
# StreamlitInvalidRangeError  # renamed to StreamlitInvalidMinMaxError before release
```

Guidelines for future folds:

1. Prefer **subclass or alias** over deleting a public exception name **only when
   there is measured adoption**. Otherwise delete, matching this series.
2. Preserve `pytest.raises(OldName)` and external `isinstance` when practical.
   Identity aliases make `except OldName` match *every* instance of the shared
   type — document that, and do not construct the alias.
3. Prefer message-stable migrations; use optional kwargs (`detail=`) when richer
   prose is needed. `LocalizableStreamlitException` still runs `str.format`, so
   literal braces in interpolated text must be escaped or passed as kwargs
   (the secrets-path bug fixed in [#16698](https://github.com/streamlit/streamlit/pull/16698)).
4. Convert at **central validators** first (`layout_utils`, `policies`,
   `options_selector_utils`, `maybe_raise_label_warnings`) for maximum leverage.
5. Document new shared types in `lib/streamlit/AGENTS.md` Exception handling when
   they become the recommended default.
6. New one-off `StreamlitAPIException` raises must pass a kebab-case `error_id`.
   Sites on `_UNTAGGED_STREAMLIT_API_EXCEPTION_SITES` should migrate to a
   specialized type, not gain a slug. After a migration, shrink the allowlist.

---

## Remaining constructor sketches

Shipped constructors are in `errors.py` (`StreamlitMissingRequiredParameterError`,
`StreamlitIncompatibleParametersError`,
`StreamlitInvalidParameterTypeError`, `StreamlitWidgetAlreadyInstantiatedError`,
`StreamlitDefaultNotInOptionsError`, `StreamlitInvalidLayoutContextError`,
`StreamlitDataframeConversionError`, `StreamlitInvalidMinMaxError`,
`StreamlitValueOutOfRangeError`, `StreamlitInvalidURLError`, `BidiComponentError`).
`StreamlitAPIException` now accepts keyword-only `error_id=`
([#16702](https://github.com/streamlit/streamlit/pull/16702)).
Sketches below are **not** in tree yet.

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


class StreamlitMutuallyExclusiveValuesError(LocalizableStreamlitException):
    def __init__(self, parameter: str, values: Collection[str]) -> None: ...


class StreamlitMissingDependencyError(StreamlitAPIException):
    """Optional dependency missing for a public feature.

    Do **not** resurrect ``StreamlitModuleNotFoundError`` (deleted in
    [#16656](https://github.com/streamlit/streamlit/pull/16656); zero measured
    adoption). A new name avoids that identity. Candidates: matplotlib for
    ``st.pyplot``, connection extras, uvicorn / Starlette at startup.
    ``StreamlitMissingAuthlibError`` can stay specialized or become a subclass.
    """

    def __init__(self, package: str, feature: str, *, extra: str | None = None) -> None: ...
```

Prefer adopting `StreamlitValueError` (open-ended constraint text) or
`StreamlitIncompatibleParametersError` (two use strings) before adding these.
Add `StreamlitMissingDependencyError` only if matplotlib / connection extras /
startup deps share one message shape; otherwise tag or use a one-off
`StreamlitAPIException(error_id=...)`.
If a new Localizable type should appear in telemetry as `<Type>:<suffix>`, put
the suffix in `exec_kwargs["parameter"]` (or extend `format_uncaught_exception`).

---

## Recommended next slices (implementation-sized)

Telemetry-first slices, reusable validation clusters, and one-off `error_id`
tagging are done except image-missing-file behavior. Next, migrate the
untagged allowlist, in roughly this order:

1. **Pagination integers:** `num_pages` / `max_visible_pages` →
   `StreamlitInvalidParameterTypeError` vs `StreamlitValueError` (cut from
   [#16690](https://github.com/streamlit/streamlit/pull/16690) and again from
   [#16707](https://github.com/streamlit/streamlit/pull/16707) for size).
   [#16707](https://github.com/streamlit/streamlit/pull/16707) only added
   `error_id` (`pagination-invalid-num-pages`,
   `pagination-invalid-max-visible-pages`). Leave `tab_index` (-1 allowed) as
   the existing `StreamlitValueError`.
2. **Cluster F exclusive values:** dataframe row/column/cell modes and pydeck
   single vs multi-object — either `StreamlitIncompatibleParametersError` or a
   dedicated mutually-exclusive type. Same slice can take `st.pills` multiple
   defaults + `selection_mode='single'`, `lazy=True` conflicts, Vega `on_select`
   without spec selections, and `wrap=False` + `unsafe_allow_html=True`.
3. **Remaining type / empty-required leftovers** still on the allowlist: CCv2
   `css`/`js`, chart `x` / size, `write_stream` generator type, color-picker,
   connection class, PDF `data`, `App.run(config=)`, `st.pyplot(fig)`, empty
   Vega spec, SQL connection params. Shrink `_UNTAGGED_STREAMLIT_API_EXCEPTION_SITES`
   as each site migrates.
4. **Layout dimension base:** add a base class under Width/Height without
   changing call-site exception names (Size already uses `StreamlitValueError`).
5. **Logo / media:** stop wrapping every logo image failure as fatal (already
   tagged `logo-invalid-image`); decide image-missing-file (dedicated type vs
   placeholder + warning).
6. **Centralize custom exceptions:** chart column/color helpers were **folded**
   in [#16707](https://github.com/streamlit/streamlit/pull/16707) to tagged
   one-offs (`chart-column-not-found`, `chart-color-length-mismatch`,
   `chart-invalid-color`) — do **not** move them into `errors.py` or merge with
   `errors.StreamlitInvalidColorError` (chart `color=` also accepts column
   names, theme names, and lists matching `y`). Remaining: cache user-facing
   types, `MarshallComponentException` (drop the unused `BaseCustomComponent`
   copy), message/widget-state size errors. Prefix + alias only if there is
   adoption.
7. **Optional tracking:** `TypeError:positional` / `TypeError:byteslike` /
   `MediaFileStorageError:open` in `format_uncaught_exception`.
8. **Native / external leaks:** [#16707](https://github.com/streamlit/streamlit/pull/16707)
   shipped the high-priority `st.*` rows except optional-dependency imports
   (`st.pyplot` matplotlib `ImportError`, `st.connection` extras
   `ModuleNotFoundError`), which stay native. Next: config / theme / `st.App`
   (`st.get_option` unknown key, leftover theme `FileNotFoundError`). Do
   **not** change mapping-protocol `KeyError` / `AttributeError` or internal
   “this should never happen” `RuntimeError`. Details:
   [Native and external exception types](#native-and-external-exception-types).

Already tagged in [#16702](https://github.com/streamlit/streamlit/pull/16702)
(do not migrate unless telemetry says they cluster): download-button `data`,
custom-component `path`/`url`, first-party connection names, emoji / Material
icons, file-uploader / audio-input allowlists, CCv2 state writes after
instantiate, off-thread session-scoped cache reads, shortcuts, page/navigation
path policy.

---

## Follow-ups still open after the adoption series (2026-08-29)

[#16690](https://github.com/streamlit/streamlit/pull/16690) left some good
matches out to stay under 1,000 changed lines.
[#16701](https://github.com/streamlit/streamlit/pull/16701) then shipped the
closed-interval group (`StreamlitValueOutOfRangeError`).
[#16702](https://github.com/streamlit/streamlit/pull/16702) tagged remaining
genuine one-offs as `StreamlitAPIException:<error_id>` (94 unique slugs;
`StreamlitSecretNotFoundError` failure modes included).

Sites that already match a specialized type in `errors.py` stayed **untagged**.
The exact inventory is `_UNTAGGED_STREAMLIT_API_EXCEPTION_SITES` in
`lib/tests/streamlit/errors_test.py` (31 constructions in 19 files). Do not add
`error_id` to those sites — migrate them to the specialized type and shrink the
allowlist. The ratchet fails any PR that adds or removes an untagged
`StreamlitAPIException` in a listed file.

A second inventory (same date) covers **builtin** raises that never became
`StreamlitAPIException` at all — `st.json` `expanded`, `st.pyplot` matplotlib,
`st.metric` `from_number`, subtitles, image clamp, leftover dataframe
`ValueError`, `st.connection` extras, unregistered CCv2, config / theme /
`st.App` setup. That list is not on the allowlist ratchet. See
[Native and external exception types](#native-and-external-exception-types).

**Still good matches for existing types (untagged; do not add `error_id`):**

| Existing error type | Candidate call sites (allowlist file) | Notes |
| --- | --- | --- |
| `StreamlitInvalidParameterTypeError` | CCv2 `css` / `js` (`components/v2/__init__.py`); built-in chart `x` (`built_in_chart_utils.py`); `st.write_stream` generator type (`write.py`); PDF `data` type (`pdf.py`); `st.connection` class not a `BaseConnection` subclass (`connection_factory.py`); color-picker value type (`color_picker.py`); `App.run(config=)` not a mapping (`starlette_app.py`); PyDeck invalid `selection_mode` (`deck_gl_json_chart.py`) | Straight Python-type mismatches. `App.run` is Starlette/internal. `st.download_button` `data` was tagged instead (`download-button-invalid-binary-data-format`). |
| `StreamlitValueError` | Pagination `num_pages` / `max_visible_pages` (tagged `pagination-invalid-*` in [#16707](https://github.com/streamlit/streamlit/pull/16707); type vs value split [cut for size](#cut-from-16707-size)); built-in chart size; Vega selection names (`vega_charts.py`); color-picker hex syntax | Invalid values of an otherwise valid type, or an open-ended constraint such as "an integer of at least 1". First-party connection names, emoji / Material icons, and file-uploader / audio-input allowlists were tagged rather than migrated. |
| `StreamlitValueOutOfRangeError` | Slider date/time values outside the JavaScript-safe interval (`slider.py`) | Closed `[min, max]`. Progress, radio/selectbox `index`, pagination `default`, and time/datetime `step` already use this type. Button-column `row < 0` was tagged (`button-column-invalid-click-row`). Clamp-to-range + warning is a separate product call. |
| `StreamlitMissingRequiredParameterError` | SQL connection parameters (`sql_connection.py`); `st.pyplot(fig)`; empty Vega spec | Only use this when the parameter is truly required in the active mode. Custom-component `path`/`url` was tagged (`custom-component-path-or-url-required`). |
| `StreamlitIncompatibleParametersError` | Multiple pill defaults plus `selection_mode='single'` (`button_group.py`); Vega `on_select` without spec selections; `lazy=True` with Styler, MultiIndex columns, or `on_select` (`lazy_df_source.py`); mutually exclusive dataframe and PyDeck selection modes (`arrow.py`, `deck_gl_json_chart.py`); `wrap=False` with `unsafe_allow_html=True` (`markdown.py`) | Valid parameters that become invalid only in combination. |
| `StreamlitInvalidThemeOptionError` | Theme font source URL with multiple fonts or a missing family name (`theme_util.py`) | Reuse the existing theme option type. |
| `StreamlitInvalidLayoutContextError` | Parallel-fragment APIs that are unsafe on the initial page load (`runtime/fragment.py`) | Container writes across a parallel-fragment boundary already use this type (#16668). Session-scoped cache reads off the app thread were tagged (`session-scoped-cache-outside-app-thread`). |

**Kept as one-off `StreamlitAPIException`** (now tagged with `error_id`):

- incomparable select options (`incomparable-select-options`) — behavioral
  comparability failure, not a Python-type mismatch;
- generated element-ID prefixes (`reserved-generated-element-id-prefix`) —
  internal key-reservation policy (an explicitly empty key is still
  `StreamlitValueError`);
- `st.Page` nested URL paths / null bytes / UNC paths (`page-nested-url-path`,
  `page-path-contains-null-bytes`, `page-network-path-not-supported`);
- navigation uniqueness / default policy (`navigation-duplicate-url-pathname`,
  `navigation-multiple-default-pages`, `navigation-external-only-pages`);
- missing CCv2 `asset_dir` (`component-missing-asset-dir`), image-link
  cardinality (`image-link-requires-single-image`), button-click state
  (`button-column-invalid-click-state` / `button-column-invalid-click-row`),
  shortcut chords (`shortcut-*`), media start/end (`media-invalid-start-time`,
  `media-invalid-end-time`, `media-invalid-start-end-time`), unsupported
  audio-array rank (`audio-numpy-invalid-rank`), chart-data float conversion
  (`chart-mixed-type-columns`);
- serialization and file-loading failures, unsupported dataframe/media shapes,
  connection/environment failures, immutable state-policy errors, and defensive
  internal invariants (`data-editor-*`, `logo-invalid-image`, `pdf-unable-to-read-file`,
  `snowflake-*`, `user-cannot-be-modified`, …).

Do not introduce a new type for those tagged one-offs unless a future telemetry
cluster justifies it. New one-off raises must pass `error_id`.

---

## Native and external exception types

Follow-up inventory (2026-08-29) of `raise ValueError` / `TypeError` /
`RuntimeError` / `KeyError` / `AttributeError` / `ImportError` /
`ModuleNotFoundError` / `FileNotFoundError` in `lib/streamlit` (AST walk,
excluding `vendor/`, `hello/`, and bundled `.agents/` templates).

The adoption series converted Streamlit-owned `StreamlitAPIException` clusters
to shared types and tagged remaining one-offs. This workstream is the **other
half**: Streamlit still raises **Python builtins** (or re-raises third-party
exceptions as builtins) on paths users hit from `st.*`, config, or `st.App`.
Those skip stack-trace stripping, `error_id` / `parameter` telemetry, and
`except StreamlitAPIException`.

**Counts (277 builtin raises, all `lib/streamlit` minus skip prefixes):**

| Builtin | Count | Typical role |
|---|---|---|
| `RuntimeError` | 82 | Internal invariants (“this should never happen”) + a few user-facing config / media / missing-dep cases |
| `NotImplementedError` | 60 | Abstract / protocol methods — **keep** |
| `ValueError` | 55 | Mix of user-facing `st.*` / config / CCv2 and HTTP / test helpers |
| `KeyError` | 28 | Mapping protocol (`session_state`, `query_params`, `secrets`, cache) — **keep** |
| `TypeError` | 27 | Read-only mappings + a few user-facing `st.*` / `st.App` sites |
| `AttributeError` | 16 | Mapping / attribute protocol — **keep** |
| `FileNotFoundError` | 4 | Theme file, `st.App` script, AppTest — migrate the user-facing ones |
| `ImportError` / `ModuleNotFoundError` | 2 | `st.pyplot` matplotlib; `st.connection` extras (re-raised) |
| `AssertionError` / `IndexError` | 3 | CLI / internal cursor — leave |

`StreamlitModuleNotFoundError` was **deleted** in
[#16656](https://github.com/streamlit/streamlit/pull/16656) (zero measured
adoption). Do not resurrect that name. If missing-dep errors cluster, add a
**new** `StreamlitMissingDependencyError` (see
[constructor sketches](#remaining-constructor-sketches)).

Hybrid types already in `errors.py` (Streamlit type **and** a builtin base)
are the pattern when callers `except` the builtin:

- `StreamlitSecretNotFoundError(LocalizableStreamlitException, FileNotFoundError)`
- `FragmentStorageKeyError(Error, KeyError)`

### Keep native (do not migrate)

| Pattern | Why | Examples |
|---|---|---|
| Mapping `KeyError` / `AttributeError` / assignment `TypeError` | Dict / attribute contract; users `except KeyError` | `st.session_state`, `st.query_params`, `st.secrets`, `st.user`, `ChatInputValue`, `ReadOnlyAttributeDictionary` |
| `NotImplementedError` | Abstract methods | fragment storage, cache storage, session manager, cursor |
| `RuntimeError` “this should never happen” | Internal programmer error | `ScriptRunner`, `Runtime`, `AppSession`, `DeltaGeneratorSingleton` |
| HTTP range `ValueError` | HTTP protocol | `web/server/starlette/starlette_app_utils.py` |
| Testing helpers | Not `st.*` | `testing/v1/` |
| Already remapped | Builtin is an internal signal, caught and wrapped | JWT `ValueError`/`TypeError` in `auth_util.py` → `StreamlitAuthError`; date parse in `time_widgets.py` swallowed for bad query params |
| Defensive leftovers after a Streamlit validator | User already hits the Streamlit type first | `get_label_visibility_proto_value` now raises `StreamlitValueError` ([#16707](https://github.com/streamlit/streamlit/pull/16707); `detail=Got` [cut for size](#cut-from-16707-size)); `index_` `ValueError` (`list.index` protocol; public “not in options” is `StreamlitDefaultNotInOptionsError`); `data_editor` list `TypeError` (“not expected to happen”); `widgets.py` `clearable` + `bind` `ValueError` (internal API check) |

### Wrap-and-remap that is already in good shape

Copy this pattern: catch the external / builtin error and raise a Streamlit type
(`from` the original when useful, `from None` when the inner traceback is noise).

| Source | Becomes |
|---|---|
| pandas `ValueError` on duration strings (`time_util.py`) | `StreamlitBadTimeStringError` |
| `pyarrow.ArrowTypeError` / `ArrowInvalid` / `ArrowNotImplementedError` (`dataframe_util.py`) | `StreamlitDataframeConversionError` |
| hex parse (`color_util.py`) | `StreamlitInvalidColorError` |
| `json.dumps` `ValueError` (`column_config_utils.py`) | `StreamlitAPIException(error_id="column-config-json-serialize-failed")` |
| `TypeError` on `iter()` (`write.py`) | `StreamlitAPIException(error_id="write-stream-not-iterable")` |
| `TypeError` on column spec (`layouts.py`) | `StreamlitInvalidParameterTypeError` |
| `JoseError` / `TypeError` / `ValueError` (`auth_util.py`) | `StreamlitAuthError` |

The main gap on this axis: `runtime/connection_factory.py` catches
`ModuleNotFoundError` and re-raises the **same** builtin with extra text.

### High priority: user-facing `st.*` leaks

[#16707](https://github.com/streamlit/streamlit/pull/16707) shipped the rows
below except the two optional-dependency import failures (`st.connection`
`ModuleNotFoundError`, `st.pyplot` matplotlib `ImportError`), which stay native
on purpose. Unregistered CCv2 uses tagged `StreamlitAPIException`, not
`BidiComponentError`. Image clamp uses `error_id="image-out-of-range"`.

These showed up in the app as a generic Python exception. Prefer an existing
shared type; use a one-off `StreamlitAPIException(error_id=...)` only when no
shared type fits.

| Site | Today | Suggested type | Notes |
|---|---|---|---|
| `elements/json.py` — `st.json(expanded=…)` | `TypeError` | `StreamlitInvalidParameterTypeError("expanded", …, ["bool", "int"])` | Straight type mismatch; same cluster as D |
| `elements/pyplot.py` — missing matplotlib | `ImportError` | `StreamlitMissingDependencyError` **or** `StreamlitAPIException(error_id="pyplot-requires-matplotlib")` | Separate from the **untagged** empty-`fig` `StreamlitAPIException` on the same file |
| `string_util.from_number` → `st.metric` `value` / `delta` | `TypeError` | `StreamlitInvalidParameterTypeError("value"` / `"delta", …)` | Telemetry already lists `TypeError` × `metric` as leftover `from_number()` |
| `elements/lib/subtitle_utils.py` — `st.video` subtitles | `ValueError` / `TypeError` (UTF-8, format, missing file, wrong type) | `StreamlitValueError` / `StreamlitInvalidParameterTypeError` / file-not-found style | `subtitles` + YouTube URL is already `StreamlitIncompatibleParametersError` |
| `elements/lib/image_utils.py` — numpy clamp | `RuntimeError` | `StreamlitValueError("clamp", …)` **or** `StreamlitAPIException(error_id="image-out-of-range")` | Ties to the open `st.image` media product call |
| `elements/media.py` — invalid binary payload | `RuntimeError` | `StreamlitInvalidParameterTypeError` | Numpy rank already uses `StreamlitAPIException(error_id="audio-numpy-invalid-rank")` |
| `dataframe_util.py` — unsupported format / multi-column → series | `ValueError` | `StreamlitDataframeConversionError` | Arrow retry path already uses this type |
| `runtime/connection_factory.py` — missing extra | `ModuleNotFoundError` (re-raised) | `StreamlitMissingDependencyError` **or** `StreamlitAPIException(error_id=...)` | Separate from the **untagged** “class is not a `BaseConnection`” site |
| `components/v2/bidi_component/main.py` — unregistered component | `ValueError` | `BidiComponentError` / `StreamlitAPIException` | Registry already has `StreamlitComponentRegistryError` for discovery |

`get_label_visibility_proto_value` / `accept_file` proto helpers raise
`StreamlitValueError` ([#16707](https://github.com/streamlit/streamlit/pull/16707)).
Appending `detail=f"Got {…!r}."` was [cut for size](#cut-from-16707-size).

### Medium priority: config, theme, `st.App`

Theme already has `StreamlitInvalidThemeError`. The rest of config / `st.App`
setup still uses builtins. Users hit these from `config.toml`, `st.get_option`,
or `st.App(...)`.

| Site | Today | Suggested type |
|---|---|---|
| `config.py` — unknown key (`st.get_option` / `get_where_defined`) | `RuntimeError` | `StreamlitAPIException(error_id="unknown-config-key")` or `StreamlitValueError` |
| `config.py` — `xsrfCookieSameSite`, `trustedUserHeaders`, `unsafeMetricsUserAttributes` | `RuntimeError` | Same family as theme: a `StreamlitInvalidConfigError` **or** `StreamlitInvalidThemeError`-style Localizable (only if several sites share a message) |
| `runtime/app_session.py` — `toolbarMode`, `showErrorLinks`, heading font lists | `ValueError` | `StreamlitValueError` / `StreamlitInvalidThemeError` |
| `config_util.py` — missing theme file | `FileNotFoundError` | `StreamlitInvalidThemeError` (neighbors already use it) |
| `runtime/parallel_coordinator.py` — `runner.parallelMaxWorkers` | `ValueError` | `StreamlitValueError` |
| `starlette_app.py` — reserved route | `ValueError` | `StreamlitAPIException(error_id=...)` |
| `starlette_app.py` — `secrets=` not a mapping | `TypeError` | `StreamlitInvalidParameterTypeError("secrets", …)` |
| `starlette_app.py` — missing script | `FileNotFoundError` | `StreamlitPageNotFoundError` **or** `StreamlitAPIException(error_id=...)` |

`App.run(config=)` not a mapping is already on
`_UNTAGGED_STREAMLIT_API_EXCEPTION_SITES` (`starlette_app.py`) — migrate that
site to `StreamlitInvalidParameterTypeError` in the allowlist pass, not this
builtin pass.

### Medium priority: components v2 registry

`StreamlitComponentRegistryError` already exists, but several sites still raise
`ValueError`:

- `components/v2/manifest_scanner.py` — missing `name`, bad `asset_dir`
- `components/v2/component_registry.py` — missing file, relative path, missing `name`

Use `StreamlitComponentRegistryError` to match `component_path_utils.py`.

### Lower priority / leave unless we want uniformity

- `connections/retry_util.py` `ValueError` — internal decorator args, not `st.*`
- `runtime/credentials.py` `RuntimeError` — CLI / `streamlit activate`
- Missing uvicorn / Starlette `RuntimeError` at startup — install errors; could
  share `StreamlitMissingDependencyError` if that type is added
- `elements/lib/options_selector_utils.py` enum-coercion `ValueError` (wrong
  types into `_coerce_enum`) — internal; config value already uses
  `StreamlitValueError("runner.enumCoercion", …)`

### Suggested implementation order (this workstream)

1. **Public `st.*` parameter / type / missing-dep errors** — `st.json`,
   `st.pyplot`, `st.metric`, media / subtitles, image clamp, leftover
   dataframe `ValueError`, `st.connection` extras, unregistered CCv2
   component.
2. **Config / theme / `st.App`** — especially `st.get_option` unknown key and
   the leftover theme `FileNotFoundError`.
3. **Align leftover helper `ValueError`s** that sit behind an already-typed
   validator. `label_visibility` / `accept_file` proto helpers shipped in
   [#16707](https://github.com/streamlit/streamlit/pull/16707);
   `detail=Got` is [cut for size](#cut-from-16707-size). CCv2 registry
   `ValueError`s remain.

Prefer existing types over a new class. A reusable
`StreamlitMissingDependencyError(package, feature)` is justified only if
matplotlib, connection extras, and startup deps share one message shape;
otherwise tag each site. Do not change mapping-protocol raises or internal
invariant `RuntimeError`s.

---

## Related files

- `lib/streamlit/errors.py` — exception definitions (no deprecated aliases); `StreamlitAPIException.error_id`
- `lib/streamlit/AGENTS.md` — Exception handling guidance for new code (includes `error_id` authoring rules)
- `lib/streamlit/runtime/metrics_util.py` — `format_uncaught_exception` (`parameter` then `error_id`)
- `lib/tests/streamlit/errors_test.py` — kebab-case inventory + `_UNTAGGED_STREAMLIT_API_EXCEPTION_SITES`
- `lib/streamlit/runtime/state/session_state.py` — `StreamlitWidgetAlreadyInstantiatedError`
- `lib/streamlit/string_util.py` — `to_str` / `to_help_str`
- `lib/streamlit/elements/lib/layout_utils.py` — width/height/size/alignment validators
- `lib/streamlit/elements/lib/policies.py` — `maybe_raise_label_warnings`, form callback / session-state rules
- `lib/streamlit/elements/lib/options_selector_utils.py` — `StreamlitDefaultNotInOptionsError`
- `lib/streamlit/elements/form.py` / `widgets/button.py` — layout-context + `page_link`
- `lib/streamlit/navigation/page.py` / `commands/execution_control.py` — page not found / missing title
- `lib/streamlit/dataframe_util.py` — `StreamlitDataframeConversionError`
- `lib/streamlit/elements/lib/image_utils.py` / `memory_media_file_storage.py` — image open failures
- `lib/streamlit/elements/lib/built_in_chart_utils.py` — chart column/color helpers; fold to tagged `StreamlitAPIException`, do not move into `errors.py`
- `lib/streamlit/runtime/caching/cache_errors.py` / `hashing.py` — cache user-facing exceptions
- `lib/streamlit/components/v1/custom_component.py` / `components/types/base_custom_component.py` — live vs unused-duplicate `MarshallComponentException`
- `lib/streamlit/runtime/runtime_util.py` — `MessageSizeError` / `WidgetStateSizeError`
- `lib/streamlit/runtime/secrets.py` — `StreamlitSecretNotFoundError` (localizable templates + `error_id` per failure mode)
- `lib/streamlit/runtime/session_manager.py` — `SessionStorageError` (protocol; not raised in-tree)
- `lib/streamlit/runtime/caching/storage/cache_storage_protocol.py` — `InvalidCacheStorageContextError` (protocol; not raised in-tree)
- `lib/streamlit/elements/json.py` / `pyplot.py` / `media.py` / `string_util.py` — leftover native `TypeError` / `ImportError` / `RuntimeError` on `st.*`
- `lib/streamlit/elements/lib/subtitle_utils.py` / `image_utils.py` — subtitle + image clamp builtins
- `lib/streamlit/config.py` / `config_util.py` / `runtime/app_session.py` — config / theme native raises
- `lib/streamlit/runtime/connection_factory.py` — `ModuleNotFoundError` re-raise for missing extras
- `lib/streamlit/components/v2/bidi_component/main.py` / `manifest_scanner.py` / `component_registry.py` — leftover `ValueError` next to `StreamlitComponentRegistryError`

## Cut from [#16690](https://github.com/streamlit/streamlit/pull/16690) (size)

That PR adopted typed public-API errors (`StreamlitInvalidMinMaxError` via the
later rename, protocol-aware `StreamlitInvalidURLError`, `BidiComponentError`,
folding `StreamlitInvalidMaxError` into `StreamlitValueError`). To stay under
1k LOC, these follow-ups were left out:

**Production (defer to a later PR):**

- `st.pagination` `num_pages` / `max_visible_pages` → `StreamlitValueError` (still **untagged** `StreamlitAPIException`). **`default` type + range shipped in [#16701](https://github.com/streamlit/streamlit/pull/16701).**
- `App.run(config=)` mapping type → `StreamlitInvalidParameterTypeError` (Starlette; internal, not `st.*`)
- Thread `parameter=` through `image_to_url` / `_verify_np_shape` so `page_icon` and chat `avatar` surface typed image errors instead of wrapping them
- Accept `numbers.Integral` (numpy integers) for `max_upload_size`. Python `bool` is still rejected; numpy integers are not accepted, matching pre-PR `isinstance(..., int)` behavior. `max_selections` already accepts `Integral`

**Tests trimmed (behavior is still covered more thinly):**

- `StreamlitInvalidURLError` protocol-list formatting matrix (`ftp`, single protocol, two-protocol “or”)
- Numpy-integer `max_upload_size` acceptance tests (not applicable until Integral lands)
- Radio `captions` non-string type test
- Duplicate mixed-separator `datetime_input` format case (still tested on `date_input`)
- Extra exact-message asserts on date `format` / audio numpy-rank (exception type still asserted)

[#16690](https://github.com/streamlit/streamlit/pull/16690) / [#16701](https://github.com/streamlit/streamlit/pull/16701) keep one `StreamlitInvalidMinMaxError` message family (`min_value` cannot be greater than `max_value`; equal bounds get a dedicated “must not be equal” sentence on slider). `st.slider` still rejects equal bounds; `st.date_input` / `st.datetime_input` still allow `min == max`.

## Cut from [#16707](https://github.com/streamlit/streamlit/pull/16707) (size)

That PR migrated leftover user-facing native `st.*` raises and required
`error_id` on remaining production `StreamlitAPIException` constructors.
To stay under 1k LOC, these follow-ups were left out:

**Production (defer to a later PR):**

- Internal control-flow / protocol exception class docstrings
  (`StopException`, `RerunException`, `CacheKeyNotFoundError`,
  `SessionStorageError`, `InvalidCacheStorageContextError`,
  `RuntimeStoppedError`, skills / Starlette server). These stay internal;
  the missing docstrings would only explain that they are not user-facing
  `st.*` errors. Do not move these types into `errors.py`.
- `st.pagination` `num_pages` / `max_visible_pages` type vs value split
  (`StreamlitInvalidParameterTypeError` vs `StreamlitValueError`).
  [#16707](https://github.com/streamlit/streamlit/pull/16707) only added
  `error_id` (`pagination-invalid-num-pages`,
  `pagination-invalid-max-visible-pages`) so the inventory ratchet passes.
  `default` type + range already shipped in
  [#16701](https://github.com/streamlit/streamlit/pull/16701).
- `detail=f"Got {…!r}."` on `label_visibility` / `accept_file`
  (`StreamlitValueError` in `policies.py`, `utils.py`, `chat.py`). The type
  migration shipped; the extra “Got” sentence is a message-shape nit.

**Shipped in #16707 (do not redo):**

- Chart-local exception classes folded to tagged one-offs
  (`chart-column-not-found`, `chart-color-length-mismatch`,
  `chart-invalid-color`)
- High-priority native `st.*` leaks (json `expanded`, metric `value`/`delta`,
  subtitles, image clamp, media binary, dataframe conversion, unregistered
  CCv2)
- `label_visibility` / `accept_file` proto helpers → `StreamlitValueError`
  (without `detail=Got`)

## Related PRs

- [#16422](https://github.com/streamlit/streamlit/pull/16422) — Consolidate invalid-value API exceptions to `StreamlitValueError`
- [#16637](https://github.com/streamlit/streamlit/pull/16637) — Typed API exceptions for telemetry + label/help coercion
- [#16508](https://github.com/streamlit/streamlit/pull/16508) — `StreamlitMissingRequiredParameterError`
- [#16668](https://github.com/streamlit/streamlit/pull/16668) — Adopt shared parameter exception types
- [#16656](https://github.com/streamlit/streamlit/pull/16656) — Finish public API exception cleanup; delete unused aliases
- [#16690](https://github.com/streamlit/streamlit/pull/16690) — Adopt specific Streamlit API errors (`StreamlitInvalidMinMaxError` precursor, URL protocols, `BidiComponentError`; see cuts above)
- [#16698](https://github.com/streamlit/streamlit/pull/16698) — Remove unused `SecretErrorMessages` hook; localizable secret errors
- [#16701](https://github.com/streamlit/streamlit/pull/16701) — Split range errors into `StreamlitInvalidMinMaxError` vs `StreamlitValueOutOfRangeError`
- [#16702](https://github.com/streamlit/streamlit/pull/16702) — Add kebab-case `error_id` on remaining one-off `StreamlitAPIException` sites
- [#16707](https://github.com/streamlit/streamlit/pull/16707) — Migrate leftover `st.*` exception types; see [cuts](#cut-from-16707-size)
