# Implementation plan: zero-valued string deltas in `st.metric` (#17835)

Issue: https://github.com/streamlit/streamlit/issues/17835 (filed by lukasmasuch,
labels `type:enhancement`, `papercut`, `feature:st.metric`).

## Background and prior decisions

- #15005 asked for gray, arrow-less zero deltas. #15790 (merged 2026-07) added
  `_is_zero_delta`: numbers equal to 0 and only the literal string `"0"` (after
  `dedent`) are zero. Reviewers asked to lock in `"-0"` as negative; the author
  (lukasmasuch) called the numbers-vs-strings split "self-consistent rather
  than a bug" and added `test_negative_zero_string_is_negative`. Nobody argued
  that zero-looking strings must stay colored; it was simply the narrowest
  rule.
- #17029 / #17036 (docs only) documented the split in the `delta`,
  `delta_color`, and `delta_arrow` docstrings and in the bundled skill. The AI
  review on #17036 noted: "If that keeps generating reports, it may be worth
  revisiting whether a numeric-looking string delta should be parsed for sign
  detection."
- #17834 (`delta_format`, open) is the complementary fix for numeric deltas
  with units.
- No maintainer objection to changing the rule was found. The only issue
  comment is a contributor (rahulsjha) offering to implement it in the
  frontend, which is the wrong layer (see Root cause).

## Repro (develop @ 563a4fb8c1)

Files:

- `work-tmp/bug-17835/repro_app.py`: one bordered metric per case.
- `work-tmp/bug-17835/repro_check.py`: runs the app with AppTest and prints
  the proto's `delta`, `color`, `direction`
  (`uv run python work-tmp/bug-17835/repro_check.py`).
- `work-tmp/bug-17835/before.png`: the app rendered by the released 1.68.0
  wheel (same `_is_zero_delta` as develop; temp venv at
  `work-tmp/bug-17835/venv-wheel`, server on port 8599). The DOM dump from
  `work-tmp/bug-17835/screenshot.py` matches the AppTest table: UP renders
  `stMetricDeltaIcon-Up`, DOWN renders `stMetricDeltaIcon-Down`, NONE renders
  no icon, and GRAY/GREEN/RED render as the theme's gray/green/red text.

Observed before-behavior (delta_color="normal" unless noted):

| delta                              | color | direction | notes |
|------------------------------------|-------|-----------|-------|
| `"+0.0 pts"`, `delta_color="inverse"` | RED   | UP   | the issue's case |
| `"+0.0 pts"`                       | GREEN | UP        | |
| `"0.0%"`                           | GREEN | UP        | |
| `"0%"`                             | GREEN | UP        | |
| `"-0.00"`                          | RED   | DOWN      | |
| `"-0.0%"`                          | RED   | DOWN      | |
| `"-0"`                             | RED   | DOWN      | |
| `"+0"`                             | GREEN | UP        | |
| `"00"`                             | GREEN | UP        | |
| `"$0"`, `"+$0"`, `"$-0"`           | GREEN | UP        | `$-0` is positive because only a leading `-` is negative |
| `"-$0"`                            | RED   | DOWN      | |
| `"€0"`, `"0,00 €"`, `"€ 0,00"`     | GREEN | UP        | |
| `"0"` (str)                        | GRAY  | NONE      | the only zero string today |
| `0` (int), `-0.0` (float)          | GRAY  | NONE      | `-0.0` still renders as `"-0.0"` |
| `" 0.0%"` (leading space)          | GREEN | UP        | rendered dedented as `"0.0%"` |
| `"  -0.0%"`                        | RED   | DOWN      | |
| `"+0.1 pts"`, `"0.04"`, `"1,234"`, `"0,5"`, `"0e5"` | GREEN | UP | |
| `"-0.1%"`                          | RED   | DOWN      | |
| `"−0"`, `"−1"` (U+2212 minus)      | GREEN | UP        | Unicode minus is not treated as negative |
| `"±0"`                             | GREEN | UP        | |
| `"abc"`                            | GREEN | UP        | |
| `""`                               | GRAY  | NONE      | no delta rendered |
| `str(timedelta(minutes=5))` = `"0:05:00"` | GREEN | UP | |
| `"0h 30m"`, `"0 → 1.2"`            | GREEN | UP        | |
| `"**0%**"`                         | GREEN | UP        | Markdown |
| `"+0.0% vs. Q3"`                   | GREEN | UP        | |
| `"+0.0 pts"`, `delta_color="green"` | GREEN | UP       | |

