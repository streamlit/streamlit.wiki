# `st.App` callable entrypoint implementation plan

## Feature requirements

Support a synchronous, zero-argument Python callable as the first argument to
`st.App`, while preserving the existing script-path form:

```python
import streamlit as st


def main() -> None:
    st.title("My app")


app = st.App(main)

if __name__ == "__main__":
    app.run()
```

The same module must work when launched as either `streamlit run app.py` or
`uv run app.py`. The callable must run once for each full Streamlit rerun, in
the normal `ScriptRunner` context, so widget callbacks, fragments, session
state, control-flow exceptions, error rendering, and run events keep their
existing semantics. File-path entrypoints must remain backward compatible.

The callable's source file remains the app's filesystem anchor. It is used for
config and secrets discovery, the app static directory, relative pages,
`sys.path`, source watching, install-skills paths, repository metadata, and the
`main_script_path` sent to the frontend.

Initial scope:

- Accept `str`, `Path`, or `Callable[[], None]` in `App.__init__`.
- Require a filesystem-backed synchronous callable whose source file can be
  inferred. Reject coroutine functions and callables without an inferable
  source file with a clear `StreamlitAPIException`/`TypeError` at construction.
- Do not add argument injection or await async callables.
- Treat the callable as the explicit app body. If a legacy `pages/` directory
  exists beside it, do not replace the callable with `_mpa_v1`; callable apps
  can declare navigation explicitly with `st.navigation`/`st.Page`.
- Preserve the currently captured callable object for the lifetime of the
  `App`. Source saves can trigger a rerun, but changes to the callable's own
  definition require restarting the process in this first implementation.

## Relevant existing patterns

### `st.Page(callable)`

`lib/streamlit/navigation/page.py` already models a page source as
`Path | Callable[[], None]`. `Page.run()` executes a callable directly while a
`ScriptRunContext` is active. This establishes the public zero-argument
callable contract and demonstrates that direct function invocation works with
Streamlit commands and active page hashes.

### `ScriptRunner` execution envelope

`lib/streamlit/runtime/scriptrunner/script_runner.py::_run_script` owns the
important semantics around user code execution:

1. Reset `ScriptRunContext` and emit `SCRIPT_STARTED`.
2. Run changed-widget callbacks.
3. Initialize the run context and fragment state.
4. Execute either requested fragments or the full app body inside
   `modified_sys_path`, `_set_execing_flag`, the parallel-fragment coordinator,
   and `exec_func_with_error_handling`.
5. Clean fragment registrations, check serializability, process rerun/stop
   requests, and emit the appropriate completion event.

The callable should only replace the compile/`exec(code, module.__dict__)`
portion for a full run. It should not create a second execution path outside
this envelope.

### Main script path propagation

The path currently flows through:

`App._create_runtime` -> `RuntimeConfig.script_path` ->
`Runtime._main_script_path` -> `ScriptData.main_script_path` ->
`AppSession`/`PagesManager` -> `ScriptRunner.main_script_path` and
`ScriptRunContext.main_script_path`.

Keep this flow intact. Add the optional callable beside the path through the
same objects instead of changing path consumers to understand callables.

### ASGI discovery and direct execution

`lib/streamlit/web/server/app_discovery.py` recognizes an assignment whose
right-hand side is `st.App(...)` based on the constructor name only; it does
not inspect the first argument. Therefore no discovery change is needed for
`app = st.App(main)`. Under `streamlit run`, Uvicorn imports the module, so its
`if __name__ == "__main__"` block is skipped. Under `uv run app.py`, Python
executes that block and `App.run()` passes the already constructed `App`
instance to `UvicornRunner`. Both launch paths can therefore share the same
callable.

### Source watching

`LocalSourcesWatcher` already registers the main script path from
`PagesManager`, so the inferred callable source file will still be watched and
a save can schedule a rerun. The watcher clears bytecode and evicts watched
imported modules, but it cannot update a callable object already captured by
the long-lived ASGI `App`. Correct hot replacement would require a reloadable
descriptor (module/spec plus qualified name), careful re-import on the script
thread, and separate handling for direct-run `__main__`, nested functions,
decorated functions, closures, and top-level side effects. That is not a small,
reliable extension and is out of scope for the first version.

## Files to modify or create

### Backend/API

