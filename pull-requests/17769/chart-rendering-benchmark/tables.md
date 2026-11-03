### Headline

**Line** — time to settled / long-task total

| Library / variant | 10k | 100k | 1M |
|---|---:|---:|---:|
| Plotly (px default, auto) | 739 / 515 | 935 / 512 | 2.7 s / 2.1 s |
| Plotly render_mode=svg | 543 / 295 | 753 / 405 | 2.4 s / 1.7 s |
| ECharts default (66731a35c6) | 332 / 91 | 2.3 s / 2.0 s | 9.7 s / 9.3 s |
| ECharts default, develop (auto large-data settings) | 566 / 129 | 439 / 170 | 1.7 s / 1.2 s |
| ECharts showSymbol=False | 242 / 0 | 358 / 136 | 1.4 s / 1.0 s |
| ECharts tuned | 290 / 0 | 379 / 149 | 1.5 s / 1.0 s |
| Altair default (SVG) | 321 / 119 | 1.1 s / 842 | 9.5 s / 9.0 s |
| Altair canvas | 388 / 140 | 1.3 s / 867 | 11 s / 10 s |

**Scatter** — time to settled / long-task total

| Library / variant | 10k | 100k | 1M |
|---|---:|---:|---:|
| Plotly (px default, auto) | 578 / 382 | 825 / 489 | 2.0 s / 1.4 s |
| Plotly render_mode=svg | 938 / 616 | 4.3 s / 3.9 s | 41 s / 40 s |
| ECharts default (66731a35c6) | 326 / 0 | 7.8 s / 938 | *skip* |
| ECharts default, develop (auto large-data settings) | 326 / 0 | 326 / 0 | 746 / 333 |
| ECharts tuned | 273 / 0 | 347 / 0 | 660 / 281 |
| Altair default (SVG) | 409 / 152 | 1.8 s / 1.4 s | *timeout (painted 25 s)* |
| Altair canvas | 356 / 128 | 1.2 s / 973 | 10 s / 9.9 s |

**Bar** — time to settled / long-task total

| Library / variant | 10k | 100k | 1M |
|---|---:|---:|---:|
| Plotly (px default, auto) | 1.1 s / 838 | 59 s / 59 s | *skip* |
| ECharts default (66731a35c6) | 356 / 73 | 638 / 412 | 5.0 s / 4.6 s |
| ECharts default, develop (auto large-data settings) | 346 / 0 | 424 / 50 | 828 / 348 |
| ECharts tuned | 240 / 0 | 294 / 0 | 705 / 328 |
| Altair default (SVG) | 408 / 158 | 1.7 s / 1.4 s | *timeout (painted 26 s)* |
| Altair canvas | 356 / 131 | 1.4 s / 1.0 s | 19 s / 19 s |

### Failure / timeout matrix

**Line**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---|---|---|---|---|---|
| Plotly (px default, auto) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| Plotly render_mode=webgl | ok 3/3 |  |  |  |  |  |
| Plotly render_mode=svg |  | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| ECharts default (66731a35c6) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | crash |
| ECharts default, develop (auto large-data settings) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| ECharts showSymbol=False | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| ECharts tuned | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| Altair default (SVG) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| Altair canvas | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |

**Scatter**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---|---|---|---|---|---|
| Plotly (px default, auto) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| Plotly render_mode=webgl | ok 2/2 |  |  |  |  |  |
| Plotly render_mode=svg |  | ok 3/3 | ok 3/3 | ok 3/3 | ok 2/2, update timeout | ok 1/1, update timeout |
| ECharts default (66731a35c6) | ok 3/3 | ok 3/3 | ok 3/3 | timeout (painted 444) | skip |  |
| ECharts default, develop (auto large-data settings) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| ECharts tuned | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| Altair default (SVG) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | timeout (painted 25 s) | skip |
| Altair canvas | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |

**Bar**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---|---|---|---|---|
| Plotly (px default, auto) | ok 3/3 | ok 3/3 | ok 1/1 | timeout | skip |
| ECharts default (66731a35c6) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| ECharts default, develop (auto large-data settings) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| ECharts tuned | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| Altair default (SVG) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | timeout (painted 26 s) |
| Altair canvas | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |

### Lazily loaded chunks (decoded bytes, 1k runs)

altair: 2.57 MB, echarts: 2.20 MB, echarts (28ca9ca64c): 3.71 MB, none: 0.00 MB, plotly: 4.71 MB

### Baseline (no chart)

3 loads: nav→page ready (marker painted) median 189 ms, long tasks 0 ms, JS heap 6.0 MB, DOM nodes 200, update (rerun) 97 ms.

### Line chart

**Time to settled (nav → chart painted and no long task for 1 s), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 596 | 739 | 935 | 2.0 s | 2.7 s | 27 s |
| Plotly render_mode=webgl | 617 |  |  |  |  |  |
| Plotly render_mode=svg |  | 543 | 753 | 1.7 s | 2.4 s | 20 s |
| ECharts default (66731a35c6) | 223 | 332 | 2.3 s | 6.0 s | 9.7 s | *crash* |
| ECharts default, develop (auto large-data settings) | 358 | 566 | 439 | 1.7 s | 1.7 s | 3.0 s |
| ECharts showSymbol=False | 273 | 242 | 358 | 1.3 s | 1.4 s | 2.6 s |
| ECharts tuned | 307 | 290 | 379 | 790 | 1.5 s | 2.6 s |
| Altair default (SVG) | 274 | 321 | 1.1 s | 5.4 s | 9.5 s | 27 s |
| Altair canvas | 256 | 388 | 1.3 s | 4.9 s | 11 s | 25 s |

