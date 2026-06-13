# Implementation Plan: Per-user app analytics on the metrics endpoint

> Source of truth: `specs/2026-06-06-user-analytics-metrics/product-spec.md` (PRODUCT SPEC, newer/authoritative).
> Supporting (older, mostly accurate): `agent-wiki/pull-requests/15452/tech-spec.md` (TECH SPEC).
> This plan was written against the **actual current code** (file/line references below), not by copying the tech spec verbatim.

---

## 1. Feature requirements (from the authoritative product spec)

Add an **opt-in** server config option that exposes **per-user app usage analytics** on the
existing `/_stcore/metrics` endpoint, with user identity coming from `st.user`
(populated via `server.trustedUserHeaders`).

- New config option **`server.unsafeMetricsUserAttributes`**: `list[str]`, default `[]`,
  `visibility="hidden"`. It is both the on/off switch and the privacy allow-list of which
  `st.user` keys are attached as labels.
- When **non-empty**, `/_stcore/metrics` gains one new metric family `user_session_events`
  (a counter) labeled with the configured `st.user` attributes plus a `type` discriminator
  label with values `connect`, `reconnect`, `disconnect`, `close`. Example:
  ```
  # HELP user_session_events Total count of session events by type and user.
  # TYPE user_session_events counter
  user_session_events_total{type="connect",email="alice@example.com"} 3
  user_session_events_total{type="reconnect",email="alice@example.com"} 1
  user_session_events_total{type="disconnect",email="alice@example.com"} 2
  user_session_events_total{type="close",email="alice@example.com"} 2
  ```
- **Opens/views**: each fresh websocket connect → `connect`; page reload resuming a session → `reconnect`.
- **Identity** is captured at connect time (only when enabled), cached per session until close
  so `disconnect`/`close` attribute to the right user, and refreshed on `reconnect`.
- **Missing attribute** → empty-string label value (`email=""`); keeps metric shape stable.
- **Filterable** via the existing `?families=user_session_events` query param.
- **Disabled (default)**: zero overhead — nothing read/cached/tracked, family not emitted,
  endpoint output byte-for-byte unchanged.
- **Best-effort / fail-open**: a telemetry error must never break app execution or deny access.
- **Read at startup**; mid-session toggling is unsupported (best-effort, undefined).
- **Privacy**: can expose PII (email) on an unauthenticated endpoint; off by default; the
  `unsafe` prefix is intentional. Endpoint network-layer access control is a host prerequisite,
  out of scope here.
- **Usage stat**: gather a coarse adoption signal that the option is enabled (see §6.7).

Out of scope: per-user duration, in-product UI, cardinality protection/sampling,
per-widget telemetry, anonymization, endpoint auth.

---

## 2. Config-option-name divergence (RESOLVED)

| Spec | Option name |
|------|-------------|
| **Product spec (newer, authoritative)** | `server.unsafeMetricsUserAttributes` ✅ USE THIS |
| Tech spec (older) | `server.metricsUserAttributes` |

**This plan uses `server.unsafeMetricsUserAttributes` everywhere.** The older tech spec's
code snippets all reference `server.metricsUserAttributes`; treat every such reference as
the renamed option. The `unsafe` prefix communicates the PII-on-unauthenticated-endpoint risk
and is required by the product spec.

> No proto changes and no frontend changes are needed. This is a backend-only feature that
> reuses the existing stats/metrics serialization pipeline.

---

## 3. Relevant existing patterns found in the codebase

### 3.1 Config options (`lib/streamlit/config.py`)
- `_create_option(...)` defined at **line 253**; supports `default_val`, `type_`, `multiple`,
  `visibility`, etc.
- **List-option pattern** (`multiple=True`, `default_val=[]`): `server.folderWatchList` at
  **lines 784-795** and `server.folderWatchBlacklist` at **797-811**. With `multiple=True`,
  Click handles multi-value parsing (whitespace-separated env var / repeated CLI flags) — **not**
  JSON.
