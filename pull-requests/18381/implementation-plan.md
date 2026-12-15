# Implementation Plan: Callable Entrypoints for `st.App`

## 1. Feature Requirements Summary

Derived from `specs/2026-12-15-app-callable-entrypoint/product-spec.md` and `specs/2026-12-15-app-callable-entrypoint/tech-spec.md`:

- **Public API**:
  - Extend `st.App.__init__`'s first positional parameter `script_path` from `str | Path` to `str | Path | Callable[[], None]` (matching `st.Page`).
  - `os.PathLike` is checked **before** `callable(...)` so an object implementing both `__fspath__` and `__call__` remains on the path branch.
  - `app.script_path -> Path` returns the `Path` as given for path-based apps (unchanged), or the resolved filesystem source file `Path` for callable-based apps.
  - Normal return values from the callable are ignored.
- **Construction-time validation** (`st.App(...)`):
  - Supported callables: sync functions, lambdas, bound methods, `functools.partial` (with required args bound), callable class instances, sync decorated functions.
  - Unsupported type (neither `str`/`os.PathLike[str]` nor callable) → `StreamlitInvalidParameterTypeError("script_path", type(script_path).__name__, ["str", "Path", "Callable"])`.
  - Async functions, async generators, or callables whose `__call__` (or unwrapped inherited `partial.func`) is async → `StreamlitAPIException(..., error_id="app-async-callable-not-supported")`.
  - Sync generator functions or callables whose `__call__` (or unwrapped inherited `partial.func`) is a generator → `StreamlitAPIException(..., error_id="app-generator-callable-not-supported")`.
  - Callables whose `inspect.signature(target, follow_wrapped=False)` cannot `.bind()` zero arguments → `StreamlitAPIException(..., error_id="app-callable-requires-arguments")`. Uninspectable callables (`inspect.signature` raising `ValueError`/`TypeError`) are not falsely rejected here.
  - Callables without a filesystem-backed Python source file on disk (REPL, `python -c`, `exec()`, C builtins) → `StreamlitAPIException(..., error_id="app-callable-missing-source-file")`.
- **Runtime execution & safety**:
  - Carry optional `script_entrypoint: Callable[[], None] | None = None` through `App` → `RuntimeConfig` → `Runtime` → `ScriptData` → `AppSession` → `ScriptRunner`.
  - When `script_entrypoint` is set, `ScriptRunner`:
    - Skips `ScriptCache.get_bytecode(...)` compilation.
    - Skips creating a fake `__main__` module and mutating `sys.modules["__main__"]` (so `if __name__ == "__main__": app.run()` never re-enters).
    - Skips `modified_sys_path(self._main_script_path)` during execution.
    - Invokes the callable directly on full runs (not on `@st.fragment` partial reruns).
    - If a sync wrapper returns an awaitable (`inspect.isawaitable`), sync generator (`inspect.isgenerator`), or async generator (`inspect.isasyncgen`), performs simple best-effort non-blocking cleanup (`aclose().close()`, `close()`, or `cancel()`) and raises `StreamlitAPIException(..., error_id="app-callable-returns-awaitable-or-generator")`.
  - `AppSession` disables `LocalSourcesWatcher` for callable entrypoints (preventing stale reruns and `sys.modules` split-brain), while keeping `config.toml` and `secrets.toml` watchers active.
  - `PagesManager` skips legacy `pages/` directory detection and execution for callable entrypoints **without** mutating the process-global class attribute `PagesManager.uses_pages_directory`.
  - Guard import-time `st.Page` objects (created when `get_script_run_ctx() is None`) with `StreamlitAPIException(..., error_id="page-created-outside-script-run")` across `Page` metadata properties, `Page.run()`, `st.navigation`, `st.switch_page`, and `st.page_link`, while preserving bare-mode `st.navigation([st.Page(...)]).run()` outside a script run.
- **Filesystem anchor & config**:
  - `app.script_path`, `/app/static/` serving, relative paths in `st.Page`/`st.switch_page`/`st.page_link`, and `ScriptData.name` anchor to the callable's resolved source file.
  - Under `streamlit run app.py` and `python app.py` (`App.run()`), `config._main_script_path` remains pinned to the launched file so `.streamlit/config.toml` and `.streamlit/secrets.toml` resolve from the launcher; under `uvicorn app:app`, they resolve from the callable's source file.
- **Telemetry**:
  - Track callable vs. path entrypoint mode on `st.App` without recording callable names, module names, or file paths, and with **no protobuf or frontend changes**.
- **Compatibility**:
  - Zero behavior change for path-based `st.App("main.py")` or traditional `streamlit run` apps.
  - Works across `python app.py`, `uv run app.py`, `streamlit run app.py` (existing AST discovery in `app_discovery.py`), `uvicorn app:app`, FastAPI/Starlette mounting, agent API, and `/_stcore/script-health-check`.

---

## 2. Relevant Existing Patterns in the Codebase

