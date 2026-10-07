# Implementation plan: AppTest drops page-persistent widget state on a same-page rerun

Issue: https://github.com/streamlit/streamlit/issues/17249

Do not change `script_runner.py` or `session_state.py`. The cleanup rule is correct. AppTest feeds it an empty current page.

## Bug summary and reproduction notes

`streamlit.testing.v1.AppTest` drops `persist_state="page"` widget values on a same-page rerun. Hiding a keyed widget and showing it again on the same page returns the default (`""` for `st.text_input`) even though `st.session_state` still held the value while the widget was hidden. A browser session keeps the value.

The bug is AppTest-only. A browser session keeps one `PagesManager` for the `AppSession` (`lib/streamlit/runtime/app_session.py` lines 234-236), so a same-page rerun does not enter the page-change branch. Phase 4 QA is skipped (see below).

Reproduction (fails today on the final assert):

```python
from streamlit.testing.v1 import AppTest

at = AppTest.from_string("""
import streamlit as st
if st.toggle("Show", key="show"):
    st.text_input("SKU", key="sku", persist_state="page")
""").run()
at.toggle[0].set_value(True).run()
at.text_input[0].set_value("SKU-42").run()
at.toggle[0].set_value(False).run()
assert at.session_state["sku"] == "SKU-42"
at.toggle[0].set_value(True).run()
assert at.text_input[0].value == "SKU-42"  # actual: ""
```

What each run does:

1. Show + set `"SKU-42"` registers the widget on the real page hash (installed by `ScriptRunContext.reset` during that run).
2. Hide still keeps the user key. End-of-run cleanup runs after `reset`, so the current hash is the real page hash and `persist_state="page"` preserves the value.
3. Show again builds a new `PagesManager` whose current hash is `""`. ScriptRunner treats that as a page change and deletes the preserved key before `reset` installs the real hash. The widget mounts at its default. A pending reset makes a resent value fall back to `""`.

`persist_state="session"` ignores the page hash and already survives. Omitting `persist_state` is supposed to reset, the same as any other stale widget.

The same empty current hash resets keyed `st.tabs(..., key=..., on_change="rerun")`. The false page-change cleanup's widget-id set does not include the tab (AppTest serializes `Widget` nodes only; a tab is a `Block`), so the tab's stored label is deleted before the script and the container returns to the default tab.

## Root cause

`AppTest._run` builds a new `PagesManager` on every `.run()`:

```507:534:lib/streamlit/testing/v1/app_test.py
        # Reset to ensure st.navigation works correctly regardless of prior test state.
        PagesManager.uses_pages_directory = None
        pages_manager = PagesManager(
            self._script_path, script_cache, setup_watcher=False
        )
        ...
            self._tree = script_runner.run(
                widget_state, self.query_params, timeout, self._page_hash
            )
```

That manager starts here:

```46:50:lib/streamlit/runtime/pages_manager.py
        self._main_script_hash: PageHash = calc_hash(main_script_path)
        self._script_cache = script_cache
        self._intended_page_script_hash: PageHash | None = None
        self._intended_page_name: PageName | None = None
        self._current_page_script_hash: PageHash = ""
```

`ScriptRunContext.page_script_hash` is that field (`lib/streamlit/runtime/scriptrunner_utils/script_run_context.py` lines 251-252). `LocalScriptRunner` subclasses `ScriptRunner` and passes `page_hash` through as `RerunData.page_script_hash` (`lib/streamlit/testing/v1/local_script_runner.py` lines 174-178). `ScriptRunner._run_script` then does:

```642:710:lib/streamlit/runtime/scriptrunner/script_runner.py
            self._pages_manager.set_script_intent(
                rerun_data.page_script_hash, rerun_data.page_name
            )
            active_script = self._pages_manager.get_initial_active_script(
                rerun_data.page_script_hash
            )
            ...
            page_script_hash = (
                active_script["page_script_hash"]
                if active_script is not None
                else main_page_info["page_script_hash"]
            )

            ctx = self._get_script_run_ctx()
            previous_page_script_hash = ctx.page_script_hash
            if previous_page_script_hash != page_script_hash:
                ...
                self._session_state.on_script_finished(widget_ids)

            ctx.reset(
                ...
                page_script_hash=page_script_hash,
                ...
            )
```

`get_initial_active_script` treats a missing request as the main-script file hash:

```107:113:lib/streamlit/runtime/pages_manager.py
    def get_initial_active_script(self, page_script_hash: PageHash) -> PageInfo | None:
        return {
            "script_path": self.main_script_path,
            "page_script_hash": page_script_hash
            or self.main_script_hash,  # Default Hash
        }
```

