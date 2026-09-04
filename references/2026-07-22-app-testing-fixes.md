# AppTest issue verification and recommended fixes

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

The ranking represents recommended engineering priority, considering current
validity, impact, complexity, overlap with other reports, and whether an
implementation is already available.

## Compatibility principle

AppTest must be able to **run any Streamlit app** even when some elements or
interactions are unsupported. A chart, dialog, fragment, pagination widget, or
unknown proto variant must not crash tree parsing or `.run()`. Unsupported
interactions should fail with a clear error, not a `KeyError`, silent no-op, or
wrong-page fallback.

[#16711](https://github.com/streamlit/streamlit/pull/16711) landed that bar for
unknown-element inspection: `UnknownElement.value` reads `value` / `body` /
`text` / `label` instead of crashing, and unknown nodes with an `id` expose
`.key` and Session State. Disabled-widget updates raise public
`AppTestError` (from `streamlit.testing.v1`).

Do **not** treat missing typed wrappers as a compatibility bug. `UnknownElement`
is the forward-compatible fallback. The product spec prefers a capability
registry (interactive / inspectable / browser-only) over adding a class for
every command.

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

## Current open `feature:app-testing` issues

Five issues remain open. Compatibility papercuts from the July audit closed in
[#16711](https://github.com/streamlit/streamlit/pull/16711). Earlier July
reports closed after [#16123](https://github.com/streamlit/streamlit/pull/16123)
(stale tree), [#15775](https://github.com/streamlit/streamlit/pull/15775)
(`src`-layout), and [#16122](https://github.com/streamlit/streamlit/pull/16122)
(multipage paths). June reports for CCv2 discovery and
`download_button` / `image` wrappers closed in
[#15488](https://github.com/streamlit/streamlit/pull/15488) and
[#15528](https://github.com/streamlit/streamlit/pull/15528).

| Rank | Issue | Validity and current result | Complexity | Implemented? | Recommendation |
|---:|---|---|:---:|:---:|---|
| 1 | [#10550: Selectbox value discrepancy](https://github.com/streamlit/streamlit/issues/10550) | **Partially valid.** After `.run()` the raw option is restored. Pre-rerun `select_index()` still stages the formatted label. Repeated-rerun crash was fixed by [#15564](https://github.com/streamlit/streamlit/pull/15564). | **3** | **Partial** | Retain raw options in testing metadata. Not a papercut. |
| 2 | [#9242: `st.fragment` incompatibility](https://github.com/streamlit/streamlit/issues/9242) | **Invalid as filed.** Fragments execute during an AppTest run. The report calls the decorated function outside the ScriptRunner. [#16752](https://github.com/streamlit/streamlit/pull/16752) also persists `MemoryFragmentStorage`, so a callback can `st.rerun("key")` against a `@st.fragment(key=...)` registered on an earlier `.run()`. | **1** to close | **Partial** | Close the current report. Re-scope fragment-scoped *widget* reruns with #9786. |
| 3 | [#9204: `unittest.mock.patch` with `st.dialog`](https://github.com/streamlit/streamlit/issues/9204) | **Valid symptom, wrong AppTest owner.** `patch("foo.dummy_func")` imports and executes `foo.py` before AppTest exists. | **2** | **No** | Document the helper-module workaround. Not an AppTest tree fix. |
| 4 | [#9139: Cache crosses AppTest instances](https://github.com/streamlit/streamlit/issues/9139) | **Valid.** Data/resource cache registries are module-level singletons. | **4** | **No** | Scope registries to Runtime/AppTest. Abandoned [#9993](https://github.com/streamlit/streamlit/pull/9993) shows the refactor. |
| 5 | [#9786: Dialog inner buttons do not execute](https://github.com/streamlit/streamlit/issues/9786) | **Valid capability gap.** Highest signal (24 👍). Full-script rerun leaves the dialog branch inactive. [#16752](https://github.com/streamlit/streamlit/pull/16752) does not change this: widget `.click()` still starts a full script run, so the opener is no longer "just clicked." | **5** | **No** | Browser-only until fragment/dialog-scoped reruns exist. Do not paper over with a widget wrapper. |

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

Closed shortly before the July audit (same AppTest surface, already on `develop`
then):

| Issue | Resolution |
|---|---|
| [#15484](https://github.com/streamlit/streamlit/issues/15484) | Fixed by [#15488](https://github.com/streamlit/streamlit/pull/15488). AppTest discovers installed CCv2 components once per instance. |
| [#9003](https://github.com/streamlit/streamlit/issues/9003) | Fixed by [#15528](https://github.com/streamlit/streamlit/pull/15528). Typed `at.download_button` and `at.image` wrappers. |

## Shipped AppTest PRs

Verified on current `develop`. Dates are merge dates.

### [#15488](https://github.com/streamlit/streamlit/pull/15488) — Discover installed CCv2 components (2026-06-09)

Closes [#15484](https://github.com/streamlit/streamlit/issues/15484).

`AppTest` constructs its own `BidiComponentManager` but originally never called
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
   Path/import/stale-tree issues closed in #15775 / #16122 / #16123. CCv2
   discovery and `download_button` / `image` wrappers closed in #15488 / #15528.
2. Phase 1: tree/state/path/cache correctness; reject impossible interactions;
   expose keys; add typed/universal semantic queries and a snapshot.
   Keys, fail-loud disabled interactions, and page resolution shipped in
   #16711. Keyed fragment *callback* reruns shipped in #16752. Cache isolation
   (#9139) and raw `format_func` options (#10550) have not.
3. Capability registry instead of silent `UnknownElement.value` pretenses.
   Inspection no longer crashes; a registry is still future work.
4. Dialogs, fragment-scoped *widget* reruns, charts, media, and
   custom-component JS belong in `streamlit.testing.e2e` until AppTest has a
   real scoped-rerun model.

Adding wrappers for `progress`, `html`, `link_button`, `page_link`, `form`,
`popover`, or charts is easy and **should wait** until semantic queries and
the remaining Phase 1 items (#10550 raw options, #9139 cache isolation) are
in place. `download_button` and `image` already have wrappers from #15528.

App authors (and agents writing app tests) should follow the bundled skill
from #15605: `references/testing.md` under `developing-with-streamlit`.

### Missing command coverage (not a crash list)

`parse_tree_from_messages` dispatches the common widgets and display elements,
including `download_button` and `imgs` (#15528). Everything else becomes
`UnknownElement`. That is acceptable: inspection does not crash after #16711.

Partially written today:

- `Space` class exists but is not wired in `parse_tree` and has no `at.space`.
- `st.pagination` already calls `save_for_app_testing` but has no AppTest wrapper.
- Interactive `st.dataframe` stores `.key`, and `ElementList` is now callable
  (`at.dataframe("key")` works). `#12199` itself is closed.

Shipped typed wrappers (do not re-open as coverage gaps): `download_button`,
`image`.

Inspectable-only (do not invent click/select APIs): `progress`, `html`,
`link_button`, `page_link`, `help`, `balloons`, `snow`, `form`, `popover`,
charts, `audio`, `video`. CCv2 components *declare and resolve* under AppTest
(#15488); their JS still needs Playwright.

Interactive later, following existing widget patterns: `pagination`,
`audio_input`, `camera_input`.

Architectural: dialog/fragment inner widget interactions, per-AppTest cache
isolation, pre-rerun raw `format_func` values.

## Suggested implementation sequence

Already on `develop`:

1. Harden unknown-element inspection so `.run()` / `.value` cannot crash an app
   that uses unimplemented commands. (#16711)
2. `#9814` regression for stale sidebar/main widgets. (#16123 lifecycle,
   #16711 regression)
3. `#16611` page-hash resolution + raise on unknown navigation page. (#16711;
   entrypoint/`switch_page` contract in #16122)
4. `#13163` `Block.key` and key lookup (`container` / `get_by_key`). (#16711)
5. `#12844` raise on disabled widget updates. (#16711)
6. `#13909` script-directory `sys.path`. (#15775)
7. `#15484` CCv2 component discovery. (#15488)
8. `#9003` `download_button` / `image`. (#15528)
9. Persist `MemoryFragmentStorage` across `.run()` for keyed `st.rerun("key")`.
   (#16752)
10. App-author AppTest skill. (#15605, refreshed in #16759)

Then, separately:

11. Close or document `#9242` and `#9204`.
12. Semantic queries (`label`/`text`) and `snapshot()`.
13. Capability registry + generated support matrix.
14. `#10550` raw option metadata.
15. `#9139` cache isolation.
16. `#9786` with the broader toolkit / E2E layer.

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
contents already execute in AppTest.

What is still missing is the frontend-like fragment rerun path for *widget*
interaction inside a fragment or dialog. Treat `#9786` as browser-only until
that model exists. Apps that *contain* dialogs must still `.run()` without
crashing (unknown-element inspection in #16711 covers unimplemented dialog
chrome).

### Cache isolation requires more than a new storage manager

AppTest creates a new in-memory cache storage manager per mock Runtime, but the
data-cache and resource-cache registries are module-level singletons. A correct
fix should move those registries onto Runtime. Clearing globals is not isolation.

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

## Verification scope

July 22: issue reproductions and inspection only; no source changes.

August 29: re-checked issue state, `element_tree.py` / `app_test.py` /
`local_script_runner.py`, the product spec, and the open
`feature:app-testing` label. Compatibility papercuts (unknown-element
inspection, #9814 regression, #16611 `switch_page`, #13163 container keys,
#12844 disabled-widget errors) shipped in
[#16711](https://github.com/streamlit/streamlit/pull/16711) (merged
2026-08-29).

September 4: re-checked the same surface plus the eight PRs above against
`origin/develop` [`480f48ecf6`](https://github.com/streamlit/streamlit/commit/480f48ecf6f8b5209cbb51dcdc3bdbaee150bd1a).
Open `feature:app-testing` issues are still #10550, #9242, #9204, #9139, and
#9786. Remaining work is documentation/close for #9242/#9204, `#10550` raw
options, `#9139` cache isolation, and `#9786` scoped reruns.
