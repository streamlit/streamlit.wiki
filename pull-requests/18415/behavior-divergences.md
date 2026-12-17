# Native st.pdf: divergences from the streamlit-pdf component

Requirement: "the command should still behave and work as is (nothing should break)".
No spec exists; the baseline is `streamlit==1.68.0` + `streamlit-pdf==2.1.0`.

## Unchanged (verified by unit, E2E, and QA runs)

- Signature, validation order, exception types, messages, and `error_id`s.
- Input types: http(s) URL, `Path`, str path, bytes, `BytesIO`/`UploadedFile`
  (whole buffer), `open(..., "rb")` (from the current position). Relative
  static URLs and `data:` URIs still raise `pdf-unable-to-read-file`.
- `key`: `st-key-<key>` class, duplicate-key errors (also against widgets).
- `alt`: `role="region"` + `aria-label` only when non-blank.
- `height`: px default 500, `"stretch"`.
- Viewer UX: loading state, per-page placeholders, error titles/help texts
  (verbatim), virtualization, zoom 0.5–3.0 in 0.25 steps, hover controls that
  hide on scroll and after 5 s.
- `pip install streamlit[pdf]` still resolves (the extra is kept, empty).

## Deliberate changes

| Before | Now |
| --- | --- |
| Raised `pdf-component-not-installed` without `streamlit-pdf` | Always works |
| Returned `None` at runtime | Returns the `DeltaGenerator`, as annotated |
| Two identical unkeyed calls raised a duplicate-ID error | No error (positional, like other elements) |
| Inside `st.cache_data`: cached-widget warning, no media replay | Replays like `st.image` / `st.audio` |
| Empty `st.session_state[key]` for keyed PDFs | Absent |
| Bare execution raised while importing the component | Sends an empty URL, no error |
| Media coordinates from `st._main` | From the element's own position |
| `height`/`alt` changes remounted an unkeyed viewer | Only a new document resets it |
| `height="stretch"` in a fixed-height parent: parent scrolled | Viewer fills the parent and scrolls itself |
| Agent API: `components.v2.component` | `type: "pdf"` with `url`, `alt`, `key` |
| AppTest: `bidi_component` | Typed `at.pdf` node |
| `PdfData` typing rejected `open(..., "rb")` files | Accepted (runtime already did) |
| Pages 24 px apart (margin counted twice) | 12 px, as the CSS intended |
| Clicked zoom button kept the controls visible (`:focus-within`) | Only keyboard focus does |
| Cancelling an encrypted PDF's password prompt reopened it endlessly | Shows a "Password-protected PDF" error state |
| Spinner: 32 px primary-color ring | Shared Streamlit spinner |
| Button titles "Zoom In"/"Zoom Out" | "Zoom in"/"Zoom out" (also the aria-labels) |
| Internal test IDs `pdf-container`, … (inside a shadow root) | `stPdf`, `stPdfContent`, `stPdfLoading`, `stPdfError` |
| Wheel without pdf.js | +~1.9 MB (worker, CMaps, standard fonts) |

## Known gaps kept as they were (follow-ups)

- Hidden zoom controls don't come back on mouse move after a scroll/timeout
  hid them (Chromium fires synthetic mouse moves after scrolls, so a naive fix
  would undo hide-on-scroll).
- At 50 % / 300 % the focused zoom button becomes disabled and focus drops.
- Error categorization is keyword-based: a 404 URL containing "load" shows the
  network error; the CORS title never matches pdf.js messages.
- Zoomed-in pages wider than the viewer have a left margin but no right one.
