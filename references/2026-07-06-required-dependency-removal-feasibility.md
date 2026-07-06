# Streamlit required-dependency removal feasibility

A ranked review of the **24 required runtime dependencies** in `lib/pyproject.toml`
(Streamlit `1.58.0`), assessing whether each can be removed to reduce supply-chain
risk, and how much effort that would take. Based on a static import/usage scan of
`lib/streamlit`.

**Outcome on the prototype branch:** required deps were reduced **24 → 17**. Seven
were actioned — `tenacity`, `blinker`, `cachetools`, `gitpython`, and `requests`
replaced by internal modules / the stdlib, and `pydeck` + `httptools` moved to
optional extras. See [Implementation status](#implementation-status-2026-07-06) and
[Learnings from implementation](#learnings-from-implementation) below.

> This is an agent-generated analysis and has not been fully human-reviewed. Treat
> it as a planning aid, not an authoritative source.

## Key insight: not every removal shrinks the install

A dependency only reduces the installed surface if it isn't already pulled in
transitively:

- **`click`** is already an install dependency of **uvicorn**.
- **`anyio`** and **`typing-extensions`** already arrive via **starlette**/**anyio**.
- **`numpy`** already arrives via **pandas**/**pyarrow**.

Dropping the direct pin for any of these yields **zero** supply-chain reduction, so
they should not be prioritized (and `click`/others should just be kept). Prioritize
the packages that are genuinely "net-new" to the dependency tree.

Scoring axes used below:

- **Feasibility** — how removable given technical constraints (higher = easier).
- **Effort** — engineering work required (lower = better).
- **SC benefit** — reduction of the *installed* dependency tree, i.e. net-new
  packages (and their own transitive tails), not transitive re-pins.

## Implementation status (2026-07-06)

Three of the four quick wins (`pydeck`, `tenacity`, `httptools`) plus four "worth it"
replacements (`gitpython`, `cachetools`, `blinker`, `requests`) have been implemented
on the prototype branch. All are behavior-preserving, covered by new/updated tests,
and pass CI (unit matrix, min-deps, integration, e2e) with an APPROVED AI review.

| Package | Change |
| --- | --- |
| `tenacity` | Replaced by an internal retry helper (`streamlit/connections/retry_util.py`). |
| `pydeck` | Moved to a new optional `mapping` extra (not imported at runtime). |
| `httptools` | Moved to the optional `performance` extra (uvicorn falls back to `h11`). |
| `gitpython` | Replaced by a subprocess-based `git` implementation (`streamlit/git_util.py`); also drops transitive `gitdb`/`smmap`. |
| `cachetools` | Replaced by a clean internal `TTLCache` (`streamlit/runtime/caching/ttl_cache.py`). Initially vendored, then reimplemented — see Learnings. |
| `blinker` | Replaced by an internal `Signal` (`streamlit/signal_util.py`). |
| `requests` | Replaced by stdlib `urllib.request` at all call sites; now a test-only dependency. |

Not yet actioned: `watchdog` (a quick win — still a platform-gated required dep), and
the conditional/high-effort candidates `altair`, `toml`, `itsdangerous`, `pillow`,
`packaging` (documented below).

## Learnings from implementation

Building the replacements surfaced several non-obvious details worth recording for the
remaining candidates and for reviewers.

**General**

- A default `pip install streamlit` no longer pulls `blinker`, `cachetools`,
  `tenacity`, `gitpython` (+ transitive `gitdb`/`smmap`), or `requests` (+ transitive
  `urllib3`/`certifi`/`charset-normalizer`); `pydeck`/`httptools` are install-time
  optional (extras). Confirmed via `uv sync` (packages uninstalled) and the wheel build.
- Parity was the explicit bar: every internal module got dedicated unit tests. Extra
  validation used the existing SQL/Snowflake retry integration tests (`tenacity`) and a
  live local-HTTP smoke test (`requests`→`urllib`).

**`cachetools` (TTLCache)** — implemented as a clean ~130-line reimplementation
(`runtime/caching/ttl_cache.py`), **not** a vendored copy. (It was first vendored, then
reimplemented once it was clear the used surface is tiny.) Parity requirements locked in
by tests:

- It is **LRU-on-read** (reads bump recency), matching cachetools — proven by the
  pre-existing `ttl_cleanup_cache_test::test_releases_when_hits_size`.
- `__len__`/`currsize` call `expire()` (so `on_release` hooks fire from `len()`),
  matching cachetools' `_TimedCache`. An AI reviewer flagged this as a "regression"; it
  is in fact exact cachetools parity.
- Because the TTL is uniform per cache, a single access-ordered `OrderedDict` plus an
  insertion-ordered `OrderedDict` gives O(1) expiry while preserving LRU eviction — no
  need for cachetools' hand-rolled doubly-linked list.

**`blinker` (Signal)** — weak references are the crux: `app_session` connects **bound
methods** with the default `weak=True` and relies on GC auto-disconnect, so the
replacement must use `weakref.WeakMethod` and a stable identity `(id(func), id(self))`
for connect/disconnect. Sender-scoped `disconnect` (non-`ANY`) is unused in the codebase
(every call site uses `sender=ANY`).

**`tenacity` (retry)** — the `after` hook must run after **every** retryable failed
attempt, including the final one before re-raising; a non-retryable exception must raise
immediately without calling `after`; `reraise=True` re-raises the original exception.
These are exactly what the connection retry tests assert (reset called 3×, else
fail-fast).

**`gitpython` → subprocess (`git_util.py`)** — reimplementing the read-only `GitRepo`
API with the `git` CLI required: `GIT_TERMINAL_PROMPT=0` (never block on credentials),
a per-call timeout, `errors="replace"` when decoding output (exotic/non-UTF8
filenames), running file listings from the repo **root** for whole-repo root-relative
paths (parity with GitPython), parsing two-part `git version` strings (e.g. `2.7`), and
`git diff --name-only` for unstaged files (mirrors `index.diff(None)`).

**`requests` → `urllib.request`** — `urlopen` raises `HTTPError` (an `OSError`
subclass) for non-2xx, cleanly replacing `raise_for_status()`, and follows redirects
like requests. The one behavioral difference — `urllib` does **not** auto-decompress
gzip/deflate — is irrelevant for the endpoints used (plain-text IP check, JSON metrics,
raw script download). Needs `# noqa: S310` (established repo convention). `requests`
stays as a **test-only** dependency (CLI/e2e helpers) via the `test` group.

**Effort re-calibration** — `cachetools` and `blinker`, originally rated *Medium*
feasibility/effort, were straightforward as small fully-typed reimplementations
(effectively *High* feasibility). For `requests`, the effort was mostly rewriting tests
to mock `urllib` rather than the source change itself.

## Ranked overview

Status legend: **✅ Done** (this branch) · **⬜ Pending** · **➖ Keep**.

| # | Package | Used for | Feasibility | Effort | SC benefit | Tier | Status |
| ---: | --- | --- | --- | --- | --- | --- | --- |
| 1 | `pydeck` | `st.pydeck_chart` / `st.map` | High | Low | High | Quick win | ✅ Done (→ `mapping` extra) |
| 2 | `tenacity` | Retry for SQL / Snowflake connections | High | Low | Medium | Quick win | ✅ Done |
| 3 | `httptools` | Faster HTTP parsing for uvicorn | High | Low | Medium | Quick win | ✅ Done (→ `performance` extra) |
| 4 | `watchdog` | Event-based file watching (hot reload) | High | Low | Medium | Quick win | ⬜ Pending |
| 5 | `requests` | A few outbound HTTP calls | High | Medium | High | Worth it | ✅ Done (→ `urllib`) |
| 6 | `gitpython` | Repo/branch detection for deploy button | High | Medium | Medium | Worth it | ✅ Done (→ subprocess) |
| 7 | `cachetools` | `TTLCache` for caching & sessions | Medium | Medium | Medium | Worth it | ✅ Done (reimplemented) |
| 8 | `blinker` | In-process `Signal` / observer | Medium | Medium | Medium | Worth it | ✅ Done |
| 9 | `altair` | Backend for built-in charts | Medium | High | High | Conditional | ⬜ Pending |
| 10 | `toml` | Read + write config/secrets/pyproject | Medium | High | Medium | Conditional | ⬜ Pending |
| 11 | `itsdangerous` | Signed cookies (auth + XSRF) | Medium | Medium | Medium | Conditional | ⬜ Pending |
| 12 | `packaging` | Version compare + name canonicalization | Medium | Medium | Low | Conditional | ⬜ Pending |
| 13 | `pillow` | Image decode/encode/resize for `st.image` | Low | High | Medium | Conditional | ⬜ Pending |
| 14 | `click` | CLI framework (`streamlit run`, etc.) | Medium | High | None | Keep | ➖ Keep |
| 15 | `starlette` | ASGI web framework (server) | Low | High | None | Keep | ➖ Keep |
| 16 | `uvicorn` | ASGI server | Low | High | None | Keep | ➖ Keep |
| 17 | `websockets` | WebSocket transport for uvicorn | Low | High | None | Keep | ➖ Keep |
| 18 | `python-multipart` | Multipart form parsing (file upload) | Low | Medium | Low | Keep | ➖ Keep |
| 19 | `anyio` | Async file IO + thread limiter | Low | High | None | Keep | ➖ Keep |
| 20 | `typing-extensions` | Typing backports (3.10 support) | Low | High | None | Keep | ➖ Keep |
| 21 | `protobuf` | Wire protocol (ForwardMsg/BackMsg) | Low | High | None | Keep | ➖ Keep |
| 22 | `pyarrow` | DataFrame serialization (Arrow IPC) | Low | High | None | Keep | ➖ Keep |
| 23 | `pandas` | Core data handling | Low | High | None | Keep | ➖ Keep |
| 24 | `numpy` | Numeric arrays across data/image/chart code | Low | High | None | Keep | ➖ Keep |

## Details by tier

### Quick wins — move to optional, minimal code change

#### `pydeck` (High feasibility, Low effort, High SC benefit) — ✅ Done

Streamlit never imports pydeck at runtime: `st.map` hand-builds the DeckGL JSON, and
`st.pydeck_chart` calls the user's `Deck.to_json()` (the user already installed pydeck
to create the `Deck`). Move to an optional extra.

- Usage: `elements/deck_gl_json_chart.py` (TYPE_CHECKING only); `type_util.py`
  `is_pydeck()` uses a string type-name match; `elements/map.py` builds raw DeckGL
  JSON with no import.
- Note: pulls `jinja2` + `numpy`. `st.map` still works without pydeck; only
  `st.pydeck_chart` needs a `Deck` the user built. The `streamlit hello` mapping demo
  needs a graceful guard.

#### `tenacity` (High, Low, Medium) — ✅ Done

A *required* dependency used **only** by the optional `sql`/`snowflake` connection
extras. Move it into those extras, or replace the tiny
`@retry(stop_after_attempt(3), wait_fixed(1), ...)` decorator with a hand-rolled
3-attempt loop.

- Usage: `connections/sql_connection.py` and `connections/snowflake_connection.py`
  (both lazy imports).
- Note: small pure-Python package with no sub-dependencies.

#### `httptools` (High, Low, Medium) — ✅ Done

Pure performance pin. uvicorn core does **not** require httptools — it falls back to
the `h11` parser (already pulled by uvicorn). Move to the `performance` extra.

- Usage: not imported by Streamlit; consumed by uvicorn if present.
- Note: C-extension. Removing it slightly slows HTTP parsing but has no functional
  impact.

#### `watchdog` (High, Low, Medium) — ⬜ Pending

Already effectively optional: platform-gated, `ImportError`-guarded, with a
`PollingPathWatcher` fallback. Move fully to an optional/performance extra.

- Usage: `watcher/event_based_path_watcher.py`; `watcher/path_watcher.py`
  (`_is_watchdog_available`, ImportError-guarded).
- Note: trade-off — without watchdog, file watching falls back to polling (higher CPU,
  slower change detection).

### Worth it — small reimplementation

#### `requests` (High, Medium, High) — ✅ Done

Only 3 simple lazy GET/POST call sites. Replaced with stdlib `urllib.request` (manual
timeout + JSON handling). See [Learnings](#learnings-from-implementation) for the
`HTTPError`/redirect/gzip parity notes.

- Usage: `net_util.py` `_make_blocking_http_get`; `runtime/credentials.py`
  `_send_email`; `web/cli.py` `_download_remote` (remote app-script download).
- Note: removes `requests` **and** its tail — `urllib3`, `certifi`,
  `charset-normalizer` (`idna` also comes via anyio). `requests` is retained as a
  test-only dependency (CLI/e2e helpers).

#### `gitpython` (High, Medium, Medium) — ✅ Done

Single feature (Community Cloud deploy-button metadata), already degrades gracefully
on `ImportError`. Move to an optional extra, or reimplement with subprocess `git`
calls. `web/skills.py` already avoids GitPython on purpose.

- Usage: `git_util.py` `GitRepo` (import already try/except-guarded);
  `runtime/app_session.py` instantiates `GitRepo` for the deploy flow.
- Note: pulls `gitdb` + `smmap`; historically a notable CVE surface. GitPython cold
  import adds ~170ms.

#### `cachetools` (Medium, Medium, Medium) — ✅ Done

Only `TTLCache` is used. Implemented as a clean ~130-line internal `TTLCache`
(`runtime/caching/ttl_cache.py`) preserving TTL eviction, max-size, LRU-on-read, and
the external-lock thread-safety assumptions callers rely on. See
[Learnings](#learnings-from-implementation) for the exact parity requirements.

- Usage: `runtime/caching/storage/in_memory_cache_storage_wrapper.py`;
  `runtime/memory_session_storage.py`; `runtime/caching/ttl_cleanup_cache.py`.
- Note: small pure-Python package, no sub-dependencies.

#### `blinker` (Medium, Medium, Medium) — ✅ Done

Replace `Signal` with a small in-house observer. Must replicate weak-reference
receiver semantics (`config.py` explicitly relies on this to avoid leaks) and the
`ANY` sender.

- Usage: `config.py` (`_on_config_parsed`); `runtime/secrets.py`
  (`file_change_listener`); `runtime/scriptrunner/script_runner.py` (`on_event`);
  `watcher/event_based_path_watcher.py` (`on_changed`, `ANY`).
- Note: small pure-Python package, no sub-dependencies. Weakref semantics are the
  tricky part.

### Conditional — higher effort or blocked

#### `altair` (Medium, High, High)

`st.line_chart`/`bar_chart`/`area_chart`/`scatter_chart` build Altair objects then
serialize to Vega-Lite. Rewrite `built_in_chart_utils` to emit raw Vega-Lite spec
dicts directly (the frontend only needs the JSON). `st.altair_chart` itself only needs
the user's altair.

- Note: high payoff (altair pulls a large tail: the jsonschema stack, `jinja2`,
  `narwhals`) but a large rewrite with heavy snapshot/e2e risk.

#### `toml` (Medium, High, Medium)

Reads can move to stdlib `tomllib` once Python 3.10 is dropped (already noted in
pyproject). Writes (`config_util.dumps`, `credentials.dump`) still need a writer —
hand-roll or add `tomli-w` (net-neutral).

- Usage: `config.py`, `config_util.py` (loads + dumps); `runtime/secrets.py`,
  `runtime/credentials.py` (load + dump); `components/v2/manifest_scanner.py`
  (top-level import, load).
- Note: partly blocked on Python 3.10 EOL. Already flagged for removal in the
  pyproject comment.

#### `itsdangerous` (Medium, Medium, Medium)

Reimplement the signed+timed serializer with stdlib `hmac`/`hashlib`/`base64`. Small,
no sub-deps.

- Usage: `web/server/starlette/starlette_app_utils.py` (`URLSafeTimedSerializer`);
  `starlette_websocket.py` / `starlette_auth_routes.py` (verify).
- Note: security-sensitive — hand-rolling cookie signing carries real risk (timing,
  timestamp handling). Low ROI vs. that risk.

#### `packaging` (Medium, Medium, Low)

`canonicalize_name` is a one-line regex; version compare could be hand-rolled. But
packaging is tiny, ubiquitous, and usually already present transitively.

- Usage: `type_util.py` `packaging.version` (altair version check);
  `components/v2/manifest_scanner.py` `canonicalize_name`.
- Note: low supply-chain benefit — one of the most trusted/omnipresent PyPA packages.

#### `pillow` (Low, High, Medium)

Could be made optional for advanced paths (pass-through already-encoded bytes), but
numpy-array encoding and resizing genuinely need PIL. Full removal is not realistic
without dropping features.

- Usage: `elements/lib/image_utils.py` (open/fromarray/resize);
  `runtime/caching/hashing.py`.
- Note: large C library with a frequent CVE cadence — attractive target, but deeply
  used by `st.image`.

### Keep — core infrastructure or no supply-chain gain

| Package | Reason to keep |
| --- | --- |
| `click` | Would require rewriting the whole CLI in argparse. **No gain**: click is already an install dependency of uvicorn, so removing the pin doesn't shrink the installed tree. |
| `starlette` | Core of the web server. Not removable. |
| `uvicorn` | Core ASGI server. Not removable. |
| `websockets` | Powers Streamlit's core websocket communication via uvicorn. Swapping to `wsproto` is a lateral move (another dep), no net gain. |
| `python-multipart` | Required by starlette for the core file-upload path. Small package; little to gain. |
| `anyio` | Hard dependency of starlette **and** used directly. Comes in transitively regardless. |
| `typing-extensions` | Needed for Python 3.10 typing backports; also required by starlette/anyio. No removal benefit. |
| `protobuf` | Foundational to all client-server communication. Not removable. |
| `pyarrow` | Fundamental to how tabular data is sent to the frontend. Not removable. |
| `pandas` | Deeply integrated across the data layer. Not realistically removable (narwhals only abstracts part of it). |
| `numpy` | Core numeric dependency; also pulled transitively by pandas/pyarrow. Removing the pin shrinks nothing. |

## Method & caveats

Rankings combine three axes from a static import/usage scan of `lib/streamlit`:
feasibility to remove, engineering effort, and how much the change reduces the
**installed** dependency tree (net-new packages, not transitive re-pins).

Original suggested order — now mostly complete: (1) move `pydeck`, `tenacity`,
`httptools`, `watchdog` to optional/perf extras; (2) drop `requests` (→ `urllib`) and
`gitpython`; (3) replace `cachetools`/`blinker`; then evaluate the larger `altair` and
`toml` efforts. Everything except `watchdog` in steps (1)–(3) is done on this branch.

Remaining work, roughly by ROI: `watchdog` (trivial, move to optional — mind the
polling-fallback CPU trade-off) → `altair` (largest supply-chain win, but a big
Vega-Lite rewrite) → `toml` (partly blocked on Python 3.10 EOL) → `pillow` /
`itsdangerous` / `packaging` (lower ROI or higher risk). Any change needs min-version
+ e2e validation (see the pyproject note about `make update-min-deps`).