- **`App.__init__`, `App.run`, `_resolve_script_path`, `_create_runtime`, `_combined_lifespan`, `_auto_start_runtime`** — `lib/streamlit/web/server/starlette/starlette_app.py`:
  - `App.__init__` (lines 441–515): currently assigns `self._script_path = Path(script_path)`, caches `self._resolved_script_path = self._resolve_script_path()`, and sets `config._main_script_path` if `None`.
  - `App.run` (lines 539–654): sets `streamlit_config._main_script_path = launcher_path`, resets and re-resolves `self._resolved_script_path` (lines 631–639), calls `bootstrap._prepare_asgi_app_run_context(..., server_mode="starlette-app-direct")`, and runs `UvicornRunner(self).run()`. Because `_resolve_script_path()` returns `self._script_path` as-is when `self._script_path.is_absolute()` (lines 706–707), an absolute resolved callable path is naturally preserved during `App.run()`'s re-resolution.
  - `App._create_runtime` (lines 717–753): builds `Runtime(RuntimeConfig(script_path=str(script_path), ...))`.
  - `App._combined_lifespan` (lines 756–811) & `App._auto_start_runtime` (lines 899–966): set `config._server_mode` before `await self._runtime.start()`.
- **Server mode telemetry** — `lib/streamlit/config.py` (lines 65–81), `lib/streamlit/runtime/metrics_util.py` (lines 1090–1091), `lib/streamlit/web/bootstrap.py` (lines 500–516), `proto/streamlit/proto/PageProfile.proto` (lines 30–35):
  - `config._server_mode` is a `Literal[...]` copied directly into `PageProfile.server_mode` (proto `string`) inside `create_page_profile_message()`.
  - `App.run()` followed this exact pattern by adding `"starlette-app-direct"` to `config._server_mode` without touching protos or frontend.
- **Runtime → Session → ScriptRunner pipeline**:
  - `lib/streamlit/runtime/runtime.py`: `RuntimeConfig` (lines 91–135), `Runtime.__init__` (lines 215–216), `connect_session` (line 533), `does_script_run_without_error` (line 733). Both methods construct `ScriptData(...)`.
  - `lib/streamlit/runtime/script_data.py`: frozen `@dataclass(frozen=True) class ScriptData` (lines 21–46).
  - `lib/streamlit/runtime/app_session.py`: `PagesManager(...)` construction (lines 237–239), `register_file_watchers()` (lines 327–354), `disconnect_file_watchers()` (lines 355–368), `_create_scriptrunner()` (lines 765–801). All `LocalSourcesWatcher` call sites already guard on `if self._local_sources_watcher:` (lines 357, 787, 1131, 1155).
  - `lib/streamlit/runtime/scriptrunner/script_runner.py`: `ScriptRunner.__init__` (lines 187–311), `_run_script` compile step (lines 753–786), fake `__main__` setup (lines 791–808), `modified_sys_path` context (lines 816–819), fragment rerun branch (lines 841–934), full-run dispatch with `_mpa_v1` / `exec` (lines 950–953).
- **`PagesManager.uses_pages_directory` callers** (exhaustive audit across `lib/`):
  1. `lib/streamlit/runtime/pages_manager.py` (lines 36, 60–63) — defines class attr and populates on first `__init__`.
  2. `lib/streamlit/runtime/scriptrunner/script_runner.py` (line 950) — chooses `_mpa_v1()` vs `exec()`.
  3. `lib/streamlit/commands/execution_control.py` (line 511) — chooses error message variant in `st.switch_page`.
  4. `lib/streamlit/elements/widgets/button.py` (line 1860) — chooses error message variant in `st.page_link`.
  5. `lib/streamlit/commands/navigation.py` (line 399) — sets `PagesManager.uses_pages_directory = False` when `st.navigation()` is called.
  6. `lib/streamlit/testing/v1/app_test.py` (line 678) & `lib/tests/conftest.py` (line 118) — resets class attr to `None`.
- **`st.Page` early return & callers**:
  - `lib/streamlit/navigation/page.py`: `Page.__init__` returns early when `get_script_run_ctx()` is `None` (lines 357–359), leaving `_title`, `_icon`, `_url_path`, `_page`, `_can_be_called` unset. Note that `Page.help` is explicitly tested in bare Python (`lib/tests/streamlit/navigation/page_test.py:426`) and `button_test.py:860` uses `MagicMock(spec=Page)`.
  - `lib/streamlit/commands/navigation.py`: `convert_to_streamlit_page` (lines 47–68), `_navigation` bare-mode path (lines 451–456).
  - `lib/streamlit/commands/execution_control.py`: `switch_page` `isinstance(page, Page)` branch (lines 483–491).
  - `lib/streamlit/elements/widgets/button.py`: `page_link` `isinstance(page, Page)` branch (lines 1779–1802).
- **Error inventory rules** — `lib/tests/streamlit/errors_test.py`:
  - `test_streamlit_api_exceptions_have_error_id`: every production `StreamlitAPIException(...)` call MUST pass a literal `error_id="..."` keyword argument.
  - `test_streamlit_api_exception_error_ids_are_kebab_case`: every `error_id` MUST match `^[a-z0-9]+(?:-[a-z0-9]+)*$`.
- **E2E harness** — `e2e_playwright/conftest.py` (lines 1811–1831) & `e2e_playwright/st_app_advanced{,_test}.py`:
  - `conftest.py` automatically starts apps with `streamlit run <script>.py`, `--server.enableStaticServing true`, and `--server.scriptHealthCheckEnabled true`.
  - `e2e_playwright/static/test.css` already exists for testing `/app/static/test.css`.

---

## 3. Files to Modify and Create

### Backend Production Code (minimal, self-contained touch points)

