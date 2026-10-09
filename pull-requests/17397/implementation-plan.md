# `st.pagination` `on_change="ignore"` implementation plan

Stay on branch `lukasmasuch/hklr0`. Do not create or switch branches.

One widget: `st.pagination`. Closest sibling for click-commit, docstring, and e2e is `st.radio` (`lib/streamlit/elements/widgets/radio.py`, `frontend/lib/src/components/widgets/Radio/Radio.tsx`, `e2e_playwright/st_radio.py` / `st_radio_test.py`). Copy test strength from `NumberInputOnChangeModeTest` in `lib/tests/streamlit/elements/number_input_test.py` and the frontend suite in `frontend/lib/src/components/widgets/Radio/Radio.test.tsx` (`describe("on_change='ignore' mode")`).

`"ignore"` must not change **when** a commit happens. It only stops that commit from scheduling a rerun. The UI updates immediately. Python keeps the previous page until something else reruns. A bound query param updates at commit time even when `triggerRerun` is false (`WidgetStateManager.maybeSyncValueToUrl`).

| `on_change` | Rerun | Callback | `ignore_rerun` |
| --- | --- | --- | --- |
| `"rerun"` (new default) | Yes | No | false |
| `None` (legacy alias of `"rerun"`) | Yes | No | false |
| `"ignore"` | No | No | true |
| callable | Yes | Yes | false |

Today `pagination()` types `on_change` as `WidgetCallback | None = None`, and `_pagination` calls `validate_on_change_mode(..., supported_modes=())`, which rejects both mode strings. Callers who omit `on_change` already rerun with no callback. Changing the default to `"rerun"` keeps that behavior.

## 1. Files to change

### `proto/streamlit/proto/Pagination.proto`

After `optional string query_param_key = 9;` (line 28), replace `// next id: 10` with field 10 and bump the marker. Copy the comment from `NumberInput.proto` (`ignore_rerun = 26`) verbatim:

```protobuf
  optional string query_param_key = 9;

  // Set by on_change="ignore": do not schedule a rerun; buffer the value until
  // the next rerun. Bound widgets still update the URL when the value is
  // committed. Inside a form, this flag has no effect because the form batches
  // values until submit.
  bool ignore_rerun = 10;
  // next id: 11
}
```

### Generated protobuf (do not hand-edit)

Run `make protobuf` from the repo root. That regenerates:

- `lib/streamlit/proto/Pagination_pb2.py`
- `lib/streamlit/proto/Pagination_pb2.pyi`
- `frontend/protobuf/proto.js` (gitignored)
- `frontend/protobuf/proto.d.ts` (gitignored)

The frontend `Pagination` message must expose `ignoreRerun` before the TypeScript change. Do not edit those generated files by hand.

### `lib/streamlit/elements/widgets/pagination.py`

Import `OnChangeMode` from `streamlit.runtime.state` in the existing runtime import that already imports `validate_on_change_mode` (lines 37–43). Do not add a new helper.

```python
from streamlit.runtime.state import (
    BindOption,
    OnChangeMode,
    PersistStateOption,
    get_session_state,
    register_widget,
    validate_on_change_mode,
)
```

`WidgetCallback` can stay in the `TYPE_CHECKING` import.

Signatures on **both** `pagination` (line 82) and `_pagination` (line 249):

```python
on_change: WidgetCallback | OnChangeMode | None = "rerun",
```

`_pagination` currently has no default. Give it `"rerun"` as well. There are no overloads. Do not add any. Return type stays `int`.

Replace the body that starts at line 258 (`on_change = validate_on_change_mode(...)`). Do **not** assign the validator result back onto `on_change`. `validate_on_change_mode` returns `None` for `"ignore"` and `"rerun"`. Overwriting `on_change` before the `isinstance` check would leave `ignore_rerun` unset.

```python
key = to_key(key)
on_change_callback = validate_on_change_mode(
    on_change,
    supported_modes=("rerun", "ignore"),
)
```

Pass `on_change_callback` (not the raw argument) into the existing `check_widget_policies` call (line 297) and into `register_widget(..., on_change_handler=on_change_callback, ...)` (line 328). A callable still reaches `check_widget_policies`, so a callback inside `st.form` still raises `StreamlitInvalidFormCallbackError`. `"ignore"` and `"rerun"` normalize to `None`, so they are allowed in a form.

After `register_widget` returns, and before `self.dg._enqueue` (line 371):

