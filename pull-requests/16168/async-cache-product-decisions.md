---
author: sfc-gh-lwilby-1
created: 2026-09-03
---

# Async cache decorator product decisions

## Summary

PR [#16168](https://github.com/streamlit/streamlit/pull/16168) enables
`st.cache_data` and `st.cache_resource` to decorate coroutine functions. Calling a
decorated coroutine function returns an awaitable; awaiting it caches the function's
return value instead of the coroutine object.

## Problem

Today, decorating an `async def` does not cache its return value:

- `st.cache_data` attempts to serialize the coroutine object and fails.
- `st.cache_resource` caches the coroutine object, which cannot be awaited again.

The common request in [#8308](https://github.com/streamlit/streamlit/issues/8308) is to
cache ordinary values fetched asynchronously, such as API responses, configuration, and
dataframes. Supporting live clients or connections tied to an event loop is a separate
lifecycle problem tracked in
[#16801](https://github.com/streamlit/streamlit/issues/16801).
[#12076](https://github.com/streamlit/streamlit/issues/12076) demonstrates the problem
in an `st.write_stream` workflow.

## Proposed usage

```python
import asyncio

import streamlit as st


@st.cache_data
async def load_config() -> dict[str, str]:
    await asyncio.sleep(1)
    return {"env": "prod"}


config = asyncio.run(load_config())
st.write(config)
```

## Accepted decisions

### 1. The caller drives foreground coroutine execution

For foreground execution, Streamlit does not create or run an event loop for a decorated
coroutine function. The decorated call returns an awaitable, and the app must drive it
with `await`, `asyncio.run()`, or another standard Python async bridge.

This keeps async cache support independent of persistent session-loop work and matches
ordinary Python coroutine execution. Future background refresh support may use
Streamlit-owned background-task infrastructure to drive refresh coroutines independently
of the caller.

### 2. An unawaited call uses standard Python behavior

If an app calls the decorated function without awaiting or otherwise driving the
returned awaitable, Streamlit does not replace Python's behavior with a custom error.
Python may emit `RuntimeWarning: coroutine was never awaited`.

This preserves the normal `async def` contract and avoids introducing a custom awaitable
only to change the forgotten-`await` failure mode. Documentation should state clearly
that the decorated call must be awaited.

### 3. Background refresh is unsupported

`refresh_mode="background"` is rejected at decoration time for coroutine functions.
The current refresh worker invokes functions synchronously; supporting coroutine
refresh requires explicit execution, cancellation, error, and cache-lifecycle
semantics.

Apps can use `refresh_mode="foreground"`. Async background refresh is tracked in
[#16800](https://github.com/streamlit/streamlit/issues/16800) rather than silently
providing different expiration behavior.

### 4. Same-key concurrent misses share one computation

Concurrent callers for the same missing key use single-flight behavior: one caller
computes the value and peers wait for that computation. This preserves cache
deduplication without blocking an event-loop thread.

If the computing caller raises or is cancelled, waiting callers are awakened and one
may retry. Cancelling a waiter must not cancel the shared computation or other waiters.

### 5. Initial support is for loop-independent return values

The supported use case is caching a coroutine's completed return value. Values should
remain valid independently of the event loop that produced them.

Caching live event-loop-bound clients, connections, or similar resources remains
unsupported and is tracked in
[#16801](https://github.com/streamlit/streamlit/issues/16801). Those objects require
persistent loop ownership and consistent execution on that loop.

### 6. Cache-key errors occur when the call is awaited

Cache-key and argument-hashing errors occur at await time.

Calling a coroutine function does not execute its body. The decorated call therefore
returns an awaitable before Streamlit constructs a cache key. When the caller awaits it,
Streamlit:

1. hashes the function arguments to construct the value key;
2. uses that key to look for a cached value;
3. returns a hit or computes a miss.

If hashing fails, Streamlit cannot identify an entry, so the operation stops before it
can be classified as a cache hit or miss. This is a cache-lookup preparation error, not
a cache miss.

Computing the key when the wrapper is called would surface the error earlier, but it
would make a decorated coroutine perform Streamlit work before it is awaited, unlike a
normal Python coroutine.

### 7. Child-task output is captured without cross-call ordering guarantees

Messages produced by descendant tasks while the cached coroutine is executing are
captured as part of the parent cache entry. They are recorded in the order observed
during that execution and replayed in that order on a cache hit.

Concurrent top-level cached calls have separate capture lists so their messages do not
contaminate one another's cache entries. Those lists are not recombined, so Streamlit
does not preserve or reproduce the original interleaving between independent calls.
Their relative UI ordering remains dependent on coroutine scheduling and may differ
between the initial computations and later cache hits.

This is message-capture isolation, not a general solution for deterministic concurrent
UI writes. Apps that require stable ordering should have concurrent cached functions
return data, join the independent calls with `asyncio.gather()`, and render the results
sequentially in source order after the join:

```python
import asyncio

import streamlit as st


@st.cache_data
async def load_summary(name: str) -> str:
    await asyncio.sleep(1)
    return f"Summary for {name}"


async def main() -> None:
    names = ["Customers", "Revenue"]
    summaries = await asyncio.gather(*(load_summary(name) for name in names))

    for name, summary in zip(names, summaries):
        st.subheader(name)
        st.write(summary)


asyncio.run(main())
```

This join-before-render recommendation is specifically for independent concurrent
top-level cached calls. Descendant tasks awaited within one cached parent remain part of
that parent's message capture and use the parent's capture-order and replay semantics.
Stable concurrent placement such as that provided by parallel fragment containers is
outside this feature's scope.

Use cases that require deterministic concurrent UI placement beyond this recommendation
can be reported in
[#16802](https://github.com/streamlit/streamlit/issues/16802).

### 8. UI output from children that outlive the parent is unsupported

Child tasks must produce their `st.*` messages before the cached parent returns.
Creating a fire-and-forget child that continues afterward and writes to the UI is
unsupported. Streamlit does not guarantee whether that late output appears live or is
included in later cache replays.

For example, this pattern is unsupported:

```python
import asyncio

import streamlit as st


@st.cache_resource
async def load_value() -> int:
    async def detached_child() -> None:
        await asyncio.sleep(1)
        st.write("Late output from detached child")

    asyncio.create_task(detached_child())
    return 42


async def main() -> None:
    value = await load_value()
    st.write(value)
    await asyncio.sleep(2)


asyncio.run(main())
```

Apps should await child tasks within the cached function if their output belongs to its
cache entry. Detached-child output must not be treated as part of the cache entry or as
a mechanism for background UI writes.

### 9. Clearing a cache invalidates older in-flight writes

If `clear()` runs while an async computation is in flight, that computation may still
return its value to its original caller, but it must not repopulate the cleared cache. A
later call recomputes.

Clearing does not cancel or retire the in-flight owner, wake same-key waiters, or start
an immediate replacement computation. Existing and new same-key waiters continue
waiting for the owner. When a healthy owner exits, its stale write is discarded and the
waiters wake; one waiter then claims the retry, computes the replacement value, and
shares it with its peers.

When the app controls all outstanding tasks, awaiting them before clearing is the
simplest pattern:

```python
task = asyncio.create_task(load_data())
data = await task
load_data.clear()
```

However, awaiting every caller must not be required for correctness. Another task or
session may still be computing when the cache is cleared. In this example, the first
call may return `42` to its original caller, but its result belongs to the invalidated
cache generation and must not be written back:

```python
task = asyncio.create_task(load_data())
await computation_started.wait()

load_data.clear()
allow_computation_to_finish.set()

assert await task == 42
assert await load_data() == 42  # Recomputes instead of reading the invalidated result.
```

This makes `clear()` authoritative for write-back without changing ownership of work
already in progress.

### 10. Async-generator functions are rejected

Streamlit rejects `async def` functions containing `yield` at decoration time. An async
generator is a stream, not a single awaitable return value, and caching the generator
object would produce unsafe one-shot reuse behavior.

### 11. Coroutine-introspecting frameworks require an async adapter

Async cache support does not preserve
`inspect.iscoroutinefunction(decorated_function)`. Demand for transparent
coroutine-function detection is tracked in
[#16803](https://github.com/streamlit/streamlit/issues/16803). Directly awaiting the
decorated call remains supported:

```python
@st.cache_data
async def load_data() -> int:
    return 42


value = await load_data()
```

This limitation matters when a framework inspects a callback before deciding whether
to await it. LangChain `RunnableLambda`, LlamaIndex `FunctionTool`, Gradio callbacks,
and MCP tools use this kind of dispatch. Passing the cached function itself may cause
the framework to treat it as synchronous and receive an unawaited coroutine.

Apps can provide a real async adapter that awaits the cached function:

```python
@st.cache_data
async def cached_retrieve(query: str) -> str:
    return await search_service(query)


async def retrieve_callback(query: str) -> str:
    return await cached_retrieve(query)
```

The adapter can be passed to libraries that inspect callbacks:

```python
runnable = RunnableLambda(retrieve_callback)
tool = FunctionTool.from_defaults(fn=retrieve_callback)
```

For decorator-based APIs such as MCP, keep the cached implementation separate from the
registered callback:

```python
@st.cache_data
async def cached_customer(customer_id: int) -> dict:
    return await database.fetch(customer_id)


@mcp.tool()
async def lookup_customer(customer_id: int) -> dict:
    return await cached_customer(customer_id)
```

Calling `inspect.unwrap()` is not a workaround because it returns the original function
and bypasses caching. The explicit async adapter is the supported compatibility pattern;
transparent coroutine introspection is not planned as part of this feature.

### 12. An abandoned computation owner has no automatic timeout

Single-flight behavior has no timeout that starts a duplicate computation if
the owner's thread or event loop is abandoned. Automatic recovery would need a policy
for duplicate work and late writes. Only callers waiting for the same cache key are
affected; other keys and unrelated cache work can continue.

In this release, `clear()` is not an abandoned-owner recovery mechanism. It prevents an
older owner from writing back, but does not cancel or retire that owner, wake its
waiters, or start a replacement while it remains in flight.

Apps should put an appropriate timeout around potentially unbounded I/O inside the
cached coroutine:

```python
@st.cache_data
async def load_data(customer_id: str):
    return await asyncio.wait_for(
        database.fetch(customer_id),
        timeout=30,
    )
```

When the operation times out, the owner raises normally. The cache wrapper releases the
single-flight claim, wakes same-key waiters, and allows a later caller to retry.
Developers should also configure native HTTP or database client timeouts and let
`CancelledError` propagate after cleanup.

Normal exceptions and task cancellation release peers. Owner-loss recovery can be
revisited if a realistic failure remains after these application-level safeguards.

## Out of scope

- Persistent per-session event-loop ownership
  ([#8488](https://github.com/streamlit/streamlit/issues/8488)).
- Caching live event-loop-bound clients or connections
  ([#16801](https://github.com/streamlit/streamlit/issues/16801)).
- Async background refresh
  ([#16800](https://github.com/streamlit/streamlit/issues/16800)).
- Top-level `await` syntax in Streamlit scripts
  ([#8488](https://github.com/streamlit/streamlit/issues/8488)).
- General execution of arbitrary background coroutines
  ([#6687](https://github.com/streamlit/streamlit/issues/6687)).
- Deterministic UI ordering across independent concurrent cached calls
  ([#16802](https://github.com/streamlit/streamlit/issues/16802)).
- Transparent coroutine-function detection after decoration
  ([#16803](https://github.com/streamlit/streamlit/issues/16803)).
