# Non-finite values and sparkline domain probes (PR #18496)

Three headless-Vega probes were run during review of [#18496](https://github.com/streamlit/streamlit/pull/18496). Each was a temporary Vitest file (not part of the PR) that built `st.metric` sparkline specs with `getMetricChartSpec`, compiled them with Vega-Lite, and ran them in a Vega `View` with `renderer: "none"`. Warning counts only include Vega's `Infinite extent for field ...` warning.

## 1. NaN and ±Infinity in sparklines (`inf-probe.txt`)

Each case runs in three variants:

- **develop**: raw values, develop's area baseline (computed from the raw data), no prune.
- **develop-spec+prune**: the same spec with the first commit's prune rule. This is what the first commit shipped.
- **branch**: non-finite values mapped to `null`, non-finite values excluded from the area baseline, and the finite-filter prune rule.

Columns: `y` is the resolved y-scale domain, `svgHasNaN/Inf` checks the rendered SVG for `NaN`/`Infinity`.

Key facts:

- Vega's `Extent` transform discards the whole extent of a field if any value is ±Infinity and logs the warning. The scale then uses its other domain fields, or `[null, null]` if none are left.
- On develop, line sparklines already drew ±Infinity as gaps (Vega-Lite's validity filter drops those rows from the mark data, and other fields still supplied `[1, 4]`), but each chart logged 3 warnings.
- Area sparklines broke on develop. A leading NaN made the `y2` baseline `NaN` (NaN in the SVG path). For `[-inf, -1]` and `[inf]` the baseline became ±Infinity, and Vega's parser throws `Unrecognized signal name: "Infinity"`.
- The first commit's prune rule dropped the finite-filtered highlight field and kept a field that still held ±Infinity. Vega discarded that extent, so line domains became `[null, null]` and area domains collapsed to `[1, 1]` / `[0, 0]`. The final AI review found this regression.
- The prune now drops a highlight field only if a kept field's dataset also filters non-finite values. That filter is Vega-Lite's validity filter `isValid(datum["y"]) && isFinite(+datum["y"])`, listed at the end of the output. With values mapped to `null`, the branch matches develop's line domains with zero warnings and fixes the area parse errors. A series with no finite values at all (`[inf]`) still warns, which is expected.

```text
line  mid inf      develop: y=[1,4] warnings=3 svgHasNaN/Inf=false
                   develop-spec+prune: y=[null,null] warnings=1 svgHasNaN/Inf=false
                   branch: y=[1,4] warnings=0 svgHasNaN/Inf=false
line  mid -inf     develop: y=[1,4] warnings=3 svgHasNaN/Inf=false
                   develop-spec+prune: y=[null,null] warnings=1 svgHasNaN/Inf=false
                   branch: y=[1,4] warnings=0 svgHasNaN/Inf=false
line  nan+inf      develop: y=[1,4] warnings=3 svgHasNaN/Inf=false
                   develop-spec+prune: y=[null,null] warnings=1 svgHasNaN/Inf=false
                   branch: y=[1,4] warnings=0 svgHasNaN/Inf=false
line  leading NaN  develop: y=[1,4] warnings=2 svgHasNaN/Inf=true
                   develop-spec+prune: y=[1,4] warnings=0 svgHasNaN/Inf=true
                   branch: y=[1,4] warnings=0 svgHasNaN/Inf=false
line  [-inf,-1]    develop: y=[-1,-1] warnings=3 svgHasNaN/Inf=true
                   develop-spec+prune: y=[null,null] warnings=1 svgHasNaN/Inf=true
                   branch: y=[-1,-1] warnings=0 svgHasNaN/Inf=false
line  [inf]        develop: y=[null,null] warnings=5 svgHasNaN/Inf=true
                   develop-spec+prune: y=[null,null] warnings=1 svgHasNaN/Inf=true
                   branch: y=[null,null] warnings=1 svgHasNaN/Inf=false
area  mid inf      develop: y=[1,4] warnings=3 svgHasNaN/Inf=false
                   develop-spec+prune: y=[1,1] warnings=1 svgHasNaN/Inf=false
                   branch: y=[1,4] warnings=0 svgHasNaN/Inf=false
area  mid -inf     develop: y=[0,4] warnings=3 svgHasNaN/Inf=false
                   develop-spec+prune: y=[0,0] warnings=1 svgHasNaN/Inf=false
                   branch: y=[1,4] warnings=0 svgHasNaN/Inf=false
area  nan+inf      develop: y=[1,4] warnings=3 svgHasNaN/Inf=false
                   develop-spec+prune: y=[1,1] warnings=1 svgHasNaN/Inf=false
                   branch: y=[1,4] warnings=0 svgHasNaN/Inf=false
area  leading NaN  develop: y=[1,4] warnings=3 svgHasNaN/Inf=true
                   develop-spec+prune: y=[1,4] warnings=1 svgHasNaN/Inf=true
                   branch: y=[1,4] warnings=0 svgHasNaN/Inf=false
area  [-inf,-1]    develop: PARSE THROWS: Error: Unrecognized signal name: "Infinity"
                   develop-spec+prune: PARSE THROWS: Error: Unrecognized signal name: "Infinity"
                   branch: y=[-1,-1] warnings=0 svgHasNaN/Inf=false
area  [inf]        develop: PARSE THROWS: Error: Unrecognized signal name: "Infinity"
                   develop-spec+prune: PARSE THROWS: Error: Unrecognized signal name: "Infinity"
                   branch: y=[0,0] warnings=1 svgHasNaN/Inf=false
bar   mid inf      develop: y=[0,4] warnings=2 svgHasNaN/Inf=false
                   develop-spec+prune: y=[0,4] warnings=0 svgHasNaN/Inf=false
                   branch: y=[0,4] warnings=0 svgHasNaN/Inf=false
bar   mid -inf     develop: y=[0,4] warnings=2 svgHasNaN/Inf=false
                   develop-spec+prune: y=[0,4] warnings=0 svgHasNaN/Inf=false
                   branch: y=[0,4] warnings=0 svgHasNaN/Inf=false
bar   nan+inf      develop: y=[0,4] warnings=2 svgHasNaN/Inf=false
                   develop-spec+prune: y=[0,4] warnings=0 svgHasNaN/Inf=false
                   branch: y=[0,4] warnings=0 svgHasNaN/Inf=false
bar   leading NaN  develop: y=[0,4] warnings=2 svgHasNaN/Inf=false
                   develop-spec+prune: y=[0,4] warnings=0 svgHasNaN/Inf=false
                   branch: y=[0,4] warnings=0 svgHasNaN/Inf=false
bar   [-inf,-1]    develop: y=[-1,0] warnings=2 svgHasNaN/Inf=false
                   develop-spec+prune: y=[-1,0] warnings=0 svgHasNaN/Inf=false
                   branch: y=[-1,0] warnings=0 svgHasNaN/Inf=false
bar   [inf]        develop: y=[null,null] warnings=7 svgHasNaN/Inf=false
                   develop-spec+prune: y=[null,null] warnings=5 svgHasNaN/Inf=false
                   branch: y=[null,null] warnings=5 svgHasNaN/Inf=false
filters:
  data_1: isValid(datum["x"]) && isFinite(+datum["x"]) && isValid(datum["y"]) && isFinite(+datum["y"])
  data_2: length(data("metric_chart_6ikdridx_hover_selection_store")) && vlSelectionTest("metric_chart_6ikdridx_hover_selection_store", datum)
  data_2: isValid(datum["x"]) && isFinite(+datum["x"]) && isValid(datum["y"]) && isFinite(+datum["y"])
```

## 2. Sparkline approaches compared (`sparkline-probe.txt`)

Three ways to silence the warning for sparklines on regular data (plus one NaN case and 1k/10k-point series), compared against `cur` (the sparkline spec without any fix):

- **prune**: the `pruneRedundantDomainFields` patch on the compiled Vega spec.
- **explicit**: explicit x/y `scale.domain` values computed from the data.
- **merged**: the detection and highlight layers merged into one point layer with conditional opacity, so only one hover layer is left.

`domains ...=cur:true` means the resolved x/y domains match `cur`. `hover ms` is the average time per hover update (selection store insert + `runAsync`).

All three approaches remove all 4 warnings and keep the domains identical. Conditional opacity makes hover roughly 8–14× slower at 1k–10k points (for example, 53 ms vs 4 ms per hover at 10k points for line charts), likely because every hover update re-evaluates the opacity condition for every point instead of encoding only the highlighted one.

```text
line
  n=4 first=1 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.06/0.05/0.11
  n=4 first=-3 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.03/0.03/0.07
  n=1 first=7 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.03/0.03/0.04
  n=3 first=5 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.03/0.03/0.06
  n=4 first=10 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.03/0.02/0.07
  n=1000 first=0 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.44/0.42/3.70
  n=10000 first=0 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=4.06/4.41/53.39
bar
  n=4 first=1 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.03/0.03/0.05
  n=4 first=-3 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.03/0.03/0.05
  n=1 first=7 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.03/0.03/0.04
  n=3 first=5 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.03/0.03/0.04
  n=4 first=10 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.03/0.02/0.04
  n=1000 first=0 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.47/0.47/3.90
  n=10000 first=0 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=4.51/4.46/61.55
area
  n=4 first=1 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.04/0.04/0.06
  n=4 first=-3 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.03/0.02/0.05
  n=1 first=7 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.02/0.02/0.03
  n=3 first=5 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.02/0.02/0.04
  n=4 first=10 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.02/0.02/0.03
  n=1000 first=0 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=0.46/0.46/3.65
  n=10000 first=0 | warn cur/prune/explicit/merged=4/0/0/0 | domains prune=cur:true explicit=cur:true merged=cur:true | hover ms prune/explicit/merged=4.43/4.39/52.35
```

## 3. Vega-Lite's data-driven sparkline domains (`sparkline-probe2.txt`)

This probe printed the x/y domains (and the area `y2` baseline) that Vega-Lite derives from the data in NaN/Infinity edge cases. It checks what explicit ranges would have to reproduce. Observations:

- Bars drop invalid rows from the x domain while line/area keep them (`leading NaN`: bar `x≈[0.97, 3.03]`, line `x=[0, 3]`; `one finite`: bar `x=[1, 1]`, line `x=[0, 2]`).
- Bars pad the continuous x domain by a fraction of a step and include zero in y. Line/area use `zero: false`.
- Single-value, all-NaN, all-negative and zero-crossing series each resolve differently per mark type.

These are the reasons explicit ranges were rejected. They would duplicate Vega-Lite's per-mark rules in Streamlit, and a wrong range clips the chart. The prune only removes a field when a kept field covers the same finite-filtered rows. If it doesn't match a spec, it leaves the spec unchanged, so the worst case is that the warnings come back.

Note: this probe ran with the **first commit's prune rule** and that commit's area baseline. Its `inf` / `-inf first` rows for line/area show that rule's collapsed domains (`[null, null]`, `[1, 1]`, `[0, 0]`), not develop's behavior. The `y2=NaN` values show the old baseline, which the branch now computes from finite values only (see probe 1).

```text
line  leading NaN    x=[0,3] y=[1,4]
line  trailing NaN   x=[0,3] y=[1,4]
line  middle NaN     x=[0,3] y=[1,4]
line  inf            x=[0,2] y=[null,null]
line  -inf first     x=[0,2] y=[null,null]
line  all NaN        x=[0,1] y=[null,null]
line  one finite     x=[0,2] y=[5,5]
line  all negative   x=[0,2] y=[-8,-2]
line  crossing zero  x=[0,3] y=[-3,4]
line  positive       x=[0,2] y=[100,110]
bar   leading NaN    x=[0.9652777777777777,3.0347222222222223] y=[0,4]
bar   trailing NaN   x=[-0.03472222222222232,2.0347222222222223] y=[0,4]
bar   middle NaN     x=[-0.05208333333333348,3.0520833333333335] y=[0,4]
bar   inf            x=[-0.03472222222222232,2.0347222222222223] y=[0,3]
bar   -inf first     x=[0.9826388888888888,2.017361111111111] y=[0,3]
bar   all NaN        x=[null,null] y=[null,null]
bar   one finite     x=[1,1] y=[0,5]
bar   all negative   x=[-0.03472222222222232,2.0347222222222223] y=[-8,0]
bar   crossing zero  x=[-0.05208333333333348,3.0520833333333335] y=[-3,4]
bar   positive       x=[-0.03472222222222232,2.0347222222222223] y=[0,110]
area  leading NaN    x=[0,3] y=[1,4] y2=NaN
area  trailing NaN   x=[0,3] y=[1,4] y2=1
area  middle NaN     x=[0,3] y=[1,4] y2=1
area  inf            x=[0,2] y=[1,1] y2=1
area  -inf first     x=[0,2] y=[0,0] y2=0
area  all NaN        x=[0,1] y=[null,null] y2=NaN
area  one finite     x=[0,2] y=[5,5] y2=NaN
area  all negative   x=[0,2] y=[-8,-2] y2=-8
area  crossing zero  x=[0,3] y=[-3,4] y2=0
area  positive       x=[0,2] y=[100,110] y2=100
```