`AppTest._page_hash` stays `""` until `switch_page()` (`app_test.py` lines 298 and 668). So every same-page `.run()` compares previous `""` with `calc_hash(main_script_path)` and takes the page-change branch **before** `ctx.reset` writes the real hash.

Page scope keeps a value only when the widget's recorded page equals the current hash:

```466:473:lib/streamlit/runtime/state/session_state.py
    def should_preserve(self, widget_id: str, current_page: str) -> bool:
        scope = self._scopes.get(widget_id)
        if scope == "session":
            return True
        if scope == "page":
            return self._widget_pages.get(widget_id) == current_page
        return False
```

`mark_page_switch_drops` (lines 491-518) flags a page-scoped widget and returns its user key when `widget page != current_page`. `_remove_stale_widgets` (lines 1416-1474) calls both with `ctx.page_script_hash`. On the show run that hash is still `""`, which never matches the hash recorded on the previous run, so the preserved user key is deleted and a pending reset is set. The next mount returns `""`.

The hide run keeps the value because its end-of-run `on_script_finished` (`script_runner.py` lines 1001-1011, via `LocalScriptRunner._on_script_finished`) happens after `reset`, when the hash is real.

Session scope returns `True` from `should_preserve` without reading the page. `persist_state=None` is not tracked and is removed as a normal stale widget.

Keyed tabs: `ElementTree.get_widget_states` only appends `Widget` nodes (`lib/streamlit/testing/v1/element_tree.py` lines 3218-3244). `Tab` is a `Block` (line 3008). `st.tabs` with `on_change="rerun"` registers a real widget id on the tab container (`lib/streamlit/elements/layouts.py` lines 1097-1123 and 1170-1171) but that id is not in the pre-run widget-id set (`script_runner.py` lines 670-694). The false page-change cleanup deletes it before the script.

## Relevant existing patterns

- **Public setter already exists.** `PagesManager.set_current_page_script_hash` (lines 89-90) is what `ScriptRunContext.reset` and `set_mpa_v2_page` use (`script_run_context.py` lines 263-265 and 290). Do not add a constructor argument. `PagesManager.__init__` accepts `**kwargs` and ignores them (lines 38-43); do not pass the hash that way.
- **Per-run manager is intentional.** `PagesManager.uses_pages_directory = None` immediately before construction (`app_test.py` line 508) re-detects a `pages/` directory (`pages_manager.py` lines 60-63). Reusing one manager across runs would skip that reset. Session state already lives on the `AppTest` instance (`app_test.py` lines 290-293). The finished page hash should too, next to `_page_hash`, the same way `_fragment_storage` and `_registered_pages` survive across runs (lines 299-308).
- **Finished hash is not `_page_hash`.** `st.switch_page()` inside the script updates the manager via `ctx.set_mpa_v2_page` (`lib/streamlit/commands/navigation.py` line 497) and does not write `AppTest._page_hash`. `AppTest.switch_page` is the only writer of `_page_hash` (line 668). Read `pages_manager.current_page_script_hash` after `script_runner.run` returns.
- **Navigation hash vs file hash.** `Page._script_hash` is `calc_hash(self._url_path)` (`lib/streamlit/navigation/page.py` lines 509-510). The public `url_path` property is `""` for the default page (lines 433-436), but the hash uses the private `_url_path` (inferred filename, or an explicit `url_path`). `_mpa_v1` (`script_runner.py` lines 143-180) and `st.navigation` both end in `set_mpa_v2_page`. A later run with `_page_hash == ""` still compares against `calc_hash(main_script_path)` because of `get_initial_active_script`. Seeding the **current** hash with the finished navigation hash is what makes `should_preserve` match. Seeding it with the requested/file hash would make those two differ and drop the value.
- **Browser keeps one manager.** `AppSession.__init__` constructs `PagesManager` once (lines 234-236). Do not change that.
- **Tests to follow, not duplicate.** `PersistStatePreservationTest` in `lib/tests/streamlit/runtime/state/session_state_test.py` (line 4125) calls `_remove_stale_widgets` directly. Leave it. Add AppTest coverage beside `test_switch_page_widgets` (`lib/tests/streamlit/testing/app_test_test.py` lines 407-415) and `test_switch_page_preserves_main_script_for_page_links` (lines 385-404, `tmp_path` multipage fixture). `persist_state` behavior to lock in is the docstring at `lib/streamlit/elements/widgets/text_widgets.py` lines 650-659: `None` resets when the widget stops rendering or the page changes; `"page"` survives a same-page hide and is discarded on a page switch (not restored on return); `"session"` survives a page switch.
- **Tab selection in AppTest.** There is no `Tab.set_value`. The key lives on the tab container (`test_tabs_key_lives_on_tab_container`, `element_tree_test.py` lines 2577-2597). Set `at.session_state["section"]` (same pattern as `app_test_test.py` line 929) and assert `at.get_by_key("section").proto.tab_container.default_tab_index` (`layouts.py` line 1168). `Block.Tab` only has `label` (`proto/streamlit/proto/Block.proto` lines 188-190); do not read `at.tabs[i].proto.open`.