```python
if isinstance(on_change, str) and on_change == "ignore":
    proto.ignore_rerun = True
```

Do **not** pass `ignore_rerun` (or `on_change`) into `compute_and_register_element_id` (lines 299–308). Toggling `"rerun"` / `"ignore"` must not change the element id or remount the widget. Leave the existing identity kwargs (`num_pages`, `default`, `max_visible_pages`, `width`) as they are.

Do not change `PaginationSerde`, `clearable=False`, or `value_type="int_value"`.

#### Docstring

Replace the current `on_change` parameter (lines 142–143) with the `st.radio` bullets, naming pagination commits (clicking a page button or the previous/next arrows):

```
        on_change : callable, "rerun", "ignore", or None
            How the pagination widget should respond to value changes. This
            controls whether or not Streamlit reruns the app when the user
            interacts with the pagination widget. ``on_change`` can be one of
            the following:

            - ``"rerun"`` (default): Streamlit will rerun the app when the
              user commits a new value (clicking a page button or the
              previous/next arrows).

            - ``"ignore"``: Streamlit will not rerun the app when the user
              commits a new value. The pagination widget still updates in the
              UI. The new value is available on the next rerun triggered by
              something else, such as another widget interaction. Ignored
              commits are held in the browser and are lost if the page is
              refreshed before that rerun, unless ``bind="query-params"``
              is set (see ``bind``). Inside ``st.form``, this has no
              effect: the form already defers all commits until submit.

            - A ``callable``: Streamlit will rerun the app and execute the
              ``callable`` as a callback function before the rest of the app.

            - ``None``: This is the same as ``on_change="rerun"``. This value
              exists for backwards compatibility and shouldn't be used.
```

Under the existing `bind` parameter (after the `persist_state` precedence sentence, before `Returns`), add this paragraph. Do not rewrite the rest of `bind`:

```
            When ``on_change="ignore"``, the URL is updated as soon as the
            value is committed (clicking a page button or the previous/next
            arrows). As with widgets inside a form, the URL can show a value
            that Python hasn't received yet. Python receives the new value on
            the next rerun, so a page load or share uses the updated URL
            value.
```

The docstring is already a raw `r"""` string. Keep it raw.

### `frontend/lib/src/components/widgets/Pagination/Pagination.tsx`

Change only `updateWidgetMgrState` (lines 228–238). Do not touch `handlePageClick`, `handlePrevClick`, `handleNextClick`, or `useBasicWidgetState`.

```ts
function updateWidgetMgrState(
  element: PaginationProto,
  widgetMgr: WidgetStateManager,
  valueWithSource: ValueWithSource<number>,
  fragmentId: string | undefined
): void {
  widgetMgr.setIntValue(element.id, valueWithSource.value, {
    formId: element.formId,
    fragmentId,
    fromUser: valueWithSource.fromUser,
    // on_change="ignore" buffers the value without scheduling a rerun.
    // WidgetStateManager ignores triggerRerun inside forms (the form owns
    // commit timing).
    ...(element.ignoreRerun ? { triggerRerun: false } : {}),
  })
}
```

When `ignoreRerun` is unset/false, the object passed to `setIntValue` stays `{ formId, fragmentId, fromUser }`. Existing navigation tests assert that exact object. The spread must not add `triggerRerun: false` on the default path.

Do not edit `WidgetStateManager`. It already ignores `triggerRerun` inside forms and still syncs bound query params when `fromUser` is true.

## 2. Commit paths

There is one setter: `widgetMgr.setIntValue` in `updateWidgetMgrState` (`Pagination.tsx` lines 234–238). Three user actions share it through `setValueWithSource({ fromUser: true })`:

| Action | Handler | Commits when | Value written |
| --- | --- | --- | --- |
| Page button | `handlePageClick` (lines 337–344), `onClick` at line 401 | `page` is in `[1, numPages]` and `page !== currentPage` | clicked page |
| Previous | `handlePrevClick` (lines 346–350), `onClick` at line 372 | `currentPage > 1` | `currentPage - 1` |
| Next | `handleNextClick` (lines 352–356), `onClick` at line 416 | `currentPage < numPages` | `currentPage + 1` |

No debounce. Enter and Space activate the same `<button onClick>`. There is no separate keydown commit.

These interactions do **not** commit today and must stay that way:

