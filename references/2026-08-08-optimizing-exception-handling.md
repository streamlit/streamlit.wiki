# Optimizing exception handling (public API)

Research notes on unifying Streamlit public-API exceptions into shared types.
Started as a follow-up roadmap after introducing `StreamlitValueError`; several
high-volume slices have since shipped.

**Scope:** user-facing `st.*` surface — `lib/streamlit/elements/`, `commands/`,
`navigation/`, `runtime/caching/`, plus shared helpers like `runtime/state/widgets.py`
and layout validators. Internal runtime / server errors are out of scope unless they
leak into the public API.

**Authoritative guidance for new code:** `lib/streamlit/AGENTS.md` → Exception handling.

**Snapshot (2026-08-26, after [#16422](https://github.com/streamlit/streamlit/pull/16422), [#16637](https://github.com/streamlit/streamlit/pull/16637), [#16508](https://github.com/streamlit/streamlit/pull/16508)).** Same-day addenda: (1) custom exception **classes** to move into `errors.py` / add a `Streamlit` prefix — see [Custom exceptions to centralize](#custom-exceptions-to-centralize-in-errorspy); (2) unused-class scan — see [Unused vs keep](#unused-vs-keep).

| Metric | Approx. |
|---|---|
| Bare `raise StreamlitAPIException` in public-API dirs | ~149 (was ~176) |
| `raise StreamlitValueError` | ~57 |
| `raise StreamlitInvalidParameterTypeError` | ~15 |
| `raise StreamlitMissingRequiredParameterError` | ~12 |
| `raise StreamlitInvalidLayoutContextError` | 5 |
| Hottest remaining bare-raise files | `navigation/page.py` (10), `time_widgets.py` (8), `media.py` (8), `commands/navigation.py` (7) |

---

## Shipped PRs

| PR | Merged | What landed |
|---|---|---|
| [#16422](https://github.com/streamlit/streamlit/pull/16422) | 2026-08-11 | Enum-like bare `StreamlitAPIException` → `StreamlitValueError`. Folded four specialized names into aliases. Documented preferred types in `lib/streamlit/AGENTS.md`. |
| [#16637](https://github.com/streamlit/streamlit/pull/16637) | 2026-08-25 | Telemetry-first types + cheap coerces: widget-already-instantiated, layout/form context, parameter type, default-not-in-options, page-not-found adoption, dataframe conversion wrap, label/`help` `str()` coercion, `st.columns` `numbers.Integral`, duplicate form keys → `StreamlitDuplicateElementKey`, `format_uncaught_exception` enrichment. |
| [#16508](https://github.com/streamlit/streamlit/pull/16508) | 2026-08-26 | `StreamlitMissingRequiredParameterError` for missing/empty required params; `StreamlitMissingPageLabelError` alias; metrics suffix `:<parameter>`. |

Implementation notes that differ from the original sketches in this doc:

- Layout/form placement uses **`StreamlitInvalidLayoutContextError`**, a free-form `StreamlitAPIException` subclass (not the sketched Localizable `StreamlitInvalidContextError:<command>`). Telemetry is the type name only.
- Folded historical names are **identity aliases**, not subclasses. `except OldName` matches *any* instance of the shared type. Do not construct the aliases.
- `format_uncaught_exception` suffixes only Localizable `parameter` (plus TypeError missing-arg, allowlisted ImportError, missing `st.*` AttributeError). No `reason=` bridge, no `command`/`kind` suffixes, no `MediaFileStorageError:open`.
- `StreamlitDataframeConversionError` is a plain `StreamlitAPIException` subclass (no `:<kind>`).
- `StreamlitInvalidParameterTypeError(parameter, provided_type, expected_types)` takes **string** type names, not a `type` object.
- Multiselect/select defaults that are not in `options` still **fail-fast** (`StreamlitDefaultNotInOptionsError`); they are not dropped with a warning.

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
| `StreamlitDataframeConversionError` | Pandas / Arrow conversion leftovers (`dataframe_util`) |
| `LocalizableStreamlitException` | Template `.format(**kwargs)` + `exec_kwargs` |
| `StreamlitAPIWarning` | Warning path (not typical raises). `StreamlitModuleNotFoundError` is an unused identity alias |

### Value / enum validation

| Type | Role |
|---|---|
| **`StreamlitValueError(parameter, valid_values)`** | Finite Literal / enum-like sets |
| Aliases → `StreamlitValueError` | `StreamlitInvalidPageLayoutError`, `StreamlitInvalidTextAlignmentError`, `StreamlitInvalidBindValueError`, `StreamlitInvalidPersistStateError`, `StreamlitInvalidSidebarStateError`, `StreamlitInvalidMenuItemKeyError`, `StreamlitInvalidVerticalAlignmentError`, `StreamlitInvalidHorizontalAlignmentError` |
| `StreamlitInvalidColumnGapError` | Enum-like plus `None` / non-negative int (keeps `element_type`) |
| `StreamlitInvalidColorError` | Color format validation (`color_util`). **Name collision:** Altair helpers define a *different* class with this name — see [Custom exceptions to centralize](#custom-exceptions-to-centralize-in-errorspy) |
| `StreamlitInvalidNumberFormatError` | `st.number_input` format string |

### Required params / types / defaults / context

| Type | Role |
|---|---|
| **`StreamlitMissingRequiredParameterError(command, parameter, *, detail=None)`** | Missing / `None` / empty required param, including empty sequences. Telemetry: `:<parameter>` |
| Alias → that type | `StreamlitMissingPageLabelError` |
| **`StreamlitInvalidParameterTypeError(parameter, provided_type, expected_types)`** | Wrong Python type. Telemetry: `:<parameter>` |
| **`StreamlitDefaultNotInOptionsError(value)`** | Default / index not in `options` (centralized in `options_selector_utils`) |
| **`StreamlitIncompatibleParametersError(parameters, explanation=None)`** | Two or more parameter uses cannot be combined. Telemetry suffixes joined uses (`wrap=False+horizontal=False`) |
| **`StreamlitInvalidLayoutContextError`** | Command used in a disallowed layout or form context (free-form message) |
| **`StreamlitWidgetAlreadyInstantiatedError(key)`** | Session-state write after the widget is instantiated this run |

### Layout dimensions

| Type | Role |
|---|---|
| `StreamlitInvalidWidthError` / `HeightError` / `SizeError` | Positive pixels + semantic strings. Size **message** still lists `small`/`medium`/`large` while `validate_space_size` also allows `xxsmall`…`xxlarge` |
| `StreamlitInvalidColumnSpecError` | `st.columns` spec shape (empty / non-positive weights) |

### Bounds / numeric constraints

| Type | Role |
|---|---|
| `StreamlitValueBelowMinError` / `ValueAboveMaxError` | `value` vs min/max (`number_input`, slider serialized value). **time_widgets still uses bare APIException** for the same idea |
| `StreamlitInvalidMaxError` | Positive-int “max_*” params (currently only `max_selections`) |
| `StreamlitSelectionCountExceedsMaxError` | Multiselect default/state vs `max_selections` |
| `StreamlitMixedNumericTypesError` | int/float mixing in number_input |
| `StreamlitJSNumberBoundsError` | JS numeric limits |

### Policy / identity

| Type | Role |
|---|---|
| `DuplicateWidgetID` → `StreamlitDuplicateElementId` / `Key` | Duplicate auto-ID vs user key. Form duplicate keys now use `StreamlitDuplicateElementKey`. **No `Streamlit` prefix** on the base name |
| `StreamlitInvalidFormCallbackError` | `on_change` inside forms |
| `StreamlitValueAssignmentNotAllowedError` | Session-state write forbidden |
| `UnserializableSessionStateError` | Session state serialization. **No `Streamlit` prefix** |

### Pages / navigation / query params

| Type | Role |
|---|---|
| `StreamlitPageNotFoundError` | Missing page path: `st.Page` file, `switch_page`, `page_link` |
| `StreamlitInvalidURLError` | Menu / page-config URLs (logo `link` still bare APIException) |
| `StreamlitQueryParamDictValueError` | Query param value is a dict |

### Theme / auth / secrets / time strings / bidi

| Type | Role |
|---|---|
| `StreamlitInvalidThemeError` / `ThemeOptionError` / `ThemeSectionError` | Theme config (mostly non-`st.*`) |
| `StreamlitAuthError` / `StreamlitMissingAuthlibError` | Auth |
| `StreamlitSecretNotFoundError` | Secrets |
| `StreamlitBadTimeStringError` | TTL / duration string parse |
| `BidiComponent*` (4 types) | CCv2 bidirectional components. **No `Streamlit` prefix**; keep specialized |

---

## Custom exceptions to centralize in `errors.py`

Scan of custom exception **classes** (2026-08-26): user-facing `st.*` errors belong in
`lib/streamlit/errors.py` with a `Streamlit` prefix (`lib/streamlit/AGENTS.md`).
Internal runtime / server types stay local unless they leak into the public API.

Follow the existing alias playbook when renaming (`OldName = NewName`). Identity
aliases make `except OldName` match *any* instance of the shared type — document
that, and do not construct the alias. `MarshallComponentException` is re-exported
from `streamlit.components.v1.components` and is used in the wild; keep that name.

### Move into `errors.py` (already `Streamlit*`-prefixed)

These live in `lib/streamlit/elements/lib/built_in_chart_utils.py` and are raised
from Altair/Vega helpers (`st.bar_chart`, `st.line_chart`, …):

| Type | Notes |
|---|---|
| `StreamlitColumnNotFoundError` | Missing `x` / `y` / `sort` column |
| `StreamlitColorLengthError` | Color list length ≠ y-column list |
| `StreamlitInvalidColorError` | **Name collision** with `errors.StreamlitInvalidColorError` |

The chart `StreamlitInvalidColorError` is a different class and message (hex /
column / list of colors for charts) than the color-picker helper in `errors.py`
(hex / RGB tuple via `color_util`). Moving it as-is would clash. Rename the chart
type (for example `StreamlitInvalidChartColorError`), then keep a deprecated
alias only if anything catches the old name from this module.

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
| `BidiComponentInvalidIdError` / `…CallbackNameError` / `…DefaultKeyError` / `…UnserializableDataError` | Public CCv2 API. Keep specialized; prefix is optional (`StreamlitBidiComponent…`) |

**Deleted as unused:** `CustomComponentError`, `DeprecationError`, `NoStaticFiles`, `BadDurationStringError` (TTL parse errors use `StreamlitBadTimeStringError`). `StreamlitModuleNotFoundError` was unused as a class and is now a deprecated identity alias of `StreamlitAPIWarning`.

Leave as infrastructure (no prefix needed): `Error`, `MarkdownFormattedException`,
`LocalizableStreamlitException`, `StreamlitAPIWarning`, `FragmentStorageKeyError`,
`FragmentHandledException`, `NoSessionContext`.

### Do not move (internal)

Not malformed `st.*` use, or protocol / control-flow types:

- `UnhashableTypeError`, `CacheKeyNotFoundError`, `CacheError`, `CacheStorage*`
- `ScriptControlException` / `StopException` / `RerunException` (`ScriptControlException` is a base only)
- `RuntimeStoppedError`, `SessionClientDisconnectedError`, `SessionStorageError`
- `DataframeSourceError`, `RetriesExceededError`, `InstallError`

### Unused vs keep

Scan of custom exception **classes** excluding deprecated aliases (2026-08-26).
A zero `raise` count is not enough — some types are constructed, used as bases,
or exist for out-of-tree protocol implementors.

**Deleted (were unused):** `CustomComponentError`, `DeprecationError`,
`BadDurationStringError`. `StreamlitModuleNotFoundError` folded to a
`StreamlitAPIWarning` alias.

**Still unused in-tree:** `NoStaticFiles`.

**Keep — look unused if you only count `raise`, but they are used:**

| Type | Why it still counts as used |
|---|---|
| `DuplicateWidgetID` | Base of `StreamlitDuplicateElementId` / `Key`; tests still `pytest.raises(DuplicateWidgetID)` |
| `ScriptControlException` | Base of `StopException` / `RerunException` |
| `Error` / `StreamlitAPIWarning` / `LocalizableStreamlitException` / `MarkdownFormattedException` | Bases |
| `CachedWidgetWarning` / `CachedStFunctionInBackgroundModeWarning` | Passed to `st.exception(...)`, not raised |
| `MessageSizeError` | Constructed and marshalled onto the websocket error element, not raised |
| `MarshallComponentException` in `custom_component.py` | Raised (args / JSON marshalling). The **duplicate** class on `BaseCustomComponent` is never raised |

**Protocol types never raised in-tree** (keep for implementors; do not delete):

| Type | Role |
|---|---|
| `SessionStorageError` | Documented on the `SessionStorage` protocol; `MemorySessionStorage` never raises it |
| `InvalidCacheStorageContextError` | Caught in `cache_data_api`; only a test fake raises it. Local-disk `check_context` logs a warning instead |

### Suggested implementation order

1. Chart exceptions (with the color-name split).
2. Cache user-facing types + `CachedWidgetWarning`.
3. `MarshallComponentException` (single definition in `errors.py` + alias / re-export; drop the unused `BaseCustomComponent` copy).
4. `MessageSizeError` / `WidgetStateSizeError`.
5. `MediaFileStorageError` public type (ties to the image-missing-file product call).
6. Optional prefix aliases in `errors.py`; drop `NoStaticFiles` if it stays unused.

---

## Already done

### Enum-like values → `StreamlitValueError` ([#16422](https://github.com/streamlit/streamlit/pull/16422))

- `label_visibility`, button `type` / `icon_position`, button-group `selection_mode` / `style`
- chart `on_select` / `theme` / `stack`, dialog `on_dismiss`
- cache `persist` / `scope`, nav `position`, rerun `scope`, logo `size`
- chat `accept_file` / `submit_mode` / sample rates, camera `resolution`
- metric `delta_color` / `delta_arrow`, feedback `options`, status `state`
- dataframe / plotly / pydeck invalid `selection_mode` membership

Folded into `StreamlitValueError` with **aliases** at the bottom of `errors.py`:

- `StreamlitInvalidPageLayoutError`
- `StreamlitInvalidTextAlignmentError`
- `StreamlitInvalidBindValueError`
- `StreamlitInvalidPersistStateError`

**Note on aliases:** they are the same class object (`OldName is SharedName`).
`isinstance(exc, OldName)` is true for *any* instance of the shared type.
Do not construct the aliases. Prefer empty subclasses + raising the subclass at
former call sites if finer-grained checks are needed later.

### Missing / empty required parameters ([#16508](https://github.com/streamlit/streamlit/pull/16508))

`StreamlitMissingRequiredParameterError` is used for expander/popover `label`,
dialog `title`, chat-message `name`, toast `body`, `st.html` `body`, `st.pdf` `data`,
`st.Page` title, `st.page_link` external label, and `ButtonColumn` callback `key`.
`StreamlitMissingPageLabelError` is an alias of this type.

### Telemetry-first types, coerces, page resolve ([#16637](https://github.com/streamlit/streamlit/pull/16637))

| Shipped type / change | Covers |
|---|---|
| `StreamlitWidgetAlreadyInstantiatedError` | Hottest former APIException: session_state set after widget |
| `StreamlitInvalidLayoutContextError` | `st.button` / `download_button` / `menu_button` in form, `form_submit_button` outside form, nested forms |
| `StreamlitInvalidParameterTypeError` | Slider / date / time / datetime value types; `st.columns` `spec` TypeError; selectbox index type |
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
- `LocalizableStreamlitException` with `parameter` in `exec_kwargs` → `<Type>:<parameter>` (covers `StreamlitValueError`, `StreamlitMissingRequiredParameterError`, `StreamlitInvalidParameterTypeError`)

Not shipped from the original tracking sketch: `TypeError:positional`, `TypeError:proto`, `TypeError:byteslike`, `MediaFileStorageError:open`, generic `command`/`kind`/`reason` suffixes, `reason=` on `StreamlitAPIException`.

---

## Production telemetry (hottest uncaught exception × command)

Page-profile telemetry records `uncaught_exception` via
`format_uncaught_exception` in `lib/streamlit/runtime/metrics_util.py` and
attributes it to the last `gather_metrics` command on that run.

The table below was ranked from **pre-migration** production data (addendum
2026-08-25). After the shipped PRs, several of those buckets move to dedicated
types. Keep using the new labels to confirm the drop; remaining
`StreamlitAPIException` rows are still worth splitting.

**How to read the labels:**

- The exception string is `type(exc).__name__`, optionally `:<param>`.
  Subclasses are **not** rolled up.
- A `StreamlitAPIException` row is specifically a **bare**
  `raise StreamlitAPIException(...)`.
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
| `StreamlitAPIException` | `Page` | **split:** missing file → `StreamlitPageNotFoundError`; missing title → `StreamlitMissingRequiredParameterError:title`; url_path / callable-run still bare APIException | `Page.run()` is **not** tracked as `Page` — see `navigation` |
| `StreamlitAPIException` | `switch_page` | **`StreamlitPageNotFoundError`** | External URL / wrong `st.Page` object may still be APIException |
| `ImportError` | `dataframe` | **`ImportError:pyarrow`** (allowlisted) or `StreamlitDataframeConversionError` for convert leftovers | Last-command user `import` still unsuffixed if not allowlisted |
| `StreamlitAPIException` | `slider` | **split:** mixed/wrong types → `StreamlitInvalidParameterTypeError:value` (etc.); out-of-range after serialize → `ValueBelowMin` / `AboveMax`; min ≥ max → **`StreamlitInvalidRangeError`**; `step=0` → **`StreamlitValueError`** in [#16690](https://github.com/streamlit/streamlit/pull/16690). Remaining bare: datetime too far from 1970 | overlong list/tuple is `StreamlitValueError` in that PR |
| `ValueError` | `dataframe` | convert leftovers → **`StreamlitDataframeConversionError`**; otherwise last-command / Styler | |
| `TypeError` | `markdown` | missing `body` → **`TypeError:missing:body`**; `help=` protobuf TypeError should drop after `to_help_str` | Unexpected kwargs still `TypeError:<param>` |
| `TypeError` | `columns` | numpy integer spec **coerced**; other bad spec → **`StreamlitInvalidParameterTypeError:spec`**; 0 / negative → `StreamlitInvalidColumnSpecError` | Extra positional after `gap` still TypeError |
| `TypeError` | `selectbox` | missing `options` → **`TypeError:missing:options`**; non-string label coerced | Invalid index type → `StreamlitInvalidParameterTypeError` |
| `StreamlitAPIException` | `multiselect` | **`StreamlitDefaultNotInOptionsError`**. Count vs `max_selections` is `StreamlitSelectionCountExceedsMaxError` | Incomparable option types; `filter_mode=None` + `accept_new_options` still bare |
| `TypeError` | `button` | missing / non-string `label` **coerced** (`None` → `""`); unexpected kwargs still `TypeError:<param>` | |
| `TypeError` | `dataframe` | convert/Arrow leftovers → **`StreamlitDataframeConversionError`** | Unexpected kwargs on older versions still TypeError |
| `StreamlitAPIException` | `data_editor` | still bare | Unsupported type / index, duplicate columns, `_index` name, incompatible `column_config` |
| `StreamlitAPIException` | `dataframe` | convert wrap → **`StreamlitDataframeConversionError`**; invalid `on_select` membership already `StreamlitValueError` | `selection_default` while `on_select="ignore"` still bare |
| `TypeError` | `metric` | non-string `label` **coerced** (custom TypeError removed) | `from_number()` on `value`/`delta`; unexpected kwargs |
| `StreamlitAPIException` | `button` | in-form → **`StreamlitInvalidLayoutContextError`**. Invalid `type` already `StreamlitValueError` | Invalid `shortcut` / icon still other helpers |
| `StreamlitAPIException` | `date_input` | wrong types → **`StreamlitInvalidParameterTypeError`**; min > max → **`StreamlitInvalidRangeError`**; default outside range → **`ValueBelowMin` / `AboveMax`**; invalid `format` → **`StreamlitValueError`** in [#16690](https://github.com/streamlit/streamlit/pull/16690) | `min == max` remains valid |
| `StreamlitAPIException` | `logo` | invalid `size` already `StreamlitValueError` | **Any** image-load failure still re-raised as “image passed to st.logo is invalid”; `link` not http(s) still bare |
| `TypeError` | `text_input` | missing / non-string `label` **coerced** | Unexpected kwargs |
| `StreamlitAPIException` | `navigation` | still mostly bare | Empty page list, duplicate URL pathnames, multiple `default=True`, only external pages, invalid page type, invalid `expanded`. Plus last-command bleed from `pg.run()` |
| `KeyError` | `dataframe` | unchanged | Styler internals or last-command `df[col]` |
| `KeyError` | `page_link` | **fixed** → **`StreamlitPageNotFoundError`** when the default registry omits `url_pathname` | |
| `StreamlitAPIException` | `form` | nested → **`StreamlitInvalidLayoutContextError`**; dup key → **`StreamlitDuplicateElementKey`** | |
| `StreamlitAPIException` | `form_submit_button` | outside form → **`StreamlitInvalidLayoutContextError`** | Invalid `shortcut` / icon |
| `StreamlitAPIException` | `download_button` | in form → **`StreamlitInvalidLayoutContextError`** | `data` not str/bytes/file/callable still bare |

### Highest-volume remaining work (post-ship)

| Cluster | Why it still matters |
|---|---|
| Conversion / media | `st.image` `MediaFileStorageError`; `st.logo` wrapping every image failure; data_editor unsupported format |
| Page / navigation leftover | Empty nav, duplicate URL paths, nested `url_path`, `Page.run()` “cannot be called directly” |
| H. Bounds still bare | Date/datetime `min > max` and slider `min ≥ max` → `StreamlitInvalidRangeError`; slider `step=0` → `StreamlitValueError` in [#16690](https://github.com/streamlit/streamlit/pull/16690). Date/datetime still allow `min == max`. Remaining: JS datetime clamp; `time_input` / `datetime_input` step intervals |
| B. Nesting leftover | `chat_input` in form, nested dialogs, `st.bottom` in sidebar/dialog |
| C / F. Incompatible / exclusive params | Cluster C two-option conflicts shipped. Remaining: dataframe row/column/cell modes, pydeck single vs multi-object (cluster F) |
| G. Integer constraints | `max_upload_size` / `max_selections` → `StreamlitValueError` in [#16690](https://github.com/streamlit/streamlit/pull/16690). Pagination `num_pages` / `max_visible_pages` still bare (cut from that PR for size) |

---

## Finer-grained tracking (like `TypeError:<param>`)

Splitting exception **types** remains the highest-leverage tracking change.
Shipped types already turn the hottest opaque buckets into countable names.

### 1. Specific exception types

| Type | Telemetry label | Status |
|---|---|---|
| `StreamlitWidgetAlreadyInstantiatedError` | type name (uses `key`, not `parameter`, so no user-key leak) | **Shipped** |
| `StreamlitInvalidLayoutContextError` | type name only (not Localizable) | **Shipped** for button/download/menu in form, submit outside, nested forms. **Not yet** for `chat_input` in form, nested dialogs, `st.bottom` |
| `StreamlitDefaultNotInOptionsError` | type name (`value` is not `parameter`) | **Shipped** (fail-fast). `st.tabs` `default` still bare |
| `StreamlitInvalidParameterTypeError` | `StreamlitInvalidParameterTypeError:<parameter>` | **Shipped** for slider/date/time/columns/selectbox. Radio `index` / captions in [#16690](https://github.com/streamlit/streamlit/pull/16690). **Not yet** for progress, navigation page input, tabs non-strings, heading `anchor` |
| `StreamlitPageNotFoundError` | type name (`page` is not `parameter`) | **Shipped** for Page file / switch_page / page_link |
| `StreamlitMissingRequiredParameterError` | `StreamlitMissingRequiredParameterError:<parameter>` | **Shipped** for cluster A, including empty sequences such as `st.tabs([])` |
| `StreamlitIncompatibleParametersError` | `StreamlitIncompatibleParametersError:<joined uses>` | **Shipped** for the clear two-option conflicts (see cluster C). Cluster F (mutually exclusive values of one param) still bare |
| `StreamlitDataframeConversionError` | type name (no `:<kind>`) | **Shipped** |
| `StreamlitInvalidRangeError` | type name | **[#16690](https://github.com/streamlit/streamlit/pull/16690)** for inverted bounds. Slider also rejects equal min/max; date/datetime keep single-day / single-instant ranges (`min == max`) |
| `StreamlitMediaNotFoundError` | — | **Not shipped** |
| `StreamlitUnsupportedDataFormatError` | — | **Not shipped** (data_editor still bare) |

`format_uncaught_exception` suffixes Localizable exceptions that put `parameter`
in `exec_kwargs`. New types that should appear as `<Type>:<suffix>` must use
that kwarg name (or extend the helper). Do **not** put widget keys, file paths,
or free-text messages into the label.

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
| `StreamlitAPIException:reason` | **not shipped** | types were added instead of a `reason=` bridge |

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
| `st.logo` invalid image | Still wraps every inner exception as fatal APIException |
| `date_input` default outside min/max | Still raises (bare APIException) |
| Slider datetime too far from 1970 | Still raises (bare APIException) |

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

### 1. Alignment / gap / sidebar → `StreamlitValueError` (or extended)

| Classes | VerticalAlignment, HorizontalAlignment, ColumnGap, SidebarState |
|---|---|
| Why | All are “parameter ∉ allowed set”; `text_alignment` already uses `StreamlitValueError` |
| Status | **Open (P2).** AGENTS.md still points new code at the specialized alignment/gap types because they keep `element_type` in the message |

### 2. Width / Height / Size → shared dimension base

| Classes | `StreamlitInvalidWidthError`, `HeightError`, `SizeError` |
|---|---|
| Status | **Open (P1).** Introduce `StreamlitInvalidDimensionError` as a **base**; keep Width/Height/Size subclasses. Fix Size allowed-values message drift vs `validate_space_size` (`xxsmall`…`xxlarge`) |

### 3. ThemeError / ThemeOptionError / ThemeSectionError

| Status | **Open (P3)** — mostly `config_util.py`, not `st.*` |

### 4. ValueBelowMin / ValueAboveMax

| Status | Pair kept. **Adoption still open (P1):** `time_widgets` min/max/value and slider min ≥ max still bare APIException |

### 5. DuplicateElementId / Key / DuplicateWidgetID

Already unified under `DuplicateWidgetID`. Form duplicate keys now go through
`StreamlitDuplicateElementKey`. Do **not** flatten further.

### 6. PageNotFound vs MissingPageLabel

Different failure modes. **Do not merge.** Page-not-found call sites converged
in [#16637](https://github.com/streamlit/streamlit/pull/16637). Missing page
label is an alias of `StreamlitMissingRequiredParameterError`.

### 7. BidiComponent* errors

Keep specialized. Optional shared `BidiComponentError` base only. Optional
`Streamlit` prefix (`StreamlitBidiComponent…`) as part of the centralize-in-
`errors.py` naming pass — they already live in `errors.py`.

### 8. `StreamlitInvalidMaxError` vs bare positive-int patterns

| Today | Only `multiselect.max_selections` uses `StreamlitInvalidMaxError` |
|---|---|
| Bare near-duplicates | `file_uploader` / `chat` `max_upload_size`; `pagination` `num_pages` / `max_visible_pages`; `iframe` / custom component `tab_index` (allows -1) |
| Status | **Open (P0).** Expand to a small integer-constraint helper; keep `StreamlitInvalidMaxError` as the positive “max_*” facade |

---

## Recurring bare `StreamlitAPIException` clusters

Counts are approximate remaining sites after the shipped PRs.

### A. Missing required parameter / empty label — **mostly shipped**

Includes empty sequences (`st.tabs([])`). Remaining nearby empty-collection
sites (`select_slider` / `menu_button` options, `st.navigation` pages) should
use this type rather than a separate empty-sequence exception.

### B. Nesting / placement forbidden (~6 remaining)

**Shipped:** nested forms, button/download/menu in form, submit outside form.

**Still bare:** nested dialogs (`dialog_decorator` / `lib/dialog.py`),
`chat_input` in form, `st.bottom` in sidebar/dialog/event containers,
fragment container write restrictions.

Adopt `StreamlitInvalidLayoutContextError` (already the AGENTS.md type for this
class of error). Keep `StreamlitInvalidFormCallbackError` separate.

### C. Incompatible option combinations — **mostly shipped**

**Type:** `StreamlitIncompatibleParametersError(parameters, explanation=None)`.
Pass a mapping of name → value so telemetry records the specific uses (e.g.
`wrap=False+horizontal=False`), not just parameter names. Optional
`explanation` is appended when the generic "cannot be used together" message
needs more context.

**Adopted:** `wrap=False` + `horizontal=False`; `filter_mode=None` +
`accept_new_options=True`; `bind='query-params'` + `type='password'`; cache
`refresh_mode='background'` + missing/`ttl<=0` or `persist`;
`selection_default` + `on_select='ignore'`; `required=True` +
`selection_mode='multi'`; widget `on_change` + `callbacks`.

**Still bare / remaining:** mutually exclusive *values of one param* (cluster
F: dataframe row/column/cell modes, pydeck single vs multi-object);
`st.rerun(scope="fragment")` outside a fragment (one param + context, closer
to layout context). Continue adopting this type for true two-option conflicts.

### D. Type mismatches — wrong Python type, not enum (~10–15 remaining)

**Shipped:** time/date/slider value types, selectbox index, `st.columns` spec.

**Still bare / other:** progress types, navigation page input type, tabs
non-strings, heading `anchor` type, media subtitle types.

Continue adopting `StreamlitInvalidParameterTypeError` behind shared validators.

### E. Empty options / non-empty collections — **folded into A**

Empty sequences use **`StreamlitMissingRequiredParameterError`**, same as
missing / `None` / blank required params. `st.tabs([])` is adopted. Remaining
bare sites: `select_slider` options, `menu_button` options, `st.navigation`
pages.

### F. Mutual exclusivity (~6+)

**Examples:** dataframe row/column/cell mode conflicts; pydeck single vs multi-object.
(Invalid unknown modes already use `StreamlitValueError`.)

**Proposed:** `StreamlitMutuallyExclusiveValuesError(parameter, values)`.

### G. Integer / index constraints (~7+)

See `StreamlitInvalidMaxError` expansion above. Index-in-range (radio/selectbox)
may want `StreamlitIndexOutOfRangeError` instead of a “positive max” type.

### H. Bounds still bare (~6)

**Examples:** `time_widgets` min/max/value; `slider` min ≥ max.

**Proposed:** reuse `ValueBelowMin` / `ValueAboveMax`; add
`StreamlitInvalidRangeError(min_value, max_value)` for min ≥ max.

### I. URL validation (~2–4)

**Examples:** `st.logo` link validation still bare; `StreamlitInvalidURLError` already
exists for page config menu items — **reuse** it.

### J. Default not in options — **mostly shipped**

Select / multiselect defaults go through `StreamlitDefaultNotInOptionsError`.
`st.tabs` `default` is still a bare APIException.

---

## What should NOT be unified

| Keep specialized | Why |
|---|---|
| BidiComponent* | Domain-specific; low volume |
| Duplicate Id vs Key | Different user fixes; already share `DuplicateWidgetID` |
| PageNotFound vs MissingRequiredParameter | Resolve failure ≠ missing arg |
| FormCallback / ValueAssignmentNotAllowed / WidgetAlreadyInstantiated | Unique policy semantics |
| SelectionCountExceedsMax | Runtime/state narrative, not simple param validation |
| MixedNumericTypes / JSNumberBounds / NumberFormat | number_input-specific |
| InvalidColor / BadTimeString / SecretNotFound / Auth | Format / domain specific |
| InvalidColumnSpec | Structural, not enum |
| Width / Height / Size **public names** | High test / `isinstance` surface — share a base, don’t erase |
| One-off media / map / pdf / write / parser errors | Low reuse |
| Fragment parallel-write messages | Rare runtime concurrency policy |
| `JSNumberBoundsException` | Internal; already wrapped as `StreamlitJSNumberBoundsError` |
| Cache storage / hashing internals (`UnhashableTypeError`, `CacheKeyNotFoundError`, `CacheError`, `CacheStorage*`) | Not user-facing API errors |
| `SessionStorageError` / `InvalidCacheStorageContextError` | Protocol hooks for out-of-tree backends; not raised by in-tree implementations |
| Script control / runtime plumbing (`StopException`, `RerunException`, `RuntimeStoppedError`, session client errors) | Control flow, not malformed `st.*` |

---

## Priority roadmap

Ranked by remaining impact vs risk. Struck-through / **Done** items shipped in
the PRs above.

| Priority | Action | Status |
|---|---|---|
| **P0** | `StreamlitWidgetAlreadyInstantiatedError` | **Done** [#16637](https://github.com/streamlit/streamlit/pull/16637) |
| **P0** | Layout/form context type for button/download in form, submit outside, nested/dup forms | **Done** (`StreamlitInvalidLayoutContextError` + form dup → `DuplicateElementKey`) |
| **P0** | Extend `format_uncaught_exception`: missing-arg TypeError, allowlisted ImportError, Localizable `parameter` | **Done** (plus `AttributeError:<attr>`). Positional / proto / byteslike / MediaFileStorageError still open |
| **P0** | Continue `StreamlitValueError` for remaining pure enum stragglers | **Done** for the original enum sweep [#16422](https://github.com/streamlit/streamlit/pull/16422) |
| **P0** | Expand integer-constraint / `InvalidMaxError`; migrate `max_upload_size`, pagination counts | **Open** |
| **P1** | Coerce `numbers.Integral` in `st.columns`; `str()` labels/help | **Done** |
| **P1** | `page_link` KeyError → `StreamlitPageNotFoundError`; adopt that type in `Page` / `switch_page` | **Done** |
| **P1** | Default not in options | **Done** as fail-fast type (not drop + warning) |
| **P1** | `st.image` missing file: friendly type **or** placeholder + warning | **Open** |
| **P1** | Layout dimension **base class**; keep Width/Height/Size subclasses; fix Size message drift | **Open** |
| **P1** | Migrate time_widgets / slider bounds onto `ValueBelowMin` / `AboveMax` (+ `InvalidRangeError`) | **Open** |
| **P1** | Dataframe conversion wrap | **Done** (`StreamlitDataframeConversionError`) |
| **P2** | Missing-required / empty-label shared type | **Done** [#16508](https://github.com/streamlit/streamlit/pull/16508) |
| **P2** | Slider mixed int/float → coerce to float + warning; datetime clamp to JS-safe range + warning | **Open** (mixed types now typed-raise, not coerced) |
| **P2** | Fold vertical / horizontal alignment into extended ValueError + aliases | **Done** (also sidebar state and menu-item keys). `StreamlitInvalidColumnSpecError` stays — structural, not enum |
| **P2** | Mutually exclusive values + incompatible param pairs | **Partial** — incompatible pairs use `StreamlitIncompatibleParametersError`; cluster F (exclusive values of one param) still open |
| **P2** | `st.logo`: don’t wrap every image failure as fatal; skip + warning; reuse `InvalidURLError` for `link` | **Open** |
| **P2** | Remaining `StreamlitInvalidLayoutContextError` sites (`chat_input`, dialogs, `st.bottom`) | **Open** |
| **P2** | Centralize user-facing custom exceptions into `errors.py` + `Streamlit` prefix (chart types first, then cache / marshall / message-size) | **Open** — see [Custom exceptions to centralize](#custom-exceptions-to-centralize-in-errorspy) |
| **P3** | Empty-collection adoption beyond `st.tabs`; date_input clamp-out-of-range like slider | **Open** (use `StreamlitMissingRequiredParameterError` for empty sequences) |
| **P3** | ThemeError ∪ ThemeOptionError | **Open** |
| **P3** | Prefix aliases for `DuplicateWidgetID` / `UnserializableSessionStateError` / Bidi* | **Partial** — unused `CustomComponentError`, `DeprecationError`, `NoStaticFiles`, `BadDurationStringError` deleted; `StreamlitModuleNotFoundError` is a `StreamlitAPIWarning` alias |
| **Defer** | Merging BelowMin∪AboveMax; flattening Bidi; erasing Width/Height/Size names; auto-promoting `st.button` in forms | Unchanged |

---

## Backwards-compatibility playbook

Pattern in `errors.py`:

```python
# Deprecated aliases kept only for backward compatibility.
StreamlitInvalidPageLayoutError = (  # Replaced: StreamlitValueError.
    StreamlitValueError
)
StreamlitMissingPageLabelError = (  # Replaced: StreamlitMissingRequiredParameterError.
    StreamlitMissingRequiredParameterError
)
```

Guidelines for future folds:

1. Prefer **subclass or alias** over deleting a public exception name.
2. Preserve `pytest.raises(OldName)` and external `isinstance` when practical.
   Identity aliases make `except OldName` match *every* instance of the shared
   type — document that, and do not construct the alias.
3. Prefer message-stable migrations; use optional kwargs (`detail=`) when richer
   prose is needed. `LocalizableStreamlitException` still runs `str.format`, so
   literal braces in interpolated text must be escaped or passed as kwargs.
4. Convert at **central validators** first (`layout_utils`, `policies`,
   `options_selector_utils`, `maybe_raise_label_warnings`) for maximum leverage.
5. Document new shared types in `lib/streamlit/AGENTS.md` Exception handling when
   they become the recommended default. Do not raise the deprecated aliases.

---

## Remaining constructor sketches

Shipped constructors are in `errors.py` (`StreamlitMissingRequiredParameterError`,
`StreamlitIncompatibleParametersError`,
`StreamlitInvalidParameterTypeError`, `StreamlitWidgetAlreadyInstantiatedError`,
`StreamlitDefaultNotInOptionsError`, `StreamlitInvalidLayoutContextError`,
`StreamlitDataframeConversionError`). Sketches below are **not** in tree yet.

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


class StreamlitInvalidRangeError(LocalizableStreamlitException):
    def __init__(
        self,
        min_value: object,
        max_value: object,
        *,
        parameter_min: str = "min_value",
        parameter_max: str = "max_value",
    ) -> None: ...


class StreamlitMutuallyExclusiveValuesError(LocalizableStreamlitException):
    def __init__(self, parameter: str, values: Collection[str]) -> None: ...
```

If a new Localizable type should appear in telemetry as `<Type>:<suffix>`, put
the suffix in `exec_kwargs["parameter"]` (or extend `format_uncaught_exception`).

---

## Recommended next slices (implementation-sized)

Telemetry-first slices 1–7 from the pre-merge version of this doc are done
except image-missing-file behavior. Next, in roughly this order:

1. **Integer constraints:** helper + migrate `max_upload_size` (file_uploader +
   chat) and pagination page counts; leave `tab_index` (-1 allowed) as a
   documented special case.
2. **Bounds adoption:** replace bare min/max/value raises in `time_widgets.py`
   and remaining slider cases (`min ≥ max`) with `ValueBelowMin` /
   `ValueAboveMax` / `InvalidRangeError`.
3. **Layout dimension base:** add base class under Width/Height/Size without
   changing call-site exception names; fix Size allowed-values message.
4. **Remaining context:** `StreamlitInvalidLayoutContextError` for `chat_input`
   in form, nested dialogs, `st.bottom` placement.
5. **Logo / media:** reuse `StreamlitInvalidURLError` for `st.logo(link=)`;
   stop wrapping every logo image failure as fatal; decide image-missing-file
   (dedicated type vs placeholder + warning).
6. **Centralize custom exceptions:** move chart types into `errors.py` (rename
   chart `StreamlitInvalidColorError`); then cache user-facing types,
   `MarshallComponentException` (drop the unused `BaseCustomComponent` copy),
   message/widget-state size errors. Prefix + alias. `NoStaticFiles` is still
   unused if a cleanup pass remains.
7. **Optional tracking:** `TypeError:positional` / `TypeError:byteslike` /
   `MediaFileStorageError:open` in `format_uncaught_exception`.
8. **Finish adoption** of empty collections onto
   `StreamlitMissingRequiredParameterError` (and cluster F exclusive values)
   if those stay noisy in post-migration telemetry.

---

## Follow-ups deferred from the sub-1,000-line adoption slice (2026-08-28)

A full scan of the remaining direct `raise StreamlitAPIException(...)` sites
found additional good matches for types that already exist in `errors.py`.
They were intentionally left out of the current implementation to keep its
review surface below 1,000 changed lines. Recommended follow-up groups:

| Existing error type | Candidate call sites | Notes |
| --- | --- | --- |
| `StreamlitInvalidParameterTypeError` | Components v2 `css` / `js`; built-in chart `x`; `write_stream`; PDF `data`; connection class; color-picker value type | Straight Python-type mismatches. Keep the parameter name and concrete provided type in `exec_kwargs`. |
| `StreamlitValueError` / `StreamlitDefaultNotInOptionsError` | Selectbox defaults; shortcut syntax; built-in chart size; Vega selection names; color-picker hex syntax | Invalid values of otherwise valid types. Index-like defaults should use `StreamlitDefaultNotInOptionsError`; the others should use `StreamlitValueError`. Page path and dynamic range validation are intentionally excluded; see the one-off decisions below. |
| `StreamlitMissingRequiredParameterError` | SQL connection parameters; `st.pyplot(fig)`; empty Vega spec | Only use this when the parameter is truly required in the active mode. |
| `StreamlitIncompatibleParametersError` | Multiple pill defaults plus single-selection mode; Vega `on_select` without spec selections; `lazy=True` with Styler, MultiIndex columns, or `on_select`; mutually exclusive dataframe and PyDeck selection modes | These are valid parameters that become invalid only in combination. |
| Existing domain-specific types | Theme font configuration | Reuse `StreamlitInvalidThemeOptionError`. Parallel-fragment thread-safety restrictions are intentionally excluded; see the one-off decisions below. |

Review of the slice also identified several validations that should deliberately
remain bespoke `StreamlitAPIException` messages rather than being migrated:

- incomparable select options are a behavioral comparability failure, not a
  Python-type mismatch;
- parallel-fragment thread-safety restrictions are execution-policy failures,
  not layout placement errors;
- generated element-ID prefixes are an internal key-reservation policy, while an
  explicitly empty key is still an invalid value (`StreamlitValueError`);
- `st.Page` rejects nested URL paths, null bytes, and UNC/network paths for three
  distinct path-policy reasons. These remain one-off errors. An empty URL path
  for a non-default page is different: it represents the missing required path
  in that mode and uses `StreamlitMissingRequiredParameterError`.
- navigation-wide uniqueness/default policies, missing CCv2 `asset_dir`
  configuration, image-link cardinality, button-click state shape, shortcut
  chord policies, media start/end combinations, unsupported audio-array rank,
  and chart-data float conversion are distinct one-off contracts rather than
  reusable typed-error clusters;
- progress values outside the accepted integer (`0..100`) or float (`0.0..1.0`)
  ranges; feedback defaults and radio/selectbox indices outside dynamically
  sized option ranges; pagination defaults outside `1..num_pages`; and slider
  date/time bounds outside the JavaScript-safe interval; and `time_input` /
  `datetime_input` steps outside their respective 1-second or 60-second through
  23-hour intervals should remain one-off errors until a reusable
  parameter-aware out-of-range exception can carry the actual value plus minimum
  and maximum. Introducing that new type is outside this slice.

Some remaining bare raises should stay generic unless a future telemetry cluster
justifies a dedicated type: serialization and file-loading failures, unsupported
dataframe/media shapes, connection/environment failures, immutable state-policy
errors, and defensive internal invariants. These describe operation failures or
one-off policies rather than a reusable parameter contract.

---

## Related files

- `lib/streamlit/errors.py` — exception definitions + deprecated aliases
- `lib/streamlit/AGENTS.md` — Exception handling guidance for new code
- `lib/streamlit/runtime/metrics_util.py` — `format_uncaught_exception`
- `lib/streamlit/runtime/state/session_state.py` — `StreamlitWidgetAlreadyInstantiatedError`
- `lib/streamlit/string_util.py` — `to_str` / `to_help_str`
- `lib/streamlit/elements/lib/layout_utils.py` — width/height/size/alignment validators
- `lib/streamlit/elements/lib/policies.py` — `maybe_raise_label_warnings`, form callback / session-state rules
- `lib/streamlit/elements/lib/options_selector_utils.py` — `StreamlitDefaultNotInOptionsError`
- `lib/streamlit/elements/form.py` / `widgets/button.py` — layout-context + `page_link`
- `lib/streamlit/navigation/page.py` / `commands/execution_control.py` — page not found / missing title
- `lib/streamlit/dataframe_util.py` — `StreamlitDataframeConversionError`
- `lib/streamlit/elements/lib/image_utils.py` / `memory_media_file_storage.py` — image open failures
- `lib/streamlit/elements/lib/built_in_chart_utils.py` — chart column/color exceptions (not yet in `errors.py`)
- `lib/streamlit/runtime/caching/cache_errors.py` / `hashing.py` — cache user-facing exceptions
- `lib/streamlit/components/v1/custom_component.py` / `components/types/base_custom_component.py` — live vs unused-duplicate `MarshallComponentException`
- `lib/streamlit/runtime/runtime_util.py` — `MessageSizeError` / `WidgetStateSizeError`
- `lib/streamlit/runtime/session_manager.py` — `SessionStorageError` (protocol; not raised in-tree)
- `lib/streamlit/runtime/caching/storage/cache_storage_protocol.py` — `InvalidCacheStorageContextError` (protocol; not raised in-tree)

## Cut from [#16690](https://github.com/streamlit/streamlit/pull/16690) (size)

That PR adopts typed public-API errors (`StreamlitInvalidRangeError`, protocol-aware `StreamlitInvalidURLError`, `BidiComponentError`, folding `StreamlitInvalidMaxError` into `StreamlitValueError`). To stay under 1k LOC, these follow-ups were left out:

**Production (defer to a later PR):**

- `st.pagination` `num_pages` / `max_visible_pages` → `StreamlitValueError` (still bare `StreamlitAPIException`)
- `App.run(config=)` mapping type → `StreamlitInvalidParameterTypeError` (Starlette; internal, not `st.*`)
- Thread `parameter=` through `image_to_url` / `_verify_np_shape` so `page_icon` and chat `avatar` surface typed image errors instead of wrapping them
- Accept `numbers.Integral` (numpy integers) for `max_selections` / `max_upload_size`. Python `bool` is still rejected; numpy integers are not accepted, matching pre-PR `isinstance(..., int)` behavior

**Tests trimmed (behavior is still covered more thinly):**

- `StreamlitInvalidURLError` protocol-list formatting matrix (`ftp`, single protocol, two-protocol “or”)
- Numpy-integer `max_selections` / `max_upload_size` acceptance tests (not applicable until Integral lands)
- Radio `captions` non-string type test
- Duplicate mixed-separator `datetime_input` format case (still tested on `date_input`)
- Extra exact-message asserts on date `format` / audio numpy-rank (exception type still asserted)

[#16690](https://github.com/streamlit/streamlit/pull/16690) keeps one `StreamlitInvalidRangeError` message (`min_value` must be less than `max_value`) with no `allow_equal` flag. `st.slider` still rejects equal bounds; `st.date_input` / `st.datetime_input` still allow `min == max`.

## Related PRs

- [#16422](https://github.com/streamlit/streamlit/pull/16422) — Consolidate invalid-value API exceptions to `StreamlitValueError`
- [#16637](https://github.com/streamlit/streamlit/pull/16637) — Typed API exceptions for telemetry + label/help coercion
- [#16508](https://github.com/streamlit/streamlit/pull/16508) — `StreamlitMissingRequiredParameterError`
- [#16690](https://github.com/streamlit/streamlit/pull/16690) — Adopt specific Streamlit API errors (`StreamlitInvalidRangeError`, URL protocols, `BidiComponentError`; see cuts above)
