# App.run() Implementation Plan

## Summary

Add `App.run(config=None)` so an `st.App` launcher module can start the embedded ASGI
server directly via `python app.py` or `uv run app.py`.

## Existing Patterns

- `streamlit.web.bootstrap.run_asgi_app` performs the CLI process setup for discovered
  ASGI apps.
- `UvicornRunner` owns blocking uvicorn startup, socket binding, and port retry.
- `App` is the ASGI object and already builds its own runtime in lifespan.
- CLI sensitive-option rejection happens in Click callbacks, so `App.run(config=...)`
  needs explicit validation before calling the lower-level config path.

## Files

- `lib/streamlit/web/server/starlette/starlette_app.py`: add `App.run()` and config
  validation helpers.
- `lib/streamlit/web/server/starlette/starlette_server.py`: allow `UvicornRunner` to
  accept an ASGI app instance, not just an import string.
- `lib/tests/streamlit/web/server/starlette/starlette_app_test.py`: add focused unit
  tests for bootstrap calls, config validation, runtime guard, and runner invocation.

## Steps

1. Add `App.run(config=None)` with runtime-exists guard.
2. Validate `config` is a mapping, contains known keys, and excludes sensitive options.
3. Resolve launcher path from `sys.argv[0]`, apply `_fix_sys_path`, `_fix_sys_argv`,
   config loading/watchers, server mode, and watchdog reporting.
4. Start `UvicornRunner(self).run()`.
5. Update runner typing/docstring for app instances.
6. Add tests with mocks to avoid starting uvicorn.
7. Run targeted Python tests.

## Test Strategy

Use unit tests in `starlette_app_test.py` to verify behavior without opening sockets.
Run the focused test module or selected tests with `uv run pytest`.