| File | Reason for Touch Point |
|---|---|
| `lib/streamlit/web/server/starlette/starlette_app.py` | Primary feature home: accept `Callable[[], None]` in `App.__init__`, validate callable & resolve source path via module-private helpers, forward `script_entrypoint` to `RuntimeConfig`, record callable server mode telemetry, update docstrings. |
| `lib/streamlit/starlette.py` | Update module docstring to document single-file callable usage. |
| `lib/streamlit/config.py` | Extend `_server_mode` `Literal` union and comments with the 4 `"-callable"` `st.App` modes. |
| `proto/streamlit/proto/PageProfile.proto` | Comment-only update documenting `"starlette-app-direct"` and `"-callable"` `server_mode` values (no proto recompilation needed). |
| `lib/streamlit/runtime/runtime.py` | Shared plumbing: add optional `script_entrypoint: Callable[[], None] | None = None` to `RuntimeConfig`, store on `Runtime`, pass into `ScriptData` in `connect_session` and `does_script_run_without_error`. |
| `lib/streamlit/runtime/script_data.py` | Shared plumbing: add optional `script_entrypoint: Callable[[], None] | None = None` field to frozen `ScriptData` dataclass. |
| `lib/streamlit/runtime/pages_manager.py` | Shared plumbing: add keyword-only `disable_pages_directory: bool = False` to `PagesManager.__init__` and `is_pages_directory_enabled` property so callable apps never inspect `pages/` or mutate class-level `uses_pages_directory`. |
| `lib/streamlit/runtime/app_session.py` | Shared plumbing: pass `disable_pages_directory=script_data.script_entrypoint is not None` to `PagesManager`, skip `LocalSourcesWatcher` creation when `script_entrypoint is not None`, pass `script_entrypoint` to `ScriptRunner`. |
| `lib/streamlit/runtime/scriptrunner/script_runner.py` | Shared execution path: accept `script_entrypoint`, skip bytecode compile / fake `__main__` / `modified_sys_path`, invoke via `_invoke_script_entrypoint` with proportionate awaitable/generator return guard, check `self._pages_manager.is_pages_directory_enabled`. |
| `lib/streamlit/navigation/page.py` | Import-time `st.Page` guard: track `_created_outside_run`, add `_raise_if_page_created_outside_run`, guard `title`, `icon`, `url_path`, `is_external`, `external_url`, and `run()`. |
| `lib/streamlit/commands/navigation.py` | Call `_raise_if_page_created_outside_run` in `convert_to_streamlit_page` when a `ScriptRunContext` is active. |
| `lib/streamlit/commands/execution_control.py` | Call `_raise_if_page_created_outside_run` in `switch_page` for `Page` inputs; use `ctx.pages_manager.is_pages_directory_enabled is True` instead of `PagesManager.uses_pages_directory`. |
| `lib/streamlit/elements/widgets/button.py` | Call `_raise_if_page_created_outside_run` in `page_link` for `Page` inputs; use `ctx.pages_manager.is_pages_directory_enabled is True` instead of `PagesManager.uses_pages_directory`. |

### Unit & Typing Tests

| File | Coverage |
|---|---|
| `lib/tests/streamlit/web/server/starlette/starlette_app_test.py` | Accepted/rejected callables, `PathLike` precedence, source-path resolution, `app.script_path`, `App.run()` re-resolution, `_create_runtime` plumbing, callable `server_mode` telemetry across all 4 launch modes. |
| `lib/tests/streamlit/runtime/script_data_test.py` | `script_entrypoint` default (`None`) and assignment on frozen `ScriptData`. |
| `lib/tests/streamlit/runtime/runtime_test.py` | `script_entrypoint` propagation into `connect_session` and `does_script_run_without_error`. |
| `lib/tests/streamlit/runtime/pages_manager_test.py` | `disable_pages_directory=True` does not read filesystem or mutate `PagesManager.uses_pages_directory`, and `is_pages_directory_enabled` returns `False`. |
| `lib/tests/streamlit/runtime/app_session_test.py` | `LocalSourcesWatcher` not created (including on reconnect) for callable entrypoints while config/secrets watchers remain connected; `PagesManager` and `ScriptRunner` receive callable settings. |
| `lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py` | Callable execution across reruns, fresh locals vs shared globals, no fake `__main__` or `modified_sys_path`, fragment reruns don't re-invoke top-level callable, `st.rerun`/`st.stop`/`on_script_error`, runtime awaitable/generator return rejection, callable precedence over `pages/` without mutating class state. |
| `lib/tests/streamlit/commands/navigation_test.py` | Import-time `st.Page` raises `page-created-outside-script-run` in `st.navigation`, `st.switch_page`, `st.page_link`, `Page.run()`, `title`/`icon`/`url_path`/`is_external`/`external_url`; bare-mode `st.navigation([st.Page(...)]).run()` still works; `st.switch_page`/`st.page_link` error message uses `st.navigation` wording when `disable_pages_directory=True`. |
| `lib/tests/streamlit/web/server/app_discovery_test.py` | `discover_asgi_app` discovers `app = st.App(main)` in a single-file script. |
| `lib/tests/streamlit/typing/app_types.py` | `assert_type(App(main), App)` and `assert_type(st.App(main), App)`, plus negative cases for callables requiring arguments and async callables (verified under both `mypy` and `ty`). |

### E2E Tests (New Files)

