# Exception optimization P1.2: app-global page URL uniqueness

## Queue row

- Rank 7, score 71, ID **P1.2**, status `In progress` (claimed 2026-10-26)
- Gate: None
- Expected effect: **faster correction after the first failure**. This
  changes the message and docs only. It will not remove first occurrences.
- Telemetry: `StreamlitAPIException:navigation-duplicate-url-pathname`,
  0.01243% on 1.65 + 1.66, 100% `navigation`.

## Current behavior (origin/develop 1b89e1f30d)

`commands/navigation.py::_navigation` builds `pagehash_to_pageinfo` and
raises on the first repeated `page._script_hash`:

```
Multiple Pages specified with URL pathname {page.url_path}. URL pathnames
must be unique. The url pathname may be inferred from the filename, callable
name, or title.
```

Root causes of a slow fix:

1. Only the second page is known at raise time. The message names neither
   page, so the user has to work out which two pages collide.
2. It does not say that uniqueness is app-wide across sections, hidden pages,
   and external URLs. The likely top cause is the same filename in different
   section folders (`admin/settings.py`, `user/settings.py`).
3. `Page._script_hash` hashes `_url_path`, but the `url_path` property
   returns `""` for the default page. When the second colliding page is the
   default page (`default=True` on a later page), the message prints an
   empty pathname: `URL pathname .`
4. A default page is served at `/`, yet it still reserves its inferred or
   declared pathname. Nothing explains this when it causes a collision.

## Smallest implementation

- Track `script_hash -> (section_header, page)` while building the registry
  so the first page is available when the second collides.
- New private helper `_describe_page_for_duplicate_url_error(page, section,
  main_script_parent)` that returns the page source plus context:
  - file page: path relative to the entrypoint directory when possible
  - callable page: `` callable `name` `` (title fallback for nameless callables)
  - external page: `` external URL `https://...` ``
  - context suffix: section name, `hidden`, `default page`
- Message (same `StreamlitAPIException`, same `error_id`):

  ```
  Two pages resolve to the URL pathname `/settings`: `admin/settings.py`
  (section "Admin") and `user/settings.py` (section "User"). Each page
  passed to `st.navigation` needs a unique
  URL pathname, including pages in different sections, hidden pages, and
  external URL pages. Streamlit infers the pathname from the filename,
  callable name, or the title of an external URL page. Set a unique
  `url_path` in `st.Page` for one of these pages.
  ```

  If either page is the default page, add: "The default page is served at the
  app root, but it still reserves this pathname."
- Use `page._url_path` (the hashed value) for the displayed pathname.

## Files

- `lib/streamlit/commands/navigation.py`: helper, tracking dict, message,
  `pages` docstring sentence on app-wide uniqueness with the folder example.
- `lib/streamlit/navigation/page.py`: `url_path` docstring (parameter and
  attribute) states app-wide uniqueness; default-page sentence says the
  pathname still counts toward uniqueness.
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/multipage-apps.md`:
  short "Unique page URLs" note under the navigation example.
- `lib/tests/streamlit/commands/navigation_test.py`: regression tests.

## Regression-first sequence

1. Add failing tests:
   - cross-section same filename names both relative paths and both sections
   - hidden page plus callable names the callable and marks the page hidden
   - later `default=True` page colliding with an earlier `url_path` shows
     `/home` (not an empty pathname) and the default-page sentence
   - external + internal collision names the external URL
   - `error_id == "navigation-duplicate-url-pathname"` stays stable
2. Update the two existing `match=` assertions.
3. Implement, then rerun.

## Compatibility

- Still `StreamlitAPIException` with the same `error_id`. No new type, no
  builtin semantics involved.
- `isinstance`/catch behavior unchanged. Public imports unchanged.

## Telemetry

- Before/after label: `StreamlitAPIException:navigation-duplicate-url-pathname`
  (unchanged). Paths, titles, callable names, and URLs appear only in the
  displayed message, never in `error_id`.

## Must remain fail-fast

- Duplicate pathnames keep raising. No auto-suffixing or silent override.
- Default-page reservation behavior unchanged (the page hash still uses the
  inferred/declared pathname).

## Out of scope

- P0.3 container command suggestions, page-not-found guidance, nested paths.
- Changing whether a default page reserves its inferred pathname.
- E2E (message/doc/skill-only change).

## Size

Estimated ~150–220 changed lines. Far below the 800-line split point.

## Verification

```bash
uv run pytest lib/tests/streamlit/commands/navigation_test.py lib/tests/streamlit/navigation/page_test.py
uv run pytest lib/tests/streamlit/errors_test.py
uv run streamlit docs st.navigation   # if available
make check
```