## Files to create or modify

Modify:

- `lib/streamlit/testing/v1/app_test.py` — store the finished page hash and seed each new `PagesManager`.
- `lib/tests/streamlit/testing/app_test_test.py` — the six cases below.

Do not modify:

- `lib/streamlit/runtime/scriptrunner/script_runner.py`
- `lib/streamlit/runtime/state/session_state.py`
- `lib/streamlit/runtime/pages_manager.py` (the setter is enough)
- frontend, protobufs, e2e tests

No new production modules.

## Implementation steps

1. In `AppTest.__init__`, next to `self._page_hash = ""` (line 298), add:

   ```python
   self._page_hash = ""
   # Hash installed by the previous run after navigation. A new PagesManager
   # starts at "" and ScriptRunner treats that as a page change.
   self._finished_page_script_hash = ""
   ```

   Type it as `str`. First run stays `""`, which matches today's constructor.

2. In `_run`, keep the per-run `uses_pages_directory = None` reset and the new `PagesManager(...)` (lines 507-511). Immediately after construction, before `LocalScriptRunner(...)`:

   ```python
   pages_manager.set_current_page_script_hash(self._finished_page_script_hash)
   ```

   Use the existing setter. Do not assign `_current_page_script_hash` from `AppTest`. Do not add a `PagesManager` parameter.

3. Keep passing `self._page_hash` as the requested page:

   ```python
   self._tree = script_runner.run(
       widget_state, self.query_params, timeout, self._page_hash
   )
   ```

   Do not pass `_finished_page_script_hash` here. `switch_page()` writes the destination into `_page_hash` (line 668). If current and requested were both that destination, `_run_script` would skip the page-change branch, including query-param filtering (`script_runner.py` lines 678-691).

4. After `script_runner.run` returns (it returns even when the script recorded an exception on the tree), and before the method returns `self`:

   ```python
   self._finished_page_script_hash = pages_manager.current_page_script_hash
   ```

   This is the url-path hash once `_mpa_v1` / `st.navigation` has called `set_mpa_v2_page`. It is not `self._page_hash`. Place it next to the existing `self._tree = ...` assignment (line 533) so a timeout that raises out of `run` leaves the previous hash in place.

5. Do not reuse the `PagesManager` instance. Do not change widget serialization to include tabs. Once same-page reruns stop taking the pre-run page-change branch, end-of-run cleanup uses `widget_ids_this_run`, which includes the tab id registered during the script.

After this seed, a single-file same-page rerun compares the previous finished hash (`calc_hash(script path)`, installed by `reset`) with the same hash from `get_initial_active_script("")`. The page-change branch does not run. A real `AppTest.switch_page` still compares the origin finished hash with the destination hash in `_page_hash`, so the branch runs.

## Test strategy

Unit tests only, in `lib/tests/streamlit/testing/app_test_test.py`. New tests are pytest functions with a short docstring, full annotations, and top-level imports. The file already imports `AppTest`, `Path`, and `pytest`. Prefer `AppTest.from_string` / `from_function` for single-script cases and a `tmp_path` app for multipage cases (do not edit `test_data/main.py`; `test_switch_page_widgets` shares it).

Run:

```bash
uv run pytest lib/tests/streamlit/testing/app_test_test.py -k "page_persist or keyed_tabs_on_change or switch_page_widgets"
```

`test_switch_page_widgets` must still pass (slider resets to `0` after leaving the page and coming back).

**E2E is skipped.** This is AppTest-only. The browser path already uses one `PagesManager` per `AppSession` and does not take the false page-change branch. No Playwright test would fail before the fix or guard the regression.

Cases:

1. **`from_string` same-page hide/show, `persist_state="page"`, keeps the value.** The issue repro. After hide, `at.session_state["sku"] == "SKU-42"`. After show, `at.text_input[0].value == "SKU-42"`.

2. **`persist_state="session"` keeps the value.** Same script and toggle sequence. After show, the text input is `"SKU-42"`.

3. **`persist_state` omitted resets.** Same sequence with no `persist_state` argument. After hide, `"sku"` is not in `at.session_state`. After show, `at.text_input[0].value == ""`.

   Cases 1-3 may be one `@pytest.mark.parametrize` over the argument text and the expected show-again value. Case 3's "absent while hidden" assert stays only on the omitted-parameter case.

