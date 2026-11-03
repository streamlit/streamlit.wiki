# Altair update cost: rebuild vs. data swap

Click → settled / long-task total for the Update rerun (new data, same size), median of 2 repetitions, headless Chromium on an M4, build `66731a35c6`. *Re-embed* is a normal `st.altair_chart`: content-hashed dataset names change the spec, so the Vega view is rebuilt. *Data swap* passes the frame as `st.vega_lite_chart` data and changes its row count by one, so the frontend replaces the rows in the existing view. #17793 later made Altair use the swap path. See the "Altair update path" section of the [benchmark reference](../../../references/2026-10-30-chart-rendering-performance.md).

| Chart | rows | Re-embed, SVG | Data swap, SVG | Re-embed, canvas | Data swap, canvas |
|---|---:|---:|---:|---:|---:|
| line | 10,000 | 0.18 s / 0.10 s | 0.13 s / 0.07 s | 0.17 s / 0.10 s | 0.14 s / 0.06 s |
| line | 100,000 | 1.39 s / 1.28 s | 0.96 s / 0.88 s | 1.33 s / 1.21 s | 0.95 s / 0.87 s |
| line | 500,000 | 6.40 s / 6.27 s | 4.61 s / 4.46 s | 6.38 s / 6.27 s | 4.48 s / 4.37 s |
| scatter | 10,000 | 1.22 s / 0.17 s | 1.17 s / 0.14 s | 0.25 s / 0.16 s | 0.16 s / 0.10 s |
| scatter | 100,000 | 9.55 s / 9.40 s | 8.59 s / 8.44 s | 1.05 s / 0.96 s | 0.66 s / 0.58 s |
| scatter | 500,000 | 45.53 s / 38.92 s | 19.95 s / 17.40 s | 5.42 s / 5.31 s | 3.41 s / 3.31 s |
| bar | 10,000 | 0.21 s / 0.12 s | 0.18 s / 0.09 s | 0.20 s / 0.11 s | 0.15 s / 0.07 s |
| bar | 100,000 | 1.64 s / 1.48 s | 1.30 s / 1.15 s | 1.23 s / 1.15 s | 0.86 s / 0.79 s |
| bar | 500,000 | 16.53 s / 13.64 s | 12.52 s / 10.03 s | 8.65 s / 8.53 s | 5.88 s / 5.76 s |