- Clicking the current page (`handlePageClick` returns early).
- Previous when `currentPage === 1` (button disabled).
- Next when `currentPage === numPages` (button disabled).
- Ellipsis (`StyledEllipsis`, `data-testid="stPaginationEllipsis"`). It is not a button.
- The mount write in `useBasicWidgetState` (`fromUser: false`). That write already does not schedule a rerun. `triggerRerun` omitted defaults to `fromUser`, so a false `fromUser` mount write is unchanged even if `ignoreRerun` later spreads `triggerRerun: false` onto it.

Do not add commit sites.

## 3. Bind: yes

`st.pagination` supports `bind="query-params"`. Python sets `proto.query_param_key` when `bind == "query-params"` and `key` is set (lines 321–322). The frontend already builds `queryParamBinding` with `valueType: "int_value"` and `clearable: false` (lines 267–274).

- URL updates on a user commit even when `triggerRerun` is false.
- The default page is omitted from the URL because `clearable` is false. `"ignore"` must not change that.
- Python still shows the previous page until the next rerun. A reload or share uses the updated URL.
- Inside `st.form`, `ignore_rerun` does not bypass form batching. The form still holds the value until submit. Bound URL sync on commit still happens.

Do not change `clearable` or the query-param binding object.

## 4. Test matrix

### Python — `lib/tests/streamlit/elements/pagination_test.py`

Add `PaginationOnChangeModeTest(DeltaGeneratorTestCase)` copied from `NumberInputOnChangeModeTest` (number_input_test.py lines 942–986). The file already imports `parameterized`, `MagicMock`, `patch`, and `StreamlitValueError`. Add `Any` to the typing import.

Read the proto with `self.get_delta_from_queue().new_element.pagination`.

`test_on_change_mode_sets_ignore_rerun_proto_field` via `@parameterized.expand`:

| name | `on_change` | `ignore_rerun` |
| --- | --- | --- |
| `"ignore"` | `"ignore"` | `True` |
| `"rerun"` | `"rerun"` | `False` |
| `"none"` | `None` | `False` |
| `"callback"` | `lambda: None` | `False` |

Call `st.pagination(10, on_change=on_change)`. Assert `c.ignore_rerun is expected_ignore_rerun`.

`test_on_change_invalid_mode_raises_exception`: `st.pagination(10, on_change="invalid")` raises `StreamlitValueError`. Message contains `"on_change"`, `"'rerun'"`, `"'ignore'"`, and `"a callback function"`.

`test_on_change_non_string_value_raises_exception`: `st.pagination(10, on_change=[])` raises `StreamlitValueError`. Message contains `"on_change"`. Keep the `# type: ignore[arg-type]` comment.

`test_on_change_ignore_allowed_inside_form`: copy the number-input decorator `@patch("streamlit.runtime.Runtime.exists", MagicMock(return_value=True))`. Inside `with st.form("form"):`, call `st.pagination(10, on_change="ignore")`. This must not raise. The form block is queue index 0, so read `self.get_delta_from_queue(1).new_element.pagination` and assert `ignore_rerun is True`.

Leave `test_on_change_callback_registered` as it is. A callable must still register `metadata.callback`.

Run: `uv run pytest lib/tests/streamlit/elements/pagination_test.py`

### Typing — `lib/tests/streamlit/typing/pagination_types.py`

Inside the existing `TYPE_CHECKING` block, next to the current callback assertions (lines 64–69), assert:

```python
assert_type(pagination(10, on_change=None), int)
assert_type(pagination(10, on_change="rerun"), int)
assert_type(pagination(10, on_change="ignore"), int)
assert_type(pagination(10, on_change=my_callback), int)
```

`None` and `my_callback` are already asserted. Add `"rerun"` and `"ignore"`; keep the existing callable assertions. Return type stays `int` for every call. Do not add overloads. Do not change the combined-parameters assertion except that `on_change=my_callback` must still be `int`.

These are not pytest tests. `make python-types` checks them.

### Frontend — `frontend/lib/src/components/widgets/Pagination/Pagination.test.tsx`

Add `import { act, screen } from "@testing-library/react"`. Append a `describe("on_change='ignore' mode")` block modeled on `Radio.test.tsx` lines 293–393. Use a real `WidgetStateManager`, not a partial mock. `getProps(elementProps, { widgetMgr })` overrides the default manager because `widgetProps` is spread last.

Flush helper (copy from radio). Call it before every `sendRerunBackMsg` assertion. `scheduleFlush` uses `setTimeout(0)`:

```ts
async function flushScheduledRerun(): Promise<void> {
  await act(async () => {
    await new Promise(resolve => {
      setTimeout(resolve, 0)
    })
  })
}
```

