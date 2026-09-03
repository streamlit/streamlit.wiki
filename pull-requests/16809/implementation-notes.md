# #8765 implementation notes

## Files changed

- `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaElementPreprocessor.ts`
- `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaElementPreprocessor.test.ts`
- `e2e_playwright/st_altair_chart_selection_bindings.py` (created)
- `e2e_playwright/st_altair_chart_selection_bindings_test.py` (created)

Verification-only: `work-tmp/debug/repro_8765_compile.mjs` (same fields-guard applied so the Phase 1 compile repro can be re-run).

## Exact condition used

In `prepareSpecForSelections`, encodings are injected only when a point param has neither `encodings` nor `fields`:

```ts
      if (
        param.select.type === "point" &&
        !("encodings" in param.select) &&
        isNullOrUndefined(param.select.encodings) &&
        !("fields" in param.select) &&
        isNullOrUndefined(param.select.fields)
      ) {
```

Shorthand `"point"` → `{ type: "point" }` conversion is unchanged. No `selectionMode` name filter. No `bind`-only skip.

## Test results

| Command | Result |
|---|---|
| `cd frontend && yarn test lib/src/components/elements/ArrowVegaLiteChart/useVegaElementPreprocessor.test.ts` | **Pass** (56 tests) |
| `make frontend-fast` | **Pass** |
| `make run-e2e-test e2e_playwright/st_altair_chart_selection_bindings_test.py` | **Assertions pass**. Teardown **error** only for missing snapshot `st_altair_chart_selection_bindings-radio_on_select_rerun[chromium]` (update via `make update-snapshots`). |
| `make run-e2e-test e2e_playwright/st_altair_chart_basic_select_test.py::test_point_selection_scatter_chart_displays_selection_text` | **Pass** (altair#3285 / unprojected click selection still PointSelection) |

`compile()` assertion **was included** in `does not add encodings to point selections with fields and a radio bind` and passed (exactly one radio bind signal). Streamlit theme/config on the processed spec did not block compile.

E2E locator notes:

- `get_by_role("radio")` and `get_by_role("combobox")` match Vega-embed bind widgets.
- `on_select="ignore"` does not register a widget id, so `key=` does not add `st-key-*`. The ignore chart is wrapped in `st.container(key="bind_radio_ignore")` for `get_element_by_key`.

## How the original repro is gone

1. **Compile repro** (`node work-tmp/debug/repro_8765_compile.mjs` after the fields-guard): with `selectionMode=["single"]`, `og_select.select` stays `{ type, fields: ["Origin"], toggle }` (no encodings). Radio/select bind signal count is **1** (`og_select_Origin`), not 3. Unprojected `single` still gets `encodings: ["color", "x", "y"]`. `#10308` store init is `[3]` on `index` only, not duplicated onto other encodings.
2. **E2E** on the issue-shaped radio chart with `on_select="rerun"` + `selection_mode="single"`: one `"Region:"` label and **3** radios (not 9) on both ignore and rerun charts; combobox count is 1 for `binding_select`. Clicking Europe does not spawn extra radios; graphics-document stays visible.

Did not start `make debug` (no browser MCP; E2E already counted radios on the rerun chart). No debug servers left running.

## Remaining risk

- A Vega-Lite param with `bind` but **neither** `fields` nor `encodings` still gets encodings injection. Altair’s documented widget binds set `fields`; this was an explicit non-fix.
- `prepareSpecForSelections` only runs when the spec has top-level `params` **and** `encoding`. Nested/composed views that keep encodings off the top-level spec are unchanged (pre-existing).
- E2E snapshot is not in the tree yet; CI needs `make update-snapshots`. Widget counts are the deterministic signal.
- Two radio charts in the E2E app share Altair param name `og_select`, so HTML radio `name` attributes can collide across views. Counts are scoped per keyed container; this is test-app only.
