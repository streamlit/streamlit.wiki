# AppTest issue verification and PR queue

A combined record of AppTest fidelity work and a ranked queue of small PRs.
Written so a coding agent can pick the next PR from the [queue](#pr-queue)
without re-auditing the tree.

This document started as an investigation of thirteen open Streamlit issues
related to `streamlit.testing.v1.AppTest`, checked against `origin/develop` at
commit [`0aba4dab0b`](https://github.com/streamlit/streamlit/commit/0aba4dab0b12ae82f6b1496db4c8d560e8443026)
on July 22, 2026.

It was updated on **August 29, 2026** after
[#16711](https://github.com/streamlit/streamlit/pull/16711) merged, and again on
**September 4, 2026** against `origin/develop` at
[`480f48ecf6`](https://github.com/streamlit/streamlit/commit/480f48ecf6f8b5209cbb51dcdc3bdbaee150bd1a)
and the
[app testing toolkit product spec](https://github.com/streamlit/streamlit/blob/a885c0c56641acb4a1f3ad8f6e8bf4ece15a4635/specs/2026-07-16-streamlit-app-testing-toolkit/product-spec.md).

A second September 4 pass reproduced **unfiled** bugs and coverage gaps
(independent of the five remaining `feature:app-testing` GitHub issues) by
running AppTest against the public `st.*` surface, proto unions, and
`lib/streamlit/testing/v1/`. Those findings drive the [PR queue](#pr-queue).
GitHub-tracked items (#10550, #9139, #9786, #9242, #9204) stay in
[later waves](#wave-5--new-features-from-the-product-spec-not-the-first-pass).

> Agent-generated (2026-09-04). Counts and behaviors were checked live on this
> checkout. Re-check `element_tree.py` / `app_test.py` before starting a PR —
> if a row's behavior already landed, mark it Implemented and take the next
> `Not started` row.

## How an agent should use this file

Prefer the `/implementing-app-testing-fixes` skill (`.claude/skills/implementing-app-testing-fixes/SKILL.md`). With no argument it implements the next `Not started` row; with an ID (`P0.1`) it implements that row.

1. Read [Compatibility principle](#compatibility-principle) and [Playbook](#playbook).
2. Take the first [PR-queue](#pr-queue) row whose **Status** is `Not started`.
3. Stay under **1,000 changed lines**. If a slice would exceed ~800, split it
   (implementation vs tests, or one widget family).
4. Do **not** start Wave 5+ (semantic queries, snapshot, capability registry,
   cache isolation, dialog-scoped reruns) while Wave 0 compatibility rows are
   still unmerged.
5. Do **not** add a typed wrapper that invents click/select APIs for
   browser-only behavior (chart selection, custom-component JS, dialog inner
   widgets). Inspectable `.value` / `.key` is fine; interaction must match an
   existing widget pattern (`Button`, `FileUploader`, `NumberInput`).
6. Verify with the commands in [Verification](#verification).
7. Update this file's **Status** column in the wiki: `In progress` with the
   streamlit PR link when you open it; `Implemented` with the PR link when it
   merges. Wiki updates are a separate commit on `streamlit/streamlit.wiki`
   `master`.

**Status** values (keep the row; do not delete it):

- **Not started** — identified, not yet worked on.
- **In progress** — actively being worked on; put the streamlit PR or branch
  link in the Status cell.
- **Implemented** — merged; put the PR link in the Status cell.
- **Won't do** — declined or obsolete; note why in the Status cell.

---

## Compatibility principle

AppTest must be able to **run any Streamlit app** even when some elements or
interactions are unsupported. A chart, dialog, fragment, pagination widget, or
unknown proto variant must not crash tree parsing or `.run()`. Unsupported
interactions should fail with a clear `AppTestError`, not a `KeyError`,
`ValueError` from `parse_tree_from_messages`, silent no-op, proto-field
`TypeError`, or wrong-page fallback.

[#16711](https://github.com/streamlit/streamlit/pull/16711) landed that bar for
unknown-element *inspection*: `UnknownElement.value` reads `value` / `body` /
`text` / `label` instead of crashing, and unknown nodes with an `id` expose
`.key` and Session State. Disabled-widget updates raise public
`AppTestError` (from `streamlit.testing.v1`).

Wave 0 extends the same bar to **unknown subtypes** (markdown `CODE`, future
heading/alert/slider tags) and to **forged interactions** on inspectable-only
nodes (`pagination.set_value` today hits `proto.set_value: bool`).

Do **not** treat missing typed wrappers as a compatibility bug.
`UnknownElement` is the forward-compatible fallback. The product spec prefers a
capability registry (interactive / inspectable / browser-only) over adding a
class for every command. Wave 2–3 add wrappers only where there is already a
clear widget pattern or a class that exists but is unwired (`Space`).

## Complexity and implementation status

- **Complexity 1:** trivial or localized change
- **Complexity 2:** small multi-file or lifecycle integration with a known solution
- **Complexity 3:** moderate API or serialization design work
- **Complexity 4:** cross-runtime refactor
- **Complexity 5:** architectural work or a new execution model

The **Implemented in develop?** column describes verified behavior on current
`develop` (September 4, 2026):

- **Yes:** the filed capability or supported solution works
- **Partial:** some of the requested behavior works, but a gap remains
- **No:** the issue still reproduces or the requested capability is absent

---

## Unfiled bugs and coverage gaps (September 4 research)

These are **not** on the open `feature:app-testing` GitHub list. Each was
reproduced with `AppTest` on `480f48ecf6` unless noted as latent (proto-only).

### Fixes (Wave 0–1)

| ID | Finding | Evidence | Why it matters |
| --- | --- | --- | --- |
| F1 | `parse_tree_from_messages` **raises** on unknown markdown / heading / alert / slider subtypes instead of `UnknownElement`. | Injecting `Markdown.Type.CODE` (proto enum 3, unused by production commands today) raises `ValueError: Unknown markdown type 3`. The same `else: raise ValueError` exists for heading, alert, and slider. | Breaks the “any app must `.run()`” bar the moment a new subtype ships. |
| F2 | Unsupported interaction on `UnknownElement` does not raise `AppTestError`. | `st.pagination` is inspectable (`key='pager'`, `.value == 1`, `get_by_key` works). `node.set_value(2)` hits `Element.__getattr__` → proto field `set_value: bool` → `TypeError: 'bool' object is not callable`. | Testers get a protobuf accident, not “use E2E / this widget is inspectable-only”. |
| F3 | `ChatInput.value` treats `""` as missing. | `set_value("")` then read `.value` before `.run()` returns `None` because the property uses `if self._value:`. After `.run()`, the app *does* receive `""`. Same pattern on `Button.value` / `DownloadButton.value` is harmless (`False` should fall through). | Empty chat submit cannot be asserted pre-rerun. |
| F4 | `at.session_state` is `SafeSessionState`, not dict-like. | `at.session_state.get("x")` → `AttributeError: get not found in session_state.` `keys` / `items` / `values` / `to_dict` / `len` / iter are missing. `"x" in at.session_state` and `at.session_state["x"]` work. `st.session_state` is a `MutableMapping`. | Extremely common test code. Callbacks and pagination probes crashed on this before any widget bug. |
| F5 | Form widgets apply **without** submit. | `st.form` + `st.text_input` + `st.form_submit_button`. `set_value("Ada").run()` without clicking submit already shows `submitted='Ada'`. Browser: form values are batched until submit. | Highest-signal unfiled fidelity bug. Spec: forms follow the same externally observable lifecycle as a browser session. |
| F6 | `AppTest.get()` does not honor public command names. | Docstring: *“An element attribute of AppTest”*. Live: `at.get("datetime_input")` is 0 (`type` is `date_time_input`); `at.get("pills")` is 0 (`button_group`); `at.get("columns")` is 0 (`column`); `at.get("help")` is 0 (`help_info`). `at.datetime_input` / `at.pills` / `at.columns` still work. | Agents and tests that follow the docstring silently get empty collections. |
| F7 | `st.expander(..., icon=...)` is classified as `status`. | `parse_tree` uses `if block.expandable.icon: Status else Expander`. An expander with a material icon lands in `at.status`, not `at.expander`. Existing unit test documents this. | Semantic queries by type will pick the wrong collection. |
| F8 | `ChatInputValue` repr crashes when `accept_audio=False`. | After `st.chat_input(..., accept_file=True)` and a text submit, `at.chat_input[0].value` is a `ChatInputValue`. Dataclass `repr` reads `.audio`; `__getattribute__` raises `AttributeError: ... has no attribute 'audio'`. | `print` / pytest failure formatting of the widget value blows up. Production `ChatInputValue` bug that AppTest surfaces. |
| F9 | `AppTest.query_params` round-trips through `parse_qs`. | Set `at.query_params["x"] = "1"`, `.run()`, read back `{'x': ['1']}`. | Annoying, not a crash. Fix by normalizing single-value lists or not re-parsing with `parse_qs`. |

### Coverage (Wave 2–3)

| ID | Finding | Evidence | Notes |
| --- | --- | --- | --- |
| C1 | `Space` class exists and is **not wired**. | `st.space("medium")` → `UnknownElement`, `at.space` missing, `.value is None` (empty `Space` proto). | Wire `parse_tree` + `at.space`. Implement `Space.value` (abstract on `Element`). Size lives on `Element.width_config` / `height_config`, not the Space proto. |
| C2 | No `at.form` collection; submit buttons are mixed into `at.button`. | `at.get("form")` works; `hasattr(at, "form")` is False. `form_submit_button("Go")` is `at.button` with `form_id='f'`. | `BlockList` like `at.container`. Optional `at.form_submit_button` filter. |
| C3 | `expander` / `tabs` / `columns` / `status` / `chat_message` return raw lists. | `at.expander("details")` → `TypeError: 'list' object is not callable`. `at.container("filters")` already works via `BlockList`. | Same callable-by-key as widgets/containers. |
| C4 | `st.pagination` is inspectable-only despite `save_for_app_testing`. | `.key`, `.value` (current page), `session_state["pager"]` work. No `set_value` / `select`. | Follow `NumberInput`. Interactive Wave 3. |
| C5 | `st.audio_input` / `st.camera_input` are `UnknownElement`. | Key exposed; `.value is None`; no upload API. | Follow `FileUploader` (`MemoryUploadedFileManager`). |
| C6 | `st.chat_input(..., accept_file=True)` cannot attach files. | `set_value` only writes `chat_input_value.data` (text). | Extend the file-uploader registration path. After F8 so repr is safe. |
| C7 | `st.data_editor` is a `dataframe` with `editing_mode`. | `.run()` succeeds (first from_function probe hit the 3s timeout; a later from_string run was fine). `at.dataframe` includes editors. No edit API. No AppTest tests. | `at.data_editor` filter + inspect. Cell edits stay browser-only / session_state. |
| C8 | Inspectable commands have no typed collection. | `progress` / `html` / `link_button` / `page_link` / `help_info` / `balloons` / `snow` / `empty` / `skeleton` / `audio` / `video` already `.run()` via `UnknownElement`. `st.pyplot` appears as `at.image`. Line/bar charts are `vega_lite_chart`. `st.map` is `deck_gl_json_chart`. `st.badge` and `st.mermaid_chart` are `at.markdown`. `components.v1.html` is `iframe`, not `html`. | Thin read-only wrappers **or** `get()` aliases (F6). Do not add click APIs. `link_button` already has `.key`. |
| C9 | No AppTest test locks “every proto variant parses”. | `test_run_tolerates_unimplemented_elements` covers four commands. `Element.proto` has many more oneofs. | Parametrized smoke test. Cheap regression insurance for F1. |
| C10 | `from_function` cannot see test-module closures. | `flag = {"v": 7}` then `st.text(str(flag["v"]))` inside `from_function` → `name 'flag' is not defined`. Source is rewritten into a new module. | Document in the app-author skill. Use `from_string` / `from_file`, or `from_function(..., args=)`. Not a tree bug. |
| C11 | `st.context.timezone` / `.url` are `None`; `st.user` email is hardcoded `test@example.com`. | LocalScriptRunner `user_info={"email": "test@example.com"}`. No context_info. | Seedable context/user is a small **feature** (Wave 4+), not a crash. |
| C12 | Script timeout raises `RuntimeError`, not `AppTestError`. | `AppTest script run timed out after 0.05(s)`. | Optional consistency; do not mix into Wave 0. |

### Already on GitHub (do not re-file; later waves)

| Issue | Still true? |
| --- | --- |
| [#10550](https://github.com/streamlit/streamlit/issues/10550) raw `format_func` options | Yes. `select_index(1)` pre-run stages the formatted label (`'B'`); after `.run()` `.value` is the raw dict. `.options` is the formatted proto list. Crash path is fixed (#13837 / #15564). |
| [#9139](https://github.com/streamlit/streamlit/issues/9139) cache isolation | Yes. Two `AppTest.from_string` scripts with `@st.cache_data` + `time.time()` returned the **same** timestamp (`Memory cache HIT`). |
| [#9786](https://github.com/streamlit/streamlit/issues/9786) dialog inner buttons | Yes. After `open.click().run()`, inner `yes` is in the tree (`2` buttons, `1` dialog) but clicking it leaves `ok=None` (full-script rerun, opener no longer “just clicked”). |
| [#9242](https://github.com/streamlit/streamlit/issues/9242) fragments | Invalid as filed. Fragment **body** runs. Inner widget `.click().run()` incremented (`n=1`) via a **full** script rerun. Scoped fragment reruns are still missing; that is #9786’s family, not “fragments do not execute”. |
| [#9204](https://github.com/streamlit/streamlit/issues/9204) `unittest.mock.patch` + dialog | Still a helper-module / import-time issue, not an AppTest tree bug. |

Popover inner widgets **are** on the tree without an “open” action (`st.popover` + keyed `text_input` visible). Do not treat popover like dialog.

---

## PR queue

Each row is one PR (or one slice). Target **< 1,000 changed lines**. Prefer
`lib/tests/streamlit/testing/` plus the smallest production change that makes
the test true.

Playbook for every row: failing regression first → fix → `uv run pytest` on
the touched files.

Do **not** fold a Wave 5 feature into a Wave 0–3 PR.

### Wave 0 — compatibility and fail-loud (do first)

Fixes only. No new public collections. No semantic queries.

| ID | PR | Est. LOC | What to do | Status |
| --- | --- | ---: | --- | --- |
| **P0.1** | Unknown proto subtypes must not crash parse | < 150 | In `parse_tree_from_messages`, unknown markdown / heading / alert / slider variants become `UnknownElement` (or the nearest typed class) instead of `raise ValueError`. Regression: inject `Markdown.Type.CODE`; a heading/alert/slider tag the `else` cannot name. Keep today’s NATIVE/CAPTION/LATEX/DIVIDER dispatch. | Implemented ([#16835](https://github.com/streamlit/streamlit/pull/16835)) |
| **P0.2** | Unsupported interaction raises `AppTestError` | < 120 | `UnknownElement` (and any inspectable-only node) must not leak proto `set_value` / `click` through `__getattr__`. `set_value` / `click` raise `AppTestError` naming the type and pointing at E2E / a typed wrapper. Regression: `st.pagination` inspects; `.set_value(2)` raises `AppTestError`, not `TypeError`. | Implemented ([#16837](https://github.com/streamlit/streamlit/pull/16837)) |
| **P0.3** | Chat input empty string + `ChatInputValue` repr | < 120 | `ChatInput.value` uses `if self._value is not None`. Give `ChatInputValue` a repr that only includes included keys (`text` / `files` / `audio`) so `accept_file=True` values are printable. Regression: `set_value("")` pre-run is `""`; `repr(value)` after `accept_file=True` does not raise. | Implemented ([#16857](https://github.com/streamlit/streamlit/pull/16857)) |
| **P0.4** | `AppTest.session_state` dict API | < 200 | Match `st.session_state` for tests: `get`, `keys`, `items`, `values`, `to_dict`, `len`, iteration over `filtered_state`. Do not break `at.session_state["k"]` / attribute access. Prefer a thin wrapper on `AppTest` over changing production `SafeSessionState` unless that is clearly better. Regression: `at.session_state.get("x")` after the script sets `x`. | Implemented ([#16897](https://github.com/streamlit/streamlit/pull/16897)) |
| **P0.5** | Proto-variant parse smoke test | < 400 (tests) | Parametrize (or one script) every `Element.proto` / `Block.proto` variant that a public `st.*` can emit. Assert `not at.exception` and that `parse_tree` returns. Include `space`, `pagination`, `audio_input`, `camera_input`, `progress`, `html`, `help`, charts, media, `data_editor`, `popover`, `dialog` (unopened is enough), `form`. This locks P0.1. Split if the app script alone exceeds ~800 lines. | Implemented ([#16911](https://github.com/streamlit/streamlit/pull/16911)) |

### Wave 1 — fidelity and the public `get()` contract

Still fixes / regressions. No new feature API (`get_by_label`, `snapshot`).

| ID | PR | Est. LOC | What to do | Status |
| --- | --- | ---: | --- | --- |
| **P1.1** | Form values apply only on submit | < 350 | `get_widget_states`: omit widgets with a nonempty `form_id` unless that form’s submit button is triggered this run. Staged `.value` before `.run()` may still show the uncommitted input. After `.run()` without submit, the script must see the previous committed value. Regression: the Ada form probe; plus submit-then-see-Ada; `clear_on_submit=True`. | Implemented ([#16972](https://github.com/streamlit/streamlit/pull/16972)) |
| **P1.2** | `at.get()` accepts AppTest attribute names | < 200 | Map public names → node `type`: `datetime_input`→`date_time_input`, `pills` / `segmented_control`→filtered `button_group`, `columns`→`column`, `help`→`help_info`, `image` already uses `image`. `get("container")` should match `at.container` (flex containers, exclude the `st.columns` row). Do not break `get("date_time_input")` if anyone used the proto name. | Implemented ([#17000](https://github.com/streamlit/streamlit/pull/17000)) |
| **P1.3** | Expander with icon is not `status` | < 100 | Classify `Status` only when `expandable.state` is set (see `Status.state` already guarding `STATE_UNDEFINED`). Iconed expanders stay `at.expander`. Update `test_status_state_requires_a_status_container`. | Implemented ([#17162](https://github.com/streamlit/streamlit/pull/17162)) |
| **P1.4** | Query-param round-trip | < 80 | After `.run()`, `at.query_params` should be usable the same way testers set it (single values stay `str`, not `['1']`, unless the app set multiple). Keep `doseq` encoding on the way in. | Implemented ([#17191](https://github.com/streamlit/streamlit/pull/17191)) |

### Wave 2 — inspectable coverage (no new interaction model)

Typed collections and wiring. **Read-only** except where the class already
exists. Follow `Image` / `Metric`, not `Button`.

| ID | PR | Est. LOC | What to do | Status |
| --- | --- | ---: | --- | --- |
| **P2.1** | Wire `Space` + `at.space` | < 150 | Dispatch `ty == "space"` to `Space`. Implement `.value` (layout size if cheap; otherwise `None` is OK). `at.space` / `Block.space`. | Implemented ([#17208](https://github.com/streamlit/streamlit/pull/17208)) |
| **P2.2** | `at.form` + form-submit filter | < 200 | `BlockList` of `type=="form"` (key is already `form_id`). Optional `at.form_submit_button` as `at.button` filtered by nonempty `form_id`. Do not invent `Form.submit()` beyond clicking the existing submit button (P1.1). | Implemented ([#17229](https://github.com/streamlit/streamlit/pull/17229)) |
| **P2.3** | Callable layout collections | < 200 | `expander`, `tabs`, `columns`, `status`, `chat_message` return `BlockList` (or a sequence with `__call__(key)`), matching `container`. | Implemented ([#17256](https://github.com/streamlit/streamlit/pull/17256)) |
| **P2.4** | Inspectable `progress` / `html` / `help` | < 250 | Thin classes or `UnknownElement` aliases: `at.progress`, `at.html`, `at.help` (not `help_info`). `.value` already works for progress (`40`) and html (body). Help should expose docstring/name, not a 2k-char signature as the only `.value` if a smaller field is better (`name` / `doc_string`). **No** interaction methods. | Implemented ([#17280](https://github.com/streamlit/streamlit/pull/17280)) |
| **P2.5** | Inspectable `link_button` / `page_link` | < 200 | Read-only; `.key` already works on `link_button`. `.value` is the label today. Do **not** make them `.click()` to navigate (page_link navigation is `switch_page`). | Implemented ([#17308](https://github.com/streamlit/streamlit/pull/17308)) |

### Wave 3 — interactive coverage (existing widget patterns only)

One family per PR. Copy `FileUploader` / `NumberInput` / `Button`. If the
slice grows past ~800 lines, split tests out only after the implementation PR
is green.

| ID | PR | Est. LOC | What to do | Status |
| --- | --- | ---: | --- | --- |
| **P3.1** | `st.pagination` widget | < 400 | `Pagination` wrapper: `.value` is the current page (int), `set_value` / maybe `select`. `save_for_app_testing` already runs. Disabled guard via `_assert_can_interact`. `at.pagination`. | Implemented ([#17322](https://github.com/streamlit/streamlit/pull/17322)) |
| **P3.2** | `st.audio_input` | < 450 | Follow `FileUploader`: register bytes with `MemoryUploadedFileManager`. Keep it one file, WAV-ish MIME. `at.audio_input`. | Implemented ([#17346](https://github.com/streamlit/streamlit/pull/17346)) |
| **P3.3** | `st.camera_input` | < 400 | Same upload registration as P3.2; image bytes. `at.camera_input`. Can share a helper with P3.2 if that helper already merged; do not stack both widgets in one PR if tests would exceed 1k. | Implemented ([#17459](https://github.com/streamlit/streamlit/pull/17459)) |
| **P3.4** | `chat_input` files | < 450 | `set_value` remains text. Add `upload` / files on `ChatInput` using the same file records as `FileUploader`, serialized on `chat_input_value`. Requires P0.3. | Implemented ([#17464](https://github.com/streamlit/streamlit/pull/17464)) |
| **P3.5** | `at.data_editor` inspect | < 250 | Filter `dataframe` nodes with a nonzero / non-read-only `editing_mode`. Expose `.key` (already on `Dataframe`) and editing mode. **No** cell-edit API (browser-only / `session_state`). Add the missing AppTest tests that today live nowhere. | Implemented ([#17476](https://github.com/streamlit/streamlit/pull/17476)) |
| **P3.6** | Remaining inspectable leftovers | < 250 | `at.balloons`, `at.snow`, `at.empty`, `at.skeleton`, `at.audio`, `at.video` as read-only if still `UnknownElement` and tests in P0.5 are noisy without names. Skip if P1.2 `get()` is enough. | Won't do — `get()` already returns balloons, snow, empty, skeleton, audio, and video by public name; P0.5 is not noisy without typed collections |

### Wave 4 — docs, skill, and explicit testability seams

| ID | PR | Est. LOC | What to do | Status |
| --- | --- | ---: | --- | --- |
| **P4.1** | App-author testing skill | < 200 | Update `lib/streamlit/.agents/skills/developing-with-streamlit/references/testing.md`: form submit batching (P1.1), `session_state.get`, `from_function` closures (C10), `get("datetime_input")` names, inspectable vs interactive vs browser-only, dialog inner widgets → Playwright. | Implemented ([#17496](https://github.com/streamlit/streamlit/pull/17496)) |
| **P4.2** | Close or document GitHub #9242 / #9204 | docs | #9242: fragments **do** run; close or retitle to scoped widget reruns (#9786). #9204: helper-module workaround in testing.md; not an AppTest tree fix. | Implemented ([#17605](https://github.com/streamlit/streamlit/pull/17605)) — #9242 closed as not planned; #9204 commented and left open for the import-time `st.dialog` error |
| **P4.3** | Seedable `st.user` / `st.context` | < 300 | Optional `AppTest` hooks for `user_info` and `context_info` (timezone, URL). Apps that branch on `st.user` / `st.context.timezone` cannot be tested honestly today (`test@example.com`, `None`). This is the first **feature-shaped** row; do not start before Wave 0–1. | Implemented ([#17611](https://github.com/streamlit/streamlit/pull/17611)) |

### Wave 5 — new features from the product spec (not the first pass)

Start only when Wave 0–1 are done. Each PR still < 1k LOC.

| ID | PR | Est. LOC | What to do | Status |
| --- | --- | ---: | --- | --- |
| **P5.1** | Typed `label=` / `text=` on existing collections | split | Spec §3. Keyword-only filters on `WidgetList` / `ElementList`. Strict: 0 or 2+ matches raise `AppTestError` (or `AppTestLookupError` if you add it). Start with `button` + `text_input` + `markdown`. | In progress ([#17625](https://github.com/streamlit/streamlit/pull/17625)) |
| **P5.1b** | `label=` / `text=` on the remaining collections | < 600 | Follow-up to P5.1 (#17625 ships `button` / `text_input` `label=` and `markdown` `text=` plus `AppTestLookupError`). Add entries to `_LOOKUP_FILTER_ATTRS` in `element_tree.py` with tests: `label=` on the other labeled widgets (checkbox, toggle, radio, selectbox, multiselect, slider, select_slider, number_input, text_area, date/time/datetime inputs, color_picker, file_uploader, download_button, pills/segmented_control, audio/camera input, metric); `text=` on caption, text, code, headings, alerts, toast, exception; `label=` on `BlockList` (expander, status, tab, popover). Update the `ElementList.__call__` docstring, the `at.<collection>` docstrings, and the testing.md paragraph. Once the set is final, consider typed list subclasses returned from the specific `AppTest` / `Block` properties so mypy and ty reject unsupported filters (today they type-check and fail at runtime). Split widgets vs text/blocks if tests exceed ~800 lines. | Not started |
| **P5.2** | Universal `get_by_label` / `get_by_text` | < 400 | Spec §3. Same strictness as P5.1. `get_by_key` already exists. | Not started |
| **P5.3** | `AppTest.snapshot()` | < 500 | Spec §4. Compact semantic text; no protobuf dumps. Version the format in the docstring. | Not started |
| **P5.4** | Capability registry + CI check | split | Spec §5. Interactive / inspectable / browser-only per `Element` / `Block` variant. Generates the support matrix. Do this **after** Waves 0–3 so the registry describes reality. | Not started |
| **P5.5** | #10550 raw option metadata | < 400 | Keep original options (and maybe `format_func`) in `TESTING_KEY`. `.options` or a new `.raw_options`. Pre-rerun `select_index()` stages the raw value. | Not started |
| **P5.6** | #9139 cache isolation | 4 / large | Move data/resource cache registries onto Runtime (abandoned [#9993](https://github.com/streamlit/streamlit/pull/9993)). Split by data vs resource if needed. **Not** a papercut. | Not started |
| **P5.7** | #9786 dialog / fragment-scoped widget reruns | 5 / later | Browser-only until a scoped-rerun model exists. Do not paper over with a widget wrapper. Pair with `streamlit.testing.e2e` (spec Phase 2), not more AppTest classes. | Not started |

---

## Playbook

1. **One concern per PR** (one crash class, one widget family, or one `get()` mapping).
2. **Regression test first** in `lib/tests/streamlit/testing/` (or next to the widget for datetime-style tests).
3. **Fail loud** for impossible interactions (`AppTestError`). Fail open for unimplemented *inspection* (`UnknownElement`).
4. **Do not** add `click` / `select` / `set_value` on charts, media playback, custom-component JS, or dialog inner widgets.
5. **Copy a neighbor**: `FileUploader` for uploads, `NumberInput` for numeric paging, `Image` for inspectable display, `BlockList` for keyed containers.
6. **Hard cap 1,000 changed lines.** Split rather than stacking families.
7. **Wave order:** 0 → 1 → 2 → 3. Wave 4 docs can follow the behavior they describe. Wave 5 is features.

### Suggested commit / PR title pattern

```text
Fix AppTest <crash or fidelity hole>
Add AppTest support for st.<command>
```

Body: why the gap matters, spec alignment (fidelity vs wrapper), test plan
(`uv run pytest lib/tests/streamlit/testing/...`).

---

## Current open `feature:app-testing` issues

Five issues remain open. Compatibility papercuts from the July audit closed in
[#16711](https://github.com/streamlit/streamlit/pull/16711). Earlier July
reports closed after [#16123](https://github.com/streamlit/streamlit/pull/16123)
(stale tree), [#15775](https://github.com/streamlit/streamlit/pull/15775)
(`src`-layout), and [#16122](https://github.com/streamlit/streamlit/pull/16122)
(multipage paths). Widget-coverage and `format_func` crash reports from
February–June closed in [#13837](https://github.com/streamlit/streamlit/pull/13837),
[#14301](https://github.com/streamlit/streamlit/pull/14301),
[#14341](https://github.com/streamlit/streamlit/pull/14341),
[#14518](https://github.com/streamlit/streamlit/pull/14518),
[#15488](https://github.com/streamlit/streamlit/pull/15488),
[#15528](https://github.com/streamlit/streamlit/pull/15528), and
[#15564](https://github.com/streamlit/streamlit/pull/15564).

| Rank | Issue | Validity and current result | Complexity | Implemented? | Recommendation |
|---:|---|---|:---:|:---:|---|
| 1 | [#10550: Selectbox value discrepancy](https://github.com/streamlit/streamlit/issues/10550) | **Partially valid.** After `.run()` the raw option is restored. Pre-rerun `select_index()` still stages the formatted label, and `.options` is the formatted proto list. Repeated-rerun / double-`format_func` crashes were fixed by [#13837](https://github.com/streamlit/streamlit/pull/13837) (`select_slider`) and [#15564](https://github.com/streamlit/streamlit/pull/15564) (selectbox / radio / multiselect / button groups). | **3** | **Partial** | P5.5. Retain raw options in testing metadata. Not a papercut. |
| 2 | [#9242: `st.fragment` incompatibility](https://github.com/streamlit/streamlit/issues/9242) | **Invalid as filed.** Fragments execute during an AppTest run. Inner widgets increment via a full script rerun. [#16752](https://github.com/streamlit/streamlit/pull/16752) also persists `MemoryFragmentStorage`, so a callback can `st.rerun("key")` against a `@st.fragment(key=...)` registered on an earlier `.run()`. | **1** to close | **Partial** | P4.2 close. Re-scope fragment-scoped *widget* reruns with #9786 (P5.7). |
| 3 | [#9204: `unittest.mock.patch` with `st.dialog`](https://github.com/streamlit/streamlit/issues/9204) | **Valid symptom, wrong AppTest owner.** `patch("foo.dummy_func")` imports and executes `foo.py` before AppTest exists. | **2** | **No** | P4.2 document the helper-module workaround. |
| 4 | [#9139: Cache crosses AppTest instances](https://github.com/streamlit/streamlit/issues/9139) | **Valid.** Reproduced: two AppTest instances share `@st.cache_data`. Registries are module-level singletons. | **4** | **No** | P5.6. Abandoned [#9993](https://github.com/streamlit/streamlit/pull/9993) shows the refactor. |
| 5 | [#9786: Dialog inner buttons do not execute](https://github.com/streamlit/streamlit/issues/9786) | **Valid capability gap.** Highest signal (24 👍). Full-script rerun leaves the dialog branch inactive. [#16752](https://github.com/streamlit/streamlit/pull/16752) does not change this. | **5** | **No** | P5.7. Browser-only until fragment/dialog-scoped reruns exist. |

### Closed since the July 22 audit

| Issue | Resolution |
|---|---|
| [#12566](https://github.com/streamlit/streamlit/issues/12566), [#9128](https://github.com/streamlit/streamlit/issues/9128) | Fixed by [#16123](https://github.com/streamlit/streamlit/pull/16123). Regression tests are in `app_test_test.py`. |
| [#13909](https://github.com/streamlit/streamlit/issues/13909) | Fixed by [#15775](https://github.com/streamlit/streamlit/pull/15775). `modified_sys_path` inserts the script directory. |
| [#8154](https://github.com/streamlit/streamlit/issues/8154), [#8429](https://github.com/streamlit/streamlit/issues/8429) | Closed by [#16122](https://github.com/streamlit/streamlit/pull/16122). `switch_page()` from the entrypoint is the supported multipage path. |
| [#9814](https://github.com/streamlit/streamlit/issues/9814) | Same stale-queue bug as #9128/#12566. Queue-clear was already in `LocalScriptRunner`; [#16711](https://github.com/streamlit/streamlit/pull/16711) added the login/logout sidebar regression. |
| [#16611](https://github.com/streamlit/streamlit/issues/16611) | Fixed by [#16711](https://github.com/streamlit/streamlit/pull/16711). `switch_page()` resolves the script path against pages registered on the previous run and raises `ValueError` if the page is not in navigation. |
| [#13163](https://github.com/streamlit/streamlit/issues/13163) | Fixed by [#16711](https://github.com/streamlit/streamlit/pull/16711). `Block.key` uses `user_key_from_element_id`. `at.container(key=...)` / `at.get_by_key()` are public. Forms expose `form_id` as `.key`. |
| [#12844](https://github.com/streamlit/streamlit/issues/12844) | Fixed by [#16711](https://github.com/streamlit/streamlit/pull/16711). Disabled `set_value` / `click` / file-uploader mutations raise `AppTestError`. Server-side discard of forged values remains from [#16209](https://github.com/streamlit/streamlit/pull/16209). |

Closed before the July 22 audit (same AppTest surface, already on `develop`
then):

| Issue | Resolution |
|---|---|
| [#13832](https://github.com/streamlit/streamlit/issues/13832) | Fixed by [#13837](https://github.com/streamlit/streamlit/pull/13837). `select_slider` no longer re-applies `format_func` to proto options. |
| [#14274](https://github.com/streamlit/streamlit/issues/14274) | Fixed by [#14301](https://github.com/streamlit/streamlit/pull/14301). Mock Runtime gets a real `BidiComponentManager`. |
| [#8093](https://github.com/streamlit/streamlit/issues/8093) | Fixed by [#14341](https://github.com/streamlit/streamlit/pull/14341). `at.file_uploader` with `set_value` / `upload` / `clear`. |
| [#11361](https://github.com/streamlit/streamlit/issues/11361), [#11338](https://github.com/streamlit/streamlit/issues/11338), [#12199](https://github.com/streamlit/streamlit/issues/12199) | Fixed by [#14518](https://github.com/streamlit/streamlit/pull/14518). `at.pills` / `at.segmented_control` plus interactive-dataframe keys. |
| [#15484](https://github.com/streamlit/streamlit/issues/15484) | Fixed by [#15488](https://github.com/streamlit/streamlit/pull/15488). AppTest discovers installed CCv2 components once per instance. |
| [#9003](https://github.com/streamlit/streamlit/issues/9003) | Fixed by [#15528](https://github.com/streamlit/streamlit/pull/15528). Typed `at.download_button` and `at.image` wrappers. |
| [#9476](https://github.com/streamlit/streamlit/issues/9476) | Fixed by [#15564](https://github.com/streamlit/streamlit/pull/15564). Selection widgets accept already-formatted labels. |

## Shipped AppTest PRs

Verified on current `develop`. Dates are merge dates.

### [#13837](https://github.com/streamlit/streamlit/pull/13837) — `select_slider` `format_func` (2026-02-05)

Fixes [#13832](https://github.com/streamlit/streamlit/issues/13832).

`SelectSlider.options` already holds formatted strings from the proto.
AppTest was applying `format_func` to those strings again on later runs,
which raised `ValueError` (for example `'Number Number 2' is not in list`).
The widget now maps proto options directly and does not re-format them.

This is the `select_slider` instance of the double-`format_func` crash.
[#15564](https://github.com/streamlit/streamlit/pull/15564) later applied the
same idea to selectbox, radio, multiselect, and button groups. Neither PR
gives tests the raw option objects (#10550).

### [#14301](https://github.com/streamlit/streamlit/pull/14301) — Real `BidiComponentManager` on the mock Runtime (2026-03-12)

Fixes [#14274](https://github.com/streamlit/streamlit/issues/14274).

`AppTest._run()` used `MagicMock(spec=Runtime)` without
`bidi_component_registry`. `get_bidi_component_manager()` then returned a
mock attribute; component registration no-op'd, and `_bidi_component()` later
tried to write MagicMock objects into protobuf string fields (`TypeError:
bad argument type for built-in operation`).

The mock Runtime now gets a real `BidiComponentManager()`, matching
`MediaFileManager` / `MemoryCacheStorageManager`. Inline `st.components.v2`
`component(...)` calls then `.run()` without crashing.

Installed packages with file-backed JS/CSS still needed discovery; that is
[#15488](https://github.com/streamlit/streamlit/pull/15488).

### [#14341](https://github.com/streamlit/streamlit/pull/14341) — `st.file_uploader` (2026-03-12)

Closes [#8093](https://github.com/streamlit/streamlit/issues/8093).

`FileUploader` supports `set_value()`, `upload()`, and `clear()`. Files are
`(filename, content, mime_type)` tuples (or a sequence of them). AppTest
registers them with `MemoryUploadedFileManager` before each script run.
`InitialValue` distinguishes "not set" from "cleared," so files persist
across `.run()` until the test changes them. Disabled-widget mutations go
through the later #16711 `AppTestError` guard.

### [#14518](https://github.com/streamlit/streamlit/pull/14518) — Pills, segmented control, dataframe keys (2026-04-09)

Closes [#11361](https://github.com/streamlit/streamlit/issues/11361),
[#11338](https://github.com/streamlit/streamlit/issues/11338), and
[#12199](https://github.com/streamlit/streamlit/issues/12199).

- `at.pills` and `at.segmented_control` are `button_group` subsets filtered
  by `proto.style` (`PILLS` vs `SEGMENTED_CONTROL`), not aliases that return
  every button group.
- Interactive dataframes (`on_select="rerun"`) expose `.key`. Non-interactive
  dataframes still have no key.
- `segmented_control` with a `None` default no longer type-errors.

[#16711](https://github.com/streamlit/streamlit/pull/16711) later made
`ElementList` callable, so `at.dataframe("key")` also works.

### [#15488](https://github.com/streamlit/streamlit/pull/15488) — Discover installed CCv2 components (2026-06-09)

Closes [#15484](https://github.com/streamlit/streamlit/issues/15484).

Builds on [#14301](https://github.com/streamlit/streamlit/pull/14301). The mock
Runtime already had a real `BidiComponentManager`, but AppTest never called
`discover_and_register_components`, unlike the real `Runtime`. Installed CCv2
packages with file-backed JS/CSS (for example `streamlit-bokeh`) then failed
under test with `StreamlitAPIException: ... must be declared in pyproject.toml
with asset_dir` while working under `streamlit run`.

`AppTest._run()` now discovers components with `start_file_watching=False` and
caches the manager on the `AppTest` instance so later `.run()` calls do not
rescan installed distributions. Custom-component *JavaScript* is still
browser-only; this PR only makes declaration and asset resolution match
production.

### [#15528](https://github.com/streamlit/streamlit/pull/15528) — `download_button` and `image` (2026-06-12)

Closes [#9003](https://github.com/streamlit/streamlit/issues/9003).

- `at.download_button` — `DownloadButton` mirrors `Button` (`.value`,
  `.set_value()`, `.click()`). The trigger value is saved for app testing so
  it is recoverable across reruns.
- `at.image` — `Image` exposes `.value` (image URLs) and `.captions`.

These are typed wrappers that already exist. Do not treat them as future
coverage work.

### [#15564](https://github.com/streamlit/streamlit/pull/15564) — Formatted labels on selection widgets (2026-06-16)

Closes [#9476](https://github.com/streamlit/streamlit/issues/9476). Extends
[#13837](https://github.com/streamlit/streamlit/pull/13837) beyond
`select_slider`.

`multiselect`, `selectbox`, `radio`, and button groups (`pills` /
`segmented_control`) raised when reading or setting values via their formatted
labels, because `format_func` ran again on strings the frontend already
formatted.

`_format_value_for_widget` applies `format_func`, but if the value is already
a formatted `str` label and `format_func` raises, it returns the label
unchanged. Errors for non-string raw options still propagate so genuine
`format_func` bugs stay visible. After `.run()`, `.value` is the raw option
again.

This stops the crash. It does not keep raw options on `.options` or on
pre-rerun `select_index()` staging (#10550).

### [#15775](https://github.com/streamlit/streamlit/pull/15775) — `src`-layout `sys.path` (2026-07-22)

Closes [#13909](https://github.com/streamlit/streamlit/issues/13909). Replaces
stale [#13944](https://github.com/streamlit/streamlit/pull/13944).

`AppTest.from_file()` can execute apps whose script lives below the project
root (`src/app.py`). `modified_sys_path` used to insert the *file* path into
`sys.path`, which does not help sibling imports. It now prepends the script
directory when the input is a file, and keeps the previous behavior for
directory and synthetic paths.

### [#16122](https://github.com/streamlit/streamlit/pull/16122) — Multipage path handling (2026-07-22)

Closes [#8154](https://github.com/streamlit/streamlit/issues/8154) and
[#8429](https://github.com/streamlit/streamlit/issues/8429).

- Relative `AppTest.from_file()` paths resolve against the calling Python
  file, even when the working directory contains the same relative path.
  Missing scripts raise `FileNotFoundError` immediately.
- Multipage tests start from the app entrypoint (the same file as
  `streamlit run`) and use `switch_page()` plus a follow-up `.run()`. Inferring
  an entrypoint from a child page is ambiguous, so the API requires an
  explicit main script.
- `switch_page()` errors name the main script and the resolved page path.

Custom `url_path` resolution for `st.navigation` is the later #16711 work, not
this PR.

### [#16123](https://github.com/streamlit/streamlit/pull/16123) — Clear stale elements on rerun (2026-07-22)

Closes [#12566](https://github.com/streamlit/streamlit/issues/12566) and
[#9128](https://github.com/streamlit/streamlit/issues/9128). Also the lifecycle
fix behind [#9814](https://github.com/streamlit/streamlit/issues/9814).

`LocalScriptRunner` clears its `ForwardMsgQueue` on each `SCRIPT_STARTED`,
mirroring `AppSession._clear_queue`. Previously the queue accumulated deltas
across internal `st.rerun()` / page-switch iterations, so the parsed tree kept
stale or duplicate widgets. `fragment_ids_this_run` is forwarded to `clear()`
so fragment-scoped reruns keep preserving deltas outside the running fragment.

Regressions: `test_dynamic_widget_does_not_duplicate_on_rerun`,
`test_removed_widget_does_not_persist_on_rerun`.

### [#15605](https://github.com/streamlit/streamlit/pull/15605) — App-author AppTest skill (2026-08-28)

Documentation only. Adds
`lib/streamlit/.agents/skills/developing-with-streamlit/references/testing.md`
and a SKILL.md routing row ("Writing automated tests for an app").

This is the default guidance for agents testing a Streamlit *app*: use
`AppTest` (in-process, headless) instead of Playwright/Selenium or a subprocess
server. It covers constructors, widget aliases, session state, timeouts,
entrypoint-vs-child-page multipage rules, and what AppTest cannot simulate
(dataframe/chart selections, custom-component JS).

[#16759](https://github.com/streamlit/streamlit/pull/16759) later refreshed
that reference for #16711 and #16752 (`switch_page` file paths, keyed
containers, `AppTestError`, fragment-key persistence, inspectable unknown
elements).

### [#16711](https://github.com/streamlit/streamlit/pull/16711) — Keys, disabled widgets, navigation (2026-08-29)

Merged 2026-08-29. Compatibility papercuts only; no new typed wrappers.
Closes #16611, #13163, #12844, #9814.

- **Unknown-element inspection.** `UnknownElement` no longer crashes on missing
  `id` / `value`. Content falls back through proto `value`, `body`, `text`,
  then `label`. Nodes with an `id` expose `.key` and Session State (so a
  keyed `st.plotly_chart` is inspectable). Apps that only use unimplemented
  commands (`progress`, `html`, `balloons`, `page_link`) still `.run()`.
- **`#9814` sidebar cleanup regression.** Login/logout script: sidebar Logout
  disappears after logout. The lifecycle fix was already in
  `LocalScriptRunner` (queue-clear on `SCRIPT_STARTED`).
- **`#16611` page-hash resolution.** After the first `run()`,
  `switch_page(path)` matches `Path(script_path)` against
  `PagesManager.get_pages()`. A file registered under several URL paths
  prefers the `url_pathname` that matches the filename slug. When
  `st.navigation` is active, an unknown file raises `ValueError` instead of
  silently opening the default page. A failed run that never reaches
  `st.navigation` keeps the last registry; a successful run that skips
  `st.navigation` drops it. Call `run()` at least once before switching
  when registration uses a custom `url_path`.
- **`#13163` keys.** `Block.key` reads the block proto `id`.
  `at.container` is a `BlockList` of `st.container` / flex containers
  (the implicit `st.columns` row is excluded). `at.container(key=...)` and
  `at.get_by_key()` look up by user key. Ambiguous keys raise `AppTestError`.
  `ElementList` is callable by key for every element collection (so
  `at.dataframe("key")` works).
- **`#12844` disabled widgets.** `Widget._assert_can_interact()` raises
  `AppTestError` before `set_value`. Button / download-button / checkbox /
  file-uploader specialized methods go through the same guard. Tests that
  still need to forge a disabled BackMsg assign `widget._value` directly.

`AppTestError` lives in `streamlit.testing.v1.errors` so it can subclass the
builtin `Exception` without colliding with the `Exception` element class.
It is re-exported from `streamlit.testing.v1`.

### [#16752](https://github.com/streamlit/streamlit/pull/16752) — Persist fragment storage (2026-09-01)

`AppTest.run()` was creating a new `MemoryFragmentStorage` on every call via
`LocalScriptRunner.__init__`. The key→fragment-id index built when a
`@st.fragment(key=...)` rendered was discarded between runs.

Callbacks fire (via `on_script_will_rerun`) **before** the script body
re-runs. When a button placed *before* a fragment called `st.rerun("key")` on
the second run, the fragment had not re-registered yet and `resolve_target`
raised `"No fragment found for target 'key'"`.

The fix keeps one `MemoryFragmentStorage` on the `AppTest` instance (same
pattern as `SessionState`) and passes it into each new `LocalScriptRunner`.
Regression: `test_keyed_fragment_rerun_button_before_fragment`.

This does **not** implement fragment-scoped widget interaction. `.click()` /
`.set_value()` still start a full script run. Dialog inner buttons (#9786)
remain a capability gap.

## Product-spec alignment

The July 16 toolkit spec says AppTest's first milestone is **fidelity and
semantic identity**, not more typed wrappers:

1. Phase 0: every labeled issue gets a regression test, or is closed / marked
   browser-only. Compatibility papercuts from this audit are done in #16711.
   Path/import/stale-tree issues closed in #15775 / #16122 / #16123. Widget
   wrappers and crash fixes closed in #13837 / #14301 / #14341 / #14518 /
   #15488 / #15528 / #15564. **Unfiled** parse crashes (F1), fail-loud
   interaction (F2), and a full proto-variant smoke test (P0.5) are still
   Phase 0.
2. Phase 1: tree/state/path/cache correctness; reject impossible interactions;
   expose keys; add typed/universal semantic queries and a snapshot.
   Keys, fail-loud disabled interactions, and page resolution shipped in
   #16711. Keyed fragment *callback* reruns shipped in #16752. Double-
   `format_func` crashes shipped in #13837 / #15564. **Unfiled** form batching
   (F5) and `get()` names (F6) belong here before `get_by_label`. Cache
   isolation (#9139) and raw `format_func` options (#10550) remain Wave 5.
3. Capability registry instead of silent `UnknownElement.value` pretenses.
   Inspection no longer crashes; a registry is still P5.4.
4. Dialogs, fragment-scoped *widget* reruns, charts, media, and
   custom-component JS belong in `streamlit.testing.e2e` until AppTest has a
   real scoped-rerun model.

Adding wrappers for `progress`, `html`, `link_button`, `page_link`, `form`,
`popover`, or charts is easy. **Inspectable** wrappers are Wave 2 (coverage).
**Interactive** wrappers that invent new UX (`pagination.set_value`, uploads)
are Wave 3. **Semantic queries / snapshot / registry** wait for Wave 5.
`download_button`, `image`, `file_uploader`, `pills`, and
`segmented_control` already have wrappers.

App authors (and agents writing app tests) should follow the bundled skill
from #15605: `references/testing.md` under `developing-with-streamlit`
(refresh in P4.1).

### Command coverage map (September 4)

`parse_tree_from_messages` dispatches the common widgets and display elements,
including `download_button` and `imgs` (#15528) and `file_uploader` (#14341).
Everything else becomes `UnknownElement`. Inspection does not crash after
#16711, except unknown **subtypes** (F1).

| Bucket | Commands / types | AppTest today |
| --- | --- | --- |
| Interactive typed | button (incl. form submit), checkbox, toggle, radio, selectbox, multiselect, pills, segmented_control, slider, select_slider, number_input, text_input, text_area, date_input, time_input, datetime_input, color_picker, chat_input (text), file_uploader, download_button, feedback, menu_button | Wrappers + tests (datetime_input tests live under `elements/datetime_input_test.py`) |
| Inspectable typed | markdown, caption, latex, divider, code, title/header/subheader, text, metric, json, table, dataframe, image, toast, alerts, exception, expander, status, tabs, columns, container, chat_message | Wrappers. `at.dataframe` includes `st.data_editor`. |
| Unwired class | `Space` | Class exists; parse falls through to `UnknownElement` (C1 / P2.1) |
| Inspectable `UnknownElement` | progress, html, help_info, link_button, page_link, balloons, snow, empty, skeleton, audio, video, iframe, vega_lite_chart, plotly_chart, graphviz_chart, deck_gl_json_chart, bidi_component, component_instance, pagination, audio_input, camera_input, space | `.run()` works; `.key` if proto has `id`. No `at.<name>` except via `get(proto_name)`. |
| Block generic | form, popover, dialog, flex_container, tab_container | Present as `Block`. `get_by_key` works when `id` / `form_id` is set. No `at.form` / `at.popover` / `at.dialog`. |
| Browser-only interaction | dataframe/chart selection, custom-component JS, dialog inner widgets, media playback | Do not add fake click/select APIs (P5.7 / e2e). |
| Saved for testing, no wrapper | `st.pagination` (`save_for_app_testing`) | P3.1 |

Shipped typed wrappers (do not re-open as coverage gaps): `download_button`,
`image`, `file_uploader`, `pills`, `segmented_control`.

## Main technical findings (still accurate)

### Stale-tree fix landed; `#9814` regression is in tree

Issues #9128, #12566, and #9814 shared one lifecycle bug: AppTest accumulated
deltas across internal `st.rerun()` iterations. `LocalScriptRunner` clears
the forward-message queue on `SCRIPT_STARTED`, matching `AppSession`. All
three now have regressions in `app_test_test.py`.

### Fragment *registration* persists; fragment *widget* reruns do not

[#16752](https://github.com/streamlit/streamlit/pull/16752) keeps one
`MemoryFragmentStorage` per `AppTest`, so keyed `st.rerun("key")` from a
callback can resolve a fragment registered on an earlier run. Initial fragment
contents already execute in AppTest. Inner fragment widgets also work **if** a
full script rerun is acceptable (reproduced: fragment button incremented
`n=1`).

What is still missing is the frontend-like fragment rerun path for *widget*
interaction inside a fragment or dialog. Treat `#9786` as browser-only until
that model exists. Apps that *contain* dialogs must still `.run()` without
crashing (unknown-element inspection in #16711 covers unimplemented dialog
chrome).

### `format_func` crashes are fixed; raw options are not retained

[#13837](https://github.com/streamlit/streamlit/pull/13837) and
[#15564](https://github.com/streamlit/streamlit/pull/15564) stopped AppTest
from applying `format_func` to labels the proto / frontend already formatted.
Setting a selectbox or pills widget by its displayed string no longer raises,
and after `.run()` `.value` is the raw option again.

What #10550 still wants is testing metadata that keeps the original option
objects. Today `.options` is the formatted proto list, and `select_index()`
before `.run()` still stages that formatted label.

### Cache isolation requires more than a new storage manager

AppTest creates a new in-memory cache storage manager per mock Runtime, but the
data-cache and resource-cache registries are module-level singletons. A correct
fix should move those registries onto Runtime. Clearing globals is not isolation.
Reproduced September 4: identical `@st.cache_data` + `time.time()` across two
`AppTest` instances.

### `switch_page` identity uses the registered page hash

Before #16711, `switch_page` hashed the filename slug:

```python
_, page_name = page_icon_and_name(Path(page_path_str))
self._page_hash = calc_hash(page_name)
```

`st.Page._script_hash` is `calc_hash(self._url_path)`. After the first run,
`AppTest` now keeps `_registered_pages` from `PagesManager.get_pages()` and
resolves the requested script path against that registry. Filename-slug
fallback remains only when `st.navigation` is not active (`pages/` directory
apps). Callable-only navigation cannot be reached by a `.py` path; that raises
instead of colliding with a callable `url_path`.

#16122 is the complementary contract: initialize from the entrypoint, resolve
`from_file` against the calling test file, and pass `switch_page` a path
relative to that entrypoint.

`st.switch_page(...)` **inside the app script** works under AppTest (probe:
button → `st.switch_page('other.py')` rendered the other page).

### Forms and `get_widget_states`

Every `.run()` serializes **all** widgets via `ElementTree.get_widget_states`.
Form fields therefore commit on any rerun, including a test that only called
`set_value` on a form input. Production batches those `BackMsg`s until
`st.form_submit_button`. P1.1 should omit `form_id` widgets unless that form’s
submit trigger is true for the run.

### `SafeSessionState` vs `SessionStateProxy`

In-app `st.session_state` is `SessionStateProxy` (`MutableMapping`). AppTest
exposes the inner `SafeSessionState`, whose `__getattr__` looks up missing
names as session keys. That is why `.get` is `AttributeError: get not found in
session_state` rather than `dict.get`.

## Verification

From the repo root:

```bash
# AppTest unit tests (every Wave 0–3 PR)
uv run pytest lib/tests/streamlit/testing/

# Widget files that already use AppTest (do not break them)
uv run pytest lib/tests/streamlit/elements/datetime_input_test.py

# After production session_state / chat changes
uv run pytest lib/tests/streamlit/runtime/state/ lib/tests/streamlit/elements/widgets/chat_test.py
```

Re-probe a command (do not leave this in the tree):

```bash
uv run python -c "
from streamlit.testing.v1 import AppTest
at = AppTest.from_string('import streamlit as st\nst.pagination(5, key=\"p\")').run()
print(type(at.get('pagination')[0]).__name__, at.get('pagination')[0].value)
"
```

## Verification scope

July 22: issue reproductions and inspection only; no source changes.

August 29: re-checked issue state, `element_tree.py` / `app_test.py` /
`local_script_runner.py`, the product spec, and the open
`feature:app-testing` label. Compatibility papercuts (unknown-element
inspection, #9814 regression, #16611 `switch_page`, #13163 container keys,
#12844 disabled-widget errors) shipped in
[#16711](https://github.com/streamlit/streamlit/pull/16711) (merged
2026-08-29).

September 4 (first pass): re-checked the same surface plus the AppTest PRs
above against `origin/develop`
[`480f48ecf6`](https://github.com/streamlit/streamlit/commit/480f48ecf6f8b5209cbb51dcdc3bdbaee150bd1a),
including the February–June coverage and `format_func` fixes. Open
`feature:app-testing` issues are still #10550, #9242, #9204, #9139, and #9786.

September 4 (this pass): live AppTest probes of public `st.*` commands, proto
unions, forms, fragments, dialogs, session_state, cache, and `get()`. Unfiled
work is F1–F9 and C1–C12 above; implement via the [PR queue](#pr-queue)
starting at **P0.1**.
