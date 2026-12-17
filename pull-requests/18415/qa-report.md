# QA Report: native `st.pdf`

> **Update:** Issues 1 (zoom controls hiding after a click in a scrolled document) and 2 (endless password prompt on cancel) were fixed in commit `9c426ab69e` after this report, and verified with the repro scripts in chromium and firefox.

## Summary
- **Date:** 2026-12-17
- **Branch:** `feature/native-st-pdf` (commit `007bb66a21`), worktree `tranquil-enchanting-lemur`
- **Scope:** backward compatibility of `st.pdf` after replacing the `streamlit-pdf` CCv2 component with the native `Pdf` element. Checked against plan sections 1.1 and 1.2 in `work-tmp/native-st-pdf-implementation-plan.md`.
- **Environments:** `make debug` (Vite dev server, chromium, firefox and webkit), the production build (`--global.developmentMode=false`, with and without `--server.baseUrlPath=foo`, MPA), AppTest, the Agent API, bare `python`, a wheel build, and an A/B run against `streamlit==1.68.0` with `streamlit-pdf==2.1.0` (1.52 has no `alt`).
- **Automated checks:** about 250 scenario checks across 3 browsers, plus the existing unit tests (Python 862 passed, Vitest 141/141).
- **Product code changed:** none. Nothing committed.

## Overall status
**PASS with one behavioral regression (Medium).** The Python API, validation, error messages, inputs, keys, layouts, theming, assets, lazy loading, AppTest, the Agent API, bare execution and packaging all keep working: every "must stay the same" item in plan 1.1 holds, and every deliberate change in 1.2 behaves as described. The regression is in the zoom-control UX on long documents (Issue 1). All other issues exist in the original component too; the A/B run against `streamlit==1.68.0` + `streamlit-pdf==2.1.0` confirmed this for Issues 2 and 3.

## Issues found (ranked by severity)

### Issue 1: Zoom controls disappear after a zoom click when a long document is scrolled (Medium, REGRESSION)
- **Test ID:** I8 (`work-tmp/qa/native-st-pdf/qa_zoom_hide.py`)
- **Description:** once the viewer is scrolled into a long document, a zoom click resizes the pages, and the virtualizer re-measures them and adjusts `scrollTop`. Zooming out near the end also clamps `scrollTop`. Either way a `scroll` event fires, and `onScroll={hideZoomControls}` (`PdfDocumentView.tsx`) hides the controls while the pointer is still on them. The next click passes through to the page. Moving the mouse inside the viewer doesn't bring them back (`handleMouseMove` only restarts the timer while they are visible); the pointer has to leave the viewer and re-enter. So zooming by more than one step mid-document needs a leave/re-enter before every click.
- **Why it is new:** the old component also fired 3-4 scroll events per click, but its CSS rule `.zoomControls:focus-within` kept the controls showing, because the clicked button keeps focus. The branch narrowed that rule to `&:has(:focus-visible)`, deliberately, so a clicked button no longer keeps the controls up after the pointer leaves (plan 1.2 / test I5). That narrowing exposes the scroll-hide.
- **Steps to reproduce:**
  1. `st.pdf(<a 36-page mixed-size PDF, e.g. work-tmp/qa/native-st-pdf/assets/mixed36.pdf>, height=600)`.
  2. Scroll the viewer to the middle, hover it, and click "Zoom in".
  3. The controls fade out under the pointer, and a second click on the same spot does not zoom.
- **Raw output (chromium; firefox identical):**
  ```
  new chromium middle zoom in   : scroll events=1 scrollTop 18256->18265 controls opacity after=0
  new chromium bottom zoom in   : scroll events=1 scrollTop 43628->43539 controls opacity after=0
  new chromium bottom zoom out  : scroll events=2 scrollTop 43539->43244 controls opacity after=0
  new chromium bottom zoom out 2: scroll events=1 scrollTop 43244->36325 controls opacity after=0
  old chromium middle zoom in   : scroll events=3 scrollTop 21320->20551 controls opacity after=1
  old chromium bottom zoom out 2: scroll events=4 scrollTop 47217->45285 controls opacity after=1
  ```
  At `scrollTop` 0 neither side fires scroll events and both keep the controls. With a uniform 40-page document only the zoom-out clamp at the bottom triggers it.
