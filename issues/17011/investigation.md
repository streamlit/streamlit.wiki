# gh-17011: Conditional dialog becomes stale after parent fragment rerun

## Summary

A dialog opened conditionally from a periodic parent fragment remains visible
after the parent reruns, but its widgets stop responding. The regression starts
in Streamlit 1.58.0 and remains present on current `develop`.

## Finding

**Bug confirmed.** Automated Playwright verification passed on 1.57.0 and failed
on 1.58.0, 1.64.0, and `develop` at commit
`f4546fd5487e12cf5781e98cf1c5cc2bb9ee3b73`.

## Reproduction

The verification script opens the dialog, successfully increments its counter
once, records the current parent-fragment run count, waits for that count to
advance, and clicks the dialog button again.

| Version | Result after parent rerun |
| --- | --- |
| 1.57.0 | Pass: the dialog counter advances from 1 to 2. |
| 1.58.0 | Fail: the dialog remains visible at 1. |
| 1.64.0 | Fail: the dialog remains visible at 1. |
| `develop` (`f4546fd548`) | Fail: the dialog remains visible at 1. |

The failing runs also log:

```text
The fragment with id <id> does not exist anymore - it might have been removed during a preceding full-app rerun.
```

Tests used Python 3.13.13 and headless Chromium on macOS. This is a backend
fragment-lifecycle failure, consistent with the reporter's Firefox/Linux result.

## Root cause

`@st.dialog` implements the dialog body as a fragment and renders its UI through
the event delta generator (`lib/streamlit/elements/dialog_decorator.py:81-106`).
When the dialog is opened during a parent fragment run, the dialog fragment is
registered as a child of that parent
(`lib/streamlit/runtime/fragment.py:482-488`,
`lib/streamlit/runtime/fragment.py:585-589`).

On the parent's next periodic rerun, the conditional Open dialog button is
false, so the dialog function is not called and its child fragment is not
re-registered. Fragment-run cleanup consequently removes it as a stale
descendant (`lib/streamlit/runtime/scriptrunner/script_runner.py:771-798` and
`lib/streamlit/runtime/fragment.py:293-314`). The event-container dialog remains
visible in the frontend, but a later widget event targets the removed dialog
fragment ID. `AppSession.request_rerun` rejects that request because the ID is no
longer in fragment storage (`lib/streamlit/runtime/app_session.py:462-468`).

The behavior was introduced by commit
`8fd2e2a40f3f0b986edfdcdb9aa59a5318f23ed0` (PR #15130), which added nested
fragment ancestry tracking and stale-descendant cleanup. That commit is present
in 1.58.0 and absent from 1.57.0, matching the verified release boundary.

A fix must preserve PR #15130's cleanup of genuinely removed nested periodic
fragments while keeping the fragment backing a still-open event-container
dialog alive, or close the corresponding dialog UI when its fragment is
evicted.

## Classification

- **Type:** Bug, regression
- **Status:** Confirmed on 1.58.0, 1.64.0, and current `develop`
- **Areas:** Backend fragment lifecycle, `st.dialog`, `st.fragment`
- **Priority:** P2 — a deterministic regression breaks interaction in a
  specific composition of two public APIs, with a session-state workaround.
- **Fix complexity:** Medium — the fix must distinguish persistent open-dialog
  fragments from genuinely stale descendants without reintroducing #15084.
