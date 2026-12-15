# Implementation Plan: `run_every` in `st.set_page_config` (#10485)

Spec: `specs/2026-07-15-page-run-every/product-spec.md`

---

## 1. Summary of Feature Requirements

Add a keyword-only `run_every` parameter to `st.set_page_config` to trigger automatic, non-blocking, browser-driven full-page reruns on a fixed interval — bringing `@st.fragment(run_every=...)` semantics to the whole page as a native replacement for `streamlit-autorefresh`.

**Signature:**
```python
def set_page_config(
    page_title: str | None = None,
    page_icon: PageIcon | None = None,
    layout: Layout | None = None,
    initial_sidebar_state: InitialSideBarState | None = None,
    menu_items: MenuItems | None = None,
    *,
    run_every: int | float | timedelta | str | None = _RUN_EVERY_UNSET,
) -> None:
```

**Core behavioral contract:**
- **Accepted values**: `None` (disable), `int` / `float` (seconds), `timedelta`, or Pandas `Timedelta` `str` (e.g. `"5s"`, `"1m"`, `"1h23s"`), parsed via `streamlit.time_util.time_to_seconds`.
- **Minimum interval (1 second)**: Values resolving to `< 1` second (including `0`, negative values, `"500ms"`), non-finite floats (`nan`, `inf`, `-inf`), or invalid types (`bool`, etc.) raise `StreamlitValueError` / `StreamlitInvalidParameterTypeError` (subclasses of `StreamlitAPIException`). Invalid time strings raise `StreamlitBadTimeStringError`.
- **Multiple `set_page_config` calls in one run**:
  - Omitting `run_every` leaves the current run's setting untouched (`set_page_config(run_every=5)` followed by `set_page_config(page_title="Hi")` keeps 5s).
  - Passing a new interval overrides the previous one (`5` → `10`).
  - Passing `run_every=None` explicitly disables page auto-rerun (`5` → disabled).
  - If no call in a full run passes `run_every`, any timer from the previous run is cleared.
- **Timer lifecycle & scoping**:
  - Full-page rerun clears and re-arms the timer once the script finishes (natural debounce; slow scripts cannot preempt themselves).
  - Fragment-only reruns do **not** clear or reset an active page timer (so page `run_every="60s"` + fragment `run_every="2s"` compose without starving the page timer).
  - Multipage navigation (`st.navigation` / `st.switch_page`) clears the page timer immediately; the destination page re-arms only if it sets `run_every`.
  - Pauses while any `st.dialog` (dismissible or non-dismissible) is open, and resumes on the next tick once closed. App-chrome dialogs (*About*, *Deploy*, *Settings*, etc.) do **not** pause auto-rerun.
  - Top-level `st.form` does not pause auto-rerun (documented in docstring, recommending `@st.fragment(run_every=...)` or pausing auto-refresh).
- **Metrics**: Track both adoption (via existing `@gather_metrics("set_page_config")`) and the resolved interval distribution in seconds on `PageProfile` / `MetricsEvent`.

---

## 2. Relevant Existing Patterns in the Codebase

