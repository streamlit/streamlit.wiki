# Generic Non-Rerun Request/Response Scaffolding

## Context

Streamlit's existing deferred file download feature demonstrates the pattern for non-rerun server communication: frontend sends a request, backend executes work without triggering a script rerun, and responds with typed data. This pattern is currently one-off and tightly coupled to the media file manager.

Multiple upcoming features need the same pattern:
- **Lazy dataframe chunk loading**: Request row chunks without rerunning the script
- **Server-side text input validation**: Validate user input against server-side functions
- **Server-side autocompletion**: Fetch suggestions from server-side completers

This implementation creates reusable scaffolding that:
1. Supports multiple request types via typed protocol messages
2. Centralizes request/response lifecycle management (timeouts, cleanup, error handling)
3. Allows feature-specific handlers to own payload semantics
4. Maintains backward compatibility with existing deferred downloads

## Approach

**Design decisions:**
- **Unified proto messages**: Single `NonRerunRequest`/`NonRerunResponse` with `oneof` payloads (extensible, minimal proto surface)
- **Single frontend registry**: One `NonRerunRequestClient` class manages all request types (simpler state, centralized timeout/cleanup)
- **Async backend dispatcher**: Handler protocol with `asyncio.to_thread` for blocking work (follows existing pattern)
- **Backward compatible**: Keep existing `deferred_file_request` working; migration is optional

## Implementation

### Phase 1: Proto Messages

**File: `proto/streamlit/proto/BackMsg.proto`**

Add to existing file:
```protobuf
message BackMsg {
  oneof type {
    // ... existing fields ...
    NonRerunRequest non_rerun_request = 19;
  }
}

// Generic non-rerun request container
message NonRerunRequest {
  string request_id = 1;
  string session_id = 2;
  
  oneof payload {
    DeferredFileRequestPayload deferred_file = 3;
    // Future: dataframe_chunk, validation, autocomplete
  }
}

message DeferredFileRequestPayload {
  string file_id = 1;
}
```

**File: `proto/streamlit/proto/ForwardMsg.proto`**

Add to existing file:
```protobuf
message ForwardMsg {
  oneof type {
    // ... existing fields ...
    NonRerunResponse non_rerun_response = 27;
  }
}

message NonRerunResponse {
  string request_id = 1;
  string error_msg = 2;
  
  oneof payload {
    DeferredFileResponsePayload deferred_file = 3;
    // Future: dataframe_chunk, validation, autocomplete
  }
}

message DeferredFileResponsePayload {
  string url = 1;
}
```

### Phase 2: Frontend Request Client

**New file: `frontend/lib/src/NonRerunRequestClient.ts`**

Core class that manages:
- Request ID generation (UUID v4)
- Pending request map with promise resolvers
- Timeout handling (30s default, configurable per-request)
- Cleanup on disconnect/session reset

Key methods:
- `request<T>(payloadField, payload, timeoutMs?)` - Send request, return Promise
- `onResponse(response)` - Handle incoming response
- `cleanup()` - Reject all pending requests

**New file: `frontend/lib/src/components/core/NonRerunContext.tsx`**

Context provider to expose the client to components.

**Modify: `frontend/app/src/App.tsx`**

- Create `NonRerunRequestClient` instance
- Handle `nonRerunResponse` ForwardMsg
- Call `cleanup()` on disconnect

### Phase 3: Backend Handler System

**New file: `lib/streamlit/runtime/non_rerun_handler.py`**

Handler protocol and dispatcher:
```python
class NonRerunHandler(Protocol):
    async def handle(self, request, session_id) -> NonRerunResponse: ...

class NonRerunRequestDispatcher:
    def register(self, payload_type: str, handler: NonRerunHandler): ...
    async def dispatch(self, request, session_id) -> NonRerunResponse: ...
```

Built-in handler:
```python
class DeferredFileHandler:
    async def handle(self, request, session_id) -> NonRerunResponse:
        # Wraps existing execute_deferred with asyncio.to_thread
```

**Modify: `lib/streamlit/runtime/app_session.py`**

- Create dispatcher in `__init__`
- Register handlers
- Handle `non_rerun_request` BackMsg
- Send response via `_enqueue_forward_msg`

### Phase 4: Migrate DownloadButton (Optional)

Update DownloadButton to use the new client (can be done later):
- Replace `requestDeferredFile` context with `NonRerunContext`
- Use `nonRerunClient.request("deferredFile", {fileId})` instead

## Files to Modify

| File | Change |
|------|--------|
| `proto/streamlit/proto/BackMsg.proto` | Add NonRerunRequest message |
| `proto/streamlit/proto/ForwardMsg.proto` | Add NonRerunResponse message |
| `frontend/lib/src/NonRerunRequestClient.ts` | **New** - Request client class |
| `frontend/lib/src/components/core/NonRerunContext.tsx` | **New** - Context provider |
| `frontend/lib/src/index.ts` | Export new modules |
| `frontend/app/src/App.tsx` | Integrate client, handle response |
| `frontend/app/src/components/StreamlitContextProvider.tsx` | Provide NonRerunContext |
| `lib/streamlit/runtime/non_rerun_handler.py` | **New** - Handler protocol/dispatcher |
| `lib/streamlit/runtime/app_session.py` | Dispatch non_rerun_request |

## Verification

1. **Compile protos**: `make protobuf`
2. **Run Python lints/types**: `make python-lint python-types`
3. **Run frontend lints/types**: `make frontend-lint frontend-types`
4. **Run unit tests**: `make python-tests frontend-tests`
5. **Manual test**: Use `make debug` with an app that uses deferred downloads to verify backward compatibility
6. **Integration test**: Add a simple test that sends a request and receives a response

## Future Extensions

The scaffolding enables adding new request types with minimal changes:

**To add dataframe chunk loading:**
1. Add `DataFrameChunkRequestPayload`/`DataFrameChunkResponsePayload` to protos
2. Create `DataFrameChunkHandler` implementing the handler protocol
3. Register handler in `AppSession._register_non_rerun_handlers()`
4. Frontend calls `nonRerunClient.request("dataframeChunk", payload)`

**To add validation:**
1. Add `ValidationRequestPayload`/`ValidationResponsePayload` to protos
2. Create `ValidationHandler` that executes registered validators
3. TextInput uses debounced calls to `nonRerunClient.request("validation", payload)`