- **Hidden experimental option** with custom JSON parsing/validation: `server.trustedUserHeaders`
  at **lines 1096-1118** (`type_=str`, `default_val={}`, `visibility="hidden"`).
- **Load-time validation pattern**: `_parse_trusted_user_headers()` at **lines 2902-2949** raises
  `RuntimeError` for bad config; it is registered to run after config parse via
  `on_config_parsed(_parse_trusted_user_headers, lock=True)` at **line 3013**. `_check_conflicts`
  is similarly registered at **line 3009**. This is exactly where reserved-name validation for the
  new option should hook in.
- Duplicate-key validation raising `RuntimeError` (test at `config_test.py:886`) is the model for
  the reserved `type` rejection.

### 3.2 Stats infrastructure (`lib/streamlit/runtime/stats.py`)
- Family-name constants at **lines 24-27** (`SESSION_EVENTS_FAMILY`, `SESSION_DURATION_FAMILY`,
  `ACTIVE_SESSIONS_FAMILY`, `CACHE_MEMORY_FAMILY`). New constant goes here.
- `CounterStat` NamedTuple at **lines 178-221**. It already supports arbitrary `labels: dict[str,str]`.
  `to_metric_str()` (**line 205**) and `marshall_metric_proto()` (**line 212**) **sort labels**
  (`sorted(self.labels.items())`), so label ordering is deterministic — no custom Stat subclass needed.
- `StatsManager.register_provider()` at **lines 329-343** **snapshots `provider.stats_families` once
  at registration** and maps each family → provider. It never re-reads the property. ⇒ the new family
  must be advertised **unconditionally** (gating it on config would drop it from the snapshot when the
  option is empty at startup, and `?families=user_session_events` would then never route to this provider).
- `StatsManager.get_stats()` at **lines 345-388** merges provider results per family.

### 3.3 Session manager (`lib/streamlit/runtime/websocket_session_manager.py`)
- Imports family constants at **lines 30-38** (add `USER_SESSION_EVENTS_FAMILY` here).
- Event-type constants at **lines 54-56**: `_EVENT_TYPE_CONNECT/RECONNECT/DISCONNECT` (no `close`).
- Class `WebsocketSessionManager(SessionManager, StatsProvider)` at **line 59**.
- `stats_families` property at **lines 69-71** (currently 3 families).
- `__init__` at **lines 73-98**: `self._stats_lock = threading.Lock()` (line 91), counters
  `_connect_count/_reconnect_count/_disconnect_count` (92-94), `_session_connect_times` dict (97),
  `_total_session_duration_seconds` (98). New per-user state goes here.
- `connect_session()` at **lines 100-168**:
  - **reconnect branch**: under `with self._stats_lock:` at **lines 137-140**
    (`self._reconnect_count += 1`); `existing_session.id` is the session id.
  - **fresh-connect branch**: under `with self._stats_lock:` at **lines 165-168**
    (`self._connect_count += 1`); `session.id` is the session id.
  - `user_info: UserInfoType` is parameter (line 104) — already available.
- `disconnect_session()` at **lines 170-193**: under `with self._stats_lock:` at **187-189**
  (`self._disconnect_count += 1`). `session_id` is the parameter.
- `close_session()` at **lines 204-226**: two paths —
  - **active-session close** (lines 205-217): under `with self._stats_lock:` at **210-212**.
  - **storage-cleanup close** (lines 221-226): under `with self._stats_lock:` at **225-226**.
- `_accumulate_session_duration()` at **228-236** (pops `_session_connect_times` — model for cleanup,
  but note our identity cache is popped at **close**, not disconnect).
- `get_stats()` at **lines 250-309** builds `result` per family using `family_names is None or X in family_names`.