- **`st.set_page_config` implementation**: `lib/streamlit/commands/page_config.py` (`set_page_config`, `@gather_metrics("set_page_config")`), re-exported in `lib/streamlit/__init__.py` line 172.
- **Sentinel pattern for distinguishing omitted kwargs from explicit `None`**: `lib/streamlit/runtime/connection_factory.py` lines 73–85 (`class _TTLNotSpecified` with `__repr__ -> "<unset>"`, typed via `cast("float", _TTLNotSpecified())`). Keeps `help()` readable and avoids narrowing `None` away under `mypy` and `ty`.
- **Duration parsing & errors**: `lib/streamlit/time_util.py` (`time_to_seconds`), `lib/streamlit/errors.py` (`StreamlitBadTimeStringError`, `StreamlitValueError`, `StreamlitInvalidParameterTypeError` — all inherit from `LocalizableStreamlitException` → `StreamlitAPIException`).
- **Fragment auto-rerun**: `lib/streamlit/runtime/fragment.py` lines 827–831 (`msg.auto_rerun.interval = time_to_seconds(run_every)`, `msg.auto_rerun.fragment_id = fragment_id`), `proto/streamlit/proto/AutoRerun.proto`.
- **Frontend `App.tsx` auto-rerun & page config**:
  - `frontend/app/src/App.tsx`: `autoRerunIntervals` (line 395), `handlePageConfigChanged` (line 1236), `handleAutoRerun` (line 1399 — explicitly rejects empty `fragmentId`), `handleNewSession` (line 1620 — calls `cleanupAutoReruns()` only when `!fragmentIdsThisRun.length`), `handleScriptFinished` (line 2086), `cleanupAutoReruns` (line 2380), `onPageChange` (line 2461 — calls `cleanupAutoReruns()`), `sendRerunBackMsg` (line 2495).
  - `frontend/lib/src/WidgetStateManager.ts` line 919: `sendUpdateWidgetsMessage(fragmentId, isAutoRerun)` — passing `(undefined, true)` sends a full-app `BackMsg.rerunScript` with latest widget states and `isAutoRerun: true`.
  - `lib/streamlit/runtime/app_session.py` lines 680–715 & `lib/streamlit/runtime/scriptrunner_utils/script_requests.py` lines 105–125, 389–465: backend handles `fragment_id=None, is_auto_rerun=True` as a full-app rerun (preserving pending history navigation flags and coalescing widget states).
- **Dialog rendering (`st.dialog` vs app-chrome dialogs)**:
  - `frontend/lib/src/components/elements/Dialog/Dialog.tsx`: renders `<Modal>` ONLY for user `st.dialog`s; tracks `isOpen` in local React state (`handleClose` calls `setIsOpen(false)` without triggering a rerun when `on_dismiss="ignore"`), and returns `null` immediately when `!isOpen`.
  - `frontend/app/src/components/StreamlitDialog/StreamlitDialog.tsx` & `DeployDialog/DeployModal.tsx`: render `<Modal>` directly (not `<Dialog>`), so both user and chrome modals share `data-testid="stDialog"`. Distinguishing user dialogs belongs inside `Dialog.tsx`.
- **Telemetry / PageProfile**:
  - `proto/streamlit/proto/PageProfile.proto`, `proto/streamlit/proto/MetricsEvent.proto`, `lib/streamlit/runtime/scriptrunner_utils/shared_run_state.py` (`SharedRunState`, synchronized via `_telemetry_lock`, reset per run), `lib/streamlit/runtime/metrics_util.py` (`create_page_profile_message`), `frontend/app/src/MetricsManager.ts` (`buildEventProto` automatically spreads `PageProfile` fields into `MetricsEvent`).
  - Telemetry rules and checklist: `.claude/skills/understanding-streamlit-architecture/references/telemetry.md`.
- **AppTest & Agent API**:
  - `set_page_config` emits a `page_config_changed` lifecycle `ForwardMsg`, not a `Delta` element/block. Neither `lib/streamlit/testing/v1/` (AppTest) nor `lib/streamlit/runtime/agent/` tracks `PageConfig`, so no changes are needed there.

---

## 3. Files to Create or Modify

### Protobufs
- **Modify** `proto/streamlit/proto/PageConfig.proto`: add `optional double run_every = 7;`.
- **Modify** `proto/streamlit/proto/PageProfile.proto`: add `optional double page_run_every_seconds = 28;`.
- **Modify** `proto/streamlit/proto/MetricsEvent.proto`: mirror `optional double page_run_every_seconds = 65;` (update `// Next ID: 66`).
- Run `make protobuf` to regenerate Python (`lib/streamlit/proto/`) and frontend (`frontend/protobuf/`) bindings.

