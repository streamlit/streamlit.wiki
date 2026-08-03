# Tech debt tasks

A running backlog of refactorings and code/infra improvements for the
`streamlit/streamlit` repo that are **not** tracked as GitHub issues. This is a
lightweight, agent-maintained list meant to capture "we should clean this up
later" items discovered while working on unrelated changes, so they are not lost.

## Scope

- **In scope:** internal refactorings, tooling/config cleanups, developer-experience
  and CI/infra improvements, and deliberate loose-ends left behind by a PR
  (e.g. a workaround with a follow-up).
- **Out of scope:** user-facing bugs and feature requests (track those as GitHub
  issues), and anything already covered by an existing issue or PR (link to it
  instead of duplicating here).

If an item grows large enough to warrant its own tracking, promote it to a GitHub
issue and replace the entry here with a link.

## How to use this document

1. Add new items to the **Task index** table with the next free ID (`TD-NNN`).
2. Add a matching detail section under [Tasks](#tasks) using the same ID/title.
3. Keep the table's **Status** and **Complexity** in sync with the detail section.
4. When an item is implemented, keep the row (strike it through) for history and
   set its status to `Implemented` with a link to the PR.

### Status values

- **Not started:** identified, not yet worked on.
- **In progress:** actively being worked on (link the PR/branch).
- **Implemented:** shipped (link the PR); row kept for history.
- **Won't do:** intentionally declined or made obsolete (note why).

### Complexity (1-5)

- **1:** trivial, localized change (single file or config).
- **2:** small multi-file change with a known solution.
- **3:** moderate refactor or broad triage across many files.
- **4:** cross-cutting refactor touching multiple subsystems.
- **5:** architectural work or a large migration.

## Task index

| ID | Task | Area | Complexity | Status |
|---|---|---|:---:|---|
| [TD-001](#td-001-enable-ty-type-checking-for-first-party-streamlit-code) | Enable `ty` type checking for first-party `streamlit` code | Tooling / Types | 3 | Not started |
| [TD-002](#td-002-replace-the-unmaintained-toml-dependency) | Replace the unmaintained `toml` dependency | Dependencies | 2 | Not started |
| [TD-003](#td-003-route-snow-and-balloons-outside-persistent-delta-tree-slots) | Route `st.snow` and `st.balloons` outside persistent delta-tree slots | Rendering | 3 | Not started |
| [TD-004](#td-004-consolidate-frontend-file-upload-orchestration) | Consolidate frontend file-upload orchestration | Frontend / Uploads | 3 | Not started |
| [TD-005](#td-005-migrate-the-frontend-app-orchestrator-to-a-functional-component) | Migrate the frontend `App` orchestrator to a functional component | Frontend / Architecture | 5 | Not started |
| [TD-006](#td-006-add-native-windows-testing-to-ci) | Add native Windows testing to CI | CI / Cross-platform | 3 | Not started |
| [TD-007](#td-007-standardize-frontend-icons-on-dynamic-material-icons) | Standardize frontend icons on dynamic Material icons | Frontend / UI | 3 | Not started |

## Tasks

### TD-001: Enable `ty` type checking for first-party `streamlit` code

**Area:** Tooling / Types &nbsp;·&nbsp; **Complexity:** 3 &nbsp;·&nbsp; **Status:** Not started

#### Summary

The `ty` type checker is currently configured to treat **all** first-party
`streamlit.*` imports as `Any`, so `ty` does not type-check our own API surface
across modules. It only validates each file's stdlib/third-party/local usage.
`mypy` still fully resolves and checks first-party types, so overall coverage is
not reduced today — but `ty` provides no value on our own code, and we would like
it to.

#### Background

`ty` is configured in the root `pyproject.toml` under `[tool.ty.*]`. Two settings
are relevant:

```toml
[tool.ty.environment]
root = ["./lib"]

[tool.ty.analysis]
replace-imports-with-any = ["streamlit.**"]
```

- `root = ["./lib"]` makes files resolve under their true dotted paths
  (e.g. `streamlit.typing`). This is required because `lib/streamlit/typing.py`
  otherwise resolves as the top-level stdlib `typing` module and shadows it,
  which corrupts stdlib type resolution and makes `ty` panic. See
  [astral-sh/ty#2443](https://github.com/astral-sh/ty/issues/2443). This was
  introduced alongside the public `streamlit.typing` namespace in
  [PR #16295](https://github.com/streamlit/streamlit/pull/16295).
- `replace-imports-with-any = ["streamlit.**"]` then forces every first-party
  import back to `Any`. This preserves the historical behavior (before the `root`
  change, `streamlit.*` imports were unresolved and silenced) and avoids
  surfacing pre-existing intra-package typing debt that was out of scope for that
  PR. A related `redundant-cast = "ignore"` in `[tool.ty.rules]` exists only
  because casts to these `Any` types otherwise look redundant.

#### Current behavior (verified)

Probing `ty` with the current config confirms:

- First-party misuse is **not** caught (treated as `Any`), e.g.
  `st.this_attribute_does_not_exist()` passes silently.
- stdlib/local errors **are** caught, e.g. `x: int = "str"`
  (`invalid-assignment`) and `"abc".no_such_method()` (`unresolved-attribute`).

#### What needs to be done

1. Drop (or narrow) `replace-imports-with-any = ["streamlit.**"]`. With
   `root = ["./lib"]` already in place, `ty` immediately begins resolving
   first-party types. Consider scoping first (e.g. enable only for a few
   fully-typed subpackages) rather than all-or-nothing.
2. Triage and fix the diagnostics `ty` surfaces. As of 2026-08-03, temporarily
   setting `replace-imports-with-any = []` and running `uv run ty check` yields
   **54 error diagnostics**:

   | Count | Rule |
   |---:|---|
   | 22 | `invalid-method-override` |
   | 17 | `invalid-argument-type` |
   | 9 | `invalid-assignment` |
   | 5 | `unresolved-attribute` |
   | 1 | `unknown-argument` |

   Concentrated in files such as `runtime/caching/cache_data_api.py`,
   `elements/widgets/slider.py`, `runtime/caching/cache_resource_api.py`,
   `elements/lib/options_selector_utils.py`, `elements/lib/js_number.py`, and
   `elements/lib/color_util.py`. Some are genuine gaps; some are `ty`/`mypy`
   inference differences (notably many `invalid-method-override`) that may warrant
   a targeted `# ty: ignore` instead of a code change.
3. Re-enable `redundant-cast` in `[tool.ty.rules]` once first-party types resolve
   to real types (it was only disabled to avoid cast-to-`Any` false positives).
4. Track [astral-sh/ty#2443](https://github.com/astral-sh/ty/issues/2443); the
   `typing.py` shadowing bug is the underlying reason the loose config exists.

#### References

- [PR #16295](https://github.com/streamlit/streamlit/pull/16295) — introduced the
  `streamlit.typing` namespace and the current `ty` config.
- [astral-sh/ty#2443](https://github.com/astral-sh/ty/issues/2443) — first-party
  `typing.py` shadows the stdlib module.

### TD-002: Replace the unmaintained `toml` dependency

**Area:** Dependencies &nbsp;·&nbsp; **Complexity:** 2 &nbsp;·&nbsp; **Status:** Not started

#### Summary

Streamlit depends on the unmaintained `toml` package to read and write TOML.
Once Python 3.10 reaches end of life and Streamlit's minimum supported Python
version is raised to 3.11, replace it with the standard-library `tomllib` module
where possible and remove the runtime dependency.

#### Background

Python 3.11 added `tomllib` for parsing TOML. Most current `toml` usage in
Streamlit only reads configuration, secrets, or component metadata and can move
to `tomllib`. However, `tomllib` does not write TOML, while
`runtime/credentials.py` currently uses `toml.dump`, and `config_util.py` uses
`toml.dumps` to format values. Those call sites need either a maintained TOML
writer or a narrower replacement before the dependency can be removed.

The published dependency is declared in `lib/pyproject.toml` with an existing
note to remove it after Python 3.10 support ends. The development environment
also includes `types-toml`, and the minimum-constraints fixture pins `toml`.

#### What needs to be done

1. After raising the minimum supported Python version to 3.11, migrate TOML
   parsing in `config.py`, `config_util.py`, `runtime/secrets.py`,
   `runtime/credentials.py`, and `components/v2/manifest_scanner.py` to
   `tomllib`.
2. Replace the remaining serialization calls with a maintained TOML writer or
   a small purpose-built serializer where the supported output shape is narrow.
   Preserve current formatting and error-handling behavior.
3. Update affected tests and mocks, including decode-error expectations and
   binary file handling required by `tomllib.load`.
4. Remove `toml` from `lib/pyproject.toml`, remove `types-toml` from the
   development dependencies, update `scripts/assets/min-constraints-gen.txt`,
   and regenerate `uv.lock` with `uv lock`.
5. Verify config files, secrets, credentials, and component manifests continue
   to parse consistently, especially around TOML types and invalid input.

### TD-003: Route `st.snow` and `st.balloons` outside persistent delta-tree slots

**Area:** Rendering &nbsp;·&nbsp; **Complexity:** 3 &nbsp;·&nbsp; **Status:** Not started

#### Summary

Refactor `st.snow` and `st.balloons` to use a dedicated event container or emit
them as transient elements. These viewport-level, one-shot effects should not
occupy and overwrite a persistent delta-tree slot during a rerun.

#### Background

Although the frontend renders snow and balloons through a portal, the backend
currently sends them as ordinary `new_element` deltas with
`has_one_shot_effect=True`. They therefore consume the current cursor position
like normal layout elements. When an effect is emitted only in one rerun, it can
temporarily replace another node at the same delta path and cause incorrect or
unstable rendering as subsequent deltas reconcile that slot.

The one-shot flag prevents frontend payload reuse so the animation runs again,
but it does not change the element's delta-tree placement or lifetime. These
effects are events rather than persistent page content and should be modeled as
such.

#### What needs to be done

1. Decide on the event model: route both commands through a dedicated event
   container that does not participate in normal layout indexing, or adapt them
   to the existing `new_transient` mechanism.
2. Update the backend enqueue path in `elements/snow.py` and
   `elements/balloons.py` so invoking either command does not consume or
   overwrite a persistent delta-tree slot.
3. Update the frontend lifecycle as needed so every invocation still starts a
   fresh animation, multiple effects are handled predictably, and completed
   effects do not leave stale render-tree nodes.
4. Add render-tree and end-to-end regression coverage for conditional calls and
   consecutive reruns. Verify that elements before and after the effect retain
   stable delta paths and remain visible when the effect appears or disappears.
5. Confirm behavior in full-app and fragment reruns, including calls made from
   widget-triggered code paths.

### TD-004: Consolidate frontend file-upload orchestration

**Area:** Frontend / Uploads &nbsp;·&nbsp; **Complexity:** 3 &nbsp;·&nbsp; **Status:** Not started

#### Summary

Consolidate the common frontend file-upload lifecycle used by `audio_input`,
`camera_input`, `chat_input`, and `file_uploader`. Keep each widget's capture and
presentation behavior separate, but share URL acquisition and validation,
transport, cancellation, error normalization, server cleanup, and widget-state
conversion.

#### Background

All four widgets use `FileUploadClient`, but the orchestration above that client
is fragmented:

- `audio_input` is the only consumer of the generic-looking
  `util/uploadFiles.ts` helper.
- `camera_input` and `file_uploader` independently implement nearly identical
  `UploadFileInfo` state machines.
- `chat_input` has its own callback-driven upload handler for attachments and a
  second, manual fetch/upload path for recorded audio.
- Conversion between `UploadFileInfo` and `FileUploaderState` is repeated in
  `camera_input`, `chat_input`, and `file_uploader`.
- Generic accept and input-configuration helpers live under individual widget
  directories and are imported across widget boundaries.

This duplication has already produced behavioral inconsistencies. In
particular, `audio_input` directly replaces the global set of forms with uploads
in progress even though `FileUploadClient` maintains that set with reference
counts; concurrent uploads in another form can therefore be hidden. The shared
helper also validates missing upload URLs, while camera, chat, and file uploader
assume that every requested file has a complete URL response. A partial response
can leave inconsistent local state or mark files incorrectly.

#### What needs to be done

1. Split the current upload helper into a transport-focused API that requests
   upload URLs, validates response cardinality and required fields, uploads files
   in stable input order, and returns normalized per-file success or failure
   results. It should not directly replace widget state.
2. Use one shared widget identity type with an optional form ID. Move pending
   form tracking behind a reference-counted API that covers the required request
   lifecycle; widgets must not replace the aggregate set directly.
3. Extract shared `UploadFileInfo` operations where they have identical
   semantics: initial-state restoration, `FileUploaderState` serialization,
   progress updates, abort-error detection, cancellation, and deletion. Avoid a
   single oversized hook that couples widget-specific UI behavior.
4. Move generic accept, manual-validation, rejection, and directory-input
   helpers into a shared upload or `FileHelper` module. Remove cross-widget
   imports such as `chat_input` importing from the `FileUploader` directory.
5. Migrate attachment uploads, camera captures, standalone audio recordings,
   and chat audio recordings to the shared layers while preserving their
   distinct retry, progress, preview, submission, and form-clear behavior.
6. Add regression tests for incomplete or partial URL responses, mixed upload
   outcomes, stable result ordering, concurrent uploads in multiple forms,
   cancellation races, unmount cleanup, progress updates, and server deletion.

### TD-005: Migrate the frontend `App` orchestrator to a functional component

**Area:** Frontend / Architecture &nbsp;·&nbsp; **Complexity:** 5 &nbsp;·&nbsp; **Status:** Not started

#### Summary

Incrementally refactor `frontend/app/src/App.tsx` from a `PureComponent` class
into a functional component built from focused hooks, reducers, and controller
modules. Preserve behavior throughout the migration and avoid replacing the
class with a single monolithic function containing the same responsibilities.

#### Feasibility and rationale

The migration is feasible and worthwhile, but it is a large architectural
change rather than a mechanical syntax conversion. `App.tsx` is currently about
2,800 lines, has roughly 90 methods and 50 `setState` call sites, and owns the
lifetimes of the connection, session, widget, upload, host-communication,
navigation, metrics, and backend-operation services. It also coordinates
forward-message dispatch, the immutable `AppRoot`, script-run state, dialogs,
themes, timers, browser history, iframe behavior, and global debug callbacks.

Several properties make an incremental conversion practical:

- The imperative services are already separate classes and can be held behind
  stable refs or a small service-container hook.
- Render-tree updates are immutable, which maps naturally to reducer actions.
- The existing `App.test.tsx` suite provides broad behavior-level coverage and
  generally interacts through rendered UI and mocked collaborators rather than
  relying on the class instance.
- Existing comments identify class-specific workarounds that could become
  effects, including post-commit widget-state cleanup and polling that cannot
  currently use hooks.

A one-shot rewrite would create substantial regression and review risk while
likely producing an equally large functional component. The work should first
separate state transitions, service lifetimes, and message-handling domains,
then convert the remaining render shell.

#### What needs to be done

1. Add or strengthen characterization tests for initialization, forward-message
   handling, reruns and fragments, reconnection, multipage navigation, query
   parameters, dialogs, themes, auto-rerun timers, forms, and teardown before
   changing component structure.
2. Extract pure state transitions from message handlers into reducer actions or
   narrowly scoped update functions. Keep `AppRoot` updates atomic and preserve
   the ordering of post-commit work such as inactive widget-state cleanup.
3. Introduce an explicitly owned service layer for `SessionInfo`,
   `ConnectionManager`, `WidgetStateManager`, `HostCommunicationManager`,
   `FileUploadClient`, navigation, metrics, and backend operations. Guarantee
   stable identities across renders and deterministic cleanup on unmount and
   React development-mode remounts.
4. Split coherent orchestration domains out of `App.tsx`, such as connection and
   session lifecycle, forward-message dispatch, navigation, host communication,
   auto-rerun timers, dialogs, and global debug integration. Prefer testable
   controller modules when behavior is primarily imperative and hooks when it
   synchronizes with React state or browser APIs.
5. Replace `componentDidMount`, `componentDidUpdate`, and
   `componentWillUnmount` with focused effects. Each effect should own one
   external synchronization concern and clean up listeners, connections,
   intervals, timeouts, body classes, and global callbacks where applicable.
6. Convert the remaining `App` render shell to a functional component. Preserve
   the current screencast and viewport wrappers initially, and use stable
   callbacks, memoized context values, and profiling to retain the render
   characteristics currently provided by `PureComponent`.
7. Land the migration in independently reviewable stages that keep tests green;
   avoid mixing unrelated UI or protocol behavior changes into the conversion.
8. Run the complete frontend checks and targeted app E2E coverage. Because this
   component controls WebSocket/session behavior, routing, host `postMessage`
   integration, iframe sizing, cross-origin configuration, and client storage,
   add or run external-host coverage for reconnect/session continuity and an
   embedded app's initialization, navigation, and host communication.

### TD-006: Add native Windows testing to CI

**Area:** CI / Cross-platform &nbsp;·&nbsp; **Complexity:** 3 &nbsp;·&nbsp; **Status:** Not started

#### Summary

Add a bounded CI lane that runs Streamlit tests on a native Windows runner.
Start with Python unit and smoke coverage on one supported Python version, then
expand the scope or add a small end-to-end subset if the additional signal
justifies its runtime and maintenance cost.

#### Background

The current Python unit, integration, CLI, frontend, and Playwright workflows
all run on Ubuntu. Streamlit nevertheless contains Windows-specific behavior
for paths and filenames, subprocesses and signals, credentials, file watching,
runtime scheduling, and optional dependencies. Many tests exercise those
branches by patching `IS_WINDOWS`, `os.name`, or `sys.platform` on Linux. Those
mocks are useful, but they cannot validate native filesystem semantics, process
behavior, dependency installation, or watcher backends.

The existing `make_init` action is not directly portable to Windows: it uses
Bash and Unix virtualenv paths, downloads a Linux `protoc` archive, and installs
it through `/usr/local` and `sudo`. A Windows lane therefore needs a deliberately
small platform-compatible setup rather than changing the runner label on an
existing job. The full Playwright suite also spans three browsers on a large
Linux runner, so duplicating that entire matrix on Windows would be expensive
and should not be the starting point.

#### What needs to be done

1. Add a `windows-latest` job using one supported Python version, initially the
   maximum supported version to keep the matrix small. Decide whether it should
   gate every pull request, run only when relevant backend files change, or run
   nightly until it is stable enough to become required.
2. Create a Windows-compatible bootstrap path that installs Python and locked
   dependencies with `uv`, obtains the correct `protoc` binary, and avoids
   initializing or building the frontend unless the selected tests require it.
   Share platform-neutral setup with existing actions without hiding
   OS-specific commands behind fragile shell assumptions.
3. Run a representative native test set covering environment detection, path
   and filename handling, config and credentials, CLI startup, runtime and
   signal behavior, file watching, and package imports. Include a CLI/server
   smoke test, and expand toward the full Python unit suite if its duration and
   reliability are acceptable.
4. Triage failures as either real Windows defects, invalid Unix assumptions in
   tests, unavailable optional dependencies, or intentional platform
   differences. Keep narrowly documented skips only where behavior truly cannot
   or should not run on Windows.
5. After the unit lane is stable, evaluate a small Chromium Playwright subset
   for OS-sensitive end-to-end behavior such as server startup, file watching,
   uploads, and reruns. Do not duplicate the complete three-browser E2E matrix
   unless the failures it catches justify the added CI cost.
6. Track duration, cache effectiveness, and flakiness before making the Windows
   job required. Ensure failures retain useful logs and test artifacts so they
   can be diagnosed without access to a Windows development machine.

### TD-007: Standardize frontend icons on dynamic Material icons

**Area:** Frontend / UI &nbsp;·&nbsp; **Complexity:** 3 &nbsp;·&nbsp; **Status:** Not started

#### Summary

Migrate frontend icons imported from `@emotion-icons/*` to the existing
`DynamicIcon` implementation backed by the bundled Material Symbols font. Use a
single icon-rendering path for Streamlit-owned UI and remove the Emotion icon
packages once all consumers and component-typed icon APIs have been converted.

#### Background

Frontend icon rendering is currently mixed. `DynamicIcon` already renders
Material icon tokens such as `:material/settings:` through the locally bundled
Material Symbols Rounded font, but 32 non-test source files still import SVG
components from `@emotion-icons/material-outlined`,
`@emotion-icons/material-rounded`, or `@emotion-icons/open-iconic`. Three test
files also import those components, and the shared `Icon` wrapper and several
shared internal types depend on `@emotion-icons/emotion-icon`.

The four `@emotion-icons/*` packages are declared in both `frontend/app` and
`frontend/lib`. Retaining both paths increases dependency and API surface and
produces subtle differences in icon family, sizing, alignment, color, and
rendering behavior. Some migrations are more than JSX substitutions: toolbar
actions, connection-state UI, metric directions, audio controls, and uploaded
file helpers currently pass or return `EmotionIcon` component types. The status
widget also rotates through a set of imported icon components as an animation.

This task concerns the `@emotion-icons/*` icon packages only. It does not imply
removing Emotion's CSS-in-JS packages (`@emotion/react`, `@emotion/styled`, and
related styling dependencies).

#### What needs to be done

1. Inventory every imported glyph and map it to a semantic Material Symbols
   token. Select equivalents based on meaning and context rather than assuming
   identical names, especially for Open Iconic glyphs and differences between
   outlined, rounded, and filled variants.
2. Replace component-typed icon APIs with token-based APIs. This includes
   `ToolbarAction`, connection-state metadata, metric delta direction, audio
   action metadata, and `getFileTypeIcon`. Introduce a narrow icon-token type or
   helper where it improves correctness without preventing dynamic icon values.
3. Render migrated icons through `DynamicIcon`. Extend its supported layout
   props or add focused wrappers where existing call sites require margin,
   padding, custom sizing, or animation; avoid recreating a parallel generic
   icon component. Preserve button labels, tooltips, test IDs, decorative
   `aria-hidden` behavior, and color inheritance.
4. Adapt special cases such as the rotating status-widget animation, uploaded
   file-type selection, data-grid cell renderers, Base Web overrides, and icons
   used in canvas or third-party component APIs. Keep non-font assets such as
   the New Year's status animation where they serve a distinct purpose.
5. Remove the Emotion-SVG-only portion of the shared `Icon` abstraction. Move
   `EmojiIcon` if it is still needed by `DynamicIcon`, then remove all four
   `@emotion-icons/*` dependencies from `frontend/app/package.json` and
   `frontend/lib/package.json` and update `frontend/yarn.lock`.
6. Update unit tests to assert icon tokens and rendered Material icons rather
   than imported component identity. Review affected visual snapshots and run
   targeted E2E coverage for widgets, chart toolbars, navigation, status UI,
   uploads, and other icon-dense surfaces to catch changes in glyph choice,
   alignment, clipping, or spacing.
7. Add a lint restriction or dependency check preventing new
   `@emotion-icons/*` imports so the frontend does not drift back to mixed icon
   systems.
