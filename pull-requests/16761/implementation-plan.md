# Implementation plan: Specify browser to be opened (issue #637)

Papercut: [streamlit/streamlit#637](https://github.com/streamlit/streamlit/issues/637)
Status: research / plan only — do not implement in this document's originating task.

## Summary of the feature requirements

Users want `streamlit run` (and `streamlit docs`) to open a **chosen** browser instead of always using the OS default.

**MVP (from the issue):** a config option for the desired browser. Example values from the issue:

- Chrome as an OS application name/path: `google chrome` (macOS), `google-chrome` (Linux), `chrome` (Windows)
- A full executable path, including WSL Windows Chrome:
  `/mnt/c/Program Files (x86)/Google/Chrome/Application/chrome.exe`

**Use cases:** default browser is Safari but Streamlit works better in Firefox/Chrome; testing in different browsers; avoiding a memory-heavy default.

**Maintainer constraints (from closed PRs #11965 and #14901):**

- Johannes (jrieke) likes the feature. Launching Safari via `/Applications/Safari.app/Contents/MacOS/Safari` **failed**. Default-Safari-via-OS-handler works.
- Johannes and Bob: **do not add OS-specific special-casing** of browser names/paths. Hard to debug and maintain; would be a merge blocker.
- Jupyter's portable approach is the inspiration: `c.ServerApp.browser` passed to `webbrowser.get(open_browser)`.
- If the configured browser cannot be resolved or fails to open: **log a warning and fall back** to today's OS-default behavior.
- `server.headless=true` must still skip opening a browser.

**Out of scope:** frontend, protobufs, changing CORS/URL printing, mapping friendly names like `"Google Chrome"` to per-OS executables.

---

## Relevant existing patterns

### Config system

| Piece | Path | Notes |
| --- | --- | --- |
| Option registration | `lib/streamlit/config.py` | `_create_option(key, description=..., default_val=..., type_=...)`. Browser section starts ~line 1311: `_create_section("browser", "Configuration of non-UI browser options.")`. Existing keys: `browser.serverAddress`, `browser.gatherUsageStats`, `browser.serverPort`. |
| Option object | `lib/streamlit/config_option.py` | Auto env var `STREAMLIT_{SNAKE_CASE_KEY}` via `env_var` (e.g. `browser.command` → `STREAMLIT_BROWSER_COMMAND`). `scriptable=False` (default) blocks `st.set_option` after start. |
| CLI flags | `lib/streamlit/web/cli.py` `configurator_options()` | Iterates **all** `_config_options_template` entries and adds `--{key}` Click options. **No extra CLI wiring is needed.** Flag form: `--browser.command=chrome`. |
| Flag overlay | `lib/streamlit/web/bootstrap.py` `load_config_options()` | Converts Click kwargs `browser_command` → `browser.command` and passes them as `options_from_flags`. |
| Precedence | `config.get_config_options()` | Defaults → `~/.streamlit/config.toml` → project/script `config.toml` → env vars → CLI flags. |
| Inventory test | `lib/tests/streamlit/config_test.py` `test_config_option_keys` | Must add the new key to the expected sorted list (alphabetically with the other `browser.*` keys). |
| `streamlit config show` | `lib/streamlit/config_util.py` `show_config()` | Prints visible, non-expired options from `_create_option` descriptions. This is the in-repo user-facing docs surface. |

Empty-string optional configs already exist (`server.baseUrlPath`, `mapbox.token`). Use `default_val=""` and `type_=str`, not `None`.

`browser.command` must **not** be `scriptable`. Opening happens at server start, before the user script runs; `st.set_option` would be too late and is the wrong API.

### Browser launch (current behavior)

`lib/streamlit/cli_util.py`:

```python
def _open_browser_with_webbrowser(url: str) -> None: ...
def _open_browser_with_command(command: str, url: str) -> None: ...  # Popen, stdout/stderr → /dev/null
def open_browser(url: str) -> None: ...
```

`open_browser(url)` today:

1. Windows → `webbrowser.open(url)` (`/dev/null` does not exist; `start` via Popen does not work).
2. Linux/BSD → `xdg-open` via `_open_browser_with_command` if in PATH, else `webbrowser.open`.
3. Darwin → `open` via `_open_browser_with_command`.
4. Else → `streamlit.errors.Error`.

Why not `webbrowser` on Linux/Mac by default: Chrome prints `Created new window in existing browser session` to the terminal. `_open_browser_with_command` swallows that via `/dev/null`.

Callers:

- `lib/streamlit/web/bootstrap.py` `maybe_open_browser()` inside `_on_server_start()` — skips when `server.headless` is true, or when `server.address` is a unix socket. Then `cli_util.open_browser(server_util.get_url(addr))`.
- `lib/streamlit/web/cli.py` `main_docs()` — `cli_util.open_browser("https://docs.streamlit.io")` when `streamlit docs` is invoked with no command argument.

Headless is enforced **only** in `maybe_open_browser`, not inside `open_browser`. Keep it that way: `streamlit docs` should still open a browser.

### Circular import (must not regress)

```
config.py  →  config_util.py  →  cli_util.py
```

`cli_util` **must not** import `config` at module level. Import `config` inside `open_browser()` (or a helper called from it).

Do **not** call `streamlit.logger.get_logger(__name__)` at module level in `cli_util`. `get_logger` → `setup_formatter` → `from streamlit import config`. That runs while `config.py` is still importing `config_util` and `_config_options` does not exist yet. `config_util._get_logger()` is the existing pattern — copy it.

### Tests

- `lib/tests/streamlit/cli_util_test.py` — mutates `env_util.IS_WINDOWS` / `IS_DARWIN` / `IS_LINUX_OR_BSD` globals (leaky). Neighboring tests (`env_util_test.py`, `bootstrap_test.py`) use `patch.object`. New tests (and the existing ones in this file, since it will be edited) should use `patch.object`.
- `lib/tests/streamlit/web/bootstrap_test.py` `BootstrapOnServerStartBrowserTest` — already covers headless / unix-socket / localhost URL. Patches `cli_util.open_browser`. **No change required** if `open_browser` keeps the same signature and headless still short-circuits in bootstrap.
- `lib/tests/conftest.py` — stubs config.toml as `[browser] gatherUsageStats = false`. Default `browser.command=""` will apply unless a test overrides it.
- Config overrides in unit tests: `from tests import testutil` then `testutil.patch_config_options({"browser.command": "firefox"})`.

Prefer pytest-style `def test_*` functions for new tests (`lib/tests/AGENTS.md`). The existing file is a small `unittest.TestCase`; converting it while adding tests is reasonable.

### Jupyter / stdlib `webbrowser` (the portable path)

Jupyter Server: `c.ServerApp.browser` (empty default) → `webbrowser.get(open_browser)` → `controller.open(uri)`. On `webbrowser.Error`, it logs a warning.

Python 3.10–3.14 `webbrowser.get(using)` (verified on 3.14 in this workspace):

| User value | Behavior |
| --- | --- |
| Registered type name (`chrome`, `firefox`, `safari`, `google-chrome`, …) | Returns the platform controller. On macOS, `safari` / `chrome` / `firefox` are `MacOSXOSAScript` (`osascript` `tell application "…" to open location`). **This is why Safari works in Jupyter and failed in PR #11965.** |
| String containing `%s` | `shlex.split`; trailing `&` → `BackgroundBrowser` (does not wait); else `GenericBrowser` (**`p.wait()` — would block `streamlit run`**). |
| Bare executable path whose basename matches a known browser and has **no spaces** | `_synthesize()` may clone a controller. |
| Path with spaces and no `%s` (the WSL Chrome example) | `_synthesize` uses `browser.split()[0]` (`/mnt/c/Program`) → `webbrowser.Error`. |

On this macOS checkout, registered names after `webbrowser.get()` are `chrome`, `firefox`, `macosx`, `safari`. `google chrome` and `google-chrome` are **not** registered names here. The issue's `"google chrome"` example is an `open -a` application name, not a `webbrowser` type name. Document type names (`chrome`), not OS application names.

`MacOSXOSAScript.open("safari")` runs `tell application "safari"` — works. Executing the Safari binary with the URL as argv does not.

### Prior PRs (do not revive these designs)

**#11965 (`browser.preferred`)** — called `_open_browser_with_command` with the raw path, bypassing OS handlers. Safari broke; Windows likely broken (skipped `webbrowser.open`). Module-level `config` import. No tests. CI red. Closed stale.

**#14901 (`browser.command`)** — same Popen bypass. Author considered then **rejected** `webbrowser.get()` because “it only accepts registered type names, not arbitrary paths” — that is incomplete: `get()` also accepts `%s` command templates. Missing `FileNotFoundError` handling (Greptile P1). Tests used `patch.object` (good). Closed stale.

**#11965 maintainer note (sfc-gh-lwilby):** “the solution needs to work *within* the existing OS-specific browser launching framework rather than bypassing it” **and** Johannes: no OS special-casing. Those two notes are in tension if “within the framework” is read as “add preferred-browser logic to Darwin/`open`, Windows/`webbrowser`, Linux/`xdg-open` separately.” The resolution: **keep the existing OS-specific path as the default/fallback; use one portable `webbrowser.get()` path only when the user set a command.** That is Jupyter-shaped, not a third per-OS launcher.

---

## Files to create or modify

Backend only. No frontend, proto, or e2e files.

| File | Action |
| --- | --- |
| `lib/streamlit/config.py` | Add `browser.command` next to the other `browser.*` options (~after `browser.serverPort`). |
| `lib/streamlit/cli_util.py` | Read the option (lazy `config` import); if set, `webbrowser.get()` path; on failure warn + existing OS default. |
| `lib/tests/streamlit/cli_util_test.py` | Fix leaky `IS_*` mutation; add unit tests for the new path (mocks only). |
| `lib/tests/streamlit/config_test.py` | Add `"browser.command"` to `test_config_option_keys`. |

**Do not modify** (behavior already correct):

- `lib/streamlit/web/bootstrap.py` — headless / unix-socket / URL construction stay as they are; they already call `open_browser(url)`.
- `lib/streamlit/web/cli.py` — flags are auto-generated; `streamlit docs` already calls `open_browser`.
- Proto, frontend, Playwright e2e.

**Skills / docs (see decision below):** no dedicated skill section required. Optional one-line CLI example only.

---

## Key decisions and trade-offs

### 1. Launch mechanism: `webbrowser.get()` vs Popen vs per-OS handlers

**Decision:** one portable custom-browser path via `webbrowser.get(configured_value)` + `controller.open(url)`. Keep today's OS-specific code as the **unset/empty default and as fallback**.

| Approach | Safari on macOS | Paths / WSL | OS special-casing | Chrome stdout spam | Block `streamlit run` |
| --- | --- | --- | --- | --- | --- |
| Popen of executable (PRs #11965/#14901) | Breaks | Works if no wait | None, but wrong | Swallowed (`/dev/null`) | No (Popen) |
| Per-OS `open -a` / `xdg-open` / `start` | Works if we special-case `.app` | Messy | **Merge blocker** | Mixed | No |
| `webbrowser.get(name)` (Jupyter) | Works (`MacOSXOSAScript`) | Names + `%s` templates | None | Possible on custom path | `GenericBrowser` **waits** unless trailing `&` |

Accept Chrome's session message **only** on the custom path. Power users opted in; the default path keeps `/dev/null`.

**Command templates and blocking:** `GenericBrowser.open()` calls `p.wait()`. A user value like `/usr/bin/google-chrome %s` would hang `streamlit run` if Chrome stays in the foreground. Stdlib already treats a trailing `&` as `BackgroundBrowser` (does not wait) on all platforms, including Windows.

Implementation detail (not user-facing OS maps): if the configured string contains `%s` and does not already end with `&`, pass `f"{command} &"` into `webbrowser.get()`. If `get(name)` fails, retry once as `f"{shlex.quote(command)} %s &"` so a bare path (including spaces) becomes a template. That covers the issue's WSL example without listing Windows/macOS/Linux binaries.

Do **not** append `&` to registered names (`safari`, `chrome`, …). That would break name lookup.

Do **not** background `controller.open()` in a thread: failure would race with fallback and could open two browsers.

### 2. Config name: `browser.command`

**Decision:** `browser.command` (PR #14901), not `browser.preferred` (PR #11965).

- Matches Jupyter's “command to invoke a web browser” wording and stdlib `webbrowser.get()` (names **or** command templates).
- Existing `browser.*` keys are “how the browser talks to the server”; `command` is still the right section (`_create_section("browser", ...)` is “non-UI browser options”).
- `preferred` sounds like a friendly OS application name (`Google Chrome`), which we are explicitly **not** mapping.

### 3. Fallback

If `browser.command` is unset, empty, or whitespace-only → OS default (no warning).

If it is set and `webbrowser.get` / `open` fails (`webbrowser.Error`, `OSError` including `FileNotFoundError`, or `open()` returns a falsey value) → `_LOGGER.warning` (lazy logger) and OS default. Catch those types only, not bare `Exception`.

Do not validate the executable with `is_executable_in_path` up front. That cannot see registered names like `safari` and is what pushed #11965 toward Popen. Let `webbrowser` fail, then fall back.

### 4. CLI flag

**No dedicated flag.** `configurator_options` already exposes `--browser.command`. Env: `STREAMLIT_BROWSER_COMMAND`. TOML:

```toml
[browser]
command = "chrome"
```

### 5. `server.headless`

Unchanged. `maybe_open_browser` returns before `open_browser`. Do not read `server.headless` inside `cli_util` (would also affect `streamlit docs`).

### 6. Skills / external docs

Per `lib/streamlit/.agents/skills/AGENTS.md`: do **not** add a dedicated skill section for a niche config. Agents discover it via `streamlit config show` / docs.streamlit.io (driven by the `_create_option` description).

Optional, not required: one extra example in `lib/streamlit/.agents/skills/developing-with-streamlit/references/cli.md` next to `--server.headless`. Skip unless the implementer is already touching that file.

### 7. E2E

**None.** This is OS process spawning. Playwright would be flaky and environment-specific. Unit tests with mocks are enough.

---

## Proposed API (concrete)

### Config option

Place in `lib/streamlit/config.py` in the browser section, after `browser.serverPort`:

```python
_create_option(
    "browser.command",
    description="""
        Command used to open a browser when Streamlit starts.

        If this is empty (default), Streamlit uses the operating system's
        default handler.

        Accepted values are those understood by Python's webbrowser.get():
        - A browser type name, such as "chrome", "firefox", "safari"
          (macOS), or "google-chrome" (Linux).
        - A command template containing "%s" as the URL placeholder, for
          example 'open -a Firefox %s' or
          '"/mnt/c/Program Files (x86)/Google/Chrome/Application/chrome.exe" %s'.
        - An executable path. Paths with spaces should use the "%s" template
          form above.

        This option has no effect when server.headless is true.
    """,
    default_val="",
    type_=str,
)
```

(`streamlit config show` already appends a `Default:` line from `default_val`.)

### Functions in `cli_util.py`

Keep `_open_browser_with_webbrowser` and `_open_browser_with_command` unchanged (default path).

```python
def _get_logger() -> logging.Logger:
    """Lazy logger so importing this module during config init stays cycle-free."""
    from streamlit.logger import get_logger

    return get_logger(__name__)


def _webbrowser_using_value(browser_command: str) -> str:
    """Return a webbrowser.get() argument that does not block the Streamlit process."""
    if "%s" in browser_command and not browser_command.rstrip().endswith("&"):
        return f"{browser_command} &"
    return browser_command


def _open_browser_with_configured_command(browser_command: str, url: str) -> bool:
    """Open ``url`` with a user-configured browser via ``webbrowser.get()``.

    Returns True if the browser controller reported success, False if the
    command could not be resolved or failed to open.
    """


def _open_browser_with_os_default(url: str) -> None:
    """Existing Windows / xdg-open / Darwin ``open`` / webbrowser fallback."""


def open_browser(url: str) -> None:
    """Open a web browser pointing to a given URL.

    When browser.command is set, uses Python's webbrowser.get() so registered
    names (including macOS Safari via osascript) work without OS-specific
    branching. Otherwise, and on failure, uses the OS default handler.

    url : str
        The URL. Must include the protocol.
    """
```

Suggested body of `open_browser`:

```python
def open_browser(url: str) -> None:
    from streamlit import config

    browser_command = str(config.get_option("browser.command") or "").strip()
    if browser_command and _open_browser_with_configured_command(browser_command, url):
        return
    if browser_command:
        _get_logger().warning(
            "Could not open the browser configured by browser.command=%r. "
            "Falling back to the system default.",
            browser_command,
        )
    _open_browser_with_os_default(url)
```

Suggested body of `_open_browser_with_configured_command`:

```python
def _open_browser_with_configured_command(browser_command: str, url: str) -> bool:
    import webbrowser

    try:
        controller = webbrowser.get(_webbrowser_using_value(browser_command))
    except webbrowser.Error:
        try:
            controller = webbrowser.get(f"{shlex.quote(browser_command)} %s &")
        except webbrowser.Error:
            return False
    try:
        return bool(controller.open(url))
    except OSError:
        return False
```

Move the current platform `if` chain into `_open_browser_with_os_default` unchanged (including the unsupported-platform `errors.Error`).

Logging: use a logger-owned format string with `%r` for the user value (safe if the command contains `%`). Do **not** pass `stack_info=True` — this is CLI startup, not a user-script call site.

---

## Implementation steps (in order)

1. **Register `browser.command`** in `lib/streamlit/config.py` with the description above. `default_val=""`, `type_=str`, visible, not scriptable, not sensitive.
2. **Add `"browser.command"`** to the expected list in `test_config_option_keys` (with the other `browser.*` keys, sorted).
3. **Refactor `cli_util.open_browser`:**
   - Extract `_open_browser_with_os_default` (current body).
   - Add `_get_logger`, `_webbrowser_using_value`, `_open_browser_with_configured_command`.
   - Lazy-import `config` only inside `open_browser`.
   - Lazy-import `webbrowser` / `shlex` inside the configured-command helper (or next to the existing in-function `webbrowser` import).
4. **Fix existing `cli_util_test.py` tests** to `patch.object(env_util, "IS_*", ...)` instead of assigning globals. Pin `browser.command=""` via `testutil.patch_config_options` so they stay isolated.
5. **Add unit tests** listed below.
6. **Run** `uv run pytest lib/tests/streamlit/cli_util_test.py lib/tests/streamlit/config_test.py::ConfigTest::test_config_option_keys` then `make check` on the changed files.
7. **Manual smoke** (implementer machine, not CI): see checklist at the end.

---

## Test strategy

### Unit tests — `lib/tests/streamlit/cli_util_test.py`

Use pytest-style functions, `@pytest.mark.parametrize` where inputs differ, and `patch.object`. Never actually spawn a browser.

**Existing behavior (keep, but stop leaking globals):**

| Test | Assert |
| --- | --- |
| Linux + `xdg-open` in PATH, `browser.command=""` | `subprocess.Popen` called; `webbrowser.open` not called; `webbrowser.get` not called |
| Linux, no `xdg-open`, `browser.command=""` | `webbrowser.open` called; `Popen` not called |
| Darwin, `browser.command=""` | `Popen` with `open` |
| Windows, `browser.command=""` | `webbrowser.open` called; `Popen` not called |

**Configured command — success:**

| Test | Setup | Assert |
| --- | --- | --- |
| Registered name | `browser.command="firefox"`; `webbrowser.get` returns a mock controller whose `open` returns `True` | `webbrowser.get` called with `"firefox"` (no auto `&`); `controller.open(url)` once; **neither** `Popen` nor `webbrowser.open` (OS default not used) |
| `%s` template | `browser.command="/usr/bin/firefox %s"` | `webbrowser.get` called with `"/usr/bin/firefox %s &"` |
| Template already has `&` | `browser.command="firefox %s &"` | `get` called with that string unchanged |
| Bare path after `get` fails | `get` raises `webbrowser.Error` once, then returns a successful controller | second `get` is `shlex.quote(path) + " %s &"`; `open` called; no OS-default fallback |

**Configured command — fallback:**

| Test | Setup | Assert |
| --- | --- | --- |
| Unknown name | `get` always raises `webbrowser.Error` | warning logged; OS default runs (e.g. Darwin → `Popen`) |
| `open()` returns `False` | controller `open` returns `False` | warning; OS default |
| `open()` raises `OSError` / `FileNotFoundError` | | warning; OS default |
| Whitespace-only command | `browser.command="   "` | treated as unset: **no** `webbrowser.get`, OS default, **no** warning |

**Isolation:**

| Test | Assert |
| --- | --- |
| Headless is **not** `open_browser`'s job | With `browser.command="chrome"` and a successful controller, `open_browser` still opens. Headless coverage stays in `bootstrap_test.py`. |

Patch `streamlit.config.get_option` via `testutil.patch_config_options`. Because `open_browser` does `from streamlit import config` at call time, that patch applies.

Do **not** mock `webbrowser.get` in the “unset command” tests in a way that hides a regression (assert it was not called).

### Unit tests — `lib/tests/streamlit/config_test.py`

- `test_config_option_keys` includes `browser.command`.
- Optional: `get_option("browser.command") == ""` at default (low value; skip if the inventory test is enough).

### Unit tests — bootstrap / CLI

No new tests unless `open_browser`'s signature changes (it should not). Existing `test_does_not_open_browser_in_headless_mode` remains the headless contract.

### E2E

Do not add Playwright tests.

### Manual smoke (implementer, before PR)

On macOS (the Safari regression from #11965):

1. Unset `browser.command` → default browser, no hang, no extra Chrome log if default is Chrome (still using `open`).
2. `[browser] command = "safari"` → Safari opens the app URL (no “Safari cannot open” dialog).
3. `[browser] command = "chrome"` and `"firefox"` → those apps open.
4. `command = "/Applications/Safari.app/Contents/MacOS/Safari"` → warning + OS default (or, if stdlib synthesizes an OSAScript clone, Safari still opens — either is acceptable; do **not** special-case Safari).
5. `streamlit run app.py --server.headless=true` with `command = "chrome"` → no browser.
6. `streamlit run app.py --browser.command=firefox` → Firefox.
7. `streamlit docs` with `command = "chrome"` in `~/.streamlit/config.toml` → docs URL in Chrome.

Linux/Windows: at least one registered name (`google-chrome` / `firefox` / `chrome`) and one quoted `%s` path.

---

## Flow

```mermaid
flowchart TD
    A["open_browser(url)"] --> B{"browser.command set and non-blank?"}
    B -- No --> Z["_open_browser_with_os_default"]
    B -- Yes --> C["webbrowser.get(using)"]
    C -- Error --> D["webbrowser.get(quoted path + ' %s &')"]
    D -- Error --> W["log warning"]
    C -- OK --> E["controller.open(url)"]
    D -- OK --> E
    E -- True --> F[Return]
    E -- False / OSError --> W
    W --> Z
    Z --> G{"platform"}
    G -- Windows --> H["webbrowser.open"]
    G -- Linux + xdg-open --> I["Popen xdg-open, stdout /dev/null"]
    G -- Linux no xdg-open --> H
    G -- Darwin --> J["Popen open, stdout /dev/null"]
```

`maybe_open_browser` is upstream of `A` and already returns when `server.headless` is true.

---

## Non-goals / explicit non-work

- Mapping `"Google Chrome"` / `"google chrome"` to per-OS executables.
- Changing default-path stdout swallowing.
- Passing `browser.command` as an `open_browser` argument (keep config read inside `open_browser` so `streamlit docs` and `streamlit run` share behavior).
- Respecting the stdlib `BROWSER` environment variable on the default Mac/Linux path (today those paths bypass `webbrowser`; this feature is the supported override).
- Frontend, protobuf, e2e, changelog (changelog is a release-time docs repo task).