### Backend (Python)
- **Modify** `lib/streamlit/commands/page_config.py`:
  - Add `_RunEveryNotSpecified` sentinel, `_RUN_EVERY_UNSET`, `_MIN_RUN_EVERY_SECONDS = 1.0`, and `_resolve_run_every(...)` validator/converter (kept self-contained in `page_config.py`).
  - Add keyword-only `*, run_every: int | float | timedelta | str | None = _RUN_EVERY_UNSET` to `set_page_config`.
  - Populate `msg.page_config_changed.run_every` (`0.0` for explicit `None`, `float(seconds)` for valid intervals, unset when omitted).
  - Record resolved `page_run_every_seconds` on `ctx.shared` when `ctx.gather_usage_stats` is true.
  - Update docstring with `run_every` docs, `@st.fragment(run_every=...)` recommendation, dialog/form/background-tab notes, and runnable examples.
- **Modify** `lib/streamlit/runtime/scriptrunner_utils/shared_run_state.py`:
  - Minimal telemetry touch point: store `_page_run_every_seconds: float | None = None` under `_telemetry_lock`, with `page_run_every_seconds` property, `set_page_run_every_seconds()`, and reset in `reset()`.
- **Modify** `lib/streamlit/runtime/metrics_util.py`:
  - Minimal telemetry touch point: copy `ctx.shared.page_run_every_seconds` onto `page_profile.page_run_every_seconds` in `create_page_profile_message` when not `None`.

### Frontend (TypeScript)
- **Modify** `frontend/lib/src/components/elements/Dialog/Dialog.tsx`:
  - Self-contained user-dialog detection: mark `StyledDialogTitle` with `data-st-user-dialog="true"` and export `hasOpenUserDialog(): boolean` (`document.querySelector('[data-st-user-dialog="true"]') !== null`).
- **Modify** `frontend/lib/src/index.ts`:
  - Wiring export: re-export `hasOpenUserDialog` from `./components/elements/Dialog/Dialog`.
- **Modify** `frontend/app/src/App.tsx`:
  - Small, localized page auto-rerun timer management alongside existing `autoRerunIntervals` / `handlePageConfigChanged` / `handleScriptFinished` / `cleanupAutoReruns` / `componentWillUnmount`.

### Documentation & Embedded Skills
- **Modify** `.claude/skills/understanding-streamlit-architecture/references/telemetry.md`: add `page_run_every_seconds` to the `PageProfile` field table.
- **Modify** `lib/streamlit/.agents/skills/developing-with-streamlit/references/third-party-components.md` and `references/best-practices.md`: concisely note `st.set_page_config(run_every=...)` for whole-page refresh alongside `@st.fragment(run_every=...)` for scoped refresh (keeping both files concise and well under 500 lines).

### Tests
- **Modify** `lib/tests/streamlit/commands/page_config_test.py`
- **Modify** `lib/tests/streamlit/typing/set_page_config_types.py`
- **Modify** `lib/tests/streamlit/runtime/metrics_util_test.py`
- **Modify** `frontend/lib/src/components/elements/Dialog/Dialog.test.tsx`
- **Modify** `frontend/app/src/App.test.tsx`
- **Modify** `frontend/app/src/MetricsManager.test.ts`
- **Create** `e2e_playwright/st_set_page_config_run_every.py`
- **Create** `e2e_playwright/st_set_page_config_run_every_test.py`

---

## 4. Key Design Decisions & Trade-Offs

### 4.1 Proto Design: `optional double run_every` on `PageConfig` vs reusing `AutoRerun`
**Decision**: Add `optional double run_every = 7;` on `PageConfig.proto`.
- **Three clean wire states** with zero extra `ForwardMsg`s:
  - Unset (`null`/`undefined` in JS, `not HasField("run_every")` in Python): `run_every` was omitted in this `set_page_config` call → leave current run's setting unchanged.
  - `0.0`: `run_every=None` was explicitly passed → disable page auto-rerun.
  - `>= 1.0`: `run_every` was set to a valid interval in seconds → enable/update page auto-rerun.
