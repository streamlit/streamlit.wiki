# Bug #18408: `streamlit_read` opens a CWD-relative path

Issue: https://github.com/streamlit/streamlit/issues/18408
Labels: `type:bug`, `status:confirmed`, `priority:P3`, `area:backend`. No linked PR.
The reporter (amazon-yu) asked to be assigned so they could fix it themselves.

## Summary

`file_util.streamlit_read(path)` uses two different paths:

- The zero-byte check stats `get_streamlit_file_path(path)`, which is `~/.streamlit/<path>`.
- The file it opens is `os.path.join(CONFIG_FOLDER_NAME, path)`, which is `./.streamlit/<path>`,
  relative to the CWD.

`streamlit_write(path)` writes to `~/.streamlit/<path>`. So for a relative `path`, a
write followed by a read of the same path never round-trips.

## Callers (no user-visible impact today)

Only two callers exist, and both pass absolute paths built with `get_streamlit_file_path`:

| Caller | Path passed |
| --- | --- |
| `lib/streamlit/runtime/metrics_util.py:379/384` (`_get_machine_id_v4`) | `get_streamlit_file_path("machine_id_v4")` |
| `lib/streamlit/runtime/caching/storage/local_disk_cache_storage.py:148/167` (`get`/`set`) | `_get_cache_file_path()` → `get_streamlit_file_path("cache")/<key>.memo` |

With an absolute second argument, `os.path.join(".streamlit", abs)` returns `abs`, and
`Path.home() / ".streamlit" / Path(abs)` also returns `abs`. Both paths therefore agree,
which hides the bug. `streamlit_read` is an internal helper and not part of the public
API, so no app or UI can reach the broken branch today.

## Reproduction

Script: `work-tmp/bug-18408-repro.py`, output in `work-tmp/bug-18408-repro-output.txt`.
It sets `HOME`/`USERPROFILE` to a temp dir before importing streamlit and changes into
a separate temp CWD, so the real `~/.streamlit` stays untouched (verified).

| Case | Result on `develop` (e2e2bb2513) |
| --- | --- |
| (a) `streamlit_write("bar.txt")` then `streamlit_read("bar.txt")` | `FileNotFoundError: '.streamlit/bar.txt'` even though `HOME/.streamlit/bar.txt` exists |
| (b) `bar.txt` in both `HOME/.streamlit` and `CWD/.streamlit` | Returns the CWD contents (`'from-cwd'`) |
| (c) HOME file empty, CWD file non-empty | `Error: Read zero byte file` from checking a file other than the one it would open |
| Control: absolute path | Works (`'from-home'`), which is why existing callers never hit the bug |

## Root cause

This is a latent bug from 2019, not a recent regression.

