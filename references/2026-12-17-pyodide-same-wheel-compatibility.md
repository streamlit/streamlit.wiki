# Running the official Streamlit wheel in Pyodide (WebAssembly)

What it would take for the **unmodified `streamlit` wheel from PyPI** to install and
run inside Pyodide, so that browser hosts such as
[stlite](https://github.com/whitphx/stlite) no longer need a forked Streamlit. The
fork changes are the reference point: what each patch does, which are still needed on
`develop`, how each could be upstreamed, and what `develop` added since the fork
that breaks again.

> Agent-generated research (2026-12-17), not human-reviewed. Based on reading the
> code, Pyodide's source and lock files, and PyPI metadata. A no-threads simulation
> was run on CPython. **Nothing was run inside Pyodide.** Treat it as a planning
> aid. Claims that still need a check in a real Pyodide runtime are flagged.

**Baseline**

- Streamlit `develop` at `1a87e70416` (after the `1.68.0` release). All
  `lib/...:line` and `frontend/...:line` references point to this commit.
- stlite fork branch [`whitphx/streamlit:stlite-1.65.0-5`](https://github.com/streamlit/streamlit/compare/develop...whitphx:streamlit:stlite-1.65.0-5),
  merge base `0db4d54bba` (develop around 1.65, 2026-10-02). `develop` is about
  759 commits ahead of it, 317 of them in `lib/streamlit`.
- stlite `main` at `24446791a8` (2026-12-09). Its kernel pins Pyodide `314.0.3`.
  The latest stable Pyodide is `314.0.8`.
- Tracking issue: [#16305 "Make Streamlit Pyodide / WebAssembly compatible"](https://github.com/streamlit/streamlit/issues/16305).
  It names two options: make the `streamlit` package itself compatible, or publish a
  patched second package from CI. This document covers the first.

---

## 1. Summary

- **Install.** Today `micropip.install("streamlit")` fails for **one** reason:
  `watchdog` has no Pyodide-compatible wheel. On `develop` it is required on every
  platform (`lib/pyproject.toml:110`). In 1.68.0 its marker,
  `platform_system != "Darwin"`, also evaluates to true on Pyodide. A
  `; sys_platform != "emscripten"` marker fixes the default install. Every other
  required dependency either ships in Pyodide 314 at a version inside Streamlit's
  range or exists as a pure-Python wheel on PyPI.
- **Run.** The real work is the execution model. The script runs on a
  `threading.Thread` (`lib/streamlit/runtime/scriptrunner/script_runner.py:362`),
  and Pyodide can't start threads.
  - Making it run means three linked changes:
    - run the script as an asyncio task on the host's event loop;
    - keep the `ScriptRunContext` in a `ContextVar` instead of a thread attribute;
    - stop creating and installing extra event loops.
  - About ten smaller thread or loop users need capability gates: the spinner, the
    polling watcher, the secrets watcher, parallel fragments, the manifest scan,
    `write_stream` with async generators, and others. Most of these patches already
    exist in the fork and can be upstreamed nearly unchanged.
- **The central decision** is how a script that runs on the only thread can wait
  (`time.sleep`, `asyncio.run`, streaming, top-level `await`):
  - **Option C (JSPI).** Keep the script runner synchronous and rely on Pyodide's
    JSPI-based stack switching (`pyodide.ffi.run_sync`).
    - This needs only a small upstream change, and the CPython server path stays
      the same.
    - Every modern browser engine now ships JSPI: Chrome/Edge 137+, Firefox 153+,
      Safari 27+.
    - Older browsers fall back to "blocking but correct" behavior.
  - **Option A (async core).** Make the script runner async throughout, as the fork
    does, and keep stlite's source rewriter (`codemod.py`).
    - This works on every browser.
    - It touches the hottest code in the runtime and adds a permanent maintenance
      cost.
  - **Recommendation:** build the shared prerequisites first, then choose C, and
    keep A only if non-JSPI browsers must get full behavior.
- **Frontend.** stlite drives Streamlit's own Starlette ASGI app inside the worker,
  so every backend route already exists. The frontend only needs a different way to
  reach them.
  - Today the fork adds "if kernel" branches in about ten places and clones the
    connection manager.
  - Upstream would need:
    1. an injectable transport (`fetch` plus a WebSocket factory);
    2. one opt-in resolver that turns backend URLs into blob URLs;
    3. a published mount API built from the same version as the wheel.
- **Packaging decision.** Of the wheel's 11.3 MB, 9.2 MB is the bundled frontend
  (`streamlit/static`, 25.6 MB unpacked). A browser host never serves it, but with
  the same wheel it is downloaded and unpacked into wasm memory. Options are in
  [§4.4](#44-wheel-size-the-bundled-frontend).
- **Keeping it working** needs CI that exercises the gated code paths, because
  normal CPython CI never reaches them.
  - **Cheap:** a no-threads simulation fixture on CPython.
  - **Real:** an install-and-run smoke test in Pyodide under Node.
  - **Frontend:** a "loopback transport" e2e subset.

---

## 2. Target: what "same wheel" means

| Level | Meaning | What's needed |
| --- | --- | --- |
| **L0 – installs** | `await micropip.install("streamlit")` resolves on the current Pyodide | Dependency markers ([§4](#4-packaging-installing-the-wheel)) |
| **L1 – runs** | A host can start an app from the PyPI wheel using only public APIs, with no fork and no monkeypatches of Streamlit internals | Threadless execution, ContextVar ctx, gates, embedding API ([§5](#5-python-runtime-changes)) |
| **L2 – feature parity** | Spinners, caching, fragments, `write_stream`, secrets, components v2, multipage, and file watching behave as on the server, with documented exceptions | Remaining gates ([§5.2](#52-blockers-for-common-features)) and the JSPI decision ([§5.4](#54-the-hard-part-how-the-script-waits)) |
| **L3 – upstream frontend** | The host uses Streamlit's published frontend at the same version, plugging in its transport | Transport, resolver, and mount API ([§6](#6-frontend-changes)) |

Things that stay host code at every level: loading Pyodide, micropip orchestration,
file systems (MEMFS, IDBFS, NODEFS), the JS↔ASGI bridge, editor APIs, and patches
for third-party packages (anyio, `pyodide_http`). This is the same split that
Shiny, Gradio-Lite, and marimo use ([§8](#8-prior-art)).

---

## 3. Background

### 3.1 Pyodide constraints that matter

| Area | Behavior on Pyodide 314 | Consequence for Streamlit |
| --- | --- | --- |
| Threads | No pthreads in the main distribution. `Thread.start()` raises `RuntimeError: can't start new thread`. `ThreadPoolExecutor.submit()` fails. `loop.run_in_executor` / `asyncio.to_thread` run the function **inline**. anyio's `to_thread` starts its own threads and fails. Only an unmerged pthreads prototype exists ([pyodide#6284](https://github.com/pyodide/pyodide/issues/6284)). | Every thread start needs a gate. `asyncio.to_thread` users work, but block the loop while they run. |
| Event loop | One browser-driven `WebLoop`. `is_running()` is always `True`; `close()`, `stop()`, and `run_forever()` do nothing. `asyncio.new_event_loop()` becomes the registered running loop, which strands tasks on the worker's loop (fixed in 314.0.8). | No per-session loops, no `set_event_loop`, no closing loops. |
| Blocking | `time.sleep`, `asyncio.run`, and `run_until_complete` block only through JSPI `run_sync`, and only when Python was entered from an async path (`can_run_sync()`). Otherwise `time.sleep` busy-waits and `asyncio.run` raises. | See [§5.4](#54-the-hard-part-how-the-script-waits). |
| JSPI support | `WebAssembly.Suspending` ships in Chrome/Edge 137, Firefox 153, and Safari 27 ([MDN BCD](https://github.com/mdn/browser-compat-data/blob/main/webassembly/api/Suspending.json), checked 2026-12-17). Pyodide [#6572](https://github.com/pyodide/pyodide/pull/6572) says Firefox 160+. Node has it by default from Node 25. 314.0.8 disabled stack switching on iOS 18.0–18.5. | Option C is viable in current browsers. Older browsers get a fallback. |
| Networking | No sockets in browsers. HTTP works through urllib3 ≥ 2.2 (fetch via `run_sync`, or sync XHR), and therefore through `requests`. `ssl` is a stub module. | The host must call the ASGI app in-process. uvicorn and websockets are never used. |
| Processes | `subprocess` raises `ENOTSUP`. `multiprocessing` imports but doesn't work. | Only CLI paths (git, browser opening) are affected. |
| Filesystem | MEMFS by default, plus IDBFS, NODEFS, and an experimental `mountNativeFS`. | Everything the wheel installs lives in wasm memory. |
| Platform markers | `sys_platform == "emscripten"`, `platform_system == "Emscripten"`, `platform_machine == "wasm32"` (derived from source, not run). | Use `sys_platform != "emscripten"`, as [PEP 783](https://peps.python.org/pep-0783/) recommends. |
| Versions | New CPython-aligned scheme: `314.0.3` means Python 3.14, ABI break 0, patch 3. One ABI break per year, which rebuilds every binary wheel. | Streamlit's caps on binary dependencies must keep admitting what Pyodide bundles ([§4.2](#42-binary-dependencies-the-ongoing-risk)). |

### 3.2 How stlite runs Streamlit today

```
MAIN THREAD (page)                              WEB WORKER (Dedicated, or Shared: one Pyodide, N apps)
StliteKernel ── initData ──────────────────▶   load Pyodide 314.0.3 → env → mount IDBFS/NODEFS → write files
                                               → one micropip.install([fork streamlit.whl, stlite_lib.whl, *reqs])
                                               → patches: anyio inline, create_proxy keeps context, logging, config
                                               → st.App(script) + ASGI lifespan on the WebLoop → Runtime.start()
forked frontend + stlite ConnectionManager
  BackMsg ── websocket:send ───────────────▶   AsgiWebSocketSession → upstream /_stcore/stream → runtime.handle_backmsg
  ForwardMsg ◀── websocket:message ─────────   StarletteSessionClient (ArrayBuffer transferred)
  media / app/static / component / upload ─▶   dispatchHttp + JS cookie jar → upstream Starlette routes
                                       ◀────   {status, headers, body} → blob URL or iframe srcdoc
  host config: passed in as a kernel option (no HTTP)
```

- **No server emulation.** stlite builds the public `st.App`
  (`streamlit.starlette.App`) and calls it as an ASGI app through a JS bridge
  (`packages/kernel/src/asgi-bridge.ts`, `stlite_lib/asgi_app.py`). All routes and
  the `/_stcore/stream` WebSocket handler are upstream code. **The ASGI boundary is
  already a good, stable seam**, so no new "custom transport" API is needed in
  Python.
- **The fork** is 41 commits on top of the merge base. 29 of them touch `lib/`
  (38 files, +975/−406). Measured against `1.65.0` it is about 40 commits, 54
  files, and ~1.2k added lines, excluding the deleted `frontend/yarn.lock`.
- **The glue** (`stlite_lib`, ~2.4k LOC) depends on only a few Streamlit internals
  ([§5.5](#55-embedding-api-for-hosts)). Most fork patches exist because the
  forked script runner runs without threads.
- **Not every patch can be removed.** The fork's `lib/` imports stlite itself:
  `script_cache.py` imports `stlite_lib.codemod`, and `script_runner.py` imports
  `stlite_lib.server.task_context`. Those two need a hook upstream, or a different
  mechanism in the host.
- **Rebase cost is visible.** [stlite#2135](https://github.com/whitphx/stlite/pull/2135)
  (the 1.65 rebase) replayed 35 commits. Its main new conflict was the per-session
  event loop that `develop` introduced.
- **Existing tests.** stlite already runs Streamlit's `e2e_playwright` suite
  against `@stlite/browser` (`packages/browser/upstream-e2e/`,
  [stlite#2144](https://github.com/whitphx/stlite/pull/2144): 321 of 327 passing).

---

## 4. Packaging: installing the wheel

### 4.1 Dependency matrix (`lib/pyproject.toml` on `develop` vs. Pyodide 314.0.3)

micropip evaluates markers with real values. It takes a package from Pyodide's
lock file when the version fits, falls back to PyPI `py3-none-any` or
`pyemscripten` wheels otherwise, never builds sdists, and fails the **whole**
install if a single requirement has no compatible wheel (even with
`keep_going=True`).

| Dependency | On Pyodide 314.0.3 | Action |
| --- | --- | --- |
| **`watchdog>=2.2.0,<8`** (`:110`) | **None.** Not in the lock file. No release ever shipped `py3-none-any`; PyPI has only macOS, manylinux, and Windows wheels. | **Required: add `; sys_platform != "emscripten"`.** Streamlit already falls back to polling without it. |
| `pyarrow` | lock 22.0.0 (no threading, S3, or Flight) | None. Keep the floor at or below the bundled version. |
| `numpy`, `pandas` | lock 2.4.3 / 3.0.2 | None |
| `pillow`, `protobuf` | lock 12.2.0 / 7.34.1 (upb) | None. The `<14` / `<8` caps must follow Pyodide bumps. |
| `altair` (+ jsonschema, rpds-py, narwhals) | lock 6.0.0 | None |
| `click`, `packaging`, `typing-extensions`, `starlette` 1.0, `anyio` 4.13, `requests` 2.33 | lock | None |
| `pydeck`, `uvicorn`, `websockets`, `python-multipart`, `itsdangerous` | pure wheels on PyPI | None. Optionally gate `uvicorn`, `websockets`, and `click` to save downloads. |
| extra `performance`: `httptools`, `uvloop` | none | Add emscripten markers, or `streamlit[all]` fails. |
| extra `snowflake`: connector | none | Out of scope. |
| extras `auth`, `charts`, `sql`, `pdf`, `rich` | installable | None. OIDC needs a real server either way. |

`tornado`, `gitpython`, `tenacity`, `cachetools`, `blinker`, and `toml` are no
longer dependencies. Those removals already shrank the fork's `pyproject.toml`
diff ([2026-07-06 dependency removal doc](2026-07-06-required-dependency-removal-feasibility.md)).

**Stopgap without a Streamlit change:** `micropip.add_mock_package("watchdog", ...)`.
This only works together with `server.fileWatcherType="poll"` or `"none"`.
`_is_watchdog_available()` only checks `import watchdog`, so `"auto"` would pick the
mocked module and fail. The marker is the clean fix.

### 4.2 Binary dependencies: the ongoing risk

PEP 783 was accepted on 2026-04-06, and PyPI has accepted `pyemscripten_*` wheels
since 2026-04-21. Streamlit's binary dependencies still don't publish usable ones:
pyarrow, pillow, and protobuf publish none, numpy only for a release candidate, and
pandas only for an old ABI. So they must come from Pyodide's lock file. If a
Streamlit constraint ever excludes the bundled version (for example a future
`pyarrow>=23` floor while Pyodide ships 22), micropip falls through to PyPI, finds
no wasm wheel, and the install fails. A CI check against the current Pyodide lock
file is the guard ([§7](#7-testing-and-ci)).

### 4.3 Recommended `pyproject.toml` changes

```toml
"watchdog>=2.2.0,<8; sys_platform != 'emscripten'",   # required
# extras
"httptools>=0.6.3; sys_platform != 'emscripten'",
"uvloop>=0.15.2; sys_platform != 'win32' and sys_platform != 'cygwin' and platform_python_implementation != 'PyPy' and sys_platform != 'emscripten'",
# optional, to save downloads in the browser (pure wheels, never imported there):
"uvicorn>=0.30.0,<1; sys_platform != 'emscripten'",
"websockets>=12.0.0,<18; sys_platform != 'emscripten'",
```

`click` can only be gated after the runtime stops importing it
([§5.2](#52-blockers-for-common-features), item 7).

### 4.4 Wheel size: the bundled frontend

The official wheel is 11.3 MB (32.7 MB unpacked). Of that, 9.2 MB (25.6 MB unpacked,
360 files) is `streamlit/static`. A browser host serves its own frontend, so about
78% of the unpacked wheel is dead weight in MEMFS. stlite's wheel also strips
`.pyi` files and is pre-compiled with `pyodide py-compile` to load faster.

| Option | Same wheel? | Trade-off |
| --- | --- | --- |
| Accept the size | Yes | Simplest. Costs a ~9 MB download plus ~26 MB of wasm memory per app, and the wheel isn't pre-compiled. |
| Split the static files into a separate package (`streamlit` depends on `streamlit-static==X; sys_platform != "emscripten"`) | Yes, the `streamlit` wheel itself is slim | Two artifacts per release in exact lockstep. Changes packaging for every user (conda-forge, offline installs, vendoring). |
| A runtime-only twin built from the same source (like marimo's `marimo-base` on PyPI) | Same code, separate artifact | No impact on normal users. Strictly speaking it is not the same wheel, but it is published by Streamlit's CI in lockstep, which is option 2 of #16305 without a fork. |

This is a product and packaging decision. Correctness doesn't depend on it.

---

## 5. Python runtime changes

Findings from an audit of `develop` and a CPython simulation in which
`threading.Thread.start` was patched to raise. The simulation built `st.App`, drove
its ASGI lifespan (the path stlite uses), connected a session, and ran a probe
script.

### 5.1 Blockers for any app

| # | Location (`develop`) | What happens on Pyodide | Fork | Proposed upstream change |
| --- | --- | --- | --- | --- |
| 1 | `ScriptRunner.start()` starts a `threading.Thread` (`runtime/scriptrunner/script_runner.py:362-369`) | `RuntimeError` on the first rerun (confirmed in the simulation) | Asyncio task + async run path + codemod | A threadless execution backend: run the script as a task on the runtime's loop ([§5.4](#54-the-hard-part-how-the-script-waits)) |
| 2 | ScriptRunContext stored as a thread attribute (`scriptrunner_utils/script_run_context.py:456`, `:535-536`) | With one thread, every session, task, and JS callback shares one slot, so a ctx leaks across sessions | ContextVar | Hybrid ContextVar ([§5.6](#56-scriptruncontext-in-a-contextvar)) |
| 3 | `_is_in_script_thread` compares threads (`script_runner.py:497`) | Every caller looks like the script thread | Compares `asyncio.current_task()` | Compare tasks in threadless mode |
| 4 | `AppSession` creates a loop per session (`runtime/app_session.py:232`); `set_event_loop(loop)` / `set_event_loop(None)` around runs (`script_runner.py:513`, `:460`); `_close_script_event_loop` (`app_session.py:100-140`) | A new loop takes over the worker's running loop ("Future attached to a different loop"). `set_event_loop` replaces or drops WebLoop's default. Every close logs a spurious warning. | Gated: reuse the running loop, skip set and close | Same gate, about 15 lines |
| 5 | Installing the wheel | `watchdog` can't be resolved | Dependency commented out | Marker ([§4.3](#43-recommended-pyprojecttoml-changes)) |

### 5.2 Blockers for common features

| # | Feature | Location | What happens | Fork | Proposed change |
| --- | --- | --- | --- | --- | --- |
| 1 | Any app with a `secrets.toml` | `runtime/secrets.py:461-492` hard-codes `watcher_type="poll"` and only catches `StreamlitMaxRetriesError` / `FileNotFoundError` | The `RuntimeError` escapes and **the ASGI app fails on its first request**, even with `server.fileWatcherType="none"` (confirmed) | Indirectly (polling watcher patched) | Honor `fileWatcherType="none"` (also a server bug), and degrade when threads are unavailable |
| 2 | `st.spinner`, **and every `@st.cache_data` / `@st.cache_resource` miss** with the default spinner | `elements/spinner.py:141` (`threading.Timer`); `runtime/caching/cache_utils.py:889, 1092` | `RuntimeError` (confirmed) | Asyncio task + `asyncio.sleep` | `loop.call_later` and cancel it in `finally` |
| 3 | `st.write_stream(async_gen)` | `type_util.py:487-505` creates a new loop and calls `run_until_complete` | Takes over the loop; without JSPI it returns a future instead of a chunk | `write_stream` made `async` (a public API change) | Reuse the running loop with `run_sync(anext(gen))` under JSPI, and raise a clear error otherwise |
| 4 | `@st.fragment(parallel=True)` | `runtime/fragment.py:833`, `runtime/parallel_coordinator.py:96, 151` | `RuntimeError` after the container was allocated, which leaves an empty container (confirmed) | Runs inline on emscripten | Check thread availability before dispatching (fork patch upstreamable) |
| 5 | runOnSave and file watching | `watcher/polling_path_watcher.py:41, 88-93` | A warning with a traceback per watched module; no reruns on save | Asyncio polling task | Loop-based polling (`call_later`) |
| 6 | Packaged components v2 | `components/v2/manifest_scanner.py:592-616` always uses a `ThreadPoolExecutor`, because `streamlit` itself counts as a candidate | Caught at `component_manager.py:379`; **packaged v2 components are never registered** | Sequential on emscripten | Scan sequentially without threads (fork patch upstreamable) |
| 7 | Runtime without `click` | `config.py:3182` imports click on **every** config parse (new since the fork, #18176); `web/bootstrap.py:25` (imported by the ASGI lifespan); `runtime/backend_operation_handler.py:27` | Fine with the official wheel (click installs), but it breaks stlite's click-less build after a rebase and blocks gating click | Only `backend_operation_handler` is lazy | Lazy imports at all three sites |
| 8 | Reboot, or a second `App` in one interpreter | `runtime/runtime.py:204` raises "Runtime instance already exists!"; `_instance` is only reset by AppTest (`testing/v1/app_test.py:760`) | stlite reboot (editor, sharing) and SharedWorker mode fail | `runtime_contextvar` | Clear `_instance` when the runtime stops. A ContextVar override for multiple apps is optional ([§5.7](#57-multiple-runtimes-in-one-interpreter)) |

### 5.3 Nice to have

- **Sleeps that only block:** `st.switch_page(query_params=...)` sleeps
  (`commands/execution_control.py:524`) so a flush can deliver the params first;
  with one thread no flush runs during the sleep, so the safeguard does nothing.
  `st.status` sleeps 50 ms on enter and exit (`elements/lib/mutable_status_container.py:139, 259`).
  Skip both in threadless mode.
- **Skills nudge:** it probes PATH and HOME on every new session unless
  `server.headless` is set (`app_session.py:1285-1342`). Return a suppression
  reason on emscripten (stlite doesn't set `headless`).
- **Plotly theme:** configured at import whenever plotly is installed
  (`elements/plotly_chart.py:77`). Configure it on first use instead, which also
  helps CPython import time.
- **Agent API:** `_script_ctx` writes the ctx as a thread attribute inside
  `asyncio.to_thread` workers (`runtime/agent/interaction.py:1068-1086`). On
  Pyodide those run inline on the only thread. It should bind the ContextVar
  instead ([§5.6](#56-scriptruncontext-in-a-contextvar)).
- **AppTest:** thread plus busy-wait (`testing/v1/local_script_runner.py:86, 189, 302`).
  Document it as unsupported on emscripten.
- **Theme base URL:** a `theme.base` URL is fetched with `urllib`
  (`config_util.py:645`), which needs urllib3/fetch support. Document it.

**Already fine:**

- `import streamlit` starts no thread, installs no signal handler, and makes no
  network call. Its eager third-party imports are anyio, click, protobuf,
  packaging, python-multipart, starlette, and typing-extensions.
- `asyncio.to_thread` users run inline and work: lazy dataframe chunks, deferred
  downloads, agent routes.
- Background cache refresh already catches "can't start new thread" and falls
  back to a foreground refresh (`runtime/caching/cache_background_refresh.py:123-166`).
  **This is the model for the other gates.**
- New features since the fork that need nothing: `set_page_config(run_every)` (the
  timer is in the frontend), page-profile telemetry, the global cache budget, the
  shared eviction queue, `st.card`, and ECharts.

**Platform checks:** `develop` has no `emscripten` or `pyodide` code paths.
`env_util.py:22-25` defines `IS_WINDOWS`, `IS_DARWIN`, and `IS_LINUX_OR_BSD`, which
makes it the natural home for one flag. Either `IS_EMSCRIPTEN = sys.platform == "emscripten"`
or a `threads_available()` capability probe modeled on
`cache_background_refresh` would work. The probe also covers WASI and other
restricted runtimes. Every gate keys off this one flag.

### 5.4 The hard part: how the script waits

On one thread, a script that doesn't yield blocks everything else on the loop: no
ForwardMsg flushes, no rerun or stop requests, no spinner timers. Its output
appears only after the run ends. The script also can't wait on anything:
`time.sleep`, `asyncio.run`, async generators, and `pyodide.http.pyfetch` all need
a way to suspend.

| Option | How it works | CPython impact | Browser behavior | Verdict |
| --- | --- | --- | --- | --- |
| **A – async-colored core** (the fork's approach) | Make the private run path async (`_run_script_thread`, `_run_script`, `exec_func_with_error_handling`). On emscripten: `create_task`. On CPython: keep the thread, which steps the coroutine with `coro.send(None)` and no event loop. A probe confirmed that a user's `asyncio.run()` still works with this driver but breaks with `run_until_complete`. A codemod plus the top-level-await compile flag rewrites user scripts. | Large diff in the hottest, most-edited file. Extra coroutine frames in tracebacks. Anything that calls these internals synchronously breaks. Reviewers must keep the CPython path free of real `await`s. | Works without JSPI, but only for code the codemod reaches. | Viable, but a permanent cost. |
| **B – two implementations** | Keep the sync runner and add an async subclass for emscripten, possibly generated (unasync-style). | No CPython risk. | Same as A. | Drift in ~430 often-changed lines, or a permanent codegen step. Not recommended. |
| **C – sync core plus JSPI** | On emscripten, `start()` creates a task whose coroutine just calls the synchronous `_run_script_thread()`. Pyodide's patched `time.sleep`, `asyncio.run`, and `run_until_complete` then suspend the Wasm stack via `run_sync` and let the loop run. Top-level `await` becomes `run_sync(eval(code))` for `CO_COROUTINE` code. `async_generator_to_sync` uses `run_sync(anext(gen))`. | **None.** The server path is untouched. | Full behavior with JSPI (current Chrome, Firefox, and Safari). Without JSPI: blocking but correct (output at the end, `time.sleep` busy-waits, `asyncio.run` raises). | **Recommended.** |
| **D – host only** | stlite subclasses `ScriptRunner`. | — | — | Not viable: suspension needs `_run_script`'s private body. It amounts to a fork. |

**Option C details and caveats**

- **Better than the fork.** An emscripten-only cooperative yield in
  `_maybe_handle_execution_control_request` (for example a throttled
  `run_sync(asyncio.sleep(0))`) would give **synchronous scripts progressive output
  and stop/rerun interrupts**. The fork lacks both.
- **Must verify first:** that `can_run_sync()` is true inside a WebLoop task
  started in a stlite-style worker. Pyodide's async-safety docs say each asyncio
  task behaves like a virtual thread that can suspend. Nobody has run it.
- **Interleaving inside sync code.** Suspension happens without explicit `await`,
  so Streamlit's locks become hazards when user code suspends while holding one:
  the `st.cache_data` per-key compute lock (`runtime/caching/cache_utils.py:367, 603`)
  and the `SafeSessionState` RLock held during callbacks
  (`runtime/state/safe_session_state.py:49-75`). With one session per worker this
  is rare. It is real for multi-session or SharedWorker use, and the threadless
  mode may need loop-aware or no-op locks.
- **`runner.fastReruns`** must be off in threadless mode. Two runners would
  interleave on one loop. stlite forces it off today.
- **stlite's codemod** (~960 LOC, `stlite_lib/codemod.py`) becomes unnecessary
  under JSPI. It also has hazards found by reading the code (not run):
  - callbacks passed by reference (`on_click=cb`) that it turns into `async def`
    are never awaited, so they silently do nothing;
  - `st.fragment` and `st.dialog` bodies escape their scope;
  - imported modules aren't rewritten.

**Shared prerequisites (needed for A and C alike)**

1. An internal execution-backend seam in `ScriptRunner`: a thread on CPython, a
   task in threadless mode. It covers `start()`, `_is_in_script_thread()`, and
   `request_stop` joins.
2. The ContextVar hybrid ([§5.6](#56-scriptruncontext-in-a-contextvar)).
3. Loop reuse and gates ([§5.1](#51-blockers-for-any-app) #4,
   [§5.2](#52-blockers-for-common-features)).
4. Optionally: `PyCF_ALLOW_TOP_LEVEL_AWAIT` with a `CO_COROUTINE` branch
   (`script_cache.py:82` compiles with `flags=0`, and `script_runner.py:953` uses
   `exec`), plus a script-source transform hook in `ScriptCache` (precedent:
   `magic.add_magic`). The hook lets a host plug in a codemod without a fork. A
   product question is whether top-level await should also work on the server:
   `run_until_complete` on the session loop would work there.

### 5.5 Embedding API for hosts

stlite's glue touches these Streamlit internals today. Each needs a stable
replacement before the glue can stop monkeypatching:

| Glue need | Internal used | Proposed stable API |
| --- | --- | --- |
| Get the runtime of an `App` | `App._runtime` (`web/server/starlette/starlette_app.py:480`) | Public read-only `App.runtime` |
| Reboot / several apps | Fork-only `runtime_contextvar` | Clear the singleton on stop; optional override ([§5.7](#57-multiple-runtimes-in-one-interpreter)) |
| Apply config without the CLI | `config.get_config_options(force_reparse=…, options_from_flags=…)` (`config.py:3437`) | `st.App(script, config={...})`, validated like `App.run(config=)` (`starlette_app.py:102-133`) but without starting uvicorn |
| Own logging (a worker's stderr becomes `console.error`) | Private `streamlit.logger._loggers` and handler setup (`logger.py:110-136`) | A switch that stops Streamlit from installing handlers and setting `propagate=False` ([#4742](https://github.com/streamlit/streamlit/issues/4742)) |
| Persist IDBFS after each run | Monkeypatch of `AppSession._on_scriptrunner_event` (`app_session.py:942`) | Host-side: watch `script_finished` ForwardMsgs. Or a public run-finished callback next to `on_script_error`. |
| Await a package install before a rerun | Fork-only `script_runner.moduleAutoLoadPromise` | Host-side ordering: await the install before writing files. No Streamlit hook needed. |
| Per-app CWD/HOME in SharedWorker mode | Fork imports `DirectorySyncCoroutineProxy` in `ScriptRunner.start` | Host-side: `loop.set_task_factory` (WebLoop honors it). No Streamlit API needed. |
| Message cache off | `disable_runtime_message_cache` patches `is_cacheable_msg` | Delete it. The name exists neither on `develop` nor in the fork, so the patch does nothing. The client already reports no cached hashes. |
| ASGI lifespan | Standard ASGI (`App._combined_lifespan`, `starlette_app.py:756-810`) | Keep as is. Optionally document it, or add a small helper: `async with app.embedded() as asgi: ...` |

After these items and Option C, the glue uses only public `st.App` plus ASGI,
`App.runtime`, a config mapping, and a logging switch. The fork's `lib/` changes
shrink to nothing.

### 5.6 ScriptRunContext in a ContextVar

This is needed for correctness on one thread, not only for multi-app mode: the
script task, spinner timers, JS callbacks, and other sessions all share one OS
thread. `FragmentThreadState` is already a ContextVar (`script_run_context.py:153`),
so the ctx is the odd one out.

The fork's version **can't be upstreamed as is**: `add_script_run_ctx(other_thread)`
raises `TypeError`, which breaks the documented CPython pattern for user threads.
The fork also deleted the Sentry regression test (#15374/#16139). A hybrid works on
both platforms:

- `get_script_run_ctx()` reads the ContextVar first and falls back to the thread
  attribute on CPython only. On emscripten a stray attribute on the single thread
  would leak across sessions. This sits on the hot path of every `st.*` call:
  benchmark one `ContextVar.get()` against today's `getattr`.
- `add_script_run_ctx(thread, ctx)`:
  - **current thread or task:** set the var, and on CPython also the attribute;
  - **unstarted `Thread`:** keep `develop`'s `thread.run` wrapper, including its
    tolerance for extra arguments (the Sentry case), and also set the var;
  - **pending `asyncio.Task`:** set the var in `task.get_context()`.
- Callers to convert: `ParallelFragmentCoordinator._scoped_ctx_attach`
  (`runtime/parallel_coordinator.py:47-68`) becomes `captured.run(var.set, ctx)`.
  The agent API's `_script_ctx` sets the var in the Context that `to_thread`
  copied.

**Behavior change to weigh on the server.** `asyncio.to_thread` and other code that
propagates Context would start seeing the ctx. `st.*` calls inside
`await asyncio.to_thread(f)` would then work instead of warning, and could race on
the delta cursor. On free-threaded 3.14t, threads inherit Context by default, so
every user thread would get the ctx (as `FragmentThreadState` already does).
About 45 test references to `SCRIPT_RUN_CONTEXT_ATTR_NAME` and about 40 to
`_script_thread` would need review.

**Pyodide side:** JS callbacks (`create_proxy`, `set_timeout`) run in the root
Context. stlite wraps `create_proxy` to snapshot the Context
(`stlite_lib/pyodide_proxy_context.py`). The proper fix,
[pyodide#6492](https://github.com/pyodide/pyodide/issues/6492), is still open.

### 5.7 Multiple runtimes in one interpreter

This is independent of the ctx refactor. A minimal fix allows a new `Runtime` once
the previous one stopped, which reboot needs. Full multi-app support (stlite's
SharedWorker mode) also needs a ContextVar override in `Runtime.instance()`, and it
still shares process-global state:

- config: parsed once, and `config._main_script_path` is pinned by the first `App`
  (`starlette_app.py:510`);
- `secrets_singleton`;
- `PagesManager.uses_pages_directory`, a class attribute;
- all `st.cache_*` caches.

[#7546](https://github.com/streamlit/streamlit/issues/7546) and spec PR
[#14874](https://github.com/streamlit/streamlit/pull/14874) track this. For the
"same wheel" goal it is optional: single-app workers, the common case, work with
the singleton once the ctx is per task.

---

## 6. Frontend changes

### 6.1 Fork patches

Every patched site still exists on `develop` with similar code.

| Patch | Why stlite needs it | Upstream design that removes it |
| --- | --- | --- |
| `App.tsx`: picks stlite's `ConnectionManager` when a kernel is in context; `uploadClient.setKernel` | Replaces the WebSocket and upload HTTP | Injectable `StreamlitTransport` ([§6.3](#63-proposed-design)) |
| `App.tsx`: `pushState` guard on `file:` and trailing-slash trim (`App.tsx:1723`) | `file://` throws `SecurityError` (desktop); `/x.html` must not become `/x.html/` | A `file:`-safe URL-write helper, or a memory history mode |
| `FileUploadClient`: PUT/DELETE through the kernel | No HTTP server | Route `DefaultStreamlitEndpoints.csrfRequest` through `transport.fetch`. The fork loses directory paths (`webkitRelativePath`) and upload progress. |
| Audio, Video (+ `<track>`), ImageList, Logo, Markdown `CustomMediaTag` | `/media` and `app/static` URLs | One `useBackendResourceUrl` hook at the existing `buildMediaURL` choke point |
| DownloadButton | In-memory download | One download helper over `transport.fetch`, for both direct and callable (deferred) downloads |
| v1 `ComponentInstance` iframe | Component files are served by the backend | Optional `resolveComponentFrame` hook (stlite keeps its `srcdoc` rewriting), or a Service Worker |
| `connection/src/utils.ts` `parseUriIntoBaseParts`: `about:blank` fallback | Non-hierarchical page URL | Resolve against `document.baseURI` with a hierarchical fallback |
| `connection` d.ts build excludes tests | A type error in a test emptied `index.d.ts` | Upstream the build-only tsconfig as is |
| `frontend/yarn.lock` deleted; `@stlite/kernel` added to `lib`/`app` dependencies | stlite consumes the fork as a Yarn workspace, so Streamlit depends on stlite | Published npm packages, so stlite depends on Streamlit's public extension points |

**Gaps in stlite today** (no hook covers them; found by reading, not run):

- favicon images and chat avatar images;
- `st.iframe(Path(...))` (raw `/media` src) and callable downloads;
- v2 component assets (`/_stcore/bidi-components/...`) and `app/static` URLs
  inside `st.html`;
- `checkSourceUrlResponse` probes against `https://stlite.invalid/...`;
- nav link `href`s (clicks work, "open in new tab" does not).

**Copies that drift:** stlite re-implements `ThemedApp` and `RootStyleProvider`
and deep-imports `@streamlit/app/src/App`. Its connection-manager clone already
misses `develop`'s `OnMessage` size argument (page-profile message sizes) and the
`preloadIconFont()` entry call.

### 6.2 Endpoint map (`develop`)

| Path | Who loads it | Central abstraction? |
| --- | --- | --- |
| `_stcore/stream` (WebSocket) | `WebsocketConnection` | Inside `@streamlit/connection`, but `new WebSocket(...)` is hard-coded (`connection/src/WebsocketConnection.tsx:696`) |
| `_stcore/health`, `_stcore/host-config` | `DoInitPings` | Inside `@streamlit/connection`, but uses global `fetch` (`utils.ts:197-221`). Host config can be passed in through window config. |
| `_stcore/upload_file/...` PUT/DELETE | `FileUploadClient` → `StreamlitEndpoints` | Behind an interface, but `App.tsx:700` hard-wires `new DefaultStreamlitEndpoints` |
| `/media/...` (img, audio, video, track, logo, favicon, avatars, downloads) | Many elements | Built centrally (`buildMediaURL`, `DefaultStreamlitEndpoints.ts:188-205`), then loaded natively by the browser |
| `/component/...`, `/_stcore/bidi-components/...` | v1 iframe, v2 `<script type=module>`, `import()`, and `<link>` | Built centrally, loaded natively, including relative sub-imports |
| Raw URLs: Markdown media, `st.html`, `st.iframe(Path)`, theme font faces, dataframe image columns | Elements | **Bypass the builders** |
| Agent API (`_stcore/agent/*`, `/mcp`) | Not called by frontend JS | Would need POST in the transport if exposed in the browser |
| `auth/login`, `oauth2callback` | Full-page navigation | Not possible without a server (OIDC secrets); out of scope |

### 6.3 Proposed design

1. **`StreamlitTransport` in `@streamlit/connection`.**
   - It provides `fetch`, `createWebSocket(url, protocols)`, a
     `browserFetchesBackendUrls` flag, and an optional `ready` promise.
   - The default is native `fetch` plus `new WebSocket`, so server deployments
     don't change.
   - Wire it into `WebsocketConnection.tsx:696`, `fetchWithTimeout`,
     `csrfRequest`, and `checkSourceUrlResponse`.
   - With `ready`, `DoInitPings` waits instead of timing out after 15 s and
     showing "Is Streamlit still running?" during a slow Pyodide boot.
   - stlite then drops its connection-manager clone and gets upstream's reconnects,
     message cache, heartbeats, and message sizes for free.
2. **Backend-resource resolver.**
   - `useBackendResourceUrl(endpoints, rawUrl)` returns the built URL synchronously
     when `browserFetchesBackendUrls` is true, so nothing changes for servers.
   - Otherwise it fetches through the transport into a ref-counted blob-URL cache.
   - Wire it into every `/media` and `app/static` consumer, including the raw-URL
     sites.
   - `st.html` and multi-file components can't be fixed this way. Document that
     they need a Service Worker.
3. **Embedding entry point**, published from the same sources and version as the
   wheel's static bundle:
   - `mountStreamlitApp(container, {transport, backendBaseUrl, mainPageBaseUrl, hostConfig, history, styles: {nonce, scope}})`,
     plus `<StreamlitApp>` for React hosts.
   - These are per-instance options. The global `window.__streamlit` config is
     `structuredClone`d and frozen (`utils/src/config/index.ts:225-236`), so it
     can't carry functions.
   - It officially supports one app per document. Multi-app pages use iframes.
   - Check `environmentInfo.streamlitVersion` against the frontend version and fail
     clearly on a mismatch, because the protocol isn't cross-version compatible.
4. **Security:** only the page itself may install a transport, never a parent
   frame over `postMessage`. A swapped transport could render arbitrary HTML and
   components in the app's origin.

**Service Worker vs. explicit hooks.**

- **Service Worker:**
  - **Pros:** full fidelity with no element changes. That includes `Range`
    requests, CSS `url()`, component sub-resources and relative ES module imports,
    `st.html`, and future elements. Streamlit in Snowflake already runs this
    frontend behind one (`lib/src/util/createDownloadLinkElement.ts:37-48`,
    `CUSTOM_COMPONENT_CLIENT_ID`).
  - **Cons:** it can't carry the WebSocket and isn't available on `file://`
    (desktop), CDN-only pages, or `about:blank` frames. It has lifecycle quirks:
    the first load is uncontrolled, it can be terminated when idle, and it needs a
    page relay to the worker.
- **Explicit hooks:** work everywhere, but every URL consumer must use them, and
  blob URLs break relative references.
- **Conclusion:** support both with the same transport. The resolver is a no-op
  when a Service Worker or a real server answers backend URLs.

**Distribution.**

- **Today:** npm only has `streamlit-component-lib` and
  `@streamlit/component-v2-lib`. `@streamlit/app`, `lib`, `connection`,
  `protobuf`, and `utils` are private, and the wheel ships the built bundle.
- **Recommendation:** one published package with the mount API that also contains
  the static bundle files (so jsDelivr or unpkg can serve them for script-tag use),
  versioned with the wheel. The alternative is the wheel's bundle served as is with
  a dedicated pre-bundle global. It is simpler, but has no scoped styles and needs
  an HTTP(S) host, because Vite chunks load relative to the entry.
- **Server-side Pyodide:** for Cloudflare Python Workers, the unmodified upstream
  bundle already works with `window.__streamlit` injection alone. stlite's
  Cloudflare package mounts no kernel provider.

---

## 7. Testing and CI

The gated branches are dead code from normal CI's point of view. Without coverage
they regress on every refactor. The fork shows this: it doesn't keep Streamlit's
own tests green for the parts it made async.

| Layer | Check | Cost |
| --- | --- | --- |
| No-threads simulation (CPython) | A pytest fixture that makes `threading.Thread.start` raise and forces the emscripten flag. It runs `st.App` lifespan, a session, a rerun, and a probe script (spinner, cache miss, parallel fragment, `write_stream`, secrets, components v2 scan). The audit for this document did exactly this. | Runs in the normal unit-test job |
| Install check | Node + the `pyodide` npm package at the current lock: `micropip.install(<built wheel>)`. Catches markers and binary-dependency caps ([§4.2](#42-binary-dependencies-the-ongoing-risk)). | Small job |
| Runtime smoke (Pyodide in Node) | Start `st.App` through an ASGI lifespan driver, connect a session, run scripts. With Node ≥ 25, JSPI is on, so Option C behavior can be tested. | Medium job; a nightly run is fine |
| Frontend loopback transport | A subset of `e2e_playwright` where the frontend reaches the real server only through `transport.fetch` / `createWebSocket` with `browserFetchesBackendUrls: false`, and Playwright blocks direct `/media`, `/app/static`, `/component`, and `/_stcore` requests. Catches new elements that load backend URLs directly, without Pyodide. | e2e subset |
| Full browser | stlite's upstream-e2e harness against `@stlite/browser` built from the official wheel | Nightly, or in stlite's CI |

---

## 8. Prior art

| Framework | Wheel used in Pyodide | Platform gate | Transport | Threads |
| --- | --- | --- | --- | --- |
| **marimo** | `marimo-base` from PyPI: same code, no static assets | `sys.platform == "emscripten"` (~24 files); `click`, `uvicorn`, `starlette`, and `websockets` carry `; sys_platform != 'emscripten'` | Dedicated `marimo/_pyodide` session + `postMessage` RPC; no HTTP | `Thread`, `ThreadPoolExecutor`, and multiprocessing shimmed onto asyncio tasks; blocking waits via JSPI `run_sync` |
| **Shiny / shinylive** | Built from source (git submodule) | `"pyodide" in sys.modules`; public `App.call_pyodide()` ASGI entry; server deps carry `platform_system != 'Emscripten'` | Service Worker forwards HTTP to ASGI; a MessagePort fake WebSocket | Async-first framework |
| **Gradio-Lite** (removed in 5.46) | Separate "lite" build target, pre-compiled | `IS_WASM = sys.platform == "emscripten"` in ~15 modules; `launch()` registers the app | ASGI called from JS | anyio `to_thread` patched to a direct call; top-level-await compile flag, **no AST rewrite** |
| **Panel / Bokeh** | Slim CDN wheels (`PANEL_LITE=1`); PyPI wheels work but are large | `panel/io/pyodide.py` ships in the normal wheel; Bokeh gates tornado with an emscripten marker | Document patches over `postMessage` | asyncio executor |
| **JupyterPack** | **Unmodified PyPI `streamlit==1.50.0`** on xeus-python (not Pyodide) | Runtime monkeypatches: synchronous mocked `Thread`, watcher and spinner stubbed, pure-Python protobuf | Drives the server app directly | Synchronous |

Common pattern: emscripten markers on server-only dependencies, a small in-package
platform gate, a public in-package entry point for the host, slim asset-free wheels,
and no fork. **None rewrites user code with an AST transform**; stlite's codemod is
unusual. JupyterPack shows that the same Streamlit wheel plus runtime shims can
render apps, and its shims list the places that need real gates.

---

## 9. Suggested order of work

These are ordered by risk and dependency. Each item is one focused PR.

**Phase 1: no-risk fixes (upstreamable now, also useful on the server)**

1. `watchdog` marker; `httptools` and `uvloop` markers.
2. Lazy `click` at `config.py:3182`, `web/bootstrap.py:25`, and
   `runtime/backend_operation_handler.py:27`.
3. The secrets watcher honors `fileWatcherType="none"` and degrades gracefully
   without threads.
4. Clear the `Runtime` singleton on stop, and add a public `App.runtime`.
5. Frontend: `connection` d.ts build excluding tests, the `parseUriIntoBaseParts`
   fallback, `file:`-safe URL writes, and lazy plotly theme setup.

**Phase 2: capability flag and gates**

6. `env_util` capability flag, plus the no-threads simulation fixture
   ([§7](#7-testing-and-ci)).
7. Gates:
   - spinner via `call_later`;
   - polling watcher via `call_later`;
   - inline parallel fragments;
   - sequential manifest scan;
   - loop reuse with no `set_event_loop` or close;
   - skip the `switch_page`/`status` sleeps and the skills nudge.
8. The ScriptRunContext ContextVar hybrid, including the agent API and
   parallel-coordinator callers. Benchmark the hot path.

**Phase 3: threadless execution**

9. The execution-backend seam in `ScriptRunner` (thread vs. task) with
   `fastReruns` forced off.
10. Verify `can_run_sync()` inside a WebLoop task in a real worker. Then implement
    Option C: `run_sync`-based `async_generator_to_sync`, the cooperative yield, and
    optionally top-level await (compile flag plus a `CO_COROUTINE` branch). Fall
    back to Option A only if non-JSPI browsers must get full behavior.
11. Embedding API: `st.App(config=...)`, a logging opt-out, an optional run-finished
    callback, and an optional script-transform hook.
12. Pyodide install and runtime smoke jobs.

**Phase 4: frontend**

13. `StreamlitTransport`, then the resource resolver, then the published mount API.
    Add the loopback-transport e2e subset in the same PRs.

**Phase 5: packaging**

14. Decide on the bundled frontend in the wheel ([§4.4](#44-wheel-size-the-bundled-frontend)).

Phases 1–2 already shrink the stlite fork substantially, and every item there is
useful without the later phases.

---

## 10. Notes for the stlite fork (rebase onto `develop`)

**Obsolete patches:**

- `toml` → `tomllib`: done upstream.
- The skeleton placeholder `Timer`: the reworked skeleton has none
  (`elements/lib/skeleton_placeholder.py:127-178`).
- `httptools`: now in the `performance` extra.

**Newly broken since the fork base:**

- `click` is now imported by `config.py:3182` (every config parse) and
  `web/bootstrap.py:25` (ASGI lifespan), from #18176.
- The agent API `_script_ctx` writes a thread attribute that a ContextVar-based
  ctx never reads.
- `ImageList.tsx:282-320` (toolbar labels) conflicts with the ImageList patch.
- `OnMessage` now carries a message size (`connection/src/types.ts:29-37`).

**Stale glue:**

- `disable_runtime_message_cache` patches a name that doesn't exist, so it is a
  no-op.
- `configure_streamlit` doesn't set `server.headless`, so the skills-nudge probes
  run for every session.

**Latent fork bugs** (found by reading, not run):

- `st.write(generator)` drops the coroutine returned by the async `write_stream`,
  so nothing renders.
- `Page.run()` returns the page coroutine from inside `run_with_active_hash`, so
  page elements get the main script's hash.
- Codemodded `async` fragment and dialog bodies run outside their scope and are
  never awaited on fragment reruns (`script_runner.py:894`).
- `gather_metrics` wraps the async `write_stream` as if it were sync (telemetry
  only).
- AppTest's `Runtime._instance = mock_runtime` no longer has any effect.
- Non-generator iterables passed to `write_stream` fail `aiter()`.

**Polars:** Pyodide's wasm32 Polars panics in `to_arrow()` / `to_pandas()`. The
fork falls back to the Arrow PyCapsule interface (`dataframe_util.py:614-623`,
`dataframe/lazy_df_adapters.py:103, 150`). The fallback can stay host glue, or go
upstream as a small helper. Open: does the frontend decode the `string_view`
columns it can produce?

---

## 11. Open questions and decisions

1. **Can browser support require JSPI?** This decides between C and A
   ([§5.4](#54-the-hard-part-how-the-script-waits)). Firefox 153 vs. 160+ and the
   iOS 18.0–18.5 exclusion need a check, as does whether Cloudflare's Python Workers
   (Pyodide 314.0.6 behind a compatibility flag) support stack switching.
2. **Does `run_sync` work inside a WebLoop task step** in a module worker? This
   needs a quick Pyodide experiment.
3. **Locks under virtual threads:** loop-aware or no-op locks for the cache compute
   lock and the `SafeSessionState` RLock in threadless mode?
4. **Top-level `await`** as a server feature too, or emscripten-only with a clear
   error on CPython?
5. **Wheel contents:** accept the 9 MB static bundle, split it out, or publish a
   runtime-only twin ([§4.4](#44-wheel-size-the-bundled-frontend))?
6. **Frontend distribution:** a public npm package with a mount API (a new semver
   surface), or the static bundle plus a pre-bundle global?
7. **Multi-app (SharedWorker):** supported upstream with a Runtime ContextVar, or
   best-effort in stlite?
8. **Service Worker helper:** is a first-party reference `sw.js` in scope, given the
   Streamlit in Snowflake precedent?
9. **Agent API in the browser:** expose `_stcore/agent/*` to in-page agents? That
   needs POST in the transport and a decision on exposure.
10. **Ownership:** who runs the Pyodide CI jobs, and does stlite become "the host
    for the official wheel" or stay a separate distribution?

**Unverified:** JSPI inside module workers, the marker values (derived from source),
Cloudflare's 314.0.6 rollout, the codemod callback hazard, and the stlite gaps in
[§6.1](#61-fork-patches) (inferred from code). Every Pyodide runtime behavior above
was taken from Pyodide's source and docs, not observed.

---

## Sources

- Pyodide:
  - [changelog](https://pyodide.org/en/stable/project/changelog.html)
  - [`webloop.py` @ 314.0.3](https://github.com/pyodide/pyodide/blob/314.0.3/src/py/pyodide/webloop.py)
  - [`ffi` API (`run_sync`)](https://pyodide.org/en/stable/usage/api/python-api/ffi.html)
  - [async safety / stack switching](https://pyodide.org/en/latest/usage/async-safety.html)
  - [JSPI blog post](https://blog.pyodide.org/posts/jspi/)
  - [314 release blog](https://blog.pyodide.org/posts/314-release/)
  - [wasm constraints](https://pyodide.org/en/stable/usage/wasm-constraints.html)
  - [lock file 314.0.3](https://cdn.jsdelivr.net/pyodide/v314.0.3/full/pyodide-lock.json)
- Packaging:
  - [PEP 783](https://peps.python.org/pep-0783/)
  - [PEP 783 acceptance](https://discuss.python.org/t/pep-783-emscripten-packaging-is-accepted/107393)
  - [warehouse#19804](https://github.com/pypi/warehouse/pull/19804)
  - [micropip resolver](https://github.com/pyodide/micropip/blob/main/micropip/resolver.py)
  - [micropip changelog](https://github.com/pyodide/micropip/blob/main/CHANGELOG.md)
- Browser support: [MDN BCD `WebAssembly.Suspending`](https://github.com/mdn/browser-compat-data/blob/main/webassembly/api/Suspending.json), [caniuse wasm-jspi](https://caniuse.com/wf-wasm-jspi)
- stlite:
  - [repository](https://github.com/whitphx/stlite)
  - [fork compare](https://github.com/streamlit/streamlit/compare/develop...whitphx:streamlit:stlite-1.65.0-5)
  - [stlite#2094](https://github.com/whitphx/stlite/pull/2094) (Pyodide 314, Arrow IPC)
  - [stlite#2135](https://github.com/whitphx/stlite/pull/2135) (1.65 rebase)
  - [stlite#2144](https://github.com/whitphx/stlite/pull/2144) (upstream e2e)
  - [pyodide#6492](https://github.com/pyodide/pyodide/issues/6492)
- Streamlit:
  - [#16305](https://github.com/streamlit/streamlit/issues/16305) (tracking issue)
  - [#7546](https://github.com/streamlit/streamlit/issues/7546) and [#14874](https://github.com/streamlit/streamlit/pull/14874) (multiple runtimes)
  - [#18368](https://github.com/streamlit/streamlit/pull/18368) (watchdog marker removed)
  - [#8143](https://github.com/streamlit/streamlit/pull/8143) (lazy click/toml for stlite)
  - [#8724](https://github.com/streamlit/streamlit/pull/8724) (async generators in `write_stream`)
  - [#16975](https://github.com/streamlit/streamlit/pull/16975) (Emscripten excluded from the dev lock)
- Prior art:
  - marimo: [`getMarimoWheel.ts`](https://github.com/marimo-team/marimo/blob/main/frontend/src/core/wasm/worker/getMarimoWheel.ts), [`_threading.py`](https://github.com/marimo-team/marimo/blob/main/marimo/_runtime/_wasm/_concurrency/_threading.py)
  - shinylive: [Service Worker](https://github.com/posit-dev/shinylive/blob/main/src/shinylive-sw.ts), [py-shiny `_shinyenv.py`](https://github.com/posit-dev/py-shiny/blob/main/shiny/_shinyenv.py)
  - Gradio-Lite: [`wasm_utils.py`](https://github.com/gradio-app/gradio/blob/03020a1d09017ae1da45dde9dfaac741f5d36f88/gradio/wasm_utils.py)
  - Panel: [`panel/io/pyodide.py`](https://github.com/holoviz/panel/blob/main/panel/io/pyodide.py)
  - JupyterPack: [`tools.py`](https://github.com/trungleduc/jupyterpack/blob/main/jupyterpack/streamlit/tools.py)
