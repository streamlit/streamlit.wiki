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

This mini-spec records the user-facing decisions behind that behavior. It supplements
the PR while decisions are reviewed; it is not a merged Streamlit product spec.

## Problem

Today, decorating an `async def` does not cache its return value:

- `st.cache_data` attempts to serialize the coroutine object and fails.
- `st.cache_resource` caches the coroutine object, which cannot be awaited again.

The common request in [#8308](https://github.com/streamlit/streamlit/issues/8308) is to
cache ordinary values fetched asynchronously, such as API responses, configuration, and
dataframes. Supporting live clients or connections tied to an event loop is a separate
lifecycle problem tracked by
[#12076](https://github.com/streamlit/streamlit/issues/12076).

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

### 1. The caller drives the coroutine

Streamlit does not create or run an event loop for a decorated coroutine function. The
decorated call returns an awaitable, and the app must drive it with `await`,
`asyncio.run()`, or another standard Python async bridge.

This keeps async cache support independent of persistent session-loop work and matches
ordinary Python coroutine execution.

### 2. An unawaited call uses standard Python behavior

If an app calls the decorated function without awaiting or otherwise driving the
returned awaitable, Streamlit does not replace Python's behavior with a custom error.
Python may emit `RuntimeWarning: coroutine was never awaited`.

This preserves the normal `async def` contract and avoids introducing a custom awaitable
only to change the forgotten-`await` failure mode. Documentation should state clearly
that the decorated call must be awaited.

### 3. Background refresh is unsupported initially

`refresh_mode="background"` is rejected at decoration time for coroutine functions.
The current refresh worker invokes functions synchronously; supporting coroutine
refresh requires explicit execution, cancellation, error, and cache-lifecycle
semantics.

Apps can use `refresh_mode="foreground"`. Interest in async background refresh should
be tracked separately rather than silently providing different expiration behavior.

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
unsupported. Those objects require persistent loop ownership and consistent execution
on that loop.

## Proposed decisions awaiting confirmation

### 6. Cache-key errors occur when the call is awaited

Proposed decision: accept cache-key and argument-hashing errors at await time.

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

### 7. Awaited child-task output belongs to the parent cache entry

Proposed decision: when a cached coroutine awaits child tasks, `st.*` messages produced
by those children are captured and replayed as part of the parent cache entry.

Concurrent top-level cached calls remain isolated from one another.

### 8. Output from children that outlive the parent is ignored

Proposed decision: close message capture when the cached parent returns. A
fire-and-forget child that continues afterward must not mutate already-cached replay
messages or add later output to that cache entry.

### 9. Clearing a cache invalidates older in-flight writes

Proposed decision: if `clear()` runs while an async computation is in flight, that
computation may still return its value to its original caller, but it must not repopulate
the cleared cache. A later call recomputes.

### 10. Async-generator functions are rejected

Proposed decision: reject `async def` functions containing `yield` at decoration time.
An async generator is a stream, not a single awaitable return value, and caching the
generator object would produce unsafe one-shot reuse behavior.

### 11. Coroutine introspection is follow-up work

Proposed decision: do not block initial support on making
`inspect.iscoroutinefunction(decorated_function)` return `True`. Directly awaiting the
decorated call remains supported. Compatibility with frameworks that dispatch through
introspection can be evaluated separately.

### 12. An abandoned computation owner has no automatic timeout

Proposed decision: initial single-flight behavior has no timeout that starts a duplicate
computation if the owner's thread or event loop is abandoned. Automatic recovery would
need a policy for duplicate work and late writes.

Normal exceptions and task cancellation do release peers. Owner-loss recovery can be
revisited if a realistic failure is demonstrated.

## Out of scope

- Persistent per-session event-loop ownership.
- Caching live event-loop-bound clients or connections.
- Async background refresh.
- Top-level `await` syntax in Streamlit scripts.
- General execution of arbitrary background coroutines.

## Approval status

Decisions 1 and 2 were accepted on 2026-09-03. Decisions 3–5 reflect explicit scope and
implementation choices already made for PR #16168. Decisions 6–12 remain proposed until
confirmed.

Approval to ship PR #16168 without a separate merged product spec has not yet been
recorded.
