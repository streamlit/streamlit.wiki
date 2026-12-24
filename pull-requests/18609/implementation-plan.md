# Issue #17265: `Cached ForwardMsg MISS`: root cause and plan

## Reproduction (all on develop eb633a12fd, production build)

Files are in this folder. Each case ends in the fatal "Connection error" dialog (`before.png`).

| Case | Setup | Result |
|---|---|---|
| Fast clicks | `repro_app.py`, `driver.py` through `latency_proxy.py` with 150 ms each way | MISS in 3 of 3, after about 8 s and 15 clicks |
| No clicks | `run_every_app.py` (fragment `run_every=0.3`), 250 ms each way, `--noclick` | MISS in 1 of 1, after 1.4 s |
| Source change | `source_change_app.py`, `runOnSave`, 150 ms each way, slow clicks while the file is rewritten | MISS in 2 of 2, after 2.7 s |
| Deterministic | `deterministic_app.py`, `deterministic_check.py` (frames held with `route_web_socket`) | MISS in 4 of 4 (Chromium twice, Firefox, WebKit) |
| Fast clicks, no added latency | `repro_app.py` on localhost, 240 clicks per round | No MISS in 3 of 3 rounds; latency makes it easy to hit |

```bash
.venv/bin/streamlit run repro_app.py --global.developmentMode=false --server.port 8917 --server.headless true
.venv/bin/python latency_proxy.py 8918 8917 150
.venv/bin/python driver.py http://localhost:8918 lat1 --seconds 25
# Deterministic: serve deterministic_app.py on 8923, then
.venv/bin/python deterministic_check.py http://localhost:8923 chromium
```

## Root cause (confirmed by the frame trace)

The browser lists its cached hashes in each rerun request, then may evict one of them before the server
has run that request. `handleScriptFinished` guards against this with `hasReceivedNewSession`, which only
says that *some* `new_session` arrived after the latest request, not that it belongs to that request.
From `lat1.trace.txt`:

```
7344.6 SEND  rerun advertised=[2daf6c, 5d545c, a295af]        request A
7561.7 SEND  rerun advertised=[2daf6c, 5d545c, a295af]        request B
7649.9 RECV  new_session run=6f81ce                           run for A, sets the flag
7682.1 RECV  script_finished run=6f81ce FINISHED_SUCCESSFULLY passes the guard
7682.1 CACHE Removing expired a295af                          B still relies on it
7865.0 RECV  new_session run=9815ab                           run for B
7887.9 RECV  ref_hash a295af -> MISS, connection is DISCONNECTED_FOREVER
```

This is the second interleaving in the #11302 description. Two variants have the same cause:

- **No clicks:** `run_every` shorter than the round trip keeps two requests in flight.
- **Source change:** a server-initiated run (file watcher) starts while a click is on its way to the
  server. Its `new_session` and finish pass the guard. This matches the second report in the issue.

No server path sends stale hashes:

- `ScriptRequests` coalescing takes the newest hashes. `st.rerun`, `st.switch_page`, and the callback
  escalation reuse the hashes of the current run, whose finish is `FINISHED_EARLY_FOR_RERUN` and never evicts.
- Source-change reruns use the saved `_client_state`, which has no hashes, so they send full messages.
- On reconnect the browser keeps its cache and sends a new request with current hashes.
- `metadata.run` has only a server-generated run ID and fragment IDs, so today the browser cannot match a
  finish to a request.

## Design: delete an entry only when no outstanding request can rely on it

1. The browser numbers rerun requests. `rerunEpoch` in `App.tsx` is already that counter.
2. The server returns the number of the request a run answers in `metadata.run`.
3. When an entry is too old, the browser stops advertising it but keeps the bytes. It deletes the entry
   once a finished run answers the last request that advertised it (or a later one). A cache hit in
   between makes the entry normal again.

Why it is safe: requests after the last one that advertised an entry do not contain its hash, and a finish
for request N means the server is done with every request up to N.

### Files

- `proto/streamlit/proto/ClientState.proto`: `uint32 rerun_request_id = 10`.
- `proto/streamlit/proto/ForwardMsg.proto`: `RunIdentity.rerun_request_id = 3`.
- `lib/streamlit/runtime/scriptrunner_utils/script_requests.py`: `RerunData.rerun_request_id: int = 0`. In
  `_request_rerun_locked`, a request without an ID takes the ID of `self._rerun_data`. That field still holds
  the running request while the state is CONTINUE, so this one place covers `st.rerun`, `st.switch_page`,
  callback reruns, and coalescing. Pass the ID in the coalesced `RerunData(...)` too.
- `lib/streamlit/runtime/app_session.py`: remember the last received ID **before** the missing-fragment early
  return, and put it on every `RerunData`, including source-change reruns and `RerunData()`. Overwrite it,
  do not take the maximum. `_set_run_identity` writes it.
