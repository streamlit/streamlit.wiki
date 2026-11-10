# Two-block skeleton verification (2026-11-10)

Checks the pattern documented in #17955 against a frontend built from `develop` at `a3f08b75c6`.

- [`two_block_app.py`](two_block_app.py): the `live_orders` example from `dashboards.md`, with a 2s uncached load and `run_every="5s"`. Open it with `?variant=controls` to draw a `st.segmented_control` before the height-less inner block.
- [`two_block_measure.py`](two_block_measure.py): samples the page every 50ms with Playwright and prints each state change. It records the card height, the footer's position, inline skeleton heights, the overlay's visibility, and a tag on each chart element that shows whether the chart was remounted.

Run: `uv run streamlit run two_block_app.py --server.port 8947 --global.developmentMode=false`, then `uv run python two_block_measure.py http://localhost:8947 13`.

## Results

Default variant (two blocks):

| Time   | Card  | Footer y | Inline skeletons | Overlay | Chart     |
| ------ | ----- | -------- | ---------------- | ------- | --------- |
| 0.28s  | 414px | 526      | [340]            | –       | –         |
| 2.42s  | 414px | 526      | []               | –       | mounted (`v4mn`) |
| 5.31s  | 414px | 526      | []               | hidden (grace period) | `v4mn` |
| 5.90s  | 414px | 526      | []               | visible | `v4mn`    |
| 7.33s  | 414px | 526      | []               | –       | `v4mn`    |
| 10.86s | 414px | 526      | []               | visible | `v4mn`    |
| 12.36s | 414px | 526      | []               | –       | `v4mn`    |

- On the first load, only the outer 340px skeleton renders. The inner block stays hidden under it.
- On each `run_every` refresh, the overlay covers the same mounted chart about 0.6s after the refresh starts, and the card's size doesn't change.

Controls variant (`?variant=controls`):

| Time  | Card  | Footer y | Inline skeletons | Chart |
| ----- | ----- | -------- | ---------------- | ----- |
| 0.43s | 190px | 302      | [40]             | –     |
| 2.52s | 490px | 602      | []               | mounted |

- The control ends the outer skeleton at once. The height-less inner skeleton then shows at the 40px minimum, and the card grows by 300px when the chart arrives. That's why the docs ask for a height on the inner block when the fragment draws controls first.
