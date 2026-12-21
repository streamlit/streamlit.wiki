# Bot PRs as `streamlit-automation[bot]`

Tech spec for opening and merging bot PRs with the `streamlit-automation` GitHub App instead of `GITHUB_TOKEN`.

## Problem

Nine workflows open bot PRs: the Python lock, Browserslist and emoji/icon updates, plus the six AI maintenance workflows (docs, coverage, flaky tests, nightly, `develop` CI, CI annotations). They push and open the PR with `GITHUB_TOKEN`, which causes three problems:

- **No CI.** Events from `GITHUB_TOKEN` start no workflows. The Cursor "Handle Bot PRs" automation pushes an empty commit to start CI.
- **No approval.** `github-actions[bot]` can't approve a PR it opened, so the AI final review can't approve bot PRs. In the 30 days before 2026-12-21, all 9 merged bot PRs needed a maintainer's approval and stayed open for a median of about 2 hours.
- **No push CI after a `GITHUB_TOKEN` merge.** A merge with `GITHUB_TOKEN`, including auto-merge enabled with it, starts no push workflows on `develop`. AI Fix Develop CI depends on those runs.

## Design

```
bot workflow (read-only)        publish-bot-prs.yml (App token)      CI + AI review           automerge-bot-prs.yml (App token)
commit on a local branch   ->   check provenance + request      ->   PR CI runs           ->  merge [autofix] PR into the branch
request_bot_pr uploads          push branch, open PR, labels         autofix PR (maybe)       request ai-final-review once CI passes
bundle + request.json           close superseded PRs                 AI approves as            squash-merge when the head commit
                                                                     github-actions[bot]       is approved and mergeable
```

- **Identities.** The App pushes, opens and merges. The AI final review (`github-actions[bot]`) or a maintainer approves. The approver never matches the author or the pusher. Merges by the App start the `develop` push workflows.
- **One place holds write credentials.** Bot workflows lose `contents: write` and `pull-requests: write`. Only `publish-bot-prs.yml` and `automerge-bot-prs.yml` create App tokens, and both run from `develop` (`workflow_run`, `schedule`, `workflow_dispatch`).
- **No private key.** Tokens come from OIDC workload federation (public preview since 2026-12-18, `actions/create-github-app-token` v3.5.0). An App can have at most 10 federation policies, one workflow file each, so the bot workflows share a single publisher instead of each creating a token.
- **Hand-off format.** `request_bot_pr` uploads `bot-pr-request-<branch>` with a git bundle of `merge-base(HEAD, base)..HEAD` and a `request.json` (branch, base, base and head SHAs, title, body, labels, supersede prefix, Slack notification). The publisher fetches the commits the bundle builds on at depth 1 and then the bundle. The fetched commit must match `head_sha` exactly.

## Guardrails

The publisher treats the request as untrusted:

- **Provenance:** only runs of the listed bot workflow files, on `develop`, in this repo, started by `schedule`, `workflow_dispatch` or `workflow_run`.
- **Branch names:** `^[a-z0-9][a-z0-9._-]{0,99}$`, never `develop`, `main` or `master`. An existing branch is reused only when it already points at `head_sha`, so a failed publish can be retried.
- **Base:** `base_sha` must be on the base branch, and `head_sha` must descend from it.
- **Labels:** only `change:*`, `impact:*`, `bot-pr` and `update-snapshots`. The publisher adds `autofix`.
- **Workflow files:** changes under `.github/workflows/` are refused. The App has no `workflows` permission, so GitHub would refuse the push anyway, as it did with `GITHUB_TOKEN`.
- **Superseding:** closes only App PRs labeled `bot-pr` whose branch starts with the request's prefix. The prefix must be at least 8 characters and a prefix of the new branch.
- **Retries:** publishing a run again finishes a half-published PR but never reopens one that was closed or merged.
- **No caches in the token job:** the Slack notification runs in a separate job, because its setup restores caches that other `develop` jobs can write.

