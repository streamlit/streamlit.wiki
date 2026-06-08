# Backend Performance Ideas - Combined Ranking by ROI

This document consolidates performance improvement ideas from multiple investigation efforts, ranked by Return on Investment (ROI). ROI considers: performance impact, implementation complexity, risk, and frequency of the affected operation.

**Note**: Several high-impact optimizations are already implemented in the current codebase (marked with ✅).

---

## TIER 1: Critical Impact (Must-Have)

| Rank | Idea | Speedup | Impact | Status |
|------|------|---------|--------|--------|
| ~~1~~ | ~~Background external IP fetch~~ | ~~5000x+~~ | ~~Eliminates 5-10 second UI freezes~~ | ✅ Implemented |
| ~~2~~ | ~~Reduce message flush sleep (10ms→1ms)~~ | ~~10x cycle throughput~~ | ~~Every message delivered to frontend~~ | ✅ Implemented |
| ~~3~~ | ~~httptools + uvloop explicitly~~ | ~~-55% initial load~~ | ~~Faster HTTP parsing~~ | ✅ Already in codebase |

---

## TIER 2: High ROI (Low Complexity, High Impact)

| Rank | Idea | Speedup | Impact | Status |
|------|------|---------|--------|--------|
| ~~4~~ | ~~Cache `inspect.getfullargspec()`~~ | ~~42x~~ | ~~Saves ~4.5µs per st.* command~~ | ✅ Already in codebase |
| ~~5~~ | ~~Double serialization fix in `as_widget_states()`~~ | ~~2-19x~~ | ~~50% call reduction~~ | ✅ Already in codebase |
| ~~6~~ | ~~Switch MD5 to faster hash~~ | ~~10-27x~~ | ~~All hashing operations~~ | ✅ Using blake2b |
| ~~7~~ | ~~Optimize stats endpoint memory~~ | ~~612-361,600x~~ | ~~Eliminates **multi-second blocking** on stats~~ | ✅ Implemented |
| ~~8~~ | ~~Fast media file fingerprinting~~ | ~~7-379x~~ | ~~Every st.image, st.audio, st.video~~ | ✅ Implemented |
| **9** | Replace json with orjson in hot paths | 2-4x | Widget states, chart specs, components | Pending |
| ~~10~~ | ~~Optimize path security middleware~~ | ~~6x fast-path~~ | ~~Health checks, static files, uploads~~ | ✅ Implemented |

---

## TIER 3: Medium ROI (Good Gains, Moderate Complexity)

| Rank | Idea | Speedup | Impact | Status |
|------|------|---------|--------|--------|
| **11** | Optimize ForwardMsg partial hashing | 4-40x | Large messages >100KB (dataframes, images) | Pending |
| **12** | Reference counting for orphaned files | 9-245x | Every script rerun (no-orphan case) | Pending |
| ~~13~~ | ~~Direct Arrow conversion paths~~ | ~~2-13x~~ | ~~Polars, dict/list data to Arrow~~ | ✅ Implemented |
| **14** | Batch WebSocket message sends | 3-6% typical, 65% burst | Message throughput under load | Pending |
| **15** | Optimize fragment deepcopy | 1.91x | Fragment declaration and reruns | Pending |
| **16** | Incremental pickle verification | 2.3-2.8x | Apps with `enforceSerializableSessionState` | Pending |
| **17** | Bypass SessionMiddleware for static assets | P0 | Skip cookie parsing for `/static/` | Pending |
| **18** | Remove asyncio.sleep(0) per-message | ~15-20µs/msg | Batch message sends (many elements) | Pending |
| **19** | Session state deserialization caching | 1.1-1.6x | Widget value access | Pending |

---

## TIER 4: Low ROI (Minor/Situational Gains)

| Rank | Idea | Speedup | Impact | Status |
|------|------|---------|--------|--------|
| **20** | WebSocket subprotocol parsing | 30% (~66ns) | Per WebSocket connection | Pending |
| ~~21~~ | ~~Use __slots__ in hot dataclasses~~ | ~~25% memory~~ | ~~Memory reduction, no speed change~~ | ✅ Implemented |
| **22** | Read script file outside lock | 1.1x | Concurrent script loads (NFS benefits) | Pending |
| ~~23~~ | ~~Reduce AnyIO thread limiter (40→28)~~ | ~~-30% threads~~ | ~~Lower peak memory during static serving~~ | ✅ Implemented |
| **24** | Use orjson for cookie parsing | 3-5x | WebSocket connection setup (~2µs saved) | Pending |
| **25** | ForwardMsgQueue clear optimization | No measurable | Code clarity only | Pending |
| **26** | Add ETag for static files | Minor | SPA 304 responses | Pending |
| **27** | WebSocket queue depth metrics | N/A | Observability/instrumentation | Pending |
| **28** | Log uvicorn backends | N/A | Debugging visibility | Pending |
| **29** | Warn when performance extras missing | N/A | User guidance | Pending |

