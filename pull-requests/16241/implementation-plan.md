# Replace GitPython safely: implementation plan

## Requirements

- Remove `gitpython` as a required Streamlit runtime dependency, including its
  now-unused transitive lockfile entries.
- Replace the small GitPython surface used by `GitRepo` with read-only `git`
  subprocess calls.
- Preserve the existing deploy-dialog behavior:
  - find the repository containing the app script;
  - require Git 2.7 or newer;
  - resolve the current branch's upstream remote and GitHub repository;
  - report the app module path, untracked files, unstaged files, detached-HEAD
    state, and commits ahead of the upstream;
  - continue excluding staged-only changes, matching `index.diff(None)`.
- Never let unavailable, old, slow, misconfigured, or malformed Git state
  prevent Streamlit from starting or running.
- Work consistently on Linux, macOS, and Windows, including worktrees and
  paths containing spaces, Unicode, tabs, or newlines.

## Existing patterns and prior-art findings

- `AppSession._handle_git_information_request` already wraps the entire
  metadata flow defensively and only requests Git data for the deploy dialog.
  `GitRepo` should independently preserve the same no-raise contract.
- PR #15839 replaced GitPython with `subprocess.run`, list-form arguments,
  `GIT_TERMINAL_PROMPT=0`, and a five-second timeout.
- Review feedback on that PR identified two important follow-ups:
  line-oriented filename output changes GitPython behavior for special paths,
  and decoding must never raise for non-UTF-8 bytes.
- GitPython's relevant implementations use:
  - `git remote get-url --all` for remote URLs;
  - porcelain status for all untracked files;
  - NUL-delimited raw diff output for working-tree-vs-index changes;
  - only local/read-only operations for the supported Git >= 2.7 path.
- The existing `streamlit.web.skills` startup path already avoids importing
  GitPython; no production call site depends on GitPython object types.

## Files to modify

- `lib/streamlit/git_util.py`
  - replace GitPython types and calls with a small subprocess adapter;
  - use NUL-delimited path output and defensive UTF-8 decoding;
  - keep every public property/method failure-safe.
- `lib/tests/streamlit/git_util_test.py`
  - replace GitPython mocks with subprocess-boundary and command-response tests;
  - add failure, version, special-filename, detached/unborn HEAD, and real
    temporary-repository parity coverage.
- `lib/pyproject.toml`
  - remove the required `gitpython` dependency.
- `uv.lock`
  - regenerate with `uv lock`; verify `gitpython`, `gitdb`, and `smmap` leave
    the resolved environment if unused.

No frontend, protobuf, or E2E files should change.

## Implementation steps

1. Add a module-level subprocess boundary with argv-form execution, no shell,
   stdin disabled, credential prompts and pagers disabled, optional locks
   disabled, and a bounded timeout.
2. Return bytes from the boundary so NUL-delimited Git output can be parsed
   without newline or quoting ambiguity; decode individual fields as UTF-8
   with replacement so invalid bytes remain non-fatal and protobuf-safe.
3. Parse `git --version`, normalizing a missing patch number to zero.
4. Initialize repository state with `rev-parse --show-toplevel`; handle file
   and directory input paths without changing module-path semantics.
5. Implement branch/upstream/remote URL queries with local Git commands.
   Distinguish detached HEAD from command failure by recognizing a successful
   `rev-parse --abbrev-ref HEAD` result of `HEAD`, rather than treating every
   nonzero exit as detached.
6. Use `ls-files -z --others --exclude-standard` for untracked files and
   `diff --name-only -z` for unstaged files. Preserve staged-only exclusion.
7. Use `rev-list @{upstream}..HEAD --` for ahead commits, avoiding unsafe or
   ambiguous interpolation of branch and remote names.
8. Catch all ordinary exceptions at the subprocess boundary and at public
   aggregation boundaries, returning `None`, `[]`, or `False` as before.
9. Remove the dependency and regenerate the lockfile.

## Key decisions and trade-offs

- Keep the Git >= 2.7 guard for behavior compatibility even though all new
  commands are local and non-interactive.
- Use a five-second per-command timeout, matching PR #15839: finite enough to
  prevent hangs while allowing large local repositories to respond.
- Decode with UTF-8 `errors="replace"` rather than filesystem surrogate
  escapes. Normal Unicode paths round-trip, invalid bytes cannot raise, and
  returned strings remain safe to assign to protobuf fields.
- Return commit hashes instead of GitPython `Commit` objects. The only caller
  checks truthiness/length, and no GitPython types are part of the public API.
- Do not add staged files to `uncommitted_files`; that would be a behavior
  change despite the property name.

## Test strategy

- Unit-test Git version variants, including Apple/Windows suffixes, two-part
  versions, malformed output, and the minimum-version boundary.
- Mock the subprocess boundary for all GitRepo state combinations and assert
  no exceptions escape when commands fail.
- Assert argv is list-form, no shell is used, timeout is bounded, stdin is
  disabled, and prompt/pager/optional-lock environment hardening is present.
- Test NUL parsing for spaces, Unicode, tabs, newlines, and invalid UTF-8.
- Use real temporary Git repositories for:
  - normal upstream/repo/module discovery;
  - untracked and unstaged file parity;
  - staged-only exclusion;
  - detached and unborn HEAD;
  - paths with special characters.
- Run the focused Git utility suite, affected AppSession tests, Python lint,
  types/checks as appropriate, `uv lock --check`, and `make check`.