- **Suggested minimal fix (not applied):** in the scroll handler, don't hide while the pointer is over the controls, for example `if (zoomControlsRef.current?.matches(":hover")) return` before `hideZoomControls()`. Alternatively, ignore scroll events in the frames right after a zoom change. Add an E2E step: scroll `pdf_path`'s scroll area (or a long doc) to the middle, zoom in twice in a row, and expect the second click to change the canvas width.

### Issue 2: Cancelling the password prompt of an encrypted PDF re-prompts forever (Medium, existed before)
- **Test ID:** E11
- **Description:** react-pdf's default `onPassword` calls `window.prompt` and passes the result, including `null` on cancel, back to pdf.js. pdf.js treats `null` as "password still needed" and asks again. The user can never dismiss the modal and the viewer stays on "Loading PDF...". A wrong password loops the same way ("Invalid password. Please try again."), but there the user can at least type the correct one. Neither `Pdf.tsx` nor `PdfDocumentView.tsx` passes `onPassword`, and the original `PdfViewer.tsx` (react-pdf ^10.2.0, same pdfjs-dist 5.4.296) didn't either.
- **Steps to reproduce:**
  1. `st.pdf(Path("work-tmp/qa/native-st-pdf/assets/encrypted.pdf").read_bytes())` (password `secret`, generated by `work-tmp/qa/native-st-pdf/make_encrypted.py`).
  2. Open the app and press Cancel on the "Enter the password to open this PDF file." prompt.
- **Expected:** an error state, for example "Unable to load PDF / password required", like other load failures.
- **Actual:** the prompt reopens immediately. An auto-dismissing Playwright handler counted 23,628 prompts in 8 s, and the viewer text stays "Loading PDF..." (`work-tmp/qa/native-st-pdf/qa_encrypted_cancel.py`, `work-tmp/qa/native-st-pdf/shots/encrypted_new_cancel.png`).
- **A/B:** the old component behaves the same: `old cancel: prompts in 8s=24611 ... viewer text='Loading PDF...'` vs `new cancel: prompts in 8s=22808 ... viewer text='Loading PDF...'`.
- **Suggestion:** pass an `onPassword` that turns a cancelled prompt into the error state, for example by calling `handleDocumentLoadError(new Error("No password given"))`. This is small and element-local, and an encrypted upload otherwise locks up the page. An inline password field would be a feature-sized follow-up.

### Issue 3: Keyboard focus drops to `<body>` when a zoom button becomes disabled (Low, accessibility, existed before)
- **Test ID:** I4b
- **Description:** keyboard-focus "Zoom out" at 75% and press Enter. Zoom goes to 50%, the button becomes `disabled`, focus moves to `<body>`, and the controls hide. The same happens at 300% with "Zoom in". Seen in chromium and firefox; A/B shows the old component does exactly the same.
- **Suggestion (optional):** use `aria-disabled` with a no-op handler instead of `disabled`, or move focus to the other button when one reaches its bound.

### Issue 5: Loading spinner no longer uses the theme's primary color (Low, visual difference)
- **Found by:** A/B (`work-tmp/qa/native-st-pdf/ab/compare_custom_loading.png`, `compare_light_loading.png`)
- **Description:** the old spinner was a 32px arc in `primaryColor` (pink `#ff00aa` in the custom theme). The new one is the shared 23px `DynamicIcon` spinner in the body-text color. This is the only theming gap found; backgrounds, page frames, zoom controls and error text follow the theme on both sides.
- **Suggestion (optional):** keep it if consistency with other Streamlit spinners is preferred. Otherwise color it with `theme.colors.primary`.

### Issue 4: Error titles can be misleading (Low, existed before; strings copied verbatim)
- **Found by:** area B, URL tests (`work-tmp/qa/native-st-pdf/prod/shots/url-chromium-missing_dl.png`)
- **Description:** `getPdfLoadErrorMessage` matches keywords in pdf.js error messages, and those messages contain the URL. The "network/fetch/load" check runs before the "404" check, so a 404 whose URL contains "load", "fetch" or "network" (for example `/app/static/downloads/missing.pdf`) shows "Network error loading PDF" instead of "PDF not found". The "Unable to load PDF from external source" (CORS) title is effectively unreachable, because browsers raise a generic fetch failure for a CORS block. A no-CORS URL shows "Network error loading PDF", whose help text does mention CORS.
- **Suggestion (optional):** check pdf.js's `ResponseException.status` (404/401/403) before keyword matching, or match on the error message without the URL.

## Results by area