- `lib/streamlit/web/server/starlette/starlette_app.py`
  - Broaden the constructor type and documentation.
  - Distinguish paths from callables.
  - Infer and cache a callable's source path (using `inspect`), validate the
    supported callable shape, and retain the callable separately.
  - Pass the optional callable into `RuntimeConfig` while continuing to pass
    the inferred path as `script_path`.
  - Update `script_path`, `run()`, lifespan, and config comments/examples to
    describe the source-anchor semantics for callable apps.
- `lib/streamlit/runtime/runtime.py`
  - Add an optional zero-argument callable to `RuntimeConfig`.
  - Store it on `Runtime` and include it whenever `ScriptData` is constructed,
    including normal session connections and `does_script_run_without_error`.
- `lib/streamlit/runtime/script_data.py`
  - Add the optional callable field while preserving path-derived
    `script_folder` and `name` behavior.
- `lib/streamlit/runtime/app_session.py`
  - Forward the callable from `ScriptData` when constructing `ScriptRunner`.
- `lib/streamlit/runtime/scriptrunner/script_runner.py`
  - Accept/store the optional callable.
  - Skip bytecode compilation for callable-backed full runs.
  - Invoke the callable inside the existing full-run execution envelope and
    parallel coordinator cleanup.
  - Ensure fragment reruns continue to execute only stored fragments.
  - Give callable execution precedence over legacy `_mpa_v1` pages-directory
    handling.
- `lib/streamlit/starlette.py`
  - Update the module-level example to show the single-file callable form and
    both supported launch commands.

No frontend or protobuf changes are needed: execution produces the same
`ForwardMsg` stream and uses the same `BackMsg` rerun requests.

### Tests

- `lib/tests/streamlit/web/server/starlette/starlette_app_test.py`
  - Test acceptance of a synchronous function and source-path inference.
  - Test that `_create_runtime` passes both the inferred path and the exact
    callable into `RuntimeConfig`.
  - Test clear rejection of async functions, unsupported non-callables, and
    callables without a usable source path.
  - Test that path-based construction and `script_path=` keyword compatibility
    remain unchanged.
  - Cover direct `App.run()` bootstrapping with a callable-backed app.
- `lib/tests/streamlit/runtime/script_data_test.py`
  - Verify the optional callable is retained without changing derived path
    fields.
- `lib/tests/streamlit/runtime/runtime_test.py`
  - Verify the callable from `RuntimeConfig` reaches `ScriptData` for real and
    script-health-check sessions (or cover these propagation points through
    the existing mocked session manager/session construction tests).
- `lib/tests/streamlit/runtime/app_session_test.py`
  - Extend `test_create_scriptrunner` to assert forwarding of the callable.
- `lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py`
  - Extend `TestScriptRunner` with an optional callable.
  - Verify a callable renders Streamlit output and is invoked again on a full
    rerun.
  - Verify bytecode compilation is not attempted for the callable entrypoint.
  - Verify a callable exception follows normal error handling and
    `on_script_error` behavior.
  - Verify a fragment rerun invokes only the registered fragment, not the main
    callable.
  - Verify the callable runs even when the inferred source directory contains
    a legacy `pages/` directory.
- `e2e_playwright/st_app_callable.py` (new)
  - Define `main`, construct `app = st.App(main)`, and include the guarded
    `app.run()` block. Render a title and a stateful widget so a browser action
    proves the function is called on subsequent full reruns.
- `e2e_playwright/st_app_callable_test.py` (new)
  - Run via the standard `streamlit run` E2E harness and verify initial render
    plus a widget-triggered rerun.

`lib/tests/streamlit/web/server/app_discovery_test.py` does not require a code
change, but adding a focused `app = st.App(main)` fixture is a useful regression
test documenting that argument shape does not affect discovery.

## Implementation steps

1. Define the callable field and propagation path first:
   `RuntimeConfig` -> `Runtime` -> `ScriptData` -> `AppSession` ->
   `ScriptRunner`. Make the field optional with a `None` default so existing
   runtime constructors and custom session-manager tests remain compatible.
2. Update `App.__init__` without renaming the existing `script_path` parameter,
   preserving keyword compatibility. For a path, retain current behavior. For
   a callable, reject coroutine functions, infer its source with
   `inspect.getsourcefile` (falling back to `inspect.getfile` only when it
   produces a real file), normalize that path, and store the callable. Route
   both forms through the existing config/path setup.
