# Exception optimization P0.2 implementation plan

- **Queue rank / score:** 2 / 85
- **ID:** P0.2
- **Status at plan time:** In progress
- **Gate:** None
- **Expected effect category:** Direct reduction or recovery (`TypeError:use_column_width` → app continues)

## Current behavior and root cause

On `origin/develop`, `st.image` has no `use_column_width` parameter. Calls
such as `st.image(img, use_column_width=True)` raise:

```text
TypeError: ImageMixin.image() got an unexpected keyword argument 'use_column_width'
```

Telemetry labels this `TypeError:use_column_width` (0.07644% of apps on 1.63).
The keyword was removed in 1.61 (#15786) after a deprecation that *mapped*
values onto `width` (`True`/`"always"` → `"stretch"`, `False`/`"auto"`/`"never"`
→ `"content"`). Legacy apps still pass the keyword and crash.

Verified: the only remaining reference is a negative typing assertion in
`lib/tests/streamlit/typing/image_types.py`. No open Streamlit PR mentions
queue ID P0.2.

## Smallest implementation

Reintroduce `use_column_width` as a **keyword-only, ignored** compatibility
input on `ImageMixin.image`.

1. Accept historical values (`bool`, `"auto"` / `"always"` / `"never"`, `None`).
2. When the value is not `None`, always emit `show_deprecation_warning` via
   `make_deprecated_name_warning`, stating that the parameter has **no
   effect** and callers must use `width="stretch"`, `width="content"`, or
   pixels. Removal date: `2026-12-31`. Match `use_container_width` on the
   same function with `show_in_browser=False`.
3. Do **not** map the old values onto `width`. `width` and the existing
   `use_container_width` translation remain authoritative.
4. Do **not** restore mutual exclusivity with `use_container_width`.
5. Keep it keyword-only so positional `clamp` / `channels` / `output_format`
   stay stable (the old positional slot would reshuffle those parameters).
6. Do **not** add the parameter to the public docstring, examples, e2e apps,
   or embedded skills.

## Exact files and tests

- `lib/streamlit/elements/image.py` — keyword + warning; no docstring section
- `lib/tests/streamlit/elements/image_test.py` — regression and authority tests
- `lib/tests/streamlit/typing/image_types.py` — accept historical values;
  keep an unknown-kwarg negative assertion

No proto, frontend, skill, public-doc, or E2E changes.

## Regression-first sequence

1. Add tests that currently fail:
   - `st.image(..., use_column_width=True)` does not raise `TypeError`
   - warning is always emitted for non-`None` historical values
   - default/`width=`/`use_container_width=` layout is unchanged
   - unknown other kwargs still raise `TypeError`
2. Add the keyword-only parameter and warning.
3. Update typing tests so the compatibility keyword type-checks.

## Exception compatibility

- Stop raising builtin `TypeError` for this one keyword name (the measured
  failure). Callers catching `TypeError` for this kwarg will no longer see it.
- Preserve `TypeError` for any other unexpected keyword.
- Do not introduce a `StreamlitAPIException` or `error_id`.
- No `AttributeError` / `KeyError` / `isinstance` / public-import impact.
- `hasattr` is unrelated.

## Telemetry labels

- **Before:** `TypeError:use_column_width`
- **After:** no exception label for this call path. The image command still
  records normally via `gather_metrics("image")`.
- Do not add suffixes, values, paths, or a new `error_id`. Do not put the
  passed `use_column_width` value into telemetry.

## What must remain fail-fast

- Invalid `width` values still raise.
- `use_container_width` still overrides `width` when provided.
- Other unexpected keywords still raise `TypeError`.
- Media/file failures, invalid images, and `link` multi-image errors unchanged.

## What this PR must not include

- Restoring the old True→stretch / False→content mapping
- Mutual-exclusivity errors with `use_container_width`
- Docstring, example, skill, or e2e coverage of `use_column_width`
- P3.6 missing-image placeholder (product-gated)
- P0.5a/P0.5b media-error telemetry
- Re-adding `use_column_width` as a positional parameter

## Estimated LOC

~80–140 (small production change + unit/typing tests). Queue estimate
120–220. Split point ~800; hard cap 1,000. No split expected.

## Targeted verification

```bash
uv run pytest lib/tests/streamlit/elements/image_test.py \
  lib/tests/streamlit/typing/image_types.py
uv run streamlit docs st.image
make check
```

No E2E (not a visible fallback; message/compatibility only).
