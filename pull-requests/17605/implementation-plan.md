# AppTest queue P4.2 — Close or document #9242 / #9204

- **Queue ID:** P4.2 (Wave 4: docs, skill, and explicit testability seams)
- **Wiki:** https://github.com/streamlit/streamlit/wiki/2026-07-22-app-testing-fixes
- **Issues:** [#9242](https://github.com/streamlit/streamlit/issues/9242) (`st.fragment` "incompatible" with AppTest), [#9204](https://github.com/streamlit/streamlit/issues/9204) (`unittest.mock.patch` + `st.dialog`)
- **Outcome:** docs PR [#17605](https://github.com/streamlit/streamlit/pull/17605); #9242 commented and closed as not planned; #9204 commented and left open

## Verified on `develop` (671638a85b)

### #9242 — invalid as filed

The reporter imports a `@st.fragment` function into the test module and calls it
directly. `fragment.py` `wrap()` returns `None` when `get_script_run_ctx()` is
`None`, so the body never runs outside a script run. Inside AppTest:

- the fragment body runs and its return value reaches the script (`result=testing`);
- an inner `st.button` `.click().run()` increments state (`n=1`) through a full
  script rerun.

What AppTest still lacks is a fragment-scoped rerun (only the fragment reruns).
That is the same capability gap as #9786 (dialog inner widgets), queue P5.7.

### #9204 — valid symptom, not an AppTest tree bug

`patch("foo.dummy_func")` imports `foo.py` as a regular module. Its top-level
`dialog_func()` call runs with no script-run context, `_dialog` returns a plain
`DeltaGenerator`, and `.open()` raises
`StreamlitAPIException: open() is not a valid Streamlit command`.

Even without that crash, the patch would not affect the test: AppTest compiles
the script source into a fresh module on each run, so `patch("app.func")` never
reaches `.run()` (probe: `plain.py` still printed `dummy=real` under the patch).
Moving the function into a helper module that the script imports and patching
`helpers.func` works (probe: `dummy=mocked`, dialog rendered, no exception).

## Smallest change

1. **Docs PR** (row: "helper-module workaround in testing.md"):
   `lib/streamlit/.agents/skills/developing-with-streamlit/references/testing.md`
   gets a short `### Mocking app code` subsection under *Using pytest*:
   - AppTest compiles the script; `patch("app.x")` imports `app.py` outside
     AppTest and does not reach `.run()` (a top-level dialog call also raises).
   - Patch a helper module the script imports; keep `.run()` inside the `with`.
   - `@st.fragment` / `@st.dialog` functions need a running script; called
     directly from a test, the body does not run (a fragment returns `None`).
2. **Issue comments:**
   - #9242: explain the direct-call vs AppTest behavior, link the docs PR and
     #9786, close as not planned.
   - #9204: explain import-time execution and that patching the entrypoint never
     reaches AppTest; give the helper-module workaround; link the docs PR. Leave
     it open: the import-time `st.dialog` crash outside a script run is a real
     (separate, unqueued) bare-mode bug.

## Not in this PR

- No change to `fragment.py`, `dialog_decorator.py`, `dialog.py`, or AppTest
  (`do not "fix" fragments or unittest.mock.patch in the tree`).
- No fragment- or dialog-scoped reruns (P5.7 / #9786).
- Open external draft #13950 (code fix for #9204, `do-not-merge`) is left alone.

## Size and verification

- Est. LOC: ~35 lines of Markdown. File stays well under the 500-line skill cap.
- Verify the documented example verbatim with AppTest in `work-tmp/`.
- `make check`.
