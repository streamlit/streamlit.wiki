# Security Findings Report

## Summary

| # | Finding | Severity | Status | Category |
|---|---------|----------|--------|----------|
| 1 | SNOW-3715977: `st.Page` accepts Windows UNC paths | High | fixed | Path injection / SSRF |

## Methodology

- **Static analysis**: Traced the reported path from `StreamlitPage.__init__`
  through page resolution, file probing, source loading, compilation, and execution.
- **Manual review**: Compared the proposed validation with the documented
  `st.Page` contract for absolute and relative local paths.
- **Baseline**: `origin/develop` at `067bfcdf74`.

---

## Finding 1: SNOW-3715977 — `st.Page` accepts Windows UNC paths

### Severity

High. On Windows, resolving or probing a UNC page path can initiate outbound
SMB authentication. If the remote share serves a Python file, Streamlit can
later compile and execute that file as a page. Exploitation requires an app to
pass viewer-controlled data to `st.Page`.

### Category

Path injection / SSRF / remote code execution.

### Description

`StreamlitPage.__init__` resolves every string or `Path` page before checking
whether it is a file. Windows treats `\\server\share\page.py` and
`//server/share/page.py` as UNC paths, so `Path.resolve()` or `Path.is_file()`
can contact the remote server. Existing URL validation does not catch these
paths because it intentionally recognizes only HTTP and HTTPS URLs.

Windows path resolution also normalizes forward slashes to backslashes before
splitting the root, so the mixed-separator spellings `/\server\share` and
`\/server\share` are UNC-anchored too. A lexical guard that only matches the
`\\` and `//` prefixes is therefore bypassable for string inputs; the detector
must normalize separators before checking for a two-separator prefix.

### Affected files

- `lib/streamlit/navigation/page.py`
- `lib/streamlit/path_security.py`

### Proof of concept

An app pattern such as `st.Page(st.query_params["page"])` allows a viewer to
supply a UNC path on Windows. The filesystem resolution and file check occur
before any path safety validation.

### Recommended fix

Reject UNC/device-namespace spellings and null bytes before any filesystem
operation on Windows. Continue to allow local absolute paths and parent-relative
paths because both are supported `st.Page` behavior.

### Implementation

- Added a shared, lexical UNC-path detector (`is_windows_unc_path`) that
  normalizes separators so mixed spellings (`/\`, `\/`) are also caught.
- Added pre-resolution validation to `StreamlitPage.__init__`.
- Added negative tests that assert `Path.resolve()` is never called, including
  the mixed-separator spellings.
- Added positive regression coverage for documented absolute local paths and
  for non-Windows network-style paths (only blocked on Windows).

### Verification

- [x] Focused unit tests pass (99 tests)
- [x] Python lint and formatting pass
- [x] Python type checks pass (ty and mypy)
- [x] Pre-commit hooks pass
- [x] `make check` passes

### Residual compatibility boundary

Windows drive-qualified paths remain supported because `st.Page` documents
absolute local paths as valid. A drive letter can refer to a mapped network
drive, but rejecting all drive-qualified paths would break the documented API.
The fix therefore blocks direct UNC and Windows device-namespace spellings,
which are the untrusted-input primitive described by SNOW-3715977.