- `lib/streamlit/runtime/scriptrunner_utils/run_descriptor.py` and `script_runner.py:796`: carry the ID on
  `RunDescriptor` (default 0), including `from_metadata`.
- `frontend/connection/src/ForwardMessageCache.ts`: entries get `lastAdvertisedRequestId = 0` and `isExpired`.
  `getCachedMessageHashes` takes the request ID, skips expired entries, and records the ID (rename it, since it
  now has a side effect). `incrementRunCount` takes the answered ID, marks in-scope old entries expired, then
  deletes every expired entry with `lastAdvertisedRequestId <= answered`. `getCachedMessage` clears `isExpired`.
- `WebsocketConnection.tsx`, `ConnectionManager.ts`: pass the IDs through.
- `frontend/app/src/App.tsx`: increment `rerunEpoch` before collecting hashes, send it, pass the finished run's
  ID, and drop the `hasReceivedNewSession` condition for the cache. Keep the flag: history navigation uses it.
- `frontend/app/src/util/runIdentity.ts`: expose the ID.
- `.claude/skills/understanding-streamlit-architecture/references/communication.md`: run identity and caching.

### Version compatibility

- **Old browser, new server:** the ID is 0 and ignored. Behavior is as today.
- **New browser, old server:** the answered ID is 0, so advertised entries are never deleted, only no longer
  advertised. That is safe but uses more memory. No fallback: servers older than `metadata.run` (#17825) already
  cause no eviction with a current browser, so this matches the existing choice.
- An ID of 0 for any reason (backend error run, agent sessions) can never cause a MISS.

## Alternatives

`simulate_designs.py` models latency, coalescing, fast reruns, `st.rerun`, and source changes (400 random schedules,
each run also emits one new message). "Overlap" is 50 schedules with a round trip longer than `run_every`.

| Design | MISS | Peak cache entries | Overlap: MISS | Overlap: peak |
|---|---|---|---|---|
| Today | 213/400 | 208 | 50/50 | n/a |
| (a) Evict only if the finish answers the latest request | 0/400 | 547 | 0/50 | 546 |
| (d) Browser only: keep expired entries for 5 more runs | 19/400 | 82 | 0/50 | 28 |
| **(b) Chosen** | **0/400** | **57** | **0/50** | **24** |

- **(a)** needs the same proto and server change, saves a few lines in the browser, and never evicts while
  requests overlap. A live app with a new dataframe every second would leak memory until the tab dies.
- **(d)** needs no proto change but is a guess about how many runs can be in flight.
- **(c) Rerun with no hashes after a MISS** hides the bug: the script runs twice, and output of a clicked button
  disappears because its trigger is already consumed. Not needed as a safety net once eviction is exact.

## Tests

- **`ForwardMessageCache.test.ts`:** expired entry is not advertised but still resolves; deleted at the matching
  finish and not before; hit revives it; answered ID 0 keeps advertised entries; bounded under constant overlap.
- **`App.test.tsx`:** request IDs increase; the finished run's ID is passed on. The two tests under
  "App.hasReceivedNewSession flag behavior" (line 10407) describe the old guard and need rewriting.
- **Python:** `script_requests_test.py` (inherit in CONTINUE and RERUN, newer ID wins), `app_session_test.py`
  (echo, source change, missing fragment), `run_descriptor_test.py` round trip, `script_runner_test.py`
  (`st.rerun` follow-up keeps the ID).
- **E2E:** port `deterministic_check.py`. It fails every time before the fix, with no timing dependence. Wait on
  decoded `script_finished` frames, hold frames, click, release. Assert the table is visible and there is no
  error dialog. A new small app is safer than extending `forward_msg_cache.py`, whose message counts are asserted.
  Note the ages: shown on run 0, the table expires at the finish of run 2, so hold run 2 and show it on run 3.

QA: rerun the three latency cases above. A broad QA pass is not needed, since nothing visible changes.

## Remaining risks

- A background thread that calls `st.rerun()` after the script's last yield point can start a follow-up run
  with old hashes after a successful finish. Found by reading, not reproduced. It exists today and is very rare.
- An app that always ends in `st.rerun()` never sends a successful finish, so its cache never shrinks. This
  exists today and this change does not affect it.

## Results after the fix

| Case | Result |
|---|---|
| Fast clicks, 150 ms each way, 3 x 60 s | 0 MISS in 479 clicks (`after.png`) |
| `run_every=0.3`, 250 ms each way, 2 x 90 s | 0 MISS in 612 requests |
| Source changes plus clicks, 2 x 60 s | 0 MISS |
| New dataframe on every tick, overlapping requests, 180 s | 604 messages cached, at most 5 held at once |