3. In `_create_runtime`, keep the file-existence validation for the resolved
   source anchor and pass the callable as the new `RuntimeConfig` field.
4. Refactor the small compile/execute decision inside `ScriptRunner._run_script`:
   preserve script-path/page-not-found resolution, compile only when there is
   no callable, and invoke the callable at the point where a full run would
   otherwise choose `_mpa_v1` or `exec`. Keep callbacks, `ctx.on_script_start`,
   coordinator `join`/`drain`, fragment cleanup, session-state cleanup, and
   event emission shared.
5. Preserve fake-`__main__`/`__file__` setup only where file bytecode execution
   needs it. Callable code already has its defining globals; avoid replacing
   those globals or attempting to synthesize a module namespace for it. Ensure
   CodeHasher/path-based facilities continue to anchor on the inferred main
   source path via `ScriptRunContext.main_script_path`.
6. Add focused unit tests at each boundary, then add the callable ASGI E2E app
   and browser test. Keep the existing path-based ASGI E2E coverage unchanged.
7. Update public docstrings/examples and the architecture backend reference if
   the finalized field names or execution description materially change the
   documented `ScriptRunner` execution flow.
8. Run targeted checks:
   - `uv run pytest lib/tests/streamlit/web/server/starlette/starlette_app_test.py`
   - `uv run pytest lib/tests/streamlit/runtime/script_data_test.py`
   - `uv run pytest lib/tests/streamlit/runtime/app_session_test.py`
   - `uv run pytest lib/tests/streamlit/runtime/runtime_test.py`
   - `uv run pytest lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py`
   - `uv run pytest lib/tests/streamlit/web/server/app_discovery_test.py`
   - `make run-e2e-test st_app_callable_test.py`
   - `make check`

## Key decisions and trade-offs

- **Keep a path and a callable, rather than replacing the path.** Most runtime
  infrastructure legitimately needs a filesystem anchor. An optional callable
  alongside the path isolates the execution change and avoids broad changes to
  pages, watchers, config, static serving, metrics, and frontend metadata.
- **Infer the path instead of adding a second public keyword initially.** The
  requested single-file pattern is filesystem-backed and `inspect` handles
  normal top-level functions. Rejecting exotic/dynamic callables is clearer
  than guessing a working directory. A future `source_path=` override can be
  added if real use cases require generated callables.
- **Keep the callable synchronous and zero-argument.** This matches `st.Page`
  and the synchronous ScriptRunner execution model. Calling the function
  naturally reports an incompatible signature as a user-code error, while an
  async function should be rejected early to avoid silently creating an
  un-awaited coroutine.
- **Callable state semantics differ from file execution.** Function locals are
  recreated each call, but closures and defining-module globals are shared by
  reruns and sessions. The API docs should direct per-session values to
  `st.session_state` and make this distinction explicit.
- **No callable hot replacement in v1.** The main file remains watched and a
  save can initiate a rerun, but the captured function object remains stale.
  Reliable reload requires resolving a fresh callable and has edge cases for
  direct `__main__`, decorators, closures, nested functions, and top-level
  module side effects. Restart-on-source-change is an acceptable scoped
  behavior for the initial API and should be documented rather than hidden.
- **Callable wins over legacy `pages/`.** Executing the source file through
  `_mpa_v1` would recreate `st.App` and can enter the guarded `app.run()` block
  under Streamlit's fake `__main__`. Calling the explicitly supplied function
  is the only safe, unsurprising contract. Modern multipage apps remain
  available inside `main()` via `st.navigation`.

## Test strategy

Unit tests should establish construction validation and every propagation
boundary, then exercise callable execution in `ScriptRunner` rather than
mocking it at the API surface. In particular, assert rerun count, output,
fragment isolation, exception behavior, and lack of bytecode compilation.

The E2E test should prove the exact `streamlit run` single-file syntax is
discovered/imported correctly and that a browser interaction causes another
call to `main`. `App.run()` unit coverage should prove the `uv run app.py`
control path uses the existing object and guarded block; spawning a real
second server process is unnecessary unless the unit/E2E combination exposes
integration gaps.

No external-hosting-specific E2E coverage is warranted: the change is wholly
inside backend entrypoint selection and does not alter routing, authentication,
WebSockets, embedding, assets, cross-origin behavior, or security headers.
