# TD-001 Phase 4 QA report

## Result

No blocking findings.

## Findings (ordered by severity)

- None. The implementation satisfies TD-001 and the implementation plan.

## Review notes

- `pyproject.toml` removes `replace-imports-with-any = ["streamlit.**"]` and the global `redundant-cast = "ignore"` override while preserving `[tool.ty.environment] root = ["./lib"]` and its shadowing-workaround explanation.
- The newly exposed diagnostics are handled through real narrowing/annotation improvements or rule-specific suppressions. I found no new blanket `ty` suppression, source-directory exclusion, or weakening of another rule.
- Runtime-affecting edits are narrow and preserve the existing behavior: cache wrappers are assigned to new locals, optional values are narrowed, override parameter names are aligned, predicate inputs are broadened only where runtime `isinstance` checks already accept arbitrary objects, and Enum sequence reconstruction preserves list/tuple shape.
- Intentional negative E2E examples and known checker/stub differences use diagnostic-specific ignores. Existing casts retained for mypy use site-specific suppression rather than restoring the global rule.
- The supplied verification evidence is proportionate and complete: `uv run ty check`, `make python-types`, focused Python tests (1435 passed, 27 skipped), the invalid-first-party-attribute probe, and `make check` (1556 passed, 27 skipped, 100 subtests) all passed.
- `agent-wiki/references/2026-08-03-tech-debt-tasks.md` strikes through TD-001 in the index, marks both index and detail status as `Implemented`, records the resolution, and correctly defers adding a PR URL until one exists.

## Scope note

The direct working-tree comparison against `origin/develop` also shows package-version metadata differences because this workspace's `HEAD` predates the current target tip. Those files are not part of the uncommitted TD-001 implementation (`git diff HEAD`) and are not a TD-001 defect.
