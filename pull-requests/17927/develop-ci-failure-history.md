# Develop push CI failure history (2026-07-25 to 2026-11-07)

The `fixing-develop-ci` triage rules in #17927 are based on this analysis. It covers 13,873 push runs on `develop` across 1,063 commits. About 31 failure events were inspected, including attempts that passed on a rerun.

## Key numbers

- About 7.5% of commits had a red workflow, not counting Load Testing. Most of those failures were transient.
- All 14 manual reruns in the window passed. One more was cancelled because a newer push replaced it.
- 7 of the 10 real breakages were stale PRs: PRs merged without develop's latest changes. Examples are a new lint rule, a theme change versus new snapshots, the skill line limit, and the agent spec example.
- `cancel-in-progress` cancels 35–41% of E2E, Python, JS, and Performance Suite runs on develop when the next push lands.
- 11 commits (1%) had two or more failing workflows. Three of those were outages, with 8, 8, and 4 failing workflows.
- Real breakages usually last 1–2 commits and get fixed within 0.5–3 hours. The exceptions:
  - Performance Suite: 87 hours. Nobody watches it.
  - An overnight theme and snapshot conflict: 12 hours.
  - A PR Preview rate limit: 7 hours.
- For commits whose runs weren't cancelled (n=606), the median time from the first run starting to the last finishing is 18 minutes (p95 21 minutes, max 51 minutes). E2E finishes last 96% of the time.

## Sampled failures

| Date | Workflow | First error | Class | Outcome |
|---|---|---|---|---|
| 07-28 | PR Preview (×4 commits) | API rate limit for the bot user when checking out the previews repo | maintainer | cleared itself after 7h |
| 08-04 | Python Unit Tests | Snowflake integration: incorrect username or password | maintainer (secret) | next commit green |
| 08-06 | 8 workflows | Set up job: "Failed to resolve action download info / Service Unavailable" | transient (GitHub outage) | not rerun |
| 08-07 to 08-11 | Performance Suite (21 pushes) | data_editor number-cell `fill()` + Enter race after the Playwright 1.62 bump | real | #16467 after about 87h |
| 08-10 | E2E | date_input calendar snapshot, 8.6% diff | flaky | #16447 |
| 08-12 | E2E | job exceeded the 30m maximum | transient | rerun passed |
| 08-12 | Python Unit Tests | protoc download, curl 503 | transient | rerun passed |
| 08-17 | CodeQL (×5) | "No server is currently available to service your request" | transient (outage) | cleared in about 1.5h |
| 08-17 | JS Unit Tests | typesync: 502 Bad Gateway from registry.npmjs.org | transient | — |
| 08-28 | Python Unit Tests | FIPS serve test TimeoutError | flaky | — |
| 09-01 | Python Unit Tests (all matrix jobs) | ty: invalid-argument-type in spinner_types.py | real | #16760, 1h |
| 09-02 | Python Unit Tests | coverage upload: FinalizeArtifact (403) Forbidden | transient | — |
| 09-02 | CLI Regression | Setup virtual env: "fetch failed" | transient | — |
| 09-21 | Load Testing | "Server failed to start on port N" | flaky (infra) | fixed by #17120 |
| 09-28 | E2E | plotly zoomed_in_reset[webkit], 2.8% diff (recurring) | flaky | rerun passed |
| 10-05 | Python Unit Tests (2 commits) | product-spec.md "would be reformatted" | real | 1h |
| 10-05 | 8 workflows | "job was not acquired by Runner of type hosted" | transient (runner outage) | not rerun |
| 10-12 | JS Unit Tests | prefer-nullish-coalescing lint error | real (stale PR) | #17449, 28m |
| 10-13 | Python Unit Tests | ScriptRunner cache-waiter thread `is_alive()` | flaky | rerun passed; #17458 |
| 10-15 | Pre-commit + E2E | theme.md is 503 lines (limit 500); date_input snapshots stale | real (PRs conflicted) | #17513, 12h overnight |
| 10-16 | E2E | st_map snapshot mismatch | real (stale snapshots) | #17519, 2.5h |
| 10-20 | Python + E2E Custom Components | "No time zone found with key US/Central"; webkit missing `libicudata.so.74` | real (runner image update) | #17567 / #17566, about 4h |
| 10-29 | E2E (2 commits) | categorical_index snapshot, 0.2% diff | real | #17739, 2.5h |
| 10-29 | E2E + Python Unit Tests | selectbox snapshots; agent spec worked-example assert | real (stale PR) | #17762, 1.5h |
| 10-30 | Python Unit Tests | "Artifact download failed after 5 retries" | transient | — |
| 11-04 | E2E | test_time_input_in_fragment | flaky | rerun passed |
| 11-05 | 4 workflows | Setup virtual env: protoc download from github.com returned 504 after 5 retries | transient | not rerun |

## Notes per workflow

- **Load Testing:** every failure was the same setup error on a random scenario; the load assertions themselves passed. #17120, merged 10-06, fixed it, and there have been zero failures in 299 runs since.
- **Performance Suite:** runs on every push, but on PRs only with a label, so stale-PR breakages show up first on `develop`.
- **Runner outages:** the run concludes `failure` while every job shows `cancelled` with a "not acquired by Runner" annotation.
- **Logs and annotations:** job logs expire after about 90 days. Check-run annotations keep the test name and error, and they are cheaper to read.

## Downstream effects of a red develop run

`find_latest_workflow_artifact` only accepts develop push runs that concluded success. Four comparisons rely on it:
- wheel size (`whl_file`) in `pr-preview.yml`
- bundle analysis in `pr-preview.yml`
- `vitest_coverage_json` in `js-tests.yml`
- `combined_coverage_json` in `python-tests.yml`

After a red run, PR size and coverage comments compare against an older green run. A rerun that passes restores a fresh baseline. Nightly and release builds don't read push-run status.
