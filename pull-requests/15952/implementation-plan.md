# Implementation plan: issue #12065

## Goal and compatibility contract

Fix multipage navigation so a destination page that explicitly calls
`st.set_page_config(initial_sidebar_state=...)` gets its requested sidebar
state when the browser enters that page.

This must be a narrow page-transition exception to the current persistence
rules, not a global precedence change:

| Event | Required precedence |
| --- | --- |
| First app load or browser reload | Existing localStorage preference wins over `initial_sidebar_state` |
| Same-page full rerun or fragment rerun | Keep the current/persisted user choice; do not reapply the page default |
| Viewport resize or sidebar content appearing/disappearing | Keep the current/persisted choice and existing responsive/LOCKED behavior |
| In-app transition to a page with explicit `AUTO`, `EXPANDED`, `COLLAPSED`, or `LOCKED` | Apply the destination page's value once for that page entry |
| In-app transition to a page with `SIDEBAR_UNSET` / no sidebar config | Restore/use the existing persisted preference and current fallback behavior |
| User toggles after navigation | The user action wins, is persisted using the existing app-wide key, and cancels the page-entry override |

The page-entry override should be in memory. It must not rewrite localStorage:
the localStorage key represents the user's action, and existing tests promise
that it wins again on a direct load/reload. While the user stays on the
destination page, retain (or responsively recompute for `AUTO`/mobile LOCKED)
the page-entry state across resize and reruns so it does not snap immediately
back to the older stored value.

No Python API, protobuf enum, storage key, or public behavior outside an actual
multipage transition should change.

## Root cause

`frontend/app/src/components/AppView/AppView.tsx` initializes and synchronizes
`isSidebarCollapsed` by reading `getSavedSidebarState(pageLinkBaseUrl)` before
consulting `initialSidebarState`. The synchronization hook reruns when the
viewport, sidebar visibility, page config, breakpoint, base URL, or lock state
changes. Since the storage key is app-wide, a stored state from one page also
wins on the next page. The code has no signal distinguishing a page-entry
`PageConfig` message from the same page sending the same message on a rerun.

`ForwardMsg.metadata.active_script_hash` already identifies the script context
that emitted a `page_config_changed` message. `App.handleNewSession` also has
both `prevPageScriptHash` and `newPageScriptHash`, which is the reliable place
to distinguish a real page transition from initial connection and same-page
reruns. These existing signals are sufficient; no protocol change is needed.

## Existing patterns to preserve

- `App.handleMessage` already passes `ForwardMsgMetadata` to delta/logo
  handlers. Pass the same metadata to the page-config handler.
- `App.handleNewSession` treats `fragmentIdsThisRun.length === 0` as a full
  run and compares the old and new page hashes before clearing page state.
- `AppNavigation.handlePageConfigChanged` makes title/icon flags sticky for
  additive `st.set_page_config` calls. Keep this behavior untouched.
- `PageConfig.SidebarState.SIDEBAR_UNSET` means additive inheritance, not an
  explicit destination preference.
- `AppView` uses `useExecuteWhenChanged` for synchronous derived state and
  `shouldCollapse` for the enum-to-boolean/responsive mapping. Reuse both.
- `saveSidebarState` is currently called only for user-driven toggle/collapse
  behavior. Do not persist the page-entry exception.
- LOCKED remains authoritative on desktop and degrades on mobile exactly as it
  does today.

## Implementation

### 1. Create a one-shot, internal page-entry signal in `App`

File: `frontend/app/src/App.tsx`

1. Add an internal `State` counter such as
   `sidebarPageChangeSequence: number`, initialized to `0`. A monotonic counter
   is necessary because two adjacent pages can specify the same enum value;
   comparing `initialSidebarState` alone misses that transition.
2. Add a private instance field holding the pending destination script hash
   for sidebar configuration (and, if useful for stale-message defense, the
   destination run ID).
3. In `handleNewSession`, only for a non-fragment run, mark a pending
   destination when all of the following hold:
   - the previous page hash is nonempty (so first load/reload is excluded),
   - the new page hash is nonempty, and
   - the hashes differ.
   A same-page new session must not create a page-entry event. A subsequent
   real transition replaces any prior pending destination.
