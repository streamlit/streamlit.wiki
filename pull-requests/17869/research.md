# Agent value schemas: research notes

This is the research behind `specs/2026-11-04-agent-value-schema/product-spec.md`. It was collected on 2026-11-04 against `develop`, #17717 (server-side widget constraints spec), and #17782 (Phase 1 implementation).

## JSON Schema keyword support in LLM tool APIs

The facts come from official docs. "Strict" means the provider's constrained-decoding mode.

| Keyword | OpenAI strict | Anthropic strict | Gemini | MCP elicitation |
| --- | --- | --- | --- | --- |
| `minimum` / `maximum` | yes | rejected (400) | yes | yes |
| `minLength` / `maxLength` | unclear | rejected (400) | silently stripped | yes |
| `pattern` | yes | simple regex only | not documented | no |
| `format` | date-time, time, date, duration, email, hostname, ipv4, ipv6, uuid | same, plus uri | date-time, date, time | email, uri, date, date-time |
| `minItems` / `maxItems` | yes | `minItems` 0 or 1 only, no `maxItems` | yes | yes (multi-select) |
| `uniqueItems` | not documented | no | stripped | no |
| `enum` | yes, up to 1,000 values | primitives | strings and numbers | strings |
| `prefixItems` | not documented | not documented | yes | no |
| `writeOnly` | not documented | not documented | not documented | no |

What follows for the spec:

- v1's `maxItems` already fails Anthropic strict mode.
- Every provider's SDK transforms schemas before using them strictly; Anthropic's `transform_schema()` moves unsupported constraints into `description`.
- So Streamlit should emit standard 2020-12 keywords and not shape them for any one provider.

Sources:

- https://developers.openai.com/api/docs/guides/structured-outputs
- https://platform.claude.com/docs/en/build-with-claude/structured-outputs
- https://aistudio.google.com/docs/structured-output
- https://modelcontextprotocol.io/specification/2026-07-28/client/elicitation

## Formats for times without an offset

- RFC 3339 `full-time` and `date-time` require an offset, so JSON Schema `time` and `date-time` do too. With a format checker on, python-jsonschema refuses `"10:30:00"` for `time`.
- The OpenAPI Format Registry (https://spec.openapis.org/registry/format/) defines `time-local` and `date-time-local` as "RFC3339 ... without the timezone component".
  - RFC 3339 `partial-time` still requires seconds.
  - No LLM provider lists these formats.
- Pydantic 2 emits `format: time` and `format: date-time` even for naive values.
- Gradio describes its DateTime component as a plain string with a prose description.

## Prior art

- **Gradio `api_info`:**
  - Dropdown, Radio, and CheckboxGroup emit `enum` or `items.enum`.
  - Slider puts its bounds in a prose `description`, and Number emits `type` only.
  - Dataframe emits the Pydantic schema of `{headers, data, metadata}`.
- **Pydantic:** `ge`/`le` map to `minimum`/`maximum`, `max_length` to `maxLength` or `maxItems`, `Literal` to `enum`, `tuple` to `prefixItems`, and `X | None` to `anyOf` with null.

## Server behavior per widget

The "Today" column describes `develop`. #17782 turns each silent fix into a refusal.

| Widget | `value_schema` today | Constraint in `props` | Today | With #17782 |
| --- | --- | --- | --- | --- |
| `number_input` | integer / number | `min_value`, `max_value` (only when the author set them) | out of range → reset to default; fraction → truncated | `out_of_range`, `malformed` |
| `slider` | integer / number / date / string, or a range | resolved bounds | out of range → reset to default | `out_of_range`, `bad_shape` |
| `text_input`, `text_area`, `chat_input` | string | `max_chars` | truncated | `too_long` (counts UTF-16 units) |
| `multiselect` | array of string | `max_selections` | raises after the callback fires | `too_many_items` |
| `feedback` | integer | the type of `options` | outside 0..n-1 → reset to default | `not_an_option` |
| `pagination` | integer | `num_pages` | outside 1..num_pages → reset to default | `out_of_range` |
| `color_picker` | string | none | adds a missing `#`, else reset to default | `malformed` (`#rgb` or `#rrggbb`) |
| `date_input`, `datetime_input`, `time_input` | date / string | resolved bounds | unparseable or out of range → reset to default | `out_of_range`, `malformed` |

Limits on the keyword candidates:

- `step` is enforced by neither side.
- `validate` and the `type=` email and URL checks stay browser-only (ReDoS).
- A multiselect may legitimately repeat a label.

## Dataframe selections

- **Wire format.** The value is a `string_value` holding the JSON `{"selection": {"rows": [int], "columns": [str], "cells": [[int, str]]}}`. The deserializer only fills in missing keys and auto-selects row 0 in `single-row-required` mode.
- **Validation.** `_validate_selection_state` checks programmatic selections only, and it filters bad entries out rather than refusing them.
- **What the frontend sends** (`useWidgetState.ts`):
  - Rows are original positions, sorted ascending.
  - Columns are raw column names, with `_index` for index columns, which cannot be selected.
  - Cells are the current range, expanded cell by cell and skipping index columns.
  - Blending is additive (`DataFrame.tsx`), so rows, columns, and cells combine.
- **How `data.columns` reports names.** It lists the Arrow schema's names, including `__index_level_0__` for an unnamed pandas index, which never appears in a selection.
- **Chart selections.** Their shapes are library-specific:

  | Library | Selection state |
  | --- | --- |
  | Vega-Lite | `{selection: {<param>: …}}` |
  | Plotly | `{points, point_indices, box, lasso}` |
  | Deck.gl | `{indices, objects}` per layer |
  | ECharts | `{selected, areas}` |

  None of them is validated on the server.

## Python validation

- `jsonschema` reaches Streamlit only through Altair, whose floor is `jsonschema>=3.0`; 2020-12 support is complete only from 4.18.
- Locked versions pull in `referencing` and `rpds-py`, which is a Rust extension.
- Importing it costs about 50 ms warm.
- Its messages quote the instance, as in `'x' is too long`.
- `fastjsonschema` supports only drafts 04 to 07.
- Tests already use `jsonschema`'s Draft 2020-12 validator for the OpenAPI document (`openapi_validation.py`).