`afterEach`: `vi.restoreAllMocks()`.

Shared setup for each test: `userEvent.setup()`, `sendRerunBackMsg = vi.fn()`, `new WidgetStateManager({ sendRerunBackMsg, formsDataChanged: vi.fn() })`, `vi.spyOn(widgetMgr, "setIntValue")`, `render`, then `mockClear()` on both the spy and `sendRerunBackMsg` so the mount `fromUser: false` write is ignored.

Use `numPages: 5` so pages 1–5 are real buttons (default `maxVisiblePages` is unset and falls back to `numPages`). Page buttons are `getByRole("button", { name: "Page N" })`. Prev is `getByTestId("stPaginationPrev")`. Next is `getByTestId("stPaginationNext")`.

1. **Page button, ignore.** `ignoreRerun: true`, `default: 1`. Click "Page 3". Last `setIntValue` call is `(element.id, 3, { formId, fragmentId: undefined, fromUser: true, triggerRerun: false })`. After flush, `sendRerunBackMsg` was not called.

2. **Previous, ignore.** `ignoreRerun: true`, `default: 5`. Click previous. Last call is `(element.id, 4, { formId, fragmentId: undefined, fromUser: true, triggerRerun: false })`. After flush, `sendRerunBackMsg` was not called.

3. **Next, ignore.** `ignoreRerun: true`, `default: 1`. Click next. Last call is `(element.id, 2, { formId, fragmentId: undefined, fromUser: true, triggerRerun: false })`. After flush, `sendRerunBackMsg` was not called.

4. **Default path still reruns.** `ignoreRerun: false` (or omit it), `default: 1`. Click next. Last call is `(element.id, 2, { formId, fragmentId: undefined, fromUser: true })` with **no** `triggerRerun` key. After flush, `sendRerunBackMsg` was called.

5. **In-form ignore still batches.** `ignoreRerun: true`, `formId: "testForm"`, `default: 1`. Track `formsDataChanged` into `pendingFormIds` the same way radio does. Click next (or "Page 2"). Last call includes `formId: "testForm"`, `fromUser: true`, `triggerRerun: false`. After flush, `sendRerunBackMsg` was not called and `pendingFormIds` equals `new Set(["testForm"])`.

6. **Current page is not a commit.** `ignoreRerun: true`, `default: 1`. Click "Page 1". `setIntValue` was not called after `mockClear`, and after flush `sendRerunBackMsg` was not called.

Do not change the existing Navigation / Widget state expectations. They assert the payload without `triggerRerun` and must keep passing.

Run from `frontend/`: `yarn test lib/src/components/widgets/Pagination/Pagination.test.tsx`

### E2E — extend the existing scripts only

Do not add a new e2e script. Append to `e2e_playwright/st_pagination.py` after the session-state section (the file ends at `st.write(f"controlled-page: {controlled_page}")`). `st.session_state.runs` does not exist (`form_rerun_counter` is a different counter; do not reuse it).

```python
# --- on_change="ignore" pagination ---
# Run counter so test_pagination_on_change_ignore can detect an unexpected rerun.
if "runs" not in st.session_state:
    st.session_state.runs = 0
st.session_state.runs += 1
st.write("Runs:", st.session_state.runs)

ignore_page = st.pagination(
    5,
    key="ignore_pagination",
    on_change="ignore",
    bind="query-params",
)
st.write("Ignore pagination value:", ignore_page)

if st.button("Apply ignore pagination", key="apply_ignore_pagination"):
    st.write("Applied ignore pagination value:", ignore_page)
```

`num_pages=5` keeps every page a button (no ellipsis) under the default `max_visible_pages=7`. Default page is 1, so the URL starts without `ignore_pagination`.

Add one test, `test_pagination_on_change_ignore`, to `e2e_playwright/st_pagination_test.py`. Import `wait_for_app_loaded` from `e2e_playwright.conftest` and `expect_prefixed_markdown` from `e2e_playwright.shared.app_utils`. Import `re`. Never construct a `localhost` URL. Use Playwright `expect`, not `assert`.

`wait_for_app_run` after a non-rerunning click is intentional: it gives a spurious rerun time to land.

Sequence, all in this one test:

1. **Initial.** `Runs: 1` is visible (`get_by_text("Runs: 1", exact=True)`). `expect_prefixed_markdown(app, "Ignore pagination value:", "1")`. `expect(app).not_to_have_url(re.compile(r"[?&]ignore_pagination="))` (default omitted). `Runs: 2` is not visible.