| File | Coverage |
|---|---|
| `e2e_playwright/st_app_callable.py` | Single-file callable `st.App(main)` with widgets, `@st.fragment`, `st.navigation` + `st.Page` inside `main()`, custom ASGI route, and `if __name__ == "__main__": app.run()`. |
| `e2e_playwright/st_app_callable_test.py` | Aggregated Playwright scenario covering UI render, widget reruns, fragment rerun isolation, multipage navigation, custom route, `/app/static/test.css` serving, and `/_stcore/script-health-check`. |

### Embedded Skills & Internal Architecture Docs

| File | Update |
|---|---|
| `lib/streamlit/.agents/skills/developing-with-streamlit/references/server-asgi.md` | Document single-file callable `st.App(main)` + `App.run()` (including PEP 723 `uv run app.py`) and callable caveats (no `LocalSourcesWatcher` auto-reload, no `pages/`, create `st.Page` inside `main()`, no Streamlit magic, shared globals). Keep file strictly under 500 lines (currently 470 lines). |
| `lib/streamlit/.agents/skills/developing-with-streamlit/references/api-reference.md` | Concise update to `st.App` table entry mentioning callable entrypoints alongside script paths. |
| `.claude/skills/understanding-streamlit-architecture/references/backend.md` | Document callable entrypoint execution path in `ScriptRunner` and disabled `LocalSourcesWatcher` in `AppSession`. |

---

## 4. Detailed Ordered Implementation Steps

### Step 1: Data flow plumbing (`ScriptData`, `RuntimeConfig`, `Runtime`)

1. **`lib/streamlit/runtime/script_data.py`**:
   - Under `if TYPE_CHECKING:`: import `Callable` from `collections.abc`.
   - Add field to `ScriptData`:
     ```python
     @dataclass(frozen=True)
     class ScriptData:
         main_script_path: str
         is_hello: bool = False
         script_entrypoint: Callable[[], None] | None = None
         script_folder: str = field(init=False)
         name: str = field(init=False)
     ```
2. **`lib/streamlit/runtime/runtime.py`**:
   - Under `if TYPE_CHECKING:`: import `Callable` from `collections.abc`.
   - Add field to `RuntimeConfig`:
     ```python
     # Optional zero-argument callable entrypoint for st.App callable apps.
     script_entrypoint: Callable[[], None] | None = None
     ```
   - In `Runtime.__init__`: store `self._script_entrypoint = config.script_entrypoint`.
   - In `Runtime.connect_session` (line 533):
     ```python
     script_data=ScriptData(
         self._main_script_path,
         self._is_hello,
         script_entrypoint=self._script_entrypoint,
     ),
     ```
   - In `Runtime.does_script_run_without_error` (line 733):
     ```python
     script_data=ScriptData(
         self._main_script_path,
         self._is_hello,
         script_entrypoint=self._script_entrypoint,
     ),
     ```

### Step 2: `PagesManager` without process-global mutation

1. **`lib/streamlit/runtime/pages_manager.py`**:
   - Update `__init__`:
     ```python
     def __init__(
         self,
         main_script_path: ScriptPath,
         script_cache: ScriptCache | None = None,
         *,
         disable_pages_directory: bool = False,
         **kwargs: Any,
     ) -> None:
     ```
   - Store `self._disable_pages_directory = disable_pages_directory`.
   - Guard lines 60–63:
     ```python
     if not disable_pages_directory and PagesManager.uses_pages_directory is None:
         PagesManager.uses_pages_directory = Path(
             self.main_script_parent / "pages"
         ).exists()
     ```
   - Add instance property:
     ```python
     @property
     def is_pages_directory_enabled(self) -> bool:
         """Return whether legacy `pages/` directory mode is active for this manager."""
         if self._disable_pages_directory:
             return False
         return bool(PagesManager.uses_pages_directory)
     ```
2. **`lib/streamlit/commands/execution_control.py`** (line 511):
   - Replace `uses_pages_directory=bool(PagesManager.uses_pages_directory)` with `uses_pages_directory=ctx.pages_manager.is_pages_directory_enabled is True` (using `is True` ensures unconfigured `MagicMock()`s in existing unit tests stay `False` while real `PagesManager` booleans work accurately).
   - Remove the now-unused `PagesManager` import if no other reference exists in the file.
3. **`lib/streamlit/elements/widgets/button.py`** (line 1860):
   - Replace `uses_pages_directory=bool(PagesManager.uses_pages_directory)` with `uses_pages_directory=ctx.pages_manager.is_pages_directory_enabled is True`.
   - Remove the now-unused `PagesManager` import if no other reference exists in the file.

### Step 3: `AppSession` watcher & wiring updates

1. **`lib/streamlit/runtime/app_session.py`**:
   - In `AppSession.__init__` (lines 237–239):
     ```python
     self._pages_manager = PagesManager(
         script_data.main_script_path,
         self._script_cache,
         disable_pages_directory=script_data.script_entrypoint is not None,
     )
     ```
   - In `AppSession.register_file_watchers` (lines 344–354):
     ```python
     if self._script_data.script_entrypoint is None:
         if self._local_sources_watcher is None:
             self._local_sources_watcher = LocalSourcesWatcher(self._pages_manager)

         self._local_sources_watcher.register_file_change_callback(
             self._on_source_file_changed
         )

     self._stop_config_listener = config.on_config_parsed(
         self._on_source_file_changed, force_connect=True
     )
     secrets_singleton.file_change_listener.connect(self._on_secrets_file_changed)
     ```
   - In `AppSession._create_scriptrunner` (lines 776–789):
     - Forward `script_entrypoint=self._script_data.script_entrypoint` to `ScriptRunner(...)`.

