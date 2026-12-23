# Vite warmup measurements

The benchmark used Streamlit at `9b7fe4ef72` on macOS with Chromium. Each page load ended at the first successful checkbox interaction. [Vite warmup change](https://github.com/streamlit/streamlit/pull/18581)

| Page and cache state | Median before | Median with warmup |
| --- | ---: | ---: |
| Plain app, cold cache | 2.590 s | 2.158 s |
| Chart app, cold cache | 2.659 s | 2.569 s |
| Plain app, warm cache | 1.583 s | 0.974 s |
| Chart app, warm cache | 1.605 s | 1.300 s |

Vite reported readiness at 184 ms before warmup and 178 ms with warmup on the plain app. A hot update took 84 ms before warmup and 89 ms with warmup. Both builds preserved checkbox state during the update.