## Root cause

The backend alone decides direction and color.
`lib/streamlit/elements/metric.py::_determine_delta_color_and_direction` calls
`_is_zero_delta` (zero → `MetricDirection.NONE`, and `MetricColor.GRAY` for
`normal` / `inverse` / `off`), then `_is_negative_delta`
(`dedent(str(delta)).startswith("-")`). `_is_zero_delta` returns
`dedent(delta) == "0"` for strings, so any other zero-valued string falls
through to the sign rule.

The frontend (`frontend/lib/src/components/elements/Metric/Metric.tsx`,
`metricColors.ts`) only maps `direction` to an arrow icon and `color` to a
theme color. It has no zero logic. `Metric.proto` needs no change. No other
element, AppTest (`testing/v1/element_tree.py::Metric` just exposes the
proto), or the agent description (reports `delta`/`delta_color` as authored,
not direction) duplicates the rule. `st.card` has no delta logic.

Fix layer: backend only, in `_is_zero_delta`.

## Proposed rule

### Recommendation: a string delta is zero when it contains digits and all are zeros

```python
_NONZERO_DIGIT: Final = re.compile(r"[1-9]")

def _is_zero_delta(delta: Delta) -> bool:
    if isinstance(delta, str):
        # A string delta is zero when it has digits and all of them are zeros,
        # like "+0.0 pts", "-0.00", "$0", or "0,00 €". A nonzero change always
        # shows a nonzero digit, so this never hides one.
        return "0" in delta and _NONZERO_DIGIT.search(delta) is None
    return bool(delta == 0)
```

(Equivalent without regex: `"0" in delta and not any(d in delta for d in "123456789")`.
Use whichever reads better; add `import re`.)

The negative rule (`_is_negative_delta`) stays unchanged. Zero is checked
first, so `"-0.0%"` becomes gray with no arrow (and still shows its text),
matching numeric `-0.0` today.

Why this instead of the issue's literal "leading signed number after optional
currency symbols and whitespace":

1. Its only failure mode is today's behavior. A real nonzero change always
   contains a nonzero digit, so the rule can never turn a real change gray.
   When it misses a zero (qualifier digits such as `"+0.0% vs. Q3"`, or units
   like `"+0.0 tCO2e"`), the delta keeps today's colored arrow.
2. A leading-number regex has plausible false zeros that hide real changes:
   `"0h 30m"`, `"0 min 30 s"`, `"0 → 1.2"`, `"0/5"`, and, unless `:` is in the
   number token, `str(timedelta(minutes=5))` = `"0:05:00"`.
3. No list of currency symbols or sign characters to choose and document.
   `"€ 0,00"`, `"CHF 0.00"`, `"R$ 0,00"`, `"±0"`, `"−0"` (U+2212), and
   Markdown such as `"**0%**"` or `":gray[0%]"` all work without special
   cases. Decimal commas, thousands separators, and exponents need no parsing.
4. The docstring rule is one sentence a user can apply by eye.

Both rules agree on every example in the issue (`"+0.0 pts"`, `"0%"`,
`"-0.00"`, `"$0"`). If the leading-number rule is preferred anyway, use
`re.compile(r"[\s+\-$€£¥₹]*([0-9][0-9.,:]*)")` with `.match()` and treat the
delta as zero when `set(group(1)) <= set("0.,:")`. It needs `:` in the token so
`"0:05:00"` stays nonzero, and it still turns `"0h 30m"` and `"0 → 1.2"` gray.
`work-tmp/bug-17835/rule_prototype.py` prints both rules side by side.

