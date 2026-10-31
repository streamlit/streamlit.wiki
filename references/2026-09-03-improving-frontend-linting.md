# Improving frontend linting

A combined plan for tightening Streamlit's frontend lint rules, cleaning existing
debt, and rolling the work out as small PRs. Written so a coding agent can pick
the next PR from the [queue](#pr-queue) without re-auditing the tree.

Prompted by [PR #16749](https://github.com/streamlit/streamlit/pull/16749)
(`@typescript-eslint/no-deprecated`): one high-signal rule, a mechanical
cleanup, documented exceptions where a drop-in replacement is not equivalent.
Treat that PR as the playbook, not a one-off.

> Agent-generated (2026-09-03). Synthesizes three independent audits (Grok 4.6,
> Opus 5, GPT 5.6) plus a live pass over `frontend/` in this workspace. Counts
> are **upper bounds** from default rule options unless noted. Re-check
> `frontend/.oxlintrc.json` and `frontend/eslint.config.mjs` before starting a
> PR — if a rule is already `"error"`, skip that row.

## How an agent should use this file

Prefer the `/implementing-frontend-linting` skill (`.claude/skills/implementing-frontend-linting/SKILL.md`). With no argument it implements the next `Not started` row; with an ID (`P0.1`) it implements that row.

1. Read [Oxlint vs ESLint](#oxlint-vs-eslint) and [Playbook](#playbook).
2. Open the live configs (`frontend/.oxlintrc.json`, `frontend/eslint.config.mjs`).
3. Take the first [PR-queue](#pr-queue) row whose **Status** is `Not started`
   (re-check the live configs; skip the row if the rules are already errors).
4. Stay under **1,000 changed lines**. If a slice would exceed ~800, split by
   workspace (`lib` → `app` → `connection` → remaining) or by directory.
5. Enable the rule in the **same** PR as the cleanup so the drift cannot return.
6. Prefer **oxlint** for every non-type-aware rule. Do not set the same rule to
   error in both linters.
7. Every remaining disable needs a `-- reason` (ESLint) or equivalent comment.
8. Verify with the commands in [Verification](#verification).
9. Do not start a later wave while an earlier wave's config-only lock-in is
   still unmerged, unless the later work is in a disjoint directory.
10. Update this file's **Status** column in the wiki: `In progress` with the
    streamlit PR link when you open it; `Implemented` with the PR link when it
    merges. Wiki updates are a separate commit on `streamlit/streamlit.wiki`
    `master`.

---

## Oxlint vs ESLint

**Prefer oxlint as the default home for new and migrated rules.** Keep ESLint as
a shrinking second pass. Do not remove ESLint in this program.

### Why oxlint first

- **Speed.** On this frontend, a full oxlint extra-category pass is on the order
  of **2–20 seconds**. A cold type-aware ESLint pass is on the order of
  **3–4 minutes**. Pre-commit already runs oxlint (with `--fix --deny-warnings`)
  on changed frontend files; ESLint is the expensive workspace script.
- **Today's oxlint is underused.** `.oxlintrc.json` loads `unicorn`,
  `typescript`, `oxc`, and `jsx-a11y`, and inherits the default **correctness**
  category only. The `react`, `import`, `vitest`, `promise`, and `react-perf`
  plugins are off, so most of oxlint never runs.
- **Type-aware oxlint is now real.** `oxlint-tsgolint` (stable, 2026-07) covers
  59/61 typescript-eslint type-aware rules and requires TypeScript 7. This repo
  already type-checks with TS 7 (`typescript-v7` alias in `frontend/AGENTS.md`).
  A dedicated spike is the largest remaining CI-time win — but it is a spike,
  not PR-01.
- **Dual-error is harmful.** If the same check is an error in both tools,
  suppressions fork (`eslint-disable` vs `oxlint-disable`). Pick one linter per
  rule. Oxlint already honors `eslint-disable` comments; still do not rely on
  that as a reason to duplicate.

### What must stay on ESLint for now

| Keep on ESLint | Why |
| --- | --- |
| `eslint-plugin-streamlit-custom` (5 rules) | No oxlint port yet. These are Streamlit-specific. |
| `eslint-plugin-testing-library` | Not an oxlint plugin. |
| Type-aware `@typescript-eslint/*` until tsgolint is proven here | `no-floating-promises`, `no-misused-promises`, `no-deprecated`, `switch-exhaustiveness-check`, `prefer-optional-chain`, and the `no-unsafe-*` family. |
| `@eslint-react/*` type-checked rules with no oxlint twin | Overlap with oxlint `react` is incomplete. |
| `eslint-plugin-import-x` path/order/extensions | Oxlint `import` is useful for **cycles**, not a full replacement for our resolver + `import-x/order`. |
| `no-relative-import-paths`, lodash plugin, restricted imports/globals | Custom policy, already tuned. |

### Migration shape (do not skip steps)

1. **This program:** cherry-pick oxlint rules; turn overlapping ESLint copies
   **off** when the oxlint rule is the source of truth.
2. **Follow-up:** add `eslint-plugin-oxlint` so ESLint automatically disables
   rules oxlint already covers.
3. **Spike (own PR, no drive-by):** add `oxlint-tsgolint`, run
   `oxlint --type-aware` on a throwaway branch, compare
   `no-floating-promises` / `no-unsafe-*` / `no-deprecated` against ESLint.
   `oxlint --type-aware` fails today with *Failed to find tsgolint executable*.
4. **Later:** port `streamlit-custom` to oxlint JS plugins if the API is stable
   enough; then ESLint only remains for testing-library and leftovers.

**Do not** enable oxlint categories `pedantic`, `style`, or `restriction`
wholesale. Cherry-pick rules. A full dump is ~140k diagnostics, dominated by
`no-magic-numbers` (~58k).

---

## Current baseline

Scope: `frontend/{app,lib,connection,utils,component-lib,component-v2-lib,eslint-plugin-streamlit-custom}/src`.
Generated protobuf (`lib/src/proto.js`, `lib/src/proto.d.ts`,
`frontend/protobuf/proto.*`) and `lib/src/vendor/**` are out of scope.

**Already on (do not re-enable):**

- Oxlint: correctness + a small jsx-a11y set.
- ESLint: `recommended` + `recommendedTypeChecked` +
  `@eslint-react/recommended-type-checked` + React hooks recommended.
- Custom: `no-hardcoded-theme-values`, `use-strict-null-equality-checks`,
  `no-force-reflow-access`, `no-aria-hidden-with-focusable-children`,
  `enforce-memo` (elements/widgets only).
- `@typescript-eslint/no-deprecated` (PR #16749).
- `@typescript-eslint/no-explicit-any` is **already** an error via
  `recommendedTypeChecked` (22 documented disables). Do not list it as a new rule.
- `react-hooks/no-deriving-state-in-effects` is already an error.
- `reportUnusedDisableDirectives: true` — the tree has no unused-disable debt.
- Knip reports no dead files/exports (dependency checks are a separate topic).

**Explicitly off, worth turning back on later in this plan:**

```text
@typescript-eslint/no-unsafe-argument | assignment | call | member-access | return
@typescript-eslint/unbound-method
react-hooks/refs
react-hooks/set-state-in-effect
@eslint-react/set-state-in-effect
@eslint-react/exhaustive-deps
@eslint-react/jsx-no-useless-fragment
@eslint-react/use-state
no-shadow / no-param-reassign
```

The config comment on `no-unsafe-*` ("far too many") is **stale**. Production
is ~207–225 findings across ~15 files, clustered in Arrow / Vega / Plotly /
DeckGL / DataFrame.

---

## Config bugs to fix before adding rules

### Bug 1 — Testing Library preset was discarded (fixed in [#16795](https://github.com/streamlit/streamlit/pull/16795))

P0.1 restored the recommended-preset spread **inside** `rules` in
`frontend/eslint.config.mjs`. The old pattern spread
`testingLibrary.configs["flat/react"]` then **replaced** `rules`, so only
`prefer-user-event`, `prefer-screen-queries` (warn), and `prefer-find-by`
ran. Do not re-do that restore.

**Keep these recommended-preset rules `"off"`** until their Wave 6 PRs
(do not enable them in later Wave 0–5 work):

- `no-node-access` (316) and `no-container` (25) — noisy for dataframe /
  canvas / CSS-structure tests
- `prefer-presence-queries` (13), `no-unnecessary-act` (7),
  `no-manual-cleanup` (6), `render-result-naming-convention` (38)

`prefer-implicit-assert` (342) is **not** in the recommended preset. Spreading
the preset does not enable it; do not add it until P6.2/P6.3.

```js
rules: {
  ...testingLibrary.configs["flat/react"].rules,
  ...vitest.configs.recommended.rules,
  // Recommended rules with existing debt; enable in Wave 6.
  "testing-library/no-node-access": "off",                  // P6.4
  "testing-library/no-container": "off",                    // P6.5
  "testing-library/prefer-presence-queries": "off",         // P6.1
  "testing-library/no-unnecessary-act": "off",              // P6.1
  "testing-library/no-manual-cleanup": "off",               // P6.1
  "testing-library/render-result-naming-convention": "off", // P6.6
  // keep explicit Streamlit overrides below
}
```

The cheap subset (`no-wait-for-multiple-assertions` plus 0-hit recommended
rules) is already on after P0.1. Remaining recommended-preset debt:

| Rule | Tests | Action |
| --- | ---: | --- |
| `prefer-presence-queries` | 13 | P6.1 |
| `no-unnecessary-act` | 7 | P6.1 |
| `no-manual-cleanup` | 6 | P6.1 |
| `render-result-naming-convention` | 38 | P6.6 (Enzyme leftovers) |
| `no-node-access` / `no-container` | 316 / 25 | P6.4 / P6.5 |

### Bug 2 — Oxlint runs a small fraction of its rules

Enabling a plugin without disabling its high-count correctness rules will fail
CI immediately (`react/refs` 92, `vitest/require-mock-type-parameters` 1650).
When adding plugins, **cherry-pick** rules and explicitly `"off"` the rest of
that plugin's correctness set until the matching cleanup PR.

---

## Top 40 rules to activate

Ranked by **value for this frontend** (widget falsy bugs, protobuf/`any` drift,
React compiler readiness, hot-path cycles), not by smallest count. Huge
stylistic rules are in [Do not enable](#do-not-enable). Cheap lock-ins that are
not in this table still belong in the [PR queue](#pr-queue).

**Tool:** `ox` = enable in oxlint (preferred). `es` = ESLint / type-aware.
`ox+es` = either; prefer oxlint and turn the ESLint copy off.

Counts are violations, not files. "src" = non-test. Where audits disagreed,
the range is shown.

| # | Rule | Tool | Src (total) | Why this codebase |
|---|---|---|---|---|
| 1 | `@typescript-eslint/prefer-nullish-coalescing` | es | 194–196 (220) | `\|\|` discards legitimate `0` / `""` / `false` in widgets, widths, theme, markdown. Do **not** blind `--fix`. |
| 2 | `@typescript-eslint/no-unnecessary-condition` | es | 364–365 (491) | Dead `?.` and always-true guards after protobuf/type tightenings. ~52 are "no overlap / always falsy" (bug-fix first); the rest is redundancy. |
| 3 | `react-hooks/refs` | es + ox `react/refs` | 103 (ox 92) | Compiler / React 19: refs read/written during render. Hot: `ComponentInstance` 22, `SingleDateTimeInput` 12, `Multiselect` 10. |
| 4 | `react-hooks/set-state-in-effect` | es + ox `react/set-state-in-effect` | 31 (ox 19) | Extra renders; hits `useBasicWidgetState`, date/number/slider, DataFrame hooks, `AppView`, `Dialog`. |
| 5 | `@typescript-eslint/no-unsafe-argument` | es | 34–38 (45) | Highest-signal `no-unsafe-*` member. `any` crossing a typed API. Enable **src only**. |
| 6 | `@typescript-eslint/no-unsafe-return` | es | 27–32 (64) | `any` infects every caller. Shared parsers/hooks. Src first (~32). |
| 7 | `@typescript-eslint/no-unsafe-call` | es | 9 (86) | Only ~9 production findings. Cheap follow-on to #6. |
| 8 | `@typescript-eslint/no-unsafe-assignment` + `no-unsafe-member-access` | es | 66+71 src | Clustered in Vega preprocessor, Arrow formatters, Plotly, DeckGL, `EditingState`. Per-subsystem PRs. |
| 9 | `@typescript-eslint/unbound-method` | es | 49 (876) | Real `this` loss in src (`AudioInput` 9). Tests are `expect(obj.method)` noise (827). **Src only.** |
| 10 | `typescript/consistent-type-imports` | ox | 729 (1059) | Autofix. Unlocks `verbatimModuleSyntax` and makes `import/no-cycle` meaningful. Split by workspace. |
| 11 | `typescript/no-import-type-side-effects` | ox | 25 (37) | `import { type X, runtimeY }` can keep a runtime import. Do before or with #10. |
| 12 | `import/no-cycle` | ox import plugin | 75 / 28 files | Cycles sit on the render hot path: `render-tree/*`, `AppNode.ts`, `theme/*`, `Block.tsx`. Type-only imports (#10) remove some edges first. |
| 13 | `eqeqeq` | ox | 14 (all src) | Residual `==` after `streamlit-custom/use-strict-null-equality-checks`. Watch protobuf enum compares. |
| 14 | `unicorn/no-array-sort` | ox | 7 (18) | In-place `.sort()` mutates caller arrays. Real bug in `EditingState.deleteRows`. Pair with `no-array-reverse`. |
| 15 | `unicorn/prefer-add-event-listener` | ox | 6 | `el.onmessage = fn` clobbers handlers. All 6 are iframe / `postMessage` plumbing. |
| 16 | `promise/always-return` | ox promise plugin | 13 | `.then()` that neither returns nor throws; downstream `.catch()` never sees failures. |
| 17 | `promise/catch-or-return` | ox promise plugin | 1 | Floated `Promise.resolve().then(...)` in `App.tsx`; the `no-floating-promises` suppression also drops handler exceptions. |
| 18 | `require-atomic-updates` | es | 4 | Ref races across `await` in `useWaveformController` and `useVegaEmbed`. |
| 19 | `@typescript-eslint/use-unknown-in-catch-callback-variable` | es | 15 (all src) | `.catch(err =>` types `err` as `any` and feeds `no-unsafe-*`. |
| 20 | `@typescript-eslint/no-misused-spread` | es | 3 (54) | Spreading class instances. Three production hits (`MetricsManager`, `DefaultStreamlitEndpoints`, `ChatInput`). Src first. |
| 21 | `@typescript-eslint/no-confusing-void-expression` | es | 132 (313) | `onClick={() => voidFn()}` returning `undefined` into props. Autofixable; consider `ignoreArrowShorthand` if noisy. |
| 22 | `unicorn/prefer-string-replace-all` | ox | 29 (43) | Sequel to #16749 `substr` → `slice`. Autofix. |
| 23 | `unicorn/prefer-string-slice` | ox | 11 (16) | Leftover `substring` after #16749. |
| 24 | `unicorn/prefer-at` | ox | 15 (36) | `arr[i]` vs `arr.at(i)` (`undefined` on OOB). Autofix; review negative-index intent. |
| 25 | `unicorn/prefer-number-properties` | ox | 45 (79) | Global `isNaN("") === true`. Hits `NumberInput` and theme radius parsing. Prefer `Number.isNaN`. |
| 26 | `react-perf/jsx-no-new-function-as-prop` | ox react-perf | 113 (134) | Inline functions break `memo` children. **Scope to `components/elements/**` and `components/widgets/**`** (same as `enforce-memo`). Do not enable object/array variants globally. |
| 27 | `@eslint-react/exhaustive-deps` | es | 34 (35) | Extra compiler-oriented deps vs already-on `react-hooks/exhaustive-deps` (33 disables). Same wave as #3–#4. |
| 28 | `testing-library/no-wait-for-multiple-assertions` | es | 0 src / 11 tests | Multiple asserts in `waitFor` hide which transition timed out. First Testing Library restore. |
| 29 | `testing-library/prefer-implicit-assert` | es | 0 / 342 | Already in `frontend/AGENTS.md` (`getBy*` + `toBeInTheDocument` is redundant; prefer `toBeVisible`). Not enforced. Split by package. |
| 30 | `testing-library/no-node-access` | es | 0 / 316 | `.firstChild` / `querySelector` instead of roles. Noisy for canvas/grid; scope exceptions. |
| 31 | `jsdoc/check-tag-names` | ox jsdoc plugin | 23 | Invalid JSDoc tags render no IDE tooltip. Hits `FileUploadClient`, `StreamlitEndpoints`, Arrow utils. |
| 32 | `@typescript-eslint/ban-ts-comment` (`ts-expect-error: "allow-with-description"`) | es | 12 of 180 missing descriptions are src | 180 `@ts-expect-error` lack a description (297 in tests, 19 in src). Src first. |
| 33 | `@typescript-eslint/no-unnecessary-type-conversion` | es | 16 (19) | Redundant `String`/`Number`/`Boolean` when the type is already that. |
| 34 | `@typescript-eslint/no-unnecessary-boolean-literal-compare` | es | 13 | `x === true` on an already-boolean. 8/13 in DataFrame column loaders. |
| 35 | `@typescript-eslint/method-signature-style` | ox+es | 60 (12 files) | `method(): void` is bivariant; `method: () => void` is contravariant under `strictFunctionTypes`. 58 autofixable. |
| 36 | `oxc/no-accumulating-spread` | ox | 1 | Quadratic `reduce` spread in `useDeckGl.tsx`. |
| 37 | `eslint/radix` | ox | 1 | `parseInt(theme.sizes.borderWidth)` without `, 10`. |
| 38 | Zero-cost DOM/React guards | es+ox | 0 src | `react-hooks/void-use-memo`, `@eslint-react/dom-no-missing-iframe-sandbox`, `dom-no-unsafe-target-blank`, `dom-no-missing-button-type` (src), `@typescript-eslint/no-mixed-enums`. |
| 39 | Vitest correctness (not style) | ox vitest | 0 src | `no-focused-tests` (0), `no-duplicate-hooks` (1), `require-to-throw-message` (~10–12). **Never** `require-mock-type-parameters` (1650). |
| 40 | `@typescript-eslint/strict-boolean-expressions` | es | 983 (default opts) | Same falsy-collapse family as #1. Too large as a global first step. Stage: nullable booleans only, then strings, then numbers. Last of this list. |

### `no-unsafe-*` production breakdown (rules 5–8)

| Rule | Src | Tests | Enable order |
| --- | ---: | ---: | --- |
| `no-unsafe-call` | 9 | 77 | First |
| `no-unsafe-return` | 32 | 32 | First |
| `no-unsafe-argument` | 38 | 7 | Second |
| `no-unsafe-assignment` | 69 | 219 | Per subsystem |
| `no-unsafe-member-access` | 77 | 198 | Per subsystem |

Hottest production files: `useVegaElementPreprocessor.ts`, `arrowFormatUtils.ts`,
`PlotlyChart.tsx`, `EditingState.ts`, `useDeckGl.tsx`, `Quiver.ts`.

### Overlapping React effect rules (rules 3–4, 27)

`@eslint-react/set-state-in-effect` reports **59**; `react-hooks/set-state-in-effect`
reports **31**. They do not agree. **Enable one ESLint implementation as error,
not both.** Prefer `react-hooks/*` (already the source of `exhaustive-deps` /
`rules-of-hooks`) plus oxlint `react/refs` and `react/set-state-in-effect` as
the fast gate once the cleanup lands.

These are **refactors**, not autofix. `useBasicWidgetState` syncs widget manager
state in an effect on purpose; date/time inputs write callback refs during
render for form-clear. Budget a PR per widget family. `frontend/AGENTS.md`
already describes the intended end state ("You Might Not Need an Effect").

---

## Low-hanging fruit

Do these before the compiler / `no-unsafe-*` / nullish campaigns. They lock in
the #16749 playbook: turn the rule on so the cleanup cannot regress.

### Flip the switch — 0 source violations (config-only)

Enable in oxlint unless noted. Confirm `yarn oxlint` (and ESLint, for `es`
rows) stays green.

| Rule | Tool | Prevents |
| --- | --- | --- |
| `unicorn/prefer-keyboard-event-key` | ox | #16749 already moved `keyCode` → `event.key`. This **keeps** that cleanup. |
| `unicorn/prefer-array-some` | ox | `filter(fn).length` / `findIndex !== -1` instead of `.some()` |
| `unicorn/prefer-array-flat-map` | ox | `map().flat()` instead of `.flatMap()` |
| `unicorn/prefer-date-now` | ox | `new Date().getTime()` |
| `unicorn/prefer-regexp-test` | ox | `string.match(re)` used as a boolean |
| `unicorn/prefer-object-from-entries` | ox | Manual `reduce` into an object |
| `unicorn/prefer-modern-dom-apis` | ox | `appendChild` leftovers |
| `eslint/prefer-const` | ox | House style lock-in |
| `eslint/array-callback-return` | ox | Forgotten `return` in `map`/`filter`/`reduce` |
| `eslint/preserve-caught-error` | ox | `throw new Error(...)` dropping `cause` |
| `react/no-unstable-nested-components` | ox react | Matches already-on `@eslint-react/no-nested-component-definitions` |
| `unicorn/no-abusive-eslint-disable` | ox | File-wide `/* eslint-disable */` without a rule list (proto files already ignored) |
| `unicorn/require-post-message-target-origin` | ox | `postMessage` without a target origin (host communication) |
| `vitest/no-focused-tests` | ox vitest | `it.only` / `describe.only` in CI |
| `vitest/no-disabled-tests` | ox vitest | Optional; `it.skip` may be too strict if we use skip as a tracked TODO. Prefer `no-focused-tests` first. |
| `vitest/no-commented-out-tests` | ox vitest | Dead commented `it(...)` |
| `react-hooks/void-use-memo` | es | `useMemo` used only for side effects |
| `@eslint-react/dom-no-missing-iframe-sandbox` | es | Unsandboxed iframe regression |
| `@eslint-react/dom-no-unsafe-target-blank` | es | `target=_blank` without `noopener` |
| `@eslint-react/dom-no-missing-button-type` | es, **src only** | Implicit `type="submit"` (29 findings are tests) |
| `@typescript-eslint/no-mixed-enums` | es | Mixed string/numeric enum members (protobuf-heavy frontend) |
| `@eslint-react/no-unstable-default-props` | es | 0 src / 1 test helper defaulting a prop to `[]` |
| testing-library async guards with 0 hits | es | `no-wait-for-side-effects`, `await-async-queries`, `await-async-events` |
| Other probed ESLint 0-hit bug-class rules | es | `no-array-delete`, `no-self-compare`, `no-return-assign`, `no-sequences`, `no-template-curly-in-string`, `no-extend-native`, `guard-for-in`, `default-case-last`, `no-labels`, `import-x/no-self-import`, `no-useless-path-segments`, `no-empty-named-blocks` |

### One to five source edits

| Rule | Src | Notes |
| --- | ---: | --- |
| `oxc/no-accumulating-spread` | 1 | `useDeckGl.tsx` |
| `eslint/radix` | 1 | `parseInt(..., 10)` |
| `promise/catch-or-return` | 1 | Review error path; do not mechanical-suppress |
| `unicorn/no-typeof-undefined` | 1 | `x === undefined` |
| `oxc/no-map-spread` | 1 | Skip. Payoff is in-place mutation of mapped items; sites here are caller-owned JSON so we clone anyway. `oxc/no-accumulating-spread` covers the quadratic case. |
| `unicorn/no-instanceof-builtins` | 1–2 | `instanceof Array` → `Array.isArray` (iframe realms) |
| `unicorn/no-array-reverse` | 1–2 | Pair with `no-array-sort` |
| `eslint/no-unneeded-ternary` | 2 | `x ? true : false` |
| `typescript/no-dynamic-delete` | 2 | `delete obj[key]` |
| `unicorn/prefer-includes` | 5 | `indexOf !== -1` |
| `unicorn/prefer-set-has` | 5 | `includes` in a loop → `Set.has` (`Block.tsx`) |
| `unicorn/prefer-logical-operator-over-ternary` | 5 | `x ? x : y` → `??` / `\|\|` (review falsy) |
| `no-duplicate-imports` | 4–6 | Coordinate with type-import migration |
| `unicorn/prefer-add-event-listener` | 6 | See top-40 #15 |
| `react/self-closing-comp` | 6 | Autofix; optional, low product value |

`eslint/no-await-in-loop` is **1 src** (`useDataExporter` sequential CSV stream)
and 15 tests. Do not enable globally; the CSV write is intentionally ordered.

### Small autofix batch (still low-hanging, ≤30 src each)

`eqeqeq` (14), `prefer-at` (15), `prefer-string-slice` (11),
`prefer-string-replace-all` (29), `no-array-sort` (7), `jsx-no-useless-fragment`
(11 ESLint / 19 oxlint; currently off because of empty fragments — count is now
small), `no-unnecessary-type-conversion` (16),
`use-unknown-in-catch-callback-variable` (15), `no-import-type-side-effects` (25).

**Do not** fold `consistent-type-imports` (1059) or `prefer-nullish-coalescing`
(220) into this combo.

---

## PR queue

Each row is one PR (or one slice). Target **< 1,000 changed lines**. Mechanical
autofix PRs should still be reviewable: one rule family, one workspace if the
diff is large.

Playbook for every row: enable rule → fix or suppress with reason →
`yarn oxlint` + package `yarn lint` green → targeted tests.

**Status** values (keep the row; do not delete it):

- **Not started** — identified, not yet worked on.
- **In progress** — actively being worked on; put the streamlit PR or branch
  link in the Status cell.
- **Implemented** — merged; put the PR link in the Status cell.
- **Won't do** — declined or obsolete; note why in the Status cell.

### Wave 0 — config correctness (do first)

| ID | PR | Est. LOC | What to do | Status |
| --- | --- | ---: | --- | --- |
| **P0.1** | Restore Testing Library rules without the noisy ones | < 100 | Fix the `rules` spread. Enable 0-hit recommended TL rules + `no-wait-for-multiple-assertions` (11 tests). Leave recommended-preset debt off until Wave 6: `no-node-access`, `no-container`, `prefer-presence-queries`, `no-unnecessary-act`, `no-manual-cleanup`, `render-result-naming-convention`. Do not enable `prefer-implicit-assert` (not in the recommended preset; P6.2/P6.3). | Implemented ([#16795](https://github.com/streamlit/streamlit/pull/16795)) |
| **P0.2** | Oxlint plugins + zero-violation lock-ins | config only | Add `react`, `vitest`, `promise` plugins. Explicitly `"off"`: `react/refs`, `react/set-state-in-effect`, `react/preserve-manual-memoization`, `vitest/require-mock-type-parameters`. Enable the [flip-the-switch](#flip-the-switch--0-source-violations-config-only) oxlint rows, including `prefer-keyboard-event-key`. | Implemented ([#16807](https://github.com/streamlit/streamlit/pull/16807)) |
| **P0.3** | ESLint zero-cost guards | config only | `void-use-memo`, `dom-no-missing-iframe-sandbox`, `dom-no-unsafe-target-blank`, `dom-no-missing-button-type` (src only), `no-mixed-enums`, plus the 0-hit bug-class ESLint list. Fix the 1 test helper for `no-unstable-default-props` in this PR or P1.1. | Implemented ([#16856](https://github.com/streamlit/streamlit/pull/16856)) |

### Wave 1 — tiny correctness (oxlint-first)

| ID | PR | Est. LOC | Rules | Status |
| --- | --- | ---: | --- | --- |
| **P1.1** | One-finding oxlint/ESLint fixes | < 80 | `radix`, `no-accumulating-spread`, `no-typeof-undefined`, `no-instanceof-builtins`, `no-unneeded-ternary`, `no-dynamic-delete`, `no-unstable-default-props`. Skip `no-map-spread` (perf rule wants in-place mutation of mapped items; we clone caller-owned JSON instead). | Implemented ([#16877](https://github.com/streamlit/streamlit/pull/16877)) |
| **P1.2** | `eqeqeq` + array mutation | < 150 | `eqeqeq` (review protobuf enums), `unicorn/no-array-sort`, `unicorn/no-array-reverse`. Inspect `EditingState.deleteRows`. | Implemented ([#16910](https://github.com/streamlit/streamlit/pull/16910)) |
| **P1.3** | String / index modernization | < 200 | `prefer-string-replace-all`, `prefer-string-slice`, `prefer-at`, `prefer-includes`. Autofix + spot-check `NumberInput` is **not** in this PR (`prefer-number-properties` is P1.5). | Implemented ([#16923](https://github.com/streamlit/streamlit/pull/16923)) |
| **P1.4** | Promises (oxlint plugin) | < 80 | `promise/catch-or-return` (the `App.tsx` chain — decide the error path), `promise/always-return` (13), `no-promise-executor-return` (1 src / ~19 tests). | Implemented ([#16949](https://github.com/streamlit/streamlit/pull/16949)) |
| **P1.5** | Number coercions + set membership | < 150 | `prefer-number-properties` (review `NumberInput` / theme `isNaN`), `prefer-set-has`, `prefer-logical-operator-over-ternary` (do not turn `\|\|` into `??` blindly). | Implemented ([#16976](https://github.com/streamlit/streamlit/pull/16976)) |
| **P1.6** | iframe listeners + fragments + duplicates | < 80 | `prefer-add-event-listener` (6), `@eslint-react/jsx-no-useless-fragment` or oxlint twin, `no-duplicate-imports` if type-import PRs have not landed yet. | Implemented ([#17017](https://github.com/streamlit/streamlit/pull/17017)) |
| **P1.7** | Vitest correctness | < 80 | `no-focused-tests`, `no-duplicate-hooks` (`ColumnMenu.test.tsx`), `require-to-throw-message`. | Implemented ([#17061](https://github.com/streamlit/streamlit/pull/17061)) |

### Wave 2 — type-import hygiene (mechanical, oxlint autofix)

| ID | PR | Est. LOC | Slice | Status |
| --- | --- | ---: | --- | --- |
| **P2.1** | `no-import-type-side-effects` | < 80 | 37 findings. Do this **before** the big import rewrite. | Implemented ([#17158](https://github.com/streamlit/streamlit/pull/17158)) |
| **P2.2** | `consistent-type-imports` — `lib/src` widgets non-test | split if >800 | `fixStyle: "inline-type-imports"`. Oxlint autofix preferred. Widgets-only slice; full `lib/src` non-test exceeded the line cap. | Implemented ([#17179](https://github.com/streamlit/streamlit/pull/17179)) |
| **P2.2b** | `consistent-type-imports` — remaining `lib/src` non-test | split if >800 | Leftover from P2.2: elements, shared, core, render-tree, theme, util, and other non-widget production files. Same `fixStyle: "inline-type-imports"`. Keep (and broaden) the `*.test.*` last-match-wins `off` override; it is staging, not a permanent exemption. Drop it in P2.3 when tests are migrated. | Implemented ([#17192](https://github.com/streamlit/streamlit/pull/17192)) |
| **P2.3** | `consistent-type-imports` — `lib` tests | split if >800 | Migrate `lib` tests and remove the `lib/src/**/*.test.*` `off` override from `.oxlintrc.json` once those tests are covered. | Implemented ([#17206](https://github.com/streamlit/streamlit/pull/17206)) |
| **P2.4** | `consistent-type-imports` — `app` + `connection` + remaining packages | split if >800 | | Implemented ([#17214](https://github.com/streamlit/streamlit/pull/17214)) |

After P2: consider `verbatimModuleSyntax` in
`frontend/typescript-config/base.tsconfig.json` as its **own** PR (compiler
flag, not a lint rule). That is a types-behavior change; do not sneak it into
an autofix PR.

### Wave 3 — typed safety, production only

Keep test files on the current override (`no-unsafe-*` off, `unbound-method`
off) until a later test-typing wave.

| ID | PR | Est. LOC | Slice | Status |
| --- | --- | ---: | --- | --- |
| **P3.1** | `use-unknown-in-catch-callback-variable` | < 80 | 15 src catch callbacks. | Implemented ([#17219](https://github.com/streamlit/streamlit/pull/17219)) |
| **P3.2** | `no-unsafe-call` + `no-unsafe-return` src | < 250 | ~41 src. Prefer real types at the boundary over `as any`. | Implemented ([#17230](https://github.com/streamlit/streamlit/pull/17230)) |
| **P3.3** | `no-unsafe-argument` src | < 250 | ~38 src. | Implemented ([#17241](https://github.com/streamlit/streamlit/pull/17241)) |
| **P3.4** | `no-misused-spread` src | < 50 | 3 production sites. | Implemented ([#17244](https://github.com/streamlit/streamlit/pull/17244)) |
| **P3.5** | `unbound-method` src | < 200 | 49 src. `AudioInput*` first. | Implemented ([#17257](https://github.com/streamlit/streamlit/pull/17257)) |
| **P3.6** | Vega / Arrow `no-unsafe-assignment` + `member-access` | < 800 | `useVegaElementPreprocessor.ts`, `arrowFormatUtils.ts`, `Quiver.ts`, arrow parse utils. Write interfaces for the JSON/Arrow edge. | Implemented ([#17278](https://github.com/streamlit/streamlit/pull/17278)) |
| **P3.7** | Plotly / DeckGL / DataFrame editing same family | < 800 | `PlotlyChart.tsx`, `useDeckGl.tsx`, `EditingState.ts`. | Implemented ([#17302](https://github.com/streamlit/streamlit/pull/17302)) |
| **P3.8** | `ban-ts-comment` descriptions — src | < 80 | 12–19 production `@ts-expect-error` without descriptions. | Implemented ([#17321](https://github.com/streamlit/streamlit/pull/17321)) |
| **P3.9** | `ban-ts-comment` descriptions — tests | split | 180 total missing descriptions; do not dump 300 test lines in one PR if comments plus context exceed 1k. | Implemented ([#17330](https://github.com/streamlit/streamlit/pull/17330)) |

### Wave 4 — falsy / nullish correctness (highest product-bug potential)

Do **not** run `--fix` unattended. `0`, `""`, and `false` are valid widget
values.

| ID | PR | Est. LOC | Slice | Status |
| --- | --- | ---: | --- | --- |
| **P4.1** | `prefer-nullish-coalescing` — widgets | split | `components/widgets/**` | Implemented ([#17344](https://github.com/streamlit/streamlit/pull/17344)) |
| **P4.2** | `prefer-nullish-coalescing` — markdown + theme + icons | split | `StreamlitMarkdown` (19), `theme/utils`, DeckGL colors, `Icon` | Implemented ([#17395](https://github.com/streamlit/streamlit/pull/17395)) |
| **P4.3** | `prefer-nullish-coalescing` — remainder | split | | Implemented ([#17408](https://github.com/streamlit/streamlit/pull/17408)) |
| **P4.4** | `no-unnecessary-condition` — dead code only | < 400 | The ~52 "no overlap" / "always falsy" findings. This is a bug-fix PR. | Implemented ([#17443](https://github.com/streamlit/streamlit/pull/17443)) |
| **P4.5** | `no-unnecessary-condition` — widgets except DataFrame | < 400 | Live count 44 src. `lib/src/components/widgets/**` except `DataFrame/**` and tests. Keep checks the types hide: index access, `AbortSignal.aborted` across `await`, native `clipboardData`. | Implemented ([#17465](https://github.com/streamlit/streamlit/pull/17465)) |
| **P4.5b** | `no-unnecessary-condition` — DataFrame | < 800 | Live count 81 src under `lib/src/components/widgets/DataFrame/**`. Casts and index access hide missing cells; do not delete those guards. | Implemented ([#17474](https://github.com/streamlit/streamlit/pull/17474)) |
| **P4.5c** | `no-unnecessary-condition` — elements | < 800 | Live count 96 src under `lib/src/components/elements/**`. | Implemented ([#17607](https://github.com/streamlit/streamlit/pull/17607)) |
| **P4.5d** | `no-unnecessary-condition` — remaining `lib` src | split | Live count 76 src: theme, shared, dataframes, audio, hooks, core, util, render-tree, and `lib` root. Protobuf optionals produce FPs — document, do not delete defensive checks that the types lie about. | Implemented ([#17614](https://github.com/streamlit/streamlit/pull/17614)) |
| **P4.5e** | `no-unnecessary-condition` — app, connection, utils, eslint-plugin | < 400 | Live count 57 src (app 22, eslint-plugin 31, connection 3, utils 1). `component-lib` and `component-v2-lib` were already clean; turn the rule on there in this PR. Tests stay off. | Implemented ([#17624](https://github.com/streamlit/streamlit/pull/17624)) |
| **P4.n** | `strict-boolean-expressions` nullable booleans — `lib` widgets + elements | < 400 | **Last.** Stage 1 of the rule: `allowNullableBoolean: false`, every other `allow*` option `true`. Scoped `files` block for `lib/src/components/{widgets,elements}/**` (202 findings). Destructure/param `= false` defaults, `=== true` on member access; mixed-union reports (`conditionErrorOther`) get reasoned disables. | Implemented ([#17647](https://github.com/streamlit/streamlit/pull/17647)) |
| **P4.n2** | `strict-boolean-expressions` nullable booleans — remaining `lib` | < 800 | Live count ~145 (incl. 2 tests): `shared` (StreamlitMarkdown 21 + styled 18, Dropdown, Tooltip, Toolbar), `core` (Block, ElementNodeRenderer, Layout), hooks, theme, render-tree, hostComm. Same options as P4.n; widen the `files` list to `lib/src/**`. ~16 mixed-union / object reports (StreamlitMarkdown colors, `useLayoutStyles`, `SetNodeByDeltaPathVisitor` index access). | Implemented ([#17664](https://github.com/streamlit/streamlit/pull/17664)) |
| **P4.n3** | `strict-boolean-expressions` nullable booleans — `app` + `connection` | < 400 | Live count 63 (app 56 src + 3 tests, connection 4). Then switch the `files` block to `**/*.{ts,tsx}` (`app/eslint.config.mjs` re-exports the base config, so per-package globs do not match there). | Implemented ([#17716](https://github.com/streamlit/streamlit/pull/17716)) |
| **P4.n4** | `strict-boolean-expressions` — nullable strings, `lib` widgets | < 800 | Stage 2: `allowNullableString: false`, scoped `files` block for `lib/src/components/widgets/**` (177 findings; 461 frontend-wide). Adds `isNullOrEmptyString` to `@streamlit/utils` (guard on `null \| undefined \| ""`, so the negated form narrows to `string`). Use it where `""` means unset (protobuf, JSON, user data); compare with `null`/`undefined` where the value is never empty. `""` is a valid widget value, so do not rewrite `if (s)` to `s !== undefined` without checking empty-string intent. | Implemented ([#17787](https://github.com/streamlit/streamlit/pull/17787)) |
| **P4.n4b** | `strict-boolean-expressions` nullable strings — `lib` elements + shared | < 800 | Live count 127 (elements 68 incl. 5 tests, shared 59). Widen the P4.n4 `files` block. Same rewrite policy; `ExceptionElement` has a local `isNonEmptyString` to replace with the shared helper. Also cherry-pick `7754583045` from branch `chore/frontend-lint-p4-n4-nullable-strings` (review nits that missed the #17787 merge: Bidi `widgetBorderColor ?? "transparent"`, comment rewording in `statisticsUtils`, `LinkColumn`, `ButtonActionMenu`, `NumberInput`, and the config/helper JSDoc), then delete that branch. | In progress ([#17794](https://github.com/streamlit/streamlit/pull/17794)) |
| **P4.n4c** | `strict-boolean-expressions` nullable strings — remaining `lib` + `app` + `connection` + rest | < 800 | Live count ~143: rest of `lib/src` ~74 (theme/utils 24, core 14 incl. 2 tests, render-tree 8, hooks 9, util, …), `app` 53 (2 tests), `connection` 12, `utils` 3, `eslint-plugin` 1. Then fold `allowNullableString: false` into the base options and keep `lib/src/vendor/**` (14 in `sprintfjs.ts`) off. | Not started |
| **P4.n5** | `strict-boolean-expressions` — numbers | split | Stage 3: `allowNullableNumber: false`, then `allowNumber: false`. `0` is a valid widget value. | Not started |

Same wave, small companions: `no-unnecessary-type-conversion` (P can merge with
P4.4), `no-unnecessary-boolean-literal-compare`.

### Wave 5 — React compiler / effects (refactor, not lint-drive-by)

Enable the rules only at the **end** of each family PR, or enable as `warn` in
a first PR and promote to `error` when a directory is clean. Turning them on
globally first will paint the tree with disables.

| ID | PR | Est. LOC | Slice | Status |
| --- | --- | ---: | --- | --- |
| **P5.1** | `useBasicWidgetState` | < 800 | Shared widget state machine. Highest leverage. Tests for form-clear + rerun. | Not started |
| **P5.2** | Date / Time / DateTime inputs | split | Ref-during-render for `onFormClearedRef`. `SingleDateTimeInput` 12, `RangeDateInput` large. | Not started |
| **P5.3** | `ComponentInstance` | < 800 | 22 `refs` findings. | Not started |
| **P5.4** | Multiselect / text / number / slider | split | | Not started |
| **P5.5** | DataFrame hooks (`useColumnLoader`, `useWidgetState`, `useTableSizer`) | split | | Not started |
| **P5.6** | Vega / Plotly / DeckGL / Camera / Tabs | split | `PlotlyChart.tsx` has 7–8 `exhaustive-deps` disables marked TODO. | Not started |
| **P5.7** | App chrome (`AppView`, `Dialog`, `SidebarNav`, `StatusWidget`, `GlobalHotkeys`) | split | | Not started |
| **P5.8** | Enable `react-hooks/refs` + `set-state-in-effect` + oxlint twins as errors | config | Only when remaining findings have reasoned disables. Enable `@eslint-react/exhaustive-deps` here or never (compare with existing `react-hooks/exhaustive-deps` first). | Not started |

### Wave 6 — tests matching `frontend/AGENTS.md`

| ID | PR | Est. LOC | Slice | Status |
| --- | --- | ---: | --- | --- |
| **P6.1** | `prefer-presence-queries` + leftover TL lifecycle | < 200 | 13 + `no-unnecessary-act` (7) + `no-manual-cleanup` (6). | Not started |
| **P6.2** | `prefer-implicit-assert` — `lib` widgets tests | split | Prefer `toBeVisible`. | Not started |
| **P6.3** | `prefer-implicit-assert` — `lib` elements + rest | split | | Not started |
| **P6.4** | `no-node-access` — non-grid tests | split | Leave dataframe/canvas exceptions documented. | Not started |
| **P6.5** | `no-container` | < 200 | 25. | Not started |
| **P6.6** | `render-result-naming-convention` | < 150 | 38 Enzyme-era `wrapper = render(...)`. | Not started |

### Wave 7 — architecture / perf / tsconfig (not "turn the rule on globally")

| ID | PR | Notes | Status |
| --- | --- | --- | --- |
| **P7.1** | `import type` leftovers in `render-tree` + enable `import/no-cycle` as warn | Type-only visitor imports should drop many of the 75 edges. Then ratcheting to error. | Not started |
| **P7.2** | Break remaining `theme/*` cycles | | Not started |
| **P7.3** | `react-perf/jsx-no-new-function-as-prop` scoped to elements/widgets | Start as warn. Do **not** enable `jsx-no-new-object-as-prop` (emotion `css={{}}`). | Not started |
| **P7.4** | `method-signature-style` | 60 findings, 12 files, autofix. | Not started |
| **P7.5** | `jsdoc/check-tag-names` | 23 src. | Not started |
| **P7.6** | `require-atomic-updates` | 4 findings; behavior tests for double-init. | Not started |
| **P7.7** | Spike `oxlint-tsgolint` | No production rule changes. Document parity vs ESLint. | Not started |
| **P7.8** | `eslint-plugin-oxlint` | Turn off ESLint duplicates after oxlint owns them. | Not started |

---

## Playbook

Copied from the spirit of PR #16749:

1. **One rule family per PR** (or a tight oxlint modernization set in Wave 1).
2. **Enable in config in the same PR** as the cleanup.
3. **Autofix when the transformation is semantics-preserving.** Nullish,
   equality, sort/reverse, and effect/ref rules are not.
4. **Documented disable** when the replacement is not equivalent (see leftover
   `#16749` `no-deprecated` disables: iframe `scrolling`, RAC Radio/Checkbox/
   Switch internals, Windows IME `keyCode` in `inputUtils.ts`).
5. **Src before tests** for typed-safety and `unbound-method`.
6. **Oxlint owns non-type-aware rules.** If ESLint already has the same check,
   set the ESLint copy to `"off"` in that PR.
7. **No category-wide oxlint `pedantic` / `style`.**
8. **Hard cap 1,000 changed lines.** Split rather than stacking families.

### Suggested commit / PR title pattern

```text
Enable <rule> in frontend oxlint|eslint
```

Body: why the rule matters here, count before/after, list of intentional
disables with reasons, test plan (affected vitest files + `yarn oxlint` /
`yarn lint`).

---

## Other frontend tech debt this audit surfaced

Not all of this is a lint rule. Several items already have a tech-debt ID in
[2026-08-03-tech-debt-tasks](https://github.com/streamlit/streamlit/wiki/2026-08-03-tech-debt-tasks).

### App.tsx is still a ~3,000-line class component

`app/src/App.tsx` (2997 lines), `export class App extends PureComponent`.
Tracked as **TD-005**. Compiler rules largely do not apply inside class
components. Other remaining classes: `ErrorBoundary` (justified),
`component-lib` `StreamlitReact` (public API).

Lint keeps bumping into `flushSync` disables, `JSON.parse(JSON.stringify(themeInput))`
for theme hashing, `no-param-reassign` / `eqeqeq` leftovers, and
`promise/catch-or-return`.

Largest src files (excluding tests):

| Lines | File |
| ---: | --- |
| 2997 | `app/src/App.tsx` |
| 1684 | `lib/src/theme/utils.ts` |
| 1638 | `lib/src/WidgetStateManager.ts` |
| 1495 | `StreamlitMarkdown.tsx` |
| 1492 | `DataFrame.tsx` |
| 1317 | `ChatInput.tsx` |
| 1302 | `ElementNodeRenderer.tsx` |
| 1059 | `MainMenu.tsx` |

Oxlint default `max-lines` (300) would flag ~100–243 files. **Do not enable it
as a CI error.** Optional later: a ratchet just above the current worst case so
`App.tsx` cannot grow.

`ElementNodeRenderer` (~1,039-line function, complexity ~115) and `DataFrame`
(~1,348-line function) are the worst functions, not just the worst files.

### `render-tree/` circular module graph

75 `import/no-cycle` diagnostics (oxlint import plugin); 44 edges in
`lib/src/render-tree/`. Shape: visitor interfaces import node classes as
types; nodes import visitors. `frontend/AGENTS.md` names this directory a
performance hot path. Knip does **not** report these (different analysis) —
use oxlint.

First step is Wave 2 type-only imports; then P7.1.

`DataFrame/columns/index.ts` is a documented logic index (not a forbidden
barrel) but oxlint `no-barrel-file` sees **918** transitive modules.
`component-v2-lib/src/index.ts` is a published entry point (expected). Do not
enable `no-barrel-file` globally; do not add new re-export-only barrels
(`frontend/AGENTS.md`).

### Untyped data edges

Production `: any` is rare (rule already on). The remaining hole is escape
hatches:

- **294** `as unknown as` (11 src / 283 tests). Tests: DataFrame widget-state
  30, WaveSurfer backend 24, Vega preprocessor 16, Plotly utils 13.
- **`no-unsafe-*`** production cluster listed above.
- **315–316** `@ts-expect-error` (19 src / 297 tests).

This is the type-safety equivalent of the deprecated-API drift #16749 fixed.

### Effects, refs, compiler opt-outs

~173 `useEffect` in `lib` + `app` src (plus ~25 `useLayoutEffect`). The
high-value subset is set-state-in-effect + 33 `exhaustive-deps` disables.

`preserve-manual-memoization`: 7 ESLint disables, 6 of them in `ChatInput.tsx`
(1317 lines). Oxlint reports ~12 `preserve-manual-memoization` issues, 11 in
`ChatInput`. The compiler will skip that component until deps/memo match.

Oxlint also reports React rule-suppression / `todo` findings (try/finally
without catch, dynamic `import()`) that silently opt files out of compilation.

**250 `useRef` vs 183 `useState`** in non-test source is unusual and matches
the 103 `react-hooks/refs` findings — refs used to dodge the render cycle.

Side effects inside `setState` updaters (not covered well by stock rules):
`useThemeManager.ts` writes cache inside `setTheme(prev => ...)`;
`ChatInput.tsx` deletes an upload and calls another setter inside
`setFiles(prev => ...)`. React may invoke updaters twice. Candidate custom
rule: `streamlit-custom/no-side-effects-in-state-updater`.

`WebcamComponent.tsx` creates a debounced setter without unmount cleanup.
Candidate: ban bare `debounce` inside components in favor of
`useDebouncedCallback`.

### Forced layout / reflow

`streamlit-custom/no-force-reflow-access` is already an error, with **46
disables in 21 files**. Known paid-for debt. Concentrated in Slider,
Multiselect, DataFrame, scroll/overflow hooks, Expander animation, ChatInput.
Track the disable count down; do not turn the rule off. A sanctioned
`readLayoutMetrics()` helper would be better than 46 one-off disables.

### Mutation (`no-param-reassign`)

Currently off. Oxlint reports **104** in **16 files**, almost all src:
DataFrame column parsers, `formatNumber.ts`, `useDeckGl.tsx`, Plotly theme,
`App.tsx`, `component-lib/src/streamlit.ts`. Enabling globally fights immer
and loop accumulators. A sharp overlay on `DataFrame/columns/**` is more
useful than a repo-wide error.

### Leftovers from #16749 (`no-deprecated`)

Eight documented disables remain:

- iframe `scrolling` (`IFrame.tsx`) — CSS overflow does not reliably disable
  inner-document scrolling cross-origin
- React Aria Radio / Checkbox / Switch (Field+Button DOM/a11y migration)
- widget-label styled internals
- Windows IME `keyCode` Enter handling (`inputUtils.ts`)
- `ComponentInstance` iframe attributes

The RAC Radio/Checkbox/Switch migration is its own a11y PR, not a lint
drive-by.

### Clone / `structuredClone`

`unicorn/prefer-structured-clone` is ~5 hits. Two matter:

- `App.tsx` theme hash: `JSON.parse(JSON.stringify(themeInput))` to strip
  protobuf methods. A typed pick + `structuredClone` (or proto `.toJSON()`)
  would be clearer.
- `utils/src/config/index.ts` falls back to JSON for "older environments".
  Browserslist already includes `structuredClone`. The fallback is likely dead.

### Floating promises already suppressed

15 `no-floating-promises` disables, several marked `TODO: Fix this`:

- Connection: `StaticConnection.tsx`, `ConnectionManager.ts`,
  `WebsocketConnection.tsx` (`connectToWebSocket`)
- Media: `Video.tsx` (3), `Audio.tsx` (2)
- `DataFrame.tsx`, `DownloadButton.tsx`, `ComponentInstance.tsx`,
  `ArrowVegaLiteChart.tsx`, `MetricsManager.ts`, `App.tsx` (2)

Audit these individually. Do not blanket `void` them. Pair with P1.4
(`promise/catch-or-return` is one of these).

### tsconfig gaps

`frontend/typescript-config/base.tsconfig.json` has `strict` and
`isolatedModules`, but not:

| Flag | Why it matters |
| --- | --- |
| `noUncheckedIndexedAccess` | Would turn many of the 42 `no-non-null-assertion` disables into real missing checks |
| `verbatimModuleSyntax` | Unlocked by Wave 2 |
| `exactOptionalPropertyTypes` | Protobuf-derived optionality |
| `target` is still `es6` | Browserslist excludes IE11; we downlevel for no one |

Each flag is its own PR with a types-only diff. Do not combine with lint-rule
enablement.

### Test-quality gap vs AGENTS.md

Already enforced: `prefer-user-event`, `prefer-find-by`, `vitest/consistent-test-it`
(`it` not `test`). After P0.1, also the 0-hit recommended Testing Library rules
and `no-wait-for-multiple-assertions`.

Written in AGENTS.md but **not** enforced: `toBeVisible` over redundant
`getBy*` + `toBeInTheDocument` (`prefer-implicit-assert`, P6.2/P6.3); RTL query
priority (role/label before testid — `no-node-access` / `no-container`,
P6.4/P6.5).

Deferred recommended-preset debt (keep `"off"` until Wave 6):
`prefer-presence-queries`, `no-unnecessary-act`, `no-manual-cleanup`,
`render-result-naming-convention`.

Skip: `vitest/require-mock-type-parameters` (1650), `prefer-strict-equal`
(1633), `prefer-expect-assertions` / `require-test-timeout` (~6.5k each).

### Accessibility

With every `jsx-a11y` rule forced on at defaults, leftover signal is tiny
(`no-autofocus` is already configured with `ignoreNonDOM: true`;
`prefer-tag-over-role` is explicitly off). Do not expand a11y via oxlint
category dumps. One `anchor-ambiguous-text` finding is a cheap fix if still
present.

### Custom rules worth considering (new plugin work, not stock)

| Idea | Why |
| --- | --- |
| `no-side-effects-in-state-updater` | `setState(prev => { sideEffect(); ... })` purity |
| Ban bare `debounce` in React components | `WebcamComponent` leak vs `useDebouncedCallback` |
| `no-hardcoded-theme-values` extension for raw `px` | AGENTS.md wants relative units; ~40 hardcoded `px` in src |
| Sanctioned reflow helper instead of 46 disables | Same rule, better API |

### Smaller inventory signals (not CI rules)

- ~56 `!important` and ~24 inline `style={{...}}` in non-test src (against
  AGENTS.md)
- ~83 `TODO`, 6 `HACK`, 2 `XXX` — `no-warning-comments` is an inventory tool,
  not a useful error unless TODOs must cite an issue
- `@eslint-react/no-unused-props` (12) has false positives (`Maybe.tsx`
  `enable` used in the memo comparator; dialog `type` consumed by parent
  switch) — do not enable globally
- Knip: no dead files/exports in the audits; dependency watching is a
  separate discussion
  ([frontend-dependency-removal](https://github.com/streamlit/streamlit/wiki/2026-08-20-frontend-dependency-removal-feasibility))

---

## Ignore types in the frontend

Use this as a map of where rules and reality diverge. Counts from this
workspace on 2026-09-03, excluding `node_modules` / `.yarn` / `dist` / `build`.
Generated protobuf is called out separately.

### 1. ESLint suppressions

| Form | Count | Notes |
| --- | ---: | --- |
| `// eslint-disable-next-line <rule>` | ~300 | Dominant form. Prefer this. Always include the rule name and `-- reason`. |
| `{/* eslint-disable-next-line */}` | few | JSX |
| `// eslint-disable-line` | 4 | Avoid adding more |
| `/* eslint-disable <rule> */` block | ~32 | Region or file. Pair with `eslint-enable` when it is a region. |
| `/* eslint-disable */` (no rule list) | **generated proto only** | `frontend/protobuf/proto.js`, `proto.d.ts`, and the generator template. Ban elsewhere (`unicorn/no-abusive-eslint-disable`). |

**Top disabled rules** (next-line + line + block, excluding proto dumps):

| Count | Rule | Read |
| ---: | --- | --- |
| 46 | `streamlit-custom/no-force-reflow-access` | Layout measurement is real; consider a helper |
| 42 | `@typescript-eslint/no-non-null-assertion` | Would shrink under `noUncheckedIndexedAccess` |
| 33 | `react-hooks/exhaustive-deps` | Overlaps Wave 5 |
| 25 | `@typescript-eslint/restrict-template-expressions` | Emotion; already off globally for `styled-components.ts` |
| 22 | `@typescript-eslint/no-explicit-any` | Already an error; these are the documented exceptions (many in `component-lib` public API) |
| 17 | `streamlit-custom/no-hardcoded-theme-values` | Audit missing tokens vs glide-data-grid CSS vars |
| 15 | `@typescript-eslint/no-floating-promises` | See floating-promise list above |
| 14 | `no-proto` | Protobuf / prototype access; concentrated |
| 13 | `@eslint-react/no-array-index-key` | |
| 11 | `no-restricted-globals` | `window` / timeout policy |
| 9 | `@typescript-eslint/require-await` | |
| 8 | `@typescript-eslint/no-deprecated` | #16749 leftovers |
| 8 | `vitest/expect-expect` | |
| 8 | `testing-library/prefer-user-event` | Sequential live-commit tests (TextInput/DateInput) |
| 7 | `react-hooks/preserve-manual-memoization` | Almost all `ChatInput.tsx` |
| 7 | `@typescript-eslint/no-unsafe-enum-comparison` | |
| 7 | `no-restricted-properties` | |
| 6 | `no-console` | Lighthouse scripts |

There is **no unused-disable debt** (`reportUnusedDisableDirectives: true`).

Oxlint understands `eslint-disable` comments. Still prefer
`oxlint-disable-next-line` only when the rule is oxlint-only, so ESLint does
not report an unused disable.

### 2. Oxlint suppressions

Only **4** `oxlint-disable-next-line` in src/tests:

| File | Rule |
| --- | --- |
| `DateInput/RangeDateInput.tsx` | `jsx-a11y/no-static-element-interactions` |
| `DateInput/CalendarPopoverHeader.tsx` | same |
| `Tooltip/Tooltip.test.tsx` | same |
| `Profiler/CircularBuffer.ts` | `unicorn/no-new-array` |

As more rules move to oxlint, this list will grow. Require a reason comment
the same way ESLint does.

### 3. TypeScript directives

| Directive | Count | Policy |
| --- | ---: | --- |
| `@ts-expect-error` | 316 | Allowed. 136 have a description; **180 do not**. 19 in src, 297 in tests. Wave 3 should require descriptions (`allow-with-description`). |
| `@ts-ignore` | **0** in TS/TSX | Already banned (`ban-ts-comment` `ts-ignore: true`). Keep it banned. |
| `@ts-nocheck` | 1 | `app/src/MetricsManager.test.ts` — file-wide, "mm.track has private scope". Replace with a narrow expect-error or a test harness; do not add more file-wide nocheck. |
| `@ts-check` | n/a | JSDoc checking; not used as an escape hatch |

Production `@ts-expect-error` files: `App.tsx` (4), `theme/utils.ts` (3),
`Block/utils.ts` (2), `test_util.tsx` (2), plus one each in
`useCustomRenderer.ts`, `MultiselectColumn.ts`, `ListColumn.ts`,
`DeckGlJsonChart.tsx`, `WebsocketConnection.tsx`, `MetricsManager.ts`,
`Sidebar.tsx`.

Hottest test files: `App.test.tsx` (94), `WebsocketConnection.test.tsx` (57),
`HostCommunicationManager.test.tsx` (38), `ComponentInstance.test.tsx` (21),
`WidgetStateManager.test.ts` (14).

### 4. Type-assertion escape hatches (not directives, same role)

| Form | Count | Policy |
| --- | ---: | --- |
| `as unknown as` | 294 (11 src / 283 tests) | Prefer narrowing or a typed test helper. Production uses should be justified. |
| `as any` | 9 | Already covered by `no-explicit-any` + disables |
| Concrete `: any` / `<any>` | rare, disabled locally | `component-lib` public API keeps `any` for published semantics |

### 5. Formatter ignores

| Form | Count | Where |
| --- | ---: | --- |
| `// oxfmt-ignore` | 2 | `render-tree/BlockNode.test.ts`, `AppRoot.test.ts` |
| `prettier-ignore` | 0 | Formatter is oxfmt |
| `biome-ignore` | 0 | |

### 6. Config-level ignores (not in-file)

**ESLint `globalIgnores`:** `eslint.config.mjs` files, vite/vitest configs,
`lib/src/proto.js`, `lib/src/proto.d.ts`, `node_modules`, `dist`, `build`.

**Oxlint `ignorePatterns`:** `lib/src/vendor/**`.

**Per-path ESLint overrides (rules off, not files ignored):**

- Tests: hardcoded theme values and force-reflow allowed
- `lib/src/theme/**`: hardcoded theme values allowed
- `styled-components.ts(x)`: `restrict-template-expressions` off
- `utils/src/config/index.ts` and two tests: `window.__streamlit` allowed
- Elements/widgets: `enforce-memo` on (off elsewhere)

**Pre-commit:** oxlint + oxfmt on
`frontend/(app|component-lib|component-v2-lib|connection|eslint-plugin-streamlit-custom|lib|utils)/` with `vendor` excluded. ESLint is
`yarn lint` per workspace (`--max-warnings 0`), not a pre-commit hook.

### 7. Test-only skip/focus

No `it.skip` / `it.only` / `describe.only` / `test.todo` matches in the
current tree. Enabling `vitest/no-focused-tests` is free regression insurance.

### 8. Python / other (out of scope for this frontend plan)

Backend `type: ignore`, `ty: ignore`, `ruff` / `mypy` suppressions live under
`lib/streamlit` and `e2e_playwright`. Do not mix them into frontend PRs.

---

## Do not enable

Documented so the next audit does not re-litigate them.

| Rule | Count | Why not |
| --- | ---: | --- |
| `eslint/no-magic-numbers` | ~58k | Theme tokens, proto enums, tests |
| `eslint/one-var`, `sort-keys`, `capitalized-comments`, `id-length`, `no-ternary` | 1k–12k | Style churn, no defect correlation |
| `react/react-in-jsx-scope` | ~4.8k | Wrong for the React 17+ JSX transform; we ban default `react` imports |
| `unicorn/no-null` / `eslint/no-undefined` | 1.3k / 0.8k+ | Protobuf + React state use both |
| `unicorn/filename-case` | hundreds of files | Defaults to kebab-case; components are PascalCase |
| `oxc/no-async-await`, `no-optional-chaining`, `no-rest-spread-properties` | thousands | Downlevel rules; irrelevant to our browserslist |
| `import/no-default-export` / `no-named-export` | 221+ | Component default-export convention |
| `typescript/consistent-type-definitions` | ~550 | `interface` vs `type` mix is fine |
| `eslint/curly` | ~339–350 | oxfmt does not add braces; style-only. Skip despite one audit ranking it. |
| `unicorn/no-array-for-each` | ~218 | Religious; case-by-case in hot paths |
| `unicorn/no-array-reduce` | small | Same |
| `vitest/require-mock-type-parameters` | 1650 | Noisy vs value |
| `vitest/prefer-expect-assertions`, `require-test-timeout`, `prefer-strict-equal`, `prefer-to-be*`, `max-expects` | hundreds–thousands | Touch every test for no defect reduction |
| `@typescript-eslint/no-unsafe-type-assertion` | 376+ src / 1419 with tests | Flags legitimate protobuf narrowing; fix real types instead (Wave 3) |
| `@typescript-eslint/explicit-member-accessibility` | 218 | Adds `public` everywhere |
| `@eslint-react/no-unused-props` | 12 | False positives on memo comparators and parent-switch props |
| `unicorn/consistent-function-scoping` | 14 src | Flags HOC-returned components (`withFullScreenWrapper`) |
| `jsdoc/require-param`, `require-returns`, `require-param-type` | 454–616 | Duplicates TypeScript types |
| `no-nested-ternary` | 45 | Legitimate in JSX and theme resolution |
| `react-perf/jsx-no-new-object-as-prop` / `jsx-no-new-array-as-prop` | 54+9 src | Emotion `css={{}}` / inline styles; too noisy |
| `oxc/no-barrel-file` | 2 | Both are documented exceptions |
| `complexity` / `max-lines` / `max-lines-per-function` at defaults | hundreds | Use as a ratchet later, not a current error |
| `eslint/no-await-in-loop` globally | 1 src intentional | CSV export streams rows in order |

---

## Verification

From `frontend/`:

```bash
# Fast gate (must stay green in every PR)
yarn oxlint

# Full lint (oxlint + per-workspace eslint --max-warnings 0)
yarn lint

# Targeted tests for files you touched
yarn test lib/src/components/path/Component.test.tsx

# Optional: print which testing-library rules are actually active
yarn exec eslint --print-config lib/src/components/widgets/Button/Button.test.tsx | less
```

Re-probe a candidate rule (do not leave this config in the tree):

```bash
# oxlint, one rule
yarn exec oxlint --config ./.oxlintrc.json --react-plugin -A correctness -D react/refs \
  app/src lib/src connection/src utils/src component-lib/src component-v2-lib/src \
  eslint-plugin-streamlit-custom/src

# After adding oxlint-tsgolint (spike only)
yarn exec oxlint --type-aware --config ./.oxlintrc.json app/src lib/src
```

For type-aware ESLint extras, extend `eslint.config.mjs` on a throwaway
branch; a cold extra-rule pass is minutes, not seconds.

---

## Disagreements between the three audits

| Topic | Resolution used here |
| --- | --- |
| Rank compiler rules #1 vs "refactor program" | High **value**, late **wave**. Queue puts them in Wave 5. |
| Enable both `set-state-in-effect` plugins | Enable **one** ESLint implementation (`react-hooks`) plus oxlint twin. |
| `strict-boolean-expressions` in the top 3 | Real bug class, too large. Top-40 #40, staged after `??`. |
| `curly` as a top rule | Skip (style / oxfmt). |
| Knip "no cycles" vs oxlint 75 cycles | Knip is not cycle detection. Trust oxlint `import/no-cycle`. |
| Restore full Testing Library preset vs selected rules | Restore the spread, keep noisy rules off until their PRs. |
| `no-explicit-any` as a new enable | Already on. 22 documented disables. |
| `iframe-missing-sandbox` 0 vs 1 | Treat as a zero-cost guard; confirm against `IFrame.tsx` (`sandbox` is already set). |
| Grok "enable both set-state plugins so they do not drift" | Drift is worse as duplicate noise. Compare findings once, then pick one. |

---

## Source audits

Independent probes of the same tree (workspace / `0708342967` / this checkout),
2026-09-03:

- Grok 4.6 — oxlint extra categories + ESLint overlay; strong on compiler
  clustering and oxlint lock-ins
- Opus 5 — found the Testing Library spread bug and the oxlint under-use;
  strongest on `strict-boolean-expressions` / cycle analysis
- GPT 5.6 — strongest on src-vs-test split for `no-unsafe-*`,
  `no-misused-spread`, and "do not restore the full TL preset"

Live counts in [Ignore types](#ignore-types-in-the-frontend) were re-checked
against this workspace while writing this document.