- **Why not reuse `AutoRerun` with empty `fragment_id`?**
  - `App.tsx` intentionally guards against empty `fragment_id` on `AutoRerun` (and `App.test.tsx` tests that invariant) because unset proto3 strings default to `""`.
  - Reusing `AutoRerun` would emit a second `ForwardMsg`, require another message to express explicit disable (`run_every=None` after an earlier `run_every=5`), and still require distinguishing page-timer arming (post-`script_finished`) from fragment-timer arming.
  - Keeping `run_every` on `PageConfig` keeps `st.set_page_config` atomic and additive just like `layout`, `initial_sidebar_state`, and `menu_items`.

### 4.2 Sentinel Default for Omitted `run_every` vs Explicit `None`
**Decision**: Use a module-private `_RunEveryNotSpecified` class with `__repr__` returning `"<unset>"` and `_RUN_EVERY_UNSET: Final[float] = cast("float", _RunEveryNotSpecified())`, mirroring `_TTLNotSpecified` in `lib/streamlit/runtime/connection_factory.py`.
- Casting the sentinel to `float` (not `None`) preserves the full public parameter annotation `int | float | timedelta | str | None` and prevents `mypy`/`ty` from falsely narrowing away `None` after `if run_every is not _RUN_EVERY_UNSET:`.
- `gather_metrics` inspects only caller-provided `*args`/`**kwargs`, so omitting `run_every` never leaks the sentinel into command telemetry.

### 4.3 Arming the Page Timer on `handleScriptFinished` (CRITICAL for slow apps & multiple calls)
**Decision**: Record `pendingPageAutoRerunInterval` in `handlePageConfigChanged`, and arm/clear the `setInterval` timer in `handleScriptFinished` (on `FINISHED_SUCCESSFULLY` or `FINISHED_FRAGMENT_RUN_SUCCESSFULLY`, ignoring stale full-run finishes).
- **Why NOT start `setInterval` immediately inside `handlePageConfigChanged`?**
  - Unlike fragment auto-reruns (which `script_requests.py` explicitly prevents from preempting a running script), a **full-app rerun preempts an in-flight script** (and with `runner.fastReruns=True`, `AppSession` immediately stops the running `ScriptRunner`).
  - If an app calls `st.set_page_config(run_every=1)` on line 1 and then runs 3 seconds of work, starting the timer on `handlePageConfigChanged` would fire at t=1s and abort the script mid-execution in an infinite preemption loop!
  - Arming on `handleScriptFinished` guarantees:
    1. Slow apps always finish rendering before the countdown starts (effective cadence = `run_time + run_every`).
    2. Multiple `set_page_config` calls in one run (e.g., `run_every=1` → slow work → `run_every=None`) cleanly resolve to the final call without firing mid-run.
    3. `st.stop()` and caught user runtime exceptions both emit `FINISHED_SUCCESSFULLY`, so `set_page_config(run_every=...)` before `st.stop()` or a transient error still arms properly, whereas `FINISHED_WITH_COMPILE_ERROR` and `FINISHED_EARLY_FOR_RERUN` do not arm.
- **Why `setInterval` (cleared at full-run `NewSession`) instead of one-shot `setTimeout`?**
  - If a tick is skipped because an `st.dialog` is open (or the client is temporarily disconnected), `setInterval` naturally retries on the next tick once the dialog closes (without needing any event/callback from `Dialog` back to `App`).
  - When a tick does trigger a full rerun (or any user interaction triggers a full rerun), `NewSession` calls `cleanupAutoReruns()` which clears the `setInterval`, and `FINISHED_SUCCESSFULLY` arms a fresh one — providing natural debounce.
  - Clamp `delayMs` to `MAX_TIMER_DELAY_MS = 2_147_483_647` (32-bit signed int limit of browser `setInterval`) so huge durations like `"30d"` cannot overflow to a 1ms spin loop.