### Examples (recommended rule)

| delta | normal | inverse | change vs. today |
|-------|--------|---------|------------------|
| `"+0.0 pts"` | GRAY / NONE | GRAY / NONE | was GREEN/UP (normal), RED/UP (inverse) |
| `"0.0%"`, `"0%"`, `"+0"`, `"0.0"`, `"00"`, `"0."` | GRAY / NONE | GRAY / NONE | was GREEN/UP |
| `"-0"`, `"-0.00"`, `"-0.0%"`, `"-$0"`, `"  -0.0%"` | GRAY / NONE | GRAY / NONE | was RED/DOWN (normal), GREEN/DOWN (inverse) |
| `"$0"`, `"+$0"`, `"$-0"`, `"€0"`, `"0,00 €"`, `"€ 0,00"`, `"USD 0"` | GRAY / NONE | GRAY / NONE | was GREEN/UP |
| `"±0"`, `"−0"` (U+2212), `"**0%**"`, `":gray[0%]"`, `"0:00"` | GRAY / NONE | GRAY / NONE | was GREEN/UP |
| `"0"`, `" 0"`, `0`, `0.0`, `-0.0`, `Decimal("0.00")` | GRAY / NONE | GRAY / NONE | unchanged |
| `"+0.1 pts"`, `"0.04"`, `"0.0001%"`, `"1,234"`, `"0,5"`, `"05"`, `"10%"` | GREEN / UP | RED / UP | unchanged |
| `"-0.1%"` | RED / DOWN | GREEN / DOWN | unchanged |
| `"0:05:00"`, `"0h 30m"`, `"0 → 1.2"`, `"0e5"` | GREEN / UP | RED / UP | unchanged |
| `"+0.0% vs. Q3"`, `"+0.0 tCO2e"` (other digits) | GREEN / UP | RED / UP | unchanged (missed zero, same as today) |
| `"abc"`, `"No change"` (no digits) | GREEN / UP | RED / UP | unchanged |
| `"−1"` (U+2212) | GREEN / UP | RED / UP | unchanged (out of scope) |
| `""`, `None` | GRAY / NONE, no delta shown | same | unchanged |

Named colors keep their color with direction NONE (`"+0.0 pts"` with
`delta_color="green"` → GREEN / NONE, same as numeric 0 today).
`delta_arrow="up" | "down" | "off"` still overrides the direction.

## Files to change