### 3.4 Metrics endpoint (`lib/streamlit/web/server/starlette/starlette_routes.py`)
- `ROUTE_METRICS` at **line 83**; `_metrics_endpoint` at **lines 415-428**:
  `requested_families = request.query_params.getlist("families")` then
  `runtime.stats_mgr.get_stats(family_names=requested_families or None)`.
- `_stats_to_text()` at **lines 100-119** and `_stats_to_proto()` at **122-152** both **skip empty
  families** (`if not stats: continue`). ⇒ when emission is gated off, returning the family absent or
  with an empty list keeps endpoint output unchanged. **No endpoint changes required.**

### 3.5 User info flow (`lib/streamlit/web/server/starlette/starlette_websocket.py`)
- `_gather_user_info(headers)` at **lines 91-101** builds the dict from `server.trustedUserHeaders`;
  values are `str | bool | None` (a configured-but-absent header → `None`).
- It is merged into `user_info` and passed to `runtime.connect_session(... user_info=user_info ...)`
  at **lines 447-449**. `Runtime.connect_session` forwards `user_info` to
  `self._session_mgr.connect_session(...)` (`runtime.py:427-433`). So the dict reaching the session
  manager can contain `None` values → the helper must coerce `None`/missing to `""` (but must NOT
  coerce other falsy values like `False`).

### 3.6 Provider registration (`lib/streamlit/runtime/runtime.py`)
- The session manager is registered as a StatsProvider at **lines 251-252**
  (`if isinstance(self._session_mgr, StatsProvider): self._stats_mgr.register_provider(self._session_mgr)`).
  No change needed — the new family is picked up via the unconditional `stats_families`.

### 3.7 Usage stats (`lib/streamlit/runtime/metrics_util.py`)
- `create_page_profile_message()` at **lines 722-780** already collects **all manually-set config
  options** into `page_profile.config` (lines 742-755). Setting `server.unsafeMetricsUserAttributes`
  is therefore **automatically captured** as an adoption signal — no extra wiring strictly required.
  See §6.7 for the recommendation.

---

## 4. Files to create / modify

**Modify (source):**
1. `lib/streamlit/config.py` — add `server.unsafeMetricsUserAttributes` option + reserved-name
   load-time validation hook.
2. `lib/streamlit/runtime/stats.py` — add `USER_SESSION_EVENTS_FAMILY` constant.
3. `lib/streamlit/runtime/websocket_session_manager.py` — add `_EVENT_TYPE_CLOSE`, per-user state,
   `_user_labels` helper, recording at the four lifecycle points, advertise family unconditionally,
   gated emission in `get_stats`.

**Modify (tests):**
4. `lib/tests/streamlit/config_test.py` — option parsing (TOML/env/CLI), reserved-name validation.
5. `lib/tests/streamlit/runtime/websocket_session_manager_test.py` — per-user recording/labels/gating.
6. `lib/tests/streamlit/runtime/stats_test.py` — `CounterStat` with combined `type`+identity labels.
7. `lib/tests/streamlit/web/server/starlette/starlette_app_test.py` — endpoint returns new family
   (text + protobuf) when configured.

**Optional:**
8. `e2e_playwright/web_server_test.py` (+ config in `e2e_playwright/web_server.py`) — only if we want
   end-to-end coverage with a real server (see §7).

**NOT touched:** `proto/` (no proto changes), `frontend/` (no frontend changes),
`starlette_routes.py` (family flows through unchanged).

---

## 5. Key decisions & trade-offs

1. **Unconditional family advertising, gated emission.** `register_provider` snapshots
   `stats_families` once. Advertise `USER_SESSION_EVENTS_FAMILY` always so routing works even if the
   option is enabled after registration; gate *emission* inside `get_stats`. Endpoint output stays
   byte-identical while disabled because `_stats_to_text`/`_stats_to_proto` skip empty families.
   - Consequence for tests: `stats_families` length grows to 4 and `get_stats` may return a dict whose
     length is still 3 when disabled. The existing `test_get_stats_returns_correct_format`
     (asserts `len(stats_dict) == 3`) **stays green** because disabled emission omits the family.
     Tests must assert on **absence of emitted series / unchanged output**, NOT on `stats_families`
     excluding the family.
