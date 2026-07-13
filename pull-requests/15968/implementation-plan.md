# Plan: Check in `uv.lock` for deterministic Python environments

Status: analysis + plan (no changes applied yet). Branch: `lukasmasuch/plan-uv-lock-adoption`.

## Verdict

The repo is already ~90% lockfile-ready: the root `pyproject.toml` is a proper uv project
with PEP 735 groups (`dev`, `test`, `integration`), all tooling goes through `uv sync` /
`uv run`, and dependabot already runs two `uv` ecosystem jobs. Checking in `uv.lock` is
low-risk and mostly a matter of flipping CI from "fresh resolve daily" to "locked +
explicit update PRs". All three environments keep working from a single lockfile.

## Verified mechanics (tested locally / against real CI logs)

1. **One universal lock covers dev/test/integration.** `uv.lock` locks all dependency
   groups and all Python versions (3.10–3.14) and platforms in one file.
   `uv sync --group dev|test|integration` all install from the same lock. Confirmed the
   local lock contains mypy/ruff/ty (dev), pytest/playwright (test),
   snowflake-snowpark-python/duckdb/polars (integration).
2. **`uv lock` is idempotent.** Re-running `uv lock` on an up-to-date lock changes
   nothing — the relative `exclude-newer = "24 hours"` timestamp recorded in the lock is
   preserved. No spurious churn from the pre-commit hook or local syncs.
3. **`uv lock --upgrade-package X` advances the `exclude-newer` timestamp** (to now−24h).
   Every dependabot PR will therefore carry a 1-line timestamp diff besides the bump.
   Harmless, just expected noise.
4. **`exclude-newer` (24h) + dependabot `cooldown` (5 days) are compatible.** uv docs:
   cooldown must be ≥ the exclude-newer window, which holds here.
5. **`uv run` force-restores locked versions** over anything `uv pip install`-ed into the
   venv (verified in a scratch project: pip-downgraded package was reverted by the next
   `uv run`). See "Pre-existing bug" below.

## Pre-existing bug found: `py-min-deps-test` does not test min versions

In the latest green develop run (run 29265918938, job `py-min-deps-test`):

- The `uv pip install -r scripts/assets/min-constraints-gen.txt --force-reinstall` step
  downgrades exactly 25 packages (altair→4.0.0, numpy→1.23.0, pillow→7.1.0,
  protobuf→3.20.0, …).
- The next step (`make python-tests` → `uv run pytest`) logs
  `Uninstalled 25 packages / Installed 25 packages` — uv's implicit project sync reverts
  **all 25 downgrades** back to latest before pytest starts.
- Proof it never ran on mins: protos are generated with protoc 26.1; importing them under
  protobuf 3.20.0 raises at import time, yet 10k tests passed.
- Second issue: `[tool.uv] override-dependencies` (pandas ranges) also applies to
  `uv pip install`, so `pandas==1.4.0` from the constraints file is overridden and pandas
  is never downgraded at all (`~ pandas==2.3.3` in the log).

Fix (fold into this project): set `UV_NO_SYNC=1` on the "Run Python Tests" and "CLI Smoke
Tests" steps of that job (uv respects the env var for `uv run`), and decide what to do
about the pandas override side effect (probably install min constraints with
`--no-config`/explicit `--override` handling, or accept pandas floats).

## Behavior changes to be aware of

- PR/branch CI becomes deterministic; breakage from brand-new upstream releases no longer
  lands on unrelated PRs. Instead it surfaces on dependency-update PRs (dependabot + the
  new scheduled refresh), which is where you want it.
- The "mirror a fresh user install" canary moves to: (a) dependabot PR CI, (b) the weekly
  `uv lock --upgrade` refresh PR CI, (c) `cli-regression.yml` /
  `component-template-e2e-tests.yml`, which install the built wheel with unlocked
  resolution (`uv pip install -U ./lib`) and keep exercising fresh-resolve installs.
- Dependabot limitation: **version-update PRs only cover direct dependencies.**
  Transitives only move via security updates or a full relock. Hence the scheduled
  `uv lock --upgrade` workflow below — without it the lock's transitive pins go stale.
- The `/lib` dependabot job (directory `/lib`, no lockfile there) cannot regenerate the
  root `uv.lock`, so its (rare, widen-only) PRs will fail `--locked` CI until the lock is
  regenerated (autofix flow or a maintainer push). Same applies to the root job's
  `exclude-paths: lib/pyproject.toml`: runtime deps (numpy, pandas, altair, pyarrow, …)
  will NOT get dependabot lockfile-only bumps — the weekly refresh covers them.

## Change list

### 1. Commit the lockfile
- `.gitignore`: remove the `uv.lock` line (line 36).
- Regenerate `uv.lock` fresh (`uv lock`) and commit (~5.3k lines).
- `.gitattributes`: add `uv.lock linguist-generated=true` (same as `frontend/yarn.lock`)
  so PR diffs collapse.

### 2. Pre-commit: keep the lock in sync
- Add the official hook:
  ```yaml
  - repo: https://github.com/astral-sh/uv-pre-commit
    rev: <pin matching required-version>
    hooks:
      - id: uv-lock
        files: ^(pyproject\.toml|lib/pyproject\.toml|uv\.lock)$
  ```
- This auto-regenerates the lock when either pyproject changes; runs in
  `enforce-pre-commit.yml`, `make check`, and `make autofix` (manual stage) for free.
