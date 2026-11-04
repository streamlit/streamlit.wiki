# ECharts layout defaults: before and after

Screenshots of `layout_repro_app.py` (250px-tall charts, SVG renderer) on `develop` and on the PR branch.

| Case | Comparison |
|------|------------|
| Title + subtext + `legend.top: "top"` | ![](l1-light-800.png) |
| Same at 400px wide | ![](l1-light-400.png) |
| Title + default legend + slider `dataZoom` | ![](l2-light-800.png) |
| Title + legend at `top: 0, right: 0` (unchanged) | ![](l3-light-800.png) |
| Default treemap (dark) | ![](m1-dark-800.png) |
| Treemap with `breadcrumb.show: false` | ![](m2-light-800.png) |
| Vertical `xAxis` and horizontal `yAxis` markLines | ![](r1-light-800.png) |
| `type: "average"` markLine on a vertical bar chart (dark) | ![](r2-dark-800.png) |
| Horizontal bar chart: `average` and `xAxis` lines are vertical (unchanged) | ![](r3-light-800.png) |