### Inputs (F), plan 1.1 item 4
| ID | Scenario | Result | Evidence |
|----|----------|--------|----------|
| F1/F2 | `str` path, `Path` | PASS (3 browsers) | canvas rendered |
| F3 | `bytes` | PASS | |
| F4 | `BytesIO` positioned mid-buffer | PASS | whole document rendered; `tell()` unchanged (9405) |
| F5 | `open(..., "rb")` | PASS | |
| F6 | `open()` handle already read | PASS, same as before | `read()` returns `b""`, shows "Unable to load PDF / Error details: The PDF file is empty, i.e. its size is zero bytes." |
| F7 | `st.file_uploader` upload of `sample.pdf` | PASS (3 browsers) | `uploaded sample.pdf 18810` |
| F8 | absolute `http://localhost:<port>/app/static/sample.pdf` (static serving) | PASS (3 browsers) | 200 `application/pdf`, URL passed through (area B) |
| F9 | relative `./app/static/sample.pdf`, `data:` URI, `ftp://`, `""` | PASS, same as before | `StreamlitAPIException \| pdf-unable-to-read-file \| Unable to read file './app/static/sample.pdf': [Errno 2] ...` |
| F10 | URL with surrounding whitespace | PASS | stripped (area B) |
| F11 | 40-page and 36-page mixed-size PDFs, plus 201 pages / 8.6 MB | PASS (3 browsers) | 4-8 `[data-index]` items in the DOM at any time, 12px gaps, no overlaps over 60 scroll steps, at the bottom, or at 150% and 50% zoom. The 201-page file shows page 1 after 1.0 s and page 201 right after scrolling |
| F12 | return value | PASS (deliberate change) | `DeltaGenerator` |
| N6 | non-embedded Helvetica / Symbol / ZapfDingbats | PASS | `FoxitSymbol.pfb`, `FoxitDingbats.pfb` 200 (dev and prod) |
| CMap | non-embedded Adobe-Japan1 + UniJIS-UCS2-H | PASS | `UniJIS-UCS2-H.bcmap`, `Adobe-Japan1-UCS2.bcmap` 200; glyphs drawn (`shots/chromium_in_cmap.png`) |
| R | `/Rotate 90` page, MediaBox `[100 100 712 892]` | PASS | rotated canvas 792x612 with a matching item width; offset box centered 46/46 |

### Errors (E), plan 1.1 items 2-4
| ID | Scenario | Result | Message |
|----|----------|--------|---------|
| E1 | `None` | PASS | `StreamlitMissingRequiredParameterError: The data parameter is required. Please provide a valid PDF file path, URL, bytes data, or file-like object.` |
| E2 | `123`, `1.5`, `[...]` | PASS | `StreamlitInvalidParameterTypeError: Invalid data type. Expected one of: str, Path, bytes, file-like object. Provided type: int. A str can be a file path or a URL.` |
| E3 | missing `str`/`Path` | PASS | `pdf-unable-to-read-file`, `Unable to read file 'does/not/exist.pdf': [Errno 2] ...` |
| E4 | `height` = `"content"`, `0`, `-1`, `1.5`, `"abc"`, `None` | PASS | `StreamlitInvalidHeightError: Invalid height value: ... Height must be either a positive integer (pixels) or 'stretch'.` |
| E4g | `height=True` | INFO, existed before | accepted, because shared `validate_height` treats `bool` as `int`; it was called the same way before |
| E-order | `None` + bad height → missing-data error; bad type / missing file + bad height → height error | PASS | same validation order as before |
| E5 | `alt=""`, `alt="   "` | PASS | no `role`, no `aria-label`; backend logs the "`alt` was empty or whitespace-only" warning. `alt="  Padded name  "` gives `aria-label="Padded name"` |
| E6/E10 | invalid bytes, truncated header, `b""` | PASS | "Invalid PDF file" (invalid / truncated) or "Unable to load PDF / ... size is zero bytes" (empty); no zoom buttons |
| E7 | 404 on the same origin | PASS | "PDF not found" (see Issue 4 for URLs containing "load") |
| E8 | cross-origin without CORS | PASS | friendly "Network error loading PDF" state, no crash; with CORS it renders |
| E9 | directory path | PASS, same as before | `IsADirectoryError` propagates |
| — | URL returning HTML with 200 | PASS | "Invalid PDF file" |
| E11 | encrypted PDF | see Issue 1 | |