- Dependabot's `pre-commit` ecosystem will bump the hook rev; consider whether to sync it
  with `[tool.uv] required-version` (like the existing `sync-ruff-version` hook) or leave
  independent.

### 3. `.github/actions/make_init/action.yml`
- Enforce the lock in CI: prefix the venv-creation step with `UV_LOCKED=1`
  (`UV_LOCKED=1 INSTALL_PLAYWRIGHT=false make python-init`). Add an action input
  (e.g. `enforce_lock`, default `true`) so `autofix.yml` can opt out and repair stale locks.
- Replace the daily-expiring cache key (`date +%F` in `python_cache_key.md5`) with a
  `uv.lock` hash — venv cache now stays valid until the lock changes (faster CI, and
  setup-uv's own cache also starts keying off `**/uv.lock`).
- Rewrite the comment block explaining the no-lockfile philosophy (lines ~76–83).

### 4. `.github/workflows/python-tests.yml`
- Integration job: `uv sync --python python --group integration --locked`.
- Min-deps job: add `UV_NO_SYNC: "1"` to the test/smoke steps (bug fix above).

### 5. `.github/workflows/nightly.yml`
- The tag step runs `update_version.py` + `update_name.py streamlit-nightly`, which
  rewrites the package name/version in BOTH pyprojects — the committed lock (which
  records `name = "streamlit"`, `version = "1.58.0"`) becomes stale and every downstream
  `--locked` job on the tag ref would fail.
- Fix: run `uv lock` after the rename and `git add uv.lock` in the same tag commit.
  (Alternative: teach `update_name.py`/`update_version.py` to patch the lock's streamlit
  entry directly to avoid a network resolve in the tag step.)

### 6. `.github/workflows/autofix.yml`
- Call `make_init` with the new `enforce_lock: false` input so a stale lock doesn't kill
  the workflow before `make autofix` (with the uv-lock hook) can regenerate it. This
  closes the loop for `/lib` dependabot PRs and human PRs that forgot to relock.

### 7. `.github/dependabot.yml`
- Root `uv` job: once the lock exists, dependabot starts opening lockfile-only bump PRs
  for every direct dep in the groups (this is the desired "keep env fresh" behavior), so:
  - add `groups` to batch minor+patch updates (e.g. `python-dev-dependencies` with
    `update-types: [minor, patch]`, majors stay individual);
  - consider raising `open-pull-requests-limit` from 3 to 5.
- Keep the `/` vs `/lib` split and strategies as-is; update the comments to note that
  runtime-dep lock freshness is owned by the scheduled refresh workflow.
- Watch the first post-merge dependabot uv PRs: dependabot's bundled uv must satisfy
  `[tool.uv] required-version = ">=0.9.17"` and understand `exclude-newer-span`; if its
  updater image lags, relocks fail (tracking: dependabot-core uv support issues).

### 8. New scheduled workflow: `update-python-lock.yml` (weekly)
- Pattern-copy `update-browserslist-db.yml`: run
  `uv lock --upgrade --exclude-newer <now - 5 days>` and open a PR if the lock changed.
- The explicit `--exclude-newer` cutoff mirrors dependabot's 5-day cooldown so the bulk
  refresh doesn't bypass the supply-chain cooldown (the default would only exclude the
  last 24h).
- This is the only mechanism that updates transitives and the `lib/` runtime deps in the
  lock, and its PR CI doubles as the "latest deps" canary that nightly currently provides
  implicitly.
- Optionally add a `make update-python-lock` target wrapping the same command for local use.

### 9. Docs
- `CONTRIBUTING.md` / wiki dev-environment docs / root `AGENTS.md` if needed:
  - deps change workflow: edit pyproject → `uv lock` (or let pre-commit do it) → commit
    both files;
  - targeted upgrade: `uv lock --upgrade-package <name>`;
  - merge conflicts on `uv.lock`: take the base version and re-run `uv lock`
    (`git checkout origin/develop -- uv.lock && uv lock`), never hand-merge.

### 10. Rollout / validation
1. Land the PR with items 1–6 (+9) together — CI must be lock-enforcing in the same PR
   that adds the lock.
2. Verify: normal PR CI green across the Python matrix, enforce-pre-commit fails on a
   deliberately stale lock, autofix repairs it.
3. Watch the first nightly run end-to-end (tag relock).
4. Watch the first dependabot uv PRs (root: lockfile updates present; `/lib`: check
   whether the lock needs the autofix loop).
5. Add items 7–8 (dependabot groups + refresh workflow) in a follow-up if preferred.

## Open decisions

- **Root dependabot job vs runtime deps:** alternatively drop
  `exclude-paths: lib/pyproject.toml` from the root job so dependabot also opens
  lockfile-only bumps for runtime deps (it wouldn't touch the manifest while the range
  allows the version). Risk: for out-of-range (major) bumps the root job would want to
  edit `lib/pyproject.toml` with `increase-if-necessary`, colliding with the `/lib`
  widen job. Recommendation: keep `exclude-paths`, rely on the weekly refresh; revisit
  after observing real behavior.
- **Refresh cadence:** weekly recommended; daily would largely duplicate dependabot.
- Renovate would natively cover lockfile maintenance + transitives, but switching bots is
  a bigger decision and dependabot + refresh workflow covers the need.

## Sources
- https://docs.astral.sh/uv/guides/integration/dependabot/ (cooldown vs exclude-newer guidance)
- https://docs.astral.sh/uv/guides/integration/dependency-bots/
- https://github.com/dependabot/dependabot-core/issues/10478 (uv.lock support)
