# AppTest P0.1 implementation plan

## Queue

- **ID:** P0.1
- **Wave:** 0 (compatibility / fail-open)
- **Finding:** F1
- **Est. LOC:** < 150

## Root cause

`parse_tree_from_messages` dispatches markdown, heading, alert, and slider
by subtype enum. Known values get typed wrappers. Every other value hits
`else: raise ValueError(...)`.

That breaks the “any app must `.run()`” bar the moment a new subtype ships
(or a test injects one). Today `Markdown.Type.CODE` (proto enum 3, unused by
production commands) already exists and raises `ValueError: Unknown markdown
type 3`. Heading tags other than `h1`/`h2`/`h3`, `Alert.Format.UNUSED`, and
`Slider.Type.UNSPECIFIED` do the same.

Unknown *element* oneofs already fall through to `UnknownElement`. Subtype
`else` branches do not.

## Smallest production change

In `lib/streamlit/testing/v1/element_tree.py`, replace the four
`raise ValueError` subtype fallbacks with `UnknownElement(elt, root=root)`.

Keep today’s dispatch:

- markdown: NATIVE / CAPTION / LATEX / DIVIDER
- heading: h1 / h2 / h3
- alert: ERROR / INFO / SUCCESS / WARNING
- slider: SLIDER / SELECT_SLIDER

Do **not** wrap unknown subtypes as the nearest typed class. `UnknownElement`
is the documented fail-open path. Passing the outer `Element` proto (`elt`)
matches the existing unknown-oneof fallback (`type` is the oneof name:
`markdown`, `heading`, `alert`, `slider`).

Neighbor: the `else: new_node = UnknownElement(elt, root=root)` branch at the
end of the element-type switch.

## Files to change

- `lib/streamlit/testing/v1/element_tree.py` — four `else` branches
- `lib/tests/streamlit/testing/element_tree_test.py` — inject forged
  `ForwardMsg`s into `parse_tree_from_messages`

No `app_test.py`, `errors.py`, or `chat.py`.

## Tests (fail first, then fix)

Add a parametrized regression that builds a `ForwardMsg` with
`metadata.delta_path = [0, 0]` and a `new_element`:

1. `Markdown.Type.CODE` — parse returns `UnknownElement`, `.value` is body
2. heading `tag="h4"` — same, `.value` is body
3. `Alert.Format.UNUSED` — same, `.value` is body
4. `Slider.Type.UNSPECIFIED` — same, `.type == "slider"`

Assert `parse_tree_from_messages` does not raise.

Existing AppTest tests already lock NATIVE/CAPTION/LATEX/DIVIDER and
title/header/subheader / alerts / slider vs select_slider. Do not re-cover
those here.

## Must not include

- P0.2 fail-loud `set_value` / `click` on `UnknownElement`
- P0.5 full proto-variant smoke script
- New public collections (`at.space`, `at.pagination`, …)
- Semantic queries, snapshot, click APIs on charts/dialogs
- Checkbox style fallback (already fail-open to `Checkbox`)

## LOC / split

~40 production + ~80 test. Under 800; no split.

## Verification

```bash
uv run pytest lib/tests/streamlit/testing/
uv run pytest lib/tests/streamlit/elements/datetime_input_test.py
make check
```

No Playwright e2e. No `/qa-testing-feature`.