### Key (K), plan 1.1 item 6 and 1.2
| ID | Scenario | Result | Evidence |
|----|----------|--------|----------|
| K1 | `st-key-<key>` class | PASS | `.st-key-k1`, `.st-key-42` (int key); `key="a b"` gives `.st-key-a-b` |
| K2 | duplicate `st.pdf` key | PASS | `StreamlitDuplicateElementKey: There are multiple elements with the same key='k1'...` |
| K3 | key shared with a widget (either order) | PASS | `StreamlitDuplicateElementKey` for pdf-then-button and text_input-then-pdf |
| K4 | two identical unkeyed calls | PASS (deliberate change) | no error |
| K5 | keyed zoom across a rerun and a document change | PASS | 150% kept through a rerun, a height change, an `alt` change and a document change (width 918 = 1.5 x 612) |
| K6 | unkeyed zoom | PASS | kept on rerun, height change and `alt` change, with no reload flash (0 loading-state mounts, 0 new `/media` requests); reset to 100% on a new document |

### Layout contexts (L)
| ID | Scenario | Result | Evidence |
|----|----------|--------|----------|
| L1 | columns (2 and 3, including identical unkeyed PDFs) | PASS | all render; no reload on rerun |
| L1d | `st.container(horizontal=True)` with 5 viewers | INFO (deliberate) | the `LARGE_ELEMENT` 14rem minimum (224px) makes the row wrap 3+2; the old `DEFAULT` config had no minimum |
| L2 | inactive tab, then switching | PASS (chromium, firefox) | rendered and centered 46/46 after the switch |
| L3 | collapsed expander | PASS (E2E-covered) | |
| L4 | sidebar | PASS | 260px viewer; page wider than the area gives a 16px left offset and horizontal scroll (same as before) |
| L5 | `st.dialog` | PASS (chromium, webkit) | centered 294/294; controls show on hover |
| L6 | `@st.fragment` reruns | PASS | `fragment runs` increments while `full runs` stays at 1; zoom kept; no reload; no non-200 media after 2 fragment runs and a full rerun |
| L7 | `st.container(height=400)` + `height="stretch"` | PASS (deliberate change) | viewer 368px (container minus padding), internal scroll 368/32172, parent overflow 0 |
| L8 | `st.empty()` pdf → text → pdf B → pdf A | PASS | |
| L9 | `st.cache_data` replay (rerun + reload, so a fresh session hits the cache) | PASS (deliberate change) | both PDFs render; `st-key-cached_keyed` replayed; no `CachedWidgetWarning`; all media 200 |
| L10 | `height="stretch"` outside a fixed-height parent | INFO, same as before | viewer is document height (816px for 1 page); with 40 pages all 40 render (32172px, no virtualization) |
| L11 | `st.popover` | PASS | renders (popover is 272px wide, page scrolls horizontally) |
| V6 | window resize 1280→900→700→500→1280 | PASS | recenters (46/46, 28/28; 16px minimum at 500px) |

### Interaction (I), plan 1.1 item 11
| ID | Scenario | Result | Evidence |
|----|----------|--------|----------|
| I0/I1 | hidden before hover; hover shows them | PASS (3 browsers) | opacity 0 → 1 |
| I2 | hide after 5 s of inactivity | PASS | 4.9-5.5 s |
| I2b | mouse movement after the inactivity hide | INFO, same as before | stays hidden until the pointer leaves and re-enters (plan follow-up) |
| I3 | hide on scroll | PASS | |
| I4 | Shift+Tab focus shows them (chromium, firefox) | PASS | the focus sequence also stops on the scroll area (`stPdfContent`), since browsers make scrollers focusable |
| I5 | clicked button, then pointer leaves | PASS (deliberate change) | hides; the old `:focus-within` kept them showing |
| I6 | 300% after 8 clicks, 50% after 10 | PASS | canvas width ratio 3.00 / 0.50; the bound button is disabled |
| I7 | accessible names | PASS | `aria-label`/`title` "Zoom in"/"Zoom out" (old: `title` "Zoom In"/"Zoom Out", no `aria-label`) |
| I8 | controls after a zoom click at top / middle / bottom | FAIL, regression (Issue 1) | top: kept; middle/bottom of a long doc: hidden after the click |

