Title: Keep a script run going when the browser connection drops briefly

### Checklist

- [x] I have searched the existing issues for similar feature requests.
- [x] I added a descriptive title and summary to this issue.

### Summary

When the WebSocket drops while a script run is in progress, the server stops the run, and the browser reruns the script from the top after it reconnects. Common causes include a proxy or load balancer timeout, a network blip, or a mobile browser that suspends the tab. The session itself survives a reconnect within `server.disconnectedSessionTTL`, but the run in progress is lost, so long-running work starts over.

### Why?

#7076 collects reports of apps that restart long-running work in cloud deployments (Docker, Kubernetes, Azure, AWS, GCP). Since 1.39 a reconnect keeps session state, and since 1.61 that also works after an unclean close (#15909). The run in progress is still stopped and restarted:

- `WebsocketSessionManager.disconnect_session` calls `session.request_script_stop()`.
- On reconnect, `App.tsx` requests a rerun when the last known state was `RUNNING`.
- The stopping runner can't accept the rerun, so `AppSession.request_rerun` starts a new runner while the old thread is still inside user code. Both threads run until the old one reaches its next `st.*` call.

### How?

A possible direction, to be worked out in a spec:

- Keep the run going while the session waits for a reconnect, and stop it only when the session expires (bounded by `server.disconnectedSessionTTL`).
- On resume, tell the browser whether a run is still in progress, so it doesn't request a rerun.
- Bring the browser up to date with the current run's output. Messages sent into the dead socket before the server noticed the drop are lost, so the server would need to replay or resend them.
- Decide how to treat closes that clearly come from the user. A browser leaving the page sends close code 1001, so the server could still stop that run right away, while abnormal closes (1005, 1006, 1011) keep it running.

Trade-off: a run whose browser never comes back keeps using CPU for up to the TTL.

### Additional Context

- Closes the remaining part of #7076.
- Related: #8901 (session reconnect after unclean close).
