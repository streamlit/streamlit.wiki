# PR #16707 migration notes

Follow-up to #16690 / #16702. Inventory and type catalog:
[2026-08-08-optimizing-exception-handling.md](https://issues.streamlit.app/agent_wiki_explorer?file=references/2026-08-08-optimizing-exception-handling.md).

## High-priority native leaks

| Site | Was | Now |
|---|---|---|
| `st.json(expanded=…)` | `TypeError` | `StreamlitInvalidParameterTypeError` |
| `st.metric` `value` / `delta` | `TypeError` from `from_number` | `StreamlitInvalidParameterTypeError` (wrapper only) |
| `st.video` subtitles — wrong type | `TypeError` | `StreamlitInvalidParameterTypeError` |
| `st.video` subtitles — bad format | `ValueError` | `StreamlitValueError` |
| `st.video` subtitles — missing file / UTF-8 | `ValueError` | `StreamlitAPIException` (`subtitle-file-not-found`, `subtitle-invalid-utf8`) |
| `st.video` subtitle wrapper | native-only `except` | wraps Streamlit types and keeps the track label |
| Image numpy clamp | `RuntimeError` | `StreamlitAPIException` (`image-out-of-range`) |
| Audio/video invalid binary | `RuntimeError` | `StreamlitInvalidParameterTypeError` |
| Dataframe unsupported format / single-column | `ValueError` | `StreamlitDataframeConversionError` |
| Unregistered CCv2 component | `ValueError` | `StreamlitAPIException` (`bidi-component-not-registered`) |
| `label_visibility` / `accept_file` proto helpers | `ValueError` | `StreamlitValueError` |

Remaining `StreamlitAPIException` sites now pass a kebab-case `error_id`. The inventory test fails if any production constructor omits it.

## Cut for size (follow-up)

Deferred so the PR stays under 1k LOC. Details:
[Cut from #16707](https://issues.streamlit.app/agent_wiki_explorer?file=references/2026-08-08-optimizing-exception-handling.md).

- Internal control-flow / protocol exception class docstrings
- Pagination `num_pages` / `max_visible_pages` type vs value split (tagged
  `pagination-invalid-num-pages` / `pagination-invalid-max-visible-pages`
  instead)
- `detail=f"Got {…!r}."` on `label_visibility` / `accept_file`

## Left native on purpose

- `st.connection` missing extra: `ModuleNotFoundError` (re-raised)
- `st.pyplot` missing matplotlib: `ImportError`
- No new `StreamlitMissingDependencyError`
- No resurrected `StreamlitModuleNotFoundError`
- Unregistered CCv2 does not use `BidiComponentError` (that base is not raised today)
- Image clamp does not use `StreamlitValueError` (out-of-range array data, not a discrete parameter)
