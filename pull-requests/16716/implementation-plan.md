# Implementation plan: #16675 slider reversed bounds

**Issue:** https://github.com/streamlit/streamlit/issues/16675
**Branch (Phase 3):** `fix/slider-reversed-bounds` (parent creates this; see `wiki/pull-requests.md`)
**Status:** Feasible. Still present on develop `e642eba03d`.
**Scope:** Backend-only swap of `min_value`/`max_value` in `st.slider`. Do not reject reversed bounds. Do not change the #5099 expand-to-include-value path.

---

## Bug summary

When callers pass reversed slider bounds (`min_value` > `max_value`), Streamlit is supposed to **swap** them (same intent as the neighboring range-thumb swap and as `test_max_min`). The current two-line “swap” is broken: the second assignment always keeps the original `max_value`, so the intended max is dropped.

That lost bound is sometimes hidden by the later #5099 expansion (`min_value = min(value, min_value)` / `max_value = max(value, max_value)`). Existing `test_max_min` uses a value equal to the original min, so expansion restores the lost max and the test passes. Real cases leak a truncated range or raise `StreamlitInvalidMinMaxError` for equal collapsed bounds.

### Reproduction (AppTest; already on disk)

Scripts:

- `work-tmp/debug/repro_slider_reversed_bounds.py` — `make debug` visual repro
- `work-tmp/debug/repro_slider_reversed_bounds_apptest.py` — `uv run python work-tmp/debug/repro_slider_reversed_bounds_apptest.py`