1. `lib/streamlit/elements/metric.py`
   - `import re`; module-level `_NONZERO_DIGIT` (or inline check).
   - Replace the body and comment of `_is_zero_delta` (the `" 0"`/dedent
     comment no longer applies; whitespace has no digits).
   - `delta` docstring: replace the paragraph starting "Streamlit treats
     numeric zeros and the string ``"0"`` as zero." with, for example:

     ```
     Streamlit treats a numeric zero as zero, and also a string delta whose
     digits are all zeros, like ``"0%"``, ``"+0.0 pts"``, ``"-0.00"``, or
     ``"$0"``. Other strings follow the sign rule above, so ``"+0.1%"`` is
     positive and ``"-0.1%"`` is negative. Digits in qualifier text count
     too, so put text like ``"vs. 2025"`` in ``delta_description`` instead.
     ```

     The bullets above it ("If the delta is zero, no arrow is shown and the
     delta is gray", "starts with a minus sign") stay correct. The "See the
     ``delta`` parameter for how Streamlit determines a zero delta" pointers on
     `delta_color` and `delta_arrow` stay as they are.
2. `lib/tests/streamlit/elements/metric_test.py` (see Test strategy).
3. Bundled skill (ships with the library, documents the old rule):
   - `lib/streamlit/.agents/skills/developing-with-streamlit/references/dashboards.md`
     "## Zero deltas" (line ~104): rewrite to the new rule. Suggested body:
     "Streamlit shows a delta in gray without an arrow when it is a numeric zero
     or a string whose digits are all zeros, like `"+0.0%"`. Keep qualifier text
     in `delta_description`; its digits would otherwise count:" followed by
     the existing example. Optionally drop the section, since the pitfall is
     mostly gone (skill AGENTS.md: "Earn prominent placement").
   - `.../references/data-display.md` line 338 "**Zero deltas:**" note: same
     one-sentence update, or remove it.
   - `.../assets/templates/apps/dashboard-metrics/streamlit_app.py` line 78:
     the comment "String deltas like "+0.0%" still get an arrow; pass 0 when
     flat." becomes false. Replace `f"{change:+.1%}" if change else 0` with
     `f"{change:+.1%}"` and delete the comment. The template is smoke-tested
     with AppTest (#18015), so run that test. Content-skill files have no
     digest list (only `.agents/meta-skill/` does), so no `_META_SKILL_DIGESTS`
     update.
   - Leave `compute-demand-simulator` ("On plan" text with gray and no arrow)
     as is. It is a deliberate design choice and keeps working.
4. `e2e_playwright/st_metric.py` / `st_metric_test.py` (optional, see below).

No frontend, proto, AppTest, agent-spec, or typing-test changes.

## Test strategy

Python unit tests (`lib/tests/streamlit/elements/metric_test.py`, legacy
`DeltaGeneratorTestCase` class, so keep `@parameterized.expand`):

- `test_zero_delta_color_and_direction`: add string rows (delta, rendered
  delta): `("+0.0 pts", "+0.0 pts")`, `("0%", "0%")`, `("-0.0%", "-0.0%")`,
  `("$0", "$0")`, `("0,00 €", "0,00 €")`, `(" -0.00", "-0.00")`. Asserts GRAY / NONE.
- Replace `test_zero_like_strings_keep_positive_direction` (`"0.0"`, `"+0"`,
  `"0%"` → GREEN/UP, now wrong) and `test_negative_zero_string_is_negative`
  (`"-0"` → RED/DOWN, now wrong). Move `"0.0"`, `"+0"`, and `"-0"` into the
  zero test above. Add `test_string_delta_with_nonzero_digit_keeps_sign`:
  `("+0.1 pts", GREEN, UP)`, `("0.04", GREEN, UP)`, `("-0.1%", RED, DOWN)`,
  `("0h 30m", GREEN, UP)`, `("+0.0% vs. Q3", GREEN, UP)` (qualifier digits
  count), plus `("No change", GREEN, UP)` for a string with no digits. These
  are the anti-regression cases: nonzero strings must not turn gray.
- `test_zero_delta_color_modes`: also cover the issue's case, a zero string
  with `delta_color="inverse"` (for example parameterize over
  `(mode, delta)` with `delta in (0, "+0.0 pts")`), expecting GRAY / NONE.
- Optional: `test_zero_delta_respects_named_color` with `"+0.0 pts"`.

Confirm the tests fail without the fix: write the test changes first and run
`uv run pytest lib/tests/streamlit/elements/metric_test.py -k "zero or nonzero"`.
Every new string-zero row fails today (GREEN/UP or RED/DOWN). The
nonzero-digit test passes before and after. Then apply the fix and rerun the
whole file. Also run the template smoke test (`uv run pytest
lib/tests/streamlit/web/skill_templates_test.py -k dashboard-metrics`, or the
whole file) after editing the dashboard-metrics template.

Frontend unit tests: none, because the frontend has no zero logic.

Typing tests: none, because the API does not change.

E2E (optional, recommended small, no snapshot): append at the END of
`e2e_playwright/st_metric.py` (after the "Sparkline toggle" metric, so
nothing shifts):

```python
# A string delta whose digits are all zeros is neutral (#17835).
st.metric("Zero string delta", "1.2%", "+0.0 pts", delta_color="inverse")
```

and extend the existing `test_zero_delta_has_no_arrow` (same page load, no new
browser run, no new snapshot): `get_metric(themed_app, "Zero string delta")`,
expect delta text `"+0.0 pts"`, and `stMetricDeltaIcon-Up` /
`stMetricDeltaIcon-Down` `to_have_count(0)`. The gray look is already covered
by the `st_metric-zero_delta` snapshot. The label "Zero string delta" does not
contain "Zero delta", so `get_metric`'s `has_text` filter stays unique. No
existing e2e app passes a literal zero-like string delta (AST scan in
`work-tmp/bug-17835/scan_deltas.py`). `print_layout.py` passes `f"{index}%"`,
so "Metric 0" (`"0%"`) loses its arrow, but that test has only
bounding-box assertions and no metric snapshot, so it still passes. The
worktree has no `node_modules` or built frontend, so running e2e needs `make
frontend-init`, frontend protos, and a frontend build first. If that is too
costly, skip the e2e change: the backend unit tests fully cover the new logic
and the frontend mapping is already e2e-covered.

After-check: rerun `uv run python work-tmp/bug-17835/repro_check.py` and
compare with the table above. For a visual `after.png`, copy the patched
`metric.py` over
`work-tmp/bug-17835/venv-wheel/lib/python3.12/site-packages/streamlit/elements/metric.py`
(the only changed runtime file), start
`work-tmp/bug-17835/venv-wheel/bin/streamlit run work-tmp/bug-17835/repro_app.py
--server.headless true --server.port 8599`, and run
`uv run python work-tmp/bug-17835/screenshot.py http://localhost:8599
work-tmp/bug-17835/after.png`. Delete `venv-wheel` afterwards (323 MB).

## QA recommendation

A full `qa-testing-feature` pass is not warranted. The change is one backend
predicate plus docs. Unit tests cover the whole input table, and the frontend
rendering of NONE/GRAY is unchanged and already e2e-tested. A before/after
screenshot from the repro app is enough for the PR description.

## PR notes

- Title idea: `[fix] Treat zero-valued string deltas as zero in st.metric`.
  This is a parity gap between numeric and string zeros (memory: "formatting
  tweaks are fix PRs"), but the issue is labeled `type:enhancement`, and #15790
  shipped as `[feature]`. Either `change:bugfix` or `change:feature` is
  defensible. Pick one when creating the PR.
- State the behavior change in the description: `"0%"`, `"+0.0 pts"`, and
  similar strings that were green/up turn gray with no arrow, and
  `"-0"`/`"-0.0%"` that were red/down turn gray. Apps that want the old look
  can pass `delta_arrow="up"` / `"down"` and a named `delta_color`.
- If the recommended rule is used, explain why it differs from the issue's
  leading-number wording (never hides a nonzero change, no symbol lists).
- Closes #17835.

## Open questions and risks

- Rule choice: the recommended all-digits-zero rule versus the issue's
  leading-number rule. See the comparison above.
- Backwards compatibility: an app that relied on `"-0.0%"` showing red/down
  (for example, to flag a rounded-away decline) now shows gray. This is
  intended by the issue, and the old look is still available through the
  explicit overrides.
- Out of scope (pre-existing, mention only if asked): U+2212 `"−1"` is not
  treated as negative, and `"$-5"` is not negative because only a leading `-`
  counts. A numeric delta with a rounding `format` (e.g. `0.04` with
  `format="%.1f"` shows `"0.0"`) keeps its colored arrow, because the backend
  decides direction before the frontend formats. #17834 (`delta_format`) is
  the place for that.
- An external contributor (rahulsjha) offered to implement this in the
  frontend. The fix belongs in the backend, and fork PRs are no longer
  accepted, so a short reply on the issue may be courteous.