2. **Identity caching & cleanup.** Cache `session_id -> label_tuple` at connect/reconnect; retain until
   `close_session` (unlike `_session_connect_times`, which is popped at disconnect) so the terminal
   `close` event stays attributable. Always `pop` on close (even if disabled at runtime) to avoid
   leaks. Map is bounded by live+disconnected sessions; per-user counter map grows with distinct users
   and is never pruned (acceptable per spec; eviction is a future follow-up).
3. **Fail-open / best-effort.** Wrap the small recording blocks in `try/except` logging at debug level
   so a telemetry error never breaks the connection lifecycle. `_user_labels` itself coerces only
   missing/`None` → `""` (NOT `or ""`, which would corrupt legitimate falsy values).
4. **Finer-grained event set than aggregate.** The new family distinguishes `disconnect` (ws dropped,
   session saved) from `close` (fully torn down) → 4 event types. The existing aggregate
   `session_events` family is unchanged (it still folds active-close into `disconnect`).
5. **Reserved-name validation.** `type` is the discriminator label; reject it in
   `unsafeMetricsUserAttributes` at config load with a clear `RuntimeError` (mirrors
   `_parse_trusted_user_headers`). Belt-and-suspenders: in `get_stats`, build labels as
   `{**dict(user_labels), "type": event_type}` so `type` always wins even if validation is bypassed.
6. **Read config live.** `config.get_option("server.unsafeMetricsUserAttributes")` is a cheap dict
   lookup; reading it per lifecycle event / scrape is fine. Caching on the instance is deferred until
   profiling shows it matters. Startup-only assumption means the gate is effectively constant.
7. **Usage stat.** Adoption is already captured because manually-set options flow into
   `page_profile.config`. No new code strictly required; optionally verify/document this rather than
   adding a redundant explicit metric.

---

## 6. Implementation steps (in order)

### 6.1 `stats.py` — add the family constant
After line 27:
```python
ACTIVE_SESSIONS_FAMILY: Final = "active_sessions"
USER_SESSION_EVENTS_FAMILY: Final = "user_session_events"
```

### 6.2 `config.py` — add the option
Add in the `server` section (e.g. right after `server.trustedUserHeaders`, ~line 1118):
```python
_create_option(
    "server.unsafeMetricsUserAttributes",
    description="""
        Attributes from st.user to expose as labels on per-user analytics metrics
        published at the /_stcore/metrics endpoint.

        Each entry is a key in st.user (typically populated via
        server.trustedUserHeaders). When this list is non-empty, Streamlit emits a
        ``user_session_events`` metric family labeled with these attributes, enabling
        per-user app analytics (opens, unique visitors) for host platforms that scrape
        the metrics endpoint.

        When empty (default), no per-user metrics are emitted and the metrics endpoint
        output is unchanged.

        Warning: configured attribute values (e.g. email) are exposed in plaintext on
        the unauthenticated metrics endpoint. Only enable this in trusted,
        access-controlled environments. The ``unsafe`` prefix is intentional.

        Example: ['email', 'user_name']
    """,
    default_val=[],
    multiple=True,
    visibility="hidden",  # Hidden until reviewed/finalized, mirroring trustedUserHeaders.
)
```
Notes:
- `multiple=True` + `default_val=[]` follows `server.folderWatchList`. Env var/CLI use Click's
  `multiple` semantics (whitespace-separated / repeated flags), **not** JSON.

