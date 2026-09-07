# P0.3 — Chat input empty string + ChatInputValue repr

Wave 0 compatibility row from
[2026-07-22-app-testing-fixes.md](https://github.com/streamlit/streamlit/wiki/2026-07-22-app-testing-fixes).

## Bug summary

1. `AppTest` `ChatInput.value` uses `if self._value:`, so `set_value("")`
   before `.run()` returns `None`. The widget state already sends `""` (it
   checks `is not None`), so the app receives empty text after `.run()`.
2. `ChatInputValue` is a dataclass whose generated `repr` always reads
   `.audio`. When `accept_file=True` and `accept_audio=False`,
   `__getattribute__` raises `AttributeError`. Pytest failure formatting
   and `print` blow up.

## Root cause

- Falsy-string check on `ChatInput.value` (`""` is falsy).
- Dataclass `repr` does not honor `_include_files` / `_include_audio`.

## Files

- `lib/streamlit/testing/v1/element_tree.py` — `ChatInput.value`
- `lib/streamlit/elements/widgets/chat.py` — `ChatInputValue.__repr__`
- `lib/tests/streamlit/testing/element_tree_test.py` — AppTest regressions
- `lib/tests/streamlit/elements/chat_test.py` — repr unit cases

## Implementation

- `ChatInput.value`: `if self._value is not None`.
- `ChatInputValue.__repr__`: include `text` always; `files` / `audio` only
  when those flags are set. No new click/upload APIs (those are P3.4).

## Tests

- `set_value("")` pre-run is `""`.
- After `accept_file=True` text submit, `repr(value)` does not raise and
  does not mention `audio`.
- Parametrized `ChatInputValue` repr for the four include-flag combinations.

## QA

Skip Phase 4 browser QA. This is AppTest / dataclass repr, not a UI change.

## Verification

```bash
uv run pytest lib/tests/streamlit/testing/element_tree_test.py lib/tests/streamlit/elements/chat_test.py
```
