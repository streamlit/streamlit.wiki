# Native `st.pdf` implementation plan

Goal: render `st.pdf` with a native Streamlit element (new `Pdf` proto, Python
marshalling, a lazy-loaded React viewer built on `react-pdf`/pdf.js) instead of
mounting the `streamlit-pdf` Components v2 (CCv2) package. The public API
(`st.pdf(data, *, height=500, key=None, alt=None)`) and its observable behavior
stay the same, except the deliberate changes listed in 1.2. No spec or issue
exists; there is no new public API, so this plan can ship as the PR's tech-spec
artifact in `agent-wiki/pull-requests/<pr>/`.

Sources read: `lib/streamlit/elements/pdf.py`, the downloaded component in
`work-tmp/streamlit-pdf-src/` (Python wrapper, `PdfViewer.tsx`, CSS, utils, Vite
config, tests), plus the Streamlit patterns cited below. A behavior probe of the
current CCv2 path is in `work-tmp/pdf-probe/probe_ccv2_pdf.py` (results in 1.1).

---

## 1. Backward-compatibility contract

### 1.1 Must stay the same

Python API and validation (order preserved):

1. Signature `pdf(self, data, *, height=500, key=None, alt=None) -> DeltaGenerator`;
   `height`/`key`/`alt` keyword-only; `PdfData = str | Path | bytes | io.BytesIO`.
2. `data is None` → `StreamlitMissingRequiredParameterError("data", detail="Please provide a valid PDF file path, URL, bytes data, or file-like object.")`.
3. `normalize_alt(alt)` runs next (blank `alt` → `None` + logged warning), then
   `validate_height(height, allow_content=False)` → `StreamlitInvalidHeightError`
   ("Invalid height…") for `"content"`, `0`, negatives, floats, other strings.
4. Data conversion, identical semantics:
   - `str`/`Path` → `str(data).strip()`; if `url_util.is_url(s, allowed_schemas=("http", "https"))`
     the URL is passed through unchanged (no media file).
   - Any other string/path is a local file read as bytes. `FileNotFoundError` /
     `PermissionError` → `StreamlitAPIException(f"Unable to read file '{data_str}': {e}", error_id="pdf-unable-to-read-file")`.
     Other `OSError`s (e.g. `IsADirectoryError`) still propagate unchanged.
     Relative static URLs (`./app/static/x.pdf`) and `data:` URIs are *not*
     URLs and therefore go down the file path and raise, as today.
   - `bytes` → as is; object with `read` **and** `getvalue` (BytesIO,
     `UploadedFile`) → `getvalue()` (whole buffer, ignores position); object with
     only `read` (e.g. `open(..., "rb")`) → `read()` from the current position
     (no `seek(0)`).
   - Anything else → `StreamlitInvalidParameterTypeError("data", type(data).__name__, ["str", "Path", "bytes", "file-like object"], detail="A str can be a file path or a URL.")`.
5. Bytes are registered with the media file manager as `application/pdf`
   (served at `/media/<hash>.pdf`).
6. `key`:
   - Duplicate keys (with another `st.pdf` or with any widget/element key) raise
     `StreamlitDuplicateElementKey` (probe: preserved by today's CCv2 path, must
     stay).
   - The element container gets the `st-key-<key>` class (only DOM contract
     Streamlit treats as public, `specs/AGENTS.md` $53; existing e2e
     `get_element_by_key(app, "pdf_with_alt")` relies on it).
   - Integer keys work (`to_key`), as with CCv2.
   - A keyed viewer keeps its React identity (and its zoom) across reruns and
     document changes.
7. `alt`: non-blank → viewer root gets `role="region"` + `aria-label=<stripped alt>`;
   blank/omitted → neither attribute.
8. `height`: integer → viewer is exactly that many px tall with internal
   scrolling; `"stretch"` → follows the standard layout `"stretch"` contract;
   width always fills the container (CCv2 default `width="stretch"`).

Frontend behavior to port from `PdfViewer.tsx`:

9. Loading state (spinner + "Loading PDF..."), per-page placeholder
   ("Loading page N..."), friendly error states with the same titles and help
   texts (CORS / invalid PDF / network / not found / access denied / generic with
   `Error details: …`).
10. Virtualized pages (`@tanstack/react-virtual`, overscan 3, 12px page gap,
    pages centered with ≥16px left offset, estimated height from the average of
    measured pages, 612px fallback width), `renderTextLayer={false}`,
    `renderAnnotationLayer={false}`.
11. Zoom 0.5–3.0, step 0.25, default 1.0; +/- stack in the top-right corner,
    hidden until hover, visible on `:focus-within`, hidden on scroll and after 5s
    without mouse movement, buttons disabled at the bounds.
12. pdf.js options: worker, `cMapUrl` + `cMapPacked: true`, `standardFontDataUrl`
    (CJK and non-embedded standard fonts keep rendering).

### 1.2 Deliberate changes (all strict improvements; call out in the PR)

