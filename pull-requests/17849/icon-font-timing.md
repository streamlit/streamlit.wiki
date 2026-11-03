# Icon font timing measurement

These scripts produced the timing table and the basic-app asset totals in [#17849](https://github.com/streamlit/streamlit/pull/17849).

## Files

- `icon_font_app.py`: the test app. It has two pages with icons in `st.navigation`, plus a button icon and an alert icon on the home page.
- `measure_icon_font.py`: for each saved build, starts a server on port 8937 and loads the app in Chromium 6 times per network profile. The first load of each profile is discarded as a warm-up. The cache is disabled, and the network is throttled through the Chrome DevTools Protocol (`Network.emulateNetworkConditions`). It prints median times in ms after navigation:
  - `title`: when the page's `h1` first renders.
  - `firstIcon`: when the first `stIconMaterial` element appears.
  - `fontStart` and `fontEnd`: from the font's resource timing entry.
  - `iconsVisible`: the later of `firstIcon` and the font's `loadingdone` event.
- `icon-font-timings.json`: the raw per-run results behind the PR table.
- `measure_basic_app_assets.py`: loads `e2e_playwright/basic_app.py` in Chromium, Firefox and WebKit with each build. It sums response sizes the same way `test_total_loaded_assets_size_under_threshold` does.

## Reproducing

1. Build the frontend on `develop` with `make frontend-fast`, then copy `lib/streamlit/static/` to `work-tmp/static-baseline/`.
2. Build again on the PR branch and copy `lib/streamlit/static/` to `work-tmp/static-preload/`.
3. Put the scripts and the app in `work-tmp/`, then run `.venv/bin/python work-tmp/measure_icon_font.py 5` and `.venv/bin/python work-tmp/measure_basic_app_assets.py`. Both swap each build into `lib/streamlit/static/` and leave the PR build in place.

## Caveats

- CDP throttling likely doesn't apply to the websocket, and the server runs locally. The app script is also trivial, so little time passes between the JS running and the first icon. That gap is the time the change can use to download the font, and it is usually longer in real apps.
- `iconsVisible` uses the `loadingdone` event, which WebKit didn't fire in these runs, so the timing table is Chromium-only. A separate check confirmed that in WebKit the early download is the font's only request, and it is reused once an icon renders.
