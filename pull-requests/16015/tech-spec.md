---
author: lukasmasuch
created: 2026-07-15
---

# Tech spec: page-level `run_every` in `st.set_page_config`

## Summary

Implement page-level auto-rerun by **reusing the existing fragment `run_every`
machinery** end-to-end. The backend enqueues an `AutoRerun` `ForwardMsg` with an *empty*
`fragment_id` to mean "rerun the whole page," and the frontend's existing auto-rerun timer
logic fires a **full** rerun (no `fragmentId`) instead of a fragment-scoped one. No new
proto message and no new server-side scheduling are required.

See the [product spec](https://github.com/streamlit/streamlit/blob/develop/specs/2026-07-15-page-run-every/product-spec.md)
(in the streamlit repo) for motivation, API, and behavior.

## Problem

Fragment `run_every` already provides periodic, frontend-timer-driven reruns
([`lib/streamlit/runtime/fragment.py`](../../lib/streamlit/runtime/fragment.py),
[`frontend/app/src/App.tsx`](../../frontend/app/src/App.tsx)), but the timer callback is
hard-coded to a fragment scope, and the frontend `handleAutoRerun` explicitly *ignores*
auto-rerun messages without a fragment id:

```ts
// App.tsx (current behavior):
// handleAutoRerun bails on an empty fragment id ...
if (!fragmentId) {
  LOG.warn("Ignoring auto-rerun message without a fragment id.")
  return
}
// ... and the timer callback always sends a fragment-scoped rerun:
setInterval(
  () => this.widgetMgr.sendUpdateWidgetsMessage(fragmentId, true),
  interval * 1000
)
```

We need to (a) let `st.set_page_config` request an interval, and (b) let the frontend
treat an app-scoped auto-rerun as a full rerun.

## Proposal

### 1. Protobuf — reuse `AutoRerun`, empty `fragment_id` = app scope

No schema change is required. Today
[`AutoRerun`](../../proto/streamlit/proto/AutoRerun.proto) carries `interval` and
`fragment_id`. We define **empty/absent `fragment_id`** as "app-scoped auto-rerun." Only a
comment update:

```proto
message AutoRerun {
  // The interval of reruns in seconds.
  float interval = 1;

  // The fragment ID to rerun. If empty, the entire page is rerun (used by
  // st.set_page_config(run_every=...)).
  string fragment_id = 2;
}
```

Because it's a comment-only change, no `make protobuf` recompile is strictly required, but
we'll run it to be safe.

### 2. Backend — `st.set_page_config(run_every=...)`

In [`lib/streamlit/commands/page_config.py`](../../lib/streamlit/commands/page_config.py):

- Add the keyword-only `run_every` parameter (with a `*` separator before it). Because
  `set_page_config` is additive (each call overrides only the parameters it *specifies*),
  `run_every` must distinguish "not passed" (inherit) from an explicit `None` (disable). Use
  a private sentinel default; the user-facing type/docstring still say
  `run_every: int | float | timedelta | str | None` (default `None`).
- Reuse the enqueue pattern from `fragment.py` (empty `fragment_id` = app scope), and reuse
  `StopAutoRerun` to cancel on an explicit `None`:

```python
from streamlit.time_util import time_to_seconds

_MIN_RUN_EVERY_SECONDS: Final = 1.0

# Sentinel so an omitted run_every (inherit) is distinguishable from an
# explicit run_every=None (disable). Public docstring documents default=None.
class _RunEveryUnset: ...
_RUN_EVERY_UNSET: Final = _RunEveryUnset()

# In set_page_config(..., *, run_every=_RUN_EVERY_UNSET):
if run_every is not _RUN_EVERY_UNSET:
    if run_every is None:
        # Explicit None -> cancel any app-scoped auto-rerun armed earlier this run.
        stop_msg = ForwardProto()
        stop_msg.stop_auto_rerun.fragment_ids.append("")  # "" = app scope
        ctx.enqueue(stop_msg)
    else:
        interval_seconds = time_to_seconds(run_every, coerce_none_to_inf=False)
        if interval_seconds is None or interval_seconds < _MIN_RUN_EVERY_SECONDS:
            raise StreamlitAPIException(
                f"`run_every` must be at least {_MIN_RUN_EVERY_SECONDS:g} second "
                f"(got {interval_seconds:g}s). Pass `run_every=None` to disable "
                "auto-rerun."
            )
        auto_rerun_msg = ForwardProto()
        auto_rerun_msg.auto_rerun.interval = interval_seconds
        # fragment_id left empty -> app-scoped (full-page) auto-rerun.
        ctx.enqueue(auto_rerun_msg)
# run_every omitted (sentinel) -> inherit: enqueue nothing.
```

Notes:

- **Typing.** The public signature/docstring present `run_every: int | float | timedelta |
  str | None = None`; internally the default is `_RUN_EVERY_UNSET`. Annotate so type
  checkers still see the user-facing union (e.g. keep the union in the stub/overload and use
  the sentinel only as the runtime default). Users simply write `run_every=None` to disable.
- `time_to_seconds(..., coerce_none_to_inf=False)` is the same helper fragment `run_every`
  uses; invalid strings raise `StreamlitBadTimeStringError` (fail fast, consistent errors).
- **Minimum interval (1 second).** Intervals below 1 second raise a `StreamlitAPIException`.
  This is the deliberate one-place divergence from `@st.fragment(run_every=...)` (which has
  no floor), justified by the higher cost of full-page vs. fragment reruns and browser
  background-tab throttling (product spec → Minimum interval). The floor is a module-level
  constant so it can be relaxed later without an API change. We do *not* retrofit a floor
  onto fragment `run_every` (that would be a breaking change and is out of scope).
- `run_every` is a **separate `ForwardMsg`** (`auto_rerun` / `stop_auto_rerun`) rather than
  a field on the `PageConfig` proto. This decouples the auto-rerun signal from the visual
  page-chrome merge and lets us reuse the frontend timer wholesale. Resolution: an explicit
  value arms, an explicit `None` cancels (`StopAutoRerun`), and omission inherits — so the
  *last call that specifies* `run_every` wins, matching `set_page_config`'s additive-override
  contract while an explicit `None` matches `@st.fragment(run_every=None)` (no auto-rerun).
  See product spec → Behavior → Resolution / disabling.
- If `ctx` is `None` (bare-mode / `AppTest` without a runtime), we return early exactly as
  the existing command does.

### 3. Frontend — app-scoped auto-rerun timer

In [`frontend/app/src/App.tsx`](../../frontend/app/src/App.tsx), generalize
`handleAutoRerun` and the `autoRerunIntervals` map to support an app-level entry:

- Use a stable sentinel key for the app-level timer (e.g. the empty string `""` or a
  dedicated `APP_AUTO_RERUN_KEY`), so it lives alongside per-fragment timers in the same
  `Map` and benefits from the same "same interval → don't reset" logic.
- When `fragmentId` is empty, the timer callback fires a **full** rerun:

```ts
const isAppScope = !fragmentId
const key = isAppScope ? APP_AUTO_RERUN_KEY : fragmentId

if (this.autoRerunIntervals.get(key)?.interval === interval) return
this.clearAutoRerunInterval(key)

const timer = setInterval(() => {
  // undefined fragmentId -> full app rerun; true -> is_auto_rerun
  this.widgetMgr.sendUpdateWidgetsMessage(
    isAppScope ? undefined : fragmentId,
    true
  )
}, interval * 1000)

this.autoRerunIntervals.set(key, { timer, interval })
```

- **Cleanup is already handled.** `cleanupAutoReruns()` (called from `handleNewSession` on
  every full rerun and from `onPageChange`) clears *all* timers including the app-level
  entry, so navigation and normal reruns re-establish the timer from the fresh run's
  `AutoRerun` message. This gives correct per-page scoping for free: if a run doesn't enqueue
  an app-scoped `AutoRerun`, no app-level timer is re-created.
- **Explicit `None` → `StopAutoRerun`.** Extend `handleStopAutoRerun` (which already clears
  fragment timers by id) to treat the empty-string id as the app-scope key, so an explicit
  `run_every=None` cancels an app-level `AutoRerun` armed earlier in the *same* run (after
  the start-of-run `cleanupAutoReruns`). For the common single-call case this is a no-op
  (the timer was already cleared at the start of the run).
- `sendUpdateWidgetsMessage(undefined, true)` sets `isAutoRerun=true` on the rerun, so the
  existing "couldn't find fragment" suppression and any auto-rerun-specific handling in
  [`script_runner.py`](../../lib/streamlit/runtime/scriptrunner/script_runner.py) continue
  to apply. A full rerun ignores the fragment-not-found path entirely.

### 4. Backwards compatibility & edge cases

- **Multiple `set_page_config` calls in one run.** Calls are processed in order, so the last
  call that *specifies* `run_every` wins: a value enqueues `AutoRerun` (arm), an explicit
  `None` enqueues `StopAutoRerun` (cancel), and omission enqueues nothing (inherit). Because
  `handleNewSession` clears all timers at the start of every full rerun, a run that arms
  nothing leaves auto-rerun off. Common cases: a single `run_every=5` at the top arms every
  run; `run_every=(5 if auto else None)` toggles cleanly (explicit `None` cancels); a later
  chrome-only `set_page_config(page_title=...)` omits `run_every` and therefore preserves the
  earlier setting.
- **Interaction with fragment `run_every`.** Independent timers keyed separately; both fire
  as configured. A page-level auto-rerun (full rerun) naturally supersedes in-flight
  fragment timers because `handleNewSession` clears and re-registers everything.
- **Concurrent reruns (tick coinciding with a user rerun).** No new coordination code is
  required; existing behavior covers it:
  - The frontend always sends the current full widget-state snapshot, and
    [`ScriptRequests`](../../lib/streamlit/runtime/scriptrunner_utils/script_requests.py)
    coalesces successive `RERUN` requests (`_coalesce_widget_states`) — the newest widget
    states win, so a tick can't drop a pending user edit.
  - A full-rerun request preempts an in-flight run (`_fragment_run_should_not_preempt_script`
    returns `False` for non-fragment reruns), and multiple pending requests coalesce into
    one, so overlap yields at most one extra, deterministic run rather than an unbounded
    queue.
  - `cleanupAutoReruns()` runs on every full rerun (`handleNewSession` with empty
    `fragmentIdsThisRun`), so the app-level timer is cleared and re-armed each run —
    interactions reset the countdown (a "debounce" for free). This means the app-scoped
    timer, unlike a fragment timer, does not rely on the "same interval → don't reset"
    short-circuit (that path still applies to fragment timers, which survive fragment-only
    reruns).
  - *Optional refinement (not required for correctness):* skip a timer tick when a run is
    already in flight (e.g. gate on the app's connection/script state) to avoid the rare
    redundant preemption. Deferred — server-side coalescing already bounds the cost, and
    fragment `run_every` doesn't do this today either, so we keep behavior consistent.
- **Pause auto-rerun while an `st.dialog` is open (feasible, low-effort).** A full-page
  rerun re-renders the element tree and disrupts an open `st.dialog`, so the timer callback
  should skip the tick while one is open. This is frontend-only and cheap:
  - Scope is only `st.dialog`. App-chrome dialogs (About, Deploy, Settings, connection
    error) are app-shell state in `App.tsx` `state.dialog` and are *not* part of the script
    element tree, so reruns don't disrupt them — no need to gate on them.
  - `st.dialog` open state lives in `Dialog.tsx` local `isOpen` (a UI-only flag). The timer
    can detect an open element dialog via the rendered modal (e.g. a `[role="dialog"]` /
    `stDialog` node) or, cleaner, by lifting the dialog's open state into shared state the
    app frontend can read (avoiding a DOM query).
  - Precedent: `Dialog.tsx` already intercepts the `R` rerun shortcut while a
    *non-dismissible* dialog is open (it would otherwise dismiss the dialog by rerunning),
    confirming both the "rerun disrupts an open `st.dialog`" concern and that the needed
    signal exists on the frontend.
  - Recommended behavior: **skip** (don't queue) the tick while open and resume the normal
    cadence on close; optionally fire one rerun immediately after close to refresh promptly.
    Because auto-rerun is not user-initiated, skip for *any* open `st.dialog` (dismissible or
    not), unlike the manual `R` guard. Apply to page-level `run_every` (full reruns) only;
    fragment reruns are scoped and less disruptive.
- **`AppTest`.** Because the signal is a `ForwardMsg`, `AppTest` can assert that an
  `auto_rerun` message with an empty `fragment_id` and the expected `interval` was enqueued
  (and that an explicit `run_every=None` enqueues a `stop_auto_rerun` with the empty-string
  id), mirroring existing fragment `run_every` unit tests in
  [`fragment_test.py`](../../lib/tests/streamlit/runtime/fragment_test.py).

### Testing

- **Python unit tests** (`page_config_test.py`): interval parsing for `int`/`float`/`str`/
  `timedelta`; omitted `run_every` enqueues nothing (inherit); explicit `run_every=None`
  enqueues `StopAutoRerun` with the empty-string (app-scope) id; invalid string raises
  `StreamlitBadTimeStringError`; intervals `< 1s` (e.g. `0`, `0.5`, `"500ms"`) raise
  `StreamlitAPIException` while `1s` is accepted (boundary); empty `fragment_id` on the
  enqueued `AutoRerun`; and last-call-that-specifies-`run_every` wins across multiple calls.
- **Typing test** (`set_page_config_types.py`): assert the accepted `run_every` union type.
- **Frontend unit tests** (`App.test.tsx`): app-scoped `handleAutoRerun` starts a timer
  that calls `sendUpdateWidgetsMessage(undefined, true)`; same-interval re-registration
  doesn't reset; `cleanupAutoReruns`/page change clears it.
- **E2E** (`e2e_playwright/st_set_page_config*`): a page with `run_every` reruns on its own
  after N seconds (e.g. an incrementing counter in session state) and stops on navigation.

## Alternatives Considered

**Add `run_every` as a field on the `PageConfig` proto (part of `page_config_changed`).**
Rejected: it would entangle the auto-rerun signal with the additive page-chrome merge in
`handlePageConfigChanged`, require new frontend plumbing to translate it into a timer, and
duplicate logic that `AutoRerun` already implements. Reusing `AutoRerun` is smaller and
consistent with fragments.

**New dedicated proto message (e.g. `PageAutoRerun`).** Rejected: `AutoRerun` already
models exactly this (an interval + optional target). An empty `fragment_id` is a clean,
backward-compatible way to express app scope, and it keeps one code path on the frontend.

**Server-side scheduler (backend timer that re-triggers the run).** Rejected: it would tie
up server resources and a session thread between ticks — the exact anti-pattern this
feature replaces. The frontend-timer approach (identical to fragment `run_every` and
`streamlit-autorefresh`) keeps the server idle between reruns and degrades gracefully when
the browser tab is backgrounded.

**Separate `st.autorefresh()` command.** A product-level alternative (see product spec →
API location options); rejected there in favor of extending `set_page_config` per
[#10485](https://github.com/streamlit/streamlit/issues/10485).
