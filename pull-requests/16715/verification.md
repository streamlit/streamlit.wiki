# Spec verification — defensive meta-skill discovery (PR1)

Spec: `specs/2026-08-29-defensive-meta-skill-discovery/tech-spec.md`

## Met

- Per-candidate filesystem then subprocess; only a usable SKILL.md short-circuits
- Project `.venv`/`venv` before `$VIRTUAL_ENV`; `--python` exclusive; `--verbose` winner on stderr
- No `import streamlit`; find_spec package checks; last `STREAMLIT_PKG=` wins
- No install/sync (`uv run --no-sync`); no `python -P`/`-I`; drop PYTHONPATH/PYTHONHOME
- `--project-dir` warn+cwd for unexpanded `${...}` or missing path; hard-fail only `--python`/unknown flags
- Exit codes 0–7 with `ERROR[CODE]`; final error = highest-priority inspected candidate
- Docs URL on every non-zero; install advice quoted, no `source activate`, uv.lock prefers `uv add`
- Meta SKILL.md: Read/Glob + launcher-anchored Bash grants; Windows-first body; §5.1 one-liners
- Windows CI job in this change; Ubuntu helper tests + real venv e2e + `.pth` smoke
- Vendored happy path uses `sys.executable` (no forced `VIRTUAL_ENV`)

## Intentional implementation details (not spec divergences)

- `_IS_WINDOWS` flag instead of patching `os.name` so pathlib keeps the host flavor in tests
- `--python` also accepts a `PATH` name via `shutil.which` after the path-is-file check
- Filesystem lookup still runs when the subprocess budget is exhausted (filesystem is free)

## Out of scope (per spec)

- Content-skill POSIX cleanup (PR2)
- `skills.py` installer / Windows global fallback
- TOO_OLD vs INCOMPLETE via dist-info
