# Implementation Plan: Fix `st.App` script-level `config.toml` discovery (issue #15215)

## 1. Root cause verified

- `lib/streamlit/config.py:2715-2737` — `get_config_files()` only appends the script-level `.streamlit/config.toml` when the module-level `config._main_script_path` is non-`None`:
  ```python
  if _main_script_path is not None:
      script_level_config = file_util.get_main_script_streamlit_file_path(
          _main_script_path, file_name
      )
      if script_level_config not in config_files:
          config_files.append(script_level_config)
  ```
- `lib/streamlit/config.py:63` — `_main_script_path: str | None = None` (default).
- `lib/streamlit/web/cli.py:287-296` — the `streamlit run` path sets it before any config load:
  ```python
  main_script_path = os.path.abspath(file)
  _config._main_script_path = main_script_path
  bootstrap.load_config_options(flag_options=flag_options or {})
  ```
- `lib/streamlit/web/server/starlette/starlette_app.py:540-579` — `_combined_lifespan` calls `prepare_streamlit_environment(str(self._resolve_script_path()))` but never assigns `config._main_script_path`.
- `lib/streamlit/web/server/starlette/starlette_app.py:684-737` — `_auto_start_runtime` (the non-lifespan path used by mounted apps) does the same.

## 2. Why the submitter's "set in `_combined_lifespan`" proposal is INSUFFICIENT

Direct uvicorn flow (`uvicorn myapp.asgi:app`) order:
1. uvicorn imports `asgi.py` → `App.__init__` runs.
2. uvicorn sends a `"lifespan"` ASGI scope → `App.__call__` (line 647) runs.
3. `__call__` calls `self._build_starlette_app()` (line 658) **before** any user lifespan executes.
4. `_build_starlette_app` → `create_streamlit_routes(self._runtime)` (line 623) → multiple `config.get_option(...)` calls (lines 124, 125, 146, 154, 189). The very first triggers `get_config_options(force_reparse=False)` (`config.py:2740-`) which lazily parses config files via `get_config_files(...)` — at which point `_main_script_path` is still `None` and the script-level config is silently skipped, then cached.
5. `_combined_lifespan` runs only after `_build_starlette_app` returns; setting `_main_script_path` there happens too late, and `prepare_streamlit_environment` does not call `load_config_options(force_reparse=True)`, so the cached config is never re-parsed.

**Conclusion**: assignment must happen in `App.__init__`.

## 3. Proposed fix

In `lib/streamlit/web/server/starlette/starlette_app.py`, in `App.__init__` after `self._script_path = Path(script_path)` (line 395) and before `self._validate_routes()` (line 427):

```python
# Mirror what `streamlit run` does in cli.py:296 so script-level
# `.streamlit/config.toml` is discoverable when st.App is launched directly
# via an external ASGI server (e.g. uvicorn) from a working directory that
# is not the script's directory. Set in __init__ (not _combined_lifespan)
# because config.get_option() runs in _build_starlette_app BEFORE the
# lifespan startup, otherwise caching a config_options dict that omits
# the script-level config file.
if config._main_script_path is None:
    config._main_script_path = str(self._resolve_script_path())
```

- Guard with `if config._main_script_path is None` so we never overwrite a value already set by `streamlit run` (cli.py:296).
- Idempotency hazard: assigning `_main_script_path` would change subsequent `_resolve_script_path()` calls for relative paths (the CLI branch computes `Path(<absolute>).parent / <relative>` which mis-resolves to `<cwd>/myapp/myapp/app.py` if input was `myapp/app.py` from `<cwd>`).
- **Mitigation**: cache the resolved path on `self._resolved_script_path` in `__init__` and have `_resolve_script_path()` return the cached value when present. Keeps `app.script_path` public property returning the user-supplied value.

## 4. Files to modify

