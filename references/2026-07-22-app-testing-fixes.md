# AppTest issue verification and recommended fixes

This document records an investigation of thirteen open Streamlit issues related to
`streamlit.testing.v1.AppTest`. The issues were checked against `origin/develop` at
commit [`0aba4dab0b`](https://github.com/streamlit/streamlit/commit/0aba4dab0b12ae82f6b1496db4c8d560e8443026)
on July 22, 2026.

The ranking represents recommended engineering priority, considering current
validity, impact, complexity, overlap with other reports, and whether an
implementation is already available or in progress.

## Complexity and implementation status

- **Complexity 1:** trivial or localized change
- **Complexity 2:** small multi-file or lifecycle integration with a known solution
- **Complexity 3:** moderate API or serialization design work
- **Complexity 4:** cross-runtime refactor
- **Complexity 5:** architectural work or a new execution model

The **Implemented in develop?** column describes the verified behavior at the commit
above:

- **Yes:** the filed capability or supported solution works in `develop`
- **Partial:** some of the requested behavior works, but the reported API gap remains
- **No:** the issue still reproduces or the requested capability is absent

## Ranked issues

| Rank | Issue | Validity and current result | Complexity | Implemented in develop? | Recommendation |
|---:|---|---|:---:|:---:|---|
| 1 | [#12566: Adding an element on rerun leads to `KeyError`](https://github.com/streamlit/streamlit/issues/12566) | **Valid, confirmed, and reproduced.** Dynamic insertion followed by `st.rerun()` leaves an obsolete widget ID in the parsed tree. | **2** | **No** | Finish draft [#16023](https://github.com/streamlit/streamlit/pull/16023). Its lifecycle fix eliminates the failure. |
| 2 | [#9128: Removing input fields on rerun leads to `KeyError`](https://github.com/streamlit/streamlit/issues/9128) | **Valid, confirmed, and reproduced.** This has the same stale-delta mechanism as #12566. | **2** | **No** | Add this reproduction to #16023 and close both issues from the same PR. Applying the proposed queue-clearing behavior changes this case from `KeyError` to passing. |
| 3 | [#9814: Sidebar does not clean widgets](https://github.com/streamlit/streamlit/issues/9814) | **Valid bug and reproduced.** After logout, `AppTest` still reports one sidebar button: `(after login, after logout) = (1, 1)`. | **2** | **No** | Relabel from enhancement to bug and cover it in #16023. The proposed queue clearing changes the result to `(1, 0)`. |
| 4 | [#13909: `src`-layout imports fail](https://github.com/streamlit/streamlit/issues/13909) | **Valid, confirmed, and reproduced.** A sibling import produces `ModuleNotFoundError`. | **1** | **No** | Merge or revive [#15775](https://github.com/streamlit/streamlit/pull/15775). `modified_sys_path` currently inserts the script file instead of its parent directory. |
| 5 | [#13163: Support container keys](https://github.com/streamlit/streamlit/issues/13163) | **Valid enhancement and reproduced.** The block proto contains an ID ending in the user key, but `Block.key` returns `None`. | **1** | **No** | Extract the user key from `Block.id`, add regression tests, and ideally support semantic block lookup by key. |
| 6 | [#12844: Prevent updates of disabled inputs](https://github.com/streamlit/streamlit/issues/12844) | **Valid enhancement and reproduced.** A disabled text input accepts a new value and sends it through a rerun. | **2** | **No** | Reject interactions with disabled widgets consistently across widget types. Raising immediately is clearer than warning. |
| 7 | [#10550: Selectbox value discrepancy](https://github.com/streamlit/streamlit/issues/10550) | **Partially valid.** `select_index(0).value` is still the formatted string, but after `.run()` it becomes the original dictionary. The broader repeated-rerun failure was fixed by [#15564](https://github.com/streamlit/streamlit/pull/15564). | **3** | **Partial** | Keep as a narrower API-consistency enhancement. Raw options must be retained in testing metadata so index selection can expose the raw value before rerun. |
| 8 | [#9139: Cache crosses AppTest instances](https://github.com/streamlit/streamlit/issues/9139) | **Valid and reproduced.** Two independent `AppTest` instances return the same cached timestamp. | **4** | **No** | Scope data and resource cache registries to each mock Runtime/AppTest while preserving cache across reruns of one instance. The abandoned [#9993](https://github.com/streamlit/streamlit/pull/9993) demonstrates the required cross-runtime refactor. |
| 9 | [#9786: Dialog inner buttons do not execute](https://github.com/streamlit/streamlit/issues/9786) | **Valid capability gap and reproduced.** The confirmation value remains `False` after clicking the dialog button. | **5** | **No** | Supporting this cleanly requires fragment/dialog-scoped reruns and persisted fragment storage. Treat it as architectural work aligned with the draft [App testing toolkit spec](https://github.com/streamlit/streamlit/pull/16041). |
| 10 | [#9204: `unittest.mock.patch` with `st.dialog`](https://github.com/streamlit/streamlit/issues/9204) | **Valid symptom, but wrong AppTest ownership.** `patch("foo.dummy_func")` imports and executes `foo.py`; the dialog fails before `AppTest` is constructed. | **2** | **No** | Handle this in dialog/bare-mode behavior or document the helper-module workaround. Draft [#13950](https://github.com/streamlit/streamlit/pull/13950) proposes a core decorator change rather than an AppTest change. |
| 11 | [#8154: Relative filenames in `page_link`](https://github.com/streamlit/streamlit/issues/8154) | **The original report no longer reproduces.** The exact relative-path pytest case passes on current `develop`. | **1** | **Yes** | Close as resolved. Reports about testing page files independently are the #8429 scenario and should not keep this bug open. |
| 12 | [#8429: Testing a multipage app with a custom sidebar](https://github.com/streamlit/streamlit/issues/8429) | **Not a current bug.** Running `pages/register.py` directly makes it the main script. Starting from `main.py` and calling `switch_page("pages/register.py")` passes. | **1** | **Yes**, via `switch_page()` | Close with a documentation example. Page switching has existed since merged [#8280](https://github.com/streamlit/streamlit/pull/8280). |
| 13 | [#9242: `st.fragment` incompatibility](https://github.com/streamlit/streamlit/issues/9242) | **Invalid as filed.** Fragments execute and render during an AppTest run. The example separately calls the decorated function outside the ScriptRunner, where it returns `None`. | **5** if re-scoped | **Partial** | Close the current report. If the intended request is fragment-scoped interaction and reruns, consolidate it with #9786. |

## Main technical findings

### One proposed fix covers three stale-tree issues

Issues #9128, #12566, and #9814 share a lifecycle problem. AppTest's local
ScriptRunner records deltas from multiple internal script iterations when an
interaction invokes `st.rerun()`, then builds its element tree from all accumulated
messages. Stale widgets from an interrupted iteration can consequently survive in
the tree after their session-state entries have been removed.

Draft PR [#16023](https://github.com/streamlit/streamlit/pull/16023) clears the
forward-message queue at each `SCRIPT_STARTED` event using the same queue operation
as a real `AppSession`. Testing that behavior against all three reports produced:

- #9128: `KeyError` changed to a passing rerun.
- #12566: `KeyError` changed to a passing rerun with one current text input.
- #9814: the stale sidebar-button count changed from `(1, 1)` to `(1, 0)`.

The PR should add all three regression cases so these issues can be resolved as one
coherent runtime-fidelity fix.

### Cache isolation requires more than a new storage manager

AppTest creates a new in-memory cache storage manager for each mock Runtime, but the
data-cache and resource-cache registries are module-level singletons. A function
cache created during the first AppTest can therefore retain and reuse the first
storage across later AppTest instances. A correct fix should move these registries
onto Runtime or introduce another AppTest-scoped provider; simply clearing global
caches can break interleaved tests and does not provide real isolation.

### Dialog and fragment interaction is architectural

Initial fragment contents already execute in AppTest. What is missing is the
frontend-like fragment rerun path: AppTest currently performs a full script rerun
after a widget interaction, so the branch that opened a dialog is no longer active
when its inner button state is processed. Clean support requires retaining fragment
registrations and directing the interaction to the owning fragment. This is much
larger than adding typed wrappers for dialog elements.

## Suggested implementation sequence

1. Complete #16023 with regression coverage for #9128, #12566, and #9814.
2. Merge #15775 for `src`-layout import resolution.
3. Add container-key exposure (#13163) and disabled-widget enforcement (#12844).
4. Decide whether pre-rerun raw selection values (#10550) warrant retaining raw
   option metadata.
5. Design proper per-AppTest cache isolation (#9139).
6. Address dialog and fragment interactions (#9786) as part of the broader testing
   toolkit architecture rather than as a local widget patch.

## Verification scope

The investigation used minimal reproductions based on every issue report, current
GitHub issue and pull-request state, and inspection of the AppTest element-tree,
local ScriptRunner, cache, and script-path implementations. It did not modify the
Streamlit source tree.
