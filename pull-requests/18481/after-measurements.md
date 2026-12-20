# After the fix (real build, no simulation)

`make debug work-tmp/bug-echarts-stretch-floor/repro.py` on port 3002 (backend 8502,
both processes verified to run from this worktree). Produced by
`measure.py after` (Chromium), `BROWSER=firefox measure.py firefox-after`, and
`BROWSER=webkit measure.py webkit-after`. Firefox and WebKit match Chromium
in every row.

## Screen (Chromium)

| case | desc | EC chart | EC canvas | EC parent | EC overflow/scroll | VG chart | VG parent | VG overflow/scroll |
|---|---|---|---|---|---|---|---|---|
| b1 | card in 2x2 cell, grid row_height=150 | 227 | 227 | card 316 | chart bottom -16px vs card no scroll | 227 | card 316 | chart bottom -16px vs card no scroll |
| b2 | chart in 2x2 grid.cell(), row_height=150 | 316 | 316 | gridCell 316 | chart bottom 0px vs gridCell no scroll | 316 | gridCell 316 | chart bottom 0px vs gridCell no scroll |
| b3 | direct grid child, row_height=200 | 200 | 200 | gridCell 200 | chart bottom 0px vs gridCell no scroll | 200 | gridCell 200 | chart bottom 0px vs gridCell no scroll |
| b4 | st.container(height=300) | 268 | 268 | root 300 | chart bottom -16px vs root no scroll | 268 | root 300 | chart bottom -16px vs root no scroll |
| b5 | st.container(height=300) + caption | 230 | 230 | root 300 | chart bottom -16px vs root no scroll | 230 | root 300 | chart bottom -16px vs root no scroll |
| b6 | st.card(height=300) | 232 | 232 | card 300 | chart bottom -16px vs card no scroll | 232 | card 300 | chart bottom -16px vs card no scroll |
| b7 | st.tabs(height=300) | 244 | 244 | tabPanel 260 | chart bottom 0px vs tabPanel no scroll | 244 | tabPanel 260 | chart bottom 0px vs tabPanel no scroll |
| b8 | st.container(height=300, horizontal) | 268 | 268 | root 300 | chart bottom -16px vs root no scroll | 268 | root 300 | chart bottom -16px vs root no scroll |
| b9 | st.container(height=300) + 220px sibling | 138 | 138 | root 300 | chart bottom -16px vs root no scroll | 138 | root 300 | chart bottom -16px vs root no scroll |
| c1 | top level | 350 | 350 | - |  no scroll | 350 | - |  no scroll |
| c2 | grid.cell() in content-row grid | 350 | 350 | gridCell 350 | chart bottom 0px vs gridCell no scroll | 350 | gridCell 350 | chart bottom 0px vs gridCell no scroll |
| c3 | card in content-row grid | 350 | 350 | card 418 | chart bottom -16px vs card no scroll | 350 | card 418 | chart bottom -16px vs card no scroll |
| c4 | st.columns | 350 | 350 | - |  no scroll | 350 | - |  no scroll |
| c5 | horizontal, short sibling | 350 | 350 | - |  no scroll | 350 | - |  no scroll |
| c6 | horizontal, 500px sibling | 500 | 500 | - |  no scroll | 500 | - |  no scroll |
| c7 | st.tabs (content) | 350 | 350 | tabPanel 366 | chart bottom 0px vs tabPanel no scroll | 350 | tabPanel 366 | chart bottom 0px vs tabPanel no scroll |
| c8 | st.expander | 350 | 350 | - |  no scroll | 350 | - |  no scroll |
| c9 | top-level st.card | 350 | 350 | card 418 | chart bottom -16px vs card no scroll | 350 | card 418 | chart bottom -16px vs card no scroll |
| c10 | st.container(height='stretch') | 350 | 350 | - |  no scroll | 350 | - |  no scroll |
| c11 | st.form | 350 | 350 | - |  no scroll | 350 | - |  no scroll |

Screenshots: `after-ec_b1.png` (chart ends inside the card, the "C (next row)"
metric is clear) and `after-ec_b4.png` (no clipping, no scrollbar), next to
the `after-vg_*` Vega shots.

## Print (`print_check.py none`, Chromium emulated print)

| case | EC chart / canvas | EC canvas bottom past case root | VG chart / canvas | VG canvas bottom past case root |
|---|---|---|---|---|
| b1 | 227 / 227 | -182 | 227 / 227 | -182 |
| b2 | 316 / 316 | -166 | 316 / 316 | -166 |
| b3 | 200 / 200 | -216 | 200 / 200 | -216 |
| b4 | 268 / 268 | -16 | 268 / 268 | -16 |
| b5 | 230 / 230 | -16 | 230 / 230 | -16 |
| b6 | 232 / 232 | -16 | 232 / 232 | -16 |
| b7 | 244 / 244 | 0 | 244 / 244 | 0 |
| b8 | 350 / 350 (print-only floor) | -140 | 268 / 268 | -140 |
| b9 | 32 / 32 | -16 | 32 / 32 | -16 |
| c1 | 350 / 350 | 0 | 350 / 350 | 0 |
| c5 | 350 / 350 | -124 | 350 / 350 | -124 |
| c6 | 350 / 350 | -516 | 500 / 500 | -516 |

No chart paints past its case root in print. B8 (stacked fixed-height
horizontal row) keeps the 350px floor in print only, as planned. C6 is a
content-height row, so the fix does not touch it (see the baseline print run
in the report).

## Fullscreen (`LABEL=after fullscreen_check.py`)

- `dropped floor: False`: B1's root has no 350px min-height to drop (the fix is live).
- inline 709x227, fullscreen 1256x842 (canvas 1256x842), after close 709x227.
- Screenshot: `after-fullscreen.png`.
