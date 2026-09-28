# AppTest P1.3 implementation plan

- **Queue ID:** P1.3
- **Wave:** 1 (fidelity)
- **Finding:** F7 — `st.expander(..., icon=...)` is classified as `status`

## Root cause

`parse_tree_from_messages` treats any expandable with a nonempty `icon` as
`Status`. `st.expander` can set `icon` (emoji or material) while leaving
`expandable.state` at proto default `STATE_UNDEFINED`. `st.status` always
sets `state` (RUNNING / COMPLETE / ERROR) and an icon.

`Status.state` already uses `STATE_UNDEFINED` as the “not a real status”
guard, so classification should use that same field instead of `icon`.

## Smallest production change

In `lib/streamlit/testing/v1/element_tree.py`:

- Classify `Status` when `block.expandable.state != STATE_UNDEFINED`.
- Otherwise classify `Expander` (including iconed expanders).
- Update `Status.state` comments / error text so they no longer claim
  iconed expanders land in `at.status`. Keep the `STATE_UNDEFINED` raise as
  a defensive guard if a Status node is constructed without a state.

Neighbor: existing `Expander` / `Status` dispatch in `parse_tree_from_messages`.

## Files

- `lib/streamlit/testing/v1/element_tree.py` — parse dispatch + `Status.state` copy
- `lib/tests/streamlit/testing/element_tree_test.py` — update
  `test_status_state_requires_a_status_container` (and a short expander-icon
  assertion)

Do **not** change: `app_test.py`, `errors.py`, `chat.py`, Wave 2+ wrappers,
semantic queries, snapshot, click APIs.

## Tests (failing first)

Rewrite `test_status_state_requires_a_status_container`:

- `st.expander(..., icon=":material/check:")` → `len(at.status) == 0`,
  `len(at.expander) == 1`, icon/label preserved.
- Existing `test_status` still asserts real `st.status` collections and
  `.state`.

## Out of scope

- P1.4 query-param round-trip
- Wave 2 `at.form` / callable layout collections
- Interaction APIs on expanders/status

## Est. LOC

~40 (under 100). No split.

## Verification

```bash
uv run pytest lib/tests/streamlit/testing/element_tree_test.py -k "status or expander"
uv run pytest lib/tests/streamlit/testing/
make check
```
