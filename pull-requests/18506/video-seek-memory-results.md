# Video seek memory before and after the fix

The server sends large byte ranges in 64 KiB chunks. With the same 343.1 MiB video and eight seeks, peak resident server memory falls from 1,253.6 MiB to 435.5–436.1 MiB.

## Browser measurement

| Run | After video load | Peak during seeks | Extra memory during seeks |
| --- | ---: | ---: | ---: |
| Develop | 434.5 MiB | 1,253.6 MiB | 819.1 MiB |
| Fix, run 1 | 435.5 MiB | 435.5 MiB | 0.0 MiB |
| Fix, run 2 | 435.9 MiB | 436.1 MiB | 0.2 MiB |

The runs used Chrome 159, Python 3.14, and macOS arm64. Each used a fresh server, one browser session, normal browser caching, and no network throttle. The harness sampled resident server memory about every 2 ms.

The app served a local H.264 MP4 through `st.video`. The browser sought to 111.6, 18, 96, 37.2, 82.8, 7.2, 57.6, and 64.8 seconds. All eight seeks completed in each run. The health endpoint returned HTTP 200 after each run.

## Media handler measurement

| Requested range size | Peak Python allocation on develop | Peak Python allocation with fix |
| ---: | ---: | ---: |
| 321.6 MiB | 322.0 MiB | 0.39 MiB |
| 171.5 MiB | 171.5 MiB | 0.13 MiB |
| 85.8 MiB | 85.8 MiB | 0.13 MiB |

The test registered the same video before starting the allocation trace. It counted response bytes without retaining them. All responses returned HTTP 206 and the expected range and length headers. The largest body message fell from the full requested range to 64 KiB.

The handler bounds the chunks it allocates. Total server memory also includes the loaded video, the app, and network buffers.

[Original report](https://github.com/streamlit/streamlit/issues/9688)
