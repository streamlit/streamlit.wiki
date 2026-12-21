# Form input lag benchmark

Compared production builds of `develop` at `5489f78f2d` and the local fix. Both runs used headless Chromium 156.0.8078.4 on the same Mac and the 3,719-widget form from the issue. [Issue #9512](https://github.com/streamlit/streamlit/issues/9512)

Playwright ran 24 focus, type, and delete cycles on each build at each CPU setting. The timer starts at the browser input event and ends at the second animation frame. This measures time to a frame after the edit. The benchmark also checks focus and the input value.

| Text input metric | CPU setting | Before | After |
|---|---|---:|---:|
| Typing latency, median | Native | 27.2 ms | 21.6 ms |
| Typing latency, 95th percentile | Native | 31.3 ms | 24.0 ms |
| Deletion latency, median | Native | 31.0 ms | 31.4 ms |
| Typing latency, median | 4× throttling | 100.2 ms | 19.4 ms |
| Typing latency, 95th percentile | 4× throttling | 108.6 ms | 31.2 ms |
| Deletion latency, median | 4× throttling | 92.3 ms | 27.9 ms |
| Form notifications during the 24 cycles | Each setting | 71 | 0 |
| App renders during the 24 cycles | Each setting | 71 | 0 |

Median typing latency fell 81% at 4× throttling. The separate tab focus delay still appears in both builds. Median focus latency was 96 ms before and 105 ms after at 4× throttling.

## Reproduce

1. Build `5489f78f2d` and the fix commit `0498cc81cc` with `make frontend-fast`.
2. Run the app in the issue report with each production build.
3. Wait for all 1,521 number inputs to mount in Chromium.
4. Focus the first visible **From Week** field, type one character, and press Backspace.
5. Measure each browser input event through two successive animation frames.
6. Repeat the cycle 24 times at native speed and 24 times with `Emulation.setCPUThrottlingRate` set to 4.

Before the fix, each edit rebuilt a set of pending forms. The app rendered again when the widget manager published the set. The fix removes that notification. On submit, the widget manager reads the latest values from the form's buffer. [Original notification](https://github.com/streamlit/streamlit/blob/5489f78f2d/frontend/lib/src/WidgetStateManager.ts#L893-L917) · [Fix](https://github.com/streamlit/streamlit/commit/0498cc81cc301e4253973b8e2c0d3c939112a6f1)
