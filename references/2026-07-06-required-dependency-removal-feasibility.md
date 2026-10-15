# Streamlit required-dependency removal feasibility

A ranked review of the **24 required runtime dependencies** in `lib/pyproject.toml`
at Streamlit `1.58.0` (2026-07-06), assessing whether each can be removed to reduce
supply-chain risk, and how much effort that would take. Based on a static
import/usage scan of `lib/streamlit`. Version pins in the table below are from
that scan.

**Outcome (as of Streamlit `1.66.0`):** required deps are **18**. Six left the
required set — `tenacity`, `blinker`, `cachetools`, and `gitpython` replaced by
internal modules, `toml` replaced by stdlib `tomllib` plus `streamlit/toml_writer.py`,
and `httptools` moved to the optional `performance` extra. `pydeck` and
`requests` are still required. See
[Implementation status](#implementation-status) and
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

## Implementation status

The 2026-07-06 wave implemented two of the four quick wins (`tenacity`,
`httptools`) plus three "worth it" replacements (`gitpython`, `cachetools`,
`blinker`). `toml` followed once Python 3.10 support ended. All are
behavior-preserving and covered by tests.

| Package | Change |
| --- | --- |
| `tenacity` | Replaced by an internal retry helper (`streamlit/connections/retry_util.py`). |
| `httptools` | Moved to the optional `performance` extra (uvicorn falls back to `h11`). Still not imported by Streamlit. |
| `gitpython` | Replaced by a subprocess-based `git` implementation (`streamlit/git_util.py`); also drops transitive `gitdb`/`smmap`. |
| `cachetools` | Replaced by a clean internal `TTLCache` (`streamlit/runtime/caching/ttl_cache.py`). Initially vendored, then reimplemented — see Learnings. |
| `blinker` | Replaced by an internal `Signal` (`streamlit/signal_util.py`). |
| `toml` | Reads use stdlib `tomllib`. Writes use `streamlit/toml_writer.py`. `tomli-w` was a short-lived intermediate and is also gone. |

Not yet actioned: `pydeck` and `watchdog` (quick wins — still required), `requests`
(worth it — still required), and the conditional/high-effort candidates `altair`,
`itsdangerous`, `pillow`, `packaging` (documented below).

## Learnings from implementation

Building the replacements surfaced several non-obvious details worth recording for the
remaining candidates and for reviewers.

**General**

- A default `pip install streamlit` no longer pulls `blinker`, `cachetools`,
  `tenacity`, `gitpython` (+ transitive `gitdb`/`smmap`), or `toml`. `httptools`
  is install-time optional (the `performance` extra) and is not imported by
  Streamlit. `pydeck` and `requests` remain required.
- Parity was the explicit bar: every internal module got dedicated unit tests.
  Extra validation used the existing SQL/Snowflake retry integration tests
  (`tenacity`).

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

**`requests` → `urllib.request` (not yet done)** — if replaced, `urlopen` raises
`HTTPError` (an `OSError` subclass) for non-2xx, which can stand in for
`raise_for_status()`, and follows redirects like requests. The one behavioral
difference — `urllib` does **not** auto-decompress gzip/deflate — is irrelevant
for the endpoints used (plain-text IP check, JSON metrics, raw script download).
Needs `# noqa: S310` (established repo convention). Even after removal from
runtime, `requests` would stay as a **test-only** dependency (CLI/e2e helpers)
via the `test` group.

**`toml` → `tomllib` + `toml_writer`** — `tomllib` only reads. After Python 3.10
support ended ([#17315](https://github.com/streamlit/streamlit/pull/17315)),
writes briefly used `tomli-w`.
[#17342](https://github.com/streamlit/streamlit/pull/17342) replaced that with
`streamlit/toml_writer.py`, which emits the credentials file and each
`streamlit config show` assignment (strings, booleans, integers, floats, arrays,
and tables). `config show` prints the `[theme]` header itself, so a font-face
array stays one inline-table assignment under that header. Dates and other TOML
types raise `TypeError`. `types-toml` left with the `toml` package.

**Effort re-calibration** — `cachetools` and `blinker`, originally rated *Medium*
feasibility/effort, were straightforward as small fully-typed reimplementations
(effectively *High* feasibility). `toml` was rated *High* effort because of the
writer gap; the writer only has to cover those two documents, so it did not need
another dependency. For a future `requests` removal, most of the effort is
expected to be rewriting tests to mock `urllib` rather than the source change
itself.

## Ranked overview

| # | Package | Version pin | Used for | Feasibility | Effort | SC benefit | Tier |
| ---: | --- | --- | --- | --- | --- | --- | --- |
| 1 | `pydeck` | `>=0.8.0b4,<1` | `st.pydeck_chart` / `st.map` | High | Low | High | Quick win |
| 2 | `tenacity` | `>=8.1.0,<10` | Retry for SQL / Snowflake connections | High | Low | Medium | Removed |
| 3 | `httptools` | `>=0.6.3` | Faster HTTP parsing for uvicorn | High | Low | Medium | Removed |
| 4 | `watchdog` | `>=2.1.5,<7` (non-Darwin) | Event-based file watching (hot reload) | High | Low | Medium | Quick win |
| 5 | `requests` | `>=2.27,<3` | A few outbound HTTP calls | High | Medium | High | Worth it |
| 6 | `gitpython` | `>=3.0.7,<4,!=3.1.19` | Repo/branch detection for deploy button | High | Medium | Medium | Removed |
| 7 | `cachetools` | `>=5.5,<8` | `TTLCache` for caching & sessions | Medium | Medium | Medium | Removed |
| 8 | `blinker` | `>=1.5.0,<2` | In-process `Signal` / observer | Medium | Medium | Medium | Removed |
| 9 | `altair` | `>=4.0,<7,!=5.4.0,!=5.4.1` | Backend for built-in charts | Medium | High | High | Conditional |
| 10 | `toml` | `>=0.10.1,<2` | Read + write config/secrets/pyproject | Medium | High | Medium | Removed |
| 11 | `itsdangerous` | `>=2.1.2` | Signed cookies (auth + XSRF) | Medium | Medium | Medium | Conditional |
| 12 | `packaging` | `>=20` | Version compare + name canonicalization | Medium | Medium | Low | Conditional |
| 13 | `pillow` | `>=7.1.0,<13` | Image decode/encode/resize for `st.image` | Low | High | Medium | Conditional |
| 14 | `click` | `>=7.0,<9` | CLI framework (`streamlit run`, etc.) | Medium | High | None | Keep |
| 15 | `starlette` | `>=0.40.0` | ASGI web framework (server) | Low | High | None | Keep |
| 16 | `uvicorn` | `>=0.30.0` | ASGI server | Low | High | None | Keep |
| 17 | `websockets` | `>=12.0.0` | WebSocket transport for uvicorn | Low | High | None | Keep |
| 18 | `python-multipart` | `>=0.0.10` | Multipart form parsing (file upload) | Low | Medium | Low | Keep |
| 19 | `anyio` | `>=4.0.0` | Async file IO + thread limiter | Low | High | None | Keep |
| 20 | `typing-extensions` | `>=4.10.0,<5` | Typing backports (still required on 3.11+) | Low | High | None | Keep |
| 21 | `protobuf` | `>=3.20,<8` | Wire protocol (ForwardMsg/BackMsg) | Low | High | None | Keep |
| 22 | `pyarrow` | `>=7.0` | DataFrame serialization (Arrow IPC) | Low | High | None | Keep |
| 23 | `pandas` | `>=1.4.0,<4` | Core data handling | Low | High | None | Keep |
| 24 | `numpy` | `>=1.23,<3` | Numeric arrays across data/image/chart code | Low | High | None | Keep |

## Details by tier

### Quick wins — move to optional, minimal code change

#### `pydeck` (High feasibility, Low effort, High SC benefit)

Streamlit never imports pydeck at runtime: `st.map` hand-builds the DeckGL JSON, and
`st.pydeck_chart` calls the user's `Deck.to_json()` (the user already installed pydeck
to create the `Deck`). Move to an optional extra.

- Usage: `elements/deck_gl_json_chart.py` (TYPE_CHECKING only); `type_util.py`
  `is_pydeck()` uses a string type-name match; `elements/map.py` builds raw DeckGL
  JSON with no import.
- Note: pulls `jinja2` + `numpy`. `st.map` still works without pydeck; only
  `st.pydeck_chart` needs a `Deck` the user built. The `streamlit hello` mapping demo
  needs a graceful guard.

#### `tenacity` (High, Low, Medium) — **Removed**

A *required* dependency used **only** by the optional `sql`/`snowflake` connection
extras. Move it into those extras, or replace the tiny
`@retry(stop_after_attempt(3), wait_fixed(1), ...)` decorator with a hand-rolled
3-attempt loop.

- Usage: `connections/sql_connection.py` and `connections/snowflake_connection.py`
  (both lazy imports).
- Note: small pure-Python package with no sub-dependencies.

#### `httptools` (High, Low, Medium) — **Removed**

Pure performance pin. uvicorn core does **not** require httptools — it falls back to
the `h11` parser (already pulled by uvicorn). Moved to the `performance` extra in
[#16554](https://github.com/streamlit/streamlit/pull/16554). A default install does
not pull it.

- Usage: not imported by Streamlit; consumed by uvicorn if present.
- Note: C-extension. Removing it slightly slows HTTP parsing but has no functional
  impact.

#### `watchdog` (High, Low, Medium)

Already effectively optional: platform-gated, `ImportError`-guarded, with a
`PollingPathWatcher` fallback. Move fully to an optional/performance extra.

- Usage: `watcher/event_based_path_watcher.py`; `watcher/path_watcher.py`
  (`_is_watchdog_available`, ImportError-guarded).
- Note: trade-off — without watchdog, file watching falls back to polling (higher CPU,
  slower change detection).

### Worth it — small reimplementation

#### `requests` (High, Medium, High)

Only 3 simple lazy GET/POST call sites. Still a required dependency. Replace with
stdlib `urllib.request` (manual timeout + JSON handling). See
[Learnings](#learnings-from-implementation) for the `HTTPError`/redirect/gzip
parity notes.

- Usage: `net_util.py` `_make_blocking_http_get`; `runtime/credentials.py`
  `_send_email`; `web/cli.py` `_download_remote` (remote app-script download).
- Note: would remove `requests` **and** its tail — `urllib3`, `certifi`,
  `charset-normalizer` (`idna` also comes via anyio). `requests` would stay as a
  test-only dependency (CLI/e2e helpers).

#### `gitpython` (High, Medium, Medium) — **Removed**

Single feature (Community Cloud deploy-button metadata), already degrades gracefully
on `ImportError`. Move to an optional extra, or reimplement with subprocess `git`
calls. `web/skills.py` already avoids GitPython on purpose.

- Usage: `git_util.py` `GitRepo` (import already try/except-guarded);
  `runtime/app_session.py` instantiates `GitRepo` for the deploy flow.
- Note: pulls `gitdb` + `smmap`; historically a notable CVE surface. GitPython cold
  import adds ~170ms.

#### `cachetools` (Medium, Medium, Medium) — **Removed**

Only `TTLCache` is used. Implemented as a clean ~130-line internal `TTLCache`
(`runtime/caching/ttl_cache.py`) preserving TTL eviction, max-size, LRU-on-read, and
the external-lock thread-safety assumptions callers rely on. See
[Learnings](#learnings-from-implementation) for the exact parity requirements.

- Usage: `runtime/caching/storage/in_memory_cache_storage_wrapper.py`;
  `runtime/memory_session_storage.py`; `runtime/caching/ttl_cleanup_cache.py`.
- Note: small pure-Python package, no sub-dependencies.

#### `blinker` (Medium, Medium, Medium) — **Removed**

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

#### `toml` (Medium, High, Medium) — **Removed**

Reads use stdlib `tomllib`. Writes do not use a third-party package:
`streamlit/toml_writer.py` serializes `credentials.toml` and `streamlit config
show` assignments. `tomli-w` was added when `toml` was dropped, then removed.

- Reads: `config.py`, `config_util.py`, `runtime/secrets.py`,
  `runtime/credentials.py`, `components/v2/manifest_scanner.py`.
- Writes: `config_util.py` and `runtime/credentials.py` call `toml_writer.dumps`.
- PRs: [#17315](https://github.com/streamlit/streamlit/pull/17315) (drop `toml`;
  reads → `tomllib`; writes → `tomli-w`),
  [#17342](https://github.com/streamlit/streamlit/pull/17342) (`tomli-w` →
  `toml_writer`).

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
| `typing-extensions` | Still required directly and by starlette/anyio after the Python 3.10 drop. No removal benefit. |
| `protobuf` | Foundational to all client-server communication. Not removable. |
| `pyarrow` | Fundamental to how tabular data is sent to the frontend. Not removable. |
| `pandas` | Deeply integrated across the data layer. Not realistically removable (narwhals only abstracts part of it). |
| `numpy` | Core numeric dependency; also pulled transitively by pandas/pyarrow. Removing the pin shrinks nothing. |

## Method & caveats

Rankings combine three axes from a static import/usage scan of `lib/streamlit`:
feasibility to remove, engineering effort, and how much the change reduces the
**installed** dependency tree (net-new packages, not transitive re-pins).

Original suggested order: (1) move `pydeck`, `tenacity`, `httptools`, `watchdog` to
optional/perf extras; (2) drop `requests` (→ `urllib`) and `gitpython`; (3) replace
`cachetools`/`blinker`; then evaluate the larger `altair` and `toml` efforts.
`tenacity`, `httptools`, `gitpython`, `cachetools`, `blinker`, and `toml` are done.
`pydeck`, `watchdog`, and `requests` are not. `httptools` remains available via
the `performance` extra; a default install does not pull it.

Remaining work, roughly by ROI: `pydeck` (move to optional extra) → `watchdog`
(trivial, move to optional — mind the polling-fallback CPU trade-off) → `requests`
(→ `urllib`) → `altair` (largest supply-chain win, but a big Vega-Lite rewrite) →
`pillow` / `itsdangerous` / `packaging` (lower ROI or higher risk). Any change
needs min-version + e2e validation (see the pyproject note about
`make update-min-deps`).