| Today (CCv2) | Native | Why acceptable |
| --- | --- | --- |
| Returns `None` at runtime (probe) despite the `-> DeltaGenerator` annotation | Returns the `DeltaGenerator` from `_enqueue` | Matches the annotation, typing test, and $13 |
| Two unkeyed `st.pdf` calls with identical args raise `StreamlitDuplicateElementId` (probe) | No error; unkeyed PDFs are positional like other display elements | Removes a spurious error |
| `st.pdf` inside `@st.cache_data` shows `CachedWidgetWarning` (probe) and does not replay media | Replays like `st.image`/`st.audio` (`caching.save_media_data`) | Display element, not a widget |
| `st.session_state[key]` exists (empty `{}`) for keyed PDFs (probe) | Absent | Held no data; no plausible reader |
| Raises `pdf-component-not-installed` without `streamlit-pdf`; bare execution (no runtime) raises while importing `streamlit-pdf` | Always works; bare execution sends an empty URL like `st.audio` | Core goal |
| Media coordinates taken from `st._main` (two PDFs in columns share coordinates) | `self.dg._get_delta_path_str()` like other media | Fixes media-file replacement collisions |
| Unkeyed `height`/`alt` changes remount the viewer (reload flash) | Only a new document resets an unkeyed viewer | $40 (presentation params don't reset) |
| `/media` URL built from `window.location` (or `DOWNLOAD_ASSETS_BASE_URL`) | `endpoints.buildMediaURL` (keeps the `DOWNLOAD_ASSETS_BASE_URL` override, see 3.4) | Honors base path, Cloud `/~/+/`, backend base URL, static mode, like every native media element |
| `height="stretch"` in a fixed-height container: viewer is full-document height and the parent scrolls | Viewer fills the container and scrolls internally | Matches the docstring wording shared with `st.code`/`st.graphviz_chart` and every other stretch element |
| Agent API reports `components.v2.component` (`support: browser_required`, component name) | Reports `pdf` with `url`, `alt`, `key` | Implements the "describe `st.pdf` as media" item in `specs/2026-08-28-agent-app-interface/product-spec.md:1488` |
| AppTest: `at.get("bidi_component")` | `at.pdf` / `at.get("pdf")` typed node | AppTest rule in `lib/streamlit/AGENTS.md` |
| Telemetry also records `component_v2:streamlit-pdf.pdf_viewer` | Only `pdf` | Expected |
| `pip install streamlit[pdf]` installs `streamlit-pdf` | Extra kept but empty (decision 3.7) | Keeps requirement files valid |

Internal test IDs change (`pdf-container` → `stPdf`, etc.). They were inside a
shadow root (CCv2 `isolate_styles=True` default, `lib/streamlit/components/v2/__init__.py:143`),
so user CSS could never target them; only tests in this repo use them.

---

## 2. Prerequisites (local toolchain)

- Put node 24 first on PATH (default node is v22 here), then `make frontend-init`
  after adding deps (`frontend/node_modules` exists but lacks the new packages).
- `make protobuf` after adding the proto. Homebrew protoc 35.1 produces Python
  gencode the locked runtime rejects; regenerate Python protos with
  `uv run --no-project --with grpcio-tools==1.78.0 python -m grpc_tools.protoc --proto_path=proto --python_out=lib --plugin=protoc-gen-mypy=<worktree>/.venv/bin/protoc-gen-mypy --mypy_out=lib proto/streamlit/proto/*.proto`
  and the frontend protos with `yarn workspace @streamlit/protobuf run generate-protobuf`.
- Run `make protobuf` before `make autofix` (fresh-worktree autofix corrupts
  unrelated frontend files otherwise).

---

## 3. Key decisions

### 3.1 Proto (Q1)

New `proto/streamlit/proto/Pdf.proto`; register as `Pdf pdf = 68;` in
`Element.proto` (oneof `type`, "Next ID: 68" at `Element.proto:149` → 69).
Height/width travel in `Element.height_config` / `width_config` via
`LayoutConfig` (same as `st.iframe`, `iframe.py:458`). `alt` is a per-element
`optional string` (pattern of `Audio.proto` field 11, `IFrame.proto` field 9,
`EChartsChart.proto` field 7; there is no shared alt field). `id` mirrors
`EChartsChart.id`: set only for keyed elements.

```proto
syntax = "proto3";

// A PDF document shown in the built-in viewer (st.pdf).
message Pdf {
  // Where the viewer loads the document from: the media file URL registered
  // for a path, bytes, or file-like input, or the http(s) URL the author
  // passed. Empty in bare execution, where no media file manager exists.
  string url = 1;

  // Element ID. Set only when the author passes a `key`; the frontend derives
  // the `st-key-<key>` CSS class and the element's identity from it.
  string id = 2;

  // Author-provided accessible name for the viewer. Unset when omitted or when
  // an empty / whitespace-only value was normalized away in Python.
  optional string alt = 3;

  // Next ID: 4
}
```

### 3.2 `key` semantics (Q2)

Findings: CCv2 always calls `compute_and_register_element_id("bidi_component", user_key=key, key_as_main_identity=True, dg=self.dg, …)`
(`components/v2/bidi_component/main.py:462-470`) and `register_widget`. The
`st-key-` class is generic: `ElementContainer.tsx:82-95` reads
`getElementId(element)` (`util/utils.ts:414`, i.e. `element[type].id`) and
`convertKeyToClassName` (`core/Block/utils.ts:208`). `RenderNodeVisitor.tsx:178-197`
also keys `ElementNodeRenderer` by that id, giving stable React identity.

Recommendation (precedent: keyed display-only `st.echarts_chart`,
`echarts_chart.py:1745-1775`): compute an ID **only when a key is given**:

```python
pdf_proto.id = compute_and_register_element_id(
    "pdf", user_key=user_key, key_as_main_identity=True, dg=None
)
```

This registers the key in `widget_user_keys_this_run`, so duplicate-key errors
(including clashes with widgets) are preserved, and the frontend gets the
`st-key-` class and id-based identity with zero element-specific shared code.
No `register_widget`: `st.pdf` is a display element.

### 3.3 Media handling (Q3)

Follow `media.py:_marshall_av_media` (`media.py:530-586`) and
`iframe.py:_process_local_file` (`iframe.py:478-545`): read bytes, then

```python
if runtime.exists():
    url = runtime.get_instance().media_file_mgr.add(pdf_bytes, "application/pdf", coordinates)
    caching.save_media_data(pdf_bytes, "application/pdf", coordinates)
else:
    url = ""  # Bare execution: no MediaFileManager.
```

`coordinates = self.dg._get_delta_path_str()` (what image/audio/video/iframe use).
Neither `_marshall_av_media` nor `image_utils` can be reused as-is (their type
handling differs from st.pdf's: they `seek(0)` and accept numpy/str filenames),
so keep a module-private `_marshall_pdf_url()` in `pdf.py` that reproduces
1.1 item 4 exactly.

### 3.4 Frontend element (Q4)

- Folder `frontend/lib/src/components/elements/Pdf/` (no barrel `index.ts`,
  per `frontend/AGENTS.md`).
- Lazy in `ElementNodeRenderer.tsx`: `const Pdf = lazy(() => import("~lib/components/elements/Pdf/Pdf"))`
  next to `IFrame` (line 127). `Pdf.tsx` statically imports `react-pdf`, so pdf.js
  lives only in the lazy chunk; the ElementContainer `Suspense` skeleton reserves
  the pixel height while the chunk loads.
- Container config: `ElementContainerConfig.LARGE_ELEMENT` (14rem min stretch
  width in horizontal layouts, as `audio`/`video` use; CCv2 used `DEFAULT`, so
  this only adds a sensible minimum).
- Document URL: `endpoints.buildMediaURL(element.url)` (as `Audio.tsx:157-158`),
  except when `StreamlitConfig.DOWNLOAD_ASSETS_BASE_URL` is set, where use
  `endpoints.buildDownloadUrl(element.url)`. `streamlit-pdf` deliberately
  preferred that base (streamlit/streamlit-pdf#26, "allow the PDF media URL to
  be based off a different origin"); fetching the document is a download, and
  `buildDownloadUrl` is exactly that override (`DefaultStreamlitEndpoints.ts:213-224`).
  External URLs pass through unchanged in both.
- `withCredentials: useCrossOriginAttribute(<fetched url>) === "use-credentials"`
  (pdf.js fetches with `fetch()`, which needs the same treatment `<audio crossOrigin>` gets).
- Security hardening: `isEvalSupported: false` in the pdf.js options. `st.pdf`
  commonly renders `st.file_uploader` uploads; this disables pdf.js's
  `new Function` font compiler (the CVE-2024-4367 class) at a small perf cost and
  doesn't change output. Scripting, XFA, and the annotation layer stay off.
- On load error, also `LOG.error(...)` and
  `endpoints.sendClientErrorToHost("Pdf", "PDF failed to load", error.message, url)`
  like `Audio`/`Video`/`ImageList`.
- No "No PDF file provided" state: the URL is only empty in bare execution, which
  never reaches a browser.

Component structure (two components, so per-document state resets cleanly):

```tsx
// Pdf.tsx (default export, memo) — entry point
pdfjs.GlobalWorkerOptions.workerSrc = PDFJS_WORKER_SRC // module scope, same file as react-pdf use

function Pdf({ element, endpoints }: Readonly<PdfProps>): ReactElement {
  const url = resolvePdfUrl(element.url, endpoints)
  const withCredentials = useCrossOriginAttribute(url) === "use-credentials"
  const accessibleName = element.alt?.trim() || undefined
  // Zoom is remembered with the document it was set on. A keyed viewer keeps it
  // across documents; an unkeyed one starts fresh, as it did when each new
  // document remounted it.
  const [zoomState, setZoomState] = useState({ url, zoom: DEFAULT_ZOOM })
  const zoom = element.id || zoomState.url === url ? zoomState.zoom : DEFAULT_ZOOM
  return (
    <PdfDocumentView
      key={url} // loading/error/page sizes belong to one document
      url={url}
      zoom={zoom}
      onZoomChange={next => setZoomState({ url, zoom: next })}
      withCredentials={withCredentials}
      accessibleName={accessibleName}
      onLoadError={...sendClientErrorToHost...}
    />
  )
}
```

`PdfDocumentView.tsx` ports `PdfViewer.tsx`: root `StyledPdfContainer`
(`className="stPdf"`, `data-testid="stPdf"`, role/aria-label from
`accessibleName`, hover handlers), zoom controls (rendered when loaded and no
error), `StyledPdfScrollArea` (`data-testid="stPdfContent"`, `height: 100%`,
`overflow: auto`), loading (`stPdfLoading`), error (`stPdfError`), `Document`
with memoized options, virtualized `Page`s (keep `data-index` on items; tanstack
needs it, and the mega tester test already targets it). Porting notes:

- Replace `flushSync` in the zoom handlers with `useLayoutEffect(() => virtualizer.measure(), [zoom, virtualizer])`
  (repo lints `@eslint-react/dom-no-flush-sync`).
- Keep the `ResizeObserver` on the scroll area (fixed #12859, PDF inside a
  collapsed expander) and clean it up; keep the scroll and inactivity listeners
  with cleanup.
- Ref names end in `Ref`; event handlers are `handle*`; constants at module scope.
- `getPdfLoadErrorMessage(error): { title: string; help: string }` as a pure
  function in its own file, with strings copied verbatim from `PdfViewer.tsx:276-327`.

Styling (`styled-components.ts`, Emotion object styles, theme tokens instead of
the CCv2 `--st-*` variables; mapping from `BidiComponent/utils/theme.ts:101-145`):
`--st-background-color` → `theme.colors.bgColor`,
`--st-secondary-background-color` → `theme.colors.secondaryBg`,
`--st-base-radius` → `theme.radii.default`,
`--st-border-color-light` → `theme.colors.borderColorLight`,
`--st-text-color` → `theme.colors.bodyText`,
`--st-primary-color` → `theme.colors.primary`, `--st-font` → `theme.genericFonts.bodyFont`.
Sizes: 32px padding → `theme.spacing.threeXL`, 12px gap → `theme.spacing.md`,
16px min offset → `theme.spacing.lg`, 14px/16px text → `theme.fontSizes.sm`/`md`,
spinner → `theme.sizes.spinnerSize`/`spinnerThickness`. JS-computed page offsets
can stay numeric (derive them from the theme with `convertRemToPx`).

### 3.5 Zoom controls UI (Q5)

Keep the component's UX: an in-viewer vertical +/- stack in the top-right that
appears on hover/focus and hides on scroll or after 5s. The shared hover
`Toolbar` (`components/shared/Toolbar/Toolbar.tsx`) floats above the element and
would move the controls and invite a fullscreen button, which is a new feature,
not a port. Implement with native `<button>`s, `aria-label="Zoom in"` /
`"Zoom out"`, `disabled` at the bounds, `Plus`/`Minus` from
`@emotion-icons/open-iconic` via the shared `Icon` (the `NumberInput` stepper
pattern, `NumberInput.tsx:672-692`), `theme.shadows`-style focus ring via
`:focus-visible`. Moving to the native toolbar (with fullscreen/download) is a
follow-up.

### 3.6 Dependencies, bundling, licenses (Q4, Q6)

Add to `frontend/lib/package.json` `dependencies`:

| Package | Spec | License | Notes |
| --- | --- | --- | --- |
| `react-pdf` | `^10.5.0` | MIT | 10.x supports React 18; 11.x requires React 19 |
| `pdfjs-dist` | `5.4.296` (exact) | Apache-2.0 | Must equal react-pdf's exact pin, or the worker and API versions mismatch at runtime |
| `@tanstack/react-virtual` | `^3.14` (let yarn resolve within the 24h age gate) | MIT | Brings `@tanstack/virtual-core` (MIT) |

New transitive packages: `warning`, `merge-refs`, `tiny-invariant`,
`make-event-props`, `make-cancellable-promise` (all MIT; `clsx`, `dequal` already
locked), plus pdfjs-dist's optional `@napi-rs/canvas` (MIT; Node-only native
binary, never bundled, but installed into `node_modules`).

No existing virtualizer fits: React Aria's `Virtualizer` (used by `Selectbox`)
only virtualizes RAC collections (ListBox/GridList), and pages are not listbox
options. `@tanstack/react-virtual` is ~15 KB and only in the lazy chunk, and it
keeps today's behavior exactly.

pdfjs-dist 5.4.296 is not affected by the 2026 advisory GHSA-hq66-cqwq-w95j
(`>=5.6.83 <6.2.108`, scripting only) or the 2024 one (`<=4.1.392`).

Size (measured from the 5.4.296 tarball): pdf.js main ~409 KiB min (~115 KiB
deflated) in the lazy chunk; worker 1022 KiB (~281 KiB); cmaps 169 files
1140 KiB (~955 KiB); standard_fonts 16 files 762 KiB (~526 KiB). The wheel grows
by roughly 1.9 MB (11.44 MB → ~13.3 MB). The initial bundle does not grow. This
is the main trade-off ($52): users who never call `st.pdf` download ~2 MB more,
the same amount `streamlit[pdf]` users already pulled via the 2.08 MB
`streamlit-pdf` wheel. Shipping only the worker would save ~1.5 MB but break
CJK predefined-CMap text and the Symbol/ZapfDingbats/system-font fallbacks that
pdf.js fetches from `standardFontDataUrl`, so it would not "work as is".

Licenses/NOTICES:
- `make update-notices` (Makefile:535-554) picks up the npm packages
  (`yarn licenses generate-disclaimer --production --recursive`). Expect
  `@napi-rs/canvas*` entries; check that the output is the same on macOS and
  Linux, since CI's "Validate NOTICES" step runs on Linux.
- The shipped data files carry their own licenses (Adobe CMaps BSD-3-Clause,
  PDFium/Foxit fonts BSD-3-Clause, Liberation Sans SIL OFL 1.1). Add them to
  `update-notices`. `scripts/append_license.sh:27` derives the name from the file
  name, which gives "LICENSE FOXIT", so add an optional second argument for the
  name (`SOFTWARE_NAME=${2:-$(basename …)}`) and append
  `frontend/node_modules/pdfjs-dist/{cmaps/LICENSE,standard_fonts/LICENSE_FOXIT,standard_fonts/LICENSE_LIBERATION}`.
  The Vite plugin also copies those LICENSE files next to the data.
- `./scripts/audit_frontend_licenses.py` should pass (MIT/Apache-2.0).
- `.github/dependabot.yml` (npm ignore list, lines 27-68, katex precedent):
  ignore `react-pdf` `>=11.0.0` (React 19) and lone `pdfjs-dist` bumps
  ("keep equal to react-pdf's exact pdfjs-dist pin"), or group the two.

### 3.7 Vite asset strategy for the worker, CMaps, and fonts (Q4)

Facts: the app builds `frontend/lib` **from source** (`frontend/app/tsconfig.json:7`
maps `@streamlit/lib` → `../lib/src`; `resolve.tsconfigPaths`). `base: "./"` and
`renderBuiltUrl` (`frontend/app/vite.config.ts:238-262`) make JS-referenced
assets relative to the importing chunk (or `window.__WEBPACK_PUBLIC_PATH_OVERRIDE`
under `OVERRIDE_PUBLIC_PATH`), so they work under `server.baseUrlPath`,
Community Cloud's `/~/+/`, and MPA page URLs. The `@streamlit/lib` library build
(`frontend/lib/vite.config.ts`) also runs in `make frontend` / `make package`,
but its `dist/` is never consumed at runtime; in library mode Vite inlines every
`?url` asset (`shouldInline` returns true when `build.lib` is set), which only
costs build output.

Recommended design: worker as a Vite asset; data dirs copied next to it by a
small build-only plugin; data URLs derived from the worker URL.

1. Worker, in `frontend/lib/src/components/elements/Pdf/pdfjsAssets.ts`:
   `import pdfjsWorkerSrc from "pdfjs-dist/build/pdf.worker.min.mjs?url"`
   (typed by `vite/client`). This works in dev, the app build, the lib build, and
   vitest, and it honors `renderBuiltUrl`.
2. In `frontend/app/vite.config.ts` `assetFileNames` (line 206), emit that asset
   as `static/pdfjs-<version>/build/[name].[hash].js`:
   - `.js` instead of `.mjs`, so any host serves it with a JavaScript MIME type.
     streamlit#12387 was exactly this failure on Windows. Streamlit's own server
     now registers `.mjs` (`web/bootstrap.py:224`), but S3 static exports,
     proxies, and SiS may not. A module worker's type comes from
     `new Worker(url, { type: "module" })`, not from the extension.
   - The folder is versioned because static files are served `immutable` for a
     year (`starlette_static_routes.py:204-217`) and the data files have no hash.
3. New `frontend/app/vite-plugins/pdfjsAssets.ts` (`apply: "build"`,
   `generateBundle` → `this.emitFile({ type: "asset", fileName, source })`)
   copies `pdfjs-dist/cmaps/*` → `static/pdfjs-<version>/cmaps/` and
   `pdfjs-dist/standard_fonts/*` → `static/pdfjs-<version>/standard_fonts/`.
   It locates `pdfjs-dist` by walking up from its own file, like
   `katexWoff2Only.test.ts:28-44`, so it adds no second version range for knip.
   It exports both the plugin and the worker-file-name helper used in step 2.
4. Runtime URLs, resolved lazily inside the component (not at module scope):
   ```ts
   const workerUrl = new URL(pdfjsWorkerSrc, document.baseURI)
   cMapUrl = new URL("../cmaps/", workerUrl).href
   standardFontDataUrl = new URL("../standard_fonts/", workerUrl).href
   ```
   - Dev (`make debug`): `?url` is `/@fs/…/node_modules/pdfjs-dist/build/pdf.worker.min.mjs`,
     so `../cmaps/` is the package's own folder, served by Vite (inside the
     `frontend/` workspace root in `server.fs.allow`). No dev middleware needed.
   - Build: `static/pdfjs-<v>/build/…js` → `static/pdfjs-<v>/cmaps/`. The same
     relative layout holds under any base path or public-path override.

Alternatives considered:
- `vite-plugin-static-copy` (what streamlit-pdf used) needs a dev/prod branch,
  because `import.meta.url` of a source module in dev is not next to the copied
  files.
- `import.meta.glob(…?url)` plus custom `CMapReaderFactory`/`StandardFontDataFactory`
  classes couples to pdf.js internals and creates 185 imports in dev.
- A CDN `cMapUrl` breaks offline, air-gapped, and CSP-restricted hosts.
- Dropping the data dirs breaks rendering (see 3.6).

`.wasm`/`iccs` (JPEG 2000 decoding, ICC color) were not shipped by streamlit-pdf
either; adding them is an optional follow-up.

### 3.8 Python packaging (Q7)

- `lib/pyproject.toml:119-120`: keep the extra so `pip install streamlit[pdf]`
  and `streamlit[pdf]` in requirement files keep resolving:
  ```toml
  # st.pdf no longer needs extra packages. The empty extra keeps
  # `streamlit[pdf]` installable for existing requirement files.
  pdf = []
  ```
  setuptools still emits `Provides-Extra: pdf` for an empty extra (verified with
  setuptools 84.2.1, `work-tmp/pdf-probe/probe_empty_extra.py`), so installers
  don't warn. Drop `pdf` from `all` (line 146), since it adds nothing.
  **Decision for the user:** an app that imports `streamlit_pdf` directly and
  relied on `streamlit[pdf]` to install it would get an `ImportError`. The
  zero-risk alternative is to keep `pdf = ["streamlit-pdf>=2.1.0"]` for a
  deprecation cycle, at the cost of installing an unused package.
  Recommendation: empty extra (direct `pdf_viewer` use is rare and should
  declare its own dependency).
- Root `pyproject.toml:148-150`: remove `pdf` from `"streamlit[auth,charts,pdf,performance]"`
  and the "pdf -> streamlit-pdf" comment line; then `uv lock` (drops
  `streamlit-pdf` from `uv.lock`; never hand-edit the lockfile).
- `lib/streamlit/runtime/metrics_util.py:326`: remove `"streamlit_pdf"` from
  `_STREAMLIT_IMPORT_MODULE_PREFIXES` (the list is "used by Streamlit itself or
  by its optional features", which no longer applies).
- `e2e_playwright/mega_tester_app.py`: no change. It runs across Streamlit
  versions; `_render_pdf` already gates on `hasattr(st, "pdf")`, and the
  `optional_deps` row for `streamlit_pdf` just reports availability.
- `e2e_playwright/custom_components/components-e2e-requirements.txt:12`: remove
  `streamlit-pdf>=2.1.0`.

### 3.9 Other registrations (Q8)

- Already present, no change: `st.pdf = _main.pdf` (`__init__.py:249`),
  `PdfMixin` in `delta_generator.py:79,246`, the typing test (return type stays
  `DeltaGenerator`).
- Agent API: build `agent_spec.element("pdf", key=pdf_proto.id or None, url=pdf_proto.url or None, alt=pdf_proto.alt or None)`
  in `pdf.py`. No `support` field: like audio/video, the URL serves the
  document. `snapshot.rebase_media_urls` already rebases a `url` prop.
  In `agent_spec_coverage_test.py`, remove `"pdf"` from `_NOT_DESCRIBED`
  (line 222) and add `"pdf": {"url": _MEDIA_URL}` to `_DERIVED_PROPS`. `data`,
  `height`, and `key` are already in `_OMITTED_EVERYWHERE`.
- AppTest: typed `Pdf(Element)` in `testing/v1/element_tree.py` (pattern:
  `EChartsChart` at line 1305, `Image` at 1427): `type="pdf"`,
  `key=user_key_from_element_id(proto.id) if proto.id else None`, `value`/`url`
  → `proto.url`, `alt` → `proto.alt if proto.HasField("alt") else None`. Also a
  parse branch `elif ty == "pdf"` (near line 4604), a `Block.pdf` property, and
  an `AppTest.pdf` property with a docstring (`app_test.py`, near `image` at
  line 1493).
- `lib/tests/streamlit/testing/proto_variant_parse_test.py:66,73`: remove the
  `"pdf": frozenset()` override and its comment. The mock now claims the `pdf`
  oneof, and the bidi oneof keeps `_extra_bidi_component`.
- `lib/tests/streamlit/testing/imported_v2_component_test.py:484-501`: delete
  `test_st_pdf_renders_on_a_second_apptest`. It depended on the real
  `streamlit-pdf` package, and `test_file_backed_second_apptest_resolves_against_its_asset_root`
  covers the same mechanism synthetically.
- Frontend: `ElementNodeRenderer.tsx` import + lazy + case;
  `ElementNodeRenderer.test.tsx` `vi.mock("~lib/components/elements/Pdf/Pdf", mockNullDefault)`
  + a "render Pdf with LARGE_ELEMENT config" test. No other frontend
  element-type lists exist; `getElementId`, `st-key-`, skeletons, and print are
  generic.
- Stale comment: `widgets/CustomComponent/ComponentInstance.tsx:232` says "or
  st.pdf, which sends a numeric string". Drop the st.pdf mention.
- Docstring (`pdf.py:65-126`): remove the `.. Important::` install block and
  its RST substitutions; add the standard key sentence ("Additionally, if `key`
  is provided, it will be used as a CSS class name prefixed with `st-key-`.");
  keep everything else.
- Embedded skill (`lib/streamlit/.agents/skills/developing-with-streamlit/`; not
  the meta-skill, so no digest change):
  - `references/media-display.md:50-59`: remove the "needs an extra dependency"
    block, the `pip install streamlit[pdf]` snippet, and the "add the extra …
    or the app fails" sentence.
  - `references/environment-setup.md:55`: remove the `streamlit[pdf]` bullet.
- Docs: `wiki/accessibility-wcag.md:49,228-237`: the viewer is now native;
  "Fix lives in streamlit-pdf" becomes this element. Optional: update the
  agent-interface spec lines 969/1488. Leave historical specs otherwise.
- Not touched: `metrics_util` attribution (generic), page profile (no element
  lists), the agent protocol/MCP text (no pdf mention), `Block.tsx`, render-tree.

---

## 4. Proposed Python implementation (`lib/streamlit/elements/pdf.py`)

```python
from __future__ import annotations

import io
from pathlib import Path
from typing import TYPE_CHECKING, Final, TypeAlias, cast

from streamlit import runtime, url_util
from streamlit.elements.lib import agent_spec
from streamlit.elements.lib.layout_utils import LayoutConfig, validate_height
from streamlit.elements.lib.utils import (
    compute_and_register_element_id,
    normalize_alt,
    to_key,
)
from streamlit.errors import (
    StreamlitAPIException,
    StreamlitInvalidParameterTypeError,
    StreamlitMissingRequiredParameterError,
)
from streamlit.proto.Pdf_pb2 import Pdf as PdfProto
from streamlit.runtime import caching
from streamlit.runtime.metrics_util import gather_metrics

if TYPE_CHECKING:
    from streamlit.delta_generator import DeltaGenerator
    from streamlit.elements.lib.layout_utils import HeightWithoutContent

PdfData: TypeAlias = str | Path | bytes | io.BytesIO

_PDF_MIMETYPE: Final = "application/pdf"


class PdfMixin:
    @gather_metrics("pdf")
    def pdf(
        self,
        data: PdfData,
        *,
        height: HeightWithoutContent = 500,
        key: str | None = None,
        alt: str | None = None,
    ) -> DeltaGenerator:
        """Display a PDF viewer. (docstring as today, minus the Important block)"""
        if data is None:
            raise StreamlitMissingRequiredParameterError(
                "data",
                detail=(
                    "Please provide a valid PDF file path, URL, bytes data, "
                    "or file-like object."
                ),
            )
        normalized_alt = normalize_alt(alt)
        validate_height(height, allow_content=False)
        user_key = to_key(key)

        pdf_proto = PdfProto()
        pdf_proto.url = _marshall_pdf_url(data, self.dg._get_delta_path_str())
        if normalized_alt is not None:
            pdf_proto.alt = normalized_alt
        # A key gives the viewer the `st-key-<key>` CSS class and a stable
        # identity, and registers the key for duplicate detection. Unkeyed
        # viewers are positional, like other display elements.
        if user_key is not None:
            pdf_proto.id = compute_and_register_element_id(
                "pdf", user_key=user_key, key_as_main_identity=True, dg=None
            )

        return self.dg._enqueue(
            "pdf",
            pdf_proto,
            layout_config=LayoutConfig(width="stretch", height=height),
            agent_props=agent_spec.element(
                "pdf",
                key=pdf_proto.id or None,
                # An http(s) URL the client can fetch, or the registered media URL.
                url=pdf_proto.url or None,
                alt=pdf_proto.alt or None,
            ),
        )

    @property
    def dg(self) -> DeltaGenerator:
        """The associated DeltaGenerator."""
        return cast("DeltaGenerator", self)


def _marshall_pdf_url(data: PdfData, coordinates: str) -> str:
    """Return the URL the viewer loads ``data`` from.

    http(s) URLs pass through; everything else is read as bytes and registered
    with the media file manager. Returns "" in bare execution.
    """
    pdf_bytes: bytes
    if isinstance(data, (str, Path)):
        data_str = str(data).strip()
        if url_util.is_url(data_str, allowed_schemas=("http", "https")):
            return data_str
        try:
            with open(data_str, "rb") as file:
                pdf_bytes = file.read()
        except (FileNotFoundError, PermissionError) as e:
            raise StreamlitAPIException(
                f"Unable to read file '{data_str}': {e}",
                error_id="pdf-unable-to-read-file",
            ) from e
    elif isinstance(data, bytes):
        pdf_bytes = data
    elif hasattr(data, "read") and hasattr(data, "getvalue"):
        pdf_bytes = data.getvalue()
    elif hasattr(data, "read"):
        pdf_bytes = data.read()
    else:
        raise StreamlitInvalidParameterTypeError(
            "data",
            type(data).__name__,
            ["str", "Path", "bytes", "file-like object"],
            detail="A str can be a file path or a URL.",
        )

    if not runtime.exists():
        # Bare execution has no MediaFileManager.
        return ""
    url = runtime.get_instance().media_file_mgr.add(pdf_bytes, _PDF_MIMETYPE, coordinates)
    caching.save_media_data(pdf_bytes, _PDF_MIMETYPE, coordinates)
    return url
```

Remove `_get_pdf_component`, `_call_pdf_component`, `_show_pdf_warning`, and the
`pdf-component-not-installed` error (no other references; `errors_test.py`'s
inventory only requires `error_id` on remaining sites).

---

## 5. Files to create / modify

### Create
| File | Reason |
| --- | --- |
| `proto/streamlit/proto/Pdf.proto` | New element proto (3.1) |
| `frontend/lib/src/components/elements/Pdf/Pdf.tsx` | Entry: URL resolution, credentials, alt, zoom-per-document state, worker setup |
| `frontend/lib/src/components/elements/Pdf/PdfDocumentView.tsx` | Ported viewer: hover/zoom controls, loading/error, react-pdf + virtualization |
| `frontend/lib/src/components/elements/Pdf/pdfjsAssets.ts` | Worker `?url` import + lazily derived cMap/standard-font URLs |
| `frontend/lib/src/components/elements/Pdf/getPdfLoadErrorMessage.ts` | Pure error → message mapping |
| `frontend/lib/src/components/elements/Pdf/styled-components.ts` | Emotion styles with theme tokens |
| `frontend/lib/src/components/elements/Pdf/Pdf.test.tsx`, `getPdfLoadErrorMessage.test.ts` | Vitest |
| `frontend/app/vite-plugins/pdfjsAssets.ts` + `pdfjsAssets.test.ts` | Build-only copy of cmaps/standard_fonts + worker file-name helper (3.7) |
| `e2e_playwright/st_pdf.py`, `e2e_playwright/st_pdf_test.py` | Native E2E (section 7) |

### Modify
| File | Change | Shared-code justification |
| --- | --- | --- |
| `proto/streamlit/proto/Element.proto` | import + `Pdf pdf = 68;` | Registration point |
| `lib/streamlit/elements/pdf.py` | Native marshalling (section 4) | Element module |
| `lib/streamlit/testing/v1/element_tree.py`, `app_test.py` | `Pdf` node + `pdf` queries | AppTest registration |
| `lib/streamlit/runtime/metrics_util.py` | drop `streamlit_pdf` prefix | Stale list entry |
| `lib/pyproject.toml`, `pyproject.toml`, `uv.lock` | empty `pdf` extra, dev group, relock | Packaging |
| `frontend/lib/package.json`, `frontend/yarn.lock` | 3 deps | — |
| `frontend/lib/src/components/core/Block/ElementNodeRenderer.tsx` (+ `.test.tsx`) | lazy import + case (wiring only) | Registration point |
| `frontend/app/vite.config.ts` | add plugin + one `assetFileNames` branch for the worker | Build config must ship pdf.js runtime data; no element code in it |
| `frontend/lib/src/components/widgets/CustomComponent/ComponentInstance.tsx` | comment only | Stale comment |
| `Makefile` (`update-notices`), `scripts/append_license.sh`, `NOTICES` | data-file licenses + regenerated notices | Compliance |
| `.github/dependabot.yml` | react-pdf/pdfjs-dist rules | Keep versions in lockstep |
| `lib/tests/streamlit/elements/pdf_test.py` | rewrite | — |
| `lib/tests/streamlit/elements/lib/agent_spec_coverage_test.py` | `_NOT_DESCRIBED` / `_DERIVED_PROPS` | — |
| `lib/tests/streamlit/testing/proto_variant_parse_test.py`, `imported_v2_component_test.py`, `element_tree_test.py` | override removal / test removal / Pdf node tests | — |
| `e2e_playwright/mega_tester_app_test.py:427-433` | accept native and old DOM (see 7.3) | External test runs against older versions too |
| `e2e_playwright/custom_components/components-e2e-requirements.txt` | drop streamlit-pdf | — |
| `lib/streamlit/.agents/skills/developing-with-streamlit/references/media-display.md`, `environment-setup.md` | remove install requirement | Bundled skill |
| `wiki/accessibility-wcag.md` | native viewer | Docs accuracy |

### Delete
`e2e_playwright/custom_components/pdf_component.py`, `pdf_component_test.py`, and
`e2e_playwright/__snapshots__/linux/pdf_component_test/` (36 PNGs). The native
E2E test replaces them.

---

## 6. Ordered implementation steps

1. Proto: add `Pdf.proto` and the `Element.proto` entry; regenerate Python and
   frontend protos (section 2); check `uv run python -c "import streamlit"`.
2. Backend: rewrite `pdf.py` (section 4); update the docstring.
3. Python tests: rewrite `pdf_test.py`; update the agent coverage tables,
   `proto_variant_parse_test.py`, and `imported_v2_component_test.py`; run
   `uv run pytest lib/tests/streamlit/elements/pdf_test.py lib/tests/streamlit/elements/lib/agent_spec_coverage_test.py lib/tests/streamlit/testing/proto_variant_parse_test.py lib/tests/streamlit/runtime/caching/`.
4. AppTest node + `element_tree_test.py` cases.
5. Packaging: `lib/pyproject.toml`, root `pyproject.toml`, `uv lock`,
   `metrics_util.py`, `components-e2e-requirements.txt`.
6. Frontend deps: in `frontend/lib`, `yarn add react-pdf@^10.5.0 @tanstack/react-virtual`
   and `yarn add --exact pdfjs-dist@5.4.296`; confirm a single copy with
   `yarn why pdfjs-dist`.
7. Vite: `frontend/app/vite-plugins/pdfjsAssets.ts` + test; register it in
   `vite.config.ts` and add the `assetFileNames` worker branch.
8. Frontend element: `pdfjsAssets.ts`, `getPdfLoadErrorMessage.ts`,
   `styled-components.ts`, `PdfDocumentView.tsx`, `Pdf.tsx`; wire
   `ElementNodeRenderer.tsx` and its test mock; update the
   `ComponentInstance.tsx` comment.
9. Vitest: `Pdf.test.tsx`, `getPdfLoadErrorMessage.test.ts`, the
   ElementNodeRenderer case, and the plugin test.
10. Build check: `make frontend-fast`. In `frontend/app/build/` confirm
    `static/pdfjs-5.4.296/{build/pdf.worker.min.*.js,cmaps/*.bcmap,standard_fonts/*}`
    exist, and that the Vite manifest's eager import closure of `index.html`
    does not include the `Pdf` chunk or pdf.js. Also run `make frontend` once:
    the `@streamlit/lib` library build must still succeed.
11. E2E: write `st_pdf.py`/`st_pdf_test.py`, delete the custom-component PDF
    test and snapshots, update `mega_tester_app_test.py`; run
    `make run-e2e-test st_pdf_test.py`.
12. Licenses/notices: `append_license.sh` name argument, `update-notices`
    additions, `make update-notices`, `./scripts/audit_frontend_licenses.py`,
    dependabot rules.
13. Docs/skills: embedded skill references, `wiki/accessibility-wcag.md`.
14. Manual QA (section 8), then `make protobuf && make autofix`, `make check`,
    plus the targets `make check` skips: `make frontend-knip` (dependency
    changes), hand-run mypy on the new E2E test (`MYPYPATH=lib`), and
    `uv run ruff format --check .`.

---

## 7. Test strategy

### 7.1 Python unit tests (`lib/tests/streamlit/elements/pdf_test.py`)

Use `DeltaGeneratorTestCase` (needs the mocked runtime and media storage;
pattern: `audio_test.py:50-56` with `_calculate_file_id(data, "application/pdf")`
and `self.media_file_storage.get_file`). Cases (parametrize where inputs vary):

- http/https URL passthrough, whitespace stripped, no media file added; `ftp://`
  and `data:` strings raise `pdf-unable-to-read-file`.
- bytes, `BytesIO` (positioned mid-buffer: still the whole content), object with
  only `read()` (reads from the current position), `UploadedFile`-like object,
  `Path`, `str` path → `url` starts with `MEDIA_ENDPOINT`; stored mimetype
  `application/pdf`; stored bytes equal the input.
- Missing file and `PermissionError` → `StreamlitAPIException` with
  `error_id == "pdf-unable-to-read-file"` and the exact message prefix.
- `None` → `StreamlitMissingRequiredParameterError`; `123` →
  `StreamlitInvalidParameterTypeError`.
- Height: default `pixel_height == 500`; `600`; `"stretch"` → `use_stretch`;
  invalid values raise "Invalid height"; width config is stretch.
- `alt`: set and stripped; blank/omitted → `HasField("alt")` is false; plain-text
  adversarial string preserved.
- `key`: `id` ends with `-my_key`; no key → `id == ""`; duplicate key →
  `StreamlitDuplicateElementKey`; key shared with `st.text_input` → same error;
  int key works; two identical unkeyed calls do **not** raise (negative).
- Returns a `DeltaGenerator`.
- Bare execution (`patch("streamlit.runtime.exists", return_value=False)`) →
  `url == ""`, no error.
- `caching.save_media_data` is called with `application/pdf` inside
  `@st.cache_data`; generic replay is already covered by
  `cache_data_api_test.py::test_works_with_element_replay` via `element_mocks`.
- Agent props: with `agent_spec.register_agent_session` (follow an existing test
  of `agent_spec`), the description is `{"type": "pdf", "props": {"url": …, "alt": …}}`
  and has no `support`.

Typing test `lib/tests/streamlit/typing/pdf_types.py`: unchanged (already
asserts `DeltaGenerator`).

AppTest (`element_tree_test.py`): `at.pdf[0].url`/`.value`, `.alt` (None when
blank), `.key`, `at.get("pdf")`, repr starts with `Pdf(`.

### 7.2 Frontend unit tests (`Pdf.test.tsx`)

Mock `react-pdf` (a `Document` that calls `onLoadSuccess({ numPages })` or
`onLoadError(new Error(msg))`, and records `file`/`options` props; a `Page` that
calls `onLoadSuccess({ width, height })`; `pdfjs.GlobalWorkerOptions`) and
`@tanstack/react-virtual` (fixed virtual items), as streamlit-pdf's tests did.
Use `mockEndpoints` from `~lib/mocks/mocks`.

- Loading text is shown, then pages render; loading is gone after success.
- `Document.file` equals `buildMediaURL(element.url)`; with
  `StreamlitConfig.DOWNLOAD_ASSETS_BASE_URL` set it equals `buildDownloadUrl(...)`;
  options carry `cMapUrl`/`standardFontDataUrl` ending in `/cmaps/` and
  `/standard_fonts/`, `cMapPacked: true`, `isEvalSupported: false`, and
  `withCredentials` per cross-origin mode.
- `alt` → `role="region"` + accessible name; blank/absent → no role and no
  `aria-label`.
- `it.each` over error messages → titles and help texts; `sendClientErrorToHost`
  is called once; zoom controls are absent in the error state.
- Zoom: controls hidden before hover and visible after `userEvent.hover`;
  zoom in → `Page` receives `scale` 1.25; two zoom-outs → 0.5 and "Zoom out" is
  disabled while "Zoom in" stays enabled; fake timers hide the controls after 5s;
  a scroll event hides them.
- Rerender with a new URL: unkeyed → zoom resets to 1 and loading shows again;
  keyed (`element.id` set) → zoom kept, loading shows again.
- `getPdfLoadErrorMessage.test.ts`: each category plus the generic fallback.
- `ElementNodeRenderer.test.tsx`: the pdf case renders inside `ElementContainer`
  with `LARGE_ELEMENT`.
- `pdfjsAssets.test.ts` (app vite-plugins): emitted file names cover every file
  in `cmaps/` and `standard_fonts/` (including LICENSE files) under
  `static/pdfjs-<v>/`; the worker helper maps only `pdf.worker.min.mjs`; the
  installed `pdfjs-dist` version equals `react-pdf`'s `dependencies["pdfjs-dist"]`
  (guards the worker/API version mismatch).

### 7.3 E2E (`e2e_playwright/st_pdf.py` + `st_pdf_test.py`)

Asset: the existing, unused `e2e_playwright/static/sample.pdf` (1 page,
embedded subset fonts, so rendering is deterministic). App (one script):

```python
SAMPLE = Path(__file__).parent / "static" / "sample.pdf"
pdf_bytes = SAMPLE.read_bytes()

st.pdf(SAMPLE, height=400, key="pdf_path", alt="Sample PDF document")
st.pdf(pdf_bytes, height=250, key="pdf_bytes")
st.pdf(io.BytesIO(pdf_bytes), height=250, key="pdf_bytesio")
st.pdf(b"This is not a valid PDF file", height=200, key="pdf_invalid")
with st.container(height=450, key="stretch_parent"):
    st.pdf(pdf_bytes, height="stretch", key="pdf_stretch")
with st.expander("Collapsed PDF"):
    st.pdf(pdf_bytes, height=250, key="pdf_in_expander")
st.pdf(_cmap_pdf_bytes(), height=200, key="pdf_cmap")  # see below
```

Tests (aggregated; one themed snapshot; locate each viewer with
`get_element_by_key`):

1. `test_pdf_renders_document(themed_app, assert_snapshot)`:
   - `pdf_path`: `stPdfLoading` hidden, `[data-page-number="1"] canvas` visible,
     no "Loading page" text, accessible name "Sample PDF document" with role
     `region`; `reset_hovering`, then `assert_snapshot(viewer, name="st_pdf-default")`.
   - Container has class `st-key-pdf_path`.
   - Negative: `pdf_bytes` has no `role`/`aria-label`.
2. `test_pdf_inputs_and_errors(app)`: the `pdf_bytes` and `pdf_bytesio` canvases
   render; `pdf_invalid` shows "Invalid PDF file" and no zoom controls.
3. `test_pdf_heights(app)`: `pdf_bytes` bounding box height ≈ 250; `pdf_stretch`
   fills `stretch_parent` (within the container's padding), with internal
   scrolling rather than the parent scrolling.
4. `test_pdf_zoom_controls(app)`: controls not visible before hover (negative);
   hover shows them; "Zoom in" makes the page canvas wider; two "Zoom out"
   clicks disable "Zoom out".
5. `test_pdf_in_collapsed_expander(app)`: open the expander, then the canvas is
   visible (regression for #12859).
6. `test_pdf_assets_load(page, app_base_url)`: register `page.on("console")`
   and `page.on("response")` before `page.goto(app_base_url)`:
   - The worker response URL ends in `.js`, returns 200, and has a
     `javascript` content type.
   - A `cmaps/*.bcmap` response returns 200 (for `pdf_cmap`).
   - No console message contains "fake worker".
   `_cmap_pdf_bytes()` builds a tiny PDF in the app script with a non-embedded
   Type0 font using a predefined CMap (e.g. `/Encoding /UniJIS-UCS2-H`, Adobe-Japan1
   CIDFont), with computed xref offsets. Only the bcmap fetch is asserted (no
   snapshot, since glyphs depend on system fonts). If this proves brittle, drop
   it and rely on the plugin unit test and manual QA.

Snapshot hygiene: one themed snapshot only (light/dark × 3 browsers); variants
are bbox/attribute checks. Ignore missing-snapshot errors locally and use the
`update-snapshots` label on the PR.

`mega_tester_app_test.py:427-433` (external test; runs against older Streamlit
versions too): accept both DOMs, e.g.
`app_target.get_by_test_id("stPdf").or_(app_target.get_by_test_id("pdf-container")).first`
and the same for `stPdfLoading`/`pdf-loading`. `[data-index="0"]` stays valid.
Consider toggling "Show PDF" in an external scenario so the worker and assets
are exercised on SiS/hosted targets (run the `assessing-external-test-risk`
skill).

---

## 8. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Worker/API version mismatch if `pdfjs-dist` drifts from react-pdf's pin | Exact pin, plugin test asserting equality, dependabot rules, `yarn why pdfjs-dist` |
| Worker served with a non-JS MIME type on some hosts (#12387 class) | Emit it as `.js` (3.7); E2E content-type check |
| pdf.js data dirs missing or at a wrong path (SPA fallback serves `index.html` with 200, so pdf.js would get HTML) | Plugin unit test, build-output check (step 10), E2E bcmap response check |
| Hosts that set `DOWNLOAD_ASSETS_BASE_URL` / `BACKEND_BASE_URL` (SiS, embedded) fetch differently than before | Keep the `DOWNLOAD_ASSETS_BASE_URL` branch (3.4); otherwise behave like `<audio crossOrigin>`; verify via an external mega-tester run with PDF enabled |
| CSP: a cross-origin worker URL (public-path override on a CDN) makes pdf.js wrap it in a `blob:` worker; Worker creation failure falls back to a main-thread "fake worker" | Same-origin by default; `isEvalSupported: false` removes any `unsafe-eval` dependence; note in PR |
| Wheel +~1.9 MB | Accepted trade-off (3.6); the PR preview size check will comment (it doesn't fail) |
| Browser support: the pdfjs-dist 5 modern build needs `Promise.withResolvers` (Safari 17.4+, Chrome 119+, Firefox 121+) | Same build streamlit-pdf used, so no change |
| Dev server: Vite `optimizeDeps` pre-bundling of `pdfjs-dist` misbehaves | Verify with `make debug`; if needed, add `optimizeDeps.exclude: ["pdfjs-dist"]` |
| Hidden containers (collapsed expander, inactive tab) measure 0 | Keep the `ResizeObserver`; E2E test 5 |
| `height="stretch"` outside a fixed-height parent renders every page (no virtualization benefit) | Same as today; follow-up: use the window as scroll element |
| StrictMode double effects | react-pdf handles them; every listener/timer/observer cleans up |
| Print shows only the visible part of the scroll box | Same as today |
| NOTICES differs across OS because of `@napi-rs/canvas` platform packages | Regenerate on Linux or confirm the plugin lists lockfile entries deterministically |
| Unrelated suites that ran because `streamlit-pdf` was installed | `imported_v2_component_test` cleanup (3.9); dev env relocked |

---

## 9. Manual QA checklist

- `make debug` app with every input type, `alt`, key, columns, a collapsed
  expander, tabs, a fixed-height container + stretch, `st.cache_data`, a
  fragment, the sidebar, and a dialog; dark theme.
- Built frontend (`make frontend-fast`, then
  `uv run streamlit run app.py --global.developmentMode=false --server.baseUrlPath=foo`):
  - The worker and cmaps resolve under `/foo/`.
  - The MPA page URL `/foo/page2` works.
  - Network tab: the `Pdf` chunk and the worker load only when a PDF is shown.
- A CJK PDF without embedded fonts renders text (cmaps).
- Agent API: `--server.enableAgentApi=true`, then `POST {}` to
  `/_stcore/agent/interact` shows `type: "pdf"` with `url`/`alt`/`key`.
- Wheel: `make package`, then check that `METADATA` still has
  `Provides-Extra: pdf` and `static/pdfjs-*/` is in the wheel; check the size delta.

---

## 10. Follow-ups (out of scope)

- Focusable scroll area (`tabIndex=0`) for keyboard scrolling (WCAG 2.1.1 gap
  noted in `wiki/accessibility-wcag.md`); re-show zoom controls on mouse move
  after a scroll.
- Feature requests that are now easier natively: download #12363, copy text
  #12364 (text layer), default zoom #12365, find #13475, rotate #12856, highlight
  #12876; fullscreen via the shared toolbar.
- Ship pdf.js `wasm/` (JPEG 2000) and `iccs/`.
- Deprecate or archive `streamlit/streamlit-pdf` and update the docs site page
  (it says the extra is required).
