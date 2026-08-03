# Tech debt tasks

A running backlog of refactorings and code/infra improvements for the
`streamlit/streamlit` repo that are **not** tracked as GitHub issues. This is a
lightweight, agent-maintained list meant to capture "we should clean this up
later" items discovered while working on unrelated changes, so they are not lost.

## Scope

- **In scope:** internal refactorings, tooling/config cleanups, developer-experience
  and CI/infra improvements, and deliberate loose-ends left behind by a PR
  (e.g. a workaround with a follow-up).
- **Out of scope:** user-facing bugs and feature requests (track those as GitHub
  issues), and anything already covered by an existing issue or PR (link to it
  instead of duplicating here).

If an item grows large enough to warrant its own tracking, promote it to a GitHub
issue and replace the entry here with a link.

## How to use this document

1. Add new items to the **Task index** table with the next free ID (`TD-NNN`).
2. Add a matching detail section under [Tasks](#tasks) using the same ID/title.
3. Keep the table's **Status** and **Complexity** in sync with the detail section.
4. When an item is implemented, keep the row (strike it through) for history and
   set its status to `Implemented` with a link to the PR.

### Status values

- **Not started:** identified, not yet worked on.
- **In progress:** actively being worked on (link the PR/branch).
- **Implemented:** shipped (link the PR); row kept for history.
- **Won't do:** intentionally declined or made obsolete (note why).

### Complexity (1-5)

- **1:** trivial, localized change (single file or config).
- **2:** small multi-file change with a known solution.
- **3:** moderate refactor or broad triage across many files.
- **4:** cross-cutting refactor touching multiple subsystems.
- **5:** architectural work or a large migration.

## Task index

| ID | Task | Area | Complexity | Status |
|---|---|---|:---:|---|
| [TD-001](#td-001-enable-ty-type-checking-for-first-party-streamlit-code) | Enable `ty` type checking for first-party `streamlit` code | Tooling / Types | 3 | Not started |

## Tasks

### TD-001: Enable `ty` type checking for first-party `streamlit` code

**Area:** Tooling / Types &nbsp;·&nbsp; **Complexity:** 3 &nbsp;·&nbsp; **Status:** Not started

#### Summary

The `ty` type checker is currently configured to treat **all** first-party
`streamlit.*` imports as `Any`, so `ty` does not type-check our own API surface
across modules. It only validates each file's stdlib/third-party/local usage.
`mypy` still fully resolves and checks first-party types, so overall coverage is
not reduced today — but `ty` provides no value on our own code, and we would like
it to.

#### Background

`ty` is configured in the root `pyproject.toml` under `[tool.ty.*]`. Two settings
are relevant:

```toml
[tool.ty.environment]
root = ["./lib"]

[tool.ty.analysis]
replace-imports-with-any = ["streamlit.**"]
```

- `root = ["./lib"]` makes files resolve under their true dotted paths
  (e.g. `streamlit.typing`). This is required because `lib/streamlit/typing.py`
  otherwise resolves as the top-level stdlib `typing` module and shadows it,
  which corrupts stdlib type resolution and makes `ty` panic. See
  [astral-sh/ty#2443](https://github.com/astral-sh/ty/issues/2443). This was
  introduced alongside the public `streamlit.typing` namespace in
  [PR #16295](https://github.com/streamlit/streamlit/pull/16295).
- `replace-imports-with-any = ["streamlit.**"]` then forces every first-party
  import back to `Any`. This preserves the historical behavior (before the `root`
  change, `streamlit.*` imports were unresolved and silenced) and avoids
  surfacing pre-existing intra-package typing debt that was out of scope for that
  PR. A related `redundant-cast = "ignore"` in `[tool.ty.rules]` exists only
  because casts to these `Any` types otherwise look redundant.

#### Current behavior (verified)

Probing `ty` with the current config confirms:

- First-party misuse is **not** caught (treated as `Any`), e.g.
  `st.this_attribute_does_not_exist()` passes silently.
- stdlib/local errors **are** caught, e.g. `x: int = "str"`
  (`invalid-assignment`) and `"abc".no_such_method()` (`unresolved-attribute`).

#### What needs to be done

1. Drop (or narrow) `replace-imports-with-any = ["streamlit.**"]`. With
   `root = ["./lib"]` already in place, `ty` immediately begins resolving
   first-party types. Consider scoping first (e.g. enable only for a few
   fully-typed subpackages) rather than all-or-nothing.
2. Triage and fix the diagnostics `ty` surfaces. As of 2026-08-03, temporarily
   setting `replace-imports-with-any = []` and running `uv run ty check` yields
   **54 error diagnostics**:

   | Count | Rule |
   |---:|---|
   | 22 | `invalid-method-override` |
   | 17 | `invalid-argument-type` |
   | 9 | `invalid-assignment` |
   | 5 | `unresolved-attribute` |
   | 1 | `unknown-argument` |

   Concentrated in files such as `runtime/caching/cache_data_api.py`,
   `elements/widgets/slider.py`, `runtime/caching/cache_resource_api.py`,
   `elements/lib/options_selector_utils.py`, `elements/lib/js_number.py`, and
   `elements/lib/color_util.py`. Some are genuine gaps; some are `ty`/`mypy`
   inference differences (notably many `invalid-method-override`) that may warrant
   a targeted `# ty: ignore` instead of a code change.
3. Re-enable `redundant-cast` in `[tool.ty.rules]` once first-party types resolve
   to real types (it was only disabled to avoid cast-to-`Any` false positives).
4. Track [astral-sh/ty#2443](https://github.com/astral-sh/ty/issues/2443); the
   `typing.py` shadowing bug is the underlying reason the loose config exists.

#### References

- [PR #16295](https://github.com/streamlit/streamlit/pull/16295) — introduced the
  `streamlit.typing` namespace and the current `ty` config.
- [astral-sh/ty#2443](https://github.com/astral-sh/ty/issues/2443) — first-party
  `typing.py` shadows the stdlib module.
