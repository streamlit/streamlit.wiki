# Streamlit frontend dependency cleanup feasibility

A ranked review of **frontend runtime and dev dependencies** across the Yarn
workspaces in `frontend/` (Streamlit `1.62.0`), assessing which packages are
unused, which are easily removable, and which are core. Based on:

1. Declared `dependencies` / `devDependencies` in all workspace `package.json`
   files.
2. A static import scan of `frontend/**/*.{ts,tsx,js,mjs}` (excluding
   `node_modules`, `dist`, `build`, generated `protobuf/proto.js`).
3. Knip with dependency checks **re-enabled** (CI currently turns them off —
   see [Knip is not watching dependencies](#knip-is-not-watching-dependencies)).
4. On-disk `node_modules` sizes (unminified package trees, not gzipped bundle
   sizes).

> This is an agent-generated analysis and has not been fully human-reviewed.
> Treat it as a planning aid, not an authoritative source.

## Inventory

| Workspace | Runtime deps | Dev deps | Role |
| --- | ---: | ---: | --- |
| `frontend/` (root) | 0 | 30 | Tooling: eslint, oxlint, oxfmt, knip, vitest, buf, typescript |
| `@streamlit/app` | 34 | 33 | App shell; Vite production bundle |
| `@streamlit/lib` | 88 | 36 | Elements, widgets, theming — bulk of the UI |
| `@streamlit/connection` | 5 | 8 | WebSocket + HTTP endpoints |
| `@streamlit/utils` | 0 | 4 | Tiny shared helpers (no third-party runtime deps) |
| `streamlit-component-lib` | 2 | 12 | Published Components v1 helper |
| `@streamlit/component-v2-lib` | 0 | 5 | Published Components v2 types |
| `@streamlit/protobuf` | 0 | 3 | Generated proto JS (build-time `protobufjs-cli`) |
| `@streamlit/typescript-config` | 0 | 2 | Shared tsconfig + `typescript-v7` typecheck |
| `eslint-plugin-streamlit-custom` | 0 | 9 | Custom ESLint rules |

Unique third-party **runtime** packages (excluding `@streamlit/*` workspace
packages): **~90**. Unique **dev** packages: **~85** — catalogued in
[Dev dependencies](#dev-dependencies) (unused leftovers, redundant `@types`,
and the toolchain to keep). Many names are duplicated across `app` and `lib`
because each workspace must declare what it imports.

Heavy chart/map libraries (`plotly.js` ~98 MB on disk, `mermaid` ~84 MB,
`mapbox-gl` ~31 MB, `deck.gl` + `@deck.gl/*`, Vega stack) dominate install
size. They are already behind `React.lazy()` in `ElementNodeRenderer` (and
mermaid behind a lazy import in markdown), so they do **not** sit in the
initial JS payload — they still dominate `yarn install`, CI caches, and
CVE-scan surface.

## Key insight: unused runtime deps do not shrink the shipped JS

Vite only bundles modules that are imported. A declared-but-never-imported
runtime package costs **install / lockfile / CVE noise**, not bytes in
`frontend/app/build`. Prioritize:

1. **Dead declarations** — drop immediately (lockfile + confusion).
2. **Small, widely used utilities with native replacements** — shrink the
   chunks that *do* import them (`lodash-es`, `moment`, `classnames`, `uuid`,
   `query-string`, `axios`).
3. **Do not** spend effort “removing” Plotly / Vega / Deck.gl / Glide / Arrow
   without dropping the corresponding `st.*` commands.

Scoring axes used below:

- **Feasibility** — how removable given technical constraints (higher = easier).
- **Effort** — engineering work required (lower = better).
- **Install benefit** — reduction of the Yarn tree / CVE surface.
- **Bundle benefit** — reduction of shipped JS (only if the package is actually
  imported today).

## Knip is not watching dependencies

`frontend/knip.json` currently has:

```json
"rules": {
  "devDependencies": "off",
  "dependencies": "off",
  "unlisted": "off"
}
```

`make frontend-knip` therefore never fails on unused or undeclared packages.
Re-enabling those rules (with a short ignore list for binaries Knip cannot
see — `buf`, `oxfmt`, `oxlint`, `typesync`, `typescript-v7`, `pbjs`) would
prevent this class of drift from coming back.

## Ranked overview (runtime)

DevDependencies are catalogued separately in [Dev dependencies](#dev-dependencies)
(lower priority: they never ship to users). Workspace packages (`@streamlit/*`)
and the React/Emotion core are listed under
[Keep — core infrastructure](#keep--core-infrastructure-or-feature-backends).

| # | Package | Where | Used for | Prod files | Feasibility | Effort | Install | Bundle | Tier |
| ---: | --- | --- | --- | ---: | --- | --- | --- | --- | --- |
| 1 | `react-responsive-carousel` | lib | nothing (dead) | 0 | High | Low | Low | None | Unused |
| 2 | `d3` | lib | nothing (dead; `d3-graphviz` does not peer `d3`) | 0 | High | Low | Low | None | Unused |
| 3 | `deck.gl` (umbrella) | lib | nothing (dead; `@deck.gl/*` are imported instead) | 0 | High | Low | Low | None | Unused |
| 4 | `lodash-es` | **connection only** | nothing in connection | 0 | High | Low | None | None | Unused pin |
| 5 | `moment` | **app only** | nothing in app | 0 | High | Low | None | None | Unused pin |
| 6 | `react-feather` | **app only** | nothing in app (lib still uses it) | 0 | High | Low | None | None | Unused pin |
| 7 | `@types/react-helmet-async` | app **dependencies** | types for a package that already ships types | 0 | High | Low | Low | None | Unused |
| 8 | `classnames` | app, lib | 5 `className={classNames(...)}` sites | 5 | High | Low | Low | Low | Quick win |
| 9 | `react-feather` (lib) | lib | 3 icons; duplicate of `@emotion-icons/*` | 3 | High | Low | Low | Low | Quick win |
| 10 | `uuid` | app, lib | `v4()` in 4 files | 4 | High | Low | Low | Low | Quick win |
| 11 | `urlpattern-polyfill` | lib | `UriUtil` side-effect import | 1 | High | Low | Low | Low | Quick win |
| 12 | `decamelize` | lib | one helper in `utils.ts` | 1 | High | Low | Low | Low | Quick win |
| 13 | `query-string` | lib | query parse/stringify in 2 files | 2 | High | Medium | Low | Low | Worth it |
| 14 | `react-hot-keys` + `@babel/runtime` | app | thin wrapper; lib already uses `hotkeys-js` | 2 | High | Medium | Low | Low | Worth it |
| 15 | `lodash-es` (app+lib) | app, lib | ~20 helpers across 24 files | 24 | Medium | Medium | Medium | Medium | Worth it |
| 16 | `moment` + `moment-timezone` + `moment-duration-format` | lib | dataframe / slider date formatting | 4+3+1 | Medium | High | Medium | Medium | Conditional |
| 17 | `axios` | connection, lib | HTTP + upload progress | 7 | Medium | High | Medium | Medium | Conditional |
| 18 | `ua-parser-js` | app, lib | `isMobile` + metrics browser info | 2 | Medium | Low | Low | Low | Conditional |
| 19 | `numbro` | lib | number formatting | 3 | Medium | Medium | Low | Low | Conditional |
| 20 | `xxhashjs` | lib | heading ids + element-id hash | 2 | Medium | Low | Low | Low | Conditional |
| 21 | `hoist-non-react-statics` | app, lib, component-lib | 3 HOCs | 4 | Medium | Medium | Low | Low | Conditional |
| 22 | `typed-signals` | app, lib | observer in 3 files | 3 | Medium | Medium | Low | Low | Conditional |
| 23 | `json5` | lib | permissive JSON parse | 3 | Medium | Low | Low | Low | Keep-or-tiny |
| 24 | `plotly.js` | lib | `st.plotly_chart` (lazy) | 3 | Low | High | High | High* | Keep |
| 25 | `mermaid` | lib | markdown mermaid (lazy) | 1 | Low | High | High | High* | Keep |
| 26 | `mapbox-gl` 1.13 | lib | Deck.gl basemap (lazy; v1 chosen for license) | 1 | Low | High | High | High* | Keep |

\*Bundle benefit is on the **lazy chunk**, not the initial payload.

## Details by tier

### Unused — delete the declaration

These have **zero** production or test imports in this repo. Safe to remove
from `package.json` (then `yarn install` to refresh the lockfile). Verify with
`make frontend-knip` / a one-off Knip run with dependency rules on, plus
`make frontend-types` and a smoke build.

#### `react-responsive-carousel` (lib runtime)

Former `st.image` / `ImageList` carousel. `ImageList.tsx` now renders a plain
flex list of `<img>` tags. No remaining import, CSS import, or test mock.
Dead code in the lockfile.

#### `d3` (lib runtime)

Nothing imports `d3` or `d3/*`. Graphviz uses `d3-graphviz`, whose peers are
only `d3-selection` (pulled transitively). The umbrella `d3` meta-package is
a leftover pin. `@types/d3` goes with it. Keep `d3-graphviz` and
`@types/d3-graphviz`.

#### `deck.gl` umbrella (lib runtime)

Deck.gl maps import scoped packages (`@deck.gl/core`, `react`, `json`,
`layers`, `geo-layers`, `mesh-layers`, `aggregation-layers`, `carto`) plus
`@loaders.gl/*`. The `deck.gl` meta-package is unused. Removing it does **not**
remove the scoped packages (those stay — they are the real implementation).

#### Unused workspace pins (package is used elsewhere)

Yarn workspaces require each package to declare what **it** imports. These
pins are unused *in that workspace* and can be dropped there:

| Pin | Unused in | Still required in |
| --- | --- | --- |
| `lodash-es` (+ `@types/lodash-es`) | `connection` | `app`, `lib` |
| `moment` | `app` | `lib` |
| `react-feather` | `app` | `lib` (until migrated to emotion-icons) |

#### `@types/react-helmet-async` in `app` **dependencies**

This is a types package sitting in `dependencies` (should never ship as
runtime). `react-helmet-async` already publishes its own types. Drop the
`@types` package entirely. Other redundant `@types/*` live in
[Dev dependencies](#dev-dependencies).

### Quick wins — tiny native replacements

#### `classnames` (5 production files)

Call sites are simple object/string concatenations:

- `app/src/App.tsx` (`stApp` + embed/wide flags)
- `lib/.../Block.tsx`, `ElementContainer.tsx`, `Tabs.tsx`, `Spinner.tsx`

Replace with template strings / array `.filter(Boolean).join(" ")`. No API
behavior to preserve. Drops the package from both `app` and `lib`.

#### `react-feather` in lib (3 icons)

Only `Copy`, `Check`, and `HelpCircle` / `Link2`. The rest of the UI already
uses `@emotion-icons/material-outlined`, `material-rounded`, and `open-iconic`.
Swap those three imports and delete `react-feather` from lib (and the unused
app pin).

#### `uuid` (4 production files)

`v4 as uuidv4` in `MetricsManager`, `FileUploadClient`,
`BackendOperationClient`, `useHandleJsContent`. `crypto.randomUUID()` is
available in every browser Streamlit’s `browserslist` targets (secure contexts:
localhost + https). Fallback: `crypto.getRandomValues` if a non-secure HTTP
embed must be supported.

#### `urlpattern-polyfill` (1 file)

`UriUtil.ts` has an explicit “remove once URLPattern is in all major browsers”
comment. As of 2026, URLPattern is in Chromium, Safari, and Firefox. Confirm
against `browserslist` (`>0.2%, not dead, not ie <= 11`), then drop the
side-effect import.

#### `decamelize` (1 helper)

`utils.ts` uses it when converting camelCase keys. A ~5-line regex is enough
(`replace(/[A-Z]/g, ...)`), matching the backend `packaging.canonicalize_name`
story. Tests already cover the helper.

### Worth it — small reimplementation, real chunk impact

#### `query-string` (2 files)

`WidgetStateManager` parse/stringify (including empty-array quirks) and
`ComponentInstance` for custom-component query args. `URLSearchParams` already
used in `utils.ts` for embed params. The only subtlety is array format /
empty-array encoding (the code comments this). Medium test effort, small
package.

#### `react-hot-keys` + `@babel/runtime` (app)

`react-hot-keys` is a React wrapper around `hotkeys-js`. `@babel/runtime` is
only present because it is a **peer** of `react-hot-keys`. Meanwhile
`lib/src/hooks/useRegisterShortcut.ts` already imports `hotkeys-js` **without
declaring it** (undeclared dep — see below).

Consolidate app shortcuts (`App.tsx`, `StatusWidget.tsx`) on `hotkeys-js`
(declare it on `lib` and/or `app`), then drop `react-hot-keys` and
`@babel/runtime`.

#### `lodash-es` (24 production files, ~20 unique helpers)

Already imported as named ESM (`import { isEqual, merge } from "lodash-es"`),
so tree-shaking is decent — this is not a “we accidentally bundled all of
lodash” problem. Vite also aliases `lodash` → `lodash-es` so Mermaid’s CJS
lodash does not duplicate.

Helpers in use, with native replacements:

| Helper | Files | Native stand-in |
| --- | --- | --- |
| `isEqual` | 6 | Keep longest; deep equality is the hard one (or a 30-line helper) |
| `merge` / `mergeWith` | 8 | Theme/Vega/Plotly/column-config deep merge — customizer in `theme/utils.ts` skips protobuf defaults. Highest-risk replacement |
| `once` | 3 | trivial closure |
| `range` | 3 | `Array.from({length}, (_, i) => i)` |
| `zip` / `unzip` | 4 | small helpers |
| `cloneDeep` | 2 | `structuredClone` (test + theme) |
| `get` | 1 | optional chaining |
| `groupBy` | 1 | `Map` / `Object.groupBy` |
| `isArray` / `isEmpty` / `isObject` | 3 | `Array.isArray`, etc. |
| `kebabCase` | 1 | one regex |
| `omit` / `pick` | 2 | object rest / explicit copy |
| `sortBy` | 1 | `[...].sort` |
| `toString` / `trimEnd` | 2 | `String()`, `String.prototype.trimEnd` |
| `shuffle` | tests only | Fisher–Yates |

`eslint-plugin-lodash` is already mostly disabled (`prefer-lodash-method`,
`prefer-get`, … are `"off"`). Once lodash is gone, drop that plugin too.

**Do not** drop `lodash-es` in one PR with `moment` and `axios`. The
`mergeWith` protobuf-default customizer is the part that will bite.

### Conditional — higher effort or blocked on product

#### `moment` + `moment-timezone` + `moment-duration-format`

Lib uses Moment for dataframe datetime columns, Arrow format utils, and
`st.slider` datetime values. Date widgets themselves already use
`@internationalized/date` (React Aria). Replacing Moment is the largest
“utility” cleanup: timezone + duration formatting + Arrow timestamp
conversion. High payoff (Moment is unmaintained and ~7 MB on disk with
timezone data) but a wide e2e/snapshot blast radius.

`moment` in **app** is unused and can be dropped independently.

#### `axios`

Real HTTP client in `connection/src/DefaultStreamlitEndpoints.ts`
(`axios.request` for media, upload, component, host-config). Lib mostly
imports `AxiosProgressEvent` types for upload progress. `fetch` can replace
GETs; **upload progress** is the reason axios stays (XHR `progress` events).
A custom XHR/`ReadableStream` wrapper is feasible but touches file uploader,
camera input, chat file upload, and all axios mocks (`axios-mock-adapter`).

#### `ua-parser-js`

Two call sites: `isMobile()` (device.type === `"mobile"`) and metrics
`getBrowserInfo()`. Could use `navigator.userAgentData` + a coarse regex.
Small package; low ROI unless already touching metrics.

#### `numbro`

Number / percent / currency formatting in dataframe columns and
`formatNumber.ts`. Intl.NumberFormat covers a lot, but numbro’s format
strings are a mini-language that column config may expose. Audit column-config
docs before replacing.

#### `xxhashjs`

Non-crypto 32-bit hash for markdown heading anchors and generated element
ids (`0xdeadbeef` / `0xabcd` seeds). Could switch to a 20-line
implementation or `hash-wasm`, but the values are part of stable DOM ids /
URLs — changing the algorithm is a behavior change (heading links). Prefer
vendoring the two `h32` calls over swapping the algorithm.

#### `hoist-non-react-statics`

Three HOCs: `withScreencast`, `withFullScreenWrapper`,
`withCalculatedWidth` (plus Components v1 `StreamlitReact.tsx`). Replacing
HOCs with wrapper components / hooks would drop this. Medium refactor, not a
package-first cleanup.

#### `typed-signals`

In-process `Signal` used like backend `blinker` (`WidgetStateManager`,
`FormClearHelper`, `SessionEventDispatcher`). A small EventTarget / listener
set would replace it (no weakref complexity like Python blinker). Low
install benefit (3 kB).

#### `json5`

Permissive parse for `st.json` / Deck.gl / dataframe JSON cells (user content
may be JSON5). Replacing with `JSON.parse` would be a user-visible
restriction. Keep unless product agrees to strict JSON only.

### Keep — core infrastructure or feature backends

Not realistically removable without dropping a public `st.*` command or
rewriting the app shell. Chart/map packages are lazy-loaded; they still
belong in `dependencies`.

| Cluster | Packages | Why keep |
| --- | --- | --- |
| UI runtime | `react`, `react-dom`, `@emotion/react`, `@emotion/styled`, `@emotion/cache`, `@emotion/is-prop-valid`, `@emotion/serialize` | App shell + every styled component (~100 files import `@emotion/styled`). |
| Icons | `@emotion-icons/emotion-icon`, `material-outlined`, `material-rounded`, `open-iconic` | Used across chrome and widgets. |
| Widgets / a11y | `react-aria-components`, `@internationalized/date`, `@floating-ui/react` | Date/time, select, toast, popover, tooltip. |
| Dataframe | `@glideapps/glide-data-grid`, `-cells`, `-source`, `apache-arrow` | `st.dataframe` / `st.data_editor`. Arrow is also Components v1/v2. |
| Plotly | `plotly.js`, `react-plotly.js` | `st.plotly_chart`. Peer of `react-plotly.js`. Lazy chunk. Custom Plotly bundle is a separate performance project, not a removal. |
| Vega | `vega`, `vega-lite`, `vega-embed`, `vega-interpreter` | Built-in charts + metric sparkline + dataframe statistics chart. |
| Deck.gl / maps | `@deck.gl/*`, `@loaders.gl/*`, `react-map-gl`, `mapbox-gl@1` | `st.pydeck_chart` / `st.map`. Mapbox GL **v1** is intentional (v2+ license). |
| Graphviz | `d3-graphviz` | `st.graphviz_chart`. |
| Markdown | `react-markdown`, `remark-*`, `rehype-*`, `unified`, `unist-util-visit`, `mdast-util-find-and-replace`, `remark-emoji`, `node-emoji`, `remend`, `@sindresorhus/slugify`, `katex` | `st.markdown` / captions / chat. `mermaid` is lazy inside markdown. |
| Highlighting | `react-syntax-highlighter` | `st.code` (lazy). Vite aliases the CJS build (known ESM bug). |
| Audio / camera | `wavesurfer.js`, `react-webcam` | `st.audio_input` / `st.camera_input`. Wavesurfer is dynamically imported. |
| Files | `react-dropzone`, `native-file-system-adapter` | Upload widgets + dataframe CSV export. |
| Color | `react-color`, `color2k` | `st.color_picker` + theme math (23 files). |
| Misc UI | `re-resizable`, `rc-overflow`, `react-select`, `react-transition-group`, `react-helmet-async`, `iframe-resizer`, `@microlink/react-json-view`, `dompurify`, `immer`, `loglevel`, `protobufjs` | Sidebar/dataframe resize, top-nav overflow, dataframe multiselect editor, status animation, document head, embed iframe, `st.json`, `st.html` sanitization, widget state, logging, proto `Long`/`Writer`. |
| Protocol / HTTP | `@streamlit/protobuf`, `axios` (until replaced) | Wire protocol; see axios note above. |

`iframe-resizer` is pinned **exactly** (`4.3.11`) and loaded only as
`iframeResizer.contentWindow` inside the embedded app. Keep; it is the embed
contract.

`mapbox-gl@1.13.2` should not be upgraded to v2+ without a license/product
decision.

## Dev dependencies

Lower priority than runtime cleanup: none of this ships to users. It still
inflates `yarn install`, CI caches, and Dependabot noise, and leftover
webpack/CRA/Jest pins confuse new contributors. Unique third-party
devDependencies across workspaces: **~85**.

Dev packages are never “imported in production.” Classification here is:

- **Unused** — no script, config, binary, or test import in this repo.
- **Unused pin** — used in another workspace; this workspace can drop it.
- **Redundant `@types`** — DefinitelyTyped package for a library that already
  ships `.d.ts` (`typesync` will try to put these back).
- **Keep** — build, lint, test, typecheck, or proto generation.

Knip false-positives (binaries invoked via `yarn exec` / `yarn run -T` /
pre-commit, or string names like Vitest `environment: "jsdom"`) are listed
under Keep, not Unused.

### Unused — drop from `package.json`

| Package | Workspace | Why unused |
| --- | --- | --- |
| `postinstall-postinstall` | lib | Empty Yarn v1 `postinstall` workaround. Package tree is ~0 bytes of real code. |
| `tsc-alias` | lib | Path rewriting for `tsc`. Declaration emit is `vite-plugin-dts` now. |
| `node-fetch` | lib | Tests run in Vitest/jsdom; no import. Jest-era leftover. |
| `tsconfig-paths-webpack-plugin` | app | Webpack resolver leftover after the Vite migration. |
| `vite-plugin-svgr` | app, lib, **connection** | Not registered in any `vite.config.ts`. SVGs are imported as URLs (`<img src={logo} />`); Vite handles that natively. Connection has no SVG imports at all. |
| `buffer`, `util` | app | Node polyfills leftover from webpack. Not imported. |
| `concurrently` | root | No script references it. `make debug` starts backend + Vite. |
| `@eslint/eslintrc` | root | ESLint 10 flat config (`eslint.config.mjs`). `@eslint/js` + `@eslint/compat` are the ones imported. |
| `source-map-explorer` | app | `"analyze"` script still points at CRA `build/static/js/*.js`. Real analysis is `ANALYZE_BUNDLE=1` + `vite-bundle-analyzer`. Drop the script and the package. |
| `@types/eslint` | root | `eslint@10` ships `types` (`./lib/types/index.d.ts`). `@types/eslint@9` is stale and can conflict. |
| `@types/d3` | lib | Only needed if the unused runtime `d3` umbrella stays. Goes with that removal. |
| `@types/uuid` | app, lib | `uuid@14` ships types. |
| `@types/wavesurfer.js` | lib | `wavesurfer.js@7` ships types. |
| `@types/katex` | lib | `katex` ships `types/katex.d.ts`. |
| `@types/react-plotly.js` | lib | `react-plotly.js@4` ships types. |
| `@types/jsdom` | app | Vitest’s jsdom environment types this; no import of `jsdom` as a library. |
| `@typescript-eslint/types` | eslint-plugin-streamlit-custom | Not imported. Rules import `@typescript-eslint/utils` (which already depends on `types`). Root `resolutions` already pins it. |
| `@vitest/coverage-v8` | **eslint-plugin-streamlit-custom only** | That package’s `vitest.config.ts` has no `coverage`. Keep the **root** pin (`yarn testCoverage`). |

### Unused workspace pins (test helpers declared in the wrong package)

| Pin | Unused in | Still required in |
| --- | --- | --- |
| `axios-mock-adapter` | lib | connection (`DefaultStreamlitEndpoints.test.ts`) |
| `vitest-websocket-mock` | app | connection (`WebsocketConnection.test.tsx`) |
| `@types/lodash-es` | connection | app, lib (until lodash is removed) |
| `vite-plugin-svgr` | connection (and app/lib — fully unused) | nowhere |

`vitest-canvas-mock` is declared on app + lib and referenced as a **string**
in every `vite.config.ts` `deps.optimizer` (including connection /
component-lib / component-v2-lib, which do not declare it). Keep the
declaration on app + lib; the extra optimizer entries are harmless.

### Easy follow-ups (used, but optional or duplicative)

| Package | Notes |
| --- | --- |
| `eslint-plugin-lodash` | Most `lodash/*` rules are already `"off"`. Drop together with `lodash-es`, not before. |
| `typesync` | Declared on 8 workspaces. Useful, but it re-adds redundant `@types/*`. Either configure ignores for packages that ship types, or stop running `make frontend-typesync` as a gate. |
| `@playwright/cli` | Not in npm scripts; used by the debugging skill (`yarn playwright-cli`). Keep unless that workflow moves to the Python Playwright install. Low install cost. |
| Lighthouse trio (`lighthouse`, `chrome-launcher`, `tree-kill`) | Used only by `app/performance/lighthouse/`. Keep while that benchmark is maintained; otherwise a large optional drop. |
| `vite-plugin-terminal` | Opt-in (`DEBUG_TO_CONSOLE=1`) for piping browser logs to the terminal. Keep for agent debugging. |

### Keep — toolchain

These are the frontend development stack. Do not remove.

| Cluster | Packages | Why |
| --- | --- | --- |
| Language | `typescript` (v6, `.d.ts` emit + eslint), `typescript-v7` (native `tsc` typecheck) | Dual-compiler setup is documented in `frontend/AGENTS.md`. |
| Bundler | `vite`, `@vitejs/plugin-react-swc`, `@swc/plugin-emotion`, `vite-plugin-dts` | Production build, HMR, library `.d.ts`. `@swc/plugin-emotion` is a **string** in Vite plugin config, so Knip misses it. |
| Test runner | `vitest`, `@vitest/coverage-v8` (root), `jsdom` | `environment: "jsdom"` is a string, not an import. Coverage via `yarn testCoverage`. |
| Test utils | `@testing-library/react`, `jest-dom`, `user-event`, `dom`; `timezone-mock`; `vitest-fetch-mock`; `vitest-canvas-mock`; `axios-mock-adapter` (connection); `vitest-websocket-mock` (connection) | RTL is ~200 test files. `timezone-mock` is wrapped by `withTimezones.ts` (eslint even forbids importing it directly). |
| Lint / format | `eslint`, `typescript-eslint`, `oxlint`, `oxfmt`, `@eslint/js`, `@eslint/compat`, `@eslint-react/eslint-plugin`, `eslint-plugin-import-x`, `eslint-plugin-jsx-a11y`, `eslint-plugin-react-hooks`, `eslint-plugin-testing-library`, `eslint-plugin-no-relative-import-paths`, `eslint-plugin-streamlit-custom`, `@vitest/eslint-plugin`, `eslint-import-resolver-typescript`, `globals`, `jiti` | Flat config in `eslint.config.mjs`. Custom plugin is loaded via jiti from a filesystem path (Knip misses the package name). Resolver is `settings["import-x/resolver"]`, not an import. |
| Proto | `protobufjs`, `protobufjs-cli` (protobuf workspace) | `pbjs` / `pbts` in `generate-proto.js`. |
| Protobuf lint | `@bufbuild/buf` | Pre-commit `yarn exec buf format/lint`. |
| Types for untyped libs | `@types/node`, `@types/react`, `@types/react-dom`, `@types/lodash-es`, `@types/ua-parser-js`, `@types/xxhashjs`, `@types/hoist-non-react-statics`, `@types/iframe-resizer`, `@types/react-syntax-highlighter`, `@types/react-color`, `@types/moment-duration-format`, `@types/mapbox-gl`, `@types/plotly.js`, `@types/react-transition-group`, `@types/d3-graphviz`, `@types/eslint-plugin-jsx-a11y` | Ambient; zero import hits is expected. Keep as long as the corresponding runtime package stays and does not ship types. |
| Plugin authoring | `@typescript-eslint/utils`, `@typescript-eslint/rule-tester` | Custom ESLint rules + tests. |
| Analysis | `knip`, `vite-bundle-analyzer` | `make frontend-knip`; `ANALYZE_BUNDLE=1`. |
| Published lib peers | `react`, `react-dom` as **devDependencies of `component-lib`** | Needed to unit-test a package whose React is a peerDependency. |

`@types/node` is declared on root, app, and component-lib (and hoisted via
`resolutions`). That duplication is cheap; do not chase it.

### Dev dependency usage (how we know it is used)

Unlike runtime packages, “used” for tooling often means a **binary or config
string**, not `import`. Summary of the unique ~85:

| How used | Packages |
| --- | --- |
| ESM import in config / tests | eslint plugins, testing-library, vitest, vite plugins (`vite-plugin-dts`, `vite-bundle-analyzer`, `vite-plugin-terminal`), `timezone-mock`, `vitest-fetch-mock`, `axios-mock-adapter` (connection), `vitest-websocket-mock` (connection), lighthouse trio, `jiti`, `globals` |
| Binary / `yarn exec` / `yarn run -T` | `oxfmt`, `oxlint`, `eslint`, `vitest`, `vite`, `knip`, `buf`, `typesync`, `tsc` via `typescript-v7`, `pbjs`/`pbts`, `@playwright/cli` |
| Config string (not an import) | `jsdom` (vitest environment), `@swc/plugin-emotion` (Vite plugin name), `vitest-canvas-mock` (optimizer include) |
| Ambient types only | all remaining `@types/*` that wrap untyped libraries |
| Unused | table in [Unused — drop](#unused--drop-from-packagejson) |

### Suggested order (dev, after or beside runtime hygiene)

1. Drop the unused leftover table (`postinstall-postinstall`, `tsc-alias`,
   `node-fetch`, webpack/CRA polyfills, `concurrently`, `@eslint/eslintrc`,
   `source-map-explorer` + its `analyze` script, `vite-plugin-svgr` everywhere).
2. Drop unused workspace pins (`axios-mock-adapter` on lib,
   `vitest-websocket-mock` on app) and redundant `@types/*` for libraries that
   ship types. Adjust typesync ignores in the same PR.
3. Drop `@types/d3` together with the unused runtime `d3` umbrella.
4. Leave eslint-plugin-lodash until `lodash-es` is gone. Leave the Lighthouse
   trio and `@playwright/cli` unless those workflows are retired.

Do not spend time consolidating `vitest` / `vite` / `typesync` pins across
workspaces — Yarn workspaces are supposed to declare their own toolchain.

## Undeclared imports (should be pinned, not removed)

Knip `--include unlisted` found packages imported from source but missing
from the importing workspace’s `package.json`:

| Import | Imported by | Today comes from |
| --- | --- | --- |
| `hotkeys-js` | `lib/.../useRegisterShortcut.ts` | transitive via `react-hot-keys` (which lib does not even depend on) |
| `react-aria`, `react-stately` | tooltip / date input | transitive via `react-aria-components` |
| `@emotion/serialize` | `lib/.../Toolbar/styled-components.ts` | declared only on **app** |
| `apache-arrow` | `component-v2-lib/src/types.ts` | declared on lib / component-lib, not v2-lib |
| `hast`, `mdast`, `vfile` | markdown utils (types) | transitive via `react-markdown` / remark |

`hotkeys-js` is the most fragile: lib relies on a transitive dep of an **app**
package. When consolidating shortcuts, add an explicit `hotkeys-js`
dependency on `lib`.

## Usage frequency (runtime, third-party)

Production source files that import the package (tests excluded). Dynamic
`import()` and CSS imports count. Multiline imports that the scanner missed
are corrected here (`@deck.gl/carto`, `react-syntax-highlighter`,
`node-emoji`).

| Prod files | Packages |
| ---: | --- |
| 0 (dead) | `react-responsive-carousel`, `d3`, `deck.gl` (umbrella), `@types/react-helmet-async`, `@babel/runtime` (peer-only), connection `lodash-es`, app `moment`, app `react-feather` |
| 1 | Most feature backends: mermaid, d3-graphviz, react-map-gl, mapbox-gl CSS, react-webcam, react-color, react-select, react-plotly.js, wavesurfer (plus plugins), iframe-resizer, node-emoji, slugify, remend, mdast-util-find-and-replace, unified, unist-util-visit, remark-*, rehype-*, react-markdown, urlpattern-polyfill, native-file-system-adapter, @microlink/react-json-view, @emotion/cache, @emotion/is-prop-valid, @glideapps/glide-data-grid-source, @loaders.gl/*, most `@deck.gl/*`, rc-overflow, react-transition-group, moment-duration-format, decamelize, dompurify |
| 2–4 | query-string, uuid, xxhashjs, ua-parser-js, numbro, json5, typed-signals, react-feather, react-helmet-async, react-hot-keys, re-resizable, katex, protobufjs, immer, vega, vega-lite, vega-embed, vega-interpreter, plotly.js, hoist-non-react-statics, moment, moment-timezone |
| 5–10 | classnames (5), react-dropzone (6), apache-arrow (6), axios (7), @internationalized/date (7), @emotion-icons/emotion-icon (7), glide-data-grid-cells (7), react-dom (8) |
| 13–24 | @floating-ui/react (13), material-rounded (14), react-aria-components (18), material-outlined (18), @emotion/react (21), color2k (23), lodash-es (24), glide-data-grid (24) |
| 34+ | @streamlit/utils (34), loglevel (44), @emotion/styled (100), @streamlit/protobuf (111), react (229) |

## Suggested order of work

1. **Hygiene PR (no behavior change):** drop dead runtime pins
   (`react-responsive-carousel`, `d3`, `deck.gl` umbrella), unused workspace
   pins (`connection`’s `lodash-es`, app’s `moment` / `react-feather`),
   `@types/react-helmet-async`, and the unused **dev** leftovers in
   [Dev dependencies](#dev-dependencies). Refresh `yarn.lock`. Turn Knip
   `dependencies` / `devDependencies` / `unlisted` rules on with a documented
   ignore list for binaries Knip cannot see.
2. **Declare missing deps:** `hotkeys-js` on lib; `@emotion/serialize` on lib;
   `apache-arrow` on component-v2-lib if the type re-export stays.
3. **Quick native replacements:** `classnames`, `react-feather` → emotion-icons,
   `uuid` → `crypto.randomUUID`, `decamelize`, then `urlpattern-polyfill` after
   a browserslist check.
4. **Consolidate hotkeys:** replace `react-hot-keys` with `hotkeys-js`; drop
   `@babel/runtime`.
5. **`query-string` → `URLSearchParams`** with unit tests for empty-array
   encoding.
6. **`lodash-es` by helper**, starting with the trivial ones (`once`, `range`,
   `isArray`, `kebabCase`, …) and leaving `isEqual` / `mergeWith` last.
7. **Evaluate Moment → `@internationalized/date` / Temporal** as its own
   project (dataframe + slider).
8. **Evaluate axios → fetch + XHR progress** as its own project (uploader
   matrix).

Do **not** combine steps 6–8 with feature work. Do **not** chase Plotly /
Mermaid / Mapbox / Vega removal as a dependency cleanup — those are product
features. Optional follow-ups (custom Plotly bundle, MapLibre instead of
Mapbox GL v1) belong in a performance/licensing spec, not this list.

## Method & caveats

- Import counts are **file counts**, not call-site intensity. `loglevel` in 44
  files is still a 10-line wrapper; `plotly.js` in 3 files dominates install
  size.
- Dynamic `import()` and CSS imports (`mapbox-gl/dist/mapbox-gl.css`,
  `katex/dist/katex.min.css`) were included. String plugin names in Vite
  config (`@swc/plugin-emotion`) were treated as used.
- On-disk MB is the extracted package tree, not gzipped bundle size. Lazy
  chunks further reduce user-visible cost.
- `typesync` will fight redundant-`@types` deletions until configured not to.
  See [Dev dependencies](#dev-dependencies).
- `frontend/knip.json` ignoring dependency issues is why unused packages
  survived CI. Dev binaries (`buf`, `oxfmt`, `jsdom` as a Vitest environment
  string) will look unused unless ignored when those rules are turned back on.
- Re-test any removal with `make frontend-types`, the affected unit tests, and
  `make frontend-fast`. Chart/map/uploader changes also need e2e
  (`make run-e2e-test`).