4. Change the `pageConfigChanged` dispatch to call
   `handlePageConfigChanged(pageConfig, metadata)`.
5. Keep all existing title, favicon, layout, menu, width, additive, and
   `initialSidebarState` updates. Additionally, if the state is not
   `SIDEBAR_UNSET` and `metadata.activeScriptHash` equals the pending
   destination page hash, bump `sidebarPageChangeSequence` in the same
   functional `setState` update. Bump it even when the enum equals the
   previous page's enum. Then consume/clear the pending destination.
6. Do not accept a page-config message emitted under the MPA v2 common/main
   script hash as the destination event. Matching `activeScriptHash` to the
   pending page hash prevents a common script's repeated config from resetting
   the sidebar on every rerun.
7. Clear an unmatched pending destination when its full script run is
   definitively finished (but do not let a fragment finish consume it). Also
   clear/replace stale pending state on initialization/reconnection or a later
   page transition. This prevents a later same-page callback from being
   mistaken for the page-entry config.
8. Pass `sidebarPageChangeSequence` to `AppView` as an internal prop. This is
   preferable to expanding a shared public-ish context interface for a signal
   consumed by only `AppView`.

### 2. Apply the explicit state only for that page entry in `AppView`

File: `frontend/app/src/components/AppView/AppView.tsx`

1. Add `sidebarPageChangeSequence` to `AppViewProps` and destructure it.
   Continue reading `currentPageScriptHash` from `NavigationContext` alongside
   `pageLinkBaseUrl` and `appPages`.
2. Keep the `useState` initializer unchanged. This is essential for backwards
   compatibility: on mount/reload, localStorage still wins.
3. Track three pieces of non-rendering bookkeeping with refs:
   - the prior `currentPageScriptHash`,
   - the last consumed `sidebarPageChangeSequence`, and
   - whether an explicit page-entry sidebar config currently owns the
     in-memory state.
4. Extend/refactor the existing `useExecuteWhenChanged` synchronization so it
   has three clearly ordered cases:
   - **Explicit destination event:** when the sequence changes, apply
     `shouldCollapse(initialSidebarState, breakpoint, innerWidth)` without
     consulting localStorage and mark the page-entry override active. Handle
     this even if sidebar elements are temporarily absent, so navigating from
     a page with no sidebar cannot lose the destination state. If dimensions
     are not measured yet, leave the event unconsumed until a later render.
   - **Different page without an explicit event:** clear the in-memory override
     and run the existing stored-state/default logic. This covers destinations
     with `SIDEBAR_UNSET`.
   - **Same page / ordinary dependency change:** if the page-entry override is
     active, retain/recompute that explicit configuration without rereading
     the older storage preference. Otherwise execute the existing LOCKED,
     localStorage, and `shouldCollapse` branches unchanged.
5. Preserve responsive semantics within an active override: `AUTO` should
   continue to use the breakpoint when the viewport changes, and LOCKED should
   retain the current desktop/mobile behavior. `EXPANDED` and `COLLAPSED`
   naturally remain stable.
6. In `setSidebarCollapsedWithOptionalPersistence` (the user-action path),
   clear the active page-entry override before setting/saving the new state.
   Keep the LOCKED guard and storage key unchanged.
7. Do not call `saveSidebarState` while applying a page config. A later browser
   reload must still restore the stored user preference, as current behavior
   and E2E tests require.

The synchronization should be one coherent branch rather than competing
render-time hooks; otherwise the existing storage branch can overwrite the
page-entry branch in the same render.

### 3. Add focused unit coverage

Files:

- `frontend/app/src/App.test.tsx`
- `frontend/app/src/components/AppView/AppView.test.tsx`

`App.test.tsx` should exercise message classification with real
`ForwardMsgMetadata`:

1. Initial `newSession` + explicit page config does not bump the sequence.
2. A same-page new session/rerun + explicit page config does not bump it.
3. A different-page new session + explicit page config whose
   `activeScriptHash` matches the destination bumps it once.
4. The bump occurs when both pages use the same enum value.
5. `SIDEBAR_UNSET` does not bump it.
6. A config emitted by the common/main script hash does not bump it.
7. An unmatched pending transition is cleared so a later same-page callback
   cannot create a false navigation event.