### Theming (V)
| ID | Scenario | Result | Evidence |
|----|----------|--------|----------|
| V2 | dark theme, switched at runtime via the system color scheme | PASS | no document reload (0 loading mounts, 0 media requests). Light: root `rgb(255,255,255)`, area `rgb(248,248,247)`. Dark: root `rgb(23,22,20)`, area `rgb(45,43,39)`, controls `rgb(23,22,20)`, icons `rgb(237,235,232)`, focus ring 2px primary. Screenshots: `shots/chromium_dark_hover.png`, `chromium_dark_focus.png`, `chromium_dark_error.png` |
| V3 | custom theme (`primaryColor="#ff00aa"`, `backgroundColor="#fdf6e3"`, `baseRadius="full"`) | PASS except the spinner (Issue 5) | backgrounds, page frame, zoom-control colors and error text match the old component; the zoom-control radius now follows `baseRadius` (11.2px with `full`; old: fixed 4px) |

### Network / build (N)
| ID | Scenario | Result | Evidence |
|----|----------|--------|----------|
| N1 | `make debug` | PASS | worker `/@fs/.../pdfjs-dist/build/pdf.worker.min.mjs` 200 `text/javascript`; bcmap and standard fonts from `/@fs/.../pdfjs-dist/{cmaps,standard_fonts}/` 200. Firefox and WebKit revalidate with 304 |
| N2/N3 | production build, `/foo/` and a direct load of `/foo/page2`, 3 browsers | PASS | `/foo/static/pdfjs-5.4.296/build/pdf.worker.min.qwK7q_zL.js` 200 `application/javascript`; `.bcmap` 200 `application/octet-stream`; `.pfb` 200 `application/x-font-type1`; files served `immutable` |
| N4 | lazy loading | PASS | an app without `st.pdf` requests no Pdf chunk and no worker (dev and prod); with the PDF behind a button, `Pdf.Ch6GH6rF.js` and the worker load only after the click |
| N5 | no "fake worker" message | PASS (dev and prod, 3 browsers) | |
| — | worker lifecycle | PASS / INFO | one pdf.js worker per viewer (3 viewers = 3 workers), which is pdf.js's default and the same as before; no leak across 4 page switches and 3 reruns |
| — | SPA fallback | INFO | a missing file under `static/pdfjs-*/` gets 200 `text/html`, but the viewer never requests such paths (URLs come from the absolute worker URL) |

### Integrations (X)
| ID | Scenario | Result | Evidence |
|----|----------|--------|----------|
| X1 | AppTest | PASS | `at.pdf[0].url` (`/mock/media/...`, equals `.value`), `.alt` (stripped; `None` when blank), `.key` (int 7 → `"7"`), `at.get("pdf")`, `repr` starts with `Pdf(`; errors surface as `at.exception` |
| X2 | Agent API (`/` and `/foo`) | PASS | `{"type":"pdf","key":"report","props":{"url":"../../media/7cae….pdf","alt":"Quarterly report"}}`; unkeyed has no `key`, blank `alt` is omitted, a remote URL passes through, no `support` field; the media URL returns 200 `application/pdf` |
| X3 | bare `uv run python script.py` | PASS | bytes / `Path` / `BytesIO` / URL / `open()`: exit 0, returns `DeltaGenerator`; only the usual missing-ScriptRunContext warnings |
| X4 | `streamlit[pdf]` | PASS | `lib/pyproject.toml` has `pdf = []`; the wheel's METADATA has `Provides-Extra: pdf` with no requirements; `streamlit[pdf]` resolves without `streamlit-pdf`; the wheel holds 186 pdfjs files (2.99 MB uncompressed / 1.80 MB compressed) |

## A/B against streamlit 1.68.0 + streamlit-pdf 2.1.0
The comparison used chromium at 1280x900 in light, dark and custom themes. It ran on 1.68.0 rather than 1.52 because 1.52's `st.pdf` has no `alt` parameter; 1.68.0 is the newest release with `streamlit-pdf` 2.1.0. There are 33 side-by-side composites in `work-tmp/qa/native-st-pdf/ab/compare_<theme>_<state>.png`, raw measurements in `ab/results_{light,dark,custom,light_encrypted}.json`, and the harness is `ab/run_ab.py`.

**Same on both sides:** default 500px and 250px heights; first page 612px wide with 46px side margins and 12px from the top; zoom widths 306 / 765 / 1836px at 50 / 125 / 300%; the bound buttons disable; controls hide after 5s of inactivity, on wheel scroll, and when the pointer leaves after a click; Tab shows the controls; keyed and unkeyed zoom survives a rerun; `alt` → `role=region` + name; `st-key-` class; "PDF not found" for a missing URL; two different PDFs in columns; dark and custom theme colors (backgrounds, page frame, zoom controls, error text); keyboard focus loss at a zoom bound (Issue 3); encrypted-PDF prompt loop (Issue 2).

