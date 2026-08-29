# Implementation plan: defensive meta-skill discovery (PR1)

**Feature:** `spec-defensive-meta-skill-discovery`
**Spec:** `specs/2026-08-29-defensive-meta-skill-discovery/tech-spec.md`
**Scope:** PR1 only — rewrite `discover.py`, meta `SKILL.md`, Ubuntu tests, Windows discovery job.
**Out of this PR:** content-skill POSIX `grep`/`lsof` cleanup (spec PR2). No `st.*` API. No E2E Playwright. Do not change `skills.py` symlink install or Windows global fallback.

This is a standalone stdlib CLI, not an importable `streamlit.*` module. Success stdout stays one path. Failures must not return a confidently wrong path.

---

## 1. Summary of requirements

Harden the **meta-skill** that `streamlit skills --global` (and Windows no-symlink fallback) copies into `~/.agents/skills/`. Agents run `scripts/discover.py` to find **this project's** bundled content skill:

`<streamlit-package>/.agents/skills/developing-with-streamlit/SKILL.md`

Today the script picks **one** interpreter and stops. That yields wrong answers (stale `$VIRTUAL_ENV`, Store stubs, conda `python.exe` missed, `import streamlit` banners parsed as paths, unbounded git walk, hard-fail on literal `${CLAUDE_PROJECT_DIR}`).

### Goals (spec)

1. Return a usable bundled `SKILL.md` when one exists, **without importing Streamlit** and **without installing/syncing dependencies**.
2. Keep searching after a miss, old install, or failed probe. Only a **usable** skill short-circuits.
3. On total failure: one `ERROR[CODE]` block, attempt log, docs URL, quoted install advice. Never run install advice unless the user asked. No `source activate`.
4. Land Windows layout validation **in this PR** (first `windows-latest` job in the repo).

### Locked probe order (per candidate: filesystem, then subprocess)

