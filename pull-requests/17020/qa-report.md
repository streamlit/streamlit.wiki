# QA report: Graphviz record-node spacing (#7397)

## Feature under test

`st.graphviz_chart` record/HTML labels should have even left/right padding.
DOT `fontname`/`fontsize` should be honored.

## Environment

- Debug app: `work-tmp/debug/test_graphviz_record.py` at `http://localhost:3001`
- Chromium Playwright measurements and screenshots

## Results

| Case | Result |
|---|---|
| Issue #7397 record-shape repro | Pass — Node0/1/2 left vs right pad differ by <1.3px (was growing with label length) |
| Native Graphviz font | Pass — Times 14px, not Source Sans |
| DOT `fontname=Courier fontsize=12` | Pass — Courier 12px is painted |
| Unit: no descendant font CSS | Pass |
| E2E padding assertion | Pass (chromium) |
| E2E counts / sanitization / dimensions | Pass |

Screenshots: `work-tmp/debug/graphviz_record_nodes.png`, `graphviz_courier_font.png`.

## Issues found

None blocking. Linux visual snapshots for existing Graphviz charts will need a CI `update-snapshots` pass because text is no longer restyled to the theme font.

## Verdict

Ready to PR.
