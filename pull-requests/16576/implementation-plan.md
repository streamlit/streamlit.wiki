# Implementation plan: recommend `st.table` for description and key-value lists

## Requirements summary

- Update the bundled developing-with-Streamlit data-display reference so agents recognize `st.table` as a great fit for description lists and other compact key-value displays.
- Keep the change documentation-only and narrowly scoped to the bundled data-display guidance, the opening `st.table` API docstring description, and the existing Pandas Styler limitation paragraph in the `st.dataframe` docstring.
- Ground the recommendation in the behavior described in [issue #13185](https://github.com/streamlit/streamlit/issues/13185), [issue comment 4064238463](https://github.com/streamlit/streamlit/issues/13185#issuecomment-4064238463), and the current `st.table` docstring.
- Include a concise, runnable example aligned with the docstring: pass a dictionary, use Markdown-capable labels/values, and use `border="horizontal"` plus `width="content"` for a compact description-list presentation.
- Preserve current advice that `st.table` is intended for small, static data, while `st.dataframe` and `st.data_editor` remain the choices for interactive exploration and editing.
- Improve the opening `st.table` docstring comparison so it explicitly presents description lists and key-value data alongside confusion matrices and leaderboards as strong use cases, without changing the API or runtime behavior.
- Clarify that `st.table` provides more extensive Pandas Styler support than `st.dataframe`, while keeping `st.table` framed as a small, static display and retaining `column_config` as the `st.dataframe` recommendation.

## Research findings and existing patterns

### Source behavior and rationale

- Issue #13185 originally considered either optimizing `st.table` or adding a dedicated description-list element. The issue notes that `st.table` already supports Markdown, horizontal borders, hidden headers/indexes, and content sizing.
- Comment 4064238463 documents the adopted `st.table` pattern: dictionary input, Markdown and Material icons in cells, `border="horizontal"`, and `width="content"`. It also notes that Streamlit 1.56 automatically hides the index and headers based on the input data, with explicit `hide_index` and `hide_header` overrides available.
- `lib/streamlit/elements/table.py` confirms that behavior:
  - `KEY_VALUE_DICT` is among the formats whose header is auto-hidden.
  - A default range index is auto-hidden.
  - The `st.table` docstring's fourth example is a Markdown-rich key-value display using the same horizontal-border and content-width pattern from the issue comment.
- `lib/streamlit/elements/arrow.py` already documents the subset of Pandas Styler features supported by `st.dataframe` and the precedence of column configuration. Because column configuration cannot replace arbitrary Styler CSS or captions, this paragraph should distinguish its available alternatives from the more extensive static-table fallback to `st.table`.
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/api-reference.md` already describes `st.table` as appropriate for “key-value summaries,” so it does not need another change for this request.

### Bundled reference style

- `data-display.md` currently has a “Choosing the right data widget” table. Its `st.table` row mentions small static datasets, Markdown formatting, and Pandas Styler support, but omits description/key-value lists.
- Neighboring bundled references use short prescriptive statements beginning with “Use” or “Prefer,” followed immediately by a compact runnable Python example.
- `references/markdown.md` already demonstrates that `st.table` dictionary keys and values can contain Markdown. The data-display addition should complement that section by explaining the use case and presentation choices, rather than re-explaining Markdown syntax.
- Reference sections use sentence-case headings, fenced `python` blocks, Material Symbols where icons add meaning, and modern width parameters rather than deprecated `use_container_width`.

## Exact files to modify

1. `lib/streamlit/.agents/skills/developing-with-streamlit/references/data-display.md`
   - Do not modify `references/api-reference.md` or `references/markdown.md`; both already contain compatible supporting guidance.
2. `lib/streamlit/elements/table.py`
   - Modify only the introductory prose in the `st.table` docstring.
   - Do not change the function signature, parameters, examples, implementation, or behavior.
3. `lib/streamlit/elements/arrow.py`
   - Modify only the existing Pandas Styler limitation paragraph in the `st.dataframe` docstring.
   - Do not change other docstring prose, the function signature, examples, implementation, or behavior.

## Ordered implementation steps

1. In “Choosing the right data widget,” expand the `st.table` row so its use cases explicitly include description/key-value lists alongside small static datasets, Markdown formatting, and Pandas Styler support.
2. Immediately after the widget-choice guidance, add a short sentence or focused subsection that says `st.table` is a great fit for description lists and compact key-value summaries.
3. Explain the relevant default behavior precisely: a mapping of keys to scalar values becomes a key-value shape with keys as row labels and an auto-hidden generated header, while a dict of lists remains a columnar table with headers. Mention `hide_index` and `hide_header` as overrides rather than setting them redundantly in the example.
4. Add a compact example adapted from the current docstring. Use a few stable metadata fields such as Project, Repository, and License; retain Material icons and Markdown in the cells; and pass `border="horizontal"` and `width="content"`. A shortened adaptation avoids duplicating the entire docstring and avoids time-sensitive sample values such as a Streamlit version number.
5. Add `st.table` to the file's “References” list, linking to its public API documentation, because the file will now give command-specific usage guidance.
6. In the opening `st.table` docstring paragraph, retain the contrast—`st.dataframe` for larger datasets and interactive exploration, `st.table` for small static styled displays when interactive features such as sorting are unnecessary—while adding description lists and other key-value data to the existing confusion-matrix and leaderboard examples. Do not claim that `st.table` cannot scroll because fixed dimensions enable scrolling. State concisely that `st.table` supports Markdown and more extensive Pandas Styler functionality.
7. In the existing `st.dataframe` Pandas Styler limitation paragraph, retain the supported/unsupported-feature explanation and `column_config` precedence guidance. Add a concise recommendation to use `st.table` when a small static table needs more extensive Pandas Styler support, and describe column configuration as an alternative for `st.dataframe` only where it offers the needed formatting or display option.
8. In `data-display.md`, scope the “use `column_config` for value formatting” and “Styler for coloring” guidance explicitly to `st.dataframe` and `st.data_editor`. Add that `st.table` has no `column_config` parameter and can use Pandas Styler for more extensive formatting and styling in small static tables.
9. Review the resulting diff against `origin/develop` and confirm that implementation changes are limited to `data-display.md`, the opening `st.table` docstring prose in `table.py`, and the existing Styler paragraph in the `st.dataframe` docstring in `arrow.py`.

## Decisions and tradeoffs

- **Dedicated guidance plus the chooser row:** Updating the chooser row makes the recommendation discoverable during API selection; a short example makes it actionable. This is slightly more text than changing one table cell, but it is still a small, self-contained documentation update.
- **Adapt rather than copy the full docstring:** Preserve the defining pattern (`dict`, Markdown, horizontal borders, content width) while keeping the bundled reference concise and avoiding a stale version badge.
- **Rely on automatic hiding:** Omitting explicit `hide_index` and `hide_header` teaches the current default and keeps the example simpler. Mention the behavior in prose so the resulting headerless shape is not surprising.
- **Use both “description list” and “key-value”:** “Description list” matches the requested UI concept, while “key-value” is the more immediately recognizable Python/data term and matches existing Streamlit documentation.
- **Docstring prose only in Python:** Updating `table.py` makes the public API description consistent with the bundled guidance, but does not warrant changes to the signature, existing examples, serialization, frontend rendering, generated files, or release notes.
- **Preserve `st.dataframe` guidance without overpromising `column_config`:** The `arrow.py` addition should offer `st.table` only for small static tables needing more extensive Styler functionality. Keep column configuration as an `st.dataframe` alternative where applicable, without claiming it replaces unsupported hover CSS, captions, or every Styler feature, and without implying that `st.table` provides `st.dataframe` interactions.
- **Scrolling is separate from interactivity:** Describe `st.table` as static and without interactive sorting, but do not say it is inherently without scrolling because fixed width or height can enable scrolling.
- **No behavioral work:** No protobuf, frontend, fixture, or runtime changes are warranted because the documented behavior already exists and is tested.

## Test strategy

- No new unit, frontend, or E2E tests are needed because the implementation changes only documentation prose in bundled Markdown and Python docstrings, relying on already-tested `st.table` and `st.dataframe` behavior.
- Manually inspect the edited section for:
  - clear distinction among `st.table`, `st.dataframe`, and `st.data_editor`;
  - valid Markdown table/fence structure;
  - a syntactically valid Python snippet;
  - correct modern parameters (`border="horizontal"`, `width="content"`);
  - no explicit header/index flags that contradict the documented automatic behavior;
  - a working `st.table` API reference link.
- Run the repository-standard changed-file validation with `make check`. If it reports no applicable executable tests for these documentation-only changes, record that outcome; do not add runtime or visual tests solely for this guidance update.
- Run Ruff formatting and lint checks on `lib/streamlit/elements/table.py` and `lib/streamlit/elements/arrow.py`; both Python-file touches should remain clean even though they change no executable code.
- Finish with `git diff --check` and a targeted diff of `lib/streamlit/.agents/skills/developing-with-streamlit/references/data-display.md`, `lib/streamlit/elements/table.py`, and `lib/streamlit/elements/arrow.py` to catch whitespace problems and verify the final scope/content.
