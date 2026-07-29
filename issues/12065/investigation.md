# GitHub issue #12065 investigation

Issue: [Sidebar remains open when navigating through pages with `initial_sidebar_state="collapsed"`](https://github.com/streamlit/streamlit/issues/12065)

Last investigated: 2026-07-29

## Summary

The bug is reproducible on current `develop`. A user-owned expanded-sidebar
preference stored in browser local storage takes precedence when navigating to
a page that explicitly calls:

```python
st.set_page_config(initial_sidebar_state="collapsed")
```

The destination sidebar therefore remains expanded. The same behavior occurs
when navigation passes through a page with no sidebar content.

## Artifacts

- [`repro_app.py`](repro_app.py): Minimal three-page app covering expanded,
  no-sidebar-content, and explicitly collapsed pages.
- [`repro_app_verify.py`](repro_app_verify.py): Standalone Playwright verification. Its
  default mode confirms the affected behavior; `--expect-fixed` checks the
  desired regression behavior.

## Manual reproduction

From a Streamlit source checkout:

```bash
make debug agent-wiki/issues/12065/repro_app.py
```

For an installed Streamlit package, run:

```bash
uv run streamlit run agent-wiki/issues/12065/repro_app.py
```

Then:

1. Start on **Expanded**.
2. Collapse and re-expand the sidebar. This persists the expanded preference.
3. Navigate to **No sidebar**.
4. Navigate to **Collapsed**.

Expected: The destination page initially honors
`initial_sidebar_state="collapsed"`.

Observed: The destination sidebar is expanded and its content is visible.

## Automated verification

Start the app first, then run from the Streamlit repository root:

```bash
STREAMLIT_APP_URL=http://localhost:3001 \
  PYTHONPATH=. uv run python agent-wiki/issues/12065/repro_app_verify.py
```

This passes when the issue is reproduced:

```text
BUG reproduced: destination aria-expanded=true
```

Use fixed-behavior mode as a regression check:

```bash
STREAMLIT_APP_URL=http://localhost:3001 \
  PYTHONPATH=. uv run python agent-wiki/issues/12065/repro_app_verify.py --expect-fixed
```

On the affected implementation this fails because the destination's
`aria-expanded` value is `true`, not the expected `false`.

## Verified environment

- Streamlit: `1.60.0`
- Source revision: `716d7df93ca51ef260d7dd3e9a76f91f391ac519`
- Python: `3.14.2`
- Browser: Playwright Chromium, headless, 1280×800 viewport
- Platform: macOS arm64

`origin/develop` advanced to
`4da18a2646f75da216c6b2cc595d8e9a3c121b97` during the investigation. The
intervening changes only touched Starlette files, not the sidebar behavior.

## Why it happens

The behavior originates from the state-persistence change in
[PR #12024](https://github.com/streamlit/streamlit/pull/12024), which fixed
[issue #12016](https://github.com/streamlit/streamlit/issues/12016) by
preserving sidebar toggle state across resizes and reloads.

On current `develop`:

1. `frontend/app/src/components/Sidebar/utils.ts` stores the state under
   `stSidebarCollapsed-${pageLinkBaseUrl}`. The key is scoped to the app base
   URL, not to an individual page.
2. `frontend/app/src/components/AppView/AppView.tsx` reads that stored value
   before applying `initialSidebarState`. If a value exists, the stored user
   preference wins.
3. A page without sidebar content does not clear the preference. When sidebar
   content appears on the collapsed destination page, the same app-level value
   is restored.
4. The storage value uses collapsed-state semantics: `"false"` means the saved
   preference is expanded. The E2E script asserts that this value remains
   `"false"` while the collapsed destination renders with
   `aria-expanded="true"`.

This is consistent with local-storage persistence in isolation, but conflicts
with explicit per-page configuration. The original enhancement request,
[issue #11709](https://github.com/streamlit/streamlit/issues/11709), explicitly
noted that persistence should not conflict with `st.set_page_config`.

## Behavioral contract to clarify

A fix needs to distinguish an initial app load from an in-app page transition.
A coherent contract is:

- Initial load or browser reload: restore the user's persisted preference.
- Entry into a different page with an explicit sidebar state: apply that
  destination page's configuration.
- Same-page rerun or resize: retain the current state; do not repeatedly reset
  it from page configuration.
- Entry into a page without an explicit sidebar state: use the persisted
  preference.
- Applying page configuration should not overwrite the user-owned local-storage
  value.
- Two adjacent pages with the same explicit enum value must still count as
  separate page entries; value inequality alone cannot identify navigation.

## Existing candidate investigation

The unmerged branch
`origin/lukasmasuch/investigate-issue-12065` contains commit
`97bbb0491ba9f2511e293a42c1b981e445186d69` ("Apply
initial_sidebar_state on page navigation"). It implements the contract above by
tracking an explicit page-entry sequence separately from the sidebar enum value
and includes unit and E2E coverage.

There was no pull request for that branch when these notes were written. Treat
it as prior investigation evidence rather than merged or approved behavior.