### Step 4: `ScriptRunner` callable execution & proportionate return guard

1. **`lib/streamlit/runtime/scriptrunner/script_runner.py`**:
   - Import `inspect` and `nullcontext` (from `contextlib`) and `StreamlitAPIException` (from `streamlit.errors`).
   - Add module-private helper `_invoke_script_entrypoint(entrypoint: Callable[[], Any]) -> None`:
     ```python
     def _invoke_script_entrypoint(entrypoint: Callable[[], Any]) -> None:
         result = entrypoint()
         if not (
             inspect.isawaitable(result)
             or inspect.isgenerator(result)
             or inspect.isasyncgen(result)
         ):
             return

         # Best-effort cleanup to avoid "coroutine was never awaited" warnings
         # before raising. Keep cleanup simple and non-blocking.
         try:
             if inspect.isasyncgen(result):
                 result.aclose().close()
             elif callable(getattr(result, "close", None)):
                 result.close()
             elif callable(getattr(result, "cancel", None)):
                 result.cancel()
         except Exception:
             _LOGGER.debug("Failed to close rejected entrypoint result.", exc_info=True)

         raise StreamlitAPIException(
             "st.App callable entrypoints must not return an awaitable or generator. "
             "Run that work synchronously and return a normal value instead.",
             error_id="app-callable-returns-awaitable-or-generator",
         )
     ```
   - Add keyword parameter `script_entrypoint: Callable[[], None] | None = None` to `ScriptRunner.__init__` and store `self._script_entrypoint = script_entrypoint`.
   - In `ScriptRunner._run_script`:
     - Compute `script_path` (preserving the `page_not_found` message if `active_script is None`), and wrap `code = self._script_cache.get_bytecode(script_path)` inside `if self._script_entrypoint is None:` (`code: Any = None` otherwise).
     - Wrap fake `__main__` module creation (`module = self._new_module("__main__")`, `sys.modules["__main__"] = module`, `module.__dict__["__file__"] = script_path`) inside `if self._script_entrypoint is None:` (`module: types.ModuleType | None = None` otherwise).
     - Replace `modified_sys_path(self._main_script_path)` inside `code_to_exec` with:
       ```python
       path_context = (
           nullcontext()
           if self._script_entrypoint is not None
           else modified_sys_path(self._main_script_path)
       )
       ```
     - In the full-run branch (replacing lines 950–953):
       ```python
       if self._script_entrypoint is not None:
           _invoke_script_entrypoint(self._script_entrypoint)
       elif self._pages_manager.is_pages_directory_enabled:
           _mpa_v1(self._main_script_path)
       else:
           assert module is not None
           exec(code, module.__dict__)  # noqa: S102
       ```
     - Remove the unused `PagesManager` import at runtime if only used for type annotation (move under `if TYPE_CHECKING:`).

### Step 5: `starlette_app.py` validation, source resolution, telemetry, and docstrings

1. **`lib/streamlit/config.py`**:
   - Extend `_server_mode` `Literal` type and comments to include:
     - `"starlette-app-callable"` (`st.App(callable)` via `streamlit run`)
     - `"starlette-app-direct-callable"` (`st.App(callable)` via `App.run()`)
     - `"asgi-server-callable"` (`st.App(callable)` via external ASGI server)
     - `"asgi-mounted-callable"` (`st.App(callable)` mounted on another ASGI framework)
2. **`proto/streamlit/proto/PageProfile.proto`**:
   - Update comment on `string server_mode = 12;` to list `"starlette-app-direct"` and the `"-callable"` variants.
