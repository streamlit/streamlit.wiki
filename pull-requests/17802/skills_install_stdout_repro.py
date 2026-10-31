"""Reproduce one-click skills-install failures caused by the server's stdout.

Runs ``install_skills`` the way the in-app nudge's handler does, in throwaway
HOME and project dirs, and prints the telemetry reason the handler would emit.
Results go to stderr, so they survive whatever happens to stdout.

Cases:
  project   symlinks work, so the project install runs
  fallback  the symlink probe fails (Windows without Developer Mode), so the
            install falls back to a global copy

Run from the streamlit repo root:

  # Windows pipe in the ANSI code page: UnicodeEncodeError labels
  PYTHONIOENCODING=cp1252 uv run python skills_install_stdout_repro.py project 2>&1 >/dev/null | cat
  PYTHONIOENCODING=cp1252 uv run python skills_install_stdout_repro.py fallback 2>&1 >/dev/null | cat

  # Launcher exited, stdout pipe broken: write_failed label
  uv run python skills_install_stdout_repro.py project 2>err.txt | true; cat err.txt

Before PR #17802 these report ``unexpected_UnicodeEncodeError_in__print_result``
(skills already on disk), ``unexpected_UnicodeEncodeError_in__install_project_skills``
(nothing on disk), and ``write_failed`` (skills on disk). After it, all three
report OK.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

case = sys.argv[1]
root = Path(tempfile.mkdtemp(prefix="skills-repro-"))
home = root / "home"
project = root / "project"
(home / ".claude").mkdir(parents=True)
(project / ".git").mkdir(parents=True)
os.environ["HOME"] = str(home)

from streamlit.runtime import backend_operation_handler as boh  # noqa: E402
from streamlit.web import skills  # noqa: E402

patches = []
if case == "fallback":
    patches.append(
        mock.patch.object(
            skills, "_symlink_blocker", return_value="symlinks_no_privilege"
        )
    )

for p in patches:
    p.start()
try:
    result = skills.install_skills(global_mode=False, yes=True, app_dir=str(project))
    print(f"[{case}] OK: {skills.summarize_install(result)}", file=sys.stderr)
except Exception as ex:
    # Mirrors InstallSkillsHandler's reason classification.
    if isinstance(ex, skills.InstallError):
        reason = ex.reason
    elif isinstance(ex, OSError):
        reason = skills.classify_write_error(ex)
    else:
        reason = boh._exception_reason("unexpected_", ex)
    print(f"[{case}] FAILED reason={reason} ({ex!r})", file=sys.stderr)
finally:
    on_disk = sorted(
        str(p.relative_to(root))
        for p in [*project.glob(".*/skills/*"), *home.glob(".*/skills/*")]
    )
    print(f"[{case}] on disk: {on_disk}", file=sys.stderr)
