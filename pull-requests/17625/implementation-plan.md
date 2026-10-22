# AppTest P5.1 — typed `label=` / `text=` on existing collections (slice 1)

- Queue ID: **P5.1** (Wave 5), product spec §3 "Add typed semantic AppTest queries".
- Wiki row: "Keyword-only filters on `WidgetList` / `ElementList`. Strict: 0 or 2+
  matches raise `AppTestError` (or `AppTestLookupError` if you add it). Start with
  `button` + `text_input` + `markdown`." Est. LOC: split.
- Gating: Wave 0–1 are all Implemented; P4.3 merged (#17611), so Wave 5 may start.

## Gap today

`ElementList.__call__(key)` is the only lookup on typed collections. It returns
the first element with that user key and raises `KeyError`. Tests that want
"the Save button" must index (`at.button[1]`) or add a key to the app. Indexes
silently select a different element after an app edit.

## Change

`ElementList.__call__` (shared by `WidgetList`, so every `at.<widget>` and
`Block.<widget>` collection):

```python
def __call__(
    self,
    key: str | None = None,
    *,
    label: str | re.Pattern[str] | None = None,
    text: str | re.Pattern[str] | None = None,
    exact: bool = True,
) -> El_co: ...
```

- Key only (positional or keyword): unchanged — first match, `KeyError`.
- `label=` and/or `text=` (optionally with `key=`): all filters must match; exactly
  one element must match. Zero or 2+ matches raise a new public
  `AppTestLookupError(AppTestError)` that names the query and lists the candidate
  labels/texts (zero matches) or the matching keys (2+ matches).
- No key, label, or text: `TypeError`.
- Matching follows Testing Library / Playwright: whitespace is normalized
  (runs collapsed, ends trimmed) on both sides; `exact=True` is equality;
  `exact=False` is a case-insensitive substring; a compiled regex uses
  `search` and ignores `exact`.
- "Only where meaningful": module-level type sets decide which node types support
  each filter. Slice 1: `label=` on `button` (incl. form submit) and
  `text_input`; `text=` on `markdown`. Other types raise `AppTestError` naming the
  supported types. `label` reads the proto `label`; `text` reads `Markdown.value`
  (the body).
- Return type stays `El_co`, so `at.button(label="Save")` is a `Button`.

Neighbor to copy: `Block.get_by_key` (strict unique lookup, `AppTestError` on
ambiguity) and the existing `ElementList.__call__`.

## Files

- `lib/streamlit/testing/v1/errors.py`: add `AppTestLookupError`.
- `lib/streamlit/testing/v1/__init__.py`: export it.
- `lib/streamlit/testing/v1/element_tree.py`: `ElementList.__call__` + private
  helpers.
- `lib/streamlit/testing/v1/app_test.py`: `button` / `text_input` / `markdown`
  docstrings mention the new lookups.
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/testing.md`:
  one short paragraph in the existing lookup section.
- `lib/tests/streamlit/testing/element_tree_test.py`: regression tests.

## Tests (write first, see them fail)

- Button by exact label; form submit button by label; scoped to a container.
- Text input by label, then `set_value(...).run()` round-trip.
- Markdown by exact text with whitespace normalization; regex; `exact=False`
  case-insensitive substring.
- Strictness: zero matches → `AppTestLookupError` listing candidates; two
  matches → `AppTestLookupError`; `key=` + `label=` disambiguates.
- Unsupported: `at.checkbox(label=...)`, `at.markdown(label=...)` raise
  `AppTestError` (not lookup error) naming supported types.
- `at.button()` with no arguments raises `TypeError`; key-only lookup still
  raises `KeyError` (existing test).

## Not in this PR

- `label=` on other widgets, `text=` on other text elements, `label=` on blocks
  (expander/tab/status/popover) → new follow-up row **P5.1b**.
- Universal `get_by_label` / `get_by_text` (P5.2), `snapshot()` (P5.3), the
  capability registry (P5.4). Lookup errors do not embed a semantic tree yet.
- No change to `get_by_key` or key-only `__call__` error types.

## Size

~120 production lines, ~220 test lines, ~20 docs lines. Well under 800.

## Verification

```bash
uv run pytest lib/tests/streamlit/testing/
uv run pytest lib/tests/streamlit/elements/datetime_input_test.py
make check
```