- `80e390d844` (2019-05-30, Thiago Teixeira, "Fix bug where ~/.streamlit had to exist for
  credentials to work.") moved `streamlit_read`'s stat path and `streamlit_write`'s open
  path from `.streamlit/<path>` under the CWD to `get_streamlit_file_path(path)` under HOME.
  It missed the `open(os.path.join(STREAMLIT_ROOT_DIRECTORY, path), mode)` line in
  `streamlit_read`. **This is the introducing commit.**
- `d32ecf41fb` (2019-10-08, #227) only renamed `STREAMLIT_ROOT_DIRECTORY` to
  `CONFIG_FOLDER_NAME`.
- `c378b33b51` (2019-11-18, #703) moved the function from `util.py` to `file_util.py`.
- Later commits (`909d9b848a`, `d07ba7a222`, `a2d93ce8f7`) only touched the docstring,
  the error message and the type annotations.

The existing unit tests mock `open` and `get_streamlit_file_path` with an absolute path
(`/some/cache/file`) and never assert which file was opened, so they could not catch it.

## Fixability

Fixable in-repo with a one-line change. Behavior for existing callers is unchanged
because both resolve absolute paths to themselves.

## Minimal fix

`lib/streamlit/file_util.py`, `streamlit_read`: open the file that was stat-checked.

```diff
-    with open(os.path.join(CONFIG_FOLDER_NAME, path), mode) as handle:
+    with open(filename, mode) as handle:
         yield handle
```

Optional docstring cleanup in the same function. Keep it proportionate and leave other
docstrings alone:

- `opens the file \`.streamlit/foo.txt\`` → `opens the file \`~/.streamlit/foo.txt\``
- `path   - the path to write to` → `path   - the path to read from`

The `streamlit_write` docstring ("opens the file .streamlit/foo/bar.txt") can get the same
`~/` tweak for consistency.

## Files to change

1. `lib/streamlit/file_util.py`: the one-line fix, plus the optional docstring tweak.
2. `lib/tests/streamlit/file_util_test.py`: a new regression test.

## Test strategy

Add a standalone pytest function at module level, not inside `FileUtilTest`. Two reasons:
`lib/tests/AGENTS.md` prefers standalone functions for new tests, and
`FileUtilTest.setUp` patches `os.stat`, which would break a real-filesystem test.

The test uses `tmp_path`, `monkeypatch.chdir`, and
`patch("streamlit.file_util.Path.home", ...)`. Patching `Path.home` matches the existing
`test_get_streamlit_file_path_raises_without_home`, and unlike setting `HOME` it also works
on Windows, where `USERPROFILE` is used. It puts a decoy `foo.txt` in `CWD/.streamlit`,
round-trips `streamlit_write` → `streamlit_read` for the relative path `"foo.txt"`, and
asserts that the read returns the HOME contents. It is parametrized over `binary`, because
the disk cache uses `binary=True`.

A draft is in `work-tmp/bug_18408_draft_test.py`:

```python
@pytest.mark.parametrize(
    ("binary", "home_data", "cwd_data"),
    [
        (False, "from home", "from cwd"),
        (True, b"from home", b"from cwd"),
    ],
)
def test_streamlit_read_reads_relative_path_from_home_folder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    binary: bool,
    home_data: str | bytes,
    cwd_data: str | bytes,
) -> None:
    """Test that streamlit_read opens the ~/.streamlit file streamlit_write wrote.

    A same-named file in ./.streamlit must not be read instead.
    """
    cwd_file = tmp_path / "cwd" / file_util.CONFIG_FOLDER_NAME / "foo.txt"
    cwd_file.parent.mkdir(parents=True)
    if binary:
        cwd_file.write_bytes(cwd_data)
    else:
        cwd_file.write_text(cwd_data)
    monkeypatch.chdir(tmp_path / "cwd")

    with patch("streamlit.file_util.Path.home", return_value=tmp_path / "home"):
        with file_util.streamlit_write("foo.txt", binary=binary) as output:
            output.write(home_data)
        with file_util.streamlit_read("foo.txt", binary=binary) as file_input:
            assert file_input.read() == home_data
```

Verified:

- On current code, both cases fail (`AssertionError: b'from cwd' == b'from home'`).
- With the fix applied in memory (`work-tmp/bug-18408-verify-fix.py`), both pass.
- The existing related suites pass on current code (272 passed):
  `file_util_test.py`, `local_disk_cache_storage_test.py`, `metrics_util_test.py`.
  The existing mock-based `streamlit_read` tests still pass after the fix, because the
  mocked `open` receives `"/some/cache/file"` either way.

Notes for the move into `file_util_test.py`:

- Add the `Path` import under `TYPE_CHECKING`, or a plain `from pathlib import Path`.
  Ruff's TC rules may want it under `TYPE_CHECKING`; follow whatever the formatter or
  linter settles on.
- If mypy complains about `write_text`/`write_bytes` with `str | bytes`, split the
  parametrization or use `typing.cast`. You could also drop `binary` and keep only the
  text case.
- Don't add an `open`-filename assertion to the mock-based tests. Their mocked path is
  absolute, so it would pass on the buggy code too.

Commands:

```bash
uv run pytest lib/tests/streamlit/file_util_test.py -q
uv run pytest lib/tests/streamlit/runtime/caching/storage/local_disk_cache_storage_test.py lib/tests/streamlit/runtime/caching/cache_data_api_test.py lib/tests/streamlit/runtime/metrics_util_test.py -q
make check
```

## E2E / QA

Not warranted. `streamlit_read` is an internal backend helper. Its only callers pass
absolute paths, so the fix changes no observable behavior in apps or the UI. No proto,
frontend, typing-test, or AppTest changes are needed.

## PR notes

- Title, for example: `[fix] Read relative paths from ~/.streamlit in streamlit_read`.
- Labels: `change:bugfix`, `impact:internal`. This change has no user-facing effect.
- Description: `Closes #18408`. Say that existing callers pass absolute paths, so runtime
  behavior is unchanged.

## Environment notes

This fresh worktree needed Python protobufs before `import streamlit` worked. They were
generated with grpcio-tools 1.78.0, with mypy stubs; the files are gitignored:

```bash
uv run --no-project --with grpcio-tools==1.78.0 python -m grpc_tools.protoc --proto_path=proto --python_out=lib --plugin=protoc-gen-mypy=<worktree>/.venv/bin/protoc-gen-mypy --mypy_out=lib proto/streamlit/proto/*.proto
```