- `lib/streamlit/web/server/starlette/starlette_app.py` — add ~5 lines to `App.__init__` and adjust `_resolve_script_path` to return the cached value if set.
- `lib/tests/streamlit/web/server/starlette/starlette_app_test.py` — add new tests + autouse fixture to reset `config._main_script_path` and `config._config_options` between tests.

No changes to `config.py`, `cli.py`, or `bootstrap.py`.

## 5. Test plan (Python unit tests)

### Module-level autouse reset fixture

```python
@pytest.fixture(autouse=True)
def _reset_main_script_path_and_config_options() -> Iterator[None]:
    from streamlit import config
    original_msp = config._main_script_path
    original_opts = config._config_options
    yield
    config._main_script_path = original_msp
    config._config_options = original_opts
```

### Test 1 — `App.__init__` assigns `config._main_script_path`

```python
def test_init_sets_main_script_path_when_unset(
    self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """App.__init__ should set config._main_script_path so script-level
    config.toml is discoverable under direct uvicorn launches."""
    from streamlit import config

    monkeypatch.setattr(config, "_main_script_path", None)

    script = tmp_path / "app.py"
    script.write_text("import streamlit as st\n")
    monkeypatch.chdir(tmp_path)

    App("app.py")

    assert config._main_script_path == str(script.resolve())


def test_init_does_not_overwrite_main_script_path_when_set(
    self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """App.__init__ must not clobber a value already set by `streamlit run`."""
    from streamlit import config

    cli_script = tmp_path / "cli_entry.py"
    cli_script.touch()
    monkeypatch.setattr(config, "_main_script_path", str(cli_script))

    App("dashboard/app.py")

    assert config._main_script_path == str(cli_script)
```

### Test 2 — script-level `config.toml` is loaded under direct-uvicorn-style cwd

```python
class TestAppConfigDiscovery:
    """Regression tests for issue #15215."""

    @pytest.fixture(autouse=True)
    def _reset_main_script_path(self) -> Iterator[None]:
        from streamlit import config
        original = config._main_script_path
        config._main_script_path = None
        yield
        config._main_script_path = original

    @pytest.fixture(autouse=True)
    def _reset_config_options(self) -> Iterator[None]:
        from streamlit import config
        original = config._config_options
        config._config_options = None
        yield
        config._config_options = original

    def test_script_level_config_discovered_with_relative_script_path(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Reproduce issue #15215: cwd != script dir, relative script path."""
        from streamlit import config

        project = tmp_path / "myproject"
        myapp = project / "myapp"
        (myapp / ".streamlit").mkdir(parents=True)
        (myapp / ".streamlit" / "config.toml").write_text(
            '[theme]\nprimaryColor = "#ff0000"\n'
        )
        (myapp / "app.py").write_text("import streamlit as st\n")
        monkeypatch.chdir(project)

        App("myapp/app.py")
        config.get_config_options(force_reparse=True)

        assert config.get_option("theme.primaryColor") == "#ff0000"

    def test_script_level_config_discovered_with_absolute_script_path(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Same regression, but with an absolute script path."""
        from streamlit import config

        myapp = tmp_path / "myapp"
        (myapp / ".streamlit").mkdir(parents=True)
        (myapp / ".streamlit" / "config.toml").write_text(
            '[theme]\nprimaryColor = "#00ff00"\n'
        )
        (myapp / "app.py").write_text("import streamlit as st\n")
        monkeypatch.chdir(tmp_path)

        App(str((myapp / "app.py").resolve()))
        config.get_config_options(force_reparse=True)

        assert config.get_option("theme.primaryColor") == "#00ff00"

    def test_get_config_files_includes_script_level_path(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Anti-regression: script-level config path must be in the
        list returned by config.get_config_files."""
        from streamlit import config, file_util

        myapp = tmp_path / "myapp"
        myapp.mkdir()
        (myapp / "app.py").write_text("import streamlit as st\n")
        monkeypatch.chdir(tmp_path)

        App("myapp/app.py")

        expected = file_util.get_main_script_streamlit_file_path(
            str((myapp / "app.py").resolve()), "config.toml"
        )
        files = config.get_config_files("config.toml")
        assert expected in files
```

