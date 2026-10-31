# Meta-skill discovery: research notes

Notes behind the rewrite of `lib/streamlit/.agents/meta-skill/developing-with-streamlit/scripts/discover.py`. They record what was measured or looked up, so reviewers don't have to repeat it.

## Requirements

- Never cause trouble on the user's machine:
  - no writes, installs, environment creation or sync, network, dialogs, or hangs;
  - never a traceback.
- Callable by agents without extra permission prompts.
- Errors that tell an agent what happened, why, and whether it can be fixed.
- Broad setup coverage on Windows (Git Bash and PowerShell), macOS, and Linux.

## Side effects of environment-manager commands

Measured on 2026-10-31 by running each command with a fresh `HOME` and listing new files.

| Command | Result | Used? |
|---|---|---|
| `poetry env info --path` | Writes nothing; exits 1 when no env exists | Yes, with `--no-plugins --no-interaction`, because plugins load for every command |
| `pipenv --venv` | Creates `~/.local/share/virtualenvs` | No. Pipenv and virtualenvwrapper envs are found from their `.project` files instead |
| `hatch env find` | Writes `~/Library/Application Support/hatch/config.toml` | No. Use `--python` |
| `pdm info --python` | **Creates `.venv`** in the project | No. PDM's default in-project `.venv` and its `.pdm-python` file are read instead |
| `uv run` / `poetry run` (old script) | Can create or sync environments | Removed |

## Launcher auto-install traps

- **Windows Python install manager (`py`, `python`):** when no runtime is installed, any launch command installs the latest release. This is controlled by `automatic_install` / `PYTHON_MANAGER_AUTOMATIC_INSTALL`, which is on by default. The config parser treats any value that doesn't start with `t`, `y`, or `1` as false, so children get `PYTHON_MANAGER_AUTOMATIC_INSTALL=false`. Sources: [docs.python.org/3/using/windows.html](https://docs.python.org/3/using/windows.html), `python/pymanager` `src/manage/config.py`.
- **mise shims** auto-install missing tool versions (`auto_install`, `exec_auto_install`, and `not_found_auto_install` are all on by default), so children get all three set to `false`.
- **Windows App Execution Alias stubs** (`python.exe`/`python3.exe` with no Python installed) only open the Store when run *without* arguments. Probes always pass arguments, so the stub exits with code 9009 and a message, and the search continues.
- **macOS `/usr/bin/python3`** without the Command Line Tools opens an installer dialog. It is skipped unless `DEVELOPER_DIR`, `xcode-select`'s link, or `/Library/Developer/CommandLineTools` provide `usr/bin/python3`.

## Other decisions

- **`--probe` instead of `python -c`:** `-c` puts the cwd first on `sys.path`, so a project's `streamlit/` folder or `streamlit.py` would shadow the package. Running a script puts the script's own folder there instead. `find_spec` never imports the package, and the package check also rejects a stray `streamlit.py` reached through `PYTHONPATH`.
- **Child environment:**
  - `PYTHONDONTWRITEBYTECODE=1`, because `.pth` startup hooks import site-packages modules and would write `__pycache__`;
  - `PYTHONHOME` removed;
  - `stdin=DEVNULL`;
  - `CREATE_NO_WINDOW`;
  - `SetErrorMode` on Windows, which children inherit, so missing-DLL dialogs never block.
- **Timeouts:** `subprocess.run` calls `communicate()` without a timeout after killing a child. On Windows, a `.bat` shim's grandchild can keep the pipes open forever. `Popen` plus a bounded second `communicate()` avoids that.
- **Order:** project envs come before `$VIRTUAL_ENV`, because agent shells often activate the agent's own env. The first interpreter that has Streamlit decides, so an old project install is reported instead of borrowing a newer skill from another Python.
- **Python 3.8 compatibility:** agents may launch the script with an old system Python (macOS ships 3.9.6), and it re-runs itself in each candidate env. CI launches it with 3.9 on Windows and macOS. Verified locally with 3.8.10, 3.9.6, and 3.11+.
- **`${CLAUDE_SKILL_DIR}` / `${CLAUDE_PROJECT_DIR}`:** Claude Code substitutes both in the skill body and in `allowed-tools` Bash rules (code.claude.com/docs/en/skills). Other harnesses leave them literal, so `SKILL.md` tells the agent to replace them. The script also treats an unexpanded or empty `--project-dir` as the cwd. Windows PowerShell 5.1 drops empty `""` arguments, so the flag takes an optional value.
- **Open item:** check by hand that the quoted `allowed-tools` rules match without a permission prompt on Windows, including skill paths with spaces.