### 6.3 `config.py` — reserved-name validation at load time
Add a validation function near `_parse_trusted_user_headers` (~line 2950) and register it with the
others (~line 3013). The reserved set is the discriminator label `type`.
```python
_RESERVED_METRICS_USER_ATTRIBUTES: Final = frozenset({"type"})


def _check_metrics_user_attributes() -> None:
    """Reject reserved label names in server.unsafeMetricsUserAttributes.

    ``type`` is the event-type discriminator label on the user_session_events
    family; allowing it as a user attribute would shadow the discriminator.
    """
    attrs = get_option("server.unsafeMetricsUserAttributes")
    if not attrs:
        return
    reserved = sorted(set(attrs) & _RESERVED_METRICS_USER_ATTRIBUTES)
    if reserved:
        raise RuntimeError(
            "server.unsafeMetricsUserAttributes may not include the reserved label "
            f"name(s) {reserved}; 'type' is used as the event-type discriminator."
        )
```
Register (after line 3013):
```python
on_config_parsed(_check_metrics_user_attributes)
```
(No `lock=True` needed — it only reads, it does not mutate config, unlike `_parse_trusted_user_headers`.)

### 6.4 `websocket_session_manager.py` — imports, constant, state
- Add to the stats import (lines 30-38): `USER_SESSION_EVENTS_FAMILY`.
- Add `from streamlit import config` at top (module-level import; the file does not currently import
  config). Verify no circular import — `config` is a low-level module imported widely, so this is safe;
  if a cycle appears, import `config` lazily inside the helper/`get_stats`.
- Add `from collections import defaultdict` import.
- Add event-type constant after line 56:
```python
_EVENT_TYPE_CLOSE: Final = "close"
```
- In `__init__` (after line 98), add:
```python
# Per-user session-event counters, keyed by an ordered tuple of
# (attr_name, attr_value) label pairs -> {event_type: count}. Only populated
# when server.unsafeMetricsUserAttributes is non-empty. Never pruned.
self._user_event_counts: defaultdict[
    tuple[tuple[str, str], ...], defaultdict[str, int]
] = defaultdict(lambda: defaultdict(int))
# Identity cached per session id from connect until close_session, so
# disconnect/close events can be attributed to the connect-time user.
self._session_user_labels: dict[str, tuple[tuple[str, str], ...]] = {}
```

### 6.5 `websocket_session_manager.py` — `_user_labels` helper (fail-open)
Add a method (or module function) on the class:
```python
def _user_labels(
    self, user_info: UserInfoType
) -> tuple[tuple[str, str], ...] | None:
    """Resolve ordered (name, value) label pairs from user_info.

    Returns None when the feature is disabled (option empty). Missing/None
    attributes become "" (but other falsy values are preserved).
    """
    attrs = config.get_option("server.unsafeMetricsUserAttributes")
    if not attrs:
        return None
    return tuple(
        (name, "" if (value := user_info.get(name)) is None else str(value))
        for name in attrs
    )
```
> Note: `UserInfoType` is a `TYPE_CHECKING`-only import already present (lines 45-48). `user_info.get`
> is valid because it's a dict-like mapping at runtime.

### 6.6 `websocket_session_manager.py` — record at lifecycle points
All recording is additive and lives **inside the existing `self._stats_lock` blocks** so the per-user
map stays consistent with the aggregate counters. Wrap each block in a best-effort `try/except`
logging at debug level (NFR fail-open). Suggested edits:

- **Fresh connect** (inside the lock at lines 165-168, after `self._connect_count += 1`):
```python
labels = self._user_labels(user_info)
if labels is not None:
    self._user_event_counts[labels][_EVENT_TYPE_CONNECT] += 1
    self._session_user_labels[session.id] = labels
```
- **Reconnect** (inside the lock at lines 137-140, after `self._reconnect_count += 1`):
```python
labels = self._user_labels(user_info)
if labels is not None:
    self._user_event_counts[labels][_EVENT_TYPE_RECONNECT] += 1
    self._session_user_labels[existing_session.id] = labels
```
- **Disconnect** (inside the lock at lines 187-189, after `self._disconnect_count += 1`):
```python
# Re-check the option so a runtime-disable stops emitting new per-user events.
# Keep the cached labels so a later close can still attribute the close event.
if config.get_option("server.unsafeMetricsUserAttributes"):
    labels = self._session_user_labels.get(session_id)
    if labels is not None:
        self._user_event_counts[labels][_EVENT_TYPE_DISCONNECT] += 1
```
- **Close** — both paths in `close_session` (active-close lock 210-212, storage-close lock 225-226).
  Pop the cache for cleanup regardless of the option, record only while enabled:
