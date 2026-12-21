# Heartbeat reply delivery during reruns

A full rerun can clear the session queue before it sends a heartbeat reply. The fix retains the reply until the next normal flush. [Streamlit issue #17030](https://github.com/streamlit/streamlit/issues/17030)

| Measurement | Before | After |
| --- | ---: | ---: |
| Session flush without a rerun | 100 of 100 | 100 of 100 |
| Session flush after a full rerun starts | 0 of 100 | 100 of 100 |
| Session flush after a fragment rerun starts | 100 of 100 | 100 of 100 |
| Local WebSocket without a rerun | 100 of 100 | 100 of 100 |
| Local WebSocket after a full rerun starts | 0 of 100 | 100 of 100 |

The session harness gives `AppSession` a heartbeat and delivers the chosen run-start event before it flushes the queue. The WebSocket harness runs a real Streamlit app and sends heartbeat and rerun requests over a loopback connection. It holds the pending flush until the rerun starts. Each trial sends one heartbeat. These counts measure delivery in that event order. [Session event handler](https://github.com/streamlit/streamlit/blob/ebf6981997/lib/streamlit/runtime/app_session.py#L1106)

The baseline uses `develop` at `ebf6981997`. The after measurement uses `023f695f50`, which adds `heartbeat_ack` to the retained message types. A session regression test verifies one reply in the first flush and an empty second flush. [Fix and regression test](https://github.com/streamlit/streamlit/commit/023f695f50cb85e8e03034c8ff8500396091321c)

Run the regression test from a checkout with its Python development environment and generated Protocol Buffers.

```sh
uv run pytest lib/tests/streamlit/runtime/app_session_test.py -k heartbeat_reply_survives_full_rerun
```