| Case | Call | Actual today | Expected if swapped |
|---|---|---|---|
| A | `st.slider("a", 10, 1)` | min=1 max=10 value=10 | min=1 max=10 value=10 (looks right only because default value is the original min, then #5099 expansion restores max) |
| B | `st.slider("b", min_value=10, max_value=1, value=5)` | min=1 max=**5** value=5 | min=1 max=**10** value=5 |
| C | `st.slider("c", min_value=10, max_value=1, value=1)` | `StreamlitInvalidMinMaxError` (both set to 1) | min=1 max=10 value=1 |

Extra (same root cause):

- Float: `min_value=10.0, max_value=1.0, value=1.0` collapses / raises
- Range: `value=(5, 8)` with reversed outer bounds → proto max leaks **8** instead of **10**
- `date` / `datetime` with a value inside the intended swapped range → same max leak

**Smoking guns after the fix:** cases B and C. Case A must stay correct but cannot prove the swap by itself.

---

## Root cause

`lib/streamlit/elements/widgets/slider.py` (approx. lines 1099–1116):

```python
# Ensure that min <= value(s) <= max, adjusting the bounds as necessary.
min_value = min(min_value, max_value)
max_value = max(min_value, max_value)
```

The first line overwrites `min_value` with the smaller bound. The second line then does `max(new_min, original_max)`. When the caller passed min=10, max=1, original max **is** the smaller number, so:

1. `min_value = min(10, 1)` → `1` (original min 10 is discarded)
2. `max_value = max(1, 1)` → `1` (both names now hold 1)

If value=5, #5099 then does `max_value = max(5, 1)` → **5** (leaked max). If value equals the original min (10), expansion restores 10 and the bug is invisible.

The neighboring range-value swap is already correct:

```python
if start > end:
    # Swap start and end, since they seem reversed
    start, end = end, start
```

Equal-bounds guard later (`if min_value == max_value: raise StreamlitInvalidMinMaxError`) is why case C raises instead of rendering.

**Why tests missed it**

- `test_max_min` (`st.slider(..., 101, 100, 101)`): value == original min → #5099 restores max
- `test_min_equals_max`: only user-passed equal bounds, not collapsed-after-bad-swap

---

## Intended behavior (do not change)

- **Swap** reversed `min_value` / `max_value`. Do **not** reject them (`st.date_input` / `st.datetime_input` reject; slider does not).
- Keep #5099: after the swap, still expand bounds so `value` / range thumbs sit inside `[min, max]`.
- Keep equal-bounds `StreamlitInvalidMinMaxError` for truly equal user bounds.
- Keep `test_max_min` and `test_min_equals_max` passing.
- Out of scope: `st.select_slider`, `st.number_input`, protobuf, frontend.

---

## Relevant existing patterns

| Pattern | Where | Use |
|---|---|---|
| Tuple swap of reversed pair | `slider.py` ~1107–1110 (`start, end = end, start`) | Same shape + a short “they seem reversed” comment |
| #5099 expand-to-include-value | `slider.py` ~1102–1112; `test_value_greater_than_min` / `test_value_smaller_than_max` | Leave untouched |
| Equal-bounds error | `slider.py` ~1153–1156; `test_min_equals_max` | Leave untouched |
| Proto assertions | `lib/tests/streamlit/elements/slider_test.py` (`DeltaGeneratorTestCase`, `self.get_delta_from_queue().new_element.slider`) | New tests go here |
| Parameterized class tests | Same file, `@parameterized.expand` | Use this, not `@pytest.mark.parametrize` |
| Hidden-by-expansion case | `test_max_min` | Keep as-is; new cases must put `value` **inside** the intended swapped range |
| Slider DOM bounds | `frontend/lib/.../Slider/Slider.test.tsx`: React Aria `<input type="range">` exposes native `min` / `max` (not `aria-valuemin`/`max`) | E2E can assert those attributes |
| E2E helpers | `e2e_playwright/st_slider.py` + `st_slider_test.py`; `get_slider`, `get_by_role("slider")`, `expect_prefixed_markdown` | Add one focused case to the existing pair |

---

## Files to create or modify

| File | Change |
|---|---|
| `lib/streamlit/elements/widgets/slider.py` | One assignment (plus a short comment matching the neighboring swap) |
| `lib/tests/streamlit/elements/slider_test.py` | Required unit coverage of the repro (see below) |
| `e2e_playwright/st_slider.py` | One extra slider: reversed bounds, `value` inside the swapped range, `st.write` of the return |
| `e2e_playwright/st_slider_test.py` | One focused test; bump `NUM_SLIDER_WIDGETS` (currently 39) by 1 |

No new files. No protobuf / frontend / docstring changes (docs already describe permitted min/max; swap is existing intended behavior).

---

## Implementation steps

1. **Branch.** Parent creates `fix/slider-reversed-bounds` from the current worktree (`wiki/pull-requests.md`: `fix/<brief-description>`, no issue number in the name).
2. **Fix** in `slider.py` immediately after the “Ensure that min <= value(s) <= max…” comment, **before** the #5099 expansion:

   ```python
   # Swap min and max when the caller passed them reversed.
   min_value, max_value = min(min_value, max_value), max(min_value, max_value)
   ```

   Single tuple assignment is required so both sides read the **original** pair. A two-statement `min` then `max` is the current bug.

3. **Do not** edit the `if len(prepared_value) == 1` / `== 2` expansion, the range thumb swap, or the equal-bounds raise.
4. **Unit tests** in `slider_test.py` (next section). Keep `test_max_min` and `test_min_equals_max`.
5. **E2E** on the existing slider app (next section).
6. **Verify the bug is gone** with the Phase 1 repros. Cases B and C are the smoking guns.
7. **Run checks:**
   - `uv run pytest lib/tests/streamlit/elements/slider_test.py`
   - `make run-e2e-test st_slider_test.py` (or the new test name via `PYTEST_ADDOPTS`)
   - `make check` before handoff

---

## Test strategy

### Unit tests (required)

File: `lib/tests/streamlit/elements/slider_test.py`
Style: methods on `SliderTest(DeltaGeneratorTestCase)`; `@parameterized.expand`; proto via `self.get_delta_from_queue().new_element.slider`.

**Keep values inside the intended swapped range** so #5099 cannot restore a lost bound and mask a regression.

Add:

1. **Parameterized int reversed bounds** — `min_value=10`, `max_value=1`, expected proto `min==1` and `max==10`:
   - value omitted (`st.slider("…", 10, 1)` or keyword form without `value`)
   - value at swapped min (`value=1`) — case C; must **not** raise
   - value inside (`value=5`) — case B
   - value at swapped max (`value=10`)
   Assert return value as well as proto min/max (and proto default where useful).

2. **Float collapse** — `min_value=10.0, max_value=1.0, value=1.0` (or another in-range float). Assert no `StreamlitInvalidMinMaxError`, proto min=1.0, max=10.0.

3. **Range slider, reversed outer bounds** — `min_value=10, max_value=1, value=(5, 8)`. Assert proto min=1, max=**10** (not 8), default/return `(5, 8)`.

4. **Date and datetime** (same leak as ints). Use values strictly inside the intended swapped window. Do **not** assert raw proto micros (existing `test_naive_timelikes` notes timezone sensitivity). Assert: no exception, correct return value, and `c.min < c.max`.

Leave unchanged:

- `test_max_min` (hidden-by-expansion shape)
- `test_min_equals_max` (true equal bounds still error)
- `test_value_greater_than_min` / `test_value_smaller_than_max` (#5099)

### E2E (add; not optional)

The bug is proto-level, but the layer **can** reach it from the UI. React Aria’s range input exposes native `min` / `max` attributes (frontend unit test already asserts this). That is stable — not a snapshot, not tick-bar hover opacity.

Add **one** widget to `e2e_playwright/st_slider.py` (end of file), case B:

```python
reversed_bounds_value = st.slider(
    "Reversed bounds slider",
    min_value=10,
    max_value=1,
    value=5,
    key="reversed_bounds_slider",
)
st.write("Reversed bounds slider value:", reversed_bounds_value)
```

Do **not** add case C to this shared app. An uncaught `StreamlitInvalidMinMaxError` would stop the script and break the existing 39-widget snapshot suite if the swap were ever regressed. Case C stays a unit test.

In `st_slider_test.py`:

- Increment `NUM_SLIDER_WIDGETS` from 39 to 40.
- One scenario test, e.g. `test_slider_swaps_reversed_min_max`:
  - Widget is visible; no exception / no “must not be equal” copy (negative).
  - `get_slider(...).get_by_role("slider")` has `min="1"` and `max="10"` (not `"5"`).
  - Prefixed markdown shows initial value `5`.
  - `ArrowRight` then value becomes `6` (proves max was not collapsed to 5). Use `wait_for_app_run` and `expect_prefixed_markdown` like the other slider interaction tests.

Skip a **new** e2e app file. The existing pair already loads sliders; one extra widget is cheaper than another browser session.

### How the fix will be verified

1. Re-run `work-tmp/debug/repro_slider_reversed_bounds_apptest.py`. Expected after fix:

   | Case | Result |
   |---|---|
   | A | min=1 max=10 value=10 (unchanged outcome, now via real swap) |
   | B | min=1 max=**10** value=5 |
   | C | no exception; min=1 max=10 value=1 |
   | D (float) | min=1.0 max=10.0 value=1.0 |
   | E (range) | min=1 max=**10** value=(5, 8) |
   | F/G (datetime/date) | swapped outer bounds, value unchanged |
   | H (`test_max_min` shape) | still min=100 max=101 |

2. Optional visual check: `make debug work-tmp/debug/repro_slider_reversed_bounds.py` — case C renders a slider instead of an exception.
3. New unit + E2E tests pass; `test_max_min` / `test_min_equals_max` / #5099 tests still pass.

---

## Phase 4 QA

**Warranted.** The code change is two backend lines, but slider min/max are user-visible: the track range, thumb travel, and (on case C) whether an exception replaces the widget. Phase 4 should exercise reversed-bound int sliders (value inside and at the original max), confirm the widget renders, and confirm the thumb can move through the full swapped range.
