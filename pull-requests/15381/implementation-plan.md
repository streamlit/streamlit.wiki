# FIPS Compliance CI Implementation Plan

## Summary

Issue <https://github.com/streamlit/streamlit/issues/15371> asks Streamlit to catch
FIPS friendliness regressions before release. The concrete regression class is
non-security internal hashing that accidentally uses algorithms such as MD5,
SHA-1, or BLAKE2 without passing `usedforsecurity=False`.

## Relevant Patterns

- Streamlit centralizes fast internal hashing in `streamlit.util.create_fast_hasher`,
  which currently uses `hashlib.blake2b(..., usedforsecurity=False)`.
- Cache keys, media-file IDs, page hashes, watcher hashes, component identities,
  and forward-message hashes generally call `calc_hash` or `create_fast_hasher`.
- Existing Python CI runs `make python-tests`; focused tests can be run through
  `uv run pytest`.
- Workflow documentation in `.github/workflows/AGENTS.md` must be updated when
  adding workflows.

## Files To Modify

- `lib/tests/streamlit/fips_test.py`: add static and runtime regression tests.
- `.github/workflows/fips-compatibility.yml`: add a visible focused CI workflow.
- `.github/workflows/AGENTS.md`: document the new workflow.
- `~/.claude/CLAUDE.md`: record shell glob and FIPS CI learnings.

## Implementation Steps

1. Add an AST-based test over `lib/streamlit` that fails on FIPS-blocked
   `hashlib` algorithms unless `usedforsecurity=False` is present.
2. Add a runtime test that monkeypatches `hashlib.blake2b` to behave like a FIPS
   provider rejecting security-use BLAKE2 calls, then exercise Streamlit's core
   internal hashing helpers.
3. Add a dedicated `FIPS Compatibility` workflow running the focused test.
4. Update workflow documentation and global learnings.
5. Run the focused pytest command and relevant checks.

## Key Decisions

- Avoid depending on Chainguard `python-fips` images in public CI because the
  `python-fips` registry path requires organization-specific access.
- Use simulated provider behavior plus static analysis to catch the same local
  Streamlit regression class without making CI depend on a private image.
- Keep this as "compatibility" / "friendliness" language rather than claiming
  full FIPS certification.

## Test Strategy

- Run `uv run pytest lib/tests/streamlit/fips_test.py`.
- Run `make python-lint` after edits.
- Run `make check` if time permits; otherwise report focused validation.
