# Starlette Follow-up Experiment Results

- Browser: `chromium`; concurrency: `10` sessions
- Comparison basis: round-2 baseline for the same scenario

| Experiment | Scenario | load p50 | vs baseline | rerun p99 | vs baseline | mem peak | vs baseline | threads | vs baseline | failures |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Round 2 Baseline | simple_app | 1811.95 | +0.0% | 438.61 | +0.0% | 115.38 | +0.0% | 47 | +0.0% | 0 |
| Round 2 Baseline | caching_app | 1605.62 | +0.0% | 436.57 | +0.0% | 117.92 | +0.0% | 54 | +0.0% | 0 |
| Round 2 Baseline | widget_heavy_app | 2167.52 | +0.0% | 413.12 | +0.0% | 120.00 | +0.0% | 60 | +0.0% | 0 |
| Round 2 Baseline | fragment_app | 1616.75 | +0.0% | 418.19 | +0.0% | 117.42 | +0.0% | 45 | +0.0% | 0 |
| Round 2 Baseline | many_messages_app | 5413.56 | +0.0% | 2380.76 | +0.0% | 121.03 | +0.0% | 58 | +0.0% | 0 |
| F1 Session-only static bypass | simple_app | 2725.64 | +50.4% | 502.24 | +14.5% | 118.94 | +3.1% | 56 | +19.1% | 0 |
| F1 Session-only static bypass | caching_app | 3188.87 | +98.6% | 567.48 | +30.0% | 117.25 | -0.6% | 49 | -9.3% | 0 |
| F2 GZip-only static bypass | simple_app | 1007.13 | -44.4% | 439.69 | +0.2% | 96.97 | -16.0% | 56 | +19.1% | 0 |
| F2 GZip-only static bypass | caching_app | 1293.89 | -19.4% | 363.92 | -16.6% | 96.94 | -17.8% | 59 | +9.3% | 0 |
| F3 Full static bypass + AnyIO N=24 | simple_app | 1051.04 | -42.0% | 420.06 | -4.2% | 96.17 | -16.6% | 33 | -29.8% | 0 |
| F3 Full static bypass + AnyIO N=24 | caching_app | 1457.34 | -9.2% | 644.22 | +47.6% | 96.56 | -18.1% | 36 | -33.3% | 0 |
| F3 Full static bypass + AnyIO N=24 | widget_heavy_app | 2943.05 | +35.8% | 543.16 | +31.5% | 99.98 | -16.7% | 35 | -41.7% | 0 |
| F3 Full static bypass + AnyIO N=28 | simple_app | 1065.74 | -41.2% | 365.45 | -16.7% | 96.39 | -16.5% | 43 | -8.5% | 0 |
| F3 Full static bypass + AnyIO N=28 | caching_app | 1219.54 | -24.0% | 456.06 | +4.5% | 96.44 | -18.2% | 43 | -20.4% | 0 |
| F3 Full static bypass + AnyIO N=28 | widget_heavy_app | 1858.83 | -14.2% | 420.98 | +1.9% | 99.48 | -17.1% | 44 | -26.7% | 0 |
| F3 Full static bypass + AnyIO N=32 | simple_app | 1129.28 | -37.7% | 380.19 | -13.3% | 96.67 | -16.2% | 47 | +0.0% | 0 |
| F3 Full static bypass + AnyIO N=32 | caching_app | 1123.11 | -30.1% | 366.09 | -16.1% | 96.53 | -18.1% | 43 | -20.4% | 0 |
| F3 Full static bypass + AnyIO N=32 | widget_heavy_app | 1874.73 | -13.5% | 463.09 | +12.1% | 99.30 | -17.2% | 47 | -21.7% | 0 |
| F4 Batched sender task | widget_heavy_app | 2223.64 | +2.6% | 534.91 | +29.5% | 122.78 | +2.3% | 51 | -15.0% | 0 |
| F4 Batched sender task | many_messages_app | 3835.94 | -29.1% | 844.84 | -64.5% | 119.39 | -1.4% | 49 | -15.5% | 0 |
| F4 Batched sender task | fragment_app | 1701.20 | +5.2% | 384.38 | -8.1% | 118.34 | +0.8% | 49 | +8.9% | 0 |
