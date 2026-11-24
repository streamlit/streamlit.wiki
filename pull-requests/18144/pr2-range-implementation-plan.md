# PR2 implementation plan: range `enabled_dates` / `disabled_dates`

**Status:** Not started (blocked on shipping PR1 + this slice in the same release)  
**Depends on:** [PR #18144](https://github.com/streamlit/streamlit/pull/18144) (single-date slice, approved)  
**Product spec:** [`specs/2025-11-22-date-input-selectable-dates/product-spec.md`](../specs/2025-11-22-date-input-selectable-dates/product-spec.md) — especially **Range behavior** and the range-calendar risk notes  
**Release gate:** Keep `do-not-merge` on the stack until PR2 lands in the same release as PR1, then remove the temporary range error / docstring wording

This document preserves carry-forward decisions from four AI-review rounds on PR1 so PR2 does not re-learn them. Prefer this checklist over dumping the full review bodies.

---

## Goal

Lift the temporary `date-input-availability-range-unsupported` guard and make `enabled_dates` / `disabled_dates` work for range `st.date_input` values:

- Availability applies to **endpoints only** (a range may cross unavailable interior days).
- Range calendar uses React Aria **`allowsNonContiguousRanges`**.
- Quick-select presets **snap inward** (or drop) per the product spec.
- Server and browser keep the same validate / reset / `set_value` contracts as single-date.

---

## Carry-forward from PR1 reviews (must integrate)

### 1. Endpoint-only availability + non-contiguous ranges

- Interior unavailable days stay unavailable visually/keyboard-wise; they do **not** split or rewrite the returned inclusive `(start, end)` tuple.
- Enable `allowsNonContiguousRanges` on the range calendar.
- Pass the same shared `isDateUnavailable` predicate to both range `DateField`s and the range calendar.

### 2. Reuse the single-date validation / resync stack — do not reinvent

| Contract | Why it matters for PR2 |
|---|---|
| Shared memoized `isDateUnavailable` | One predicate for fields, calendar, typed/pasted commit, form paths |
| Serde + `_validate_date_availability` | Server is source of truth for browser, Session State, query params, AppTest, agent |
| `frontend_out_of_sync` → `set_value` | Wire form can already be swapped to default while `value_needs_reset` stays false; covers availability **and** dynamic min/max |
| `"today"` snap = **next, then previous** (not nearest-by-distance) | Exact-date ALLOW short-circuit must keep this rule for range defaults / empty allowlists |
| Always pass `enabled_dates` / `disabled_dates` into `compute_and_register_element_id` (even as `None`) | `ComputeElementIdTests` requires public-signature kwargs on every call |
| Proto field names stay mode-neutral (`filter_dates` / `filter_weekdays`) | Already renamed in PR1; range should not reintroduce `available_*` |
| CSS `&[data-unavailable]:not([data-disabled])` | Out-of-range cells must keep faded disabled style, including in ALLOW mode |

### 3. Quick-select snapping is a first-class workstream

From the product spec (do not invent a different rule):

- Snap unavailable **start** forward to the nearest available date at or after it.
- Snap unavailable **end** back to the nearest available date at or before it.
- Both snaps stay inside min/max.
- Drop a preset when no available start, no available end, or snapped start > snapped end.
- Keep the preset label unchanged; hide the row if no presets remain.
- Commit handler still revalidates so quick-select cannot bypass availability.

**Acceptance example:** weekends disabled, “Past Week” on a Saturday → Monday after the first Saturday through Friday before the second.

### 4. Range calendar interaction risk (sequence deliberately)

`RangeDateInput.tsx` has custom first-click anchor, `commitBehavior="reset"`, and press-and-drag around React Aria. Non-contiguous ranges change those interactions. Also watch [#2429](https://github.com/streamlit/streamlit/issues/2429) (rerun after first range click).

Cover at least:

- Single-click / two-click selection across unavailable days  
- Drag selection across unavailable days  
- Keyboard selection across unavailable days  
- Partial range (start only) when one endpoint is unavailable  
- Form staging: unavailable typed/pasted endpoint must not reach submit  

### 5. Test matrix gaps that only become real in PR2

Add (or extend) coverage for:

- Range proto / AppTest / agent reporting with availability  
- Explicit unavailable range `value` raises (both endpoints; partial start; `"today"` as a tuple entry)  
- `"today"` / empty allowlist → empty range `()` when nothing is selectable  
- Keyed availability change and dynamic min/max both push `set_value` for range wire values  
- Typed and pasted unavailable endpoints (no commit, inline error)  
- Quick-select Saturday snap + drop/hide cases  
- E2E mouse **and** keyboard unavailable endpoint attempts  
- Optional but recommended before release: VoiceOver/NVDA announcement on a focused unavailable cell  

### 6. Docs and release hygiene (same release as PR1)

When PR2 lands:

- Remove `date-input-availability-range-unsupported` and the hard raise.  
- Replace temporary docstring wording (“Not supported with a range `value`” / timeline notes) with endpoint + quick-select semantics.  
- Add range Examples (with `.. output::` once docs apps exist).  
- Drop `do-not-merge` only when both slices are ready.  

---

## Already in the product spec (do not invent new rules)

Use the merged product spec as source of truth for:

- Endpoint-only semantics and stock-market use case (#1839)  
- ISO weekday names (locale-independent; English only)  
- Unkeyed identity hashing (before bounds filter; `"today"` stays symbolic)  
- Keyed reset when frontend / Session State / query-param value becomes invalid  
- Strike-through vs disabled styling requirements  
- Agent reports only bounds-filtered values the browser receives  

---

## Do not port from PR1 reviews

Unless PR2 touches the same lines:

- Docstring / comment bikesheds already applied on PR1  
- `_is_table_like` rename / scalar fast-path (already in PR1)  
- Optional single-date-only gaps that shared paths already cover (`on_change="ignore"`, `persist_state`) — verify rather than re-implement  

---

## Suggested implementation order

1. **Backend:** remove range raise; extend `_validate_date_availability` / serde / `"today"` snap for tuple values; keep element-ID kwargs contract.  
2. **Frontend predicate wiring:** pass shared `isDateUnavailable` into `RangeDateInput` fields + calendar; enable `allowsNonContiguousRanges`.  
3. **Commit paths:** typed, pasted, calendar, form, and `updateWidgetMgrState` reject unavailable endpoints.  
4. **Quick-select:** implement snap / drop / hide; add the Saturday acceptance test.  
5. **Resync:** confirm `frontend_out_of_sync` covers range wire lists after availability or bounds changes.  
6. **Tests:** Python + Vitest + E2E matrix above.  
7. **Docs / release:** remove temporary guard wording; same-release merge with PR1.  

---

## Key files (expected)

| Area | Files |
|---|---|
| Backend | `lib/streamlit/elements/widgets/time_widgets.py` |
| Proto | `proto/streamlit/proto/DateInput.proto` (likely no new fields if PR1 filter_* is enough) |
| Frontend | `frontend/lib/src/components/widgets/DateInput/RangeDateInput.tsx`, `DateInput.tsx`, `dateInputUtils.ts`, `styled-components.ts` |
| AppTest | `lib/streamlit/testing/v1/element_tree.py` |
| Tests | `lib/tests/streamlit/elements/date_input_test.py`, `DateInput.test.tsx`, `dateInputUtils.test.ts`, `e2e_playwright/st_date_input*.py` |

Keep element-specific logic in the DateInput / `time_widgets` surface; touch shared runtime only if the existing resync pattern requires it.

---

## Out of scope for PR2

- Date ranges **as entries** inside `enabled_dates` / `disabled_dates` (explicitly rejected in the product spec)  
- Non-English weekday names  
- Shipping PR1 without this slice  

---

## Source trail

- Product spec range section + technical notes on `RangeDateInput` risk  
- PR #18144 AI review passes 1–4 (blockers that landed: keyed today reset, browser `set_value` resync, CSS overlap, proto `filter_*` rename, next-then-previous snap, element-ID kwargs always present)  
- PR #18144 still carries `do-not-merge` until this follow-up is ready  