**Long-task total during load (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 310 | 515 | 512 | 1.2 s | 2.1 s | 4.8 s |
| Plotly render_mode=webgl | 391 |  |  |  |  |  |
| Plotly render_mode=svg |  | 295 | 405 | 1.2 s | 1.7 s | 3.7 s |
| ECharts default (66731a35c6) | 0 | 91 | 2.0 s | 5.7 s | 9.3 s | *crash* |
| ECharts default, develop (auto large-data settings) | 52 | 129 | 170 | 1.1 s | 1.2 s | 2.5 s |
| ECharts showSymbol=False | 0 | 0 | 136 | 776 | 1.0 s | 2.1 s |
| ECharts tuned | 0 | 0 | 149 | 498 | 1.0 s | 2.1 s |
| Altair default (SVG) | 0 | 119 | 842 | 5.1 s | 9.0 s | 27 s |
| Altair canvas | 0 | 140 | 867 | 4.5 s | 10 s | 25 s |

**Longest single long task during load (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 310 | 379 | 306 | 425 | 779 | 1.7 s |
| Plotly render_mode=webgl | 299 |  |  |  |  |  |
| Plotly render_mode=svg |  | 295 | 311 | 508 | 630 | 1.2 s |
| ECharts default (66731a35c6) | 0 | 91 | 552 | 2.9 s | 6.2 s | *crash* |
| ECharts default, develop (auto large-data settings) | 52 | 74 | 90 | 653 | 756 | 1.5 s |
| ECharts showSymbol=False | 0 | 0 | 81 | 437 | 554 | 1.1 s |
| ECharts tuned | 0 | 0 | 94 | 275 | 561 | 1.1 s |
| Altair default (SVG) | 0 | 119 | 842 | 5.0 s | 9.0 s | 27 s |
| Altair canvas | 0 | 140 | 867 | 4.5 s | 10 s | 25 s |

**Main-thread busy during load: union of long tasks and long animation frames / longest busy stretch (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 311 / 311 | 517 / 380 | 515 / 307 | 1.3 s / 427 | 2.1 s / 1.1 s | 5.2 s / 1.7 s |
| Plotly render_mode=webgl | 410 / 313 |  |  |  |  |  |
| Plotly render_mode=svg |  | 308 / 308 | 413 / 312 | 1.3 s / 640 | 1.8 s / 878 | 4.1 s / 1.7 s |
| ECharts default (66731a35c6) | 0 / 0 | 114 / 114 | 2.0 s / 730 | 5.7 s / 4.1 s | 9.4 s / 8.8 s | *crash* |
| ECharts default, develop (auto large-data settings) | 66 / 65 | 156 / 90 | 224 / 92 | 1.1 s / 654 | 1.3 s / 757 | 2.6 s / 2.4 s |
| ECharts showSymbol=False | 0 / 0 | 0 / 0 | 138 / 82 | 891 / 438 | 1.0 s / 555 | 2.1 s / 1.1 s |
| ECharts tuned | 52 / 52 | 52 / 52 | 156 / 100 | 504 / 276 | 1.1 s / 562 | 2.2 s / 1.1 s |
| Altair default (SVG) | 0 / 0 | 120 / 120 | 844 / 844 | 5.1 s / 5.1 s | 9.1 s / 9.0 s | 27 s / 27 s |
| Altair canvas | 0 / 0 | 141 / 141 | 869 / 869 | 4.5 s / 4.5 s | 11 s / 10 s | 25 s / 25 s |

**Time to first chart content painted (nav → present + 2 rAF), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 596 | 739 | 935 | 1.7 s | 2.7 s | 6.1 s |
| Plotly render_mode=webgl | 617 |  |  |  |  |  |
| Plotly render_mode=svg |  | 543 | 753 | 1.7 s | 2.4 s | 4.5 s |
| ECharts default (66731a35c6) | 223 | 332 | 1.2 s | 6.0 s | 9.7 s | *crash* |
| ECharts default, develop (auto large-data settings) | 358 | 566 | 439 | 1.7 s | 1.7 s | 3.0 s |
| ECharts showSymbol=False | 273 | 242 | 358 | 1.3 s | 1.4 s | 2.6 s |
| ECharts tuned | 307 | 290 | 379 | 790 | 1.5 s | 2.6 s |
| Altair default (SVG) | 274 | 321 | 1.1 s | 5.4 s | 9.5 s | 27 s |
| Altair canvas | 256 | 388 | 1.3 s | 4.9 s | 11 s | 25 s |

**Time to visually final (settled and no canvas draws / frame gaps for 1 s), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 596 | 739 | 935 | 2.0 s | 2.7 s | 27 s |
| Plotly render_mode=webgl | 617 |  |  |  |  |  |
| Plotly render_mode=svg |  | 543 | 753 | 1.7 s | 2.4 s | 20 s |
| ECharts default (66731a35c6) | 1.4 s | 1.5 s | 2.3 s | 6.0 s | 9.7 s | *crash* |
| ECharts default, develop (auto large-data settings) | 1.6 s | 566 | 439 | 1.7 s | 1.7 s | 3.0 s |
| ECharts showSymbol=False | 1.3 s | 242 | 358 | 1.3 s | 1.4 s | 2.6 s |
| ECharts tuned | 1.5 s | 1.5 s | 1.6 s | 2.0 s | 2.7 s | 3.8 s |
| Altair default (SVG) | 274 | 321 | 1.1 s | 5.4 s | 9.5 s | 27 s |
| Altair canvas | 256 | 388 | 1.3 s | 4.9 s | 11 s | 25 s |

**Frontend share: chart message arrival → settled (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 413 | 584 | 637 | 1.6 s | 2.3 s | 26 s |
| Plotly render_mode=webgl | 449 |  |  |  |  |  |
| Plotly render_mode=svg |  | 403 | 553 | 1.4 s | 2.0 s | 20 s |
| ECharts default (66731a35c6) | 103 | 198 | 2.1 s | 5.8 s | 9.5 s | *crash* |
| ECharts default, develop (auto large-data settings) | 173 | 252 | 284 | 1.3 s | 1.4 s | 2.8 s |
| ECharts showSymbol=False | 105 | 103 | 201 | 944 | 1.2 s | 2.3 s |
| ECharts tuned | 139 | 124 | 229 | 625 | 1.2 s | 2.3 s |
| Altair default (SVG) | 129 | 198 | 932 | 5.2 s | 9.2 s | 27 s |
| Altair canvas | 128 | 245 | 955 | 4.7 s | 11 s | 25 s |

**Update (click → settled) / long-task total during update, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 114 / 0 | 165 / 55 | 284 / 163 | 1.0 s / 817 | 2.2 s / 1.9 s | 18 s / 4.9 s |
| Plotly render_mode=webgl | 133 / 55 |  |  |  |  |  |
| Plotly render_mode=svg |  | 128 / 0 | 263 / 87 | 846 / 619 | 1.7 s / 1.4 s | 13 s / 3.9 s |
| ECharts default (66731a35c6) | 114 / 0 | 152 / 70 | 647 / 548 | 4.5 s / 4.2 s | 8.2 s / 8.0 s | *crash* |
| ECharts default, develop (auto large-data settings) | 180 / 0 | 130 / 0 | 247 / 185 | 1.2 s / 1.1 s | 2.4 s / 2.2 s | 5.4 s / 5.2 s |
| ECharts showSymbol=False | 114 / 0 | 128 / 0 | 245 / 169 | 1.1 s / 934 | 2.1 s / 1.9 s | 4.8 s / 4.5 s |
| ECharts tuned | 115 / 0 | 122 / 0 | 248 / 143 | 645 / 525 | 1.2 s / 1.0 s | 2.3 s / 2.1 s |
| Altair default (SVG) | 112 / 0 | 180 / 100 | 1.4 s / 1.3 s | 7.0 s / 6.8 s | 10 s / 10 s | 32 s / 32 s |
| Altair canvas | 128 / 0 | 180 / 98 | 1.3 s / 1.2 s | 7.4 s / 7.1 s | 10 s / 9.9 s | 30 s / 30 s |

**JS heap after GC (MB) / DOM nodes, after load, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 15 / 0.4k | 19 / 0.4k | 41 / 0.4k | 141 / 0.4k | 266 / 0.4k | 519 / 0.4k |
| Plotly render_mode=webgl | 17 / 0.5k |  |  |  |  |  |
| Plotly render_mode=svg |  | 17 / 0.4k | 35 / 0.4k | 113 / 0.4k | 211 / 0.4k | 407 / 0.4k |
| ECharts default (66731a35c6) | 14 / 0.2k | 29 / 0.2k | 185 / 0.2k | 878 / 0.2k | 1,723 / 0.2k | *crash* |
| ECharts default, develop (auto large-data settings) | 17 / 0.3k | 16 / 0.3k | 31 / 0.3k | 100 / 0.3k | 186 / 0.3k | 362 / 0.3k |
| ECharts showSymbol=False | 12 / 0.2k | 13 / 0.2k | 28 / 0.2k | 94 / 0.2k | 179 / 0.2k | 351 / 0.2k |
| ECharts tuned | 14 / 0.2k | 16 / 0.2k | 31 / 0.2k | 97 / 0.2k | 182 / 0.2k | 353 / 0.2k |
| Altair default (SVG) | 14 / 0.4k | 20 / 0.4k | 81 / 0.4k | 339 / 0.4k | 662 / 0.4k | 1,306 / 0.4k |
| Altair canvas | 14 / 0.3k | 19 / 0.3k | 71 / 0.3k | 289 / 0.3k | 563 / 0.3k | 1,111 / 0.3k |

**CDP Performance.getMetrics deltas during load: Script / Layout+RecalcStyle / Task (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 380 / 12 / 457 | 457 / 16 / 635 | 417 / 14 / 672 | 609 / 15 / 1.4 s | 800 / 16 / 2.2 s | 1.7 s / 24 / 5.4 s |
| Plotly render_mode=webgl | 375 / 12 / 496 |  |  |  |  |  |
| Plotly render_mode=svg |  | 368 / 12 / 453 | 410 / 13 / 591 | 584 / 18 / 1.4 s | 725 / 16 / 1.8 s | 1.5 s / 15 / 4.1 s |
| ECharts default (66731a35c6) | 253 / 5 / 317 | 975 / 5 / 1.1 s | 2.0 s / 5 / 2.2 s | 5.7 s / 5 / 5.8 s | 9.4 s / 6 / 9.5 s | *crash* |
| ECharts default, develop (auto large-data settings) | 291 / 5 / 357 | 265 / 8 / 332 | 288 / 5 / 327 | 1.2 s / 8 / 1.3 s | 1.3 s / 6 / 1.4 s | 2.6 s / 6 / 2.7 s |
| ECharts showSymbol=False | 152 / 5 / 204 | 134 / 6 / 171 | 231 / 5 / 274 | 919 / 8 / 990 | 1.1 s / 6 / 1.2 s | 2.1 s / 5 / 2.2 s |
| ECharts tuned | 261 / 6 / 322 | 289 / 5 / 359 | 385 / 5 / 465 | 747 / 6 / 827 | 1.3 s / 6 / 1.4 s | 2.2 s / 6 / 2.4 s |
| Altair default (SVG) | 104 / 5 / 181 | 107 / 5 / 252 | 153 / 6 / 999 | 330 / 11 / 5.2 s | 469 / 16 / 9.2 s | 810 / 30 / 27 s |
| Altair canvas | 106 / 6 / 186 | 121 / 6 / 282 | 173 / 6 / 1.0 s | 319 / 6 / 4.7 s | 500 / 7 / 11 s | 818 / 6 / 25 s |

**Renderer CPU (ms) / GPU-process CPU (ms) / renderer RSS (MB), load, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 652 / 24 / 200 | 921 / 77 / 209 | 961 / 66 / 254 | 1.8 s / 110 / 335 | 2.8 s / 121 / 487 | 5.7 s / 421 / 429 |
| Plotly render_mode=webgl | 712 / 47 / 204 |  |  |  |  |  |
| Plotly render_mode=svg |  | 645 / 23 / 207 | 876 / 28 / 237 | 1.9 s / 45 / 287 | 2.4 s / 53 / 558 | 4.5 s / 175 / 486 |
| ECharts default (66731a35c6) | 566 / 132 / 175 | 1.5 s / 446 / 213 | 3.1 s / 487 / 413 | 11 s / 955 / 1,227 | 20 s / 1.1 s / 2,170 | *crash* |
| ECharts default, develop (auto large-data settings) | 715 / 114 / 160 | 666 / 32 / 183 | 634 / 23 / 211 | 1.9 s / 58 / 301 | 2.1 s / 49 / 409 | 4.2 s / 94 / 600 |
| ECharts showSymbol=False | 403 / 65 / 166 | 338 / 21 / 171 | 495 / 22 / 198 | 1.4 s / 46 / 276 | 1.7 s / 34 / 426 | 3.8 s / 58 / 588 |
| ECharts tuned | 598 / 117 / 171 | 656 / 134 / 179 | 816 / 129 / 207 | 1.2 s / 143 / 306 | 2.2 s / 149 / 395 | 4.0 s / 166 / 583 |
| Altair default (SVG) | 381 / 17 / 168 | 532 / 18 / 179 | 1.5 s / 32 / 259 | 6.8 s / 129 / 588 | 14 s / 186 / 1,005 | 31 s / 410 / 1,918 |
| Altair canvas | 380 / 21 / 168 | 591 / 21 / 175 | 1.6 s / 45 / 234 | 6.3 s / 109 / 512 | 16 s / 240 / 942 | 29 s / 339 / 1,634 |

**Backend chart command (ms) / chart message size (MB), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 12 / 0.04 | 13 / 0.34 | 33 / 3.34 | 80 / 16.65 | 195 / 33.27 | 491 / 66.54 |
| Plotly render_mode=webgl | 9 / 0.04 |  |  |  |  |  |
| Plotly render_mode=svg |  | 10 / 0.34 | 33 / 3.34 | 84 / 16.65 | 203 / 33.27 | 286 / 66.54 |
| ECharts default (66731a35c6) | 1 / 0.02 | 3 / 0.16 | 5 / 1.60 | 20 / 8.00 | 40 / 16.00 | *crash* |
| ECharts default, develop (auto large-data settings) | 1 / 0.02 | 2 / 0.16 | 7 / 1.60 | 47 / 8.00 | 62 / 16.00 | 72 / 32.00 |
| ECharts showSymbol=False | 1 / 0.02 | 1 / 0.16 | 4 / 1.60 | 44 / 8.00 | 36 / 16.00 | 74 / 32.00 |
| ECharts tuned | 1 / 0.02 | 1 / 0.16 | 8 / 1.60 | 23 / 8.00 | 85 / 16.00 | 71 / 32.00 |
| Altair default (SVG) | 5 / 0.02 | 4 / 0.16 | 7 / 1.60 | 23 / 8.00 | 51 / 16.00 | 75 / 32.00 |
| Altair canvas | 4 / 0.02 | 6 / 0.16 | 17 / 1.60 | 56 / 8.00 | 112 / 16.00 | 77 / 32.00 |

**Pointer sweep: ms per mousemove ack / long-task total during 20 moves, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 16 / 0 | 16 / 0 | 16 / 0 | 39 / 506 | 1.6 s / 24 s | – / – |
| Plotly render_mode=webgl | 16 / 0 |  |  |  |  |  |
| Plotly render_mode=svg |  | 16 / 0 | 16 / 0 | 20 / 0 | 25 / 0 | 28 / 74 |
| ECharts default (66731a35c6) | 17 / 0 | 16 / 0 | 25 / 0 | 105 / 1.9 s | 227 / 4.4 s | *crash* |
| ECharts default, develop (auto large-data settings) | 17 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 |
| ECharts showSymbol=False | 17 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 |
| ECharts tuned | 18 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 |
| Altair default (SVG) | 17 / 0 | 16 / 0 | 17 / 0 | 20 / 0 | 31 / 316 | 39 / 495 |
| Altair canvas | 16 / 0 | 16 / 0 | 17 / 0 | 86 / 1.5 s | 155 / 2.9 s | 306 / 5.9 s |

### Scatter chart

**Time to settled (nav → chart painted and no long task for 1 s), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 572 | 578 | 825 | 1.6 s | 2.0 s | 10 s |
| Plotly render_mode=webgl | 776 |  |  |  |  |  |
| Plotly render_mode=svg |  | 938 | 4.3 s | 16 s | 41 s | 109 s |
| ECharts default (66731a35c6) | 276 | 326 | 7.8 s | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 618 | 326 | 326 | 526 | 746 | 1.2 s |
| ECharts tuned | 291 | 273 | 347 | 446 | 660 | 1.2 s |
| Altair default (SVG) | 275 | 409 | 1.8 s | 50 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 272 | 356 | 1.2 s | 5.2 s | 10 s | 20 s |

**Long-task total during load (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 359 | 382 | 489 | 955 | 1.4 s | 2.5 s |
| Plotly render_mode=webgl | 530 |  |  |  |  |  |
| Plotly render_mode=svg |  | 616 | 3.9 s | 15 s | 40 s | 107 s |
| ECharts default (66731a35c6) | 0 | 0 | 938 | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 163 | 0 | 0 | 126 | 333 | 591 |
| ECharts tuned | 0 | 0 | 0 | 117 | 281 | 540 |
| Altair default (SVG) | 0 | 152 | 1.4 s | 7.6 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 0 | 128 | 973 | 4.9 s | 9.9 s | 20 s |

**Longest single long task during load (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 294 | 294 | 345 | 357 | 532 | 841 |
| Plotly render_mode=webgl | 345 |  |  |  |  |  |
| Plotly render_mode=svg |  | 311 | 2.8 s | 8.0 s | 20 s | 35 s |
| ECharts default (66731a35c6) | 0 | 0 | 55 | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 74 | 0 | 0 | 125 | 231 | 378 |
| ECharts tuned | 0 | 0 | 0 | 117 | 193 | 361 |
| Altair default (SVG) | 0 | 152 | 1.1 s | 5.7 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 0 | 128 | 973 | 4.9 s | 9.9 s | 20 s |

**Main-thread busy during load: union of long tasks and long animation frames / longest busy stretch (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 367 / 300 | 397 / 306 | 501 / 356 | 965 / 357 | 1.5 s / 559 | 2.5 s / 942 |
| Plotly render_mode=webgl | 539 / 353 |  |  |  |  |  |
| Plotly render_mode=svg |  | 632 / 326 | 4.0 s / 3.0 s | 15 s / 11 s | 40 s / 25 s | 108 s / 52 s |
| ECharts default (66731a35c6) | 0 / 0 | 0 / 0 | 996 / 102 | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 188 / 86 | 56 / 56 | 54 / 54 | 244 / 135 | 405 / 239 | 753 / 386 |
| ECharts tuned | 0 / 0 | 0 / 0 | 52 / 52 | 128 / 128 | 293 / 204 | 615 / 372 |
| Altair default (SVG) | 0 / 0 | 170 / 170 | 1.5 s / 1.1 s | 50 s / 42 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 0 / 0 | 132 / 132 | 974 / 974 | 4.9 s / 4.9 s | 9.9 s / 9.9 s | 20 s / 20 s |

**Time to first chart content painted (nav → present + 2 rAF), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 572 | 578 | 825 | 1.6 s | 2.0 s | 3.1 s |
| Plotly render_mode=webgl | 776 |  |  |  |  |  |
| Plotly render_mode=svg |  | 938 | 4.3 s | 15 s | 41 s | 90 s |
| ECharts default (66731a35c6) | 276 | 258 | 291 | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 618 | 326 | 326 | 526 | 746 | 1.2 s |
| ECharts tuned | 291 | 273 | 347 | 446 | 660 | 1.2 s |
| Altair default (SVG) | 275 | 409 | 1.8 s | 50 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 272 | 356 | 1.2 s | 5.2 s | 10 s | 20 s |

**Time to visually final (settled and no canvas draws / frame gaps for 1 s), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 572 | 578 | 825 | 1.6 s | 2.0 s | 10 s |
| Plotly render_mode=webgl | 776 |  |  |  |  |  |
| Plotly render_mode=svg |  | 938 | 4.3 s | 16 s | 41 s | 109 s |
| ECharts default (66731a35c6) | 1.3 s | 689 | 7.8 s | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 1.6 s | 690 | 404 | 890 | 1.6 s | 2.8 s |
| ECharts tuned | 1.3 s | 273 | 410 | 739 | 1.4 s | 2.8 s |
| Altair default (SVG) | 275 | 409 | 1.8 s | 52 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 272 | 356 | 1.2 s | 5.2 s | 10 s | 20 s |

**Frontend share: chart message arrival → settled (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 414 | 439 | 609 | 1.1 s | 1.6 s | 9.8 s |
| Plotly render_mode=webgl | 597 |  |  |  |  |  |
| Plotly render_mode=svg |  | 702 | 4.1 s | 16 s | 40 s | 109 s |
| ECharts default (66731a35c6) | 120 | 125 | 7.7 s | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 294 | 156 | 177 | 328 | 545 | 933 |
| ECharts tuned | 112 | 112 | 143 | 282 | 480 | 820 |
| Altair default (SVG) | 131 | 260 | 1.6 s | 50 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 137 | 214 | 1.1 s | 5.1 s | 10 s | 20 s |

**Update (click → settled) / long-task total during update, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 131 / 0 | 146 / 63 | 217 / 96 | 653 / 428 | 1.0 s / 709 | 2.9 s / 2.5 s |
| Plotly render_mode=webgl | 163 / 72 |  |  |  |  |  |
| Plotly render_mode=svg |  | 380 / 263 | 4.4 s / 3.9 s | 20 s / 20 s | – / – | – / – |
| ECharts default (66731a35c6) | 127 / 0 | 100 / 0 | 7.7 s / 924 | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 99 / 0 | 101 / 0 | 116 / 0 | 234 / 95 | 432 / 239 | 1.1 s / 747 |
| ECharts tuned | 113 / 0 | 97 / 0 | 140 / 0 | 227 / 85 | 435 / 231 | 764 / 620 |
| Altair default (SVG) | 128 / 0 | 1.1 s / 219 | 2.1 s / 2.0 s | 29 s / 23 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 130 / 0 | 229 / 138 | 1.1 s / 999 | 5.3 s / 5.1 s | 11 s / 11 s | 25 s / 25 s |

**JS heap after GC (MB) / DOM nodes, after load, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 15 / 1.4k | 18 / 0.4k | 31 / 0.4k | 90 / 0.4k | 163 / 0.4k | 305 / 0.4k |
| Plotly render_mode=webgl | 17 / 0.4k |  |  |  |  |  |
| Plotly render_mode=svg |  | 17 / 10.4k | 33 / 100.4k | 105 / 500.4k | 196 / 1,000.4k | 376 / 2,000.4k |
| ECharts default (66731a35c6) | 14 / 0.2k | 28 / 0.2k | 172 / 0.2k | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 17 / 0.3k | 31 / 0.3k | 27 / 0.3k | 78 / 0.3k | 142 / 0.3k | 274 / 0.3k |
| ECharts tuned | 13 / 0.2k | 13 / 0.2k | 24 / 0.2k | 73 / 0.2k | 135 / 0.2k | 263 / 0.2k |
| Altair default (SVG) | 14 / 1.4k | 24 / 10.4k | 130 / 100.4k | 588 / 500.4k | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 14 / 0.3k | 18 / 0.3k | 71 / 0.3k | 294 / 0.3k | 579 / 0.3k | 1,149 / 0.3k |

**CDP Performance.getMetrics deltas during load: Script / Layout+RecalcStyle / Task (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 364 / 16 / 466 | 361 / 12 / 492 | 440 / 13 / 628 | 559 / 17 / 1.1 s | 654 / 15 / 1.5 s | 842 / 14 / 2.7 s |
| Plotly render_mode=webgl | 421 / 12 / 642 |  |  |  |  |  |
| Plotly render_mode=svg |  | 395 / 54 / 762 | 626 / 557 / 4.3 s | 1.2 s / 2.5 s / 16 s | 2.4 s / 8.1 s / 42 s | 20 s / 21 s / 110 s |
| ECharts default (66731a35c6) | 258 / 5 / 317 | 250 / 4 / 306 | 7.2 s / 5 / 7.3 s | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 412 / 8 / 505 | 273 / 5 / 331 | 202 / 5 / 258 | 449 / 6 / 519 | 759 / 6 / 836 | 1.4 s / 7 / 1.5 s |
| ECharts tuned | 252 / 5 / 307 | 136 / 5 / 170 | 192 / 5 / 249 | 397 / 6 / 454 | 690 / 5 / 762 | 1.2 s / 6 / 1.3 s |
| Altair default (SVG) | 107 / 7 / 200 | 151 / 19 / 392 | 424 / 152 / 1.9 s | 2.3 s / 781 / 53 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 101 / 5 / 181 | 107 / 5 / 261 | 144 / 5 / 1.1 s | 265 / 5 / 5.1 s | 388 / 6 / 10 s | 666 / 6 / 20 s |

**Renderer CPU (ms) / GPU-process CPU (ms) / renderer RSS (MB), load, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 654 / 23 / 206 | 709 / 48 / 208 | 926 / 56 / 244 | 1.6 s / 109 / 294 | 1.9 s / 120 / 405 | 2.8 s / 193 / 200 |
| Plotly render_mode=webgl | 797 / 53 / 203 |  |  |  |  |  |
| Plotly render_mode=svg |  | 1.1 s / 34 / 263 | 5.0 s / 211 / 692 | 19 s / 560 / 2,595 | 49 s / 1.5 s / 4,275 | 163 s / 3.0 s / 5,048 |
| ECharts default (66731a35c6) | 560 / 97 / 173 | 601 / 44 / 190 | 8.1 s / 283 / 350 | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 1000 / 122 / 172 | 673 / 50 / 204 | 539 / 40 / 213 | 937 / 92 / 293 | 1.5 s / 162 / 377 | 2.3 s / 311 / 427 |
| ECharts tuned | 566 / 93 / 172 | 333 / 22 / 169 | 506 / 49 / 205 | 829 / 87 / 305 | 1.2 s / 165 / 329 | 2.2 s / 290 / 556 |
| Altair default (SVG) | 412 / 51 / 174 | 703 / 394 / 235 | 2.8 s / 1.3 s / 853 | 14 s / 980 / 3,077 | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 374 / 22 / 168 | 570 / 29 / 186 | 1.6 s / 97 / 272 | 6.6 s / 431 / 604 | 15 s / 789 / 1,026 | 24 s / 1.6 s / 1,841 |

**Backend chart command (ms) / chart message size (MB), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 10 / 0.03 | 10 / 0.28 | 49 / 2.73 | 90 / 13.61 | 270 / 27.20 | 266 / 54.40 |
| Plotly render_mode=webgl | 13 / 0.03 |  |  |  |  |  |
| Plotly render_mode=svg |  | 14 / 0.28 | 45 / 2.73 | 83 / 13.61 | 173 / 27.20 | 247 / 54.40 |
| ECharts default (66731a35c6) | 3 / 0.02 | 2 / 0.16 | 4 / 1.60 | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 2 / 0.02 | 4 / 0.16 | 5 / 1.60 | 22 / 8.00 | 36 / 16.00 | 74 / 32.00 |
| ECharts tuned | 1 / 0.02 | 2 / 0.16 | 14 / 1.60 | 20 / 8.00 | 59 / 16.00 | 147 / 32.00 |
| Altair default (SVG) | 3 / 0.02 | 4 / 0.16 | 7 / 1.60 | 23 / 8.00 | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 4 / 0.02 | 5 / 0.16 | 7 / 1.60 | 22 / 8.00 | 41 / 16.00 | 75 / 32.00 |

**Pointer sweep: ms per mousemove ack / long-task total during 20 moves, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 18 / 0 | 22 / 54 |
| Plotly render_mode=webgl | 16 / 0 |  |  |  |  |  |
| Plotly render_mode=svg |  | 16 / 0 | 55 / 945 | 264 / 5.3 s | 699 / 14 s | 3.3 s / 54 s |
| ECharts default (66731a35c6) | 16 / 0 | 16 / 0 | 16 / 0 | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 |
| ECharts tuned | 16 / 0 | 17 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 |
| Altair default (SVG) | 27 / 0 | 422 / 0 | 1.5 s / 20 s | 1.4 s / 16 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 16 / 0 | 16 / 0 | 17 / 0 | 17 / 0 | 17 / 0 | 18 / 0 |

### Bar chart

**Time to settled (nav → chart painted and no long task for 1 s), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 570 | 1.1 s | 59 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 239 | 356 | 638 | 2.3 s | 5.0 s |
| ECharts default, develop (auto large-data settings) | 368 | 346 | 424 | 491 | 828 |
| ECharts tuned | 272 | 240 | 294 | 545 | 705 |
| Altair default (SVG) | 305 | 408 | 1.7 s | 9.8 s | *timeout (painted 26 s)* |
| Altair canvas | 289 | 356 | 1.4 s | 8.0 s | 19 s |

**Long-task total during load (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 359 | 838 | 59 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 0 | 73 | 412 | 2.0 s | 4.6 s |
| ECharts default, develop (auto large-data settings) | 52 | 0 | 50 | 172 | 348 |
| ECharts tuned | 0 | 0 | 0 | 108 | 328 |
| Altair default (SVG) | 0 | 158 | 1.4 s | 9.1 s | *timeout (painted 26 s)* |
| Altair canvas | 0 | 131 | 1.0 s | 7.7 s | 19 s |

**Longest single long task during load (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 296 | 549 | 57 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 0 | 73 | 412 | 2.0 s | 4.5 s |
| ECharts default, develop (auto large-data settings) | 52 | 0 | 50 | 101 | 224 |
| ECharts tuned | 0 | 0 | 0 | 108 | 205 |
| Altair default (SVG) | 0 | 158 | 1.2 s | 8.3 s | *timeout (painted 26 s)* |
| Altair canvas | 0 | 131 | 1.0 s | 7.7 s | 19 s |

**Main-thread busy during load: union of long tasks and long animation frames / longest busy stretch (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 373 / 306 | 868 / 569 | 59 s / 58 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 0 / 0 | 76 / 76 | 416 / 416 | 2.0 s / 2.0 s | 4.6 s / 4.5 s |
| ECharts default, develop (auto large-data settings) | 107 / 63 | 56 / 56 | 107 / 57 | 241 / 107 | 495 / 354 |
| ECharts tuned | 0 / 0 | 0 / 0 | 0 / 0 | 115 / 115 | 348 / 210 |
| Altair default (SVG) | 0 / 0 | 174 / 174 | 1.4 s / 1.4 s | 9.5 s / 9.5 s | *timeout (painted 26 s)* |
| Altair canvas | 0 / 0 | 133 / 133 | 1.2 s / 1.0 s | 7.7 s / 7.7 s | 19 s / 19 s |

**Time to first chart content painted (nav → present + 2 rAF), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 570 | 1.1 s | 59 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 239 | 356 | 638 | 2.3 s | 5.0 s |
| ECharts default, develop (auto large-data settings) | 368 | 346 | 424 | 491 | 828 |
| ECharts tuned | 272 | 240 | 294 | 545 | 705 |
| Altair default (SVG) | 305 | 408 | 1.7 s | 9.8 s | *timeout (painted 26 s)* |
| Altair canvas | 289 | 356 | 1.4 s | 8.0 s | 19 s |

**Time to visually final (settled and no canvas draws / frame gaps for 1 s), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 570 | 1.1 s | 59 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 1.3 s | 356 | 638 | 2.3 s | 5.0 s |
| ECharts default, develop (auto large-data settings) | 1.4 s | 346 | 623 | 1.5 s | 3.3 s |
| ECharts tuned | 272 | 254 | 472 | 1.7 s | 3.4 s |
| Altair default (SVG) | 305 | 408 | 1.7 s | 9.8 s | *timeout (painted 26 s)* |
| Altair canvas | 289 | 356 | 1.4 s | 8.0 s | 19 s |

**Frontend share: chart message arrival → settled (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 413 | 922 | 59 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 100 | 151 | 493 | 2.1 s | 4.8 s |
| ECharts default, develop (auto large-data settings) | 168 | 144 | 214 | 328 | 592 |
| ECharts tuned | 113 | 108 | 130 | 281 | 510 |
| Altair default (SVG) | 147 | 257 | 1.5 s | 9.7 s | *timeout (painted 26 s)* |
| Altair canvas | 141 | 218 | 1.2 s | 7.8 s | 19 s |

**Update (click → settled) / long-task total during update, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 145 / 0 | 661 / 540 | 66 s / 65 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 98 / 0 | 130 / 56 | 496 / 374 | 2.4 s / 2.2 s | 5.0 s / 4.8 s |
| ECharts default, develop (auto large-data settings) | 148 / 0 | 98 / 0 | 140 / 0 | 276 / 156 | 484 / 327 |
| ECharts tuned | 98 / 0 | 112 / 0 | 118 / 0 | 282 / 143 | 461 / 310 |
| Altair default (SVG) | 129 / 0 | 270 / 144 | 1.6 s / 1.5 s | 15 s / 13 s | *timeout (painted 26 s)* |
| Altair canvas | 113 / 0 | 178 / 103 | 1.2 s / 1.2 s | 8.3 s / 8.2 s | 25 s / 25 s |

**JS heap after GC (MB) / DOM nodes, after load, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 15 / 2.4k | 18 / 20.4k | 44 / 200.4k | *timeout* | *skip* |
| ECharts default (66731a35c6) | 13 / 0.2k | 21 / 0.2k | 109 / 0.2k | 500 / 0.2k | 992 / 0.2k |
| ECharts default, develop (auto large-data settings) | 16 / 0.3k | 15 / 0.3k | 26 / 0.3k | 72 / 0.3k | 131 / 0.3k |
| ECharts tuned | 11 / 0.2k | 12 / 0.2k | 23 / 0.2k | 67 / 0.2k | 124 / 0.2k |
| Altair default (SVG) | 14 / 1.4k | 22 / 10.4k | 108 / 100.4k | 475 / 500.4k | *timeout (painted 26 s)* |
| Altair canvas | 14 / 0.3k | 19 / 0.3k | 77 / 0.3k | 321 / 0.3k | 633 / 0.3k |

**CDP Performance.getMetrics deltas during load: Script / Layout+RecalcStyle / Task (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 369 / 17 / 467 | 440 / 68 / 1.0 s | 1.1 s / 1.4 s / 59 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 207 / 5 / 256 | 176 / 6 / 221 | 516 / 5 / 557 | 2.1 s / 6 / 2.2 s | 4.7 s / 6 / 4.8 s |
| ECharts default, develop (auto large-data settings) | 258 / 6 / 315 | 150 / 6 / 192 | 202 / 6 / 264 | 381 / 6 / 480 | 696 / 6 / 829 |
| ECharts tuned | 124 / 5 / 160 | 131 / 5 / 172 | 167 / 5 / 211 | 367 / 6 / 449 | 640 / 5 / 752 |
| Altair default (SVG) | 108 / 7 / 193 | 141 / 18 / 340 | 482 / 124 / 1.9 s | 1.4 s / 620 / 11 s | *timeout (painted 26 s)* |
| Altair canvas | 104 / 5 / 179 | 109 / 5 / 268 | 145 / 5 / 1.3 s | 257 / 6 / 7.9 s | 395 / 6 / 19 s |

**Renderer CPU (ms) / GPU-process CPU (ms) / renderer RSS (MB), load, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 648 / 21 / 206 | 1.4 s / 33 / 268 | 61 s / 1.5 s / 712 | *timeout* | *skip* |
| ECharts default (66731a35c6) | 475 / 81 / 171 | 463 / 25 / 185 | 1.0 s / 51 / 313 | 3.6 s / 178 / 772 | 8.2 s / 300 / 1,340 |
| ECharts default, develop (auto large-data settings) | 591 / 79 / 183 | 399 / 24 / 158 | 577 / 44 / 209 | 851 / 97 / 322 | 1.5 s / 219 / 343 |
| ECharts tuned | 312 / 21 / 162 | 342 / 28 / 171 | 452 / 34 / 193 | 801 / 132 / 286 | 1.3 s / 240 / 410 |
| Altair default (SVG) | 384 / 22 / 170 | 644 / 26 / 212 | 2.9 s / 77 / 613 | 14 s / 409 / 2,204 | *timeout (painted 26 s)* |
| Altair canvas | 365 / 17 / 166 | 564 / 26 / 182 | 1.7 s / 71 / 287 | 9.4 s / 338 / 644 | 23 s / 679 / 954 |

**Backend chart command (ms) / chart message size (MB), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 10 / 0.02 | 12 / 0.17 | 62 / 1.90 | *timeout* | *skip* |
| ECharts default (66731a35c6) | 2 / 0.02 | 4 / 0.16 | 4 / 1.60 | 21 / 8.00 | 37 / 16.00 |
| ECharts default, develop (auto large-data settings) | 3 / 0.02 | 5 / 0.16 | 9 / 1.60 | 19 / 8.00 | 43 / 16.00 |
| ECharts tuned | 2 / 0.02 | 1 / 0.16 | 8 / 1.60 | 43 / 8.00 | 38 / 16.00 |
| Altair default (SVG) | 5 / 0.02 | 5 / 0.16 | 9 / 1.60 | 23 / 8.00 | *timeout (painted 26 s)* |
| Altair canvas | 4 / 0.02 | 8 / 0.16 | 7 / 1.60 | 28 / 8.00 | 58 / 16.00 |

**Pointer sweep: ms per mousemove ack / long-task total during 20 moves, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 16 / 0 | 16 / 0 | 29 / 0 | *timeout* | *skip* |
| ECharts default (66731a35c6) | 16 / 0 | 16 / 0 | 16 / 0 | 22 / 0 | 45 / 204 |
| ECharts default, develop (auto large-data settings) | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 |
| ECharts tuned | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 |
| Altair default (SVG) | 16 / 0 | 17 / 0 | 34 / 146 | 226 / 3.9 s | *timeout (painted 26 s)* |
| Altair canvas | 17 / 0 | 16 / 0 | 16 / 0 | 26 / 0 | 37 / 0 |
