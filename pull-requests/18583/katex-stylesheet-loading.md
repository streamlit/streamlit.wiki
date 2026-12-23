# KaTeX stylesheet loading

A local production build at `9b7fe4ef72` loaded 27,389 bytes of initial CSS on a page without math. The same page loaded 1,069 bytes after the change. The gzip sizes were 7,593 and 308 bytes. The time from the first request to display math to visible formulas was 95 ms before the change and 98 ms after it. [KaTeX stylesheet change](https://github.com/streamlit/streamlit/pull/18583)

## History

- The heading split moved the static stylesheet import into the heading component. [Heading split](https://github.com/streamlit/streamlit/pull/6606)
- The Markdown plugin change deferred the math renderer and kept the static stylesheet import. [Lazy Markdown plugins](https://github.com/streamlit/streamlit/pull/13099)
- The shared Markdown plugin cache handles concurrent requests and keeps a fallback when an import fails. KaTeX uses this cache for the renderer and stylesheet. [Shared plugin cache](https://github.com/streamlit/streamlit/pull/13152)
- The production build still includes the same 19 KaTeX WOFF2 fonts. [KaTeX update and font packaging](https://github.com/streamlit/streamlit/pull/16832)

## Browser checks

- Chromium and WebKit displayed formulas in headings, Markdown, widget labels, and `st.latex` on the first load.
- Formulas waited for a delayed stylesheet. A failed stylesheet request showed the formula source.
- The stylesheet and fonts loaded under a Streamlit URL prefix and from a separate asset origin.
