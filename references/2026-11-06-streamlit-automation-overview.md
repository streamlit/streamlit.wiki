# Streamlit development automation overview

Snapshot as of 2026-11-12. Activity numbers cover 2026-10-06 to 2026-11-05.

The overview focuses on `streamlit/streamlit`. The team maintains a few other repos (see [Repos in scope](#repos-in-scope)), and the plan is to consolidate work around `streamlit/streamlit`.

## Summary

Almost every development and maintenance process already has some automation: a CI workflow, a Cursor automation, or a local agent workflow that runs end to end. Most of what's left is about how that automation starts, where it runs, and who merges:

- **Triggers.** Many CI agents start only when a label is added. Outside Dependabot and bot PRs, local agents or maintainers add those labels. Releases run through `/releasing-streamlit`, which a maintainer starts and confirms step by step.
- **Cloud execution.** The workflows that do most of the work (`/implementing-feature`, `/implementing-bug-fix`, `/finalizing-pr`, `fixing-pr`) run only on a developer's machine.
- **Merging.** A maintainer merges every PR except Dependabot's, even after the AI approves it.

A few capabilities don't exist yet in any form:
- QA on releases;
- E2E snapshot checks in the AI review;
- backlog grooming;
- tracking which specs are implemented.

## Goals

| Track | Goal | Humans | Agents |
|---|---|---|---|
| Maintenance | More than 95% automated | Set policy and handle exceptions. | Find the work, do it, and land it. |
| Feature development | Agent-assisted: humans set the direction, agents execute | State intent in specs, approve specs, and iterate with agents on the PR. Once the spec is approved, the feature PR doesn't need a human approval to merge. | Implement, test, QA, and address review feedback. |

- **Maintenance** is work that needs no product decision: dependencies, CI and test health, docs, security, releases, triage, bug fixes and papercuts. Papercuts are small enhancements that don't need a spec.
- **Feature development** is new or changed user-facing behavior that needs a spec.

## Where automation runs

- **Locally.** A developer starts an agent workflow with one command in Claude Code, Cursor or Codex. It then runs without further input, often all the way to a merge-ready PR (see [End-to-end agent workflows](#end-to-end-agent-workflows)).
- **On GitHub.** CI agents, bots, scheduled jobs, and external services such as the Cursor automations.

GitHub records everything a local agent does (pushes, PRs, labels, comments) under the developer's account. So in GitHub data, agent activity looks like human activity.

## Maintenance

### What exists

| Area | What runs | Runs on | Ends with |
|---|---|---|---|
| Dependency updates | Dependabot opens grouped PRs. Cursor "Merge Dependabot PRs" then: <br>• merges their autofix and snapshot fix PRs; <br>• labels failing or conflicting PRs `ai-pr-autofix`, so Cursor "AI autofix PRs" fixes them; <br>• requests an AI final review when a PR has extra commits; <br>• turns on auto-merge for green PRs. <br>Cursor can no longer approve PRs. Instead, the Autoapprove Dependabot PRs workflow runs 30 minutes earlier on weekdays and approves green PRs whose commits all come from Dependabot or GitHub Actions. | GitHub, Cursor | Merged PR, except: <br>• PRs with snapshot changes or CODEOWNERS paths wait for a maintainer; <br>• PRs with other commits, such as Cursor fixes, need an approval from the AI final review or a maintainer. |
| Lockfile and assets | Weekly workflows update the Python lock, the browserslist DB, and emoji and Material icon assets. | GitHub | Bot PR |
| Bot PRs | PRs opened by the bot workflows (lock, assets, AI docs, coverage, and fixes for flaky tests, nightly, `develop` CI and CI annotations) don't start CI on their own, because they're created with `GITHUB_TOKEN`. Cursor "Handle Bot PRs" pushes an empty commit to start CI, waits for it to begin, then adds `autofix` and `ai-final-review`. | Cursor | PR with the AI review done, for a maintainer to approve and merge. GitHub Actions can't approve PRs it opened. |
| Formatting and snapshots | Autofix and Snapshot Autofix open fix PRs against a PR's branch. Cursor merges them on Dependabot PRs. On other PRs, `/finalizing-pr` and `fixing-pr` merge the snapshot PRs. A daily job closes orphaned fix PRs. | GitHub, Cursor, local | Fix merged into the branch |
| Flaky tests | AI Fix Flaky E2E Tests (weekly) or `/fixing-flaky-e2e-tests`. `flaky-verify` labels confirm a fix. | GitHub, local | PR |
| CI annotations | AI Fix CI Annotations (weekly) or `/fixing-ci-annotations` checks the warnings that passing unit-test jobs leave on `develop`, and fixes those that point to real problems. | GitHub, local | PR or report |
| Test coverage | AI Test Coverage (weekly) or the two coverage skills | GitHub, local | PRs |
| Internal docs and agent rules | AI Update Docs (weekly) or `/updating-internal-docs`, which `/finalizing-pr` also runs. The `generate-agent-rules` pre-commit hook regenerates rule files. | GitHub, local | PR or regenerated rule files |
| Security | CodeQL (on PRs and weekly), Snyk, Dependabot | GitHub, external | Alerts and update PRs |
| Nightly builds | Nightly Build tags, tests and publishes `streamlit-nightly`. When it fails, AI Fix Nightly runs `/fixing-nightly`: <br>• transient failures get their failed jobs rerun, up to 3 attempts; <br>• real breakages get a fix PR against `develop`; <br>• failures that need a maintainer, such as PyPI errors, get a report in the job summary. | GitHub | Published nightly, a fix PR, or a report |
| `develop` CI | AI Fix Develop CI runs `/fixing-develop-ci` once all 14 watched push workflows for a `develop` commit have finished and one has failed. It skips runs that a newer `develop` run supersedes, triages one commit at a time, and has the same three outcomes as the nightly triage: rerun, fix PR, or report. | GitHub | Green `develop`, a fix PR, or a report |
| Releases | `/releasing-streamlit <version>` drives a regular or patch release through the runbook. It dispatches the release workflows, tracks every step with a read-only status board, and asks before each action. People handle the gates: `release` approval, prod static assets, docs review, images, Community Cloud deploys, and Slack posts. `/generating-changelog` and `updating-docs-for-release` in `streamlit/docs` cover the release notes and docs. | GitHub, local | Release, release notes, docs PR |
| Issue triage | Issue templates add labels. AI Issue Triage runs on the `ai-review` label. Community Voting comments on bugs and enhancements. | GitHub | Labels and a triage comment |
| Papercuts | `/implementing-feature` with no argument picks the top-voted unassigned papercut. | Local | Merge-ready PR |
| Bug fixes | `/implementing-bug-fix` takes an issue, or picks the next unclaimed confirmed P0–P3 bug. It reproduces the bug and finds the root cause. Then it either exits with an issue comment, or fixes the bug with a regression test that fails without the fix. The repro and before/after evidence go to the agent wiki. | Local | Merge-ready PR, or an issue comment explaining why not |

### Gaps and plans

| Gap | Today | Planned |
|---|---|---|
| Performance results | The performance suite's results are only saved as artifacts. | – |
| Bug fixes | `/implementing-bug-fix` runs only when a developer starts it locally. | Near-term: AI automation for bug fixes |
| Merging | A maintainer approves and merges these: <br>• bot PRs (lock, assets, docs, coverage, and the AI fix PRs), because GitHub Actions can't approve PRs it opened; <br>• Dependabot PRs with snapshot changes or CODEOWNERS paths. | Near-term: AI auto-approval for all non-spec PRs, and E2E snapshot checks in the AI review (see [Shared PR pipeline](#shared-pr-pipeline)). Both cover the approval, not the merge. Bot PRs need an approver other than GitHub Actions. |
| Releases | `/releasing-streamlit` drives each release, but a maintainer starts it and confirms every step. The docs release skill is started by hand, and releases get no QA automation. | Long-term: QA automation on releases, then fully automated releases |
| Backlog | Setting priority, grooming, and closing duplicates are manual. | – |
| Other repos | The other repos have no AI automation. | Long-term: automated maintenance CI (see [Repos in scope](#repos-in-scope)) |

## Feature development

### What exists

| Step | Humans | Agents |
|---|---|---|
| Spec | Describe the feature and iterate on the draft. | `/writing-spec` drafts the spec from the template, the 54 API design principles, and the behavioral-contract checklist in `specs/AGENTS.md`. `/finalizing-pr` reviews it, opens the spec PR, and runs the AI review loop. Spec Validation checks the structure. |
| Spec approval | A maintainer approves the spec PR. | The AI review comments on spec PRs but never approves them. |
| Implementation | Start `/implementing-feature` with the spec. | The agent plans, implements with unit and E2E tests, checks the result against the spec, runs QA, then runs `/finalizing-pr`. |
| Review and iteration | Comment on the PR, answer product questions, and approve user-facing features. | AI PR Review checks the PR against the merged spec and the API principles. It blocks features that have no merged spec. `fixing-pr` addresses comments and leaves product and design questions for people. `/sharing-pr-agent-artifacts` shares plans with reviewers. |
| Merge | Merge the PR. | – |
| Docs | – | The bundled user skill is updated during implementation, per the new-feature guide. `updating-docs-for-release` adds API pages at release time. |

### Gaps and plans

| Gap | Today | Planned |
|---|---|---|
| Spec hand-off | Merging a spec doesn't start an implementation. | Long-term: AI automation for features based on human-approved, merged specs |
| Spec status | Nothing tracks which specs are implemented. | – |
| PR approval | The AI doesn't approve `change:feature` + `impact:users` PRs or PRs over 2,000 changed lines. | Near-term: AI auto-approval for all non-spec PRs under 3k changed lines. The approved spec then serves as the human sign-off. |

## Shared PR pipeline

Both tracks land changes the same way:

- `/finalizing-pr` runs the checks and opens the PR. It then loops the AI review and `fixing-pr`, up to 5 rounds, until the AI approves.
- `fixing-pr` (local) and Cursor "AI autofix PRs" (started by the `ai-pr-autofix` label) fix CI failures and address review comments.
- These gate every PR: AI PR Review, AI QA Testing, 10 required checks, and the required `change:*` and `impact:*` labels.
- Cursor Bugbot, Greptile and Snyk comment on PRs without being triggered.

### Gaps and plans

| Gap | Today | Planned |
|---|---|---|
| Event-based triggers | Except on Dependabot and bot PRs, nothing adds the review, QA, autofix or triage labels when a PR or issue is opened, updated, or fails CI. | – |
| Cloud execution | `/implementing-feature`, `/implementing-bug-fix`, `/finalizing-pr` and `fixing-pr` run only when a developer starts them locally. | Near-term: evaluate the ES agent for implementation automation (bug fixes and enhancements) |
| Snapshot review | The AI review doesn't check E2E snapshot changes. | Near-term: E2E snapshot checks in the AI review |
| Weekly summary | Nothing summarizes each week's changes. | Long-term: an app that summarizes each week's changes in `streamlit/streamlit` |

## End-to-end agent workflows

Each of these starts from one command and runs end to end, calling other skills and subagents along the way (see [How the skills interlink](#how-the-skills-interlink)). Most need no further input. `/generating-changelog` and `/releasing-streamlit` ask for confirmation between steps.

| Workflow | Track | Start with | What runs, in order | Ends with |
|---|---|---|---|---|
| Spec writing | Feature | `/writing-spec`, then `/finalizing-pr` | Drafts the spec from the template and the API design principles → `/finalizing-pr` runs the local review (including the principles), opens the spec PR, and loops the AI review. | A reviewed spec PR, waiting for a maintainer approval |
| Feature implementation | Feature, papercuts | `/implementing-feature` with a spec folder, issue or URL. With no argument, it picks the top-voted unassigned papercut. | Assigns the issue → a plan subagent writes an implementation plan → an implementation subagent writes the backend, frontend, proto, unit-test and E2E-test changes → checks against the spec → `qa-testing-feature` → `/finalizing-pr` | A merge-ready PR |
| Bug fix | Maintenance | `/implementing-bug-fix` with an issue URL or ID. With no argument, it picks the next unclaimed confirmed P0–P3 bug, highest priority first, then most reactions. | Assigns the issue → a subagent reproduces the bug on `develop`, finds the root cause, and writes a plan, or exits early with an issue comment → fix with a regression test that fails without it → `qa-testing-feature` for user-visible bugs → `/finalizing-pr` → repro and before/after evidence to the agent wiki | A merge-ready PR, or an issue comment explaining why the bug wasn't fixed |
| PR finalization | Both | `/finalizing-pr` on any branch | Build → internal docs update (in the background) → simplify → `make autofix` → `make check` → local review and fixes → `make check` with E2E tests → open the PR with labels → share plans on the agent wiki → up to 5 rounds of `ai-review` plus `fixing-pr` → `ai-final-review` → agent metrics in the PR body | A PR with an AI review verdict |
| PR fixing | Both | `/fixing-pr` | Up to 5 rounds: merge the base branch on conflicts → wait for CI → merge snapshot PRs → fix CI failures → address review comments, leaving product and design questions for people → `make check` → push → `ai-final-review` after fixing a blocker | Green CI and addressed comments |
| QA testing | Feature | `/qa-testing-feature` | Reads the spec and docstrings → writes a test plan and a test app → starts `make debug` → tests the app with Playwright | A QA report in `work-tmp/`. Also runs in CI. |
| Test coverage | Maintenance | `/improving-python-coverage`, `/improving-frontend-coverage` | Coverage report → adds tests until coverage rises about 0.2% → `make check` → simplify → review | Changes ready for a PR. Also runs weekly in CI. |
| Nightly fixes | Maintenance | `/fixing-nightly` with a run ID or URL. Without one, it takes the latest failed nightly. | Collects the failed jobs and first errors → compares with earlier attempts, recent nightlies and `develop` runs → classifies as rerun, fix or report → reruns the failed jobs, or fixes the root cause on the latest `develop`, verifies it, and opens the PR with `/finalizing-pr` | A rerun, a fix PR, or a summary for a maintainer. Also runs in CI on every failed nightly. |
| `develop` CI fixes | Maintenance | `/fixing-develop-ci` with a `develop` commit SHA or the URL of one of its failed runs | Same flow as nightly fixes, for the failed push runs of one `develop` commit | A rerun, a fix PR, or a summary for a maintainer. Also runs in CI. |
| CI annotations | Maintenance | `/fixing-ci-annotations` | Reads the annotations and the pytest warnings summary from the latest successful `develop` unit-test runs → decides whether each points to a real problem → fixes only the real ones, without global warning filters or skipped tests → `make check` | A fix or a report. Also runs weekly in CI. |
| Flaky E2E tests | Maintenance | `/fixing-flaky-e2e-tests` | Fetches flaky-test stats from CI → reproduces each test (up to 25 runs) → fixes it → requires 10 of 10 passes → `make check` | Fixed tests. Also runs weekly in CI. |
| Internal docs | Maintenance | `/updating-internal-docs` | Compares the `*.md` docs and bundled skills with the code and applies fixes when asked to | Doc fixes. Also runs weekly in CI and inside `/finalizing-pr`. |
| Releases | Maintenance | `/releasing-streamlit <version>`, started explicitly | Runs the read-only status board → proposes the next step with its exact command → runs it after confirmation → watches the workflow → repeats. It stops at the human gates and never approves the `release` environment or posts to Slack. | A published regular or patch release |
| Release notes | Maintenance | `/generating-changelog` | Fetches and categorizes PRs between two tags → drafts release notes, asking for confirmation between steps | Release notes for the docs repo |
| Release docs | Maintenance | `updating-docs-for-release` in `streamlit/docs` | Release notes, docstrings, API pages, config, deprecations, a docs sweep, and What's New | A docs PR |

## Agent wiki

The agent wiki (`streamlit/streamlit.wiki`) stores agent-written documents that don't belong in the main repo. Agents clone it into the gitignored `agent-wiki/` folder and push straight to `master`. It is public, and its content isn't human-reviewed. Files can be browsed at `issues.streamlit.app/agent_wiki_explorer`.

| Folder | Holds | Written by | Read by |
|---|---|---|---|
| `pull-requests/<n>/` | Plans, specs and notes for one PR, plus bug-fix repro apps and before/after screenshots (258 PRs as of 2026-11-06) | `/sharing-pr-agent-artifacts`, which `/finalizing-pr` and `/implementing-bug-fix` run. It links the files in a PR comment. | Reviewers, and `qa-testing-feature` (also in CI, where AI QA Testing clones the wiki) |
| `issues/<n>/` | Investigations and reproduction apps (`repro_app.py`, `repro_app_verify.py`) for one issue (9 issues so far) | Agents investigating the issue | Reviewers, and the `st-issues` app, which picks up the reproduction apps |
| `references/` | Dated documents not tied to one PR or issue, such as research, planning docs, work queues, and this overview (19 so far) | `/sharing-pr-agent-artifacts` | Agents, including `qa-testing-feature` |

## Repos in scope

Apart from the docs release skill in `streamlit/docs`, none of the other repos has any AI automation.

| Repo | Purpose | Automation today | Plan |
|---|---|---|---|
| `streamlit/streamlit` | The library | Everything in this overview | Main repo and consolidation target |
| `streamlit/docs` | docs.streamlit.io | Dependabot, Copilot code review, a post-build workflow, the `updating-docs-for-release` skill | Long-term: merge into `streamlit/streamlit`, possibly content only |
| `streamlit/streamlit-pdf` | PDF component behind `st.pdf` | Pre-commit, Playwright and TS unit tests, release workflow. No Dependabot. | Near-term: merge into `streamlit/streamlit` |
| `streamlit/streamlit-bokeh` | Bokeh chart component | – (archived) | Archive: done |
| `streamlit/gallery` | Component gallery | Pre-commit, a refresh pipeline, component definition validation, Copilot code review. Its CI workflow is disabled. | Long-term: automated maintenance CI |
| `streamlit/component-template` | Custom component template | CI, Dependabot, Copilot code review | Long-term: automated maintenance CI |
| `streamlit/st-issues` | Issue apps and data, including the data AI Issue Triage uses | CI, Python lock and bundle history updates, Dependabot | Long-term: automated maintenance CI |
| `streamlit/streamlit-pivot-table` | Pivot table component | Pre-commit, Playwright, Python and TS tests, performance checks, release workflow. No Dependabot. | Long-term: automated maintenance CI |

## Reference

The sections below list each automation once, grouped by where it lives.

### AI agents in GitHub Actions

All of these run the Cursor CLI (`cursor-agent`). The agent job has a read-only token, and a separate job posts comments, labels or PRs.

| Workflow | Trigger | What it does | Activity (30d) |
|---|---|---|---|
| `ai-pr-review.yml` | `ai-review` or `ai-final-review` label | A panel of 4 models (GPT, Gemini, Grok, Claude) reviews the PR and a judge merges the results. Posts up to 20 inline comments and sets or clears `do-not-merge`. On `ai-final-review` it approves the PR, except specs, user-facing features, PRs over 2,000 lines, and forks. | 792 runs |
| `ai-qa-testing.yml` | `ai-qa-test` label | Runs the `qa-testing-feature` agent against the PR build with Playwright and posts a PASS/FAIL report. FAIL adds `do-not-merge`. | 91 runs |
| `ai-issue-triage.yml` | `ai-review` label on an issue | Adds type and feature labels, links related issues, and writes a short root-cause note for bugs. | 42 runs |
| `ai-update-docs.yml` | Weekly (Tue) | Runs `/updating-internal-docs` against last week's merged PRs, including the bundled skills, then opens a PR. | 5 runs |
| `ai-test-coverage.yml` | Weekly (Wed) | Runs `/improving-frontend-coverage` and `/improving-python-coverage`, then opens 2 PRs. | 5 runs |
| `ai-fix-flaky-e2e-tests.yml` | Weekly (Fri) | Runs `/fixing-flaky-e2e-tests` on the top flaky tests, then opens a PR. | 4 runs |
| `ai-fix-nightly.yml` | Failed Nightly Build run, or manual | Runs `/fixing-nightly`, and the agent writes a decision. Later jobs act on it: <br>• rerun: they rerun the failed jobs, up to 3 attempts per run; <br>• fix: they open a `[fix]` PR against `develop`, labeled `bot-pr`; <br>• report: they write it to the job summary. | New in #17904 |
| `ai-fix-develop-ci.yml` | All 14 watched push workflows for a `develop` commit have finished and at least one failed, or manual | Runs `/fixing-develop-ci` with the same rerun, fix and report outcomes. <br>• Waits for every watched run of the commit, so one commit gets one triage. <br>• Skips runs that a newer `develop` run supersedes. <br>• Runs one triage at a time. | New in #17927 |
| `ai-fix-ci-annotations.yml` | Weekly (Thu), or manual | Checks the latest successful `develop` runs of `py-unit-tests (max)` and `js-unit-tests` for annotations, ignoring those under `.github`. If it finds any, it runs `/fixing-ci-annotations`. A later job opens a PR labeled `bot-pr`, or writes the report to the job summary. | New in #17989 |

Run counts are successful runs only. Label-triggered workflows fire on every label event and skip most of them, so total run counts would overstate their use.

### Bots and scheduled jobs (no AI)

| Workflow / tool | Trigger | What it does |
|---|---|---|
| `autoapprove-dependabot-prs.yml` | Weekdays at 11:30 UTC, or manual | Approves open Dependabot PRs when all of these hold: <br>• full CI passed; <br>• every commit is GitHub-signed and comes from Dependabot or GitHub Actions; <br>• no reviewer has acted yet; <br>• no snapshot changed. <br>The Cursor merge automation then merges them. |
| `autofix.yml` | `autofix` label (Dependabot adds it) | Runs formatters, lint fixes, knip and NOTICES updates, then opens an `[autofix]` PR into the branch. |
| `snapshot-autofix.yml` | `update-snapshots` label plus a failed Playwright run | Opens a `[snapshots]` PR with updated E2E snapshots. |
| `cleanup-orphaned-fix-prs.yml` | Daily, or when a PR closes | Closes autofix and snapshot PRs whose target PR is gone. |
| `update-python-lock.yml` | Weekly (Mon) | `uv lock --upgrade`, then opens a PR. |
| `update-browserslist-db.yml` | Weekly (Tue) | Updates the browserslist DB, then opens a PR. |
| `update-emojis-material-icons.yml` | Weekly (Tue) | Updates the emoji and Material icon assets, then opens a PR. |
| `nightly.yml` | Daily | Tags a nightly, runs the full test suites, and publishes `streamlit-nightly` to PyPI. |
| `require-labels.yml` | PR events | Requires one `change:*` label, one `impact:*` label, and no `do-not-merge`. This is a required check. |
| `spec-validation.yml` | PRs labeled `change:spec` | Checks spec folder naming, the files present, and frontmatter. |
| `snapshot-hygiene.yml` | PRs touching E2E tests | Detects orphaned snapshots. |
| `flaky-*-verification.yml`, `performance.yml`, `load-testing.yml` | `flaky-verify`, `flaky-verify-js`, `run-performance`, `run-load-testing` labels | Repeated test runs, benchmarks, load tests. |
| `community-voting.yml` | Issue labeled `type:bug` or `type:enhancement` | Posts a voting comment. |
| `fork-pr-welcome.yml` | Fork PR opened | Posts a comment saying outside PRs are paused. |
| `codeql-analysis.yml` | PRs and weekly | CodeQL scan. |
| Dependabot (`.github/dependabot.yml`) | npm and uv daily, actions and pre-commit weekly | Grouped update PRs labeled `autofix` and `update-snapshots`. |
| Issue templates | Issue opened | Bug reports get `type:bug` and `status:needs-triage`; feature requests get `type:enhancement`. |

### Release workflows

All are manual dispatches with typed-in inputs. `/releasing-streamlit` dispatches them step by step, after the maintainer confirms each one.

- `release-branch-creation.yml`: release branch from a nightly tag
- `patch-release-branch-creation.yml`: patch branch from a release tag
- `cherry-pick-to-release-branch.yml`: one SHA per run
- `release-tag-and-pr-creation.yml`: tag plus a PR back to develop
- `release.yml`: build, then publish to PyPI and GitHub
- `bump-component-v2-lib.yml` and `publish-component-v2-lib.yml`: npm package

### External automations and integrations

| Tool | What it does |
|---|---|
| Cursor automation: Merge Dependabot PRs | Works through open Dependabot PRs one at a time; see [Maintenance](#maintenance) for the steps. It made 44 merges in its first weeks (from Oct 18). It changes labels and turns on auto-merge. It can no longer approve PRs, so approvals come from the Autoapprove Dependabot PRs workflow or the AI final review. It never pushes, comments, or merges as admin. |
| Cursor automation: AI autofix PRs | The `ai-pr-autofix` label starts an agent that fixes CI and review comments: 21 PRs labeled in 30 days. |
| Cursor automation: Handle Bot PRs | For a bot-opened PR: pushes an empty commit to start CI, waits for CI to begin, pauses 10 seconds, then adds the `autofix` and `ai-final-review` labels. |
| Cursor Bugbot, Greptile | Post review comments on PRs on their own. |
| Snyk | License and dependency security checks on PRs. |
| GitHub Copilot | A ruleset requests Copilot code review on develop, and `copilot-setup-steps.yml` prepares the environment for the cloud agent. Review last ran in May; the cloud agent last ran Aug 31. |
| `streamlit/docs` skill `updating-docs-for-release` | Release docs: release notes, docstrings, API pages and tiles, config, deprecations, a docs sweep, and What's New, then a PR. It needs the version and pasted release notes. API images and example-app deploys are done by hand. |

### Agent skills in the repo

`.claude/skills/` has 24 skills. `.codex/skills` is a symlink to the same folder.

| Group | Skill | Purpose |
|---|---|---|
| Build | `implementing-feature` | Spec, issue, or auto-picked papercut → merge-ready PR (autonomous). |
| | `implementing-bug-fix` | Issue, or auto-picked confirmed P0–P3 bug → reproduction, root cause, fix with a regression test → merge-ready PR (autonomous). |
| | `writing-spec` | Drafts a product or tech spec from the template and `specs/AGENTS.md`. Followed by `/finalizing-pr`, it ends in a reviewed spec PR. |
| | `understanding-streamlit-architecture` | Architecture reference. |
| | `debugging-streamlit` | `make debug` with hot-reload, logs and screenshots. |
| | `discovering-make-commands` | `make help` reference (generated). |
| Ship | `finalizing-pr` | Simplify, check, review, open the PR, then loop `ai-review` → `fixing-pr` up to 5 times, then `ai-final-review`. |
| | `creating-pull-requests` | Interactive draft PR with labels and description. |
| | `checking-changes` | Runs `make check` until it passes. |
| | `sharing-pr-agent-artifacts` | Uploads plans and specs to the agent wiki and links them on the PR. |
| Review | `reviewing-readability`, `reviewing-pr-description` | Comment, naming and PR text review. |
| | `assessing-external-test-risk` | Decides whether external E2E coverage is needed. |
| Fix | `fixing-streamlit-ci` | Diagnoses failed CI jobs. |
| | `fixing-nightly` | Triages a failed nightly: reruns transient failures, fixes real breakages in a PR, or reports what needs a maintainer. Used by CI. |
| | `fixing-develop-ci` | The same triage for the failed push runs of a `develop` commit. Used by CI. |
| | `fixing-ci-annotations` | Fixes the real problems behind warnings on passing unit-test jobs. Used by CI. |
| | `addressing-pr-review-comments` | Addresses PR review comments. |
| | `fixing-flaky-e2e-tests` | Reproduces and fixes flaky Playwright tests. Used by CI. |
| Maintain | `improving-python-coverage`, `improving-frontend-coverage` | About +0.2% coverage per run. Used by CI. |
| | `updating-internal-docs` | Checks internal docs against the code. Used by CI. |
| | `generating-changelog` | Release notes for docs.streamlit.io (interactive). |
| | `releasing-streamlit` | Drives a regular or patch release with a read-only status board and human gates. Started explicitly only. |

**Subagents** (`.claude/agents/`, each with a slash command in `.claude/commands/` and a Codex wrapper in `.codex/agents/`):

| Subagent | What it does |
|---|---|
| `fixing-pr` | Loops for up to 5 rounds: merge conflicts, CI failures, review comments. |
| `qa-testing-feature` | Writes a test plan and tests the feature in the running app with Playwright. Used by CI. |
| `reviewing-local-changes` | Read-only review that uses the same checklist as the CI review. |
| `simplifying-local-changes` | Cleans up the branch's changes. |

#### How the skills interlink

An arrow means the skill or agent invokes or preloads the target.

```mermaid
flowchart TB
    subgraph L2["Level 2: Orchestrators"]
        implementing_feature["/implementing-feature"]
        finalizing_pr["/finalizing-pr"]
        py_cov["/improving-python-coverage"]
        fe_cov["/improving-frontend-coverage"]
        nightly["/fixing-nightly"]
        develop_ci["/fixing-develop-ci"]
        annotations["/fixing-ci-annotations"]
        bugfix["/implementing-bug-fix"]
        releasing["/releasing-streamlit"]
    end

    subgraph L1["Level 1: Composite subagents"]
        fixing_pr["fixing-pr<br/>(agent)"]
        qa["qa-testing-feature<br/>(agent)"]
        simplifying["simplifying-local-changes<br/>(agent)"]
        reviewing["reviewing-local-changes<br/>(agent)"]
    end

    subgraph L0["Level 0: Atomic skills"]
        checking["/checking-changes"]
        fixing_ci["/fixing-streamlit-ci"]
        addressing["/addressing-pr-review-comments"]
        creating_pr["/creating-pull-requests"]
        sharing["/sharing-pr-agent-artifacts"]
        updating_docs["/updating-internal-docs"]
        flaky["/fixing-flaky-e2e-tests"]
        readability["/reviewing-readability"]
        pr_desc["/reviewing-pr-description"]
        ext_risk["/assessing-external-test-risk"]
        debugging["/debugging-streamlit"]
        architecture["/understanding-streamlit-architecture"]
        changelog["/generating-changelog"]
    end

    subgraph Standalone["Standalone skills"]
        writing_spec["/writing-spec"]
        make_cmds["/discovering-make-commands"]
    end

    subgraph Make["Infrastructure: make commands"]
        make_check["make check"]
        make_debug["make debug"]
        make_autofix["make autofix"]
        make_all["make all"]
        make_e2e["make run-e2e-test"]
    end

    subgraph CLIs["External CLIs"]
        gh["gh CLI"]
        git["git"]
    end

    %% Orchestrators
    implementing_feature --> architecture
    implementing_feature --> debugging
    implementing_feature --> qa
    implementing_feature --> finalizing_pr
    finalizing_pr --> updating_docs
    finalizing_pr --> simplifying
    finalizing_pr --> reviewing
    finalizing_pr --> checking
    finalizing_pr --> pr_desc
    finalizing_pr --> sharing
    finalizing_pr --> fixing_pr
    finalizing_pr --> make_all
    finalizing_pr --> make_autofix
    py_cov --> simplifying
    py_cov --> reviewing
    py_cov --> checking
    fe_cov --> simplifying
    fe_cov --> reviewing
    fe_cov --> checking
    nightly --> finalizing_pr
    nightly --> flaky
    nightly --> gh
    develop_ci --> finalizing_pr
    develop_ci --> flaky
    develop_ci --> gh
    releasing --> changelog
    releasing --> gh
    annotations --> finalizing_pr
    annotations --> make_check
    bugfix --> architecture
    bugfix --> debugging
    bugfix --> qa
    bugfix --> finalizing_pr
    bugfix --> sharing

    %% Subagents
    fixing_pr --> fixing_ci
    fixing_pr --> addressing
    fixing_pr --> checking
    qa --> debugging
    simplifying --> readability
    simplifying --> checking
    reviewing --> ext_risk
    reviewing --> readability
    reviewing --> pr_desc

    %% Atomic skills
    updating_docs --> checking
    creating_pr --> pr_desc
    debugging --> architecture
    checking --> make_check
    debugging --> make_debug
    flaky --> make_e2e
    fixing_ci --> make_autofix
    fixing_ci --> gh
    fixing_ci --> git
    addressing --> gh
    creating_pr --> gh
    creating_pr --> git
    sharing --> git
    changelog --> gh

    style L2 fill:#e3f0fb,stroke:#c3dbf2,color:#111827
    style L1 fill:#fbf1e1,stroke:#efdcbc,color:#111827
    style L0 fill:#eef6e9,stroke:#d4e8c8,color:#111827
    style Standalone fill:#eef6e9,stroke:#d4e8c8,color:#111827
    style Make fill:#f8e5ec,stroke:#ecc8d5,color:#111827
    style CLIs fill:#efe5f5,stroke:#dbc8e8,color:#111827
```

#### Where CI runs the skills

A solid arrow means the workflow runs the skill or agent. A dashed arrow means a label, a schedule, or a failed workflow run starts the workflow. See [Labels that drive automation](#labels-that-drive-automation) for who adds each label.

```mermaid
flowchart LR
    subgraph Starters["Started by"]
        person["Maintainer or<br/>agent session"]
        finalizing_pr["/finalizing-pr"]
        fixing_pr["fixing-pr<br/>(agent)"]
        schedule["Weekly schedule"]
        cursor_merge["Cursor: Merge<br/>Dependabot PRs"]
        cursor_bot["Cursor: Handle<br/>Bot PRs"]
        nightly_fail["Failed<br/>Nightly Build"]
        develop_fail["Failed develop<br/>push runs"]
    end

    subgraph Actions["GitHub Actions"]
        ci_review["AI PR Review"]
        ci_qa["AI QA Testing"]
        ci_triage["AI Issue Triage"]
        ci_docs["AI Update Docs"]
        ci_cov["AI Test Coverage"]
        ci_flaky["AI Fix Flaky E2E Tests"]
        ci_nightly["AI Fix Nightly"]
        ci_develop["AI Fix Develop CI"]
        ci_annotations["AI Fix CI Annotations"]
    end

    subgraph Skills["Skills and agents used"]
        review_prompt["review prompt<br/>(scripts/assets/code-review-*.md)"]
        readability["/reviewing-readability"]
        pr_desc["/reviewing-pr-description"]
        ext_risk["/assessing-external-test-risk"]
        qa["qa-testing-feature<br/>(agent)"]
        updating_docs["/updating-internal-docs"]
        py_cov["/improving-python-coverage"]
        fe_cov["/improving-frontend-coverage"]
        flaky["/fixing-flaky-e2e-tests"]
        fixing_nightly["/fixing-nightly"]
        fixing_develop["/fixing-develop-ci"]
        fixing_annotations["/fixing-ci-annotations"]
    end

    person -.->|ai-review, ai-final-review| ci_review
    person -.->|ai-qa-test| ci_qa
    person -.->|ai-review on issue| ci_triage
    finalizing_pr -.->|ai-review, ai-final-review| ci_review
    fixing_pr -.->|ai-final-review| ci_review
    cursor_merge -.->|ai-final-review| ci_review
    cursor_bot -.->|ai-final-review| ci_review
    schedule -.->|Tue| ci_docs
    schedule -.->|Wed| ci_cov
    schedule -.->|Thu| ci_annotations
    schedule -.->|Fri| ci_flaky
    nightly_fail -.->|workflow_run| ci_nightly
    develop_fail -.->|workflow_run| ci_develop

    ci_review --> review_prompt
    review_prompt --> readability
    review_prompt --> pr_desc
    review_prompt --> ext_risk
    ci_qa --> qa
    ci_docs --> updating_docs
    ci_cov --> py_cov
    ci_cov --> fe_cov
    ci_flaky --> flaky
    ci_nightly --> fixing_nightly
    ci_develop --> fixing_develop
    ci_annotations --> fixing_annotations

    style Starters fill:#f3f4f6,stroke:#d1d5db,color:#111827
    style Actions fill:#e3f0fb,stroke:#c3dbf2,color:#111827
    style Skills fill:#eef6e9,stroke:#d4e8c8,color:#111827
```

### Rules, hooks and guardrails

- **AGENTS.md files:** 13 of them (root, `frontend/`, `lib/`, `lib/streamlit/`, `lib/tests/`, `e2e_playwright/`, `proto/`, `specs/`, `scripts/`, `.github/workflows/`, `.claude/skills/`, `.claude/agents/`, bundled skills).
  - The `generate-agent-rules` pre-commit hook generates `.cursor/rules/*.mdc` and the `CLAUDE.md` stubs from them.
  - The same hook also generates the make-commands skill and copies the review checklist into `reviewing-local-changes`.
- **Claude Code hooks** (`.claude/settings.json`):
  - Block Python commands without `uv run`, and block `pytest` on E2E tests.
  - Run ruff after edits.
  - Run `FAST_CHECK=true make check` on stop.
  - Log skill and subagent use.
- **Claude Code permissions** (`.claude/settings.json`): `make`, `uv run` tools, `yarn`, `git` and read-only `gh` commands are allowed without asking. `git push`, `git reset --hard` and `git clean` ask for confirmation first.
- **Cursor and Codex:** `.cursor/hooks.json` reuses the edit and stop hooks and expresses the command rules as prompts. Codex has no hooks.
- **Review prompts:** `scripts/assets/code-review-*.md` is shared by the CI review and the local review agent.
- **Specs:** `specs/` holds the template and 56 specs. `specs/AGENTS.md` holds the 54 API design principles, cited as `$N`, and a behavioral-contract checklist.
- **Branch protection on `develop`:** 10 required checks, plus CODEOWNERS on `.github/`, `lib/pyproject.toml` and server files.
- **Agent metrics:** `scripts/log_agent_metrics.py` writes per-branch NDJSON to `work-tmp/`. `finalizing-pr` posts it into the PR body.
- **Bundled user-facing skill:** `lib/streamlit/.agents/skills/developing-with-streamlit`, installed with `streamlit skills`.
- **Dev guides:** `wiki/new-feature-guide.md`, `wiki/pull-requests.md`, `wiki/release-process.md`.

### Labels that drive automation

| Label | Added by | Effect |
|---|---|---|
| `ai-review`, `ai-final-review` | `/finalizing-pr` and `fixing-pr` during their review loop. Cursor "Merge Dependabot PRs" adds `ai-final-review` to Dependabot PRs with extra commits, and Cursor "Handle Bot PRs" adds it to bot PRs. A maintainer can also add either. | AI PR review (on issues: triage). |
| `ai-qa-test` | A maintainer or an agent in their session | AI QA testing. |
| `ai-pr-autofix` | Cursor "Merge Dependabot PRs" (on Dependabot PRs with conflicts or failing checks), or a maintainer or an agent in their session | Cursor autofix agent. |
| `autofix` | Dependabot, Cursor "Handle Bot PRs", or a maintainer | Formatter and lint fix PR. |
| `update-snapshots` | Dependabot, `/finalizing-pr`, `fixing-pr`, or a maintainer | Snapshot update PR. |
| `do-not-merge` | AI review or QA verdicts, or a maintainer | Blocks merge. |
| `bot-pr` | Bot workflows | Marks PRs opened by bots. |
| `flaky-verify`, `flaky-verify-js` | A maintainer | Repeated test runs. |
| `run-performance`, `run-load-testing` | A maintainer | Performance and load tests. |
| `change:*`, `impact:*` | `/finalizing-pr`, `/implementing-feature`, `/creating-pull-requests`, bot workflows, or a maintainer | Required on every PR. |