3. **`lib/streamlit/web/server/starlette/starlette_app.py`**:
   - Import `functools`, `inspect`, `os`.
   - Add concise module-private helpers (~65 lines total):
     - `_unwrap_inherited_partial(obj: Any) -> Any`:
       Unwraps `functools.partial` layers **only** while `isinstance(current, functools.partial) and type(current).__call__ is functools.partial.__call__` (with cycle guard `seen: set[int]`).
     - `_validate_callable_entrypoint(entrypoint: Callable[[], None]) -> None`:
       1. `unwrapped = _unwrap_inherited_partial(entrypoint)`
       2. Check async/generator on `unwrapped` AND (if `not inspect.isroutine(unwrapped) and not isinstance(unwrapped, type)`) on `getattr(type(unwrapped), "__call__", None)`:
          - `inspect.iscoroutinefunction(c) or inspect.isasyncgenfunction(c)` → raise `StreamlitAPIException(..., error_id="app-async-callable-not-supported")`.
          - `inspect.isgeneratorfunction(c)` → raise `StreamlitAPIException(..., error_id="app-generator-callable-not-supported")`.
       3. Signature zero-arg bind check:
          - `sig_target = entrypoint.__call__ if (isinstance(entrypoint, functools.partial) and type(entrypoint).__call__ is not functools.partial.__call__) else entrypoint`
          - Call `sig = inspect.signature(sig_target, follow_wrapped=False)` catching `(ValueError, TypeError)` (return without rejecting uninspectable callables).
          - Call `sig.bind()` catching `TypeError` → raise `StreamlitAPIException(..., error_id="app-callable-requires-arguments")`.
     - `_resolve_callable_source_path(entrypoint: Callable[[], None]) -> Path`:
       1. `target = _unwrap_inherited_partial(entrypoint)`
       2. `try: unwrapped = inspect.unwrap(target)` / `except Exception: unwrapped = target`
       3. Build `candidates = [unwrapped]` (+ `target` if different). For any non-routine, non-type candidate, append `type(obj)` and `getattr(type(obj), "__call__", None)`.
       4. For each candidate, try `inspect.getsourcefile(candidate) or inspect.getfile(candidate)` (catching `(TypeError, OSError)`). If non-empty and not a synthetic `<...>` name and `Path(source_file).resolve().is_file()`, return `Path(source_file).resolve()`.
       5. Otherwise raise `StreamlitAPIException(..., error_id="app-callable-missing-source-file")`.
   - Update `App.__init__(self, script_path: str | Path | Callable[[], None], *, ...)`:
     - Dispatch order:
       1. `isinstance(script_path, (str, Path))` → `self._script_path = Path(script_path)`, `self._script_entrypoint = None`.
       2. `isinstance(script_path, os.PathLike)` → `raw_path = os.fspath(script_path)`; if `not isinstance(raw_path, str)` raise `StreamlitInvalidParameterTypeError("script_path", type(script_path).__name__, ["str", "Path", "Callable"])`; else `self._script_path = Path(raw_path)`, `self._script_entrypoint = None`.
       3. `callable(script_path)` → `_validate_callable_entrypoint(script_path)`, `self._script_path = _resolve_callable_source_path(script_path)`, `self._script_entrypoint = script_path`.
       4. `else` → raise `StreamlitInvalidParameterTypeError("script_path", type(script_path).__name__, ["str", "Path", "Callable"])`.
   - In `App._create_runtime()`:
     - Pass `script_entrypoint=self._script_entrypoint` into `RuntimeConfig(...)`.
   - Add private method `App._set_server_mode(self, *, mounted_fallback: bool = False) -> None` called from `_combined_lifespan()` and `_auto_start_runtime()`:
     - Determines base mode exactly as today (`"asgi-mounted"` if `self._external_lifespan`, else `"asgi-server"` / `"asgi-mounted"` if `config._server_mode is None`, else existing `config._server_mode`).
     - When `self._script_entrypoint is not None`, maps `{"starlette-app": "starlette-app-callable", "starlette-app-direct": "starlette-app-direct-callable", "asgi-server": "asgi-server-callable", "asgi-mounted": "asgi-mounted-callable"}` (idempotent if already suffixed).
   - Update docstrings on `App`, `App.script_path`, `App.run()`, and `lib/streamlit/starlette.py`.

### Step 6: Guard import-time `st.Page` objects

1. **`lib/streamlit/navigation/page.py`**:
   - Add `_raise_if_page_created_outside_run(page: Page) -> None`:
     ```python
     def _raise_if_page_created_outside_run(page: Page) -> None:
         """Raise a helpful error if a Page was instantiated outside a script run."""
         if getattr(page, "_created_outside_run", False) is True:
             raise StreamlitAPIException(
                 "This `st.Page` object was created outside of a Streamlit script run "
                 "(for example, at module import time in an `st.App` callable app). "
                 "Create `st.Page` objects inside your app entrypoint callable instead.",
                 error_id="page-created-outside-script-run",
             )
     ```
   - Declare class-level default `_created_outside_run: bool = False` on `Page`.
   - In `Page.__init__`: set `self._created_outside_run: bool = False` and `self._can_be_called: bool = False` before `if not ctx:`. Inside `if not ctx:`: set `self._created_outside_run = True` and `return`.
   - Guard properties:
     - `title`, `icon`, `url_path`: call `_raise_if_page_created_outside_run(self)` unconditionally before accessing `self._title` / `self._icon` / `self._url_path` (even when `self._default` is `True`).
     - `is_external`, `external_url`: call `if get_script_run_ctx() is not None: _raise_if_page_created_outside_run(self)`.
     - Leave `help` and `visibility` accessible in bare mode (`test_help_is_set_without_a_script_run_context`).
   - Guard `Page.run()`:
     ```python
     if self._created_outside_run and (
         get_script_run_ctx() is not None or not self._can_be_called
     ):
         _raise_if_page_created_outside_run(self)
     ```
     (Check this BEFORE `if not self._can_be_called:` so an import-time page gives the specific `page-created-outside-script-run` guidance, while bare-mode `st.navigation([st.Page(...)]).run()` where `_can_be_called` was set to `True` remains a clean no-op.)
2. **`lib/streamlit/commands/navigation.py`**:
   - Import `_raise_if_page_created_outside_run` from `streamlit.navigation.page`.
   - In `convert_to_streamlit_page`:
     ```python
     if isinstance(page_input, Page):
         if get_script_run_ctx() is not None:
             _raise_if_page_created_outside_run(page_input)
         return page_input
     ```
3. **`lib/streamlit/commands/execution_control.py`**:
   - Import `_raise_if_page_created_outside_run` from `streamlit.navigation.page`.
   - In `switch_page`: call `_raise_if_page_created_outside_run(page)` at the start of `if isinstance(page, Page):`.
4. **`lib/streamlit/elements/widgets/button.py`**:
   - Import `_raise_if_page_created_outside_run` from `streamlit.navigation.page`.
   - In `page_link`: call `_raise_if_page_created_outside_run(page)` at the start of `if isinstance(page, Page):`.