1. `--python` — exclusive; skip every other candidate.
2. `<project>/.venv`, then `<project>/venv` **only if** `pyvenv.cfg` exists. Not `env/`.
3. Same on parent, then git root (≤ **20** ancestors, same cap as `skills._MAX_REPO_ROOT_WALK_DEPTH`). Skip duplicate resolved interpreters.
4. `$VIRTUAL_ENV` (after project venvs — agent shells often point this at the agent, not the app).
5. `$CONDA_PREFIX`
6. `sys.executable` if not already listed (best-effort; often the agent's Python).
7. `pipenv` / `poetry` / `pdm` / `uv run --no-sync --quiet python` only if the CLI is on `PATH` **and** `Pipfile` / `poetry.lock` / `pdm.lock` / `uv.lock` exists at `project_dir` **or an ancestor** (cap the ancestor walk at 20 as well).
8. Windows: `py -3` (skip if `py` is missing).
9. System: Windows `python` then `python3`; POSIX `python3` then `python`.

`find_venv_python`:

- Windows: `<root>\python.exe` (conda) **and** `<root>\Scripts\python.exe`
- POSIX: `<root>/bin/python` **and** `<root>/bin/python3`

Filesystem lookup (free; does not charge the budget):

- Windows: `<prefix>\Lib\site-packages\streamlit`
- POSIX: `<prefix>/lib/python*/site-packages/streamlit`; if several, prefer one that already has the skill file
- Editable installs are a filesystem miss → fall through to subprocess

**Budget:** charge **subprocess wall time only**. Global 60s. Direct probe timeout ~10s; manager wrappers ~30s. Remaining candidates after exhaustion are `not tried`.

### Outcomes (exit codes)

| ID | Exit | When |
|---|---|---|
| (success) | 0 | Usable `SKILL.md`; stdout is exactly one path. `--verbose` adds `discovered via: <tag> <interpreter>` on stderr. |
| `ERROR[NO_STREAMLIT]` | 1 | ≥1 candidate inspected; none had Streamlit |
| `ERROR[NO_USABLE_SKILL]` | 2 | Highest-priority **inspected** candidate had Streamlit but no usable bundled skill (v1: do not split TOO_OLD vs INCOMPLETE) |
| `ERROR[NO_PROJECT_PYTHON]` | 3 | Nothing started (no candidates) |
| `ERROR[SKILLS_LAYOUT_CHANGED]` | 4 | Highest-priority inspected candidate has `.agents/skills/` without the expected file |
| `ERROR[INVALID_ARGS]` | 5 | Bad `--python` or unknown flags. **Not** for a bad `--project-dir`. |
| `ERROR[INTERNAL]` | 6 | Unexpected exception |
| `ERROR[PROBE_FAILED]` | 7 | Candidates were attempted but **none** were successfully inspected (timeouts, Store stubs, garbage stdout). Message: could not inspect any interpreter — **not** “Streamlit is not installed.” |

**Final error** = outcome of the **highest-priority inspected** candidate. Do not compare severity across candidates (a low-priority `LAYOUT_CHANGED` must not hide a project-venv `NO_STREAMLIT`).

`--project-dir`: expand `~` / env vars; light MSYS `/c/...` → `C:\...`. Unexpanded `${...}` or a path that does not exist → **WARNING on stderr, use cwd**. Hard-fail only `--python` / unknown flags.

Every non-zero stderr block ends with `https://docs.streamlit.io/llms-full.txt`. Install advice is last, quoted, and must not be executed unless the user approves. Prefer `uv add` / `uv pip` when `uv.lock` is present.

### Meta-skill `SKILL.md`

Frontmatter: `name`, `description`, `license`, `allowed-tools`. No `compatibility`, no unused `metadata`.

```yaml
allowed-tools: Read Glob Bash(py -3 ${CLAUDE_SKILL_DIR}/scripts/discover.py *) Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/discover.py *) Bash(python ${CLAUDE_SKILL_DIR}/scripts/discover.py *)
```

Grants must match the body (interpreter + script + `*`). Not `Bash(python *)`. Body is Windows-first, then POSIX; quote paths. Exit 0 → Read stdout path. Non-zero → manual ladder in spec §5.1 (copy the one-physical-line PowerShell/POSIX snippets verbatim).

### Explicitly do not do

- Hatch, pixi, pyenv-virtualenv, direnv, `UV_PROJECT_ENVIRONMENT`
- Change `skills.py` install / Windows global fallback
- Rename the meta-skill
- `python -P` / `python -I`
- Reject every path under `project_dir` (breaks in-tree / editable Streamlit)
- Reject every path containing `WindowsApps` (only the App Execution Alias dir)
- Distinguish TOO_OLD vs INCOMPLETE via dist-info
- Content-skill POSIX cleanup (PR2)
- Playwright E2E
- Full Windows Python matrix
- Hook the Windows job into `nightly.yml` (not required; Ubuntu `python-tests.yml` already covers the script on nightly)

---

## 2. Relevant existing patterns

Verified against the tree (gaps filled below).

### `discover.py` today (`lib/streamlit/.agents/meta-skill/developing-with-streamlit/scripts/discover.py`)

- Standalone stdlib CLI, `# ruff: noqa: T201`, Apache header.
- **One** interpreter: `$VIRTUAL_ENV` first, then `.venv` / parent / unbounded git-root `.venv`, `$CONDA_PREFIX`, pipenv/poetry/pdm/`uv run --quiet python`, then `python3`/`python`.
- `find_venv_python` only `bin/python` and `Scripts/python.exe` — misses Windows conda `<root>\python.exe`.
- `find_git_root` walks `start.parents` with **no cap**.
- Probe: `import streamlit; print(streamlit.__path__[0])` — banners and a lone `streamlit.py` can become a fake path.
- argparse: `--project-dir` hard-fails if not a directory (exit 5). No `--python`, no `--verbose`.
- Errors start with `ERROR:` not `ERROR[CODE]`. Exit codes 0–5 only.
- System install advice includes `source .venv/bin/activate` (forbidden).
- `uv run` has no `--no-sync`. Manager lockfiles are checked only at `project_dir`, not ancestors.
- `sys.executable` is ignored.

Keep: copyright header, `from __future__ import annotations`, stdlib-only, `subprocess` `# noqa: S404` / `# noqa: S603`, printing as the CLI interface.

### Meta `SKILL.md` today

- `allowed-tools: Bash(python …discover.py:*) Bash(python3 …discover.py:*)` — colon-glob, no `Read`/`Glob`, no `py -3`, no `python` grant matching spec spacing.
- Body is a short POSIX-only usage blurb. Replace with Windows-first launchers + §5.1 ladder.
- No `license` field. Add `license: Apache-2.0` (package license in `lib/pyproject.toml`).

### `skills.py`

- `_MAX_REPO_ROOT_WALK_DEPTH = 20` — `discover.py` git (and lockfile) walks must match.
- `_get_meta_skill_dir()` / `_get_source_skills_dir()` — do not change.
- Global install already requires `SKILL.md` **and** `scripts/discover.py`. Packaging glob already includes `**/*.py` under the meta-skill. No packaging change expected unless we add non-md/py files (we will not).

### Tests today

- `lib/tests/streamlit/web/skills_test.py` `TestVendoredMetaSkillDiscovery.test_discover_py_resolves_bundled_content_skill` forces `VIRTUAL_ENV` because `sys.executable` is ignored. Spec: drop that pin; let `sys.executable` win (clear inherited `VIRTUAL_ENV` / `CONDA_PREFIX` in the subprocess env so uv’s venv cannot mask the path).
- That class is a thin pytest class (no `unittest.TestCase`); keep the one vendored smoke there. Put **all new guardrails** in `lib/tests/streamlit/web/meta_skill_discover_test.py` as standalone `def test_*` functions (`lib/tests/AGENTS.md`).
- `lib/tests/conftest.py` imports `streamlit` at collection time and sets `HOME=/mock/home/folder`. Consequences:
  - Windows CI **must** `pip install -e lib` (or equivalent) or collection fails.
  - `~` expansion tests must monkeypatch `HOME` / `USERPROFILE`, not rely on the real home or on conftest’s POSIX mock path on Windows.
- Coverage omit already excludes `streamlit/.agents/*` (`lib/pyproject.toml`). New tests do not need coverage pragmas for the script itself.
- **No `spec_from_file_location` usage in this repo.** Closest CLI patterns: `lib/tests/scripts/update_name_test.py` (subprocess against a copied script) and the vendored discover smoke (subprocess). Introduce importlib loading for helper unit tests; keep subprocess for e2e/smokes.
- **No custom `ArgumentParser.error` in this repo.** Current discover maps `SystemExit` from `parse_args` to exit 5 (and 0 for `--help`). Keep that, and override `error()` so stderr **starts with** `ERROR[INVALID_ARGS]`.
- OS branching tests: `patch("os.name", "nt")` / `"posix"` in `starlette_server_test.py`; `@mock.patch("….os.name", "nt")` in `file_uploader_utils_test.py`. Patch **the discover module’s** `os.name` after importlib load.
- `lib/tests/AGENTS.md`: pytest-style functions, numpydoc, fully annotated, top-level imports. `lib/tests/**` already ignores ANN/D in ruff, but still annotate as required by the test guide.

### Ruff / types

- `"lib/streamlit/.agents/**"` already ignores `INP` (no `__init__.py` in skill trees).
- `discover.py` already has `# ruff: noqa: T201`.
- mypy `files` includes `lib/streamlit/`, so `discover.py` **is type-checked**. Annotate everything. 3.10-safe: `IntEnum` / `Enum`, not `StrEnum` (3.11+).
- `ty` also walks `lib/streamlit`. Prefer real annotations over suppressions.

### Workflows

- **No `windows-latest` job exists** anywhere under `.github/workflows/`. This is the first.
- Pin: `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1`, `actions/setup-python@5fda3b95a4ea91299a34e894583c3862153e4b97 # v7.0.0`.
- Path-filter example: `.github/workflows/snapshot-hygiene.yml` / `spec-validation.yml` (`on.pull_request.paths` + `on.push.paths`).
- Adding a workflow **requires** a Workflow Reference row in `.github/workflows/AGENTS.md`. `.cursor/rules/workflows.mdc` is generated — run `uv run python scripts/generate_agent_rules.py` after editing `AGENTS.md`.
- Do **not** use `make_init` / `make` / frontend / uv lock. Spec: `windows-latest`, Python 3.12, pip pytest + editable `lib`.
- `lib/pyproject.toml` `readme = "README.md"` and there is **no** `lib/README.md` in the tree; `Makefile` copies `README.md` → `lib/README.md` before package builds. The Windows job must copy it before `pip install -e lib`.
- Root pytest config lives in `lib/pyproject.toml` with `addopts = "--cov=streamlit …"`. `pip install pytest` does **not** install pytest-cov. Invoke pytest with `-o addopts=` (or equivalent) so collection does not require pytest-cov.
- pytest is not a runtime dep of `lib/pyproject.toml`; installing pytest separately is required.

---

## 3. Files to create or modify

| File | Action |
|---|---|
| `lib/streamlit/.agents/meta-skill/developing-with-streamlit/scripts/discover.py` | Rewrite: per-candidate discovery, budget, probe snippet, `ERROR[CODE]`, `--python` / `--verbose` |
| `lib/streamlit/.agents/meta-skill/developing-with-streamlit/SKILL.md` | Frontmatter + Windows-first body + §5.1 manual ladder |
| `lib/tests/streamlit/web/meta_skill_discover_test.py` | **Create.** All spec §6 guardrails |
| `lib/tests/streamlit/web/skills_test.py` | Drop forced `VIRTUAL_ENV` in vendored smoke; exercise `sys.executable` |
| `.github/workflows/windows-meta-skill-discovery.yml` | **Create.** First `windows-latest` job |
| `.github/workflows/AGENTS.md` | Add Workflow Reference row (CI & Testing) |
| `.cursor/rules/workflows.mdc` | Regenerated via `scripts/generate_agent_rules.py` (do not hand-edit) |

**Do not modify:** `lib/streamlit/web/skills.py`, content skill under `lib/streamlit/.agents/skills/`, packaging globs (unless a review finds a missing pattern — none expected), Playwright tests.

---

## 4. Implementation steps (order)

### Step 0 — Keep the rewrite testable

Do not try to import `discover.py` as `streamlit.…`. Tests will load it with `importlib.util.spec_from_file_location`. Structure the script as functions + small dataclasses so helpers can be unit-tested without spawning subprocesses for every case.

Suggested load helper in the test file:

```python
_DISCOVER_PY = (
    Path(streamlit.__file__).resolve().parent
    / ".agents"
    / "meta-skill"
    / "developing-with-streamlit"
    / "scripts"
    / "discover.py"
)

def _load_discover() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "meta_skill_discover", _DISCOVER_PY
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
```

Use a fixture that returns the loaded module. Module name `meta_skill_discover` avoids colliding with any `discover` helper.

Prefix module-private names with `_` (CLI script, not a public API). Tests access them on the loaded module object.

### Step 1 — Types, constants, CLI surface

Implement the sketches in §6 in `discover.py`: outcome enum, candidate dataclass, budget, path helpers, argparse.

CLI:

```text
python scripts/discover.py [--project-dir DIR] [--python EXECUTABLE] [--verbose]
```

Custom parser `error()` must print a line starting with `ERROR[INVALID_ARGS]` then `SystemExit(5)`. `--help` stays exit 0.

At process start, reconfigure **this** process’s stdout/stderr to UTF-8 **without** replacing characters (`reconfigure(encoding="utf-8")` when available). Child `subprocess.run(..., encoding="utf-8", errors="replace")` is the decode guard.

Wrap `main()` in `if __name__ == "__main__":` with a top-level `except Exception` → `ERROR[INTERNAL]` exit 6 (no traceback on stderr). Expected argparse/CLI errors are not INTERNAL.

### Step 2 — Resolve `--project-dir` and `--python`

- Default project dir: `Path.cwd()`.
- Expand `os.path.expanduser` then `expandvars`.
- On `os.name == "nt"`, if the string matches `^/[A-Za-z](/|$)`, convert `/c/foo` → `C:\foo` (light MSYS).
- After expansion: if the string still contains `${` **or** the path is not an existing directory → print `WARNING: …` on stderr and use cwd. Do **not** exit 5.
- `--python`: expand similarly. Missing / not a file → `ERROR[INVALID_ARGS]` exit 5. Exclusive: `iter_candidates` returns only that candidate.

### Step 3 — Candidate enumeration

Implement `_iter_candidates(project_dir, python_flag) -> list[Candidate]`. Dedup by resolved executable path (for path-based candidates) and by `(tuple(argv), tag)` for PATH wrappers. Skip `.venv` entries whose interpreter is missing. Include `venv/` only when `pyvenv.cfg` exists.

Git walk: copy the bounded loop from `skills._find_git_root` (20 iterations, stop at filesystem root). Treat `.git` as file or directory (worktrees), matching today’s `exists()` behavior.

Lockfile walk: from `project_dir` up to 20 ancestors, first `Pipfile` / `poetry.lock` / `pdm.lock` / `uv.lock` wins per tool. Only emit a manager candidate if `shutil.which(tool)` is set.

`uv` argv: `["uv", "run", "--no-sync", "--quiet", "python"]` (kind=`manager`).

Store-alias skip happens at **probe time**, not enumeration: if the resolved interpreter is inside `%LOCALAPPDATA%\Microsoft\WindowsApps\` (that directory only), record `skipped_stub` and do not count as inspected.

`sys.executable`: skip if its resolve() already appears. Tag `sys-executable`.

### Step 4 — Filesystem lookup then subprocess

For each candidate, while budget remains:

1. If `prefix` is set, `_filesystem_lookup(prefix)`:
   - Windows: `prefix / "Lib" / "site-packages" / "streamlit"`
   - POSIX: glob `prefix / "lib" / "python*" / "site-packages" / "streamlit"`; prefer a hit that already contains the skill file
2. If that package dir has a usable `SKILL.md` → print path, optional verbose stderr, exit 0.
3. Else run the subprocess probe (if argv is runnable and budget allows). Parse **last** `STREAMLIT_PKG=` line. Structural package check is **inside the child**; parent also refuses a printed path that is a lone `streamlit.py`.
4. Classify that candidate (`usable` / `no_streamlit` / `no_usable_skill` / `layout_changed` / `probe_failed`). Usable → stop all. Otherwise continue.
5. Charge only subprocess elapsed time. If remaining budget is 0, mark the rest `not tried`.

Usable skill path (identical to today):

```text
<package>/.agents/skills/developing-with-streamlit/SKILL.md
```

- File exists → success.
- `.agents/skills/` is a directory and the expected file is missing → `SKILLS_LAYOUT_CHANGED` for this candidate.
- Streamlit package found but no `.agents/skills/` → `NO_USABLE_SKILL` (upgrade/reinstall or docs). Do not infer version from missing files.

### Step 5 — Probe subprocess

Never `import streamlit` in the parent. Child snippet must be 3.10-safe, no `-P`/`-I`.

Child env: copy `os.environ`, set `PYTHONIOENCODING=utf-8`, `PYTHONUTF8=1`, **pop** `PYTHONPATH` and `PYTHONHOME`. `cwd=project_dir`. Timeouts: `min(kind_cap, budget.remaining)`.

Catch `TimeoutExpired`, `FileNotFoundError`, `PermissionError`, `OSError`, `ValueError`, `UnicodeError` per candidate → `probe_failed` (not inspected). Do not abort the whole search unless budget is exhausted.

Garbage stdout (no `STREAMLIT_PKG=` line, or path fails the package check) → not a Streamlit hit; treat as `no_streamlit` if the child exited 0 with empty/unusable output after a successful run, or `probe_failed` if the child crashed / timed out / produced undecodable junk. Spec’s PROBE_FAILED overall is when **no** candidate was successfully inspected — a clean “find_spec returned None” **is** an inspection (`NO_STREAMLIT`).

### Step 6 — Error reporting

Build an attempt log (tag, interpreter display, status). On non-zero:

1. `ERROR[CODE]:` + human message (code-specific; `PROBE_FAILED` must not say Streamlit is not installed).
2. Attempt log, including `not tried`.
3. Quoted install advice last. No `source …/activate`. If `uv.lock` exists at project_dir or an ancestor, prefer `uv add streamlit` / `uv pip install streamlit`. Otherwise keep tag-targeted advice (venv python `-m pip`, `poetry add`, etc.).
4. Always end with `https://docs.streamlit.io/llms-full.txt`.

`--verbose` on success only needs the one stderr line; on failure the attempt log is always printed (verbose may add interpreter details already in the log).

### Step 7 — Meta `SKILL.md`

Replace body. Frontmatter as spec. Body launchers (quote paths; mention that a literal `${CLAUDE_PROJECT_DIR}` is OK — the script warns and uses cwd):

1. `py -3 "${CLAUDE_SKILL_DIR}/scripts/discover.py" --project-dir "${CLAUDE_PROJECT_DIR}"`
2. `python3 "${CLAUDE_SKILL_DIR}/scripts/discover.py" --project-dir "${CLAUDE_PROJECT_DIR}"`
3. `python "${CLAUDE_SKILL_DIR}/scripts/discover.py" --project-dir "${CLAUDE_PROJECT_DIR}"` — required so the `python` grant matches the body.

Windows first in prose and in the fenced commands. Then POSIX. Exit 0 → Read the stdout path. Non-zero → paste spec §5.1 one-liners **exactly** (one physical line each), then glob project+parent only, then docs URL. Do not tell the agent to install packages unless the user asked.

### Step 8 — Tests (see §7)

Write `meta_skill_discover_test.py` covering every spec §6 case. Patch `VIRTUAL_ENV` in the vendored smoke.

### Step 9 — Windows workflow

Create `.github/workflows/windows-meta-skill-discovery.yml`:

- `on.push` / `on.pull_request` (`opened`, `synchronize`, `reopened`) with **the same path filter on both**.
- `concurrency` group; `permissions.contents: read`; `persist-credentials: false`.
- Job `meta-skill-discover` on `windows-latest`.
- Checkout (SHA pin above). Skip submodules (not needed for `pip install -e lib`).
- `actions/setup-python` 3.12 (SHA pin above).
- Copy README then install:

  ```text
  Copy-Item README.md lib/README.md
  python -m pip install pytest
  python -m pip install -e lib
  python -m pytest lib/tests/streamlit/web/meta_skill_discover_test.py -o addopts= -q
  ```

  `-o addopts=` drops `--cov=streamlit` from `lib/pyproject.toml` so pytest-cov is not required.

Path filter (spec: `.agents/**`, this test, `web/skills.py`, packaging files), plus the workflow file itself:

```yaml
paths:
  - "lib/streamlit/.agents/**"
  - "lib/tests/streamlit/web/meta_skill_discover_test.py"
  - "lib/streamlit/web/skills.py"
  - "lib/pyproject.toml"
  - ".github/workflows/windows-meta-skill-discovery.yml"
```

`skills_test.py` is Ubuntu-only via `python-tests.yml`; omit it from the Windows path filter.

Do not add `workflow_call` from `nightly.yml` in PR1.

Update `.github/workflows/AGENTS.md` CI & Testing table, then:

```text
uv run python scripts/generate_agent_rules.py
```

### Step 10 — Verify

From repo root:

```text
uv run pytest lib/tests/streamlit/web/meta_skill_discover_test.py lib/tests/streamlit/web/skills_test.py -k discover
uv run ruff check lib/streamlit/.agents/meta-skill lib/tests/streamlit/web/meta_skill_discover_test.py
uv run mypy lib/streamlit/.agents/meta-skill/developing-with-streamlit/scripts/discover.py
```

Then `make check` on the changed set (checking-changes skill). No Playwright. Manual `python scripts/discover.py --project-dir .` smoke against this checkout’s editable Streamlit is useful but not a substitute for the planted-venv tests.

---

## 5. Key decisions (locked by spec — do not reopen)

| Topic | Decision |
|---|---|
| Probe order | Per candidate: filesystem then subprocess, then the next candidate |
| Project vs `$VIRTUAL_ENV` | Project `.venv`/`venv` first. `--python` if the user wants the activated env. `--verbose` prints the winner on stderr |
| Unusable Streamlit | Recorded, not terminal. Final error = highest-priority **inspected** candidate |
| Dependencies | No install/sync. `uv run --no-sync`. Direct `python -c` may still run `.pth` / `sitecustomize` |
| `--project-dir` | Warn + cwd if missing/unexpanded. Hard-fail only `--python` / unknown flags |
| `--python` | Keep. Exclusive |
| `--verbose` | Winner on stderr; stdout stays one path |
| `allowed-tools` | `Read`, `Glob`, plus launcher-anchored grants matching the body. Not `Bash(python *)` |
| Shadowing | Reject lone `streamlit.py`. Do **not** reject every path under `project_dir` |
| Child flags | No `-P`/`-I`. Sanitize `sys.path` in the snippet. Drop inherited `PYTHONPATH`/`PYTHONHOME` |
| Store stubs | Only `%LOCALAPPDATA%\Microsoft\WindowsApps\` |
| Extra dirs | `.venv` always; `venv` only with `pyvenv.cfg`; not `env/` |
| Git walk | Cap 20 |
| Frontmatter | `name`, `description`, `license`, `allowed-tools` only |
| Windows CI | Same PR as the script |
| TOO_OLD vs INCOMPLETE | Deferred; one `NO_USABLE_SKILL` |
| PR2 POSIX cleanup | Out of scope |

---

## 6. Concrete sketches for `discover.py`

Illustrative. Names may shift by a prefix; behavior must match the spec.

```python
from __future__ import annotations

import argparse
import os
import sys
import time
from dataclasses import dataclass, field
from enum import IntEnum
from pathlib import Path
from typing import Literal

_MAX_WALK_DEPTH = 20  # skills._MAX_REPO_ROOT_WALK_DEPTH
_GLOBAL_BUDGET_S = 60.0
_DIRECT_TIMEOUT_S = 10.0
_MANAGER_TIMEOUT_S = 30.0
_SKILL_REL = Path(".agents") / "skills" / "developing-with-streamlit" / "SKILL.md"
_DOCS_URL = "https://docs.streamlit.io/llms-full.txt"
_SENTINEL = "STREAMLIT_PKG="

class Outcome(IntEnum):
    SUCCESS = 0
    NO_STREAMLIT = 1
    NO_USABLE_SKILL = 2
    NO_PROJECT_PYTHON = 3
    SKILLS_LAYOUT_CHANGED = 4
    INVALID_ARGS = 5
    INTERNAL = 6
    PROBE_FAILED = 7

_ERROR_NAME: dict[Outcome, str] = {
    Outcome.NO_STREAMLIT: "NO_STREAMLIT",
    Outcome.NO_USABLE_SKILL: "NO_USABLE_SKILL",
    Outcome.NO_PROJECT_PYTHON: "NO_PROJECT_PYTHON",
    Outcome.SKILLS_LAYOUT_CHANGED: "SKILLS_LAYOUT_CHANGED",
    Outcome.INVALID_ARGS: "INVALID_ARGS",
    Outcome.INTERNAL: "INTERNAL",
    Outcome.PROBE_FAILED: "PROBE_FAILED",
}

@dataclass(frozen=True)
class Candidate:
    tag: str
    argv: list[str]
    kind: Literal["direct", "manager"]
    prefix: Path | None  # env root for filesystem lookup; None for PATH wrappers

@dataclass
class ProbeBudget:
    remaining: float = _GLOBAL_BUDGET_S

    def timeout_for(self, kind: Literal["direct", "manager"]) -> float:
        cap = _DIRECT_TIMEOUT_S if kind == "direct" else _MANAGER_TIMEOUT_S
        return min(cap, max(0.0, self.remaining))

    def charge(self, elapsed: float) -> None:
        self.remaining = max(0.0, self.remaining - elapsed)

    def exhausted(self) -> bool:
        return self.remaining <= 0.0

@dataclass
class Attempt:
    tag: str
    display: str
    status: str  # usable | no_streamlit | no_usable_skill | layout_changed | probe_failed | skipped_stub | not_tried
```

**Filesystem lookup**

```python
def _find_venv_python(venv_root: Path) -> Path | None:
    if os.name == "nt":
        candidates = (venv_root / "python.exe", venv_root / "Scripts" / "python.exe")
    else:
        candidates = (venv_root / "bin" / "python", venv_root / "bin" / "python3")
    return next((p for p in candidates if p.is_file()), None)

def _filesystem_lookup(prefix: Path) -> Path | None:
    """Return a streamlit package dir if it exists under prefix, else None."""
    if os.name == "nt":
        pkg = prefix / "Lib" / "site-packages" / "streamlit"
        return pkg if pkg.is_dir() else None
    hits = sorted(prefix.glob("lib/python*/site-packages/streamlit"))
    if not hits:
        return None
    with_skill = [h for h in hits if (h / _SKILL_REL).is_file()]
    return with_skill[0] if with_skill else hits[0]
```

**Skill classification** (parent, after a package dir is known):

```python
def _classify_package(pkg: Path) -> Outcome | Path:
    skill = pkg / _SKILL_REL
    if skill.is_file():
        return skill.resolve()
    agents = pkg / ".agents" / "skills"
    if agents.is_dir():
        return Outcome.SKILLS_LAYOUT_CHANGED
    return Outcome.NO_USABLE_SKILL
```

**Child probe snippet** (single string; 3.10-safe). Parent parses the **last** `STREAMLIT_PKG=` line so banners cannot win.

```python
_PROBE_SNIPPET = r"""
import importlib.util
import pathlib
import sys
cwd = pathlib.Path(".").resolve()
sys.path[:] = [
    p for p in sys.path
    if p and pathlib.Path(p).resolve() != cwd
]
spec = importlib.util.find_spec("streamlit")
ok = (
    spec is not None
    and spec.origin
    and spec.submodule_search_locations
    and pathlib.Path(spec.origin).name == "__init__.py"
)
if ok:
    print("STREAMLIT_PKG=" + str(pathlib.Path(spec.origin).resolve().parent))
"""
```

**Store-alias skip**

```python
def _is_windows_store_alias(executable: Path) -> bool:
    if os.name != "nt":
        return False
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return False
    alias_dir = (Path(local) / "Microsoft" / "WindowsApps").resolve()
    try:
        executable.resolve().relative_to(alias_dir)
    except ValueError:
        return False
    return True
```

Do **not** skip paths that merely contain the substring `WindowsApps` (real Store Python lives elsewhere).

**Argparse**

```python
class _DiscoverArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        print(f"ERROR[INVALID_ARGS]: {message}", file=sys.stderr)
        raise SystemExit(int(Outcome.INVALID_ARGS))
```

**Search loop (shape)**

```python
def _discover(project_dir: Path, python_flag: Path | None, verbose: bool) -> int:
    candidates = _iter_candidates(project_dir, python_flag)
    if not candidates:
        return _fail(Outcome.NO_PROJECT_PYTHON, attempts=[], project_dir=project_dir)
    budget = ProbeBudget()
    attempts: list[Attempt] = []
    first_inspected: Attempt | None = None
    for cand in candidates:
        if budget.exhausted():
            attempts.append(Attempt(cand.tag, " ".join(cand.argv), "not_tried"))
            continue
        result = _evaluate_candidate(cand, project_dir, budget)  # fs then probe
        attempts.append(result)
        if result.status == "usable":
            # print path; verbose stderr; return 0
            ...
        if result.status in {"no_streamlit", "no_usable_skill", "layout_changed"}:
            if first_inspected is None:
                first_inspected = result
        # probe_failed / skipped_stub: not inspected
    if first_inspected is None:
        any_started = any(a.status != "not_tried" for a in attempts)
        code = Outcome.PROBE_FAILED if any_started else Outcome.NO_PROJECT_PYTHON
        return _fail(code, attempts, project_dir)
    return _fail(_outcome_from_status(first_inspected.status), attempts, project_dir)
```

Highest-priority inspected = **first in probe order** that was inspected, not the worst severity.

---

## 7. Test strategy (every spec §6 case)

New file: `lib/tests/streamlit/web/meta_skill_discover_test.py`.

Split **helper unit tests** (importlib, no child Python unless needed) from **subprocess smokes** (real `sys.executable` / `python -m venv`).

`lib/tests/conftest.py` imports Streamlit and stubs `HOME`. For `~` / env-var tests, monkeypatch `HOME` and `USERPROFILE` to a directory under `tmp_path`.

### 7.1 Ubuntu (and any OS) — helpers via importlib

Use `tmp_path` trees. Monkeypatch `os.environ`, `shutil.which`, and `discover_mod.os.name` / `discover_mod.sys.executable` as needed.

| Spec case | How |
|---|---|
| Per-candidate order | `_iter_candidates` tags in a planted tree (project `.venv`, parent `venv`+`pyvenv.cfg`, git root `.venv`, `VIRTUAL_ENV`, `CONDA_PREFIX`, `sys.executable`, lockfile+which, system). Assert tag sequence and that `--python` returns **only** that candidate. |
| Project `.venv` beats `$VIRTUAL_ENV` | Plant usable skill under project `.venv` site-packages **and** a different skill (or none) under a fake `VIRTUAL_ENV`. Full `_discover` or subprocess CLI: stdout is the **project** skill. |
| Non-terminal unusable skill | Project `.venv` has a `streamlit` package **without** `.agents/skills/`; a later candidate (e.g. `sys.executable` or planted `VIRTUAL_ENV`) has a usable skill → exit 0 from the later one. Inverse: later candidate is `LAYOUT_CHANGED`, project venv is `NO_STREAMLIT` and was inspected → final error is `NO_STREAMLIT` (not 4). |
| Lone `streamlit.py` rejected | Plant `project/streamlit.py` (and cwd=project). Probe must not treat it as a package. |
| In-tree `lib/streamlit` accepted | Structural check: origin `__init__.py` + `submodule_search_locations`. Covered by the vendored smoke against this repo’s editable install; add a helper unit test with a fake package tree (`streamlit/__init__.py`) if the probe parser is tested in-process. |
| Success stdout is one line | Subprocess: `stdout.splitlines()` length 1; path `is_file()`. `--verbose` puts `discovered via:` on **stderr** only. |
| Sentinel last-wins | Feed the parse helper a blob with a banner, a fake `STREAMLIT_PKG=/wrong`, then a real last line. Assert the last wins. |
| Store-alias skip | `os.name=nt`, `LOCALAPPDATA=tmp/la`, executable `tmp/la/Microsoft/WindowsApps/python.exe` → skipped. Control: `tmp/la/Programs/Python/Python312/python.exe` (contains `WindowsApps`? use a path **without** the alias dir, e.g. `…/Local/Programs/Python/python.exe`) is **not** skipped. A path like `…/WindowsAppsStore/python.exe` must **not** match. |
| Conda `python.exe` | `os.name=nt`, prefix with `python.exe` (file) and no `Scripts/python.exe` → `_find_venv_python` returns the prefix exe. Also `Scripts\python.exe` still works. |
| Unexpanded `--project-dir` → cwd + warning | `--project-dir '${CLAUDE_PROJECT_DIR}'` (literal) → stderr contains `WARNING`, discovery uses cwd (monkeypatch cwd to a planted project). Same for a missing path. Must **not** exit 5. |
| `--python` exclusive | With a project `.venv` that has a skill **and** `--python` pointing at a different interpreter without Streamlit → do not use the venv; exclusive candidate’s outcome. Missing `--python` path → exit 5 `ERROR[INVALID_ARGS]`. Unknown flag → stderr starts with `ERROR[INVALID_ARGS]`, exit 5. |
| Wall-clock `not tried` | Inject a `ProbeBudget(remaining=0)` after the first probe (or monkeypatch `_evaluate_candidate` to charge 60s). Attempt log marks the rest `not tried`. |
| Overall `PROBE_FAILED` | Every candidate times out / Store-stub / garbage stdout; none successfully inspected → exit 7; message must not claim Streamlit is missing. |
| Fake `.venv` e2e | `python -m venv` under `tmp_path / "proj" / ".venv"`, plant `…/site-packages/streamlit/.agents/skills/developing-with-streamlit/SKILL.md` (and `__init__.py`). Subprocess `sys.executable discover.py --project-dir proj`. Exit 0, stdout is that skill. Also a project path **with a space**. |
| Skip `py -3` if missing | Monkeypatch `shutil.which` so `py` is None; `_iter_candidates` on `os.name=nt` must not include a py-launcher candidate. |
| POSIX vs Windows system order | Parametrize `os.name`: `nt` → `python` then `python3`; posix → `python3` then `python`. |
| Manager `--no-sync` | uv candidate argv contains `--no-sync` and `--quiet`. |
| Git walk cap | Deep fake tree (or a patched `Path.parents`) asserts the walk stops at 20. |
| `venv/` without `pyvenv.cfg` | Ignored; with cfg, included. |
| Duplicate skip | Parent == git root: one `.venv` candidate, not two. |
| Install advice | Failure stderr has no `source ` / `activate`; if `uv.lock` planted, advice mentions `uv add` or `uv pip`; always ends with the docs URL. Errors use `ERROR[CODE]` not bare `ERROR:`. |

Planting a POSIX site-packages tree on Ubuntu:

```text
<prefix>/bin/python          (empty file is enough for find_venv_python unit tests)
<prefix>/lib/python3.12/site-packages/streamlit/__init__.py
<prefix>/lib/python3.12/site-packages/streamlit/.agents/skills/developing-with-streamlit/SKILL.md
```

Planting a Windows layout **on Ubuntu** (no real exe needed for filesystem tests):

```text
<prefix>/python.exe
<prefix>/Lib/site-packages/streamlit/...
```

with `monkeypatch.setattr(discover_mod.os, "name", "nt")`.

### 7.2 Real Windows CI smokes (`skipif os.name != "nt"`)

These are why the job exists. They use a **real** `python -m venv` on `windows-latest` (layout: `Scripts\python.exe`, `Lib\site-packages`).

1. **Filesystem:** plant `Lib\site-packages\streamlit\.agents\skills\developing-with-streamlit\SKILL.md`. Run discover with `--project-dir` that venv’s project. Stage 1 must hit; no need to assert a subprocess probe. Prefer `--verbose` and check the tag is the project venv.
2. **Subprocess / `.pth`:** do **not** plant under `Lib\site-packages`. Create a sibling directory containing only that interpreter’s Streamlit tree; add a `.pth` in the venv `Lib\site-packages` pointing at it. Filesystem lookup must miss; stage 2 must hit via `.venv\Scripts\python.exe`.
3. Space in the project path (directory name with a space).
4. If `py` is on PATH, optional smoke that `py -3` is enumerated; if missing, the skip test from 7.1 is enough.

Mark these with `pytest.mark.skipif(os.name != "nt", …)` so Ubuntu still runs the rest of the file.

### 7.3 Vendored happy path (`skills_test.py`)

In `test_discover_py_resolves_bundled_content_skill`:

- Stop setting `VIRTUAL_ENV`.
- Pass an env copy that **pops** `VIRTUAL_ENV` and `CONDA_PREFIX` so discovery cannot win via those tags. `tmp_path` as `--project-dir` has no `.venv`, so the next unique interpreter is `sys.executable` (the pytest interpreter, which has Streamlit).
- Keep asserting exit 0 and stdout realpath equals the bundled content `SKILL.md`.
- Optionally assert `--verbose` stderr mentions `sys-executable` (if you run with `--verbose`); not required by spec.

### 7.4 What not to test

- Playwright / `e2e_playwright/` — this is not an `st.*` surface. QA is pytest + script smokes.
- `streamlit skills` copy/symlink behavior, Windows Developer Mode fallback — unchanged.
- Content-skill POSIX scripts (PR2).
- Full Windows Python version matrix.
- Nightly Windows (omit unless a later PR wants the minutes).

### 7.5 Local commands

```text
uv run pytest lib/tests/streamlit/web/meta_skill_discover_test.py
uv run pytest lib/tests/streamlit/web/skills_test.py::TestVendoredMetaSkillDiscovery
```

Windows job command (CI only):

```text
python -m pytest lib/tests/streamlit/web/meta_skill_discover_test.py -o addopts=
```

---

## 8. Windows-specific paths: Ubuntu vs real Windows

| Concern | Ubuntu | `windows-latest` |
|---|---|---|
| `find_venv_python` conda layout | Plant `prefix/python.exe`; `os.name="nt"` | Real conda not required; venv `python.exe` at `Scripts\` is the common case; add a planted `prefix\python.exe` file if we want conda-shape on the runner too |
| `Lib\site-packages` filesystem | Plant that layout + `os.name="nt"`; do **not** run a POSIX Python against it as a subprocess | Real venv + plant files; subprocess uses `Scripts\python.exe` |
| `.pth` editable-style hit | Can simulate parse/lookup; a POSIX venv `.pth` smoke is extra coverage for stage-2, optional | **Required** spec smoke |
| Store alias | Unit test with fake `LOCALAPPDATA` | Optional extra if the runner’s `python` is not an alias (setup-python’s is not) |
| `py -3` | `which` monkeypatch | `skipif shutil.which("py") is None` for a live launcher smoke |
| Path with spaces | `tmp_path / "my project"` | Same, real subprocess |
| MSYS `/c/...` | Call the converter with `os.name="nt"` | Nice-to-have live case; unit test is enough |
| `HOME` from conftest | `/mock/home/folder` | Same stub; do not use `Path.home()` without monkeypatch |

Rule of thumb: **parametrize / monkeypatch for logic**; **real venv subprocess for the two Windows smokes and the fake `.venv` e2e**.

---

## 9. QA note

This is a CLI script bundled in the wheel, not a user-facing `st.*` API. **No Playwright.** QA = `meta_skill_discover_test.py` + the vendored smoke + `make check` on the touched Python files. The Windows job is the platform QA for `Lib\` / `.pth` / `Scripts\python.exe`.

---

## 10. Out of scope (PR2 and other)

- Content-skill POSIX `grep`/`lsof` cleanup.
- `skills.py` installer, telemetry, global vs project copy.
- Renaming skills, Cursor/Codex/Gemini-only frontmatter.
- `python -P`, dist-info TOO_OLD vs INCOMPLETE, Hatch/pixi/direnv/`UV_PROJECT_ENVIRONMENT`.