---

## TIER 5: Skipped / Not Viable

| Idea | Reason |
|------|--------|
| Cache config.get_option() | Already fast (~165ns/call), negative ROI |
| Pre-compile XSRF token regex | No regex used; string ops already optimal |
| Lazy import optimization | Already optimal, <1ms potential savings |
| memoryview for protobuf | ByteSize() ~= SerializeToString() |
| Optimize CORS headers | ~1µs/req is negligible |
| Avoid double protobuf serialization | ByteSize() has same cost as serialize |
| Cache ForwardMsgQueue delta_key | ~5-7µs savings not worth complexity |
| Reduce lock contention in MediaFileManager | No pure-read ops exist |
| Optimize hash stack with deque | OrderedDict already optimal |
| Cache ForwardMsg serialization bytes | Hash and send need different serializations |
| File watcher mtime optimization | Already implemented in current code |
| Batch message sends per session | Duplicate of other batching ideas |

---

## Executive Summary: Top 9 Remaining High-ROI Ideas

Excluding already-implemented optimizations:

| Rank | Idea | Why It Matters |
|------|------|----------------|
| **1** | orjson in hot paths | 2-4x JSON ops (Widget state, charts) |
| **2** | ForwardMsg partial hashing | 4-40x for large messages (Dataframes, images) |
| **3** | Reference counting for orphaned files | 9-245x for no-orphan case (Common case) |
| **4** | Batch WebSocket message sends | 65% burst improvement |
| **5** | Optimize fragment deepcopy | 1.91x for fragment operations |
| **6** | Incremental pickle verification | 2.3-2.8x for enforceSerializableSessionState |
| **7** | Bypass SessionMiddleware for static | Skip cookie parsing for /static/ |
| **8** | Remove asyncio.sleep(0) per-message | ~15-20µs/msg saved |
| **9** | Session state deserialization caching | 1.1-1.6x for widget access |

---

## Already Implemented in Codebase

| Idea | Location | Implementation |
|------|----------|----------------|
| httptools dependency | `lib/pyproject.toml:91` | Explicit dependency |
| uvloop dependency | `lib/pyproject.toml:130` | Explicit dependency (non-Windows) |
| Cache inspect.getfullargspec() | `metrics_util.py:495` | `_get_arg_keywords_cached()` with LRU cache |
| as_widget_states() double call fix | `session_state.py:308` | Walrus operator `(s := self.get_serialized(...))` |
| MD5 → faster hash | `util.py:74` | Using `hashlib.blake2b(digest_size=16)` |
| Background external IP fetch | `net_util.py` | Background thread prefetch at startup |
| Reduce message flush sleep | `runtime.py` | Changed from 10ms to 1ms sleep interval |
| Fast media file fingerprinting | `memory_media_file_storage.py` | blake2b + partial hashing for large files |
| Path security middleware fast-path | `starlette_path_security_middleware.py` | Early return for safe prefixes |
| Direct Arrow conversion paths | `dataframe_util.py` | Direct Polars/dict/list to Arrow conversion |
| Reduce AnyIO thread limiter | `starlette_server_config.py:60` | `ANYIO_STATIC_FILE_THREAD_TOKENS = 28` |
| Use __slots__ in hot dataclasses | `session_state.py` | `slots=True` on 5 non-generic dataclasses (Serialized, Value, WStates, KeyIdMapper, SessionState) |
| Stats endpoint memory measurement | `session_state.py`, `memory_uploaded_file_manager.py`, `cache_resource_api.py`, `config.py` | Fast proxy stats by default, exact recursive sizing behind `server.enableExpensiveMemoryStats`, and pre-computed uploaded-file byte totals |

---

## Source Files

- **File 1**: Server/Starlette focus (uvicorn, WebSocket, middleware optimizations)
- **File 2**: Runtime focus (fragment, session state, ForwardMsgQueue, hashing)
- **Files 3-5**: Mixed focus (widget states, Arrow conversion, media files, stats endpoint)