Automerge only takes App PRs labeled `bot-pr` against `develop`. PR-scoped `ai-update-docs` runs don't get `bot-pr`, because their PR also contains the source PR's commits.

**Approvals.** Every workflow's `GITHUB_TOKEN` acts as `github-actions[bot]`, including jobs that run the PR's own code, such as `autofix.yml`. So automerge counts a `github-actions[bot]` approval only when an AI PR Review run that automerge started for the head commit completed its `ai-final-approval` job. That job runs only after the review approved, and no other run can complete it. Human approvals count when they come from org members or collaborators.

Automerge leaves a PR for a maintainer when it:

- is labeled `do-not-merge`;
- changes E2E snapshots (the AI review doesn't check them);
- changes CI config or agent instructions (`.github/`, `.claude/`, `.codex/`, `.cursor/`, `lib/streamlit/.agents/`, `AGENTS.md`, `CLAUDE.md`, `SKILL.md`), so an agent can't change the instructions agents follow;
- has a failing check;
- has changes requested;
- got an AI review for its head commit without an approval;
- is not `clean` in GitHub's merge state. For example, code-owned paths need a code-owner review, and `GITHUB_TOKEN` approvals don't count as one.

Merges pass `sha`, so a PR that got new commits after planning isn't merged.

## App setup

- **App:** `streamlit-automation`, private, owned by the `streamlit` org, installed only on `streamlit/streamlit`, webhook inactive.
- **Repository permissions:** Contents read and write, Pull requests read and write, Metadata read. Checks, Commit statuses and Actions read are optional; the workflows do their reads with `GITHUB_TOKEN`. No Workflows, Issues or Administration permission.
- **Actions variable:** `BOT_APP_CLIENT_ID`, the App's client ID. It isn't a secret.
- **Federation policies:** both on branch `develop`, with **Selected events**:

  | Policy | Workflow file | Events |
  |---|---|---|
  | publish | `.github/workflows/publish-bot-prs.yml` | `workflow_run`, `workflow_dispatch` |
  | automerge | `.github/workflows/automerge-bot-prs.yml` | `schedule`, `workflow_dispatch` |

- **Cursor:** turn off "Handle Bot PRs". It would push empty commits to these PRs and add `ai-final-review` before CI finishes.

## Rollout checks

1. Run "Publish Bot PRs" manually with no run ID. It only creates a token and lists the repositories it can access.
2. Run "Automerge Bot PRs" manually with `dry_run`.
3. Run "Update Python Lock" manually and follow the first PR through autofix, CI, AI review and merge.

## Testing before merge

- actionlint with shellcheck reports nothing for the new workflows. The edited workflows only show `SC2086`/`SC2129` notes that `develop` already has.
- zizmor's only new medium or high finding is `dangerous-triggers` on the publisher's `workflow_run` trigger. The publisher never runs code from the triggering run.
- `request_bot_pr` plus the publish script, run against a local bare repository with stubbed GitHub calls. The branch was pushed at the exact head SHA, and the labels were trimmed with `autofix` added. A `.github/workflows/` change and an `ai-final-review` label were both refused without a push.
- The automerge planning script, run read-only against about 40 open PRs, treating a Dependabot PR and one maintainer's PRs as App PRs. Each decision matched the PR's state.
- Not testable before merge: the OIDC token exchange, and creating or merging a real PR.

## Follow-ups

- Fold `autoapprove-dependabot-prs.yml` and the Cursor Dependabot merge step into `automerge-bot-prs.yml`.
- Run the `fixing-pr` agent in CI on a label. It would use one round per workflow run: a read-only agent job uploads a bundle plus comment replies, and a `workflow_run` push job holds the App token. Only comments from trusted authors would reach the agent.
- A failed publish is only visible in the Actions tab. The bot workflow has already finished successfully by then, so no Slack failure message goes out.
