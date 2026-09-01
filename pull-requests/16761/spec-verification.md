# Spec verification: Specify browser to be opened (#637)

Date: 2026-09-01
Branch: `feature/specify-browser-to-open`

## Requirements from the issue

| Requirement | Status | Notes |
| --- | --- | --- |
| Config option to choose the browser opened on `streamlit run` | Met | `browser.command` in `.streamlit/config.toml`, `--browser.command`, `STREAMLIT_BROWSER_COMMAND` |
| Example: Chrome as an OS application name (`google chrome` / `google-chrome` / `chrome`) | Partial / documented | Values are Python `webbrowser.get()` type names and command templates, not OS application names. Use `chrome`, `firefox`, `safari`, or `google-chrome` (Linux). Mapping `"google chrome"` → per-OS executables was rejected as OS special-casing (maintainer merge blocker on prior PRs). |
| Full executable path, including WSL paths with spaces | Met | Bare paths retry as `shlex.quote(path) + " %s &"`; `%s` templates are also accepted |
| Unset → OS default | Met | Empty/whitespace `browser.command` uses `open` / `xdg-open` / `webbrowser.open` |
| `server.headless=true` still does not open a browser | Met | Unchanged in `maybe_open_browser`; option docstring notes this |
| No OS-specific special-casing of browser names | Met | Single `webbrowser.get()` path for configured browsers |
| Safari on macOS must work | Met by design | Registered name `safari` uses `MacOSXOSAScript` (osascript), not the Safari binary |

## Divergences (intentional)

1. **Config name** is `browser.command`, not a generic "preferred browser" friendly-name option. Matches Jupyter's "command to invoke a web browser" and closed PR #14901.
2. **Accepted values** are `webbrowser.get()` names and `%s` command templates, not `open -a "Google Chrome"` application names (except as a user-supplied `%s` template).
3. **No E2E tests.** This is process spawning; unit tests mock `webbrowser` / `Popen`.
4. **Custom-browser path does not swallow Chrome stdout.** Default OS path still does. Power users who set `browser.command` opt into `webbrowser` behavior (same as Jupyter).

## Files

- `lib/streamlit/config.py`
- `lib/streamlit/cli_util.py`
- `lib/tests/streamlit/cli_util_test.py`
- `lib/tests/streamlit/config_test.py`