---

## Implementation Guide

Detailed implementation guidance for each pending optimization.

**Note**: Items marked ✅ are already implemented. Their implementation details below are kept for reference.

---

### ✅ #1: Background External IP Fetch (IMPLEMENTED)

**Problem**: `is_url_from_allowed_origins()` calls `net_util.get_external_ip()` synchronously during WebSocket handshakes with a 5-second timeout. On slow networks or when the external IP service is unresponsive, this causes 5-10 second UI freezes.

**Target Files**:
- `lib/streamlit/net_util.py`
- `lib/streamlit/web/bootstrap.py`

**Implementation**:
1. Add module-level cache variables in `net_util.py`:
   ```python
   _external_ip: str | None = None
   _external_ip_fetched: bool = False
   _external_ip_lock = threading.Lock()
   ```
2. Create `start_external_ip_prefetch()` that spawns a background thread to fetch the IP at startup
3. Update `get_external_ip()` to use double-checked locking: return cached value if available, else fall back to synchronous fetch
4. Call `start_external_ip_prefetch()` early in `bootstrap.run()` and `bootstrap.run_asgi_app()`

**Key Considerations**:
- Thread-safe access to cached IP
- Graceful fallback if prefetch hasn't completed
- Idempotent prefetch (don't spawn multiple threads)

---

### ✅ #2: Reduce Message Flush Sleep (10ms → 1ms) (IMPLEMENTED)

**Problem**: The runtime's message flush loop in `runtime.py` has `await asyncio.sleep(0.01)` (10ms) between session flushes, adding unnecessary latency to message delivery.

**Target Files**:
- `lib/streamlit/runtime/runtime.py` (~line 673)

**Implementation**:
```python
# Before:
await asyncio.sleep(0.01)  # 10ms

# After:
await asyncio.sleep(0.001)  # 1ms
```

**Key Considerations**:
- The loop already has backpressure via `asyncio.wait()` on `need_send_data`
- 1ms still yields to event loop (prevents CPU spinning)
- Could go lower (0.0001 or 0) if testing shows no issues

---

### ✅ #7: Optimize Stats Endpoint Memory Measurement (IMPLEMENTED)

**Problem**: The `/_stcore/metrics` stats endpoint uses `pympler.asizeof()` to measure session state, which traverses the entire object graph and can block for seconds on large states.

**Target Files**:
- `lib/streamlit/runtime/state/session_state.py`
- `lib/streamlit/runtime/memory_uploaded_file_manager.py`
- `lib/streamlit/runtime/caching/cache_resource_api.py`
- `lib/streamlit/config.py`

**Implementation**:
1. **MemoryUploadedFileManager**: Add `_total_bytes` counter, increment on `add_file()`, decrement on `remove_file()`. Return pre-computed value in `get_stats()`.
2. **SessionState**: Add config option `server.enableExpensiveMemoryStats` (default: False). When False, return item count as proxy instead of `asizeof()`.
3. Update `get_stats()` methods to check config and return fast proxy or expensive measurement.

**Key Considerations**:
- Track bytes incrementally during mutations
- Handle file replacement (decrement old, increment new)
- Config-gate expensive operations for users who need accurate measurements

---

### ✅ #8: Fast Media File Fingerprinting (IMPLEMENTED)

**Problem**: Every `st.image`, `st.audio`, `st.video` hashes the entire byte payload with SHA-224. For large media files (10MB+), this takes ~3ms.

**Target Files**:
- `lib/streamlit/runtime/memory_media_file_storage.py`

**Implementation**:
1. Use `hashlib.blake2b` (already in codebase) instead of SHA-224 for ~7x speedup
2. For files >1MB, use partial hashing: `length + first_64KB + last_16KB`
   ```python
   if len(data) > 1_048_576:  # 1MB
       hash_input = f"{len(data)}:".encode() + data[:65536] + data[-16384:]
   else:
       hash_input = data
   ```
3. Include mimetype and filename in final hash for correct deduplication

**Key Considerations**:
- Partial hashing has theoretical collision risk (identical length+head+tail but different middle)
- In practice, extremely unlikely for real media files due to compression artifacts
- 80KB sample provides substantial coverage

---

### #9: Replace json with orjson in Hot Paths

**Problem**: Standard library `json` is used for widget state serialization, chart specs, and component data. orjson is 2-4x faster.

**Target Files**:
- `lib/streamlit/runtime/state/session_state.py`
- `lib/streamlit/elements/vega_charts.py`
- `lib/streamlit/elements/arrow.py`
- `lib/streamlit/components/v2/bidi_component/serialization.py`

**Implementation**:
1. Create `lib/streamlit/json_util.py`:
   ```python
   try:
       import orjson
       def dumps(obj) -> str:
           return orjson.dumps(obj, option=orjson.OPT_NON_STR_KEYS).decode()
       def loads(s):
           return orjson.loads(s)
   except ImportError:
       import json
       dumps = json.dumps
       loads = json.loads
   ```
2. Replace `json.dumps/loads` calls in hot paths with `json_util.dumps/loads`
3. orjson is already an optional dependency (used by plotly)

**Key Considerations**:
- orjson returns `bytes`, need `.decode()` for string output
- Use `OPT_NON_STR_KEYS` to handle integer dict keys like standard json
- orjson.JSONDecodeError inherits from json.JSONDecodeError (compatible)

---

### ✅ #10: Optimize Path Security Middleware (IMPLEMENTED)

**Problem**: `PathSecurityMiddleware` runs `is_unsafe_path_pattern()` on every HTTP request. Many routes (health checks, static files) are known-safe and don't need validation.

**Target Files**:
- `lib/streamlit/web/server/starlette/starlette_path_security_middleware.py`

**Implementation**:
1. Define safe prefixes at module level:
   ```python
   _SAFE_PATH_PREFIXES = (
       "/_stcore/health",
       "/_stcore/script-health-check",
       "/_stcore/metrics",
       "/_stcore/host-config",
       "/_stcore/upload_file/",
       "/static/",
   )
   ```
2. Add early return in `__call__`:
   ```python
   if path.startswith(_SAFE_PATH_PREFIXES):
       await self.app(scope, receive, send)
       return
   ```

**Key Considerations**:
- Do NOT include routes that accept user-supplied file paths: `/_stcore/bidi-components/`, `/component/`, `/app/static/`, `/media/`
- These routes use internal IDs or are served by StaticFiles with its own security

---

### #11: Optimize ForwardMsg Partial Hashing

**Problem**: Every ForwardMsg is fully serialized for hashing. For large messages (>100KB), this is expensive.

**Target Files**:
- `lib/streamlit/runtime/forward_msg_cache.py`

**Implementation**:
1. Add constants:
   ```python
   _PARTIAL_HASH_THRESHOLD = 102400  # 100KB
   _PARTIAL_HASH_HEAD = 65536  # 64KB
   _PARTIAL_HASH_TAIL = 16384  # 16KB
   ```
2. In `populate_hash_if_needed()`, for messages > threshold:
   ```python
   serialized = msg.SerializeToString()
   if len(serialized) > _PARTIAL_HASH_THRESHOLD:
       hash_input = msg_type.encode() + struct.pack('>Q', len(serialized)) + serialized[:_PARTIAL_HASH_HEAD] + serialized[-_PARTIAL_HASH_TAIL:]
   ```

**Key Considerations**:
- Include message type + size + 80KB of content for collision resistance
- Small messages (<100KB) should still use full hash (partial has overhead)

---

### #12: Reference Counting for Orphaned Files

**Problem**: `remove_orphaned_files()` iterates all stored files O(N) on every script run to find files with no references.

**Target Files**:
- `lib/streamlit/runtime/media_file_manager.py`

**Implementation**:
1. Add tracking structures:
   ```python
   _file_ref_counts: dict[str, int] = {}
   _zero_ref_files: set[str] = set()
   ```
2. Add helpers:
   - `_increment_ref_count(file_id)`: increment count, remove from zero-ref set
   - `_decrement_ref_count(file_id)`: decrement count, add to zero-ref set when zero
3. Update `add()`, `add_deferred()`, `clear_session_refs()` to maintain ref counts
4. Update `_get_inactive_file_ids()` to return copy of `_zero_ref_files` (O(1))

**Key Considerations**:
- All operations must be protected by existing `_lock`
- Handle file replacement at same (session, coord)

---

### ✅ #13: Direct Arrow Conversion Paths (IMPLEMENTED)

**Problem**: Most data goes through Pandas before Arrow conversion, even when direct conversion is possible.

**Target Files**:
- `lib/streamlit/dataframe_util.py`

**Implementation**:
In `convert_anything_to_arrow_bytes()`, add direct paths before Pandas fallback:
1. **Polars DataFrame**: `data.to_arrow()`
2. **Polars Series**: `data.to_frame().to_arrow()`
3. **Dict with numpy arrays**: `pa.table(data)` (after validating consistent lengths)
4. **List of dicts**: `pa.Table.from_pylist(data)`

```python
if is_polars_dataframe(data):
    try:
        return data.to_arrow().serialize().to_pybytes()
    except Exception:
        pass  # Fall through to Pandas path
```

**Key Considerations**:
- Wrap all direct paths in try/except for graceful fallback
- No Polars dependency required (type check uses string matching)

---

### #14: Batch WebSocket Message Sends

**Problem**: The WebSocket sender task sends messages one at a time, yielding between each send.

**Target Files**:
- `lib/streamlit/web/server/starlette/starlette_websocket.py`

**Implementation**:
In `StarletteSessionClient._sender()`:
```python
async def _sender(self) -> None:
    while True:
        payload = await self._send_queue.get()  # Blocking get

        # Drain additional ready messages (non-blocking)
        payloads = [payload]
        try:
            while True:
                payloads.append(self._send_queue.get_nowait())
        except asyncio.QueueEmpty:
            pass

        # Send all without yielding between
        for p in payloads:
            await self._websocket.send_bytes(p)
```

**Key Considerations**:
- Near-zero overhead (~75ns per item drained)
- Messages still sent in FIFO order
- Most benefit during burst loads (65% improvement)

---

### #15: Optimize Fragment Deepcopy

**Problem**: `fragment.py` calls `deepcopy(ctx.cursors)` and `deepcopy(context_dg_stack.get())` on every fragment declaration and run.

**Target Files**:
- `lib/streamlit/runtime/fragment.py`
- `lib/streamlit/cursor.py`
- `lib/streamlit/delta_generator.py`

**Implementation**:
1. Add `__copy__` methods to `SparseList`, `RunningCursor`, `LockedCursor` in `cursor.py`
2. Add `__copy__` method to `DeltaGenerator` in `delta_generator.py`
3. Replace `deepcopy()` calls with `copy.copy()` in fragment.py

**Key Considerations**:
- Cursor objects have mostly immutable data that can be shared
- Only mutable state (`_index`, `_transient_index`) needs copying
- Add fallback to `deepcopy()` for mock objects in tests

---

### #16: Incremental Pickle Verification

**Problem**: When `runner.enforceSerializableSessionState` is enabled, every session state value is pickled on every rerun.

**Target Files**:
- `lib/streamlit/runtime/state/session_state.py`

**Implementation**:
1. Add tracking dict: `_verified_serializable: dict[str, int] = {}`
2. In `_check_serializable()`:
   - Skip primitives (int, str, float, bool, None, bytes)
   - Track verified `(key, id(value))` pairs
   - Skip re-verification when value identity unchanged
   - Clean up stale entries for removed keys

**Key Considerations**:
- Clear verification cache on `clear()` and `__delitem__()`
- Use `id()` for identity check (not equality)

---

### #17: Bypass SessionMiddleware for Static Assets

**Problem**: Static assets under `/static/` go through SessionMiddleware even though they don't need cookies.

**Target Files**:
- `lib/streamlit/web/server/starlette/starlette_app.py`
- Create `lib/streamlit/web/server/starlette/starlette_session_middleware.py`

**Implementation**:
Create `SelectiveSessionMiddleware`:
```python
class SelectiveSessionMiddleware:
    def __init__(self, app, **session_kwargs):
        self._session_middleware = SessionMiddleware(app, **session_kwargs)
        self._app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope.get("path", "").startswith("/static/"):
            await self._app(scope, receive, send)
            return
        await self._session_middleware(scope, receive, send)
```

---

### #18: Remove asyncio.sleep(0) Per-Message

**Problem**: The runtime yields `await asyncio.sleep(0)` after sending EVERY individual message, causing excessive scheduler churn.

**Target Files**:
- `lib/streamlit/runtime/runtime.py` (~line 668-669)

**Implementation**:
Remove the per-message sleep. The existing `await asyncio.sleep(0.001)` at the end of each flush cycle provides sufficient yielding.

```python
# Before:
for msg in msg_list:
    self._send_message(active_session_info, msg)
    await asyncio.sleep(0)  # REMOVE THIS

# After:
for msg in msg_list:
    self._send_message(active_session_info, msg)
# Single yield at end of cycle is sufficient
```

---

### #19: Session State Deserialization Caching

**Problem**: In `WStates.__getitem__`, values are deserialized from protobuf on every access, even though results are cached in a `Value` wrapper.

**Target Files**:
- `lib/streamlit/runtime/state/session_state.py`

**Implementation**:
1. Add `_deserialized_cache: dict[str, Any] = {}` to `WStates`
2. In `__getitem__`, check cache first:
   ```python
   _sentinel = object()
   cached = self._deserialized_cache.get(k, _sentinel)
   if cached is not _sentinel:
       return cached
   ```
3. Populate cache after deserializing
4. Invalidate cache on `__setitem__`, `__delitem__`, `set_widget_from_proto`, etc.

---

### #20: WebSocket Subprotocol Parsing Optimization

**Problem**: `_parse_subprotocols()` uses `split()` which creates intermediate lists.

**Target Files**:
- `lib/streamlit/web/server/starlette/starlette_websocket.py`

**Implementation**:
Use `str.partition()` instead of `split()`:
```python
def _parse_subprotocols(headers):
    raw = headers.get("sec-websocket-protocol")
    if not raw:
        return None, None, None

    first, _, rest1 = raw.partition(",")
    second, _, rest2 = rest1.partition(",")
    third, _, _ = rest2.partition(",")

    return (first.strip() or None, second.strip() or None, third.strip() or None)
```

---

### ✅ #21: Use __slots__ in Hot Dataclasses (IMPLEMENTED)

**Problem**: Frequently-instantiated dataclasses use dict-based attribute storage.

**Target Files**:
- `lib/streamlit/runtime/state/session_state.py`
- `lib/streamlit/runtime/state/common.py`

**Implementation**:
Added `slots=True` to 5 of 7 target dataclasses in `session_state.py`:
- `Serialized`, `Value` (frozen)
- `WStates`, `KeyIdMapper`, `SessionState` (mutable)

**Python 3.10 Compatibility Note**:
`WidgetMetadata` and `RegisterWidgetResult` in `common.py` could not receive `slots=True` due to a Python 3.10 limitation: combining `Generic[T]` + `frozen=True` + `slots=True` causes `TypeError: super(type, obj): obj must be an instance or subtype of type` when the typing module tries to set `__orig_class__` on frozen slotted instances. This was fixed in Python 3.11+.

---

### #22: Read Script File Outside Lock

**Problem**: Script files are read while holding a global lock in `script_cache.py`, causing contention.

**Target Files**:
- `lib/streamlit/runtime/scriptrunner/script_cache.py`

**Implementation**:
Use double-checked locking:
```python
def get_bytecode(self, script_path):
    # First check (lockless)
    bytecode = self._cache.get(script_path)
    if bytecode is not None:
        return bytecode

    # Read and compile outside lock
    with open_python_file(script_path) as f:
        filebody = f.read()
    bytecode = compile(filebody, script_path, "exec")

    # Second check (locked)
    with self._lock:
        existing = self._cache.get(script_path)
        if existing is not None:
            return existing
        self._cache[script_path] = bytecode
    return bytecode
```

---

### ✅ #23: Reduce AnyIO Thread Limiter (40 → 28) (IMPLEMENTED)

**Problem**: AnyIO's default thread limiter allows 40 concurrent threads for static file serving, which is excessive.

**Target Files**:
- `lib/streamlit/web/server/starlette/starlette_app.py`

**Implementation**:
Set limiter at startup:
```python
def _set_anyio_thread_limiter():
    from anyio import to_thread
    to_thread.current_default_thread_limiter().total_tokens = 28
```
Call during lifespan startup in `create_starlette_app()`.

---

### #24-29: Lower Priority Items

These items have minimal impact and straightforward implementations. Refer to the original investigation documents for details:

- **#24 orjson for cookies**: Same pattern as #9, but in `starlette_websocket.py`
- **#25 ForwardMsgQueue clear**: Add early return for empty queue case
- **#26 ETag for static files**: Configure StaticFiles with `check_dir=False`
- **#27 WebSocket queue metrics**: Implement `StatsProvider` protocol, track queue depth
- **#28 Log uvicorn backends**: Add DEBUG log after `uvicorn_config.load()`
- **#29 Warn on missing extras**: Check for orjson/uvloop at startup, log warning if missing