```python
labels = self._session_user_labels.pop(session_id, None)
if labels is not None and config.get_option("server.unsafeMetricsUserAttributes"):
    self._user_event_counts[labels][_EVENT_TYPE_CLOSE] += 1
```
> Because `close_session` has two distinct lock blocks (active vs storage), the pop+record snippet
> must be added to **both**. Consider a tiny private helper `_record_close(session_id)` (called inside
> each lock) to avoid duplication — but keep it lock-free internally since the caller holds the lock.

### 6.7 `websocket_session_manager.py` — advertise + emit
- `stats_families` (lines 69-71) → advertise unconditionally:
```python
@property
def stats_families(self) -> Sequence[str]:
    return (
        SESSION_EVENTS_FAMILY,
        SESSION_DURATION_FAMILY,
        ACTIVE_SESSIONS_FAMILY,
        USER_SESSION_EVENTS_FAMILY,
    )
```
- In `get_stats` (after the active_sessions block, before `return result` at line 309), add gated
  emission:
```python
if config.get_option("server.unsafeMetricsUserAttributes") and (
    family_names is None or USER_SESSION_EVENTS_FAMILY in family_names
):
    with self._stats_lock:
        snapshot = {
            labels: dict(events)
            for labels, events in self._user_event_counts.items()
        }
    result[USER_SESSION_EVENTS_FAMILY] = [
        CounterStat(
            family_name=USER_SESSION_EVENTS_FAMILY,
            value=count,
            # `type` must win over any user attribute; unpack user labels first.
            labels={**dict(labels), "type": event_type},
            help="Total count of session events by type and user.",
        )
        for labels, events in snapshot.items()
        for event_type, count in events.items()
    ]
```
> When disabled, the family is simply absent from `result`; `_stats_to_text`/`_stats_to_proto` skip
> empty/absent families, so endpoint output is unchanged.

### 6.8 Usage stat (adoption)
Setting the option is auto-captured via `create_page_profile_message` (manually-set options →
`page_profile.config`). Recommendation: **rely on the existing mechanism** and add a test/assertion or
doc note rather than introducing a redundant explicit metric. If a dedicated coarse signal is later
desired, gather it once at startup via the existing telemetry path — not per event.

---

## 7. Test strategy

### 7.1 `lib/tests/streamlit/runtime/websocket_session_manager_test.py` (class-based `unittest`, mirror existing)
The test class's `connect_session` helper currently hard-codes `user_info={}` (line 67-74). Extend it
to accept an optional `user_info` so per-user tests can pass identities. Wrap option toggling with
`patch("streamlit.config.get_option", ...)` or the project's config patch helper; the existing tests
import from `streamlit.runtime.stats`. New tests:
- **Disabled (default)**: after connects/disconnects/closes, `get_stats()` contains **no**
  `user_session_events` key (or empty list). Assert endpoint-shape stability via absence of emitted
  series. Do **not** assert `stats_families` excludes the family. Confirm
  `test_get_stats_returns_correct_format` (`len == 3`) still passes.
- **Enabled** (`["email"]`): connect → one `connect` series `{type=connect,email=...}` value 1;
  reconnect/disconnect/close increment the right counters with the right labels.
