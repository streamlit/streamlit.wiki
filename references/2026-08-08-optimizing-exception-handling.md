# Optimizing exception handling (public API)

Research notes on unifying Streamlit public-API exceptions into shared types.
Started as a follow-up roadmap after introducing `StreamlitValueError`; the
high-volume reusable clusters have now shipped, and remaining one-offs carry
a kebab-case `error_id` for telemetry.

**Scope:** user-facing `st.*` surface — `lib/streamlit/elements/`, `commands/`,
`navigation/`, `runtime/caching/`, plus shared helpers like `runtime/state/widgets.py`
and layout validators. Internal runtime / server errors are out of scope unless they
leak into the public API.

**Authoritative guidance for new code:** `lib/streamlit/AGENTS.md` → Exception handling.

**Snapshot (2026-08-29, after [#16707](https://github.com/streamlit/streamlit/pull/16707)).**
Counts are AST `raise` sites on `origin/develop` (includes qualified names such as
`errors.StreamlitValueError(...)`, and bare `raise ValueError` without a call).
Public-API dirs = `elements/`, `commands/`, `navigation/`, `runtime/caching/`.
Custom-exception centralization and unused-class notes:
[Custom exception centralization inventory](#custom-exception-centralization-inventory)
and [Unused vs keep](#unused-vs-keep). Every production
`StreamlitAPIException(...)` now passes `error_id` (the
`_UNTAGGED_STREAMLIT_API_EXCEPTION_SITES` allowlist is gone). Remaining native
`ValueError` / `TypeError` / `RuntimeError` / `ImportError` leaks:
[Native and external exception types](#native-and-external-exception-types).

| Metric | Public-API dirs | All `lib/streamlit` |
|---|---|---|
| Bare `raise StreamlitAPIException` | 74 (all tagged; was 81 / originally ~176) | 118 (all tagged; was 131) |
| `raise StreamlitValueError` | 83 (was 78) | 89 (was 84) |
| `raise StreamlitInvalidParameterTypeError` | 43 (was 33) | 46 (was 34) |
| `raise StreamlitMissingRequiredParameterError` | 22 (was 20) | 25 (was 22) |
| `raise StreamlitInvalidLayoutContextError` | 12 | 15 (was 14; fragment initial-load APIs) |
| `raise StreamlitIncompatibleParametersError` | 13 (was 8) | 15 (was 9) |
| `raise StreamlitValueOutOfRangeError` | 8 | 8 |
| `raise StreamlitInvalidMinMaxError` | 3 | 3 |
| Untagged `StreamlitAPIException` | **0** — inventory test fails if any production constructor omits `error_id` | **0** |
| Native builtin `raise` sites (excl. vendor / hello / templates) | — | **265** (`RuntimeError` 79, `NotImplementedError` 60, `ValueError` 46, `KeyError` 31, `TypeError` 24, `AttributeError` 16, plus a handful of `FileNotFoundError` / `ImportError` / `ModuleNotFoundError`). Most should stay native; leftover user-facing sites are config / `st.App` / optional deps |

`time_widgets.py` has **no** remaining bare `StreamlitAPIException` (was 8).
`commands/navigation.py` leftover uniqueness / default-page policy raises
carry `error_id` (`navigation-duplicate-url-pathname`,
`navigation-multiple-default-pages`, `navigation-external-only-pages`).
Slider datetime values outside the JS-safe interval now raise
`StreamlitJSNumberBoundsError` (was an untagged `StreamlitAPIException`).

> **Updated 2026-12-16.** 1.68 exception rates and a fresh all-version command
> export are in
> [Post-1.68 production snapshot](#post-168-production-snapshot-2026-12-16),
> with a new
> [Highest ROI remaining work](#highest-roi-remaining-work-2026-12-16) list.
> Corrections: bare `ImportError` on dataframe commands is not last-command
> bleed, and `TypeError:<kwarg>` labels record parameter names of app and
> third-party functions (3,740 labels in 13 days). Duplicate identity and
> session-state rates are unchanged. P1.2 shipped in
> [#17646](https://github.com/streamlit/streamlit/pull/17646). P0.7, P1.10,
> P1.11, P1.12, P1.6c, and the P1.14 typed error shipped in
> [#18400](https://github.com/streamlit/streamlit/pull/18400) (merged
> 2026-12-16, first released in 1.69); review them with the first 1.69 export.
>
> **Updated 2026-10-15.** 1.65 + 1.66 exception rates and a fresh all-version
> command export are in
> [Post-1.65 production snapshot](#post-165-production-snapshot-2026-10-15).
> `TypeError:use_column_width` fell from 0.07644% to 0.00044% after
> [#16999](https://github.com/streamlit/streamlit/pull/16999). The icon IDs from
> [#16900](https://github.com/streamlit/streamlit/pull/16900) sum to about the
> old `invalid-emoji` rate, and `invalid-emoji-shortcode` is 0.00072%.
> Duplicate identity, session-state, and page-not-found rates are unchanged.
> The 1.63 section below stays the pre-fix baseline.
>
> **Updated 2026-09-10.** The post-migration production snapshot and
> [PR queue](#pr-queue) below synthesize the 1.63 telemetry export, the
> all-version exception × command export, three independent audits, and a live
> code/doc/embedded-skill pass. Queue status includes merged icon-classification
> PR [#16900](https://github.com/streamlit/streamlit/pull/16900). The queue is
> the only ranked implementation list in this document.

## How an agent should use this file

1. Read [Telemetry caveats](#telemetry-caveats), the
   [Post-1.68 production snapshot](#post-168-production-snapshot-2026-12-16),
   [Queue playbook](#queue-playbook), and the relevant analysis below.
2. Take the next open item in
   [Highest ROI remaining work](#highest-roi-remaining-work-2026-12-16).
   Do not pick by the historical rank column. Skip a row whose dependency has
   not landed or whose product gate is still open.
3. Keep one concern per PR and target **under 1,000 changed lines**. Split
   implementation from a later behavior change when telemetry is the
   prerequisite.
4. Preserve fail-fast behavior for state desynchronization, duplicate user
   keys, navigation ambiguity, and invalid data round-trips.
5. For telemetry suffixes, use bounded literals only. Never include paths,
   widget keys, page names, labels, raw values, schemas, callable names, or
   user-defined class names.
6. Add a regression test first, run targeted tests, then `make check`. Run E2E
   through `make run-e2e-test <file>` when a visible fallback changes.
7. Update this file's **Status** cell in the wiki: `In progress` with the
   streamlit PR link when opened; `Implemented` with the PR link when merged.
   Wiki updates are a separate commit on `streamlit/streamlit.wiki` `master`.

**Status values** (keep every row):

- **Not started** — ready to implement.
- **Decision needed** — product or compatibility semantics must be approved
  before implementation.
- **Blocked** — evidence or a reproduction is required; record the exact
  unblock condition in the gate cell.
- **In progress** — actively being worked on; include the PR or branch link.
- **Implemented** — merged; include the PR link.
- **Won't do** — declined, obsolete, or too low-value; record why.

## Post-migration production snapshot (1.63)

Outcomes on 1.65 and 1.66 are in
[Post-1.65 production snapshot](#post-165-production-snapshot-2026-10-15).
This section remains the pre-fix baseline.

The 1.63 export contains 6,075 exception labels. Only 325 rows contain all
seven daily values, so seven-day summaries below use `sum(values) / 7`;
averaging only the days present overstates the sparse long tail. The separate
exception × command export contains 2,783 rows across all Streamlit versions.

### Telemetry caveats

- `pct_apps` rows overlap. Adding labels or commands does not produce a unique
  affected-app percentage.
- The command dimension is the last tracked `gather_metrics` command. Generic
  builtins can come from later user code; dedicated Streamlit types and
  `MediaFileStorageError` are more trustworthy.
- The command export drops thin rows. A label spread across many commands
  keeps little command-row mass (on 1.68, `NameError` is 0.753% of apps but
  0.009% of command rows). A builtin whose rows concentrate on one command is
  a signal, not bleed. Compare its command mix with `NameError`'s before
  dismissing it (see the post-1.68 `ImportError` correction).
- Labels change at 1.69 ([#18400](https://github.com/streamlit/streamlit/pull/18400)).
  `TypeError:<kwarg>` / `:missing:<param>` exist only for Streamlit command
  calls, some bare `ImportError`s gain a module suffix, and
  `custom-component-missing-pyarrow` is gone. Compare those labels across the
  1.68 → 1.69 boundary as totals (bare plus suffixed), not label by label.
- The 1.63 export has no command dimension, while the command export mixes
  versions. Command mappings below are directional.
- The CSV omits dates and does not prove `array_agg` ordering. Unrelated top
  labels move together, so first-to-last slopes are not incident trends without
  version-specific page-run denominators.

### What the migration accomplished

- Bare `StreamlitAPIException` is approximately **0.00040%** per day after
  zero-filling. The export contains 62 tagged one-off IDs. The production AST
  inventory has no untagged constructor, so the tiny residual is most likely
  ecosystem or user code constructing the public base directly.
- Legacy bare state/page/layout buckets drain as their typed replacements fill;
  the combined all-version command rows are mostly stable.
- Retired labels such as `StreamlitSetPageConfigMustBeFirstCommandError`,
  `StreamlitInvalidColumnGapError`, `StreamlitColumnNotFoundError`,
  `StreamlitColorLengthError`, and `StreamlitInvalidSizeError` have zero rows in
  1.63.
- The remaining leverage is behavior, remediation messages, documentation,
  agent guidance, and targeted measurement—not another broad exception-class
  consolidation pass.

### Highest-signal actionable labels

| Exception or cluster | 1.63 seven-day mean | Main action |
|---|---:|---|
| Top-level `AttributeError:<attribute>` | 0.16924% across 1,213 names | Shipped message-only in [#16912](https://github.com/streamlit/streamlit/pull/16912). 1.65+1.66 sum is 0.16798% across 1,474 names |
| `StreamlitDuplicateElementId` | 0.15434% | Explain stable keys; investigate non-selection Plotly |
| `StreamlitWidgetAlreadyInstantiatedError` | 0.12764% | Message shipped in [#17016](https://github.com/streamlit/streamlit/pull/17016). 0.11689% on 1.65+1.66 |
| `StreamlitDuplicateElementKey` | 0.08283% | Keep fail-fast; make app-wide key scope explicit |
| `TypeError:use_column_width` | 0.07644% | Shipped no-op in [#16999](https://github.com/streamlit/streamlit/pull/16999). 0.00044% on 1.65+1.66 |
| `StreamlitSecretNotFoundError:no-secrets-found` | 0.06514% | Split access operation before optional fallback |
| `StreamlitPageNotFoundError` | 0.06469% | Keep fail-fast; improve navigation guidance |
| `MediaFileStorageError` | 0.05171% | Add bounded operation/cause telemetry |
| `TypeError:missing:spec` | 0.02327% | Small skill reminder; public signature/docs are clear |
| `StreamlitInvalidLayoutContextError` | 0.01839% | Keep dominant form/button cases fail-fast |
| `StreamlitAPIException:invalid-emoji` | 0.01706% | Split shipped in [#16900](https://github.com/streamlit/streamlit/pull/16900). Cluster total on 1.65+1.66 is 0.01635%; shortcode is 0.00072% |
| `navigation-duplicate-url-pathname` | 0.01611% | Document app-global uniqueness + name both collisions |
| `StreamlitInvalidMinMaxError` | 0.01380% | Use as pre-[#16716](https://github.com/streamlit/streamlit/pull/16716) baseline |
| `StreamlitMixedNumericTypesError` | 0.01364% | Split reasons before any float promotion |
| `logo-invalid-image` | 0.01293% | Measure causes; fallback is product-gated |
| `data-editor-incompatible-column-type` | 0.01037% | Keep fail-fast; document compatibility |
| `invalid-streamlit-command` | 0.00910% | Reuse top-level command suggestions on containers |
| `chat-failed-loading-avatar-image` | 0.00706% | Optional initials fallback |
| `styler-exceeds-max-elements` | 0.00517% | Clarify whole-frame limit; fallback is product-gated |
| `ModuleNotFoundError:streamlit.runtime.scriptrunner.magic_funcs` | 0.00204% | Reproduce and remove injected submodule import |

Important command fingerprints from the earlier all-version export. Refreshed
shares from the 2026-10-15 export are in
[Post-1.65 production snapshot](#post-165-production-snapshot-2026-10-15):

- Duplicate auto-ID: `button` ~25%, `plotly_chart` ~24%, `selectbox` ~10%,
  `text_input` ~9% of summed command rows.
- Duplicate user key: `button` ~31%, `selectbox` ~14%, `text_input` ~9%.
- `MediaFileStorageError`: `image` ~87.5%, `video` ~7%, `audio` ~5.5%.
- `StreamlitPageNotFoundError`: `page_link` ~47%, `Page` ~29%,
  `switch_page` ~23%.
- Invalid layout context: `button` ~40%, `form_submit_button` ~38%,
  `download_button` ~10%.

The optional-dependency docstrings are already explicit:
`st.plotly_chart` requires Plotly and `st.pyplot` requires Matplotlib; both show
`pip install streamlit[charts]`. `st.columns` also clearly requires `spec`.
Only concise embedded-skill reminders are justified for those items.

## Post-1.65 production snapshot (2026-10-15)

Two exports pulled on 2026-10-15. 1.65 was released on 2026-10-02 and 1.66 on
2026-10-14, so the version-filtered export is almost entirely 1.65. 1.66-only
effects (network-path rejection, the `hasattr` import fix, startup secrets
logging) are not separable yet.

| Export | Filter | Rows | Array length |
|---|---|---:|---|
| Exception only | Streamlit 1.65 + 1.66 | 7,593 | max 11; 87 labels have all 11 |
| Exception × command | All versions, last week | 2,608 | max 5; 407 rows have all 5 |

Means below use `sum(values) / window`, with missing days as zero. Same rule as
the 1.63 snapshot (`/ 11` and `/ 5`). `pct_apps` rows still overlap.

### How to read these two files together

- Read **rates** from the 1.65 + 1.66 file. Read **composition** from the
  command file, and only for labels that still exist on 1.65 + 1.66.
- One of the 11 version-filtered buckets is about 2–4% of a typical bucket on
  unrelated high-volume labels. The top builtins move together (correlation
  about 0.95). Dropping that bucket lifts every level by about 9% and changes
  no conclusion below. Day-to-day slopes are still denominator noise.
- The command file mixes every version still running that week. Its highest
  rows include labels current releases no longer emit. Ranking it by raw
  `pct_apps` reopens finished work. Bare `StreamlitAPIException` on
  `session_state.set_item` / `set_attr` sits next to
  `StreamlitWidgetAlreadyInstantiatedError` on the same commands: the bare
  label is pre-1.65 traffic. On 1.65 + 1.66, bare `StreamlitAPIException` is
  **0.00025%** (was 0.00040%). `TypeError:use_column_width` is still on `image`
  in the all-version file and is **0.00044%** on 1.65 + 1.66.
  `StreamlitSetPageConfigMustBeFirstCommandError` is present on all 5 command
  days and has **zero** rows on 1.65 + 1.66, as do
  `StreamlitInvalidColumnGapError`, `StreamlitColumnNotFoundError`,
  `StreamlitColorLengthError`, and `StreamlitInvalidSizeError`.
- Allowlisted `ModuleNotFoundError:<package>` is any import of that package in
  the app. `ModuleNotFoundError:plotly` is 0.177% and `matplotlib` is 0.071%
  on 1.65 + 1.66, but the command file attributes plotly to `plotly_chart` at
  a negligible rate and has **no** matplotlib rows. Those labels are app-level
  imports, which is why P1.6b stays a one-line skill reminder.
  `ModuleNotFoundError:pyarrow` (0.00284%, plus `pyarrow.lib` 0.00115%) does
  show up on `dataframe` / `table`.
- `invalid-streamlit-command` is 0.00983% on 1.65 + 1.66 and almost absent from
  the command file. Container `__getattr__` fires before a `gather_metrics`
  command is recorded. P0.3 cannot be scoped from the command export.
- Generic `ImportError` / `ValueError` / `TypeError` on `dataframe` in the
  command top-25 are last-command bleed. **Corrected 2026-12-16** for
  `ImportError`: it concentrates on dataframe commands and is not bleed; see
  [Post-1.68 production snapshot](#post-168-production-snapshot-2026-12-16).
  Bare `ImportError` on 1.65 + 1.66 is
  0.895%, the same class of user-code failure as bare `ModuleNotFoundError`
  (1.307%) and `NameError` (0.898%).

### Tracked labels against the 1.63 baseline

| Label | 1.63 mean | 1.65+1.66 mean | Reading |
|---|---:|---:|---|
| `AttributeError:<attribute>` sum | 0.16924% (1,213 names) | 0.16798% (1,474 names) | Stable. [#16912](https://github.com/streamlit/streamlit/pull/16912) is message-only, so the rate was not expected to fall. The extra names are the longer window's sparse tail |
| `StreamlitDuplicateElementId` | 0.15434% | 0.14797% | Stable |
| `StreamlitWidgetAlreadyInstantiatedError` | 0.12764% | 0.11689% | Stable. [#17016](https://github.com/streamlit/streamlit/pull/17016) improved the message |
| `StreamlitDuplicateElementKey` | 0.08283% | 0.09034% | Stable |
| `TypeError:use_column_width` | 0.07644% | 0.00044% | Confirmed [#16999](https://github.com/streamlit/streamlit/pull/16999). About 99% down |
| `StreamlitSecretNotFoundError:no-secrets-found` | 0.06514% | 0.04429% | Lower. Different version mix; no identified behavior change. `failed-parsing-secrets-file` is a separate 0.00925% |
| `StreamlitPageNotFoundError` | 0.06469% | 0.06351% | Stable |
| `MediaFileStorageError` | 0.05171% | 0.07702% | One bucket is 0.237% and one thin bucket is 0.039%. The other nine are 0.046–0.088%, overlapping the 1.63 mean. The thin bucket stays high while unrelated labels dip (media/anchor ratio ~1.07 there vs ~0.04 on a normal bucket) |
| `TypeError:missing:spec` | 0.02327% | 0.02266% | Stable. Still 100% `columns` |
| `StreamlitInvalidLayoutContextError` | 0.01839% | 0.02000% | Stable |
| `StreamlitAPIException:invalid-emoji` | 0.01706% | 0.00849% | Split by [#16900](https://github.com/streamlit/streamlit/pull/16900). Cluster total below |
| `navigation-duplicate-url-pathname` | 0.01611% | 0.01243% | Same order of magnitude. Still 100% `navigation`. P1.2 unchanged |
| `StreamlitInvalidMinMaxError` | 0.01380% | 0.01333% | Flat. Slider swap ([#16716](https://github.com/streamlit/streamlit/pull/16716)) and number-input inverted bounds ([#16895](https://github.com/streamlit/streamlit/pull/16895)) offset. The all-version command mix is still 90% `slider` because pre-1.64 apps remain |
| `StreamlitMixedNumericTypesError` | 0.01364% | 0.01396% | Stable. Command file is 100% `number_input`. P1.3 still has to split reasons; this export does not |
| `logo-invalid-image` | 0.01293% | 0.01117% | Stable. `logo-invalid-icon-image` is 0.00019% |
| `data-editor-incompatible-column-type` | 0.01037% | 0.00879% | Stable |
| `invalid-streamlit-command` | 0.00910% | 0.00983% | Stable. Still P0.3 |
| `chat-failed-loading-avatar-image` | 0.00706% | 0.00815% | Stable. Still 100% `chat_message` |
| `styler-exceeds-max-elements` | 0.00517% | 0.00305% | Still small. P1.5 unchanged |
| `magic_funcs` module | 0.00204% | 0.00133% | Still small. P1.7 still blocked on a reproduction |
| Bare `StreamlitAPIException` | 0.00040% | 0.00025% | Still a residual. 77 tagged `StreamlitAPIException:<error_id>` rows (was 62) |

Icon cluster after [#16900](https://github.com/streamlit/streamlit/pull/16900),
sum **0.01635%** versus the old single `invalid-emoji` label at 0.01706%:

| Label | 1.65+1.66 mean | Share of cluster |
|---|---:|---:|
| `invalid-emoji` | 0.00849% | 52% |
| `invalid-icon` | 0.00392% | 24% |
| `invalid-material-icon` | 0.00319% | 20% |
| `invalid-emoji-shortcode` | 0.00072% | 4% |
| `invalid-image` | 0.00003% | ~0% |

The cluster total matches the old label (0.01635% vs 0.01706%).
Empty/whitespace no longer raises, and the remaining volume is icons that are
still invalid. Shortcode volume does not justify P3.3.
URL-shaped image icons are effectively absent. All-version command shares for
the remaining emoji/icon/material labels are spread across `button`, `Page`,
status messages (`toast`, `info`, `success`, `warning`), and `page_link`.
There is no single command to special-case.

`AttributeError:<attribute>` composition, sum 0.16798%. Names that
[#16912](https://github.com/streamlit/streamlit/pull/16912) already maps to a
removed-API message are **0.02781%** (17% of the sum), led by
`experimental_rerun` (0.01171%) and `cache` (0.00949%), then
`experimental_get_query_params` (0.00245%). Frequent typos such as `sucess`,
`tittle`, `colums`, `column`, `cache_resources`, and `select_box` already get
a suggestion. `st.session` (0.00249%) does not: `session_state` fails the
length filter (ratio 0.70, length delta 6). That is a one-line explicit
mapping if anyone touches the suggester; it is below the volume that would
earn a queue row.

### Other labels now large enough to notice

These were outside the 1.63 actionable table. None of them need a new exception
class. Messages for width, height, bounds, and read-only session state already
say what to do.

| Label | 1.65+1.66 mean | Command mix (all versions) |
|---|---:|---|
| `StreamlitInvalidParameterTypeError:value` | 0.01303% | `slider` 44%, `metric` 39%, `date_input` 16%. Separate from mixed numeric types |
| `UnidentifiedImageError` | 0.01225% | 100% `image`. PIL could not identify bytes. Sits beside `MediaFileStorageError`, not inside it |
| `StreamlitValueBelowMinError` | 0.01103% | `number_input` 81%, `date_input` 13%, `slider` 7% |
| `StreamlitInvalidWidthError` | 0.01055% | Spread: `button` 20%, `image` 19%, `dataframe` 18%, then many commands |
| `StreamlitSecretNotFoundError:failed-parsing-secrets-file` | 0.00925% | No command row. Secrets load before a tracked command |
| `StreamlitDefaultNotInOptionsError` | 0.00905% | `multiselect` 89%, `segmented_control` 7%, `pills` 4%. Selectbox uses the index/range errors instead |
| `StreamlitValueAssignmentNotAllowedError` | 0.00903% | `button` 34%, `data_editor` 20%, `file_uploader` 17%, `form` 15%, `download_button` 9%. Read-only keys; [#17016](https://github.com/streamlit/streamlit/pull/17016) already explains them |
| `StreamlitDataframeConversionError` | 0.00895% | `dataframe` 61%, `table` 13%, `bar_chart` 11%, `data_editor` 7% |
| `StreamlitValueAboveMaxError` | 0.00769% | `number_input` 78%, `slider` 12%, `date_input` 10% |
| `StreamlitInvalidHeightError` | 0.00651% | `dataframe` 38%, `iframe` 30%, `container` 15% |
| `snowflake-missing-connection-config` | 0.00650% | 100% `connection` |
| `download-button-invalid-binary-data-format` | 0.00525% | 100% `download_button` |
| `chart-column-not-found` | 0.00525% | `bar_chart` 61%, `line_chart` 31% |
| `TypeError:use_container_width` | 0.00165% | Scattered. Too small for a `use_column_width`-style shim |

`number_input` is the numeric hotspot: mixed types, below-min, and above-max
are mostly that command. Keep all three fail-fast. P1.3 is still only the
mixed-type reason split.

`StreamlitInvalidParameterTypeError:*` sums to 0.02388% (19 parameters),
`StreamlitValueError:*` to 0.02836% (35 parameters), and
`StreamlitMissingRequiredParameterError:*` to 0.00519%. The typed migration
is doing the counting it was meant to do.
`StreamlitIncompatibleParametersError` is 0.00027%.

### Command fingerprints (all versions, 5-day export)

Shares are of summed command rows. Duplicate-ID and duplicate-key mixes match
the previous export. Layout and page-not-found mixes moved enough to replace
the old quotes.

- Duplicate auto-ID: `button` 27%, `plotly_chart` 24%, `selectbox` 11%,
  `text_input` 9%, `download_button` 5%, `number_input` 4%.
- Duplicate user key: `button` 31%, `selectbox` 13%, `text_input` 9%,
  `checkbox` 5%, `download_button` 5%.
- Widget already instantiated: `session_state.set_item` 64%,
  `session_state.set_attr` 36%.
- `MediaFileStorageError`: `image` 84%, `audio` 9%, `video` 8%.
- `StreamlitPageNotFoundError`: `page_link` 39%, `Page` 34%,
  `switch_page` 27%.
- Invalid layout context: `form_submit_button` 50%, `button` 31%,
  `download_button` 9%, `form` 6%, `rerun` 2%. Submit-outside-form is the
  largest case. Previous export was roughly button 40% / submit 38% / download
  10%.
- `TypeError:missing:label` (0.02161% on 1.65 + 1.66) is spread across
  `text_input`, `button`, `selectbox`, and the other labeled widgets. It is
  ordinary missing-argument usage, same disposition as `missing:spec`.

### Highest ROI remaining work (2026-10-15)

Superseded by
[Highest ROI remaining work (2026-12-16)](#highest-roi-remaining-work-2026-12-16).
Kept as the record of the October ordering.

The rank column below is the historical order. It was not renumbered.
Follow this list for what to do next. "Can do" means the row is unblocked:
fail-fast stays in place, and product-gated fallbacks stay gated.

**Do now**

1. **Finish P0.6** ([#17180](https://github.com/streamlit/streamlit/pull/17180)).
   Still the largest Streamlit-owned labels: duplicate auto-ID 0.14797%
   (`button` 27%, `plotly_chart` 24%, `selectbox` 11%, `text_input` 9%) and
   duplicate key 0.09034% (`button` 31%, `selectbox` 13%, `text_input` 9%).
   The live messages still only say to pass a unique `key`, or to make that
   key unique. They do not say that user keys are app-wide, and they do not
   explain identical Plotly figures across tabs or columns. This shortens the
   fix. It will not remove the errors. Do not fold P3.7 into the same PR.
2. **P1.2, then P0.3.** Both are unblocked message fixes at about 0.01%.
   P1.2 is `navigation-duplicate-url-pathname` at 0.01243%, still 100%
   `navigation`: name both colliding pages and document app-global uniqueness.
   P0.3 is `invalid-streamlit-command` at 0.00983%. P0.1 has shipped, so the
   container/sidebar suggestions can reuse it. The command export cannot see
   this label; do not wait for a command split.

**Do after those, still unblocked**

3. **P1.5** styler message. Real guidance, small rate (0.00305%). A short PR
   after the 0.01% message fixes, not before them.
4. **P0.5a** media-file reason telemetry. The image-storage incident is one
   unsuffixed `MediaFileStorageError` bucket at 0.237%, on top of a
   0.046–0.088% baseline that is still mostly `image` (84%). Measurement only.
   It earns its place over unmeasured cleanups because that spike cannot be
   diagnosed today. Keep `UnidentifiedImageError` (0.01225%, all `image`) as
   its own label. Name an owner and the follow-up row (P3.6) in the PR.
   P0.5b can follow in parallel; it does not reduce errors by itself.

**Leave gated, even though the rates are larger**

- Session state writes, 0.11689% plus read-only assignment 0.00903%. The
  [#17016](https://github.com/streamlit/streamlit/pull/17016) messages are in
  this window and the rate held. Further recovery stays a non-priority.
- Page not found, 0.06351%. The message already names the missing file and the
  path rule. Keep fail-fast. No new row.
- Missing secrets, 0.04429%, plus parse failures 0.00925%. The direct
  reduction is P3.5 (optional `.get` / membership). That needs product
  approval. P1.4 only splits labels.
- Mixed `number_input`, 0.01396%, 100% that command. P1.3 is the measurement.
  P3.4 stays decision-needed. The flat `StreamlitInvalidMinMaxError` total
  (0.01333%) is the slider swap offsetting the number-input bounds check.
- Layout context, 0.02000%, now 50% `form_submit_button`. Keep raising.
- Image placeholder, logo fallback, chat-avatar fallback, styler fallback.
  Product approval. P3.3 emoji shortcodes at 0.00072% do not clear a start.

**Do not start from this export**

- P1.9, P2.*, P4.*: no supporting volume here. P1.9 can wait behind the list
  above even though it is small.
- P1.6a / P1.6b: `missing:spec` is ordinary missing-argument usage, and the
  Plotly/Matplotlib `ModuleNotFoundError` labels are app-level imports.
- P3.3 from volume alone. A product ask can reopen it.
- Another exception class. Width, height, bounds, defaults, and read-only keys
  already have a type and a message that states the correction.

## Post-1.68 production snapshot (2026-12-16)

Two exports pulled on 2026-12-16. 1.68.0 was released on 2026-12-01, and both
files have 13 buckets. The command export was described as last week's, but its
13 buckets suggest it covers the same two weeks.

| Export | Filter | Rows | Array length |
|---|---|---:|---|
| Exception only | Streamlit 1.68 | 6,812 | max 13; 216 labels have all 13 |
| Exception × command | All versions | 3,696 | max 13; 269 rows have all 13 |

Means use `sum(values) / 13`, with missing days as zero. `pct_apps` rows still
overlap.

### How to read these two files together

- **Level shift.** The three bare anchors (`ModuleNotFoundError` 1.036%,
  `ImportError` 0.808%, `NameError` 0.753%) are at 0.838× their 1.65 + 1.66
  level, and unrelated labels move by similar amounts. The table below divides
  each ratio by 0.838. Read normalized changes within about ±20% as stable.
- The first three buckets are an adoption ramp (bare `ModuleNotFoundError`
  0.75–0.85%, then 0.90–1.36%), and later buckets show a weekly cycle.
  Day-to-day slopes are still noise.
- The command export still mixes versions and still contains retired labels
  (`StreamlitSetPageConfigMustBeFirstCommandError`, bare
  `StreamlitAPIException` on `session_state.set_item`). Read composition only.
- Thin rows are dropped, so concentration on one command is evidence (see
  [Telemetry caveats](#telemetry-caveats)).

### Bare `ImportError` on dataframe commands is not bleed

This corrects the 1.65 reading.

- Bare `ImportError` has 0.150% of command-row mass. `NameError` has 0.009%
  and `KeyError` 0.029%, at similar or larger total rates. 83% of the
  `ImportError` rows are on `dataframe` (65%), `table` (7%), `write` (7%), and
  `data_editor` (4%). Against `NameError`'s command mix, `dataframe` is 5.2×
  over-represented, `table` 6.8×, and `data_editor` 7.9×. The
  `ImportError` × `dataframe` row (0.097%) is the second-largest row in the
  export, after `StreamlitWidgetAlreadyInstantiatedError` ×
  `session_state.set_item`.
- One confirmed mechanism: pandas runs queued Styler functions only when
  Streamlit computes the Styler inside the command. `Styler.background_gradient`
  and `Styler.bar(cmap=...)` then need matplotlib, which is only in the
  `streamlit[charts]` extra. pandas raises an `ImportError` without a module
  `name` (pandas 3: `Missing optional dependency 'matplotlib'.
  Styler.background_gradient requires matplotlib. ...`; pandas 2:
  `background_gradient requires matplotlib.`), so `format_uncaught_exception`
  leaves it unsuffixed. The embedded skill's GOOD Styler example used
  `background_gradient` until
  [#18345](https://github.com/streamlit/streamlit/pull/18345) (merged
  2026-12-14, after this window).
- A second plausible source is a broken pyarrow import on the first Arrow
  command (for example a NumPy ABI mismatch, which also raises a nameless
  `ImportError`). The export cannot separate the two. P1.10 adds the suffixes
  that can, and the 1.69 export doubles as the check for #18345.

### `TypeError:<kwarg>` labels record app-defined parameter names

- 3,740 distinct `TypeError` labels in 13 days: 2,767 `TypeError:<kwarg>`
  and 972 `TypeError:missing:<param>`. `_UNEXPECTED_KWARG_RE` and
  `_MISSING_ARG_RE` match any function's message, so most labels name
  parameters of LLM clients (`temperature`), solvers (`lowBound`), pandas
  (`missing:excel_writer`), or the app's own functions.
- That breaks the bounded-literal rule in step 5 above and the
  `format_uncaught_exception` docstring ("Does not append user values"). It
  also buries the Streamlit labels in a long tail.
- P0.7 restricts the suffix to binding failures of Streamlit commands.
  `gather_metrics` sees those at its own call boundary (the `TypeError` has no
  traceback frame below the wrapper), so other `TypeError`s can stay bare.

Streamlit-attributable `TypeError` labels on 1.68. Each is below 5% of the
pre-shim `use_column_width` volume (0.07644%), so none earns a shim:

| Label | 1.68 mean | Command mix (all versions) | Reading |
|---|---:|---|---|
| `TypeError:key` | 0.00445% | `_html` (`components.v1.html`) 37%, `audio` 9%, `markdown` 7%, `metric` 6% | `components.v1.html` has no `key` |
| `TypeError:height` | 0.00381% | `image` 38%, `html` 20%, `text_input` 9% | `st.html` has no `height` |
| `TypeError:unsafe_allow_html` | 0.00278% | `html` 57%, headings and status messages | `st.html` needs no flag |
| `TypeError:width` | 0.00257% | `logo` 77% | `st.logo` sizes with `size=` |
| `TypeError:scrolling` | 0.00212% | `iframe` 100% | `st.iframe` has no `scrolling` |
| `TypeError:theme` | 0.00195% | `dataframe` 78% | Chart `theme=` used on `st.dataframe` |
| `TypeError:agent_props` | 0.00083% | `columns` 63%, `tabs` 37% | `streamlit-nested-layout` replaces private `DeltaGenerator._block` with a signature that lacks `agent_props` (1.67+) |
| `TypeError:divider` / `size` | ~0.001% each (all versions) | `columns`, headings, `button`, `image` | 1.68 parameters on older versions, or on commands without them |

The `components.v1.html` / `iframe` deprecation and the embedded skill both
point to `st.iframe` / `st.html` without saying that `scrolling`, `key`,
`height`, and `unsafe_allow_html` do not carry over. P1.6c adds that mapping.

**Parameter demand.** Unsupported-kwarg rows predict demand. Parameters added
recently appear only as rows from older versions and vanish on 1.68: `alt` on
`st.image` / `st.dataframe` is about 0.001% of all-version rows and 0.00005% on
1.68, and `size` on `st.button` and `help` on `st.Page` follow the same pattern.
Remaining clusters (all-version command rows; each is a tie-breaker, not a
driver):

| Candidate | Rows | Note |
|---|---:|---|
| `st.image(height=)` | 0.0021% | Layout queue P3.5 (height + fit) |
| Value-based default for `st.selectbox` / `st.radio` (`value=` / `default=`) | 0.0035% | The only option widgets that take `index`. Needs a spec |
| `st.button(label_visibility=)` | 0.0009% | Accessible icon-only buttons |
| `text_alignment` on `st.write` | 0.0010% | Text commands already have it |
| y-axis range (`y_min`) on built-in charts | 0.0015% | Name comes from `column_config.LineChartColumn` |
| `placeholder` on `date_input` / `time_input` / `TextColumn` | 0.0007% | The other text-like inputs have it |
| `key` on display elements | 0.0063% (0.0023% `components.html`) | Skill now points to `st.container(key=...)` |

Not parameter gaps: `st.iframe(scrolling=)` (dropped by the `st.iframe` spec;
P1.6c), `st.html(unsafe_allow_html=)`, `st.logo(width=)` (`size=` covers it),
`st.dataframe(theme=)`, wrong-command calls (`selectbox(horizontal)`,
`text_input(min_value)`, `slider(options)`), and typos.

### Tracked labels against 1.65 + 1.66

| Label | 1.65+1.66 | 1.68 | Normalized | Reading |
|---|---:|---:|---:|---|
| `StreamlitDuplicateElementId` | 0.14797% | 0.13594% | 1.10 | Stable. Command mix unchanged (`button` 27%, `plotly_chart` 22%). P0.6 still open |
| `StreamlitWidgetAlreadyInstantiatedError` | 0.11689% | 0.11381% | 1.16 | Stable. `set_item` 66%, `set_attr` 34% |
| `StreamlitDuplicateElementKey` | 0.09034% | 0.08179% | 1.08 | Stable. `container` and `form` keys are now 6% each of the command mix |
| `MediaFileStorageError` | 0.07702% | 0.05059% | 0.78 | No incident: all 13 buckets are 0.022–0.080%. The October mean included one 0.237% bucket. `image` 89% |
| `StreamlitPageNotFoundError` | 0.06351% | 0.05208% | 0.98 | Stable. `Page` 43%, `page_link` 32%, `switch_page` 24% |
| `StreamlitSecretNotFoundError:no-secrets-found` | 0.04429% | 0.02998% | 0.81 | Lower. `failed-parsing-secrets-file` is also 0.81 (0.00628%) |
| `TypeError:missing:spec` | 0.02266% | 0.00307% | 0.16 | Down 84% with no code change (`spec` is still required). Unexplained. P1.6a is now won't-do |
| `TypeError:missing:label` | 0.02161% | 0.01666% | 0.92 | Stable. `missing:options` (0.01045%) and `missing:body` (0.00825%) are the same ordinary misuse |
| `StreamlitInvalidLayoutContextError` | 0.02000% | 0.01498% | 0.89 | Stable. `rerun` is now 9% of the command mix (was 2%): `st.rerun(scope="fragment")` outside a fragment |
| `StreamlitMixedNumericTypesError` | 0.01396% | 0.01016% | 0.87 | Stable |
| `StreamlitInvalidMinMaxError` | 0.01333% | 0.01188% | 1.06 | Stable |
| `StreamlitInvalidParameterTypeError:value` | 0.01303% | 0.00710% | 0.65 | Lower. `metric` 52%, `slider` 28%, `date_input` 17% |
| `navigation-duplicate-url-pathname` | 0.01243% | 0.00744% | 0.71 | Lower after [#17646](https://github.com/streamlit/streamlit/pull/17646) (1.67). Message-only, so read it as faster correction |
| `UnidentifiedImageError` | 0.01225% | 0.01018% | 0.99 | Stable after [#17868](https://github.com/streamlit/streamlit/pull/17868) (1.68). Still 100% `image` |
| `AttributeError:<attribute>` sum | 0.16798% | 0.11456% (1,436 names) | 0.81 | Lower, mostly removed APIs: `experimental_rerun` 0.00350% (0.36), `cache` 0.00400% (0.50), `experimental_get_query_params` 0.00049% (0.24) |
| `logo-invalid-image` | 0.01117% | 0.01073% | 1.15 | Stable |
| `StreamlitValueAssignmentNotAllowedError` | 0.00903% | 0.00995% | 1.32 | Up. `button` 39%, `file_uploader` 17%, `data_editor` 14%, `form` 12% |
| `invalid-streamlit-command` | 0.00983% | 0.00710% | 0.86 | Stable. P0.3 still open |
| `data-editor-incompatible-column-type` | 0.00879% | 0.00598% | 0.81 | Lower |
| `chat-failed-loading-avatar-image` | 0.00815% | 0.00712% | 1.04 | Stable |
| `StreamlitInvalidHeightError` | 0.00651% | 0.00687% | 1.26 | Up. `dataframe` 40%, `iframe` 29%, `container` 16% |
| `styler-exceeds-max-elements` | 0.00305% | 0.00288% | 1.13 | Stable. P1.5 still open |
| Icon cluster (emoji, icon, Material, shortcode, image) | 0.01635% | 0.01348% | 0.98 | Stable. `invalid-emoji` share fell from 52% to 38% |
| `TypeError:use_column_width` | 0.00044% | 0.00032% | 0.86 | The [#16999](https://github.com/streamlit/streamlit/pull/16999) shim holds |
| `magic_funcs` module | 0.00133% | 0.00021% (2 of 13 days) | 0.19 | At the floor. P1.7 is now won't-do |
| Bare `StreamlitAPIException` | 0.00025% | 0.00005% (2 of 13 days) | 0.22 | Gone in practice |

### New or newly visible labels

| Label | 1.68 mean | Command mix (all versions) | Reading |
|---|---:|---|---|
| `custom-component-missing-pyarrow` | 0.00658% | No rows | PyArrow is a required dependency, so this is a failed import, not a missing package. `custom_component.py` catches every `ImportError` from `import pyarrow` and `component_arrow` and tells the user to `pip install pyarrow`. P1.12 |
| `UnserializableReturnValueError` | 0.00643% | `_cache_data_object` (0.013% row) | Message already recommends `st.cache_resource`. No row |
| `custom-component-directory-not-found` | 0.00436% | No rows | v1 `declare_component(path=...)` directory missing. Message names the path. No row |
| `StreamlitValueError:layout` | 0.00327% | `set_page_config` 100% | Message lists the valid values. No row |
| `write-cannot-replace-with-multiple-elements` | 0.00277% | `write` 100% | `st.empty().write(a, b)`. Message explains. No row |
| `image-too-large` | 0.00258% | `image` 89%, `pyplot` 10% | Added by [#17868](https://github.com/streamlit/streamlit/pull/17868). Message states the fix |
| `component-missing-asset-dir` | 0.00239% | `pdf` 100% | `st.pdf` failing inside the components v2 resolver. The message (declare `asset_dir` in `pyproject.toml`) is not actionable for `st.pdf` users. v2 manifests are scanned once at runtime start, so streamlit-pdf installed after the server started is one hypothesis. P1.13 |
| `pdf-component-not-installed` | 0.00212% | `pdf` | Message says to install `streamlit[pdf]`. With the row above, `st.pdf` fails in about 0.0045% of 1.68 apps |
| `page-network-path-not-supported` + `image-network-path-not-supported` | 0.00187% + 0.00170% | `image` 80%, `set_page_config` 20% for the image ID | The 1.66 UNC guard. The page check is lexical on the string the app passes: relative paths pass, but absolute paths built from `__file__` on a share fail. P3.9 |
| `ValueError` × `select_slider` | 0.00284% (all versions) | 18× over-represented vs `NameError` | `as_index_list` re-raises `index_`'s native `ValueError("<value> is not in iterable")` for a `value` outside `options`. P1.11 |
| `AttributeError` × `pyplot` | 0.00449% (all versions) | 10.6% of `AttributeError` command rows; `NameError` has none | Likely `st.pyplot(ax)`, for example with the Axes from `DataFrame.plot()`. Seaborn grids define `savefig` and work. P1.14 |

New 1.67/1.68 commands are quiet. `st.echarts_chart` errors sum to 0.00217%
of command rows (top: `echarts-spec-not-json-serializable` 0.00074%),
`st.grid` to 0.00095%, and `st.card` has no rows yet.

### Highest ROI remaining work (2026-12-16)

The rank column in the [PR queue](#pr-queue) is still the historical order.
Follow this list.

**Shipped**

[#18400](https://github.com/streamlit/streamlit/pull/18400) (merged
2026-12-16, first released in 1.69) covers P0.7, P1.10, P1.11, P1.12, P1.6c,
and the P1.14 typed error.

**Do now**

1. **Finish or hand off P0.6**
   ([#17180](https://github.com/streamlit/streamlit/pull/17180)). Still open,
   last updated 2026-10-21. Duplicate auto-ID (0.13594%) and duplicate key
   (0.08179%) remain the largest Streamlit-owned labels.
2. **P0.3** (`invalid-streamlit-command`, 0.00710%) and **P1.5** (Styler
   limit, 0.00288%), unchanged from October.

**Then**

3. **P0.5a** media reason telemetry. No incident bucket this window (maximum
   0.080%). It is still the only way to diagnose the next spike, but it is not
   urgent.

**Review with the first 1.69 export**

This is the review window for the #18400 measurement items. Pull a 1.69
exception-only export and an exception × command export, then:

- **Bare `ImportError` on dataframe commands (P1.10).** Compare
  `ImportError:matplotlib` with the remaining bare `ImportError` on
  `dataframe`, `table`, `write`, and `data_editor`. This also checks
  [#18345](https://github.com/streamlit/streamlit/pull/18345), which removed the
  skill's `background_gradient` example. If matplotlib dominates, decide
  whether dataframe commands should name `matplotlib` / `streamlit[charts]` in
  the error. If `ImportError:numpy.core.multiarray` (or `numpy._core.*`)
  dominates, the cause is broken pyarrow installs instead.
- **`TypeError` labels (P0.7).** The 3,740 labels should shrink to arguments
  of Streamlit commands. Re-rank the parameter-demand table above on the clean
  labels.
- **PyArrow (P1.12).** `custom-component-missing-pyarrow` disappears. Check
  `ModuleNotFoundError:pyarrow` and `ImportError:pyarrow.lib` for any rise.
- **`st.pyplot` (P1.14).** The volume of
  `StreamlitInvalidParameterTypeError:fig` decides whether `st.pyplot` should
  accept an Axes directly.
- **`st.select_slider` (P1.11).** `ValueError` × `select_slider` should be
  gone, with a matching `StreamlitDefaultNotInOptionsError` × `select_slider`
  row.

**Blocked or gated**

- P1.13 (`st.pdf` asset dir) needs a reproduction first.
- P3.9 (UNC paths) needs product and security approval.
- Session state, page-not-found, secrets, number input, layout context, and
  the image/logo/avatar/styler fallbacks stay as in October.

**Do not start**

- Shims for the `TypeError` kwargs above. The largest is under 0.005%.
- Compatibility with packages that replace private `DeltaGenerator` methods
  (`streamlit-nested-layout`, 0.00083%).
- P1.6a and P1.7: moved to won't-do on this data.

## PR queue

Each row is one PR. Ranking uses the following approximate 100-point rubric:

- observable user benefit (30)
- evidence and Streamlit attribution (20)
- effort leverage, favoring small PRs (20)
- safety and reversibility (15)
- immediacy of the user-facing effect (10)
- strategic unlock for a named follow-up (5)

Product and evidence gates are hard filters, not score penalties. Scores are
ranking aids, not precise forecasts; re-score when better telemetry lands.

| Rank | Score | ID | PR | Est. LOC | What to do / acceptance | Depends / gate | Status |
|---:|---:|---|---|---:|---|---|---|
| 1 | 88 | **P0.1** | Actionable top-level `st.*` attribute errors | 250–450 | Add runtime-only module `__getattr__`, exact removed-API mappings, and conservative suggestions from a curated public surface. Preserve `AttributeError`/`hasattr` and PEP 561 errors. For ambiguous `input`, suggest relevant input APIs rather than one alias. | None | Implemented ([#16912](https://github.com/streamlit/streamlit/pull/16912)) |
| 2 | 85 | **P0.2** | `st.image(use_column_width=...)` no-op compatibility | 120–220 | Reintroduce the removed keyword as an ignored compatibility input. Always emit the standard deprecation warning in the CLI and browser: it has no effect and callers must use `width="stretch"`, `width="content"`, or pixels. `width` and the existing `use_container_width` behavior remain authoritative. Document it in the `st.image` docstring as a deprecated no-op; do not add it to examples or skills. | None | Implemented ([#16999](https://github.com/streamlit/streamlit/pull/16999)) |
| 3 | 82 | **P0.4** | Explain Session State mutation failures | 200–350 | Add bracket-safe messages, assign-before/callback correction, and separate-key guidance for read-only event state. Update public Session State docs and existing skill guidance, including its stale generic exception name. | None | Implemented ([#17016](https://github.com/streamlit/streamlit/pull/17016)) |
| 4 | 74 | **P1.8** | Fix cache replay `$THING` message | 10–40 | Remove the literal placeholder, name the externally created layout block clearly, and lock all remedies with a constructor-level regression test. | None | Implemented ([#17065](https://github.com/streamlit/streamlit/pull/17065)) |
| 5 | 73 | **P1.1** | Normalize and classify icon input | 250–400 | Type-check, trim outer whitespace, centralize empty → no icon, route Material-like syntax first, change “single character” to “single emoji,” and emit bounded `invalid-icon`, `invalid-emoji-shortcode`, `invalid-image`, `invalid-emoji`, and `invalid-material-icon` reasons. Shortcode/image-icon support remains separate. | None | Implemented ([#16900](https://github.com/streamlit/streamlit/pull/16900)) |
| 6 | 72 | **P0.6** | Element key and duplicate-ID guidance ([#16721](https://github.com/streamlit/streamlit/issues/16721)) | 150–300 | Make `StreamlitDuplicateElementKey` say that regular user keys are app-wide during a run—not scoped by element type or container. Correct standard key docstrings, add stable loop/data-ID guidance to the skill, and explain identical Plotly charts across tabs/columns. Keep form/fragment namespace wording specific; do not capture two stacks per element. | None | In progress ([#17180](https://github.com/streamlit/streamlit/pull/17180); open, no update since 2026-10-21) |
| 7 | 71 | **P1.2** | App-global page URL uniqueness | 150–250 | State that resolved paths are unique across all sections/visibility/source types; name both colliding pages in the runtime error; update `st.Page`, skill guidance, and cross-section/hidden-page tests. | None | Implemented ([#17646](https://github.com/streamlit/streamlit/pull/17646)) |
| 8 | 69 | **P0.3** | Actionable unknown container/sidebar commands | 250–450 | Reuse P0.1 suggestions. Unknown names become `AttributeError`-compatible misses so `hasattr` is false; preserve current IDs for known top-level commands unavailable on a container/sidebar. Test access-time behavior. | P0.1 | Not started |
| 9 | 64 | **P1.5** | Explain the Pandas Styler whole-frame limit | 100–220 | Explain that all underlying cells count even when styling a subset; recommend reducing data or passing the unstyled frame before raising `pd.options`; update runtime message, public docs, skill, and focused test. | None | Not started |
| 10 | 62 | **P3.5** | Optional missing-secrets lookup behavior | 150–300 | Consider `.get(..., default)` → default and membership → false with no source; keep item/attribute/connection access and malformed TOML fail-fast. | Product approval; P1.4 optional if semantics are approved directly | Decision needed |
| 11 | 61 | **P3.6** | Missing local `st.image` placeholder | 400–800 | For measured direct-not-found only, render an explicit placeholder plus logged/in-app warning. Do not swallow corrupt bytes, permissions, replay, or lookup failures. | Product approval; P0.5a + telemetry window | Decision needed |
| 12 | 60 | **P1.7** | Remove injected `magic_funcs` submodule import | 120–250 + repro | First reproduce a frozen/partial-install failure. Then expose transparent write privately at top level and inject top-level `streamlit`; preserve magic metrics, return values, and `Page.run()`. | Frozen-build reproduction. 1.68: 0.00021% on 2 of 13 days | Won't do (volume at the floor; reopen on a user report) |
| 13 | 59 | **P1.9** | Accept `numbers.Integral` upload limits | 40–100 | Accept NumPy/pandas integral `max_upload_size` in `st.file_uploader` and `st.chat_input`, excluding bool; cover identity/protobuf assignment and both widgets. | None | Not started |
| 14 | 58 | **P1.4** | Split missing-secrets access operations | 300–500 | Preserve behavior while distinguishing optional `.get`/membership from required item/attribute/connection access. Emit bounded operation labels and keep malformed TOML separate. | Named owner and post-release review window | Not started |
| 15 | 57 | **P0.5a** | Direct media-file reason telemetry | 300–500 | Add bounded labels for script-visible direct not-found/permission/directory/OS errors and cache replay. Do not claim deferred-download or HTTP lookup failures reach page-profile telemetry. | Named owner and post-release review window | Not started |
| 16 | 56 | **P1.3** | Split mixed-number-input reasons | 200–350 | Keep raising; classify float-step/value/bound combinations and unsupported numeric types; document the single-family rule and add a likely correction for one-float cases. | Product commitment to review P3.4 after telemetry | Not started |
| 17 | 55 | **P0.5b** | Preserve contextual image errors | 120–250 | Thread bounded image context/cause through shared helpers and avoid flattening typed image errors into generic logo/avatar wrappers. Preserve messages and privacy; enable cause-specific fallback decisions. | None | Not started |
| 18 | 54 | **P3.1a** | Chat avatar fallback | 250–450 | On approved decorative image failures, log/show warning then use initials/default. Do not change primary images or logos. | Product approval; P0.5b or approval to fallback for every cause | Decision needed |
| 19 | 50 | **P1.6a** | `st.columns()` required-spec skill guidance | 20–50 | Add one concise line to the existing layout reference: always pass a count or ratios; `st.columns()` is invalid. Public signature/docstring stay unchanged. | None | Won't do (`missing:spec` fell to 0.00307% on 1.68) |
| 20 | 49 | **P3.3** | Emoji-shortcode support | 450–800 | Telemetry window closed 2026-10-15: `invalid-emoji-shortcode` is 0.00072% (~4% of the icon cluster). Do not start for volume. If product still wants shortcodes, accept the syntax and factor frontend lazy `node-emoji` conversion into the shared icon renderer. Cover every icon consumer; unknown values remain errors or explicit warnings. | Product approval for UX, not incident rate. Volume does not clear a start | Decision needed |
| 21 | 47 | **P2.1a** | Unknown public config-key errors | 50–120 | Convert `st.get_option` / `get_where_defined` unknown-key `RuntimeError` to an actionable Streamlit error while preserving any required builtin catch behavior. | None | Not started |
| 22 | 45 | **P2.1b** | `st.App` argument, route, and script errors | 150–300 | Handle invalid `secrets=` type, reserved routes, and missing scripts with existing/tagged or hybrid Streamlit errors; preserve `TypeError`/`FileNotFoundError` compatibility where useful. | None | Not started |
| 23 | 43 | **P2.4** | Consolidate `MarshallComponentException` | 50–150 | Keep the live public name/re-export, centralize one definition, and remove the unused `BaseCustomComponent` duplicate. Do not introduce a renamed public type. | None | Not started |
| 24 | 42 | **P3.7** | Smarter container-aware element identity ([#16721](https://github.com/streamlit/streamlit/issues/16721)) | 500–900 | Use the issue's Plotly/audio/chat/fragment examples plus representative 1.63 samples to evaluate explicit parent keys, column position, and whether form/fragment keys join regular duplicate checks or stay separate while contributing context. Never hash user-facing labels or override an explicit child key. | Product decision + accepted design/evidence artifact | Blocked |
| 25 | 40 | **P3.8** | Primary logo image fallback | 250–500 | For measured primary-logo causes, visibly warn and clear/hide the logo rather than aborting or leaving stale UI. Invalid links remain fail-fast. | Product approval; P0.5b + telemetry window | Decision needed |
| 26 | 38 | **P2.2** | Escaping components-v2 registry errors | 80–180 | Convert only user-facing registry/scanner `ValueError`s that escape discovery/registration to `StreamlitComponentRegistryError`; leave swallowed parser errors and post-validation invariants alone. | None | Not started |
| 27 | 36 | **P3.2** | Styler unstyled fallback | 350–650 | Visibly warn and render the underlying unstyled frame when the whole-frame limit is exceeded. Never silently omit styling. | Product approval; P1.5 is sequencing, not technical dependency | Decision needed |
| 28 | 35 | **P3.1b** | Optional logo-icon fallback | 100–200 | If optional `logo(icon_image=...)` fails for an approved cause, warn and retain the valid primary logo. | Product approval; P0.5b | Decision needed |
| 29 | 34 | **P1.6b** | Chart dependency skill reminder | 20–50 | Add only the missing environment mapping: `st.plotly_chart` → Plotly, `st.pyplot` → Matplotlib, `streamlit[charts]` → both. Do not duplicate already-prominent public docstrings. | None | Not started |
| 30 | 32 | **P4.2** | Pagination integer type/value split | 60–150 | Existing tagged volume is ~0.0004%; keep the current one-offs unless materially higher telemetry appears. | Current volume does not justify | Won't do |
| 31 | 31 | **P3.4** | Selective int-to-float `number_input` promotion | 600–1,000 | If P1.3 identifies a dominant safe case, convert all numeric inputs before identity/serde registration and cover overloads, precision, formatting, query params, and keyed reruns. | Product approval; P1.3 + telemetry window | Decision needed |
| 32 | 29 | **P2.1c** | Startup config/theme validation errors | 350–700 | Convert only concrete user-facing startup cases; preserve native operator/internal semantics. Do not combine with P2.1a or P2.1b. | Concrete UX reproduction | Blocked |
| 33 | 24 | **P2.5** | Centralize message/widget-state size errors | 100–220 | Pure type-location/naming work with no measured behavior or telemetry benefit; avoid creating new public transport-guard names. | No demonstrated benefit | Won't do |
| 34 | 22 | **P2.3** | Relocate/prefix cache exceptions | 500–900 | Broad import/cycle and visible-name churn with no measured reduction. Keep canonical local names; revisit only with a concrete API or behavior need. | No demonstrated benefit | Won't do |
| 35 | 17 | **P4.1** | Layout dimension base class | 50–120 | Pure catchability abstraction with no measured demand or rate reduction. | No demonstrated benefit | Won't do |
| 36 | 12 | **P4.4** | Flatten theme exception subclasses | < 100 | `ThemeOptionError` / `ThemeSectionError` already share `StreamlitInvalidThemeError`; flattening removes useful specificity without user benefit. | Already adequately unified | Won't do |
| 37 | 10 | **P4.5** | Prefix-only aliases | 150–300 | Renaming `DuplicateWidgetID`, `UnserializableSessionStateError`, or Bidi classes would split labels and compatibility without measured adoption benefit. | No demonstrated benefit | Won't do |
| 38 | 8 | **P4.6** | Rename/centralize `MediaFileStorageError` | 150–300 | Keep its external storage-protocol contract and current canonical name; P0.5a adds bounded reasons without a public rename. | Protocol compatibility | Won't do |
| 39 | 7 | **P4.7** | Add `StreamlitMissingDependencyError` | 200–400 | Matplotlib and connection-extra imports intentionally remain native; add a shared type only if multiple sites later share one handling/message contract. | No shared contract | Won't do |
| 40 | 6 | **P4.3** | Positional/protobuf/byteslike builtin suffixes | 100–200 | These regex labels are not reliably Streamlit-attributable or low-cardinality. | No current attribution | Won't do |

Rows 41–48 were added on 2026-12-16 from the
[Post-1.68 production snapshot](#post-168-production-snapshot-2026-12-16).
Their scores use the same rubric. Order work by
[Highest ROI remaining work (2026-12-16)](#highest-roi-remaining-work-2026-12-16).

| Rank | Score | ID | PR | Est. LOC | What to do / acceptance | Depends / gate | Status |
|---:|---:|---|---|---:|---|---|---|
| 41 | 70 | **P0.7** | Scope `TypeError` argument suffixes to Streamlit commands | 100–200 | Append `:<kwarg>` and `:missing:<param>` only for binding failures of a Streamlit command, detected at the `gather_metrics` call boundary. Other `TypeError`s stay bare. Test that an app function's parameter name is never appended, and that `TypeError:use_column_width`-style labels still are. | None | Implemented ([#18400](https://github.com/streamlit/streamlit/pull/18400)) |
| 42 | 66 | **P1.10** | Split bare `ImportError` raised inside commands | 60–150 | Suffix pandas optional-dependency messages (`Missing optional dependency '<module>'`, `<method> requires matplotlib`) and nameless NumPy ABI failures with allowlisted module names. pandas 3.1 words it "`` `Import matplotlib` failed``" and chains the original error, so also read the module from `__cause__`. Measurement only. The follow-up decides whether dataframe commands should name `matplotlib` / `streamlit[charts]` in the error. | Named owner; 1.69 export as review window | Implemented ([#18400](https://github.com/streamlit/streamlit/pull/18400)) |
| 43 | 63 | **P1.11** | `st.select_slider` value not in options | 40–100 | Raise `StreamlitDefaultNotInOptionsError` instead of re-raising `index_`'s native `ValueError` for scalar and range `value`. Keep fail-fast. | None | Implemented ([#18400](https://github.com/streamlit/streamlit/pull/18400)) |
| 44 | 60 | **P1.12** | Accurate custom-component PyArrow error | 20–60 | PyArrow is required, and the per-call `import pyarrow` probe dates from Python 3.9 having no wheels. Remove it, so components with only scalar arguments no longer import pyarrow; dataframe, list, and dict arguments and Arrow return values still do, through the shared data-format helpers. Let a failed import surface as itself. | None | Implemented ([#18400](https://github.com/streamlit/streamlit/pull/18400)) |
| 45 | 58 | **P1.6c** | Skill mapping for `components.v1.html` / `iframe` migrations | 20–50 | In the existing migration lines, say that `st.iframe` has no `scrolling` or `key`, `st.html` has no `height` or `unsafe_allow_html`, and `st.logo` uses `size=`. Optionally name `scrolling` in the deprecation message. Also tell agents to style elements without `key` through `st.container(key=...)` (`TypeError:key` is 0.00445% on 1.68). | None | Implemented ([#18400](https://github.com/streamlit/streamlit/pull/18400)) |
| 46 | 52 | **P1.13** | Actionable `st.pdf` missing-asset-dir error | 100–250 + repro | Reproduce `component-missing-asset-dir` from `st.pdf` (hypothesis: streamlit-pdf installed after the server started). Then raise a message that says how to recover, such as restarting the server or reinstalling `streamlit[pdf]`. | Reproduction | Blocked |
| 47 | 46 | **P1.14** | `st.pyplot` non-Figure inputs | 60–150 | Seaborn grids already work because they define `savefig`; an Axes (for example from `DataFrame.plot()`) does not. Raise `StreamlitInvalidParameterTypeError:fig` with an `ax.get_figure()` hint (matching the `fig` docstring) for anything without `savefig`. Accepting an Axes directly is a follow-up once that label shows the volume. | None for the typed error | Implemented ([#18400](https://github.com/streamlit/streamlit/pull/18400); typed error only) |
| 48 | 41 | **P3.9** | UNC paths inside the app's own share | 150–300 | Decide whether `st.Page` and `st.image` accept a UNC path under the main script's own UNC directory (0.00357% combined on 1.68). | Product and security approval | Decision needed |

### Expected effect

- **Direct reduction or recovery:** P0.2, the empty/whitespace subset of P1.1,
  P1.7 if its reproduction validates the cause, P1.9, and approved P3 fallbacks.
- **Faster correction after the first failure:** P0.1, P0.3, P0.4, P1.2,
  P0.6, P1.5, P1.8, P1.11, P1.12, P1.6c, and P1.13.
- **Measurement only:** P1.4, P0.5a, P1.3, and P1.10. These are worthwhile only
  with an owner and a scheduled follow-up decision.
- **Telemetry hygiene:** P0.7. No rate change; it restores bounded labels.
- **Organization only:** P2.3, P2.5, P4.1, P4.4–P4.7. They are won’t-do
  because low complexity alone does not create user value.

### Queue playbook

1. Follow [Highest ROI remaining work](#highest-roi-remaining-work-2026-12-16).
   The rank column is historical and was not renumbered. Re-check current
   `develop`, open PRs, and stale `In progress` rows before starting the first
   open item on that list.
2. Claim one queue ID per PR. If a row must split, add the new row before
   partially implementing the old one.
3. One concern per PR; do not combine a measurement prerequisite with the
   behavior change it is intended to inform.
4. Preserve native `AttributeError`, `KeyError`, and `TypeError` semantics where
   Python protocols or compatibility require them.
5. Prefer shared validators and helpers over per-command special cases.
6. Message/doc/skill PRs should state the correction, not just the prohibition.
7. Embedded-skill edits stay concise and in existing references; do not add a
   new page or top-level routing entry for these items.
8. For fallbacks, log as well as showing an in-app warning. Never silently hide
   missing data, invalid edits, navigation ambiguity, or state desynchronization.
9. Every telemetry-only PR must name the follow-up owner, observation window,
   decision threshold, and queue row it unlocks.
10. Treat **Decision needed** and **Blocked** as hard stops. Add a link to the
    approval or evidence artifact before changing either status to
    `Not started`.
11. Targeted unit tests first; E2E only for changed visible behavior.
12. LOC estimates include production, tests, docs, typing, and embedded skills.
    Hard cap **1,000 changed lines**; split around 800 rather than stacking
    unrelated cleanup.

### Explicit non-priorities

- More general-purpose exception types merely to rename already-countable
  one-offs.
- Auto-recovering state writes after widget creation, duplicate user keys,
  nested forms, submit-outside-form, page-not-found, or duplicate page URLs.
- Defaulting `st.columns()` to an arbitrary count.
- Repeating Plotly/Matplotlib installation requirements in public docstrings;
  they are already prominent.
- Weakening the Windows UNC/device-path guard without a dedicated security
  review. Its rejection of extended local paths is explicitly fail-closed.

### Re-evaluation of original refactoring leftovers

| Original aspect | Current disposition |
|---|---|
| `StreamlitInvalidIntegerConstraintError` sketch | No new type. Existing `StreamlitInvalidParameterTypeError`, `StreamlitValueError`, and tagged pagination errors cover the shape; P4.2 is won’t-do at current volume |
| `StreamlitMutuallyExclusiveValuesError` sketch | Resolved by `StreamlitIncompatibleParametersError`; do not add another class |
| `StreamlitMissingDependencyError` sketch | P4.7 won’t-do until several optional-dependency sites share one handling/message contract |
| Generic `command=`, `kind=`, or free-form `reason=` suffixes | Won’t do. Bounded `parameter` and `error_id` suffixes are the stable replacement |
| Cache/marshall/message-size class centralization | Only the low-risk duplicate `MarshallComponentException` cleanup remains queued (P2.4); broad cache and transport-name moves are P2.3/P2.5 won’t-do |
| Prefixing `DuplicateWidgetID`, `UnserializableSessionStateError`, or Bidi classes | P4.5 won’t-do without measured adoption or catchability demand |
| Theme exception flattening | P4.4 won’t-do; the existing shared base preserves useful subtype specificity |
| Thread image context through `image_to_url` / `_verify_np_shape` | Restored as P0.5b because it improves wrapper diagnostics and unlocks scoped avatar/logo decisions |
| Accept `numbers.Integral` for `max_upload_size` | Restored as P1.9: cheap, safe parity for `st.file_uploader` and `st.chat_input` |
| `TypeError:positional` / `proto` / `byteslike` | P4.3 won’t-do until matching is attributable and low-cardinality |
| `detail=f"Got {value!r}"` message additions | No standalone PR. Add only while touching the same validator for a corrective change |
| Internal control-flow/protocol exception docstrings | No user impact; not queued |
| Trimmed URL/radio/datetime exact-message test matrices | No standalone PR. Restore only with the corresponding behavior change |
| Numeric-string `st.columns` coercion | Won’t do: ambiguous recovery and no measured need |
| Slider mixed int/float promotion | Defer until telemetry distinguishes mixed numerics from the broader `InvalidParameterTypeError:value` bucket; do not combine with number-input P1.3/P3.4 |
| Slider datetime clamping | Won’t do: lossy recovery can silently change the selected instant |
| Auto-promote `st.button` inside forms | Won’t do: can trigger accidental submission |
| Allow `st.download_button` inside forms | No queue row at current volume; requires a separate form-semantics product decision |
| Page-not-found, invalid data-editor round-trip, dataframe conversion, invalid defaults, state desynchronization | Resolved as fail-fast; improve messages/docs only where the queue says so |

---

## Shipped PRs

| PR | Merged | What landed |
|---|---|---|
| [#16422](https://github.com/streamlit/streamlit/pull/16422) | 2026-08-11 | Enum-like bare `StreamlitAPIException` → `StreamlitValueError`. Folded four specialized names into aliases (later **deleted** in [#16656](https://github.com/streamlit/streamlit/pull/16656)). Documented preferred types in `lib/streamlit/AGENTS.md`. |
| [#16637](https://github.com/streamlit/streamlit/pull/16637) | 2026-08-25 | Telemetry-first types + cheap coerces: widget-already-instantiated, layout/form context, parameter type, default-not-in-options, page-not-found adoption, dataframe conversion wrap, label/`help` `str()` coercion, `st.columns` `numbers.Integral`, duplicate form keys → `StreamlitDuplicateElementKey`, `format_uncaught_exception` enrichment. |
| [#16508](https://github.com/streamlit/streamlit/pull/16508) | 2026-08-26 | `StreamlitMissingRequiredParameterError` for missing/empty required params; metrics suffix `:<parameter>`. Temporary `StreamlitMissingPageLabelError` alias (removed in [#16656](https://github.com/streamlit/streamlit/pull/16656)). |
| [#16668](https://github.com/streamlit/streamlit/pull/16668) | 2026-08-27 | Shared-type adoption: missing-param (no `command` arg), incompatible-param pairs, remaining layout/form/dialog/fragment context, empty collections, tabs type/`default`. Folded size / alignment / gap / sidebar / menu-key types into `StreamlitValueError` (aliases removed in the next PR). |
| [#16656](https://github.com/streamlit/streamlit/pull/16656) | 2026-08-27 | Remaining navigation / heading / media / progress / connection / runtime type+value migrations. **Deleted** unused exception classes and all deprecated identity aliases (`StreamlitInvalidPageLayoutError`, `StreamlitInvalidSizeError`, `StreamlitMissingPageLabelError`, `StreamlitModuleNotFoundError`, …) after a GitHub code-search found zero in-the-wild imports. |
| [#16690](https://github.com/streamlit/streamlit/pull/16690) | 2026-08-28 | `StreamlitInvalidRangeError` (later renamed), protocol-aware `StreamlitInvalidURLError`, `BidiComponentError` base. Adopted typed errors for URL/`logo` link, integer `max_*` constraints, slider `step=0` / date format, layout leftovers. **Removed** `StreamlitInvalidMaxError` (no alias). See [cuts](#cut-from-16690-size). |
| [#16698](https://github.com/streamlit/streamlit/pull/16698) | 2026-08-28 | Removed unused `SecretErrorMessages` hook. `StreamlitSecretNotFoundError` now takes a format template + kwargs (`LocalizableStreamlitException`). Fixed brace-in-path `KeyError` from interpolating an already-formatted f-string. Dropped dead `Secrets.set_suppress_print_error_on_exception`. |
| [#16701](https://github.com/streamlit/streamlit/pull/16701) | 2026-08-28 | Renamed unreleased `StreamlitInvalidRangeError` → **`StreamlitInvalidMinMaxError`** (no alias). Added **`StreamlitValueOutOfRangeError`** for closed `[min, max]` intervals (`progress`, `feedback`, `pagination` default, radio/selectbox `index`, time/datetime `step`). Pagination `default` type → `StreamlitInvalidParameterTypeError`. Slider equal-bounds message now says the values must not be equal. |
| [#16702](https://github.com/streamlit/streamlit/pull/16702) | 2026-08-28 | Optional kebab-case **`error_id`** on remaining one-off `StreamlitAPIException` sites (94 unique slugs; reused when the same error is raised from multiple sites). Uncaught-exception telemetry is `StreamlitAPIException:<error_id>`. Sites that already match a specialized type stay **untagged** behind `_UNTAGGED_STREAMLIT_API_EXCEPTION_SITES`. `LocalizableStreamlitException` reserves `error_id` (not interpolated; `parameter` still wins). `StreamlitSecretNotFoundError` is tagged so its four failure modes stay distinguishable. **No user-facing message-text changes.** |
| [#16707](https://github.com/streamlit/streamlit/pull/16707) | 2026-08-29 | Leftover user-facing native `st.*` raises → existing Streamlit types. Former allowlist sites migrated to specialized types **or** tagged `error_id`. `_UNTAGGED_STREAMLIT_API_EXCEPTION_SITES` **removed** (untagged production `StreamlitAPIException` is a hard test failure). Chart-local classes folded to tagged one-offs. Optional-dep imports stay native. See [cuts](#cut-from-16707-size). |
| [#16716](https://github.com/streamlit/streamlit/pull/16716) | 2026-09-09 | `st.slider` swaps reversed `min_value` / `max_value` instead of raising. Equal effective bounds still raise `StreamlitInvalidMinMaxError`. The 1.63 telemetry is the pre-fix baseline. |
| [#16895](https://github.com/streamlit/streamlit/pull/16895) | 2026-09-09 | `st.number_input` now rejects inverted `min_value` / `max_value` with `StreamlitInvalidMinMaxError`, including when `value=None`, instead of reporting a misleading value-bound error or skipping validation. |
| [#16900](https://github.com/streamlit/streamlit/pull/16900) | 2026-09-09 | Normalized `icon=` handling: non-strings use `StreamlitInvalidParameterTypeError:icon`; empty/whitespace means no icon; ASCII, emoji shortcodes, URL-shaped image values, malformed emoji, and Material icon failures get distinct bounded IDs. Image icons and emoji-shortcode support remain unimplemented. |
| [#16912](https://github.com/streamlit/streamlit/pull/16912) | 2026-09-15 | P0.1: module `__getattr__` with removed-API messages and suggestions for unknown `st.*` names. |
| [#16999](https://github.com/streamlit/streamlit/pull/16999) | 2026-09-17 | Restored `st.image(use_column_width=...)` as a deprecated no-op. Callers must use `width="stretch"`, `width="content"`, or pixels; `width` and existing `use_container_width` behavior remain authoritative. |
| [#17016](https://github.com/streamlit/streamlit/pull/17016) | 2026-09-18 | P0.4: Session State mutation errors explain assign-before and callback corrections and read-only keys. |
| [#17065](https://github.com/streamlit/streamlit/pull/17065) | 2026-09-21 | P1.8: the cache replay error names the externally created layout block instead of a literal `$THING`. |
| [#17646](https://github.com/streamlit/streamlit/pull/17646) | 2026-10-26 | P1.2: duplicate page URL errors name both colliding pages. |
| [#18400](https://github.com/streamlit/streamlit/pull/18400) | 2026-12-16 | P0.7, P1.10, P1.11, P1.12, P1.6c, P1.14. `TypeError:<kwarg>` / `:missing:<param>` only when the innermost traceback frame is the `gather_metrics` wrapper. Nameless `ImportError`s get an allowlisted module from pandas optional-dependency messages, NumPy's C-API error, or `__cause__`. `st.select_slider` raises `StreamlitDefaultNotInOptionsError`. Custom components drop the per-call pyarrow probe. `st.pyplot` rejects non-Figures with an `ax.get_figure()` hint. The `components.v1` deprecations and the skill say `scrolling` doesn't carry over to `st.iframe`. |

Implementation notes that differ from the original sketches in this doc:

- Layout/form/dialog/fragment placement uses **`StreamlitInvalidLayoutContextError`**, a free-form `StreamlitAPIException` subclass (not the sketched Localizable `StreamlitInvalidContextError:<command>`). Telemetry is the type name only. Adopted for button/download/menu in form, submit outside, nested forms, `chat_input` in form, nested dialogs, `st.bottom` placement, parallel-fragment container writes, and `st.rerun(scope="fragment")` outside a fragment.
- Historical names were briefly **identity aliases**, then **deleted** in [#16656](https://github.com/streamlit/streamlit/pull/16656) (zero measured adoption). Do not resurrect them.
- `format_uncaught_exception` suffixes Localizable `parameter` (plus TypeError unexpected/missing-arg, allowlisted ImportError, missing `st.*` AttributeError) and `StreamlitAPIException.error_id` when there is no `parameter` (`StreamlitAPIException:<error_id>`). `parameter` wins if both are set. Since [#18400](https://github.com/streamlit/streamlit/pull/18400), `TypeError` suffixes apply only when the innermost traceback frame is the `gather_metrics` wrapper (a Streamlit command rejected its own arguments; renaming `wrapped_func` drops these labels), and `ImportError` modules also come from pandas optional-dependency messages, NumPy's C-API error, or an `ImportError` `__cause__`, still filtered by the allowlist. No `reason=` bridge, no `command`/`kind` suffixes, no `MediaFileStorageError:open`. `StreamlitIncompatibleParametersError` is **type name only** (uses go in the message, not telemetry).
- `error_id` is keyword-only, kebab-case, unique per distinct error (reuse the same id across sites). It is reserved on `LocalizableStreamlitException` so it is not interpolated into the message or stored in `exec_kwargs`. `StreamlitSecretNotFoundError` is tagged (`failed-parsing-secrets-file`, `secrets-directory-entry-not-folder`, `invalid-secrets-path`, `no-secrets-found`). Every production `StreamlitAPIException(...)` must pass `error_id`; the inventory test in `lib/tests/streamlit/errors_test.py` fails if any constructor omits it. Prefer a specialized type when one fits; do not add a slug just to satisfy the ratchet.
- `StreamlitDataframeConversionError` is a plain `StreamlitAPIException` subclass (no `:<kind>`).
- `StreamlitInvalidParameterTypeError(parameter, provided_type, expected_types, *, detail=None)` takes **string** type names, not a `type` object.
- `StreamlitMissingRequiredParameterError(parameter, *, detail=None)` does **not** take a `command` name (the traceback already has it).
- `StreamlitIncompatibleParametersError(first_use, second_use, *other_uses, *, explanation=None)` takes use strings, not a mapping.
- Multiselect/select defaults that are not in `options` still **fail-fast** (`StreamlitDefaultNotInOptionsError`); they are not dropped with a warning. `st.tabs` `default` uses `StreamlitValueError` (message is worded for widget options, not tab labels).
- `StreamlitInvalidURLError(url, protocols=...)` — `protocols` is required at the type level and defaults to `("http", "https", "mailto")`. `st.logo(link=)` passes `("http", "https")`.
- `StreamlitInvalidMaxError` was removed in [#16690](https://github.com/streamlit/streamlit/pull/16690) with no alias; `max_selections` / `max_upload_size` raise `StreamlitValueError`.
- `StreamlitInvalidRangeError` never shipped under that name; [#16701](https://github.com/streamlit/streamlit/pull/16701) renamed it to `StreamlitInvalidMinMaxError` before release.

---

## Goals

1. Prefer reusable exception types over one-off `StreamlitAPIException` messages.
   Specific types also make page-profile telemetry countable (`type(exc).__name__`).
2. Keep user-facing messages clear; prefer message-stable migrations when folding types.
3. Preserve backwards compatibility for imports and `isinstance` checks only when
   there is measured adoption. Unused public names from this series were deleted
   rather than aliased ([#16656](https://github.com/streamlit/streamlit/pull/16656),
   [#16690](https://github.com/streamlit/streamlit/pull/16690),
   [#16701](https://github.com/streamlit/streamlit/pull/16701)).
4. Centralize validation in shared helpers (`layout_utils`, `policies`, etc.) so new
   commands inherit consistent errors automatically.
5. Enrich `format_uncaught_exception` with stable, low-cardinality suffixes
   (`TypeError:<param>`, `ImportError:pyarrow`, `StreamlitAPIException:<error_id>`)
   when a full type split is not ready.
6. Coerce or warn instead of raising only when there is a unique recovery and
   continuing does not hide missing data or corrupt widget state.

---

## Current shared exception inventory

Definitions live in `lib/streamlit/errors.py`. There are **no** deprecated
identity aliases left in that file.

### Base / infrastructure

| Type | Role |
|---|---|
| `Error` | Root for Streamlit errors |
| `MarkdownFormattedException` | Markdown-capable messages |
| `StreamlitAPIException` | Public API malformed-use base. Optional kebab-case `error_id` for remaining one-offs (`StreamlitAPIException:<error_id>`). Prefer a subclass when one fits. |
| `StreamlitDataframeConversionError` | Pandas / Arrow conversion leftovers (`dataframe_util`) |
| `LocalizableStreamlitException` | Template `.format(**kwargs)` + `exec_kwargs` |
| `StreamlitAPIWarning` | Warning path (not typical raises) |

### Value / enum validation

| Type | Role |
|---|---|
| **`StreamlitValueError(parameter, valid_values, *, detail=None)`** | Finite Literal / enum-like sets, or a short open-ended constraint (e.g. `"a positive duration"`). Also used for space `size`, `gap`, alignment, sidebar state, menu-item keys, `max_selections` / `max_upload_size`, slider `step=0`, date/datetime `format` |
| `StreamlitInvalidColorError` | Color format validation (`color_util`). Chart `color=` uses tagged `chart-invalid-color` instead (former chart-local class deleted in [#16707](https://github.com/streamlit/streamlit/pull/16707); do not merge) |
| `StreamlitInvalidNumberFormatError` | `st.number_input` format string |

### Required params / types / defaults / context / conflicts

| Type | Role |
|---|---|
| **`StreamlitMissingRequiredParameterError(parameter, *, detail=None)`** | Missing / `None` / empty required param, including empty sequences. Telemetry: `:<parameter>` |
| **`StreamlitInvalidParameterTypeError(parameter, provided_type, expected_types, *, detail=None)`** | Wrong Python type. Telemetry: `:<parameter>` |
| **`StreamlitDefaultNotInOptionsError(value)`** | Default / index not in widget `options` (centralized in `options_selector_utils`) |
| **`StreamlitIncompatibleParametersError(first_use, second_use, *other_uses, *, explanation=None)`** | Two or more parameter uses cannot be combined. Telemetry: type name only |
| **`StreamlitInvalidLayoutContextError`** | Command used in a disallowed layout, form, dialog, or fragment context (free-form message) |
| **`StreamlitWidgetAlreadyInstantiatedError(key)`** | Session-state write after the widget is instantiated this run |

### Layout dimensions

| Type | Role |
|---|---|
| `StreamlitInvalidWidthError` / `HeightError` | Positive pixels + semantic strings (`stretch` / `content`) |
| Size / gap / alignment | **`StreamlitValueError`** — `validate_space_size` lists `xxsmall`…`xxlarge` (former `StreamlitInvalidSizeError` message drift is fixed) |
| `StreamlitInvalidColumnSpecError` | `st.columns` spec shape (empty / non-positive weights) |

### Bounds / numeric constraints

| Type | Role |
|---|---|
| `StreamlitValueBelowMinError` / `ValueAboveMaxError` | Widget `value` vs user-configured min/max (`number_input`, slider serialized value, `date_input` / `datetime_input` defaults) |
| **`StreamlitInvalidMinMaxError(min_value, max_value)`** | Number/date/datetime inputs reject inverted bounds. Slider swaps reversed bounds and raises only for equal bounds; equal bounds remain valid on number/date/datetime inputs |
| **`StreamlitValueOutOfRangeError(parameter, value, min_value, max_value, *, detail=None)`** | Closed `[min, max]` interval, including a dynamic max such as `len(options) - 1`. Telemetry: `:<parameter>` |
| `StreamlitSelectionCountExceedsMaxError` | Multiselect default/state vs `max_selections` |
| `StreamlitMixedNumericTypesError` | int/float mixing in number_input |
| `StreamlitJSNumberBoundsError` | JS numeric limits |

### Policy / identity

| Type | Role |
|---|---|
| `DuplicateWidgetID` → `StreamlitDuplicateElementId` / `Key` | Duplicate auto-ID vs user key. Form duplicate keys use `StreamlitDuplicateElementKey`. **No `Streamlit` prefix** on the base name |
| `StreamlitInvalidFormCallbackError` | `on_change` inside forms |
| `StreamlitValueAssignmentNotAllowedError` | Session-state write forbidden |
| `UnserializableSessionStateError` | Session state serialization. **No `Streamlit` prefix** |

### Pages / navigation / query params / URLs

| Type | Role |
|---|---|
| `StreamlitPageNotFoundError` | Missing page path: `st.Page` file, `switch_page`, `page_link` |
| **`StreamlitInvalidURLError(url, protocols=...)`** | `st.logo(link=)` (`http`/`https`) and page-config menu items (default `http`/`https`/`mailto`) |
| `StreamlitQueryParamDictValueError` | Query param value is a dict |

### Theme / auth / secrets / time strings / bidi

| Type | Role |
|---|---|
| `StreamlitInvalidThemeError` / `ThemeOptionError` / `ThemeSectionError` | Theme config (mostly non-`st.*`) |
| `StreamlitAuthError` / `StreamlitMissingAuthlibError` | Auth |
| `StreamlitSecretNotFoundError` | Secrets (now Localizable: template + kwargs; [#16698](https://github.com/streamlit/streamlit/pull/16698)). Distinct failure modes carry `error_id` ([#16702](https://github.com/streamlit/streamlit/pull/16702)) |
| `StreamlitBadTimeStringError` | TTL / duration string parse |
| `BidiComponentError` | Common base so `except BidiComponentError` catches all four specialized types |
| `BidiComponent*` (4 types) | CCv2 bidirectional components. **No `Streamlit` prefix**; keep specialized |

---

## Custom exception centralization inventory

Scan of custom exception **classes** (rechecked 2026-08-28): user-facing `st.*`
errors belong in `lib/streamlit/errors.py` with a `Streamlit` prefix
(`lib/streamlit/AGENTS.md`). Internal runtime / server types stay local unless
they leak into the public API.

Chart-local helper classes were **folded and deleted** in
[#16707](https://github.com/streamlit/streamlit/pull/16707) (no aliases).
Post-1.63 re-evaluation found no measured user benefit from a broad relocation
or prefixing pass. The tables below are retained as inventory, not a current
implementation order. P2.4 keeps and centralizes the live
`MarshallComponentException` name; P2.3/P2.5/P4.5/P4.6 record the rejected
organization-only work.

### Fold chart helpers into tagged `StreamlitAPIException` — **done** ([#16707](https://github.com/streamlit/streamlit/pull/16707))

These lived in `lib/streamlit/elements/lib/built_in_chart_utils.py` and were
raised only from the built-in Altair/Vega helpers (`st.bar_chart`,
`st.line_chart`, …). They were **not** reusable catalog types. Folded to
tagged one-offs (classes deleted, no alias). Do **not** merge
`chart-invalid-color` with `errors.StreamlitInvalidColorError` — the chart
`color=` argument also accepts a column name, a theme name, and a list
matching `y`.

| Former type | `error_id` | Notes |
|---|---|---|
| `StreamlitColumnNotFoundError` | `chart-column-not-found` | Missing `x` / `y` / `sort` column |
| `StreamlitColorLengthError` | `chart-color-length-mismatch` | Color list length ≠ y-column list |
| `StreamlitInvalidColorError` (chart-local) | `chart-invalid-color` | Name collision with `errors.StreamlitInvalidColorError` |

Chart `x` type mismatches use `StreamlitInvalidParameterTypeError`. Chart
size uses `StreamlitValueError`.

### Historical move/prefix candidates

These are `StreamlitAPIException` / `StreamlitAPIWarning` /
`MarkdownFormattedException` subclasses that users can hit from `st.*`.

**Caching** (`runtime/caching/cache_errors.py`, `hashing.py`):

| Today | Suggested name |
|---|---|
| `UnhashableParamError` | `StreamlitUnhashableParamError` |
| `CacheReplayClosureError` | `StreamlitCacheReplayClosureError` |
| `UnserializableReturnValueError` | `StreamlitUnserializableReturnValueError` |
| `UnevaluatedDataFrameError` | `StreamlitUnevaluatedDataFrameError` |
| `UserHashError` | `StreamlitUserHashError` |
| `CachedStFunctionInBackgroundModeWarning` | `StreamlitCachedStFunctionInBackgroundModeWarning` |

**Widgets / components:**

| Today | Location | Suggested name |
|---|---|---|
| `CachedWidgetWarning` | `elements/lib/policies.py` | `StreamlitCachedWidgetWarning`. Passed to `st.exception(...)`, not raised |
| `MarshallComponentException` | Live: `components/v1/custom_component.py` (also re-exported). Unused duplicate: `components/types/base_custom_component.py` | Keep the public name/re-export; centralize one definition and drop the unused copy (P2.4) |

**Shown to the user, currently not in `errors.py`:**

| Today | Location | Suggested name |
|---|---|---|
| `MessageSizeError` | `runtime/runtime_util.py` | Keep local; moving/prefixing has no measured user benefit (P2.5 won’t-do) |
| `WidgetStateSizeError` | same | Keep local; moving/prefixing has no measured user benefit (P2.5 won’t-do) |
| `MediaFileStorageError` | `runtime/media_file_storage.py` | Keep its protocol name/location; add bounded reasons in P0.5a (rename is P4.6 won’t-do) |

`JSNumberBoundsException` in `js_number.py` should stay local. Call sites already
wrap it as `StreamlitJSNumberBoundsError`.

### Already in `errors.py`, missing `Streamlit` prefix

Post-1.63 verdict: keep these names. Prefix-only renames add compatibility and
telemetry churn without measured user benefit (P4.5 won’t-do).

| Type | Verdict |
|---|---|
| `DuplicateWidgetID` | Public base of `StreamlitDuplicateElementId` / `Key`. Never raised directly; tests (and likely apps) catch this name. Keep unchanged |
| `UnserializableSessionStateError` | User-facing session-state pickle failure. Keep unchanged |
| `BidiComponentInvalidIdError` / `…CallbackNameError` / `…DefaultKeyError` / `…UnserializableDataError` | Public CCv2 API. Keep specialized and unchanged; they already share `BidiComponentError` |

**Deleted as unused** (this series): `CustomComponentError`, `DeprecationError`,
`NoStaticFiles`, `BadDurationStringError`, `StreamlitModuleNotFoundError`,
`StreamlitInvalidMaxError`, and all identity aliases of `StreamlitValueError` /
`StreamlitMissingRequiredParameterError` / `StreamlitAPIWarning` (page-layout,
size, alignment, gap, sidebar, menu-key, persist, bind, missing-page-label).

Leave as infrastructure (no prefix needed): `Error`, `MarkdownFormattedException`,
`LocalizableStreamlitException`, `StreamlitAPIWarning`, `FragmentStorageKeyError`,
`FragmentHandledException`, `NoSessionContext`.

### Do not move (internal)

Not malformed `st.*` use. These are internal control-flow or protocol
types: they are caught by the runtime / CLI and are not meant to surface as
an uncaught exception in the app. Leave them local (not `errors.py`).

- `UnhashableTypeError`, `CacheKeyNotFoundError`, `CacheError`, `CacheStorage*`
- `ScriptControlException` / `StopException` / `RerunException` (`ScriptControlException` is a base only)
- `RuntimeStoppedError`, `SessionClientDisconnectedError`, `SessionStorageError`
- `DataframeSourceError`, `RetriesExceededError`, `InstallError`

### Unused vs keep

Scan of custom exception **classes** excluding deleted names (2026-08-28).
A zero `raise` count is not enough — some types are constructed, used as bases,
or exist for out-of-tree protocol implementors.

**Deleted (were unused or unused-after-fold):** `CustomComponentError`,
`DeprecationError`, `BadDurationStringError`, `NoStaticFiles`,
`StreamlitModuleNotFoundError`, `StreamlitInvalidMaxError`, plus the identity
aliases listed above.

**Keep — look unused if you only count `raise`, but they are used:**

| Type | Why it still counts as used |
|---|---|
| `DuplicateWidgetID` | Base of `StreamlitDuplicateElementId` / `Key`; tests still `pytest.raises(DuplicateWidgetID)` |
| `ScriptControlException` | Base of `StopException` / `RerunException` |
| `Error` / `StreamlitAPIWarning` / `LocalizableStreamlitException` / `MarkdownFormattedException` | Bases |
| `BidiComponentError` | Base of the four specialized bidi types |
| `CachedWidgetWarning` / `CachedStFunctionInBackgroundModeWarning` | Passed to `st.exception(...)`, not raised |
| `MessageSizeError` | Constructed and marshalled onto the websocket error element, not raised |
| `MarshallComponentException` in `custom_component.py` | Raised (args / JSON marshalling). The **duplicate** class on `BaseCustomComponent` is never raised |

**Protocol types never raised in-tree** (keep for implementors; do not delete):

| Type | Role |
|---|---|
| `SessionStorageError` | Documented on the `SessionStorage` protocol; `MemorySessionStorage` never raises it |
| `InvalidCacheStorageContextError` | Caught in `cache_data_api`; only a test fake raises it. Local-disk `check_context` logs a warning instead |

### Queue mapping

Remaining centralization work is ranked only in the [PR queue](#pr-queue):
cache errors and warnings are P2.3, `MarshallComponentException` is P2.4, and
message/widget-state size errors are P2.5. Direct media telemetry is P0.5a and
wrapped image context is P0.5b; renaming that protocol type is P4.6 won’t-do.
Optional prefix-only aliases are P4.5 won’t-do because telemetry does not
justify them.

---

## Already done

### Enum-like values → `StreamlitValueError` ([#16422](https://github.com/streamlit/streamlit/pull/16422), later adoption PRs)

- `label_visibility`, button `type` / `icon_position`, button-group `selection_mode` / `style`
- chart `on_select` / `theme` / `stack`, dialog `on_dismiss`
- cache `persist` / `scope`, nav `position`, rerun `scope`, logo `size`
- chat `accept_file` / `submit_mode` / sample rates, camera `resolution`
- metric `delta_color` / `delta_arrow`, feedback `options`, status `state`
- dataframe / plotly / pydeck invalid `selection_mode` membership
- space `size`, `gap`, vertical / horizontal alignment, sidebar state, menu-item keys
- `st.tabs` `default` / `on_change`; heading / table / form leftover enums
- slider `step=0` (including `timedelta(0)`); date/datetime homogeneous `format`
- `max_selections` / `max_upload_size` (positive-int constraint; `bool` rejected)

### Missing / empty required parameters ([#16508](https://github.com/streamlit/streamlit/pull/16508), [#16668](https://github.com/streamlit/streamlit/pull/16668))

`StreamlitMissingRequiredParameterError` is used for expander/popover `label`,
dialog `title`, chat-message `name`, toast `body`, `st.html` `body`, `st.pdf` `data`,
`st.Page` title / empty url path, `st.page_link` external label, `ButtonColumn`
callback `key`, empty `st.tabs`, empty `select_slider` / `menu_button` options,
empty `st.navigation` pages, and cache background-refresh missing `ttl`.
Constructor is `(parameter, *, detail=None)` — no command name.

### Telemetry-first types, coerces, page resolve ([#16637](https://github.com/streamlit/streamlit/pull/16637))

| Shipped type / change | Covers |
|---|---|
| `StreamlitWidgetAlreadyInstantiatedError` | Hottest former APIException: session_state set after widget |
| `StreamlitInvalidLayoutContextError` | Originally button/download/menu in form, submit outside, nested forms; later also `chat_input` in form, nested dialogs, `st.bottom`, fragment container writes, `st.rerun(scope="fragment")` outside a fragment |
| `StreamlitInvalidParameterTypeError` | Slider / date / time / datetime value types; `st.columns` `spec`; selectbox / radio index; progress; heading `anchor`; pagination `default`; graphviz / iframe / shortcut leftovers |
| `StreamlitDefaultNotInOptionsError` | Select / multiselect default not in `options` (`options_selector_utils`) |
| `StreamlitPageNotFoundError` adopted | `st.Page` missing file, `switch_page`, `page_link` path miss. **`page_link` KeyError bug fixed** (`url_pathname` is `NotRequired`) |
| `StreamlitDataframeConversionError` | `convert_anything_to_pandas_df` leftovers + Arrow serialize retry failure |
| `StreamlitDuplicateElementKey` for forms | Duplicate form key (was bare APIException) |
| Label / help coercion | `maybe_raise_label_warnings` returns `to_str(label)` (`None` → `""`); `to_help_str` for protobuf `help`; metric labels go through the same path. Collapsed button-group omitted labels stay empty so element IDs do not change |
| `st.columns` Integral spec | `numbers.Integral` (e.g. `np.int64`) accepted before `(1,) * spec` |

`format_uncaught_exception` now also emits:

- `TypeError:missing:<param>` for missing required positional / keyword-only args
- `ModuleNotFoundError:<module>` / `ImportError:<module>` for an **allowlist** of Streamlit-related prefixes (`pyarrow`, `pandas`, `streamlit`, …) — private app modules stay unsuffixed
- `AttributeError:<attribute>` for missing top-level `streamlit` attributes
- `LocalizableStreamlitException` with `parameter` in `exec_kwargs` → `<Type>:<parameter>` (covers `StreamlitValueError`, `StreamlitMissingRequiredParameterError`, `StreamlitInvalidParameterTypeError`, `StreamlitValueOutOfRangeError`)
- `StreamlitAPIException` with `error_id` (when there is no `parameter`) → `<Type>:<error_id>` ([#16702](https://github.com/streamlit/streamlit/pull/16702))

Not shipped from the original tracking sketch: `TypeError:positional`, `TypeError:proto`, `TypeError:byteslike`, `MediaFileStorageError:open`, generic `command`/`kind` suffixes, free-form `reason=` on `StreamlitAPIException` (kebab-case `error_id` shipped instead).

### Shared parameter types + layout fold ([#16668](https://github.com/streamlit/streamlit/pull/16668) / [#16656](https://github.com/streamlit/streamlit/pull/16656))

- `StreamlitIncompatibleParametersError` for `wrap=False`+`horizontal=False`,
  `filter_mode=None`+`accept_new_options`, `bind='query-params'`+`type='password'`,
  cache `refresh_mode='background'`+`persist`, `selection_default`+`on_select='ignore'`,
  `required=True`+`selection_mode='multi'`, widget `on_change`+`callbacks`,
  external `st.Page`+`default=True`, video `subtitles`+YouTube URL.
- Size / gap / alignment / sidebar / menu-key specialized classes folded into
  `StreamlitValueError` and then deleted (no aliases on `develop`).
- Remaining type/value migrations: navigation page input, heading `anchor`,
  progress value type, connection factory type, media leftovers.

### Range split ([#16690](https://github.com/streamlit/streamlit/pull/16690) / [#16701](https://github.com/streamlit/streamlit/pull/16701))

- Inverted `min_value` / `max_value` → `StreamlitInvalidMinMaxError` on
  number/date/datetime inputs. Slider swaps reversed bounds after
  [#16716](https://github.com/streamlit/streamlit/pull/16716) and raises only
  for equal bounds; number/date/datetime inputs allow `min == max`.
- Closed-interval values → `StreamlitValueOutOfRangeError`: `st.progress`,
  `st.feedback` default, `st.pagination` default, radio/selectbox `index`,
  `time_input` / `datetime_input` `step`.
- Date/datetime `value` outside min/max → `StreamlitValueBelowMinError` /
  `StreamlitValueAboveMaxError`.
- `st.logo(link=)` → `StreamlitInvalidURLError`.
- `BidiComponentError` common base.

### Secrets localizable ([#16698](https://github.com/streamlit/streamlit/pull/16698))

`StreamlitSecretNotFoundError` is a `LocalizableStreamlitException`. Call sites
pass a format template and kwargs so a secrets path or TOML diagnostic containing
`{` / `}` no longer raises `KeyError`.

### One-off `error_id` telemetry ([#16702](https://github.com/streamlit/streamlit/pull/16702))

Remaining genuine one-off `StreamlitAPIException` sites pass a stable kebab-case
`error_id` (94 unique slugs). `format_uncaught_exception` emits
`StreamlitAPIException:<error_id>`. User-facing messages are unchanged.

Authoring rules (also in `lib/streamlit/AGENTS.md`):

- Unique per distinct error; reuse the same id when the same error is raised
  from multiple sites (`page-nested-url-path`, `styler-default-uuid-must-be-string`).
- Literal kebab-case only — no widget keys, file paths, or free-text values.
- Every production `StreamlitAPIException(...)` must pass `error_id`
  (`lib/tests/streamlit/errors_test.py`). Prefer a specialized type when one
  fits.
- On Localizable types, `parameter` still wins over `error_id`. `error_id` is
  popped before `str.format` so it is not interpolated.

### Allowlist + native `st.*` leaks ([#16707](https://github.com/streamlit/streamlit/pull/16707))

The `_UNTAGGED_STREAMLIT_API_EXCEPTION_SITES` allowlist is **gone**. Former
untagged sites either adopted a specialized type or gained `error_id`.
User-facing native `st.*` raises on the high-priority list also moved to
Streamlit types. Optional-dependency imports stay native. Details:
[What #16707 shipped](#what-16707-shipped).

---

## Production telemetry (hottest uncaught exception × command)

Page-profile telemetry records `uncaught_exception` via
`format_uncaught_exception` in `lib/streamlit/runtime/metrics_util.py` and
attributes it to the last `gather_metrics` command on that run.

The table below was ranked from **pre-migration** production data (addendum
2026-08-25). After the shipped PRs, most of those buckets move to dedicated
types. Keep using the new labels to confirm the drop; remaining
`StreamlitAPIException` rows are mostly one-off policy / operation failures.

**How to read the labels:**

- The exception string is `type(exc).__name__`, optionally `:<param>` or
  `:<error_id>`. Subclasses are **not** rolled up.
- A bare `StreamlitAPIException` row (no suffix) should not appear after
  [#16707](https://github.com/streamlit/streamlit/pull/16707): every
  production constructor passes `error_id`. Tagged one-offs appear as
  `StreamlitAPIException:<error_id>`.
- `TypeError` / `ValueError` / `KeyError` / `ImportError` on high-frequency
  commands (`markdown`, `dataframe`, `button`, …) are **noisy**: they include
  failures **inside** the command **and** user-code errors after it (last
  command still in the tracked list). Dedicated Streamlit types and
  `MediaFileStorageError` are much more likely to originate in the command.

### Likely causes for the top combinations (updated for shipped types)

| Former telemetry | Command | Now (typical) | Remaining / notes |
|---|---|---|---|
| `StreamlitAPIException` | `session_state.set_item` / `set_attr` | **`StreamlitWidgetAlreadyInstantiatedError`** | Empty / reserved keys still other errors |
| `MediaFileStorageError` | `image` | unchanged | Local path Streamlit cannot open. Still a coerce/warn candidate |
| `TypeError` | `image` | unchanged | Unsupported type falling through to `BytesIO` / PIL; unexpected kwargs |
| `StreamlitAPIException` | `Page` | **split:** missing file → `StreamlitPageNotFoundError`; missing title / empty url path → `StreamlitMissingRequiredParameterError`; external+`default` → `StreamlitIncompatibleParametersError` | Nested / null-byte / UNC path policy and `Page.run()` “cannot be called directly” now tagged (`page-nested-url-path`, `page-path-contains-null-bytes`, `page-network-path-not-supported`, `page-cannot-be-called-directly`) |
| `StreamlitAPIException` | `switch_page` | **`StreamlitPageNotFoundError`** | External URL tagged `switch-page-external-url-not-supported` |
| `ImportError` | `dataframe` | **`ImportError:pyarrow`** (allowlisted) or `StreamlitDataframeConversionError` for convert leftovers | Last-command user `import` still unsuffixed if not allowlisted |
| `StreamlitAPIException` | `slider` | **split:** mixed/wrong types → `StreamlitInvalidParameterTypeError:value`; out-of-range after serialize → `ValueBelowMin` / `AboveMax`; equal bounds → **`StreamlitInvalidMinMaxError`**; `step=0` → **`StreamlitValueError`**; JS-unsafe datetime → **`StreamlitJSNumberBoundsError`** ([#16707](https://github.com/streamlit/streamlit/pull/16707)) | 1.63 also raised `StreamlitInvalidMinMaxError` for reversed bounds; current `develop` swaps them ([#16716](https://github.com/streamlit/streamlit/pull/16716)). |
| `ValueError` | `dataframe` | convert leftovers → **`StreamlitDataframeConversionError`** | Unsupported format / multi-column→series shipped in [#16707](https://github.com/streamlit/streamlit/pull/16707). Last-command / Styler `KeyError` is unchanged |
| `TypeError` | `markdown` | missing `body` → **`TypeError:missing:body`**; `help=` protobuf TypeError should drop after `to_help_str` | Unexpected kwargs still `TypeError:<param>` |
| `TypeError` | `columns` | numpy integer spec **coerced**; other bad spec → **`StreamlitInvalidParameterTypeError:spec`**; 0 / negative → `StreamlitInvalidColumnSpecError` | Extra positional after `gap` still TypeError |
| `TypeError` | `selectbox` | missing `options` → **`TypeError:missing:options`**; non-string label coerced | Invalid index type → `StreamlitInvalidParameterTypeError`; index out of range → **`StreamlitValueOutOfRangeError:index`** |
| `StreamlitAPIException` | `multiselect` | **`StreamlitDefaultNotInOptionsError`**. Count vs `max_selections` is `StreamlitSelectionCountExceedsMaxError`; bad `max_selections` is `StreamlitValueError` | Incomparable option types tagged `incomparable-select-options` |
| `TypeError` | `button` | missing / non-string `label` **coerced** (`None` → `""`); unexpected kwargs still `TypeError:<param>` | |
| `TypeError` | `dataframe` | convert/Arrow leftovers → **`StreamlitDataframeConversionError`** | Unexpected kwargs on older versions still TypeError |
| `StreamlitAPIException` | `data_editor` | **`StreamlitAPIException:data-editor-*`** | Duplicate columns / `_index` name / incompatible `column_config` / unsupported index. Still no dedicated type |
| `StreamlitAPIException` | `dataframe` | convert wrap → **`StreamlitDataframeConversionError`**; invalid `on_select` membership already `StreamlitValueError`; `selection_default`+`on_select='ignore'` and row/column/cell mode exclusivity → **`StreamlitIncompatibleParametersError`** ([#16707](https://github.com/streamlit/streamlit/pull/16707)) | |
| `TypeError` | `metric` | non-string `label` **coerced** (custom TypeError removed) | `value`/`delta` wrap `from_number()` as `StreamlitInvalidParameterTypeError` ([#16707](https://github.com/streamlit/streamlit/pull/16707)); unexpected kwargs |
| `StreamlitAPIException` | `button` | in-form → **`StreamlitInvalidLayoutContextError`**. Invalid `type` already `StreamlitValueError` | Invalid `shortcut` / icon now tagged (`shortcut-*`; `invalid-icon`, `invalid-emoji-shortcode`, `invalid-image`, `invalid-emoji`, `invalid-material-icon` after [#16900](https://github.com/streamlit/streamlit/pull/16900)) |
| `StreamlitAPIException` | `date_input` | wrong types → **`StreamlitInvalidParameterTypeError`**; min > max → **`StreamlitInvalidMinMaxError`**; default outside range → **`ValueBelowMin` / `AboveMax`**; invalid `format` → **`StreamlitValueError`** | `min == max` remains valid |
| `StreamlitAPIException` | `logo` | invalid `size` already `StreamlitValueError`; bad `link` → **`StreamlitInvalidURLError`** | Image-load failure still fatal, now tagged `logo-invalid-image` / `logo-invalid-icon-image` |
| `TypeError` | `text_input` | missing / non-string `label` **coerced** | Unexpected kwargs |
| `StreamlitAPIException` | `navigation` | empty pages → **`StreamlitMissingRequiredParameterError`**; bad page type → **`StreamlitInvalidParameterTypeError`** | Duplicate URL pathnames / multiple `default=True` / only-external-pages now tagged (`navigation-*`). Plus last-command bleed from `pg.run()` |
| `KeyError` | `dataframe` | unchanged | Styler internals or last-command `df[col]` |
| `KeyError` | `page_link` | **fixed** → **`StreamlitPageNotFoundError`** when the default registry omits `url_pathname` | |
| `StreamlitAPIException` | `form` | nested → **`StreamlitInvalidLayoutContextError`**; dup key → **`StreamlitDuplicateElementKey`** | |
| `StreamlitAPIException` | `form_submit_button` | outside form → **`StreamlitInvalidLayoutContextError`** | Invalid `shortcut` / icon now tagged |
| `StreamlitAPIException` | `download_button` | in form → **`StreamlitInvalidLayoutContextError`** | `data` not str/bytes/file/callable tagged `download-button-invalid-binary-data-format` |
| `StreamlitAPIException` | `progress` / `feedback` / `pagination` / `radio` | **`StreamlitValueOutOfRangeError:<parameter>`** (or `StreamlitInvalidParameterTypeError` for pagination `default`) | Pagination `num_pages` / `max_visible_pages` tagged `pagination-invalid-*` ([#16707](https://github.com/streamlit/streamlit/pull/16707)); type vs value split [cut for size](#cut-from-16707-size) |

### Highest-volume remaining work (post-#16707)

One-off policy / serialization failures are tagged (`error_id`). The untagged
allowlist and high-priority native `st.*` leaks shipped in
[#16707](https://github.com/streamlit/streamlit/pull/16707). The 1.63 and
1.65 + 1.66 snapshots agree that remaining leverage is behavior, messages, and
measurement. Rates below are the
[2026-10-15 zero-filled means](#post-165-production-snapshot-2026-10-15).

| Cluster | Why it still matters |
|---|---|
| Unknown top-level/container commands | P0.1 shipped in 1.65 ([#16912](https://github.com/streamlit/streamlit/pull/16912)). `AttributeError:<attribute>` is still 0.16798% across 1,474 names. Mapped removals are 0.02781% of that sum, led by `experimental_rerun` (0.01171%) and `cache` (0.00949%). Container misses stay at 0.00983% (`invalid-streamlit-command`) and are open as P0.3; the command export does not attribute them |
| Element identity and state | Duplicate auto-ID 0.14797%, widget-already-instantiated 0.11689%, duplicate key 0.09034%. [#17016](https://github.com/streamlit/streamlit/pull/17016) improved the session-state messages; the rates stayed put. Read-only keys are a separate 0.00903% (`StreamlitValueAssignmentNotAllowedError`). P0.6 is the open guidance change. Command mixes for duplicate ID and duplicate key are unchanged, including Plotly at 24% of duplicate auto-IDs |
| Removed parameters | Confirmed fixed on 1.65 + 1.66: `TypeError:use_column_width` is 0.00044% (was 0.07644%). The all-version command export still shows it on `image` from older versions. `TypeError:use_container_width` is 0.00165% and does not justify the same shim |
| Conversion / media | `MediaFileStorageError` is still unsuffixed. Its 0.07702% mean is one bucket at 0.237% and one thin bucket at 0.039%; the other nine are 0.046–0.088%. `UnidentifiedImageError` is 0.01225% on `image`. `logo-invalid-image` is 0.01117%. P0.5a is still the measurement gap |
| Icons | [#16900](https://github.com/streamlit/streamlit/pull/16900) split the old 0.01706% `invalid-emoji` label. The cluster total is 0.01635%. `invalid-emoji-shortcode` is 0.00072%, so P3.3 is not justified by volume |
| Page / navigation | `navigation-duplicate-url-pathname` is 0.01243%. Keep the app-global uniqueness invariant; document it and identify both colliding page sources (P1.2). `StreamlitPageNotFoundError` is 0.06351% |
| Numeric policy | `StreamlitMixedNumericTypesError` is 0.01396% and entirely `number_input`. P1.3 still splits reasons before any int-to-float promotion. `StreamlitInvalidMinMaxError` is flat at 0.01333%: the slider swap and the number-input inverted-bounds check offset. The all-version command mix is still 90% `slider` because pre-1.64 apps remain |
| Centralize custom classes | Charts folded in #16707. Cache / marshall / message-size types still live outside `errors.py` |
| Native / external leftovers | Optional-dep imports stay native on purpose. `ModuleNotFoundError:plotly` (0.177%) and `matplotlib` (0.071%) are app-level imports, not `st.plotly_chart` / `st.pyplot` failures. Config / theme / `st.App` / CCv2 registry still raise builtins. See [Native and external exception types](#native-and-external-exception-types) |

---

## Finer-grained tracking (like `TypeError:<param>`)

Specific types were the highest-leverage migration step and now make the
hottest public-API buckets countable. For remaining work, add a type or suffix
only when it unlocks a concrete remediation or behavior decision; the 1.63
and 1.65 + 1.66 snapshots both favor messages, documentation, and targeted
fallbacks.

### 1. Specific exception types

| Type | Telemetry label | Status |
|---|---|---|
| `StreamlitWidgetAlreadyInstantiatedError` | type name (uses `key`, not `parameter`, so no user-key leak) | **Shipped** |
| `StreamlitInvalidLayoutContextError` | type name only (not Localizable) | **Shipped** including `chat_input` in form, nested dialogs, `st.bottom`, fragment writes, `st.rerun(scope="fragment")` |
| `StreamlitDefaultNotInOptionsError` | type name (`value` is not `parameter`) | **Shipped** (fail-fast). `st.tabs` `default` uses `StreamlitValueError` |
| `StreamlitInvalidParameterTypeError` | `StreamlitInvalidParameterTypeError:<parameter>` | **Shipped** including CCv2 `css`/`js`, chart `x`, `write_stream` generator, color-picker value, PDF `data`, `App.run(config=)`, pydeck `selection_mode` type, `st.json(expanded=)`, metric `value`/`delta`, media binary, subtitles type ([#16707](https://github.com/streamlit/streamlit/pull/16707)). Connection class stays a tagged one-off (`connection-not-base-connection-subclass`) |
| `StreamlitPageNotFoundError` | type name (`page` is not `parameter`) | **Shipped** for Page file / switch_page / page_link |
| `StreamlitMissingRequiredParameterError` | `StreamlitMissingRequiredParameterError:<parameter>` | **Shipped** including empty sequences, `st.pyplot(fig)`, empty Vega spec, SQL connection params ([#16707](https://github.com/streamlit/streamlit/pull/16707)) |
| `StreamlitIncompatibleParametersError` | type name only | **Shipped** for two-option conflicts **and** cluster F exclusive values (dataframe row/column/cell, pydeck single vs multi, `lazy=True` + `on_select`, `wrap=False` + `unsafe_allow_html=True`) ([#16707](https://github.com/streamlit/streamlit/pull/16707)). Pills multiple defaults + `selection_mode='single'` and Vega `on_select` without spec selections were tagged instead |
| `StreamlitDataframeConversionError` | type name (no `:<kind>`) | **Shipped** |
| `StreamlitInvalidMinMaxError` | type name | **Shipped** ([#16701](https://github.com/streamlit/streamlit/pull/16701), [#16895](https://github.com/streamlit/streamlit/pull/16895)). Number/date/datetime inputs reject inverted bounds; slider swaps them and rejects equal bounds |
| `StreamlitValueOutOfRangeError` | `StreamlitValueOutOfRangeError:<parameter>` | **Shipped** ([#16701](https://github.com/streamlit/streamlit/pull/16701)) for progress / feedback / pagination default / radio+selectbox index / time+datetime step |
| `StreamlitInvalidURLError` | type name | **Shipped** for `st.logo(link=)` and page-config menu items |
| `StreamlitMediaNotFoundError` | — | **Not shipped** |
| `StreamlitAPIException` + `error_id` | `StreamlitAPIException:<error_id>` | **Shipped** ([#16702](https://github.com/streamlit/streamlit/pull/16702), required on every production site in [#16707](https://github.com/streamlit/streamlit/pull/16707)). Prefer a specialized type when one fits |
| `StreamlitUnsupportedDataFormatError` | — | **Not shipped** (data_editor now tagged `data-editor-*`, no dedicated type) |

`format_uncaught_exception` suffixes Localizable exceptions that put `parameter`
in `exec_kwargs`, then falls back to `error_id` when set. New types that should
appear as `<Type>:<suffix>` must use the `parameter` kwarg name (or extend the
helper). Do **not** put widget keys, file paths, or free-text messages into
`parameter` or `error_id`.

### 2. Enrich remaining builtins (fast, no API change)

| Today | Proposed / shipped | Notes |
|---|---|---|
| `TypeError:use_container_width` | **shipped** | unexpected keyword |
| `TypeError:missing:<param>` | **shipped** | missing required positional / keyword-only |
| `TypeError` | `TypeError:positional` | still unsuffixed (`takes N positional arguments but M were given`) |
| `TypeError` | `TypeError:proto` | protobuf “bad argument type” — label/`help` path should be much quieter after `to_str` / `to_help_str` |
| `TypeError` | `TypeError:byteslike` | `st.image` figures; still unsuffixed |
| `ImportError:<module>` | **shipped, allowlisted** | private app modules stay plain `ImportError` |
| `AttributeError:<attribute>` | **shipped** | missing top-level `streamlit` attrs only |
| `MediaFileStorageError:open` | **not shipped** | still the type name only |
| `StreamlitAPIException:<error_id>` | **shipped** [#16702](https://github.com/streamlit/streamlit/pull/16702) | kebab-case slug on remaining one-offs; `parameter` still wins on Localizable types. Not a free-form `reason=` |

---

## Warn / coerce instead of raising

Fail-fast stays the default (`lib/streamlit/AGENTS.md`, principle 23). A warning
or coerce is reasonable only when **all** of these hold:

1. There is a **single obvious recovery** (stringify, drop the bad default, skip
   a decorative media element).
2. Continuing does **not** silently corrupt widget/session state or hide missing
   data the user asked to see as a table.
3. The rest of the script can still produce a useful UI.

Precedent already in tree: empty widget labels warn; session-state + default
duplication warns; query-param values not in `options` are **dropped**; slider
**expands** min/max to include `value`; markdown `body` and widget `label` /
`help` / text_input `value` are stringified; `st.columns` accepts `Integral`.

Use `st.exception(StreamlitAPIWarning(…))` when a stack in the app is useful
(cached-widget warning), otherwise `st.warning` + logger. Prefer `show_once`
for high-frequency paths.

### Coerce / warn

| Situation | Status |
|---|---|
| Non-string `label` / `help` / `placeholder` | **Shipped:** `to_str` / `to_help_str`; metric uses `maybe_raise_label_warnings`. `None` labels become `""` (empty-label warning). Collapsed button-group omitted labels stay empty |
| `st.columns(np.int64(3))` / pandas integer `spec` | **Shipped:** treat `numbers.Integral` as `int` |
| `st.columns(["1", "2"])` numeric strings | Still optional / maybe wrap as `InvalidParameterType` |
| `st.number_input` mixed int/float | Still raises `StreamlitMixedNumericTypesError` (0.01364% on 1.63, 0.01396% on 1.65+1.66, 100% `number_input`). P1.3 splits reasons before selective promotion is considered in P3.4 |
| Multiselect / select `default` not in `options` | **Not coerced** — now `StreamlitDefaultNotInOptionsError` (fail-fast). Query-param binding still drops invalid values |
| Empty / malformed `icon=` | **Shipped [#16900](https://github.com/streamlit/streamlit/pull/16900):** empty/whitespace means no icon; non-strings are typed; invalid icon/shortcode/image/emoji/Material cases are separated. On 1.65 + 1.66 the cluster total is 0.01635% (old `invalid-emoji` was 0.01706%); `invalid-emoji-shortcode` is 0.00072%, so P3.3 stays product-gated and is not justified by volume |
| `st.image` missing / unreadable file | Still `MediaFileStorageError`. P0.5a measures direct reasons first; direct-not-found placeholder is P3.6 |
| `st.logo` invalid image | Still wraps every inner exception as fatal APIException (`logo-invalid-image` / `logo-invalid-icon-image`). P0.5b preserves context; optional icon fallback is P3.1b and primary logo fallback is P3.8 |
| Pandas Styler exceeds whole-frame limit | Still raises `styler-exceeds-max-elements`. P1.5 improves guidance; visibly warning + rendering unstyled is P3.2 |
| No secrets source for optional lookup | Still raises `StreamlitSecretNotFoundError:no-secrets-found`. P1.4 measures access operation before P3.5 considers `.get` / membership fallback |
| `date_input` default outside min/max | **Raises** `StreamlitValueBelowMinError` / `StreamlitValueAboveMaxError` |
| Slider datetime too far from 1970 | Still raises, now **`StreamlitJSNumberBoundsError`** ([#16707](https://github.com/streamlit/streamlit/pull/16707)). Clamp-to-range + warning remains a product call |

### Maybe (product call)

| Situation | If we warn instead | Risk |
|---|---|---|
| `st.download_button` inside a form | Allow it (downloads are not form submit) + warning, or treat as a documented limitation and keep the raise | Changing form semantics. Today: `StreamlitInvalidLayoutContextError` |
| `st.button` inside a form | Auto-promote to `form_submit_button` | Too magical; can submit accidentally. Today: `StreamlitInvalidLayoutContextError` |
| `Page` / `switch_page` file not found | — | Navigation is broken; keep raising (`StreamlitPageNotFoundError`) |
| data_editor unsupported type / index | — | Return value would be wrong; keep raising |
| dataframe convert failure | — | User asked to see data; a blank table hides the bug. Keep raising (`StreamlitDataframeConversionError`) |

### Do not warn — keep raising

- Session-state write after the widget is instantiated (would desync UI vs state).
- Nested forms; `form_submit_button` outside a form.
- Empty `st.navigation`; duplicate URL pathnames; multiple defaults.
- Incomparable select/multiselect options (numpy arrays as elements).
- `step=0` on slider.
- `download_button` `data` type we cannot serialize.

---

## Unification candidates among existing specialized classes

### 1. Alignment / gap / sidebar → `StreamlitValueError`

| Status | **Done** ([#16668](https://github.com/streamlit/streamlit/pull/16668) / [#16656](https://github.com/streamlit/streamlit/pull/16656)). Specialized classes and aliases deleted. `StreamlitInvalidColumnSpecError` stays — structural, not enum |

### 2. Width / Height / Size → shared dimension base

| Classes | `StreamlitInvalidWidthError`, `HeightError`; size is now `StreamlitValueError` |
|---|---|
| Status | **Partial.** Size message drift vs `validate_space_size` is **fixed**. A shared base under Width/Height is low-leverage queue row P4.1 |

### 3. ThemeError / ThemeOptionError / ThemeSectionError

| Status | **Open, unqueued** — mostly `config_util.py` / `theme_util.py`, not `st.*`; P2.1c covers concrete startup config/theme leaks, while flattening these classes is P4.4 won’t-do |

### 4. ValueBelowMin / ValueAboveMax

| Status | Pair kept. **Adopted:** `time_widgets` min/max/value and slider equal bounds use `ValueBelowMin` / `ValueAboveMax` / `InvalidMinMaxError`; reversed slider bounds are swapped after [#16716](https://github.com/streamlit/streamlit/pull/16716) |

### 5. DuplicateElementId / Key / DuplicateWidgetID

Already unified under `DuplicateWidgetID`. Form duplicate keys now go through
`StreamlitDuplicateElementKey`. Do **not** flatten further.

The two concrete follow-ups are different:

- **User-provided duplicate keys (P0.6):** the shared element registry rejects
  one `key` reused by different regular widgets or keyed elements, including
  across element types and containers. Keyed containers and widgets collide;
  columns, tabs, and nesting do not create namespaces. Form IDs and fragment
  definition keys use separate internal registries, so the implementation is
  not literally one universal set, but advising globally unique app keys is
  the safest user contract. Current public docstrings repeatedly say "No two
  widgets may have the same key," which is prominent but too narrow, and the
  bundled skill has no general uniqueness guidance. P0.6 updates the common
  message, standard key prose, and skill guidance without changing fail-fast
  behavior.
- **Auto-generated IDs ([#16721](https://github.com/streamlit/streamlit/issues/16721),
  P3.7):** investigate stable container context for unkeyed elements, motivated
  by repeated widgets in chat/fragments/columns and elements such as audio that
  can recommend a key they do not support. Never hash user-facing container
  labels, and never let inferred context override an explicit element key.
  The issue also tracks whether form/fragment keys should join regular
  duplicate-key checks or remain separate namespaces that contribute stable
  parent context. `st.form` already contributes `form_id` to unkeyed child IDs;
  fragment keys do not. Unifying registries is compatibility-sensitive because
  some equal form/fragment/element key strings and repeated call sites of one
  keyed fragment definition are currently valid.

### 6. PageNotFound vs missing title / empty path

Different failure modes. **Do not merge.** Page-not-found call sites converged
in [#16637](https://github.com/streamlit/streamlit/pull/16637). Missing title /
empty url path use `StreamlitMissingRequiredParameterError` directly (the
`StreamlitMissingPageLabelError` alias was deleted).

### 7. BidiComponent* errors

Keep specialized. They now share `BidiComponentError` ([#16690](https://github.com/streamlit/streamlit/pull/16690)).
Keep the existing unprefixed public names; prefix-only aliases are P4.5
won’t-do without measured adoption.

### 8. `StreamlitInvalidMaxError` vs bare positive-int patterns

| Status | **Mostly done.** `StreamlitInvalidMaxError` **removed** ([#16690](https://github.com/streamlit/streamlit/pull/16690)); `max_selections` / `max_upload_size` use `StreamlitValueError`. `bool` is rejected. `max_selections` accepts `numbers.Integral` (excluding `bool`); `max_upload_size` still requires a built-in `int`. Pagination `num_pages` / `max_visible_pages` stay tagged (`pagination-invalid-*`); type vs value split [cut for size](#cut-from-16707-size). `iframe` / custom component `tab_index` (allows -1) is already `StreamlitValueError` |

---

## Recurring bare `StreamlitAPIException` clusters

Most reusable clusters are typed. Remaining one-offs are tagged
(`StreamlitAPIException:<error_id>`) and should stay that way unless
telemetry later shows a new reusable cluster.

### A. Missing required parameter / empty label — **shipped**

Includes empty sequences (`st.tabs([])`, `select_slider` / `menu_button` options,
`st.navigation` pages), `st.pyplot(fig)`, empty Vega spec, and SQL connection
params ([#16707](https://github.com/streamlit/streamlit/pull/16707)).
Custom-component `path`/`url` was tagged
(`custom-component-path-or-url-required`) rather than migrated.

### B. Nesting / placement forbidden — **shipped**

**Shipped:** nested forms, button/download/menu in form, submit outside form,
`chat_input` in form, nested dialogs, `st.bottom` in sidebar/dialog/event
containers, fragment container write restrictions, `st.rerun(scope="fragment")`
outside a fragment.

Keep `StreamlitInvalidFormCallbackError` separate. Parallel-fragment APIs
unsafe on the initial page load (`runtime/fragment.py`) now use
`StreamlitInvalidLayoutContextError` with
`error_id="parallel-fragment-unsafe-api-on-initial-load"`
([#16707](https://github.com/streamlit/streamlit/pull/16707)). Session-scoped
cache reads off the app thread were tagged
(`session-scoped-cache-outside-app-thread`) rather than migrated.

### C. Incompatible option combinations — **shipped**

**Type:** `StreamlitIncompatibleParametersError(first_use, second_use, *other_uses, *, explanation=None)`.
Pass `parameter=value` when the conflict depends on a value (`wrap=False`);
otherwise the bare name (`on_change`). Telemetry is the type name only.

**Adopted:** `wrap=False` + `horizontal=False`; `filter_mode=None` +
`accept_new_options=True`; `bind='query-params'` + `type='password'`; cache
`refresh_mode='background'` + `persist`; `selection_default` + `on_select='ignore'`;
`required=True` + `selection_mode='multi'`; widget `on_change` + `callbacks`;
external `st.Page` + `default=True`; video `subtitles` + YouTube URL.

**Adopted in [#16707](https://github.com/streamlit/streamlit/pull/16707):**
`lazy=True` + `on_select`; `wrap=False` + `unsafe_allow_html=True`; dataframe
row/column/cell mode exclusivity; pydeck single vs multi-object.

**Tagged rather than migrated:** `st.pills` multiple defaults +
`selection_mode='single'` (`button-group-single-select-multiple-defaults`);
Vega `on_select` without spec selections
(`vega-on-select-without-spec-selections`). Continue adopting this type for
true two-option conflicts.

### D. Type mismatches — wrong Python type, not enum — **shipped**

**Shipped:** time/date/slider value types, selectbox/radio index, `st.columns`
spec, progress, heading `anchor`, navigation page input, tabs non-strings,
pagination `default`, CCv2 `css` / `js`, built-in chart `x`, `write_stream`
generator type, color-picker value type, PDF `data` type, `App.run(config=)`,
pydeck `selection_mode` type, `st.json(expanded=)`, metric `value` / `delta`,
media binary, subtitle type ([#16707](https://github.com/streamlit/streamlit/pull/16707)).

**Tagged rather than migrated:** `st.connection` class not a `BaseConnection`
subclass (`connection-not-base-connection-subclass`);
`st.download_button` `data` (`download-button-invalid-binary-data-format`).

`st.App(secrets=)` not a mapping is still a native `TypeError` (config /
`st.App` workstream). Continue adopting `StreamlitInvalidParameterTypeError`
behind shared validators.

### E. Empty options / non-empty collections — **folded into A**

Empty sequences use **`StreamlitMissingRequiredParameterError`**. Adopted for
`st.tabs`, `select_slider`, `menu_button`, `st.navigation`, `st.pyplot(fig)`,
empty Vega spec, and SQL connection params.

### F. Mutual exclusivity — **shipped** ([#16707](https://github.com/streamlit/streamlit/pull/16707))

Dataframe row/column/cell mode conflicts and pydeck single vs multi-object
use `StreamlitIncompatibleParametersError`. Invalid unknown modes already use
`StreamlitValueError`. A dedicated `StreamlitMutuallyExclusiveValuesError` is
not needed unless telemetry later wants the parameter name.

### G. Integer / index constraints — **mostly shipped**

`max_selections` / `max_upload_size` → `StreamlitValueError`. Radio/selectbox
index and pagination `default` → `StreamlitValueOutOfRangeError`. Pagination
`num_pages` / `max_visible_pages` stay tagged one-offs
(`pagination-invalid-num-pages`, `pagination-invalid-max-visible-pages`); the
type vs value split is [cut from #16707](#cut-from-16707-size).

### H. Bounds — **shipped**

`time_widgets` min/max/value and slider inverted/equal bounds use
`ValueBelowMin` / `ValueAboveMax` / `InvalidMinMaxError`. Closed intervals use
`StreamlitValueOutOfRangeError`. Slider datetime too far from 1970 uses
`StreamlitJSNumberBoundsError` ([#16707](https://github.com/streamlit/streamlit/pull/16707)).

### I. URL validation — **shipped**

`st.logo(link=)` and page-config menu items use `StreamlitInvalidURLError`.

### J. Default not in options — **shipped**

Select / multiselect defaults go through `StreamlitDefaultNotInOptionsError`.
`st.tabs` `default` uses `StreamlitValueError`.

---

## What should NOT be unified

| Keep specialized | Why |
|---|---|
| BidiComponent* | Domain-specific; low volume; already share `BidiComponentError` |
| Duplicate Id vs Key | Different user fixes; already share `DuplicateWidgetID` |
| PageNotFound vs MissingRequiredParameter | Resolve failure ≠ missing arg |
| FormCallback / ValueAssignmentNotAllowed / WidgetAlreadyInstantiated | Unique policy semantics |
| SelectionCountExceedsMax | Runtime/state narrative, not simple param validation |
| MixedNumericTypes / JSNumberBounds / NumberFormat | number_input-specific |
| InvalidColor / BadTimeString / SecretNotFound / Auth | Format / domain specific |
| InvalidColumnSpec | Structural, not enum |
| Width / Height **public names** | High test / `isinstance` surface — share a base, don’t erase |
| One-off media / map / pdf / write / parser errors | Low replication; now tagged (`map-*`, `pdf-*`, `write-stream-*-parse-failed`, …) |
| Fragment parallel-write **thread-safety** messages | Rare runtime concurrency policy (not layout context). Initial-load API restriction in `fragment.py` now uses `StreamlitInvalidLayoutContextError` ([#16707](https://github.com/streamlit/streamlit/pull/16707)) |
| `st.Page` nested / null-byte / UNC path policy | Three distinct path-policy reasons; tagged `page-nested-url-path` / `page-path-contains-null-bytes` / `page-network-path-not-supported` |
| Navigation uniqueness / multiple-default policy | App-wide invariants, not a single parameter contract; tagged `navigation-*` |
| `JSNumberBoundsException` | Internal; already wrapped as `StreamlitJSNumberBoundsError` |
| Cache storage / hashing internals (`UnhashableTypeError`, `CacheKeyNotFoundError`, `CacheError`, `CacheStorage*`) | Not user-facing API errors |
| `SessionStorageError` / `InvalidCacheStorageContextError` | Protocol hooks for out-of-tree backends; not raised by in-tree implementations |
| Script control / runtime plumbing (`StopException`, `RerunException`, `RuntimeStoppedError`, session client errors) | Control flow, not malformed `st.*` |
| Mapping-protocol `KeyError` / `AttributeError` / `TypeError` on `st.session_state`, `st.query_params`, `st.secrets`, `st.user`, `ChatInputValue` | Python dict / attribute contract; users `except KeyError` |
| `NotImplementedError` on abstract / protocol methods | Implementor contract, not `st.*` validation |
| Internal `RuntimeError` “this should never happen” | Programmer invariant, not malformed user input |
| HTTP range-parse `ValueError` in `starlette_app_utils.py` | HTTP protocol, not `st.*` |
| `AppTest` / `testing/v1` native raises | Developer-facing test helper, not the public `st.*` surface |

---

## Historical roadmap outcome

The original type-consolidation roadmap is represented by
[Shipped PRs](#shipped-prs): reusable validation types, parameter/error-ID
telemetry, native public-API leak cleanup, and the untagged-constructor ratchet
landed. Remaining work from that roadmap has been reranked in the single
[PR queue](#pr-queue). Do not maintain a second priority list here.

---

## Backwards-compatibility playbook

Later PRs in this series **deleted** unused public names instead of keeping
identity aliases (GitHub code search found zero adopters):

```python
# Removed in #16656 / #16690 / #16701 — do not resurrect:
# StreamlitInvalidPageLayoutError = StreamlitValueError
# StreamlitInvalidSizeError = StreamlitValueError
# StreamlitMissingPageLabelError = StreamlitMissingRequiredParameterError
# StreamlitInvalidMaxError  # deleted; use StreamlitValueError
# StreamlitInvalidRangeError  # renamed to StreamlitInvalidMinMaxError before release
```

Guidelines for future folds:

1. Prefer **subclass or alias** over deleting a public exception name **only when
   there is measured adoption**. Otherwise delete, matching this series.
2. Preserve `pytest.raises(OldName)` and external `isinstance` when practical.
   Identity aliases make `except OldName` match *every* instance of the shared
   type — document that, and do not construct the alias.
3. Prefer message-stable migrations; use optional kwargs (`detail=`) when richer
   prose is needed. `LocalizableStreamlitException` still runs `str.format`, so
   literal braces in interpolated text must be escaped or passed as kwargs
   (the secrets-path bug fixed in [#16698](https://github.com/streamlit/streamlit/pull/16698)).
4. Convert at **central validators** first (`layout_utils`, `policies`,
   `options_selector_utils`, `maybe_raise_label_warnings`) for maximum leverage.
5. Document new shared types in `lib/streamlit/AGENTS.md` Exception handling when
   they become the recommended default.
6. New one-off `StreamlitAPIException` raises must pass a kebab-case `error_id`.
   Prefer a specialized type when one fits. The inventory test fails if any
   production constructor omits `error_id`.

---

## Remaining constructor sketches

Shipped constructors are in `errors.py` (`StreamlitMissingRequiredParameterError`,
`StreamlitIncompatibleParametersError`,
`StreamlitInvalidParameterTypeError`, `StreamlitWidgetAlreadyInstantiatedError`,
`StreamlitDefaultNotInOptionsError`, `StreamlitInvalidLayoutContextError`,
`StreamlitDataframeConversionError`, `StreamlitInvalidMinMaxError`,
`StreamlitValueOutOfRangeError`, `StreamlitInvalidURLError`, `BidiComponentError`).
`StreamlitAPIException` now accepts keyword-only `error_id=`
([#16702](https://github.com/streamlit/streamlit/pull/16702)).
Sketches below are **not** in tree yet.

```python
class StreamlitInvalidIntegerConstraintError(LocalizableStreamlitException):
    def __init__(
        self,
        command: str,
        parameter: str,
        value: object,
        *,
        must_be: str,
        corrective_action: str | None = None,
    ) -> None: ...


class StreamlitMutuallyExclusiveValuesError(LocalizableStreamlitException):
    def __init__(self, parameter: str, values: Collection[str]) -> None: ...


class StreamlitMissingDependencyError(StreamlitAPIException):
    """Optional dependency missing for a public feature.

    Do **not** resurrect ``StreamlitModuleNotFoundError`` (deleted in
    [#16656](https://github.com/streamlit/streamlit/pull/16656); zero measured
    adoption). A new name avoids that identity. Candidates: matplotlib for
    ``st.pyplot``, connection extras, uvicorn / Starlette at startup.
    ``StreamlitMissingAuthlibError`` can stay specialized or become a subclass.
    """

    def __init__(self, package: str, feature: str, *, extra: str | None = None) -> None: ...
```

Prefer adopting `StreamlitValueError` (open-ended constraint text) or
`StreamlitIncompatibleParametersError` (two use strings) before adding these.
Add `StreamlitMissingDependencyError` only if matplotlib / connection extras /
startup deps share one message shape; otherwise tag or use a one-off
`StreamlitAPIException(error_id=...)`.
If a new Localizable type should appear in telemetry as `<Type>:<suffix>`, put
the suffix in `exec_kwargs["parameter"]` (or extend `format_uncaught_exception`).

---

## Queue mapping for former next slices

The former implementation list is folded into the single [PR queue](#pr-queue):
layout dimensions are P4.1; media/context/fallback work is P0.5a/P0.5b,
P3.1a/P3.1b, P3.6, and P3.8; custom class work is P2.3–P2.5; config/theme/
`st.App` is P2.1a–P2.1c; and pagination/builtin suffixes are P4.2–P4.3.
One-off errors that are already tagged stay outside the queue unless telemetry
supports a behavior change.

---

## What #16707 shipped

[#16707](https://github.com/streamlit/streamlit/pull/16707) (merged 2026-08-29)
closed the allowlist workstream and the high-priority native `st.*` leaks.

**Allowlist → specialized type:**

| Type | Sites |
|---|---|
| `StreamlitInvalidParameterTypeError` | CCv2 `css` / `js`; built-in chart `x`; `st.write_stream` generator; PDF `data`; color-picker value; `App.run(config=)`; pydeck `selection_mode` type; `st.json(expanded=)`; metric `value` / `delta` (wraps `from_number`); media binary; subtitle type |
| `StreamlitValueError` | Built-in chart size; subtitle format / VTT-or-SRT; `label_visibility` / `accept_file` proto helpers |
| `StreamlitMissingRequiredParameterError` | SQL connection params; `st.pyplot(fig)`; empty Vega spec |
| `StreamlitIncompatibleParametersError` | Dataframe row/column/cell modes; pydeck single vs multi-object; `lazy=True` + `on_select`; `wrap=False` + `unsafe_allow_html=True` |
| `StreamlitInvalidThemeOptionError` | Theme font source URL (multiple fonts / missing family) |
| `StreamlitInvalidLayoutContextError` | Parallel-fragment APIs unsafe on the initial page load |
| `StreamlitDataframeConversionError` | Unsupported format / multi-column → series (`dataframe_util.py`) |
| `StreamlitJSNumberBoundsError` | Slider datetime too far from 1970 |

**Allowlist → tagged one-off** (type vs value split or no shared type fit):

- pagination `num_pages` / `max_visible_pages` (`pagination-invalid-*`)
- pills multiple defaults + `selection_mode='single'` (`button-group-single-select-multiple-defaults`)
- Vega `on_select` without spec selections / undefined selection name
- `st.connection` class not a `BaseConnection` subclass
- color-picker invalid hex (`color-picker-invalid-hex`)
- SQL missing connection config (`sql-missing-connection-config`)
- lazy Styler / MultiIndex leftovers (`lazy-styler-not-supported`, `lazy-multiindex-columns`)

**Native `st.*` → Streamlit type:**

| Site | Was | Now |
|---|---|---|
| `st.json(expanded=…)` | `TypeError` | `StreamlitInvalidParameterTypeError` |
| `st.metric` `value` / `delta` | `TypeError` from `from_number` | `StreamlitInvalidParameterTypeError` (wrapper only) |
| `st.video` subtitles — wrong type | `TypeError` | `StreamlitInvalidParameterTypeError` |
| `st.video` subtitles — bad format | `ValueError` | `StreamlitValueError` |
| `st.video` subtitles — missing file / UTF-8 | `ValueError` | `StreamlitAPIException` (`subtitle-file-not-found`, `subtitle-invalid-utf8`) |
| Image numpy clamp | `RuntimeError` | `StreamlitAPIException` (`image-out-of-range`) |
| Audio/video invalid binary | `RuntimeError` | `StreamlitInvalidParameterTypeError` |
| Dataframe unsupported format / single-column | `ValueError` | `StreamlitDataframeConversionError` |
| Unregistered CCv2 component | `ValueError` | `StreamlitAPIException` (`bidi-component-not-registered`) |

Chart-local classes (`StreamlitColumnNotFoundError`,
`StreamlitColorLengthError`, chart-local `StreamlitInvalidColorError`) were
deleted and folded to tagged one-offs. `st.video` subtitle failures still wrap
the track label so a multi-track dict names which subtitle failed.

**Left native on purpose:** `st.connection` missing extra
(`ModuleNotFoundError`, re-raised); `st.pyplot` missing matplotlib
(`ImportError`). No new `StreamlitMissingDependencyError`. Unregistered CCv2
does not use `BidiComponentError` (that base is not raised today). Image clamp
does not use `StreamlitValueError` (out-of-range array data, not a discrete
parameter).

The inventory test now fails if any production `StreamlitAPIException(...)`
omits `error_id`. Cuts (pagination type vs value, `detail=Got`, internal
exception class docstrings): [Cut from #16707](#cut-from-16707-size).

**Kept as one-off `StreamlitAPIException`** (tagged; do not add a type unless
telemetry clusters):

- incomparable select options (`incomparable-select-options`);
- generated element-ID prefixes (`reserved-generated-element-id-prefix`);
- `st.Page` nested / null-byte / UNC path policy (`page-*`);
- navigation uniqueness / default policy (`navigation-*`);
- missing CCv2 `asset_dir`, image-link cardinality, button-click state,
  shortcut chords, media start/end, audio-array rank, chart-data float
  conversion;
- serialization and file-loading failures (`data-editor-*`, `logo-invalid-image`,
  `pdf-unable-to-read-file`, `snowflake-*`, `user-cannot-be-modified`, …).

---

## Native and external exception types

Follow-up inventory (2026-08-29) of `raise ValueError` / `TypeError` /
`RuntimeError` / `KeyError` / `AttributeError` / `ImportError` /
`ModuleNotFoundError` / `FileNotFoundError` in `lib/streamlit` (AST walk,
excluding `vendor/`, `hello/`, and bundled `.agents/` templates).

The adoption series converted Streamlit-owned `StreamlitAPIException` clusters
to shared types and tagged remaining one-offs.
[#16707](https://github.com/streamlit/streamlit/pull/16707) then migrated the
high-priority user-facing `st.*` builtin leaks. This workstream is now the
**leftover half**: config / theme / `st.App` / CCv2 registry, plus
optional-dep imports that stay native on purpose. Those skip stack-trace
stripping, `error_id` / `parameter` telemetry, and `except StreamlitAPIException`.

**Counts (265 builtin raises after #16707, all `lib/streamlit` minus skip prefixes, including bare `raise ValueError`):**

| Builtin | Count | Typical role |
|---|---|---|
| `RuntimeError` | 79 | Internal invariants (“this should never happen”) + a few user-facing config cases (media clamp shipped) |
| `NotImplementedError` | 60 | Abstract / protocol methods — **keep** |
| `ValueError` | 46 | Config / CCv2 registry / HTTP / test helpers (high-priority `st.*` rows shipped) |
| `KeyError` | 31 | Mapping protocol (`session_state`, `query_params`, `secrets`, cache) — **keep** |
| `TypeError` | 24 | Read-only mappings + `st.App(secrets=)` |
| `AttributeError` | 16 | Mapping / attribute protocol — **keep** |
| `FileNotFoundError` | 4 | Theme file, `st.App` script, AppTest — migrate the user-facing ones |
| `ImportError` / `ModuleNotFoundError` | 2 | `st.pyplot` matplotlib; `st.connection` extras (re-raised; stay native) |
| `AssertionError` / `IndexError` | 3 | CLI / internal cursor — leave |

`StreamlitModuleNotFoundError` was **deleted** in
[#16656](https://github.com/streamlit/streamlit/pull/16656) (zero measured
adoption). Do not resurrect that name. If missing-dep errors cluster, add a
**new** `StreamlitMissingDependencyError` (see
[constructor sketches](#remaining-constructor-sketches)).

Hybrid types already in `errors.py` (Streamlit type **and** a builtin base)
are the pattern when callers `except` the builtin:

- `StreamlitSecretNotFoundError(LocalizableStreamlitException, FileNotFoundError)`
- `FragmentStorageKeyError(Error, KeyError)`

### Keep native (do not migrate)

| Pattern | Why | Examples |
|---|---|---|
| Mapping `KeyError` / `AttributeError` / assignment `TypeError` | Dict / attribute contract; users `except KeyError` | `st.session_state`, `st.query_params`, `st.secrets`, `st.user`, `ChatInputValue`, `ReadOnlyAttributeDictionary` |
| `NotImplementedError` | Abstract methods | fragment storage, cache storage, session manager, cursor |
| `RuntimeError` “this should never happen” | Internal programmer error | `ScriptRunner`, `Runtime`, `AppSession`, `DeltaGeneratorSingleton` |
| HTTP range `ValueError` | HTTP protocol | `web/server/starlette/starlette_app_utils.py` |
| Testing helpers | Not `st.*` | `testing/v1/` |
| Already remapped | Builtin is an internal signal, caught and wrapped | JWT `ValueError`/`TypeError` in `auth_util.py` → `StreamlitAuthError`; date parse in `time_widgets.py` swallowed for bad query params |
| Defensive leftovers after a Streamlit validator | User already hits the Streamlit type first | `get_label_visibility_proto_value` now raises `StreamlitValueError` ([#16707](https://github.com/streamlit/streamlit/pull/16707); `detail=Got` [cut for size](#cut-from-16707-size)); `index_` `ValueError` (`list.index` protocol; public “not in options” is `StreamlitDefaultNotInOptionsError`); `data_editor` list `TypeError` (“not expected to happen”); `widgets.py` `clearable` + `bind` `ValueError` (internal API check) |

### Wrap-and-remap that is already in good shape

Copy this pattern: catch the external / builtin error and raise a Streamlit type
(`from` the original when useful, `from None` when the inner traceback is noise).

| Source | Becomes |
|---|---|
| pandas `ValueError` on duration strings (`time_util.py`) | `StreamlitBadTimeStringError` |
| `pyarrow.ArrowTypeError` / `ArrowInvalid` / `ArrowNotImplementedError` (`dataframe_util.py`) | `StreamlitDataframeConversionError` |
| hex parse (`color_util.py`) | `StreamlitInvalidColorError` |
| `json.dumps` `ValueError` (`column_config_utils.py`) | `StreamlitAPIException(error_id="column-config-json-serialize-failed")` |
| `TypeError` on `iter()` (`write.py`) | `StreamlitAPIException(error_id="write-stream-not-iterable")` |
| `TypeError` on column spec (`layouts.py`) | `StreamlitInvalidParameterTypeError` |
| `JoseError` / `TypeError` / `ValueError` (`auth_util.py`) | `StreamlitAuthError` |

The main gap on this axis: `runtime/connection_factory.py` catches
`ModuleNotFoundError` and re-raises the **same** builtin with extra text.

### High priority: user-facing `st.*` leaks — **shipped** ([#16707](https://github.com/streamlit/streamlit/pull/16707))

The rows below are done except the two optional-dependency import failures,
which stay native on purpose. Unregistered CCv2 uses tagged
`StreamlitAPIException` (`bidi-component-not-registered`), not
`BidiComponentError`. Image clamp uses `error_id="image-out-of-range"`.

| Site | Now | Notes |
|---|---|---|
| `elements/json.py` — `st.json(expanded=…)` | `StreamlitInvalidParameterTypeError("expanded", …)` | |
| `elements/pyplot.py` — missing matplotlib | **`ImportError` (kept native)** | Empty-`fig` is `StreamlitMissingRequiredParameterError` |
| `string_util.from_number` → `st.metric` `value` / `delta` | `StreamlitInvalidParameterTypeError` (wrapper only) | |
| `elements/lib/subtitle_utils.py` — `st.video` subtitles | type → `StreamlitInvalidParameterTypeError`; format → `StreamlitValueError`; missing file / UTF-8 → tagged `StreamlitAPIException` | Wrapper still names the track label |
| `elements/lib/image_utils.py` — numpy clamp | `StreamlitAPIException(error_id="image-out-of-range")` | Ties to the open `st.image` media product call |
| `elements/media.py` — invalid binary payload | `StreamlitInvalidParameterTypeError` | Numpy rank already `audio-numpy-invalid-rank` |
| `dataframe_util.py` — unsupported format / multi-column → series | `StreamlitDataframeConversionError` | |
| `runtime/connection_factory.py` — missing extra | **`ModuleNotFoundError` (kept native, re-raised)** | Class-not-subclass is tagged `connection-not-base-connection-subclass` |
| `components/v2/bidi_component/main.py` — unregistered component | `StreamlitAPIException(error_id="bidi-component-not-registered")` | |

`get_label_visibility_proto_value` / `accept_file` proto helpers raise
`StreamlitValueError`. Appending `detail=f"Got {…!r}."` was
[cut for size](#cut-from-16707-size).

### Medium priority: config, theme, `st.App`

Theme already has `StreamlitInvalidThemeError`. The rest of config / `st.App`
setup still uses builtins. Users hit these from `config.toml`, `st.get_option`,
or `st.App(...)`.

| Site | Today | Suggested type |
|---|---|---|
| `config.py` — unknown key (`st.get_option` / `get_where_defined`) | `RuntimeError` | `StreamlitAPIException(error_id="unknown-config-key")` or `StreamlitValueError` |
| `config.py` — `xsrfCookieSameSite`, `trustedUserHeaders`, `unsafeMetricsUserAttributes` | `RuntimeError` | Same family as theme: a `StreamlitInvalidConfigError` **or** `StreamlitInvalidThemeError`-style Localizable (only if several sites share a message) |
| `runtime/app_session.py` — `toolbarMode`, `showErrorLinks`, heading font lists | `ValueError` | `StreamlitValueError` / `StreamlitInvalidThemeError` |
| `config_util.py` — missing theme file | `FileNotFoundError` | `StreamlitInvalidThemeError` (neighbors already use it) |
| `runtime/parallel_coordinator.py` — `runner.parallelMaxWorkers` | `ValueError` | `StreamlitValueError` |
| `starlette_app.py` — reserved route | `ValueError` | `StreamlitAPIException(error_id=...)` |
| `starlette_app.py` — `secrets=` not a mapping | `TypeError` | `StreamlitInvalidParameterTypeError("secrets", …)` |
| `starlette_app.py` — missing script | `FileNotFoundError` | `StreamlitPageNotFoundError` **or** `StreamlitAPIException(error_id=...)` |

`App.run(config=)` not a mapping now raises
`StreamlitInvalidParameterTypeError` ([#16707](https://github.com/streamlit/streamlit/pull/16707)).
`st.App(secrets=)` is still a native `TypeError` on this workstream.

### Medium priority: components v2 registry

`StreamlitComponentRegistryError` already exists, but several sites still raise
`ValueError`:

- `components/v2/manifest_scanner.py` — missing `name`, bad `asset_dir`
- `components/v2/component_registry.py` — missing file, relative path, missing `name`

Use `StreamlitComponentRegistryError` to match `component_path_utils.py`.

### Lower priority / leave unless we want uniformity

- `connections/retry_util.py` `ValueError` — internal decorator args, not `st.*`
- `runtime/credentials.py` `RuntimeError` — CLI / `streamlit activate`
- Missing uvicorn / Starlette `RuntimeError` at startup — install errors; could
  share `StreamlitMissingDependencyError` if that type is added
- `elements/lib/options_selector_utils.py` enum-coercion `ValueError` (wrong
  types into `_coerce_enum`) — internal; config value already uses
  `StreamlitValueError("runner.enumCoercion", …)`

### Queue mapping for this workstream

Public `st.*` parameter/type cleanup shipped in
[#16707](https://github.com/streamlit/streamlit/pull/16707). Remaining
config/theme/`st.App` work is split across P2.1a–P2.1c in the
[PR queue](#pr-queue), and components v2 registry errors are P2.2.
Optional-dependency imports stay native.

Prefer existing types over a new class. A reusable
`StreamlitMissingDependencyError(package, feature)` is justified only if
matplotlib, connection extras, and startup deps share one message shape;
otherwise tag each site. Do not change mapping-protocol raises or internal
invariant `RuntimeError`s.

---

## Related files

- `lib/streamlit/errors.py` — exception definitions (no deprecated aliases); `StreamlitAPIException.error_id`
- `lib/streamlit/AGENTS.md` — Exception handling guidance for new code (includes `error_id` authoring rules)
- `lib/streamlit/runtime/metrics_util.py` — `format_uncaught_exception` (`parameter` then `error_id`)
- `lib/tests/streamlit/errors_test.py` — kebab-case inventory; every production `StreamlitAPIException` must pass `error_id`
- `lib/streamlit/runtime/state/session_state.py` — `StreamlitWidgetAlreadyInstantiatedError`
- `lib/streamlit/string_util.py` — `to_str` / `to_help_str`
- `lib/streamlit/elements/lib/layout_utils.py` — width/height/size/alignment validators
- `lib/streamlit/elements/lib/policies.py` — `maybe_raise_label_warnings`, form callback / session-state rules
- `lib/streamlit/elements/lib/options_selector_utils.py` — `StreamlitDefaultNotInOptionsError`
- `lib/streamlit/elements/form.py` / `widgets/button.py` — layout-context + `page_link`
- `lib/streamlit/navigation/page.py` / `commands/execution_control.py` — page not found / missing title
- `lib/streamlit/dataframe_util.py` — `StreamlitDataframeConversionError`
- `lib/streamlit/elements/lib/image_utils.py` / `memory_media_file_storage.py` — image open failures
- `lib/streamlit/elements/lib/built_in_chart_utils.py` — chart column/color helpers folded to tagged `StreamlitAPIException` in [#16707](https://github.com/streamlit/streamlit/pull/16707)
- `lib/streamlit/runtime/caching/cache_errors.py` / `hashing.py` — cache user-facing exceptions (still local)
- `lib/streamlit/components/v1/custom_component.py` / `components/types/base_custom_component.py` — live vs unused-duplicate `MarshallComponentException`
- `lib/streamlit/runtime/runtime_util.py` — `MessageSizeError` / `WidgetStateSizeError`
- `lib/streamlit/runtime/secrets.py` — `StreamlitSecretNotFoundError` (localizable templates + `error_id` per failure mode)
- `lib/streamlit/runtime/session_manager.py` — `SessionStorageError` (protocol; not raised in-tree)
- `lib/streamlit/runtime/caching/storage/cache_storage_protocol.py` — `InvalidCacheStorageContextError` (protocol; not raised in-tree)
- `lib/streamlit/elements/json.py` / `metric.py` / `media.py` / `pyplot.py` — high-priority `st.*` native leaks shipped in [#16707](https://github.com/streamlit/streamlit/pull/16707); matplotlib `ImportError` stays native
- `lib/streamlit/elements/lib/subtitle_utils.py` / `image_utils.py` — subtitle + image clamp now Streamlit types
- `lib/streamlit/config.py` / `config_util.py` / `runtime/app_session.py` — config / theme native raises (still open)
- `lib/streamlit/runtime/connection_factory.py` — `ModuleNotFoundError` re-raise for missing extras (kept native)
- `lib/streamlit/components/v2/bidi_component/main.py` / `manifest_scanner.py` / `component_registry.py` — unregistered component tagged; registry `ValueError`s remain

## Cut from [#16690](https://github.com/streamlit/streamlit/pull/16690) (size)

That PR adopted typed public-API errors (`StreamlitInvalidMinMaxError` via the
later rename, protocol-aware `StreamlitInvalidURLError`, `BidiComponentError`,
folding `StreamlitInvalidMaxError` into `StreamlitValueError`). To stay under
1k LOC, these follow-ups were left out:

**Production (defer to a later PR):**

- `st.pagination` `num_pages` / `max_visible_pages` → `StreamlitValueError` (tagged `pagination-invalid-*` in [#16707](https://github.com/streamlit/streamlit/pull/16707); type vs value split still cut). **`default` type + range shipped in [#16701](https://github.com/streamlit/streamlit/pull/16701).**
- `App.run(config=)` mapping type → `StreamlitInvalidParameterTypeError` (Starlette; internal, not `st.*`)
- Thread `parameter=` through `image_to_url` / `_verify_np_shape` so `page_icon` and chat `avatar` surface typed image errors instead of wrapping them
- Accept `numbers.Integral` (numpy integers) for `max_upload_size`. Python `bool` is still rejected; numpy integers are not accepted, matching pre-PR `isinstance(..., int)` behavior. `max_selections` already accepts `Integral`

**Tests trimmed (behavior is still covered more thinly):**

- `StreamlitInvalidURLError` protocol-list formatting matrix (`ftp`, single protocol, two-protocol “or”)
- Numpy-integer `max_upload_size` acceptance tests (not applicable until Integral lands)
- Radio `captions` non-string type test
- Duplicate mixed-separator `datetime_input` format case (still tested on `date_input`)
- Extra exact-message asserts on date `format` / audio numpy-rank (exception type still asserted)

[#16690](https://github.com/streamlit/streamlit/pull/16690) /
[#16701](https://github.com/streamlit/streamlit/pull/16701) keep one
`StreamlitInvalidMinMaxError` message family (`min_value` cannot be greater
than `max_value`; equal bounds get a dedicated “must not be equal” sentence on
slider). After [#16716](https://github.com/streamlit/streamlit/pull/16716),
`st.slider` swaps reversed bounds and still rejects equal bounds.
`st.number_input`, `st.date_input`, and `st.datetime_input` reject reversed
bounds and allow `min == max` ([#16895](https://github.com/streamlit/streamlit/pull/16895)).

## Cut from [#16707](https://github.com/streamlit/streamlit/pull/16707) (size)

That PR migrated leftover user-facing native `st.*` raises and required
`error_id` on remaining production `StreamlitAPIException` constructors.
To stay under 1k LOC, these follow-ups were left out:

**Production (defer to a later PR):**

- Internal control-flow / protocol exception class docstrings
  (`StopException`, `RerunException`, `CacheKeyNotFoundError`,
  `SessionStorageError`, `InvalidCacheStorageContextError`,
  `RuntimeStoppedError`, skills / Starlette server). These stay internal;
  the missing docstrings would only explain that they are not user-facing
  `st.*` errors. Do not move these types into `errors.py`.
- `st.pagination` `num_pages` / `max_visible_pages` type vs value split
  (`StreamlitInvalidParameterTypeError` vs `StreamlitValueError`).
  [#16707](https://github.com/streamlit/streamlit/pull/16707) only added
  `error_id` (`pagination-invalid-num-pages`,
  `pagination-invalid-max-visible-pages`) so the inventory ratchet passes.
  `default` type + range already shipped in
  [#16701](https://github.com/streamlit/streamlit/pull/16701).
- `detail=f"Got {…!r}."` on `label_visibility` / `accept_file`
  (`StreamlitValueError` in `policies.py`, `utils.py`, `chat.py`). The type
  migration shipped; the extra “Got” sentence is a message-shape nit.

**Shipped in #16707 (do not redo):**

- Chart-local exception classes folded to tagged one-offs
  (`chart-column-not-found`, `chart-color-length-mismatch`,
  `chart-invalid-color`)
- High-priority native `st.*` leaks (json `expanded`, metric `value`/`delta`,
  subtitles, image clamp, media binary, dataframe conversion, unregistered
  CCv2)
- `label_visibility` / `accept_file` proto helpers → `StreamlitValueError`
  (without `detail=Got`)

## Related PRs

- [#16422](https://github.com/streamlit/streamlit/pull/16422) — Consolidate invalid-value API exceptions to `StreamlitValueError`
- [#16637](https://github.com/streamlit/streamlit/pull/16637) — Typed API exceptions for telemetry + label/help coercion
- [#16508](https://github.com/streamlit/streamlit/pull/16508) — `StreamlitMissingRequiredParameterError`
- [#16668](https://github.com/streamlit/streamlit/pull/16668) — Adopt shared parameter exception types
- [#16656](https://github.com/streamlit/streamlit/pull/16656) — Finish public API exception cleanup; delete unused aliases
- [#16690](https://github.com/streamlit/streamlit/pull/16690) — Adopt specific Streamlit API errors (`StreamlitInvalidMinMaxError` precursor, URL protocols, `BidiComponentError`; see cuts above)
- [#16698](https://github.com/streamlit/streamlit/pull/16698) — Remove unused `SecretErrorMessages` hook; localizable secret errors
- [#16701](https://github.com/streamlit/streamlit/pull/16701) — Split range errors into `StreamlitInvalidMinMaxError` vs `StreamlitValueOutOfRangeError`
- [#16702](https://github.com/streamlit/streamlit/pull/16702) — Add kebab-case `error_id` on remaining one-off `StreamlitAPIException` sites
- [#16707](https://github.com/streamlit/streamlit/pull/16707) — Migrate leftover `st.*` exception types; remove the untagged allowlist; see [What #16707 shipped](#what-16707-shipped) and [cuts](#cut-from-16707-size)
- [#16716](https://github.com/streamlit/streamlit/pull/16716) — Swap reversed `st.slider` bounds
- [#16895](https://github.com/streamlit/streamlit/pull/16895) — Reject inverted `st.number_input` bounds with `StreamlitInvalidMinMaxError`
- [#16900](https://github.com/streamlit/streamlit/pull/16900) — Classify invalid `icon=` values and normalize empty/whitespace input