## 6. E2E test recommendation

**No new E2E test.**
- Existing `e2e_playwright/asgi_app.py` + `asgi_app_test.py` exercises `st.App` via `streamlit run` (already works correctly). Reproducing #15215 needs `cwd != script_dir` and uvicorn launched directly.
- Bug surface is pure Python config wiring; no UI assertion adds coverage.
- One-line fix doesn't justify the CI cost.

## 7. Side effects, risks, mitigations

1. **Process-wide global state**: `config._main_script_path` is module-level. Multi-App-per-process: with `if ... is None` guard, first instance wins. Mirrors `streamlit run` invariant (single app per process).
2. **CLI overwrite avoidance**: `if config._main_script_path is None` guard preserves `streamlit run` behavior.
3. **`_resolve_script_path` idempotency**: handled by caching the resolved path on `self._resolved_script_path` and short-circuiting `_resolve_script_path()` when set.
4. **Cached `_config_options`**: if user code reads `config.get_option` before constructing `App(...)`, cache is populated without script-level file. Existing limitation, unchanged by our fix; under normal direct-uvicorn flow, no `config.get_option` runs before `App.__init__`. Don't add `force_reparse=True` to `__init__` — too heavy.
5. **Existing test compatibility**: `test_relative_path_uses_main_script_path_when_set` (line 1605) sets `_main_script_path` *before* `App(...)`; our guard preserves it. `test_app_accepts_string_path` (line 1270) asserts `app.script_path == Path("main.py")` — kept passing by NOT mutating `self._script_path`. Add autouse reset fixture for test isolation.

## 8. Implementation steps in order

1. Add cached `_resolved_script_path` attribute and the `config._main_script_path` assignment in `App.__init__` in `lib/streamlit/web/server/starlette/starlette_app.py`. Update `_resolve_script_path` to return the cached value when populated.
2. Add module-level (or class-level) autouse fixture in `lib/tests/streamlit/web/server/starlette/starlette_app_test.py` to snapshot/restore `config._main_script_path` and `config._config_options`.
3. Add the new tests:
   - `test_init_sets_main_script_path_when_unset` (in `TestAppInit` or `TestAppScriptPathResolution`)
   - `test_init_does_not_overwrite_main_script_path_when_set`
   - `TestAppConfigDiscovery` class with 3 tests (relative, absolute, `get_config_files` anti-regression)
4. Run targeted test file: `uv run pytest lib/tests/streamlit/web/server/starlette/starlette_app_test.py`
5. Run config tests: `uv run pytest lib/tests/streamlit/config_test.py`
6. Run `make check` before committing.

---

# Executive summary

- **Diverges from submitter's one-line fix**: setting `config._main_script_path` only in `_combined_lifespan` is **insufficient**. `App.__call__` builds the Starlette app *before* the lifespan runs, lazily caching `_config_options` with `_main_script_path` still unset. The lifespan is too late, and `prepare_streamlit_environment` does not re-parse config. Fix must go in `App.__init__`.
- **Recommended fix**: in `App.__init__`, cache the resolved script path on `self._resolved_script_path` and assign `config._main_script_path = str(<cached path>)` guarded by `if config._main_script_path is None`.
- **Idempotency hazard**: assigning `_main_script_path` makes a future `_resolve_script_path` call mis-resolve relative paths. Mitigate by caching on `self` and short-circuiting `_resolve_script_path` to the cached value.
- **Tests**: 5 unit tests in `lib/tests/streamlit/web/server/starlette/starlette_app_test.py`. Add autouse fixture for state isolation. **No E2E** — bug is pure Python wiring.
- **Risks**: process-wide global state (single-App-per-process invariant); existing tests `test_relative_path_uses_main_script_path_when_set` and `test_app_accepts_string_path` keep passing.
