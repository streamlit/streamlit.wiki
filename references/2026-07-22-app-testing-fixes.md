# AppTest issue verification and recommended fixes

This document started as an investigation of thirteen open Streamlit issues
related to `streamlit.testing.v1.AppTest`, checked against `origin/develop` at
commit [`0aba4dab0b`](https://github.com/streamlit/streamlit/commit/0aba4dab0b12ae82f6b1496db4c8d560e8443026)
on July 22, 2026.

It was updated on **August 29, 2026** against current `develop` and the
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
`develop` (August 29, 2026):

- **Yes:** the filed capability or supported solution works
- **Partial:** some of the requested behavior works, but a gap remains
- **No:** the issue still reproduces or the requested capability is absent

## Current open `feature:app-testing` issues

Nine issues remain open. Several July reports were closed after
[#16123](https://github.com/streamlit/streamlit/pull/16123) (stale tree),
[#15775](https://github.com/streamlit/streamlit/pull/15775) (`src`-layout),
and [#16122](https://github.com/streamlit/streamlit/pull/16122) (multipage paths).

| Rank | Issue | Validity and current result | Complexity | Implemented? | Recommendation |
|---:|---|---|:---:|:---:|---|
| 1 | [#9814: Sidebar does not clean widgets](https://github.com/streamlit/streamlit/issues/9814) | **Likely fixed, untested.** Same stale-queue bug as #9128/#12566. Queue-clear on `SCRIPT_STARTED` is in `LocalScriptRunner`. | **1** | **Partial** | Add the login/logout regression and close. |
| 2 | [#16611: `switch_page` + custom `url_path`](https://github.com/streamlit/streamlit/issues/16611) | **Valid confirmed P3 (Aug 22, 2026).** `switch_page` hashes the filename slug; `st.Page` hashes `url_path`. Unknown hashes silently fall back to the default page. | **2** | **No** | Resolve the requested script path against pages registered on the previous run. Raise if the page is not in navigation. |
| 3 | [#13163: Support container keys](https://github.com/streamlit/streamlit/issues/13163) | **Valid papercut.** `st.container(key=...)` writes `block_proto.id`, but `Block.key` always returns `None`. | **1** | **No** | Extract the user key with `user_key_from_element_id`. Add `at.container(key=...)` / `get_by_key`. |
| 4 | [#12844: Prevent updates of disabled inputs](https://github.com/streamlit/streamlit/issues/12844) | **Partial.** [#16209](https://github.com/streamlit/streamlit/pull/16209) discards forged disabled values server-side. AppTest still accepts the interaction silently. | **1** | **Partial** | Raise immediately on disabled `set_value`/`click`. |
| 5 | [#10550: Selectbox value discrepancy](https://github.com/streamlit/streamlit/issues/10550) | **Partially valid.** After `.run()` the raw option is restored. Pre-rerun `select_index()` still stages the formatted label. Repeated-rerun crash was fixed by [#15564](https://github.com/streamlit/streamlit/pull/15564). | **3** | **Partial** | Retain raw options in testing metadata. Not a papercut. |
| 6 | [#9242: `st.fragment` incompatibility](https://github.com/streamlit/streamlit/issues/9242) | **Invalid as filed.** Fragments execute during an AppTest run. The report calls the decorated function outside the ScriptRunner. | **1** to close | **Partial** | Close the current report. Re-scope fragment-scoped reruns with #9786. |
| 7 | [#9204: `unittest.mock.patch` with `st.dialog`](https://github.com/streamlit/streamlit/issues/9204) | **Valid symptom, wrong AppTest owner.** `patch("foo.dummy_func")` imports and executes `foo.py` before AppTest exists. | **2** | **No** | Document the helper-module workaround. Not an AppTest tree fix. |
| 8 | [#9139: Cache crosses AppTest instances](https://github.com/streamlit/streamlit/issues/9139) | **Valid.** Data/resource cache registries are module-level singletons. | **4** | **No** | Scope registries to Runtime/AppTest. Abandoned [#9993](https://github.com/streamlit/streamlit/pull/9993) shows the refactor. |
| 9 | [#9786: Dialog inner buttons do not execute](https://github.com/streamlit/streamlit/issues/9786) | **Valid capability gap.** Highest signal (24 👍). Full-script rerun leaves the dialog branch inactive. | **5** | **No** | Browser-only until fragment/dialog-scoped reruns exist. Do not paper over with a widget wrapper. |

### Closed since the July 22 audit

| Issue | Resolution |
|---|---|
| [#12566](https://github.com/streamlit/streamlit/issues/12566), [#9128](https://github.com/streamlit/streamlit/issues/9128) | Fixed by [#16123](https://github.com/streamlit/streamlit/pull/16123). Regression tests are in `app_test_test.py`. |
| [#13909](https://github.com/streamlit/streamlit/issues/13909) | Fixed by [#15775](https://github.com/streamlit/streamlit/pull/15775). `modified_sys_path` inserts the script directory. |
| [#8154](https://github.com/streamlit/streamlit/issues/8154), [#8429](https://github.com/streamlit/streamlit/issues/8429) | Closed. `switch_page()` from the entrypoint is the supported multipage path. |

## Product-spec alignment

The July 16 toolkit spec says AppTest's first milestone is **fidelity and
semantic identity**, not more typed wrappers:

1. Phase 0: every labeled issue gets a regression test, or is closed / marked
   browser-only.
2. Phase 1: tree/state/path/cache correctness; reject impossible interactions;
   expose keys; add typed/universal semantic queries and a snapshot.
3. Capability registry instead of silent `UnknownElement.value` pretenses.
4. Dialogs, fragments, charts, media, and custom-component JS belong in
   `streamlit.testing.e2e` until AppTest has a real scoped-rerun model.

Adding wrappers for `progress`, `html`, `link_button`, `page_link`, `form`,
`popover`, or charts is easy and **should wait** until keys, fail-loud
interactions, and page resolution are in place.

### Missing command coverage (not a crash list)

`parse_tree_from_messages` dispatches the common widgets and display elements.
Everything else becomes `UnknownElement`. That is acceptable if inspection does
not crash.

Partially written today:

- `Space` class exists but is not wired in `parse_tree` and has no `at.space`.
- `st.pagination` already calls `save_for_app_testing` but has no AppTest wrapper.
- Interactive `st.dataframe` stores `.key`, but `ElementList` is not callable
  (`at.dataframe("key")` fails). `#12199` itself is closed.

Inspectable-only (do not invent click/select APIs): `progress`, `html`,
`link_button`, `page_link`, `help`, `balloons`, `snow`, `form`, `popover`,
charts, `audio`, `video`.

Interactive later, following existing widget patterns: `pagination`,
`audio_input`, `camera_input`.

Architectural: dialog/fragment inner interactions, per-AppTest cache isolation,
pre-rerun raw `format_func` values.

## Suggested implementation sequence

Compatibility and papercuts first (keep the diff small). **Items 1–5 shipped in
[#16711](https://github.com/streamlit/streamlit/pull/16711):**

1. Harden unknown-element inspection so `.run()` / `.value` cannot crash an app
   that uses unimplemented commands.
2. `#9814` regression for stale sidebar/main widgets.
3. `#16611` page-hash resolution + raise on unknown navigation page.
4. `#13163` `Block.key` and key lookup (`container` / `get_by_key`).
5. `#12844` raise on disabled widget updates.

Then, separately:

6. Close or document `#9242` and `#9204`.
7. Semantic queries (`label`/`text`) and `snapshot()`.
8. Capability registry + generated support matrix.
9. `#10550` raw option metadata.
10. `#9139` cache isolation.
11. `#9786` with the broader toolkit / E2E layer.

## Main technical findings (still accurate)

### Stale-tree fix landed; `#9814` still needs a test

Issues #9128, #12566, and #9814 shared one lifecycle bug: AppTest accumulated
deltas across internal `st.rerun()` iterations. `LocalScriptRunner` now clears
the forward-message queue on `SCRIPT_STARTED`, matching `AppSession`. #9128 and
#12566 have regressions. #9814 does not.

### Cache isolation requires more than a new storage manager

AppTest creates a new in-memory cache storage manager per mock Runtime, but the
data-cache and resource-cache registries are module-level singletons. A correct
fix should move those registries onto Runtime. Clearing globals is not isolation.

### Dialog and fragment interaction is architectural

Initial fragment contents already execute in AppTest. What is missing is the
frontend-like fragment rerun path. Treat `#9786` as browser-only until that
model exists. Apps that *contain* dialogs must still `.run()` without crashing.

### `switch_page` identity is filename-based

```python
_, page_name = page_icon_and_name(Path(page_path_str))
self._page_hash = calc_hash(page_name)
```

`st.Page._script_hash` is `calc_hash(self._url_path)`. After the first run,
`PagesManager.get_pages()` has `script_path` and `page_script_hash`. Resolve
against that registry instead of recomputing a filename hash.

## Verification scope

July 22: issue reproductions and inspection only; no source changes.

August 29: re-checked issue state, `element_tree.py` / `app_test.py` /
`local_script_runner.py`, the product spec, and the open
`feature:app-testing` label. Compatibility papercuts (unknown-element
inspection, #9814 regression, #16611 `switch_page`, #13163 container keys,
#12844 disabled-widget errors) are in
[#16711](https://github.com/streamlit/streamlit/pull/16711).
