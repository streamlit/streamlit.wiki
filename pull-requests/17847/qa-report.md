# QA report: hide stale copies of content that moved up

- **Date:** 2026-11-03
- **Branch:** `fix/hide-stale-moved-up-copies` (uncommitted, base `28ca9ca64c` = develop)
- **Builds compared:** branch via `make debug` (dev server, Chromium/Firefox/WebKit) vs develop via `streamlit-nightly==1.66.2.dev20261102` (production build, same app file). The nightly predates the fix and has the same render-tree code otherwise.
- **Overall status:** PASS with low-severity findings. The fix removes the shift-by-one duplicate everywhere it applies (main, sidebar, columns, tabs, expander, form, status, bordered container, fragment, spinner anchors, all non-ID element types tried). No content is hidden at rest, there are no React key warnings, and the E2E and unit tests pass. The only regressions are short mid-run layout changes in narrow patterns. Three of them are the plan's documented trade-offs; the fourth (repeated identical elements inside a shift) is worse than the plan's "as on develop" wording.

## Method

- QA app: `work-tmp/qa/stale_qa_app.py` (`?s=<scenario>`, 33 scenarios). Each scenario starts with a "QA trigger" toggle (value True) and an "Interrupt rerun" button. Flipping the toggle removes or changes content above the rest of the scenario. Multipage app: `work-tmp/qa/mpa/mpa_app.py`.
- Probe: `work-tmp/qa/qa_probe.py`. It installs a `requestAnimationFrame` sampler that records the visible `stElementContainer`s (via `checkVisibility`, with `data-stale` and the main block's height) **on every frame**, logging an entry whenever the visible sequence or height changes. Then it flips the trigger, optionally interrupts, stops, or toggles again mid-run, and waits until the app has been idle for 1.5 s. This catches single-frame hides and flashes that 100 ms sampling would miss.
- Metrics per run (content rows only; toggle, button and spinner rows excluded):
  - `dup_ms`: time during which some row label appears more often than in both the initial and final page. This is the duplicate the fix targets. Streaming text and the changing `tick N` label inflate it, so those rows are annotated.
  - `dip_ms`: time during which fewer content rows are visible than in both the initial and final page, meaning content that exists before and after the run is hidden mid-run. This is the main regression signal.
  - `height changes` / `reversals`: how often the main block height changed, and how often the row count changed direction (shrink then grow). These are the layout-jump signals.
- Runner: `work-tmp/qa/run_matrix.py <tag> <url>`. Raw timelines are in `work-tmp/qa/results/{fix,dev}_matrix.txt`, with per-run JSON and screenshots in `work-tmp/qa/results/`.

## Test plan and results

`*` marks a stale row. Heights are in px. "Same" means the timelines match develop's.

### Fix effectiveness

| ID | Scenario | develop dup_ms | fix dup_ms | Result |
|---|---|---|---|---|
| F1 | shift1 (one conditional line above 4 slow lines) | 3250 (every frame of the run) | **0** | PASS. Height drops to its final value at the first write (544 → 502) and stays there. Develop holds 544 until cleanup. |
| F2 | shift2 / shift3 (2 or 3 lines removed) | 3265 / 3250 | 3233 / 3244 | PASS (known limit). Timelines are identical to develop and still doubled. Nothing is hidden wrongly. |
| F3 | insert1 (line inserted above, shift down) | 0 | 0 | PASS, same |
| F4 | spinner (sleep inside `st.spinner` after each line) | 3266 | **0** | PASS. The spinner's stale anchor is hidden and the spinner itself still shows. |
| F5 | spinner_wrap (`st.markdown` written inside the spinner) | 3249 | **0** | PASS |
| F6 | element_types: code, json, metric, caption, info, image, latex, text, markdown | 6432, 9 height changes | **0**, 1 height change | PASS |
| F7 | heavy_shift: 3 × (`st.dataframe` without selection, `st.line_chart`) | 4916, 7 height changes (1928/1908 flapping) | 14 (one frame while a chart mounts, not a duplicate), 1 height change | PASS. Height stays at 1692 for the whole run. |
| F8 | fragment (fragment-only rerun shifts inside the fragment; identical "Frag line 4" in main) | 3350 | **0** | PASS. The main-level "Frag line 4" is never hidden. |
| F9 | fragment_run_every (0.5 s ticker with `["", "", SC, SC]` pairs, main shift) | 3798 | 4516 (only the changing `tick` label; no real duplicate) | PASS. Main lines are deduped, and fragment content is never hidden during the full run or ticker runs. |
| F10 | columns_sidebar (shift in sidebar and in a column) | 2484 | **0** | PASS |
| F11 | containers: tab, expander, form, `st.status`, bordered container | 4198 | **0** | PASS. Row count only decreases (16 → 11). |
| F12 | widgets_interleaved (`"Same note"` between text inputs) | 15 (one frame) | 0 | PASS. Widgets are untouched and ID dedup still works. |
| F13 | chat_blocks (first `st.chat_message` removed) | 1233 | 1283 | PASS (known limit). Blocks are out of scope, and the duplicate is the same as on develop. |
| F14 | chat_input: submit, then `st.write_stream` reply | same | same | PASS, same |
| F15 | MPA: page A → page B (B = A without its first line) | same | same | PASS, same. Page elements are dropped at the switch, so the rule never applies. |
| F16 | Firefox and WebKit: shift1 / spinner / dividers | shift1 3255 (FF) / 3245 (WK) | 0 / 0 / 0 hidden | PASS, same as Chromium |

### Must not hide or jump

| ID | Scenario | develop | fix | Result |
|---|---|---|---|---|
| N1 | dividers: unchanged rerun, 5 × (md, divider, "", "") with sleeps | 0 hides, 0 height changes | 0 hides, 0 height changes | PASS (also FF and WK) |
| N2 | empty_stream: unchanged rerun, `st.empty` streaming in place | 599 constant | 599 constant | PASS, same |
| N3 | write_stream: unchanged rerun | same | same | PASS |
| N4 | empty_stream_shift / write_stream_shift | 2432 / 2365 | 1200 / 1520 | PASS. During streaming the old final copy shows below the live stream on both builds. The fix hides it once the stream's content equals it. |
| N5 | spacer_pairs_shift (banner removed above `"" "" Section` × 3) | 2633 | 0 (two single-frame states) | PASS |
| N6 | banner_divider_pair (`[Saved, ---, ---, Body]` → `[---, sleep, ---, Body]`) | 2033 | 9 (one frame) | PASS. During the 1.2 s sleep the fix shows `--- \| ---* \| Body*`, which equals the final page. Develop shows three dividers. |
| N7 | error_midrun (exception after line 2) | final `L1, L2, Exception` | same final, no hide | PASS |
| N8 | stop mid-run (status-widget Stop) | final `L1, L2` | same final, no stale rows left | PASS |
| N9 | toast A, B → B | same | same | PASS |
| N10 | toggle twice (interrupt with the opposite change) | 1265 | 0 | PASS. The header comes back and nothing is doubled. |
| N11 | pending_list `[Done, P, P, P, Tail]` → `[P, P, P, P, Tail]` | no change at all (531 constant) | **one P hidden for 800 ms** (531 → 493 → 531) | **FAIL (Low, documented trade-off)**: Issue 1 |
| N12 | msg_or_empty `[Error, "", Body]` → `["", sleep, "", Body]` | 435 → 410 | **435 → 394 (1.2 s) → 410** | **FAIL (Low, documented trade-off)**: Issue 1 |
| N13 | repeated_captions_shift `[H, C, C, C, Tail]` → `[C, C, C, Tail]` | 5 rows (duplicate) for 2.4 s, then 4 | 4 → **5** → 4 rows (493 → 531 → 493) | **FAIL (Low)**: Issue 2 |
| N14 | interrupt mid-run (button rerun with the same content) | constant 544, then 502 | 544 → 502 → **544** → 502 | **FAIL (Low, documented trade-off)**: Issue 3 |
| N15 | rerun_loop (two `st.rerun()` early finishes, then a normal run) | constant 502, then 461 | 502 → 461 → **502** → 461 | **FAIL (Low, documented trade-off)**: Issue 3 |
| N16 | chat_flat (sliding window: drop the oldest message, append a new one) | 544 constant, 1617 ms duplicate | 544 → 502 → 544, no duplicate | Observation 4 |

### Automated tests

- `yarn test RenderNodeVisitor.test.tsx AppRoot.test.ts Block.test.tsx`: 169/169 passed.
- `make run-e2e-test appnode_hierarchy_test.py` (Chromium, against a `lib/streamlit/static` build newer than the fix): 10/10 passed on both runs, including `test_moved_up_content_shows_each_line_once_while_running` and `test_repeated_dividers_stay_visible_during_unchanged_rerun`.
- Logs: there are no React duplicate-key or "two children with the same key" warnings, and no uncaught errors. The only entries are known noise ("Cannot send rerun backMessage when disconnected" on load, WebSocket proxy resets when the browser closes), my intentional `ValueError`, and one "Page not found" from my own wrong probe URL.

## Issues found (ranked)

All of these happen only mid-run and need identical content (same `elementHash`) next to each other. A successful run ends in the correct page every time, and nothing stays hidden at rest.

### Issue 1: content that changes in place into a copy of its next sibling hides that sibling (Low, regression vs develop, documented limit)

- **Pattern:** `[A, D] → [D, D]` with slow work between the two writes (plan: "In `[A,D]→[D,D]`, the old `D` can hide until the run rewrites it").
- **Repro:** `?s=pending_list` and `?s=msg_or_empty` in `work-tmp/qa/stale_qa_app.py`; flip "QA trigger".
- **Expected (develop):** pending_list doesn't change at all during the run: 5 rows, height 531. msg_or_empty has one height change (435 → 410).
- **Actual (fix):** the row below the changed element disappears until the run rewrites it, then comes back:
  ```
  fix pending_list   t=230  Pending | Pending* | Pending* | Tail*            h=493  (800 ms)
                     t=1030 Pending | Pending | Pending* | Pending* | Tail*  h=531
  dev pending_list   t=233  Pending | Pending* | Pending* | Pending* | Tail* h=531
  fix msg_or_empty   t=235  (empty) | Body*                                  h=394  (1.2 s)
                     t=1470 (empty) | (empty) | Body*                        h=410
  ```
  Same in Firefox (789 ms) and WebKit (798 ms). Screenshots: `results/fix_pending_list_chromium_t0.7.png` (3 "Pending") vs `results/dev_pending_list_chromium_t0.7.png` (4 "Pending").
- **Realistic triggers:** `st.markdown(error or "")` followed by an `st.write("")` spacer with slow work in between. Also status or placeholder lists of identical captions ("Pending", "—", "N/A") whose first item resets.
- **Assessment:** inherent to rule B. At the moment `D` is written over `A`, this case can't be told apart from the intended shift `[H, D, X] → [D, X]` without knowing what the run writes next. I suggest accepting it and naming it in the PR description with the message-or-empty example.

### Issue 2: repeated identical elements inside a shifted region shrink, grow back, and shrink again (Low, regression in layout stability)

- **Pattern:** `[H, C, C, C, Tail] → [C, C, C, Tail]`, with slow work between the `C`s.
- **Repro:** `?s=repeated_captions_shift`.
- **Expected (develop):** one duplicate `C*` for the whole run (5 rows), and a single shrink at cleanup: 534 → 531 → 534 → 493.
- **Actual (fix):** right for the first segment, then the duplicate comes back for the rest of the run:
  ```
  fix t=229  C | C* | C* | Tail*        h=493   (correct, 0.8 s)
      t=1028 C | C | C* | C* | Tail*    h=531   (duplicate back, 1.6 s)
      t=2645 C | C | C | Tail           h=493
  ```
  Screenshots: `results/fix_repeated_captions_shift_chromium_t0.7.png` (4 rows) and `_t1.5.png` (5 rows).
- **Why:** the second `C` write lands on a stale `C` with the same hash, so it isn't flagged, and the next stale `C` is no longer hidden. The plan describes this case as "one D duplicate still shows (missed hide, as on develop)". In practice the page changes height two extra times (shrink, grow, shrink) where develop changes it once.
- **Assessment:** narrow. It needs at least two identical adjacent non-ID elements below removed content, with slow work between them. One obvious tweak would be to also flag a write that overwrites an occupant the visitor was hiding. But that tweak makes Issue 1 hide a row for the whole run instead of one segment (pending_list), so it's not a clear win. I suggest accepting it and correcting the plan or PR wording ("can briefly hide and then show the duplicate again").

### Issue 3: after an interrupted run, the hidden copy reappears (Low, documented limit, slightly worse than "as on develop")

- **Repro:** `?s=shift1` with the "Interrupt rerun" button pressed at 1.2 s (`--mid interrupt`), and `?s=rerun_loop` (runs that end in `st.rerun()`).
- **Actual (fix):** the duplicate is hidden during the interrupted run, then reappears when the next run rewrites the slot unchanged:
  ```
  fix  t=232  L1 | L2* | L3* | L4*          h=502
       t=1482 L1 | L2* | L2* | L3* | L4*    h=544   (next run, duplicate back for 1.6 s)
       t=3082 L1 | L2 | L3 | L4*            h=502   (hidden again once the new run passes the region)
  dev  544 the whole run, with a duplicate every frame, then 502
  ```
  rerun_loop gives the same pattern (502 → 461 → 502 → 461).
- **Assessment:** the plan calls this "a missed hide, not a regression". Strictly speaking, it adds two height changes compared with develop's constant duplicate. That's minor, and it happens once per interrupted run.

### Observation 4: sliding windows shrink and then grow back instead of showing a duplicate (informational)

- **Repro:** `?s=chat_flat` (flat markdown history, oldest message dropped, new one appended at the end).
- **Behavior:** the fix shows `M1 | M2* | M3* | M4*` (height 502) until the run appends `M5` (height 544). Develop keeps the height at 544 by showing `M1` twice.
- **Assessment:** this follows from hiding the stale copy. Content below the window moves up and then back down. No change is needed. Chat apps that use `st.chat_message` are blocks and aren't affected (F13).

## Pre-existing behavior (not caused by this change, identical on develop)

- Shift by 2 or more slots still doubles content (F2).
- Block-level duplicates: `st.chat_message` history shift (F13), and a one-frame duplicate fragment container when a fragment block moves up (F9).
- On a multipage switch, the entrypoint footer disappears until the new page's run reaches it (F15).
- While a placeholder or `st.write_stream` is streaming, the old final text shows below the live stream (N4). The fix shortens this on the shifted variant.
- Apps whose runs always end with `st.rerun()` never get stale cleanup, so leftover stale copies stay until a run finishes normally (N15). This is unrelated to the fix.

## Notes

- **Scope:** I checked develop behavior with the nightly build rather than by disabling the skip, so I didn't touch any tracked or scratch frontend code. The nightly is a production build, so frame timing differs slightly from dev mode. Every compared scenario is driven by sleeps of 300 ms or more, so this doesn't affect the conclusions.
- **Probe fix:** with a top-level `st.chat_input`, main content isn't inside `[data-testid="stMain"]`. The probe now selects every `stElementContainer` under `stAppViewContainer`, minus `stBottom`, and chat_input was re-run with it.
- **Not tested:** `st.dialog` contents (fragment plus block, covered by F8 and the unit tests), custom components, `st.audio`/`st.video` playback across a hide, and the compile-error-after-interrupt path where stale nodes stay at rest. I reasoned through that last one: the rule only hides a copy whose previous sibling shows identical content, so at rest it can only drop a duplicate.
- **E2E coverage:** only Chromium was run. The two new tests use 1 s sleeps with `timeout=1` immediate checks, and they passed in both local runs.

## Artifacts

- App: `work-tmp/qa/stale_qa_app.py`; multipage app: `work-tmp/qa/mpa/mpa_app.py`.
- Probe and runner: `work-tmp/qa/qa_probe.py`, `work-tmp/qa/run_matrix.py`.
- Timelines: `work-tmp/qa/results/fix_matrix.txt`, `work-tmp/qa/results/dev_matrix.txt`; per-run JSON: `work-tmp/qa/results/<tag>_<scenario>[_<mid>]_<browser>.json`.
- Mid-run screenshots: `work-tmp/qa/results/{fix,dev}_shift1_chromium_t1.5.png`, `{fix,dev}_pending_list_chromium_t0.7.png`, `{fix,dev}_repeated_captions_shift_chromium_t{0.7,1.5}.png`, `{fix,dev}_banner_divider_pair_chromium_t0.8.png`; final-state screenshots: `*_final.png`.
- E2E logs: `work-tmp/qa/e2e_appnode_hierarchy.log`, `work-tmp/qa/e2e_appnode_hierarchy_run2.log`.
