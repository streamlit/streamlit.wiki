# PR 16593 implementation notes

Hygiene-only follow-up to
[frontend dependency removal feasibility](https://issues.streamlit.app/agent_wiki_explorer?file=references/2026-08-20-frontend-dependency-removal-feasibility.md).
Does **not** replace runtime libraries such as `classnames`, `uuid`, `lodash-es`, or `moment`.

## Knip

- Unused `dependencies` / `devDependencies` are errors.
- `unlisted` is on: every direct import must be declared in the importing workspace. Nested packages that Streamlit source imports (`hotkeys-js`, `react-aria`, `react-stately`, `@emotion/serialize`, `vfile`, `apache-arrow` in component-v2-lib, `@types/hast`/`@types/mdast`) are now workspace pins.
- `ignoreDependencies` is only for packages Knip cannot see (`@swc/plugin-emotion` SWC strings, `typescript-v7` aliased `tsc`, `oxfmt` via `yarn run -T`, `eslint-plugin-streamlit-custom` via `jiti.import`) and Vite peer pins Streamlit source does not import.
- Dummy scripts (`buf`, `playwright-cli`, `pbjs`, `pbts`) exist so Knip treats those binaries as used.

## Peers that are not Streamlit imports

The analysis flagged these as unused because Streamlit source does not import them. Vite/Rolldown still must resolve them:

| Package | Why it stays |
| --- | --- |
| `react-responsive-carousel` | Peer of `@glideapps/glide-data-grid` (`image-overlay-editor.js`). Production build fails without it. |
| `@deck.gl/widgets` | Peer of `@deck.gl/react`. Added after removing the unused `deck.gl` umbrella. |
| `@deck.gl/extensions` | Peer of `@deck.gl/carto`. Same umbrella replacement. |

Yarn still warns about other unmet peers (`@luma.gl/*`, `d3-selection`, `lodash`, `marked`). Those were pre-existing and the production build succeeds without pinning them.

## Verification

- `yarn install`, `yarn knip`, `yarn dedupe`
- `make frontend-types`, `make frontend-fast`, `make frontend-lint`
- typesync dry-run (with `ignorePackages` for packages that ship their own types)
- frontend license audit
- DataFrame, DeckGL, app, and connection unit tests