4. **`switch_page` clears page persistence and keeps session persistence, after `.run()`.** `tmp_path` main script with two keyed text inputs, `persist_state="page"` and `persist_state="session"`, plus `pages/other.py`. Set both values, then `at.switch_page("pages/other.py").run()`. Assert the page key is absent and the session key is still the entered value. Switch back to `main.py` and `.run()`: the page widget is the default `""` (not restored; docstring lines 654-657) and the session widget is the entered value. Assert only after `.run()`. Do not assert that the destination script cannot read the page key; mid-run it still can, matching browser cleanup order (pre-run cleanup uses the origin hash; end-of-run cleanup uses the destination hash).

5. **Keyed `st.tabs(..., on_change="rerun")` survives a child widget run.** Single-file app:

   ```python
   a, b = st.tabs(["A", "B"], key="section", on_change="rerun")
   if b.open:
       st.text_input("Note", key="note")
   ```

   First `.run()` has no text input (`b.open` is false). `at.session_state["section"] = "B"` then `.run()`. `at.text_input[0].set_value("kept").run()`. Assert `at.session_state["section"] == "B"`, `at.get_by_key("section").proto.tab_container.default_tab_index == 1`, and `at.text_input[0].value == "kept"`.

6. **`pages/` same-page hide/show keeps page persistence.** `tmp_path` with `app.py` (the issue toggle + `persist_state="page"` script) and a `pages/` directory containing another `.py` file so `PagesManager.uses_pages_directory` is true and `_mpa_v1` runs. Do not call `switch_page`. Same hide/show sequence as case 1. Assert the text input is `"SKU-42"` after it is shown again. This is the case where the finished hash is `calc_hash` of the page's private `_url_path` (for `app.py`, the inferred name `"app"`) while a run with `_page_hash == ""` compares against `calc_hash` of the absolute script path. An `st.navigation` script that calls `set_mpa_v2_page` is the same hash split; the `pages/` fixture is the one to commit because it also goes through `_mpa_v1`.

Do not add more `PersistStatePreservationTest` cases.

## Whether Phase 4 QA is warranted

No. Localized AppTest backend-only change; the browser session already preserves this state.

## Branch

Current branch is `lukasmasuch/9t5v4`. `git log origin/develop..HEAD --oneline` is empty. `git rev-list --left-right --count origin/develop...HEAD` is `2 0`: `origin/develop` (`b8a155fb43`) is two commits ahead, and this branch has no unique commits. HEAD is `54a724829e`. `git status -sb` shows a clean tracked tree.

Do not implement on `lukasmasuch/9t5v4`. It is a workspace branch. Create `fix/apptest-page-persist-rerun` from `origin/develop`, per `wiki/pull-requests.md` (`{type}/{brief-description}`, kebab-case, no issue number).

## Risks

- **Query params on a real page switch.** The page-change branch filters bindings with `valid_script_hashes = {main_script_hash, requested_page_hash}` before `reset` (`script_runner.py` lines 678-691, `query_params.py` `populate_from_query_string` lines 768-818). Seeding **current** with the previous finished hash keeps that branch for `switch_page`. Seeding current with the requested hash makes current and target identical and skips the filter. Do not do that.
- **`pages/` same-page reruns can still enter that branch.** Finished hash is `Page._script_hash` (`calc_hash(self._url_path)`). Requested `""` becomes `main_script_hash` (`calc_hash(absolute path)`). They differ, so ScriptRunner still calls `on_script_finished` before `reset`. `persist_state="page"` still survives because cleanup reads the seeded current hash, which matches the widget. This is already how every AppTest rerun behaves today (current starts at `""`), so the seed does not newly drop query params. Page-body `bind="query-params"` widgets record `active_script_hash` from `Page.run`'s `run_with_active_hash(self._script_hash)` (`page.py` line 496), which is not `main_script_hash`, so that pre-existing filter can still drop them on a `pages/` same-page rerun. Keyed tabs on a `pages/` app can still be deleted by that pre-run widget-id set. Case 5 is single-file, where the hashes match and the branch does not run. Do not fix the residual by seeding current with the file-path hash (that drops `persist_state="page"`). If a follow-up test shows the query-param drop and it should be fixed here, pass `_finished_page_script_hash` as the requested page **only when `self._page_hash == ""`**. Leave `switch_page`'s `_page_hash` as the request. That is optional and outside the verified fix.
- **Mid-run visibility.** On a real page switch, pre-run cleanup still sees the origin hash, so the destination script can read the old page-scoped key. End-of-run cleanup sees the destination hash (`set_mpa_v2_page` during the run) and drops it. Assert after `.run()` only.
- **Url-path hash vs file-path hash.** Store `pages_manager.current_page_script_hash` after the run, not `self._page_hash`. Case 6 is the guard. A single-file app's finished hash is the file hash from `reset`, so case 1 does not cover this split.
