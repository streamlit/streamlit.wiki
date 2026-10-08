# Implementation plan: AppTest loses imported `st.components.v2` definitions (#17216)

Do not implement module-name prefixing, a process-global definition cache, or a change to `AppTest._run`'s manager lifetime. The fix is mount-time registration of the original `html` / `css` / `js` strings onto the runtime manager the mount is about to read.

## Bug summary and reproduction notes

GitHub issue [#17216](https://github.com/streamlit/streamlit/issues/17216) (confirmed, P3): an inline `st.components.v2.component(...)` defined in an imported module renders under `streamlit run`, and under the first `AppTest` in a process, but every later `AppTest` records `StreamlitAPIException: Component '<name>' is not registered.` (`error_id=bidi-component-not-registered`). Importing that module before any `AppTest` makes the first one fail too. A component defined in the script body, or inside `AppTest.from_function`, still works, because `component()` runs again on every script execution.

`streamlit run` does not hit this. `Runtime.__init__` calls `discover_and_register_components()` once and keeps that `BidiComponentManager` for the process (`lib/streamlit/runtime/runtime.py`). The script then imports the module while that runtime exists, so `component()` registers into the manager the mount reads.

Repros already live under `work-tmp/issue-17216/`. Run each file in its own process (the bug is process-level module and registry state):

```bash
uv run pytest work-tmp/issue-17216/<file> --noconftest -o addopts= -p no:cacheprovider --tb=short -q
```

Verified against the current code and those files:

| File | What it does | Current result |
| --- | --- | --- |
| `test_sequential.py` | Two `AppTest.from_file("app.py")`. `app.py` imports `issue17216_greeting`, which calls `component("greeting", html=..., css=..., js=...)` at import. | First run renders `html_content == "<p>hi</p>"` plus the inline CSS/JS. Second raises `bidi-component-not-registered` from `greeting(key="g")` → `_mount_component` → `BidiComponentMixin._bidi_component`. |
| `test_import_before.py` | Imports `issue17216_greeting` before any `AppTest`. | The only `AppTest` fails the same way. |
| `test_control.py` | Component defined in `app_inline.py`'s body, and one defined inside `AppTest.from_function`. | Both render on a second `AppTest`. |
| `test_same_instance.py` | Second `.run()` on the same `AppTest`. | Still renders. |
| `test_file_backed.py` | Patched manifest for `issue17216_pkg.demo` with `asset_dir`. Module calls `component(..., css="style.css", js="script.js")` at import. | First instance resolves `style.css` / `script.js`. Second does **not** raise. Discovery already inserted a placeholder, so `get()` succeeds and the proto is empty: `placeholder=True`, `html=None`, `css_url=None`, `js_url=None`, `html_content=""`. |
| `test_file_import_before.py` | Imports the file-backed module before any runtime. | Import raises `StreamlitAPIException` (`error_id=component-missing-asset-dir`): must be declared in `pyproject.toml` with `asset_dir` to use file-backed css. The failed import is not left in `sys.modules`. A later `AppTest` that discovered the manifest still registers the component during the script, because `component()` runs again. |
| `test_pdf.py` | Two `AppTest.from_function` calls that run `st.pdf`. | Same placeholder failure. `streamlit-pdf` calls `component(name="streamlit-pdf.pdf_viewer", js="assets/index-*.js", css="assets/index-*.css", html='<div class="react-root"></div>')` at import (`streamlit_pdf/__init__.py`). The second instance has empty html/css/js and no exception. |

`st.pdf` is not a separate bug. It is the file-backed placeholder case for an installed package. `PdfMixin.pdf` imports `streamlit_pdf` and calls the cached `pdf_viewer` callable (`lib/streamlit/elements/pdf.py`).

## Root cause

Call chain today:

1. `component()` → `_create_component_callable()` → `_register_component()` in `lib/streamlit/components/v2/__init__.py`.
2. `_register_component()` sets `component_key = name` (no module prefix), then calls `get_bidi_component_manager()`.
3. `get_bidi_component_manager()` (`lib/streamlit/components/v2/get_bidi_component_manager.py`): if `Runtime.exists()`, return `Runtime.instance().bidi_component_registry`. Otherwise return a **new** `BidiComponentManager()` that nothing keeps.
4. That manager's `register(build_definition_with_validation(...))` runs, then `record_api_inputs(component_key, css, js)`. `_ApiInputs` stores only `css` and `js`, not `html`. `build_definition_with_validation` (`component_definition_resolver.py`) classifies `css`/`js` with `ComponentPathUtils.looks_like_inline_content`. Inline strings pass through. Path-like strings (`style.css`, `assets/index-*.js`) require `manager.get_component_asset_root(component_key)` and are resolved to absolute paths plus asset-relative URLs. `html` is stored verbatim; it is not path-resolved.
5. `_create_component_callable` closes over `component_key` and `isolate_styles` only. The nested `_mount_component` does not keep `html`, `css`, or `js`.
6. `_mount_component` calls `st._bidi_component(component_key, isolate_styles=isolate_styles, ...)`.
7. `BidiComponentMixin._bidi_component` (`lib/streamlit/components/v2/bidi_component/main.py`): if `get_script_run_ctx()` is `None`, return an empty `ComponentResult` and do not touch the registry. Otherwise read `Runtime.instance().bidi_component_registry`, `registry.get(component_name)`, and raise `bidi-component-not-registered` when that is `None`. A present definition is copied onto the proto (`html_content`, `css_content` / `css_url` → `css_source_path`, `js_content` / `js_url` → `js_source_path`) even when it is empty.
8. `BidiComponentDefinition.is_placeholder` is `html is None and css is None and js is None`. Manifest discovery (`ComponentManifestHandler.process_manifest`) registers exactly that: a name-only definition, while the asset root lives on the manifest handler, not on the definition. `BidiComponentRegistry.register()` overwrites a placeholder on purpose. `get()` succeeding is why file-backed mounts do not raise.

`AppTest._run` (`lib/streamlit/testing/v1/app_test.py`):

- Builds one `BidiComponentManager` per instance, calls `discover_and_register_components(start_file_watching=False)`, stores it on `self._bidi_component_manager`, and assigns `Runtime._instance` to a mock whose `bidi_component_registry` is that manager.
- Clears `Runtime._instance` after the run.
- Reruns of the same instance reuse the manager. A new `AppTest` gets a new manager.
- Python caches the helper module, so `component()` does not run again. The new manager only has discovery placeholders (installed / patched manifests) or nothing (inline names).

A "re-register only if `get()` is `None`" check fixes inline `greeting` and import-before-`AppTest`. It does **not** fix file-backed components or `st.pdf`, because the placeholder is present.

Copying absolute paths off the first manager is wrong: each manager has its own asset root, and `streamlit-pdf` passes globs (`assets/index-*.js`), which must be resolved again. Copying `_api_inputs` cannot rebuild `html`, because html was never recorded.

File-backed `component()` with no runtime still raises `component-missing-asset-dir` inside `_register_component`, before a callable exists. Leave that raise. It is an explicit non-goal. Inline `component()` with no runtime succeeds and is discarded; the callable still exists, which is the case this fix handles.

## Relevant existing patterns

- **Unconditional registration at `component()` time.** `_register_component` always `register()`s, then `record_api_inputs`. A later `component()` call in the same runtime overwrites, including a placeholder. `register()` logs a warning only when replacing a different non-placeholder (`test_register_overwrites_placeholder_without_warning`, `test_register_overwrites_real_definition_with_warning` in `lib/tests/streamlit/components/v2/test_component_registry.py`). Do not switch this path to a conditional write. Script-body definitions and a later `component()` call must still win.
- **Validation is centralized.** `BidiComponentManager.build_definition_with_validation` delegates to the module-level `build_definition_with_validation`. File-watcher updates use the same function from `_recompute_definition_from_api`, then `BidiComponentRegistry.update_component` (raises if the name is gone). That recompute preserves `html` from the definition already stored. Mount-time repair should go through the same builder on the **current** manager so path checks use that manager's `asset_dir`.
- **Registry mutations hold `BidiComponentRegistry._lock` only around the dict update.** `register`, `get`, and `update_component` take the lock for the map write or read. They do not do file IO under it. `_recompute_definition_from_api` currently holds `_api_inputs_lock` across resolution; do not copy that. The new path must build the definition before taking the registry lock, then compare-and-set under the lock.
- **AppTest discovery cache.** `test_app_test_discovers_installed_v2_components_with_file_backed_assets` in `lib/tests/streamlit/testing/element_tree_test.py` defines `component()` inside the script and asserts `scan_component_manifests` runs once across two `.run()` calls on the same instance. Leave `_run` alone so that stays true.
- **Existing AppTest CCv2 coverage does not catch this bug.** `test_v2_custom_component` in `lib/tests/streamlit/testing/app_test_test.py` defines the component inside `from_function`, so it re-registers every run (the #14274 case).
- **Direct `st._bidi_component` stays strict.** `test_unregistered_component_raises_api_exception` in `lib/tests/streamlit/components/v2/test_bidi_component.py` expects `bidi-component-not-registered`. Do not add a fallback inside `_bidi_component`. Only the callable returned by `component()` has the original strings.
- **`DeltaGeneratorTestCase`** (`lib/tests/delta_generator_test_case.py`) shares one class-level `BidiComponentManager` for the session and discovers once. `pdf_test.py` drives `st.pdf` through that shared runtime. Those tests assert component name and JSON, not asset URLs. They keep working: either `component()` already ran against that manager, or the first mount of a cached callable fills its placeholder. Do not reset that class-level manager.
- **`isolate_styles` is not registry state.** It is already closed over and passed into `_bidi_component` on every mount. Leave it there.

## Files to create or modify

Modify:

- `lib/streamlit/components/v2/component_registry.py` — add `register_if_missing_or_placeholder`.
- `lib/streamlit/components/v2/component_manager.py` — add a manager method that builds outside the lock, compare-and-sets, and records API inputs only when it wrote.
- `lib/streamlit/components/v2/__init__.py` — close over `html`, `css`, and `js` in `_mount_component`, and call the ensure helper before `st._bidi_component`.

Create:

- `lib/tests/streamlit/testing/imported_v2_component_test.py` — AppTest cases for the repro.
- Assertions next to the existing placeholder tests in `lib/tests/streamlit/components/v2/test_component_registry.py` for the compare-and-set.

Do not modify:

- `lib/streamlit/testing/v1/app_test.py` (`_run`'s per-instance manager stays).
- `lib/streamlit/components/v2/bidi_component/main.py` (`_bidi_component` lookup and the unregistered-name error stay).
- `lib/streamlit/components/v2/get_bidi_component_manager.py` (no-runtime behavior stays "return a new manager").
- `component_definition_resolver.py` (do not start path-resolving `html`).
- `_ApiInputs` (do not add `html`; the watcher already keeps html from the stored definition).
- E2E files. No `e2e_playwright/` test.

## Implementation steps

### 1. Compare-and-set on the registry

Add `BidiComponentRegistry.register_if_missing_or_placeholder(self, definition: BidiComponentDefinition) -> bool`.

Under `self._lock` only:

- `existing = self._components.get(definition.name)`.
- If `existing is not None` and `not existing.is_placeholder`, return `False` and do not write. No warning. This is the difference from `register()`, which always assigns and warns when replacing a different non-placeholder.
- Otherwise assign `self._components[definition.name] = definition` and return `True`. Replacing a placeholder is the expected discovery → API transition; do not warn, matching `register()`.

The method does no file IO and does not call `build_definition_with_validation`. Callers finish resolution first.

Leave `register()` unconditional. `_register_component` keeps calling it.

### 2. Manager helper that resolves against this manager

Add something like `BidiComponentManager.ensure_definition_if_missing_or_placeholder(self, *, component_key: str, html: str | None, css: str | None, js: str | None) -> None`.

Order:

1. `existing = self.get(component_key)`. If it is not `None` and not `existing.is_placeholder`, return. This is the fast path that skips file IO on a resolved definition (normal `streamlit run` mount, same-instance `AppTest` rerun, second mount in one run).
2. Outside any registry lock, `definition = self.build_definition_with_validation(component_key=component_key, html=html, css=css, js=js)`. That calls the existing resolver on **this** manager, so `get_component_asset_root` is this manager's manifest data. Globs and relative paths are resolved here. Do not pass absolute paths captured from a previous manager. Do not hold `_lock` or `_api_inputs_lock` across this call.
3. `wrote = self._registry.register_if_missing_or_placeholder(definition)`.
4. If `wrote`, `self.record_api_inputs(component_key, css, js)`. If not, do not record. A `component()` call or file-watcher update that landed during step 2 already stored the inputs that belong to the winning definition; overwriting `_api_inputs` with this callable's older `css`/`js` would make the next `_recompute_definition_from_api` rebuild the stale one. Html does not need to be recorded: step 3 stored it on the definition, and `_recompute_definition_from_api` copies `existing_def.html`.

Step 1 is an optimization. Step 3 is what prevents clobbering. Both stay.

`build_definition_with_validation` may raise `StreamlitAPIException` (`component-missing-asset-dir`) or `StreamlitComponentRegistryError` (bad glob, traversal). Let that propagate from the mount. Do not catch it and do not fall back to an empty proto.

An all-None `component(name)` produces a definition that stays `is_placeholder`. Each mount of that callable will rebuild it. That rebuild does no file IO and the compare-and-set still refuses to replace a non-placeholder. Do not add a process-global "already ensured" cache, and do not key one off the callable in a way that survives a manager swap incorrectly. Accept the empty-definition retry.

### 3. Close over the original strings and call the helper from `_mount_component`

In `_create_component_callable`, keep the existing first line:

`component_key = _register_component(name=name, html=html, css=css, js=js)`

That still registers immediately, still raises `component-missing-asset-dir` for file-backed inputs when the current `get_bidi_component_manager()` has no asset root, and still returns the name unchanged.

Inside `_mount_component`, after the existing `isolate_styles` deprecation pop and before `return st._bidi_component(...)`, call a private helper in this module, for example `_ensure_component_on_active_runtime(component_key, html, css, js)`.

Referencing `html`, `css`, and `js` from the nested function is what closes over them. They are the original arguments, not the resolved definition. `isolate_styles` stays a separate argument to `st._bidi_component`.

`_ensure_component_on_active_runtime`:

1. Local-import `Runtime` and `get_script_run_ctx` (same reason `get_bidi_component_manager` imports `Runtime` inside the function).
2. If `get_script_run_ctx()` is `None`, return. `_bidi_component` is about to return an empty `ComponentResult` without reading the registry. Do not register, and do not call `get_bidi_component_manager()` (that allocates a discarded manager when no runtime exists).
3. If `not Runtime.exists()`, return. Do not invent a manager. Let `_bidi_component` keep its current behavior.
4. `manager = Runtime.instance().bidi_component_registry`. This is the same object `_bidi_component` reads. Do not call `get_bidi_component_manager()`.
5. `manager.ensure_definition_if_missing_or_placeholder(component_key=component_key, html=html, css=css, js=js)`.

Then the existing `st._bidi_component(...)` call runs and sees the definition that was just written, or the non-placeholder that was already there.

Comments on the helper should describe the current rule: the callable may mount against a runtime whose registry never ran this `component()` call, so a missing entry or a discovery placeholder is filled from the original `html`/`css`/`js`. Do not describe the old bug or the issue number in the comment.

### 4. What this does to each repro

- **Second `AppTest`, inline import.** New manager, name absent. Mount builds an inline definition (no asset dir required) and registers it. `_bidi_component` finds it. The next mount in that run sees a non-placeholder and does not rebuild.
- **Import before any `AppTest`.** `component()` wrote into a discarded manager. The callable still closes over the strings. The first real mount fills that `AppTest`'s manager.
- **File-backed second `AppTest`, including `st.pdf`.** Discovery inserted a placeholder and an asset root. `is_placeholder` is true, so the mount re-resolves `style.css` or `assets/index-*.css` / `assets/index-*.js` against **this** manager and replaces the placeholder. Proto `html_content`, `css_source_path`, and `js_source_path` are populated. A later mount sees absolute `css`/`js` paths, so `is_placeholder` is false (file-backed content lives on the path fields, not on `css_content` / `js_content`).
- **Same instance rerun.** The manager already has a non-placeholder. Mount returns at the fast path. No second manifest scan.
- **Defined in the script.** `_register_component` → `register()` overwrites whatever is there, then the mount sees a non-placeholder and does not put the previous callable's strings back.
- **Later `component()` or file watcher.** `register()` / `update_component` still replace the stored definition. The next mount sees a non-placeholder and leaves it. The locked check covers the race where resolution started while the entry was still a placeholder.
- **File-backed import outside a runtime.** Unchanged raise in `_register_component`. No callable is created. Python does not cache the failed module.

Two pre-runtime callables that share one name: the first mount that finds a missing or placeholder entry fills it; the other callable does not replace that resolved definition. A later `component()` call during the script still overwrites, because that goes through `register()`, not the compare-and-set. Do not add special last-mount-wins behavior.

## Test strategy

E2E cannot reach this bug. Playwright drives `streamlit run`, which keeps one runtime and one manager for the process. The failure is a second `AppTest` in the same Python process after the defining module has been cached. There is no browser UI path that creates that second registry. Do not add an `e2e_playwright` test.

Unit tests can reach it. `AppTest` is already covered under `lib/tests/streamlit/testing/`. Add a new module so the cases stay together and so test modules do not import a CCv2 helper at collection time.

`lib/tests/streamlit/components/v2/test_component_registry.py`, next to `test_register_overwrites_placeholder_without_warning`:

- Missing name: `register_if_missing_or_placeholder` stores it and returns `True`.
- Placeholder: replaced, returns `True`, no warning.
- Non-placeholder with different html: left untouched, returns `False`, no warning. This is the anti-clobber check `register()` does not provide.

`lib/tests/streamlit/testing/imported_v2_component_test.py` (pytest functions, docstrings, types). Build modules with `tmp_path`, insert that directory on `sys.path` only for the test, and `sys.modules.pop` the helper name in `finally`. Use a unique component name per test. Do not import `streamlit_pdf` at module level: outside a runtime its `component()` call raises `component-missing-asset-dir` (confirmed: the import fails before a callable exists). `st.pdf` inside an `AppTest` script is what imports it, after `discover_and_register_components`.

Assert through `at.get("bidi_component")[0].proto` (`html_content`, `css_content`, `js_content`, `css_source_path`, `js_source_path`) and `assert not at.exception`.

Cases:

1. **Second `AppTest`, imported inline component.** Helper module calls `component` at import with html, inline css, and inline js. Script imports it and mounts. Two `AppTest.from_file(...).run()` calls in one test. Both protos contain the html, css, and js. This is `test_sequential.py`.
2. **Import before any `AppTest`.** Import the helper in the test, then one `AppTest`. Proto is populated. This is `test_import_before.py`. After the run, `manager._recompute_definition_from_api(name)` returns a definition whose `html` is the closed-over html. That locks "record css/js only when we wrote, and html survived on the definition" without extending `_ApiInputs`.
3. **Same instance rerun.** Import-before setup, then `at.run()` again. Proto html still matches. Do not assert a second manifest scan here; `test_app_test_discovers_installed_v2_components_with_file_backed_assets` already locks scan-once, and this change must not touch `_run`.
4. **Defined in the script.** Two `AppTest`s whose script calls `component` and then mounts. Both render. Guards against making `_register_component` conditional.
5. **Do not clobber a real definition.** Pre-runtime callable with html `"<p>old</p>"`. Script calls `component(same_name, html="<p>new</p>")` and then mounts the old callable. Proto html is `"<p>new</p>"`. Second check in the same script: after that mount, `register` a different non-placeholder (`"<p>watched</p>"`) on `Runtime.instance().bidi_component_registry`, mount the old callable again, and assert the second proto and `manager.get(name).html` are the watched html. That is the file-watcher / later-definition case (`update_component` and `register` both leave a non-placeholder; the ensure path must not care which writer it was).
6. **File-backed placeholder on a second `AppTest`.** Patch `streamlit.components.v2.manifest_scanner.scan_component_manifests` the same way as `element_tree_test.py`. Two asset roots, same manifest name and `asset_dir`, same relative `style.css` / `script.js` (or a single-file glob such as `*.css` / `*.js`, which is what `streamlit-pdf` does). Helper module calls `component` once, during the first script. Second `AppTest` must not re-call `component`. Assert the second proto html and `css_source_path` / `js_source_path`, `not definition.is_placeholder`, and that `definition.css` / `definition.js` are absolute paths under the **second** root. A fix that cached the first manager's absolute paths fails this.
7. **File-backed import outside a runtime still raises, and a later `AppTest` still works.** `pytest.raises(StreamlitAPIException, match="asset_dir")` on import, module not in `sys.modules`, then one `AppTest` with the manifest patched renders the proto. This is the non-goal regression guard (`test_file_import_before.py`).
8. **`st.pdf` across two `AppTest`s.** Script calls `st.pdf("https://example.com/doc.pdf", key="p")`. Second instance proto `html_content == '<div class="react-root"></div>'` and both `css_source_path` and `js_source_path` are non-empty. `streamlit[pdf]` is in the test dependency group, so this runs in CI. Do not `importorskip("streamlit_pdf")` at collection time.

Direct `st._bidi_component("nonexistent_component")` stays covered by the existing test. Do not duplicate it.

### How the fix will be verified

After the code change, rerun the existing repros (fresh process per file):

```bash
uv run pytest work-tmp/issue-17216/test_sequential.py --noconftest -o addopts= -p no:cacheprovider --tb=short -q
uv run pytest work-tmp/issue-17216/test_import_before.py --noconftest -o addopts= -p no:cacheprovider --tb=short -q
uv run pytest work-tmp/issue-17216/test_control.py --noconftest -o addopts= -p no:cacheprovider --tb=short -q
uv run pytest work-tmp/issue-17216/test_same_instance.py --noconftest -o addopts= -p no:cacheprovider --tb=short -q
uv run pytest work-tmp/issue-17216/test_file_backed.py --noconftest -o addopts= -p no:cacheprovider --tb=short -q
uv run pytest work-tmp/issue-17216/test_file_import_before.py --noconftest -o addopts= -p no:cacheprovider --tb=short -q
uv run pytest work-tmp/issue-17216/test_pdf.py --noconftest -o addopts= -p no:cacheprovider --tb=short -q
```

Expected: every file passes, including `test_file_import_before.py` (import still raises; the following `AppTest` renders). Then:

```bash
uv run pytest lib/tests/streamlit/testing/imported_v2_component_test.py lib/tests/streamlit/components/v2/test_component_registry.py lib/tests/streamlit/testing/app_test_test.py lib/tests/streamlit/testing/element_tree_test.py lib/tests/streamlit/elements/pdf_test.py lib/tests/streamlit/components/v2/test_bidi_component.py --tb=short -q
```

And `make check` before the work is considered finished.

## Whether Phase 4 QA is warranted

Skip Phase 4 QA.

The bug is localized `AppTest` / backend registry lifetime. `streamlit run` already uses one manager for the process, and the mount fast path does nothing when that manager already has a non-placeholder definition. There is no user-visible UI, widget, or interaction change to click through in the browser. The verification above is the right check.

## Non-goals

- Do not swallow `component-missing-asset-dir` when file-backed `component()` runs with no runtime.
- Do not add module-name prefixing. The `component()` docstring says imported names are prefixed; the code sets `component_key = name` and the registry key is that string. `streamlit-pdf` passes `streamlit-pdf.pdf_viewer` itself. Prefixing is a behavior change, not this bug.
- Do not keep a process-global cache of resolved definitions, and do not seed the next `AppTest` manager from the previous one's paths or `_api_inputs`.
- Do not re-register on every mount.
- Do not hold the registry lock across file IO.
- Do not change `AppTest._run`, `_bidi_component`'s unregistered-name error, or html path resolution.