### 4.4 Fragment-Only Reruns & Composition
**Decision**:
- Full-run `NewSession` (`!fragmentIdsThisRun.length`) calls `cleanupAutoReruns()`, which clears `pageAutoRerun` and resets `pendingPageAutoRerunInterval = undefined`.
- Fragment-only `NewSession` (`fragmentIdsThisRun.length > 0`) does **not** clear `pageAutoRerun`, and resets only `pendingPageAutoRerunInterval = undefined`.
- On `FINISHED_FRAGMENT_RUN_SUCCESSFULLY`, `pageAutoRerun` is only updated/cleared if `pendingPageAutoRerunInterval !== undefined` (i.e., if the fragment explicitly called `set_page_config(run_every=...)`). Otherwise the existing page timer keeps counting down uninterrupted — preventing a fast `@st.fragment(run_every="2s")` from starving a slower `st.set_page_config(run_every="60s")`.

### 4.5 Detecting Open `st.dialog` Without Matching App-Chrome Dialogs
**Decision**: Tag `StyledDialogTitle` in `frontend/lib/src/components/elements/Dialog/Dialog.tsx` with `data-st-user-dialog="true"` and export `hasOpenUserDialog()`.
- Why not check `this.state.elements.event` (`AppRoot`)? Dismissing a default `st.dialog` (`on_dismiss="ignore"`) is a UI-only React state update (`setIsOpen(false)`) that does not rerun or mutate `AppRoot`; checking `AppRoot` would stay paused forever after dismiss.
- Why not query `[data-testid="stDialog"]`? App-chrome dialogs (*About*, *Deploy*, *Settings*) also render `<Modal>` with `data-testid="stDialog"`, and the spec requires that app-chrome dialogs do **not** pause auto-rerun.
- Why a data attribute checked inside `Dialog.tsx` rather than a module-level counter or a new React Context? Zero mutable global state (cannot drift or leak across tests/error boundaries), synchronous with DOM mount/unmount (since `Dialog` returns `null` immediately when `!isOpen`), and zero extra context plumbing in shared code.

### 4.6 Metrics: Interval Distribution via `PageProfile.page_run_every_seconds`
**Decision**: Add `optional double page_run_every_seconds` to `PageProfile.proto` and `MetricsEvent.proto`, populated from `SharedRunState` when `ctx.gather_usage_stats` is true.
- Existing `@gather_metrics("set_page_config")` records only arg keyword, type, and `len:`/`val:<bool>` — it does not record numeric/string/timedelta duration values.
- Recording the already-validated float seconds on `PageProfile` avoids adding command-specific parsing or PII risk to `_get_arg_metadata`, records the effective resolved interval (respecting multiple `set_page_config` calls), remains strictly anonymous (pure duration), respects `browser.gatherUsageStats`, and requires zero changes to `MetricsManager.ts` (which spreads `PageProfile` into `MetricsEvent`).

---

## 5. Step-by-Step Implementation Order

1. **Protobufs**:
   - Edit `PageConfig.proto`, `PageProfile.proto`, and `MetricsEvent.proto`.
   - Run `make protobuf`.
2. **Backend**:
   - Update `lib/streamlit/runtime/scriptrunner_utils/shared_run_state.py` (`page_run_every_seconds` getter/setter/reset).
   - Update `lib/streamlit/runtime/metrics_util.py` (`create_page_profile_message`).
   - Update `lib/streamlit/commands/page_config.py` (sentinel, `_resolve_run_every`, `set_page_config` param + proto + telemetry + docstring).
3. **Backend & Typing Tests**:
   - Add unit tests in `lib/tests/streamlit/commands/page_config_test.py` and `lib/tests/streamlit/runtime/metrics_util_test.py`.
   - Add typing assertions in `lib/tests/streamlit/typing/set_page_config_types.py`.
   - Run `uv run pytest lib/tests/streamlit/commands/page_config_test.py lib/tests/streamlit/runtime/metrics_util_test.py` and `make python-types`.
4. **Frontend**:
   - Update `frontend/lib/src/components/elements/Dialog/Dialog.tsx` and `frontend/lib/src/index.ts`.
   - Update `frontend/app/src/App.tsx`.
5. **Frontend Unit Tests**:
   - Update `frontend/lib/src/components/elements/Dialog/Dialog.test.tsx`, `frontend/app/src/App.test.tsx`, and `frontend/app/src/MetricsManager.test.ts`.
   - Run Vitest on the modified test files + `make frontend-types` + `make frontend-lint` + `make frontend-knip`.
