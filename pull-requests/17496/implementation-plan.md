# P4.1 — App-author testing skill

- Queue ID: **P4.1**
- Wave: 4 (docs). Finding: **C10** (`from_function` closures), plus landed behavior from **F4** (`session_state.get`), **F5** (form batching, already documented), **F6** (`get()` public names), and dialog inner widgets (GitHub #9786, still browser-only).
- Branch: `docs/apptest-p4-1-testing-skill`

## Root cause

`lib/streamlit/.agents/skills/developing-with-streamlit/references/testing.md` already covers form submit batching, read-only `progress` / `html` / `help` / `space` / `link_button` / `page_link`, `data_editor` inspection, and `get()` for unmodeled elements such as `st.balloons`. Agents still miss four behaviors that are easy to get wrong and are not spelled out:

1. `from_function` copies the function source into a new module. A closure or test-module global (`flag = {"v": 7}`) becomes `NameError` on `at.exception`. `args=` / `kwargs=` work.
2. `at.session_state.get` is the dict API testers expect. The page says session state "behaves like" `st.session_state` but never shows `.get`.
3. `at.get("datetime_input")` (and `pills`, `segmented_control`, `columns`, `help`) accepts the public command name even when `Node.type` differs (`date_time_input`, `help_info`). Proto names still work.
4. A button inside `st.dialog` appears in the tree after the opener is clicked, but `.click().run()` reruns the whole script. The opener is not clicked on that run, so the dialog does not reopen and the inner action does not stick. `st.popover` contents are on the tree without an open click, and an inner button click does stick. Playwright is for dialog inner widgets, not popover logic.

Verified on this checkout with `work-tmp/probe_apptest_p41.py` and `work-tmp/probe_popover.py`.

## Smallest change

Edit only `testing.md`. No production code, no new reference page, no `SKILL.md` routing change (the testing route already exists).

Form submit batching (P1.1) is already in the Forms section. Leave that section as it is.

## Neighbor

Existing sections in `testing.md`: constructors, "Simulating interaction", "Reading and seeding session state", "What AppTest can't simulate".

## Files

- `lib/streamlit/.agents/skills/developing-with-streamlit/references/testing.md`

## Test strategy

Docs only. No regression test. Do not add Playwright e2e.

## Out of scope

- P3.6 typed `at.balloons` / `at.audio` / … collections (`get()` is enough; wiki row is Won't do).
- P4.2 comments on #9242 / #9204, fragments, and `unittest.mock.patch`.
- P4.3 seedable `st.user` / `st.context`.
- Wave 5: `get_by_label`, `snapshot()`, capability registry, cache isolation, scoped dialog reruns.
- Click / select / playback APIs on charts, media, or dialog inner widgets.

## Est. LOC

About 50–70 lines of markdown. No split.

## Verification

```bash
make check
```

Re-read `testing.md` against the probed behaviors. No `E2E_CHECK`.