`AppView.test.tsx` should cover user-visible precedence:

1. Keep the existing tests proving stored collapsed/expanded values override
   the opposite config on initial render.
2. With stored expanded and a mounted expanded page, rerender with a new page
   hash, destination `COLLAPSED`, and a bumped sequence; assert collapsed even
   though localStorage remains `"false"`.
3. Repeat with identical source/destination enum values to prove the counter,
   not enum inequality, drives the event.
4. Rerender the destination to simulate a same-page rerun and resize; assert it
   stays in the destination state and storage is unchanged.
5. Simulate a user toggle after the destination event; assert storage is
   updated and later resize/rerun respects the user action.
6. Change to another page hash without bumping the sequence; assert the saved
   preference is used for a page with no explicit config.
7. Deliver the event while the sidebar tree is empty, then add sidebar content;
   assert the destination state was retained.
8. Retain/extend LOCKED and AUTO mobile/desktop tests to ensure responsive
   behavior did not regress.

Do not change the invalid-localStorage parsing behavior as part of this issue;
it is unrelated and changing it would broaden compatibility risk.

### 4. Add one multipage E2E regression test

Add a small app/test pair, for example:

- `e2e_playwright/st_sidebar_page_navigation.py`
- `e2e_playwright/st_sidebar_page_navigation_test.py`

Use `st.navigation` with callable pages so the test covers MPA v2 and active
script hashes. Include:

- an expanded page with sidebar content,
- a collapsed page with sidebar content,
- a page with no explicit sidebar state (and ideally no sidebar content).

Test on desktop:

1. Establish an expanded stored user preference (`"false"`) and load/reload a
   page whose config is collapsed; verify the existing reload behavior remains
   expanded.
2. Navigate in-app to the collapsed page from another page; verify it becomes
   collapsed despite that stored value.
3. Trigger a same-page rerun and resize the viewport without crossing into
   incompatible mobile LOCKED behavior; verify the destination state remains.
4. Verify the storage value was not changed by navigation.
5. Navigate to the unconfigured page; verify the stored preference is used.
6. Optionally cover the reverse direction with stored collapsed and an
   explicitly expanded destination.

Run E2E only through the repository target:
`make run-e2e-test st_sidebar_page_navigation_test.py`.

## Verification

During development, run the smallest checks first:

1. AppView unit test file via the relevant frontend test target/filter.
2. App unit test file via the relevant frontend test target/filter.
3. `make run-e2e-test st_sidebar_page_navigation_test.py`.
4. `make check` after all changes, per repository policy.

If direct Vitest invocation is needed for iteration, use the repo's existing
frontend package command rather than inventing a new script; final validation
still goes through `make check`.

## Tradeoffs and rejected alternatives

- **Make explicit config always beat localStorage:** rejected because it breaks
  the documented/tested initial-load precedence introduced for #11709.
- **Persist the destination config to localStorage:** rejected because app code
  would overwrite a user preference and reload behavior would change.
- **Key storage per page:** rejected because it changes the app-wide persistence
  contract, introduces migration/hash-lifetime concerns, and is unnecessary.
- **Detect navigation from enum changes:** rejected because adjacent pages can
  use the same enum and same-page callbacks can change the enum.
- **Use only `currentPageScriptHash` in `AppView`:** insufficient because the
  hash says a page changed but not whether/when an explicit destination config
  arrived; MPA v2 common-script page-config messages also need filtering.
- **Add a protobuf field or new public sidebar state:** rejected because the
  existing metadata and enum already express the required intent.

## Risk notes

- Message ordering and stale full-run finishes are the main implementation
  risk. The pending destination must be tied closely enough to the target full
  run that an old finish or later callback cannot consume/revive it.
- MPA v2 executes common and page scripts under different active hashes; tests
  must prove common-script config cannot masquerade as destination config.
- Render-time state synchronization must not create two competing updates in
  one render. Keep event classification and sidebar derivation together.
- This changes client local-state behavior and should be considered for an
  external/embedded smoke test, especially where storage is unavailable or
  partitioned, but it requires no externally hosted-only implementation.