### Step 7: Tests, E2E Tests, and Docs/Skills

1. Add unit tests across all 8 unit test files listed in Section 3.
2. Add typing tests in `lib/tests/streamlit/typing/app_types.py`.
3. Create `e2e_playwright/st_app_callable.py` and `e2e_playwright/st_app_callable_test.py`.
4. Update embedded skill docs (`server-asgi.md`, `api-reference.md`) and `.claude/skills/understanding-streamlit-architecture/references/backend.md`.
5. Run verification:
   - `uv run pytest` on all modified/added Python test files + `lib/tests/streamlit/errors_test.py` + `lib/tests/streamlit/elements/button_test.py` + `lib/tests/streamlit/commands/execution_control_test.py` + `lib/tests/streamlit/navigation/page_test.py`
   - `make python-types` (mypy + ty)
   - `make python-lint`
   - `make run-e2e-test st_app_callable_test.py`
   - `make check`

---

## 5. Key Decisions & Trade-offs

1. **Telemetry via `config._server_mode` `"-callable"` suffixes (vs. new `PageProfile.proto` field)**:
   - **Chosen**: Extend `config._server_mode` with `"starlette-app-callable"`, `"starlette-app-direct-callable"`, `"asgi-server-callable"`, and `"asgi-mounted-callable"` (applied centrally in `App._set_server_mode()`).
   - **Why**: Matches how `App.run()` added `"starlette-app-direct"`, requires zero protobuf or frontend changes (per tech-spec), preserves all existing path-based `server_mode` values verbatim, never leaks callable names/modules/paths, and captures launch-mode × entrypoint-kind in one field.
   - **Alternative rejected**: Adding `bool is_callable_entrypoint` to `PageProfile.proto` and `MetricsEvent.proto` — unnecessary proto/frontend churn for a dimension already modeled by `server_mode`.
2. **Scoped `PagesManager.is_pages_directory_enabled` (vs. mutating `PagesManager.uses_pages_directory = False`)**:
   - **Chosen**: Keyword-only `disable_pages_directory: bool = False` on `PagesManager.__init__` + instance property `is_pages_directory_enabled`, consumed by `ScriptRunner`, `st.switch_page`, and `st.page_link` (all 3 runtime readers identified in the codebase audit).
   - **Why**: Avoids mutating process-global class state across apps or tests, avoids touching the filesystem for `pages/` on callable apps, and ensures `st.switch_page` / `st.page_link` produce the `st.navigation` error hint instead of the legacy `pages/` hint.
   - **Mock safety**: Both `execution_control.py` and `button.py` use `ctx.pages_manager.is_pages_directory_enabled is True`, and `_raise_if_page_created_outside_run` uses `getattr(page, "_created_outside_run", False) is True`, preventing false positives on `MagicMock()` / `MagicMock(spec=Page)` in existing unit tests.
3. **Simple stdlib source resolution (`inspect.unwrap` + inherited `partial` + `type(obj)`)**:
   - **Chosen**: ~25-line stdlib implementation rather than module/bytecode scanning.
   - **Trade-off**: A `@functools.wraps` wrapper around a library function anchors to the wrapped function's file; authors needing an app-local anchor write a plain wrapper without `@functools.wraps`.
4. **Proportionate rejected-return cleanup**:
   - **Chosen**: ~20-line non-blocking best-effort `aclose().close()` / `close()` / `cancel()` before raising `app-callable-returns-awaitable-or-generator`, avoiding event-loop driving inside `ScriptRunner`.
5. **Disabling `LocalSourcesWatcher` for callable entrypoints**:
   - **Chosen**: Skip `LocalSourcesWatcher` instantiation in `AppSession.register_file_watchers()` when `script_entrypoint is not None` while keeping `config.toml` and `secrets.toml` listeners active.
   - **Why**: Prevents misleading "Source file changed" reruns executing stale callables and prevents `sys.modules` split-brain.

---

## 6. Complete Test Strategy

### Python Unit Tests
- **`lib/tests/streamlit/web/server/starlette/starlette_app_test.py`**:
  - Accepted callables: plain function, lambda, bound method, `functools.partial` with required args bound, nested `partial`, callable class instance, `@functools.wraps` decorated function, `partial` subclass overriding `__call__` with sync 0-arg `__call__`, callable with default args / `*args`/`**kwargs`.
  - Rejected inputs (asserting exact exception type and `error_id`):
    - `None`, `123`, bytes-returning `PathLike` → `StreamlitInvalidParameterTypeError` (`parameter="script_path"`).
    - `async def`, `async def` generator, `partial(async_fn)`, callable instance with `async def __call__`, `partial` subclass with `async def __call__` → `StreamlitAPIException` (`app-async-callable-not-supported`).
    - sync generator `def` with `yield`, `partial(gen_fn)`, callable instance with generator `__call__` → `StreamlitAPIException` (`app-generator-callable-not-supported`).
    - function requiring positional/keyword-only arg, incomplete `partial`, callable instance requiring arg, `partial` subclass overriding `__call__` with required arg → `StreamlitAPIException` (`app-callable-requires-arguments`).
    - `exec()`-defined function, C builtin (`int`/`dict` or `len`) → `StreamlitAPIException` (`app-callable-missing-source-file`).
  - `PathLike` + `__call__` object takes the path branch (not callable branch).
  - `app.script_path` returns given `Path` for path apps and resolved source `Path` for callable apps.
  - `App.run()` keeps callable's resolved `_resolved_script_path` while pinning `config._main_script_path` to the launcher file.
  - `_create_runtime()` passes `script_entrypoint` to `RuntimeConfig`.
  - Server mode telemetry: standalone CLI (`starlette-app-callable`), direct `App.run()` (`starlette-app-direct-callable`), external ASGI (`asgi-server-callable`), mounted via `lifespan()` and auto-start (`asgi-mounted-callable`), plus idempotency and unchanged path-based modes.