2. **Current page does not commit.** Click page 1 via `get_page_button(pagination, 1)`. `wait_for_app_run`. Runs stays 1. Python value stays `"1"`. URL still has no `ignore_pagination`.

3. **Page button commits without rerun.** Click page 3. `wait_for_app_run`. Runs stays 1 and `Runs: 2` is absent. Page 3 button has `aria-current="page"` (or `data-testid="stPaginationPageActive"`). Python value stays `"1"`. `expect(app).to_have_url(re.compile(r"[?&]ignore_pagination=3"))`.

4. **Next commits without rerun.** Click next. `wait_for_app_run`. Runs stays 1. Python value stays `"1"`. URL matches `ignore_pagination=4`. Active page is 4.

5. **Previous commits without rerun.** Click previous. `wait_for_app_run`. Runs stays 1. Python value stays `"1"`. URL matches `ignore_pagination=3`. Active page is 3.

6. **A later rerun delivers the buffered value.** Click the button named `Apply ignore pagination` (`get_by_role("button", name="Apply ignore pagination", exact=True)`), then `wait_for_app_run`. `Runs: 2` is visible. `expect_prefixed_markdown` shows ignore value `"3"`. `Applied ignore pagination value: 3` is visible (`exact=True`).

7. **Reload restores the bound value.** `app.reload()`, then `wait_for_app_loaded(app)`. Re-query the pagination widget. Page 3 is current. Python value is `"3"`. URL still matches `ignore_pagination=3`.

Existing snapshots (`st_pagination-basic`, `-disabled`, `-max_visible`, `-width`) screenshot named containers (`basic_container`, `disabled_container`, `max_visible_container`, `width_container`). There are no `to_have_count` assertions. Widgets added at the bottom of the script must not invalidate those snapshots. Do not update snapshot images.

Run: `make frontend-fast` (frontend changed), then `make run-e2e-test e2e_playwright/st_pagination_test.py`. Do not run this file with raw `uv run pytest`. Ignore snapshot mismatches if any appear; do not restage snapshots for this change.

## 5. Docstring text

Use the `on_change` bullets and the `bind` paragraph in section 1 verbatim.

## 6. Implementation order

1. Edit `Pagination.proto` only (field 10, comment copied from `NumberInput.proto`, `// next id: 11`).
2. `make protobuf` from the repo root. Do not hand-edit `Pagination_pb2.py`, `Pagination_pb2.pyi`, `proto.js`, or `proto.d.ts`.
3. Python API and docstring in `pagination.py` (types, validator, policies, register, `ignore_rerun` flag). Do not pass `ignore_rerun` into `compute_and_register_element_id`.
4. Frontend: only the `setIntValue` payload in `updateWidgetMgrState`.
5. Tests, in this order:
   - `uv run pytest lib/tests/streamlit/elements/pagination_test.py`
   - typing assertions, then `make python-types` if the targeted pytest run is green
   - `yarn test lib/src/components/widgets/Pagination/Pagination.test.tsx` from `frontend/`
   - `make frontend-fast`, then `make run-e2e-test e2e_playwright/st_pagination_test.py`

## 7. Explicit non-goals

- Do not create a branch or leave `lukasmasuch/hklr0`.
- Do not change any widget other than `st.pagination`.
- Do not extract a shared `on_change` helper. Copy the per-widget block.
- Do not change `InputInstructions` copy.
- Do not update `lib/streamlit/.agents/skills/developing-with-streamlit/` (other spec widgets remain, including `st.data_editor`).
- Do not pass `ignore_rerun` into `compute_and_register_element_id`.
- Do not add commit sites, and do not commit on the current page, disabled arrows, ellipsis, or mount (`fromUser: false`).
- Do not change when a commit happens. `"ignore"` only controls whether that commit schedules a rerun.
- Do not overwrite `on_change` with `on_change_callback` before the `isinstance(..., "ignore")` check.
- Do not change frontend files other than `Pagination.tsx`, and only `updateWidgetMgrState` there.
- Do not edit `WidgetStateManager`.
- Do not hand-edit generated protobuf Python or `proto.d.ts` / `proto.js`.
- Do not add a new e2e script or snapshot.
- Do not add overloads. Return type stays `int`.
- Do not change `clearable` or the default-page URL omission.
- Do not change `args` / `kwargs` behavior.