6. **Docs & Embedded Skills**:
   - Update `.claude/skills/understanding-streamlit-architecture/references/telemetry.md`.
   - Update `lib/streamlit/.agents/skills/developing-with-streamlit/references/third-party-components.md` and `references/best-practices.md`.
7. **E2E Tests**:
   - Build frontend (`make frontend-fast`).
   - Add `e2e_playwright/st_set_page_config_run_every.py` and `e2e_playwright/st_set_page_config_run_every_test.py`.
   - Run `make run-e2e-test e2e_playwright/st_set_page_config_run_every_test.py` (and `e2e_playwright/st_set_page_config_test.py` to verify no regressions).
8. **Final Verification**:
   - Run `make autofix` and `make check`.

---

## 6. Test Strategy

- **Python Unit Tests (`page_config_test.py`, `metrics_util_test.py`)**:
  - Omitted `run_every` leaves proto field unset; `run_every=None` sets `run_every == 0.0`; `int`, `float`, `timedelta`, and Pandas `Timedelta` strings convert to exact seconds (including boundary `1`, `1.0`, `"1s"`, `timedelta(seconds=1)`).
  - Rejection of `< 1s` (`0`, `-5`, `0.5`, `"500ms"`, `timedelta(milliseconds=999)`), non-finite floats (`nan`, `inf`, `-inf`), invalid strings (`""`, `"abc"`, `"NaT"`), invalid types (`True`, `False`, `[5]`), and positional 6th argument (`TypeError`).
  - `SharedRunState.page_run_every_seconds` and `create_page_profile_message` coverage across additive calls, explicit disable, and `gather_usage_stats=False`.
- **Python Typing Tests (`set_page_config_types.py`)**:
  - Valid `run_every` types (`int`, `float`, `timedelta`, `str`, `None`, omitted) checked under both `mypy` and `ty`; invalid positional call and invalid argument type rejected.
- **Frontend Unit Tests (`Dialog.test.tsx`, `App.test.tsx`, `MetricsManager.test.ts`)**:
  - `hasOpenUserDialog()` tracks open/dismiss/unmount lifecycle of `Dialog`.
  - `App` page auto-rerun lifecycle with Vitest fake timers: arms on `FINISHED_SUCCESSFULLY` (not mid-run), triggers full-page rerun (`fragmentId: undefined, isAutoRerun: true`), handles additive/overriding/disabling `pageConfigChanged` messages, clears on full `NewSession` and `onPageChange`, survives fragment-only reruns without resetting, updates if fragment calls `set_page_config(run_every=...)`, skips ticks while an `st.dialog` is open (dismissible and non-dismissible) and resumes after close, does not pause for app-chrome dialogs (*About*), skips ticks when disconnected, ignores `FINISHED_WITH_COMPILE_ERROR` / `FINISHED_EARLY_FOR_RERUN` / stale `FINISHED_SUCCESSFULLY`, and cleans up on unmount.
  - `MetricsManager.buildEventProto` forwards `pageRunEverySeconds` when set and omits it when unset.
- **Playwright E2E Tests (`st_set_page_config_run_every_test.py`)**:
  - Scenario 1: Enable auto-rerun, observe automatic full-page counter increments, verify a subsequent chrome-only `set_page_config(page_title=...)` preserves auto-rerun, change interval, disable via `run_every=None` and assert counter stops incrementing.
  - Scenario 2: Coexistence with `@st.fragment(run_every=...)` — both fragment and full-page counters advance independently, and fragment interaction does not cancel page auto-rerun.
  - Scenario 3: Open an `st.dialog` and assert page auto-rerun counter pauses while open, then close dialog and assert counter resumes; open *About* app-chrome dialog and assert auto-rerun continues ticking.
  - Scenario 4: Multipage navigation (`st.navigation` / `st.switch_page`) from an auto-refreshing page to a static page stops auto-reruns on the destination page.