| Area | Old | New | Verdict |
|---|---|---|---|
| Zoom controls after a click while a long doc is scrolled | stay visible (`:focus-within`) | hide (Issue 1) | **Regression, Medium** |
| Gap between pages | 24px (old `measureElement` added the 12px margin on top of the 12px padding) | 12px (plan's documented value) | Acceptable minor, but visible in `compare_light_multipage_middle.png` |
| Layout after zooming out to 50% at the bottom | stale 688/778px gaps, wrong page shown | uniform 12px gaps, no overlaps at any zoom | Improvement |
| Reading position after zoom-in from page ~15 to 200% | jumps to page 2; scroll height overestimated (82,580px) | moves to page 7; scroll height 56,168px | Improvement (neither keeps the page) |
| Loading spinner | 32px primary-colored arc | 23px body-text-colored shared spinner | Low (Issue 5) |
| Error state | 257px tall (48px icon, heading margins), clipped at `height=200` | 202px tall (44px icon), about 2px overflow at `height=200` | Improvement |
| Zoom controls | 10px inset, 29px buttons, 4px radius | 8px inset, 28.8px buttons, radius follows the theme | Acceptable minor (identical at the default radius) |
| Console | 59 "Missing attribute name 'data-index…'" warnings | none; one "Client Error: PDF source error" per failed document | Improvement / expected |
| `height="stretch"` in a 450px container | full document height (828px), parent scrolls | fills 418px, scrolls internally | Deliberate (1.2) |
| Two identical unkeyed calls | `StreamlitDuplicateElementId` | no error | Deliberate (1.2) |
| Return value | `None` | `DeltaGenerator` | Deliberate (1.2) |
| `@st.cache_data` | cached-widget warning (PDF still renders on hits) | no warning; renders on miss, rerun hit and new-session hit | Deliberate (1.2) |
| Zoom button `title` | "Zoom In" / "Zoom Out", no `aria-label` | "Zoom in" / "Zoom out" + `aria-label` | Improvement; only external tests using `get_by_title("Zoom In")` would notice |

## Recommendations
1. **Fix Issue 1 before merge**, since it is the only regression against "behave and work as is". The suggested one-line guard: skip `hideZoomControls` on scroll while the controls are hovered. Add an E2E step that zooms twice in a row in a scrolled long document.
2. Handle a cancelled password prompt (Issue 2). It is pre-existing, but small and element-local now that the viewer is native, and an encrypted upload otherwise locks up the page.
3. Optional papercuts: focus loss at the zoom bounds (Issue 3), the error-title keyword order (Issue 4), and the spinner color (Issue 5). Also decide whether to keep the 12px page gap (documented) or restore the old 24px look.
4. Consider a release-note line for the zoom-button `title` casing change and the `height="stretch"` behavior change. The shared `height="stretch"` docstring wording ("whichever is larger") is the same boilerplate `st.code`/`st.map` use, so it doesn't need an st.pdf-specific edit.

## Notes
- `make debug` noise unrelated to this feature: "Cannot send rerun backMessage when disconnected", the React Aria `aria-label` warning from `st.text_input`, and pdf.js "Cannot load system font: KozMinPr6N-Regular" (expected for a non-embedded CJK font).
- In the A/B venv (1.68.0 + `streamlit-pdf` 2.1.0), `import streamlit_pdf` outside a running app raises "Component 'streamlit-pdf.pdf_viewer' must be declared in pyproject.toml with asset_dir"; the native element has no such failure mode.
- Artifacts: test plan `work-tmp/qa/native-st-pdf/test-plan.md`; app `work-tmp/qa/native-st-pdf/test_app.py` (`?only=<section>`); scripts `work-tmp/qa/native-st-pdf/qa_test.py`, `qa_extra.py`, `qa_zoom_hide.py`, `qa_encrypted_cancel.py`, `qa_big.py`; raw results `work-tmp/qa/native-st-pdf/results_*.json`; screenshots `work-tmp/qa/native-st-pdf/shots/`; area B (production build, URLs, agent API, AppTest, bare execution, wheel) in `work-tmp/qa/native-st-pdf/prod/`; A/B in `work-tmp/qa/native-st-pdf/ab/`.