- **`lib/tests/streamlit/runtime/script_data_test.py`**:
  - `ScriptData` defaults `script_entrypoint=None`, stores callable when provided, remains frozen.
- **`lib/tests/streamlit/runtime/runtime_test.py`**:
  - `RuntimeConfig(script_entrypoint=...)` flows into `connect_session` (`ScriptData.script_entrypoint`) and `does_script_run_without_error()` (executes the callable and returns `(True, "ok")` / `(False, "error")` without compiling `main_script_path`).
- **`lib/tests/streamlit/runtime/pages_manager_test.py`**:
  - `PagesManager(..., disable_pages_directory=True)` with an existing `pages/` directory leaves `PagesManager.uses_pages_directory` unchanged (`None` or prior value) and reports `is_pages_directory_enabled is False`.
- **`lib/tests/streamlit/runtime/app_session_test.py`**:
  - With `script_entrypoint` set: `LocalSourcesWatcher` is NOT instantiated on `__init__` or subsequent `register_file_watchers()` (reconnect), config and secrets listeners ARE connected, `PagesManager` has `disable_pages_directory=True`, and `_create_scriptrunner` passes `script_entrypoint` and `local_sources_watcher=None`.
- **`lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py`**:
  - Executes callable across multiple reruns; locals reset while module globals/closure state persist; `ScriptCache.get_bytecode` is not called.
  - `sys.modules["__main__"]` is untouched (identity preserved) and `sys.path` is not modified by `modified_sys_path`.
  - `@st.fragment` rerun runs only the fragment and does NOT re-invoke the top-level callable.
  - `st.rerun()`, `st.stop()`, and `on_script_error` work identically to path scripts.
  - Sync wrapper returning coroutine, sync generator, async generator, or `asyncio.Future` is cleaned up and raises `StreamlitAPIException` (`app-callable-returns-awaitable-or-generator`).
  - Callable entrypoint runs instead of `_mpa_v1` even when a `pages/` directory exists next to the file, without mutating `PagesManager.uses_pages_directory`.
- **`lib/tests/streamlit/commands/navigation_test.py`**:
  - `st.Page(...)` created with `get_script_run_ctx() == None` raises `StreamlitAPIException` (`page-created-outside-script-run`) when:
    - passed to `st.navigation(...)`, `st.switch_page(...)`, or `st.page_link(...)` during a script run;
    - calling `.run()` during a script run or directly in bare mode without `st.navigation`;
    - reading `.title`, `.icon`, `.url_path` (always), or `.is_external`/`.external_url` during a script run.
  - Bare-mode `st.navigation([st.Page(...)]).run()` outside a script run still succeeds as a no-op.
  - `st.switch_page("missing.py")` and `st.page_link("missing.py")` emit `st.navigation` guidance (not `pages/` guidance) when `ctx.pages_manager` has `disable_pages_directory=True` even if `PagesManager.uses_pages_directory` is `True`.
- **`lib/tests/streamlit/web/server/app_discovery_test.py`**:
  - `discover_asgi_app` discovers `app = st.App(main)` in a single-file script (with `def main(): ...` and `if __name__ == "__main__": app.run()`).
- **`lib/tests/streamlit/errors_test.py`**:
  - Run existing inventory tests to confirm all 6 new `error_id`s pass kebab-case and completeness checks.

### Python Typing Tests
- **`lib/tests/streamlit/typing/app_types.py`** (checked via `make python-types` with both `mypy` and `ty`):
  - Positive: `assert_type(App(main), App)`, `assert_type(st.App(main), App)`, `assert_type(App(lambda: None), App)`, `assert_type(App(main).script_path, Path)`.
  - Negative: `App(takes_arg)` (callable requiring arguments) and `App(async_main)` (async callable returning `Coroutine[Any, Any, None]`), with exact `# type: ignore[...]` / `# ty: ignore[...]` comments verified against both checkers.

### E2E Tests (Playwright)
- **`e2e_playwright/st_app_callable.py`** & **`e2e_playwright/st_app_callable_test.py`**:
  - Single aggregated scenario test (`make run-e2e-test st_app_callable_test.py`) verifying:
    1. Initial render via `streamlit run` AST discovery of `app = st.App(main)` with no `stException` and no `if __name__ == "__main__"` re-entry.
    2. Widget interaction (`st.button`, `st.text_input`) triggers full rerun of `main()` and persists `st.session_state`.
    3. `@st.fragment` interaction updates fragment UI **without** incrementing `main()` run count.
    4. Multipage navigation via `st.navigation([st.Page(...), ...])` created inside `main()` switches pages cleanly.
    5. Custom Starlette route (`GET /api/ping`) returns 200 JSON.
    6. Static asset serving anchored to callable's source file (`GET /app/static/test.css`) returns 200 with `nosniff`.
    7. Script health check (`GET /_stcore/script-health-check`) returns 200 `"ok"`.