- **Missing attribute** → label value `""`.
- **No authenticated user** (`user_info={}` with attrs set) → all configured labels `""`.
- **Multiple users tracked independently** (alice vs bob distinct label tuples).
- **`?families` filtering**: `get_stats(family_names=["user_session_events"])` returns only that family.
- **Close attribution**: connect → disconnect → close records `connect`, `disconnect`, `close` all
  attributed to the connect-time user (labels retained until close). A session closed while active
  (no prior disconnect) records `connect` + `close` but not `disconnect`.
- **Runtime disable**: connect while enabled (cache populated), then disable; subsequent
  disconnect/close record no per-user event but the cache is still popped on close (no leak).
- **Identity refresh on reconnect**: reconnect with a changed identity attributes later events to the
  new identity.
- **Fail-open**: a malformed `user_info` (e.g. an object whose `.get` raises) does not raise from
  `connect_session`/`disconnect_session`/`close_session`.

### 7.2 `lib/tests/streamlit/runtime/stats_test.py`
- `CounterStat(family_name="user_session_events", value=N, labels={"email": "...", "type": "connect"})`:
  `to_metric_str()` serializes with **sorted** labels (`email` before `type`) and `_total` suffix;
  `marshall_metric_proto` adds sorted labels + counter point. (Confirms combined `type`+identity labels
  serialize correctly.)

### 7.3 `lib/tests/streamlit/config_test.py`
- Option exists with `multiple=True`, `default_val=[]`, `visibility="hidden"`.
- Parses from TOML list.
- Parses from env var via Click `multiple` semantics (whitespace-separated, like
  `server.folderWatchList` — **not** JSON) and from repeated CLI flags.
- **Reserved name**: setting it to a list containing `type` and running
  `config._check_metrics_user_attributes()` raises `RuntimeError` (match on "reserved"/"type"),
  mirroring `test_parse_trusted_user_headers_forbids_duplicate_user_keys` at line 886.
- Non-reserved values pass validation.

### 7.4 `lib/tests/streamlit/web/server/starlette/starlette_app_test.py`
The suite uses a `_DummyRuntime` with a hand-written `get_stats` (lines 90-115). Add a test variant
where the dummy returns a `user_session_events` family and assert:
- Text: `GET /_stcore/metrics` contains `user_session_events_total{...type="connect"...}` and the
  `# TYPE user_session_events counter` / `# HELP ...` lines.
- Protobuf: `Accept: application/x-protobuf` includes the `user_session_events` metric family.
- Filtering: `?families=user_session_events` returns only that family (and `?families=session_events`
  does **not** include it). This confirms the family flows through the unchanged `?families=` filter.

> This endpoint suite mocks the runtime, so it validates serialization/routing, not the session-manager
> recording. The recording is covered by §7.1.

### 7.5 E2E (`e2e_playwright/web_server_test.py`) — optional, recommended-light
Existing metrics e2e tests live here (lines 107-273) with the app/config in `e2e_playwright/web_server.py`.
An e2e test would require configuring `server.unsafeMetricsUserAttributes` (and `trustedUserHeaders`) on
the test server and driving a real websocket connect to produce a labeled series. Given solid unit +
server coverage and that the value-add is mostly integration of config→recording→endpoint, an e2e test
is **warranted but low priority**: add one happy-path check (option set → `/_stcore/metrics?families=user_session_events`
contains `user_session_events_total`) if cheap; otherwise rely on unit + server tests. Run via
`make run-e2e-test web_server_test.py` (never `uv run pytest` for e2e per repo policy).

---

## 8. Validation checklist
- `make check` (format, lint, types, unit tests on changed files).
- Targeted: `uv run pytest lib/tests/streamlit/runtime/websocket_session_manager_test.py`,
  `.../runtime/stats_test.py`, `.../config_test.py`,
  `.../web/server/starlette/starlette_app_test.py`.
- Confirm disabled-default endpoint output is byte-for-byte unchanged (no `user_session_events` lines).
- `make python-types` (new `defaultdict` annotations, `_user_labels` return type).
