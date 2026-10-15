# Typing improvements

A snapshot of remaining work to make Streamlit's public-API typing tests complete,
run them under both type checkers, tighten a few high-leverage public signatures,
and teach the shipped agent skill to type-check Streamlit apps.

Originally taken on 2026-08-27 against the public `st` namespace (top-level
commands, objects, `st.column_config` helpers, and public namespaces) compared
with the files in `lib/tests/streamlit/typing/`. Updated 2026-10-15 after
[PR #16633](https://github.com/streamlit/streamlit/pull/16633),
[PR #16669](https://github.com/streamlit/streamlit/pull/16669),
[PR #16700](https://github.com/streamlit/streamlit/pull/16700),
[PR #16710](https://github.com/streamlit/streamlit/pull/16710),
[PR #16760](https://github.com/streamlit/streamlit/pull/16760),
[PR #16767](https://github.com/streamlit/streamlit/pull/16767),
[PR #16855](https://github.com/streamlit/streamlit/pull/16855),
[PR #16876](https://github.com/streamlit/streamlit/pull/16876),
[PR #16905](https://github.com/streamlit/streamlit/pull/16905),
[PR #16922](https://github.com/streamlit/streamlit/pull/16922),
[PR #16955](https://github.com/streamlit/streamlit/pull/16955),
[PR #17001](https://github.com/streamlit/streamlit/pull/17001),
[PR #17060](https://github.com/streamlit/streamlit/pull/17060),
[PR #17157](https://github.com/streamlit/streamlit/pull/17157),
[PR #17207](https://github.com/streamlit/streamlit/pull/17207),
[PR #17213](https://github.com/streamlit/streamlit/pull/17213),
[PR #17227](https://github.com/streamlit/streamlit/pull/17227),
[PR #17245](https://github.com/streamlit/streamlit/pull/17245),
[PR #17255](https://github.com/streamlit/streamlit/pull/17255),
[PR #17277](https://github.com/streamlit/streamlit/pull/17277),
[PR #17327](https://github.com/streamlit/streamlit/pull/17327),
[PR #17343](https://github.com/streamlit/streamlit/pull/17343),
[PR #17419](https://github.com/streamlit/streamlit/pull/17419),
[PR #17460](https://github.com/streamlit/streamlit/pull/17460),
[PR #17466](https://github.com/streamlit/streamlit/pull/17466),
[PR #17475](https://github.com/streamlit/streamlit/pull/17475),
[PR #17497](https://github.com/streamlit/streamlit/pull/17497),
[PR #17498](https://github.com/streamlit/streamlit/pull/17498), and
[PR #17501](https://github.com/streamlit/streamlit/pull/17501).

This is a follow-up to first-party `ty` checking landing in
[PR #16352](https://github.com/streamlit/streamlit/pull/16352)
(tech-debt item [TD-001](https://github.com/streamlit/streamlit/wiki/2026-08-03-tech-debt-tasks)).
That change type-checks `lib/streamlit`, `e2e_playwright`, and `scripts`. It did
**not** type-check the public-API typing tests; that gap closed in #16669.

## Landed since 2026-08-27

### [PR #16633](https://github.com/streamlit/streamlit/pull/16633) — correct public overload inference

Closes [#16630](https://github.com/streamlit/streamlit/issues/16630). Types-only;
runtime behavior is unchanged. Users upgrading may see new type errors in
unchanged code for the cases below.

- **`st.plotly_chart` / `st.pydeck_chart`:** omitting `on_select` infers
  `DeltaGenerator`, matching the `"ignore"` default and the pattern already used
  by `st.dataframe` and `st.altair_chart`. Treating the result as
  `PlotlyState` / `PydeckState` without `on_select="rerun"` is now a type error
  (it was already an `AttributeError` at runtime).
- **`st.file_uploader` / `st.chat_input`:** fallback overloads cover non-literal
  `bool` discriminators, which mypy does not expand into
  `Literal[True] | Literal[False]`.
- **`st.selectbox`:** a dynamic `index: int | None` no longer picks up a spurious
  `| str` from the `accept_new_options: bool` catch-all.
- **`st.pills` / `st.segmented_control`:** `required=True` with
  `selection_mode="multi"` is a type error instead of only a runtime
  `StreamlitAPIException`. A non-literal `required` resolves in single-select
  mode. A `required: bool` variable with `"multi"` matches no overload
  (inherent: `bool` cannot reject `True`).
- **`st.number_input`:** omitting `value` infers `int` / `float` rather than
  leaving the TypeVar unsolved (PEP 696 defaults via `typing_extensions.TypeVar`).

Contributor conventions for bool-discriminator fallbacks, dual-checker
suppressions, and combined-parameter coverage landed in
`lib/streamlit/AGENTS.md` (and the generated Cursor/Copilot copies).

### [PR #16669](https://github.com/streamlit/streamlit/pull/16669) — check typing tests with ty; sharpen return types

- `[tool.ty.src] include` now lists `lib/tests/streamlit/typing`, so
  `make python-types` (`uv run ty check` then `uv run mypy`) checks the
  public-API typing tests with both checkers.
- Existing typing tests were updated so both checkers pass: dual
  `# type: ignore[...]` / `# ty: ignore[...]` on intentional invalid calls, and
  `# ty: ignore[type-assertion-failure]` (with a note of what ty infers) when
  mypy accepts an `assert_type` that ty still rejects.
- Split overloads so both checkers infer the runtime return types:
  - `st.number_input(..., min_value=1)` infers `int`, not `int | None`
    (separate overloads for a concrete value vs `value=None`; a single
    constrained TypeVar left ty and pyright inferring `int | None`).
  - Multi `st.pills` / `st.segmented_control` with a sequence default infers
    `list[V]` (sequence default split from the scalar/`None` overload so `V`
    is solved from `options`, not from `default=[1]`).
  - `st.data_editor` preserves inner types for `list`, `dict`, and `set`
    inputs (`list[T]`, `dict[str, T]`, `set[T]`). Nested tuples still fall
    through to `pd.DataFrame`. Runtime may convert row/column tuples to lists;
    that mismatch is pre-existing.
- Docs that describe the typing tests now say both checkers:
  `lib/streamlit/AGENTS.md`, `lib/tests/AGENTS.md`,
  `lib/tests/streamlit/typing/README.md`,
  `.github/instructions/python_lib.instructions.md`,
  `.github/instructions/python_tests.instructions.md`.
  The root `AGENTS.md` typing-test bullet was **not** updated (reverted in both
  #16633 and #16669); it still says "mypy `assert_type`" only.

Do not include the rest of `lib/tests/` in ty. Unit tests stay mypy-ignored
(`module = "tests.*"` / `ignore_errors = true`) except for this directory.
`[tool.ty.environment] root = ["./lib"]` is unchanged so
`lib/streamlit/typing.py` does not shadow the stdlib `typing` module
([astral-sh/ty#2443](https://github.com/astral-sh/ty/issues/2443)).

### [PR #16700](https://github.com/streamlit/streamlit/pull/16700) — typed exception handlers in `st.App`

- `st.App(exception_handlers=...)` type-checks handlers whose `exc` parameter
  is a specific exception subclass (the usual Starlette pattern). Starlette
  types `exc` as the base `Exception`; because `Callable` parameters are
  contravariant, those handlers were rejected. The local alias is
  `ExceptionHandler: TypeAlias = Callable[[Any, Any], Any]`, which accepts
  subclass-typed `exc` while still requiring a two-argument callable.
- Adds `lib/tests/streamlit/typing/app_types.py`, covering the full `st.App`
  constructor surface and public methods (`script_path`, `state`, `run`,
  `lifespan`, ASGI `__call__`), including arity rejection for handlers.
- Removes the now-unnecessary type-checker suppressions in
  `e2e_playwright/st_app_advanced.py`.

`st.App` is a module-level re-export, so that test file `import streamlit as st`
the way `bottom_types.py` does.

Optional leftover: the alias does not constrain the handler return type to an
HTTP response. Tightening that without reintroducing the contravariance
rejection is a follow-up, not a reason to reopen the fix.

### [PR #16710](https://github.com/streamlit/streamlit/pull/16710) — `st.context` key notation and `st.user` types

Runtime + types. Users already use dual notation on `st.user` and
`st.session_state`; without this change, `st.context["timezone"]` raised
`TypeError`.

- **`st.context` key notation.** `ContextProxy.__getitem__` is overloaded per
  public property (`headers`, `cookies`, `theme`, `timezone`,
  `timezone_offset`, `locale`, `url`, `ip_address`, `is_embedded`). Membership
  (`"timezone" in st.context`) uses a `_CONTEXT_KEYS` allowlist and does **not**
  run property getters such as `theme`. Unknown names raise `KeyError`.
  `st.context` stays a property bag, not a `Mapping`: `__iter__ = None` so
  `iter(st.context)` is a `TypeError` (no `.get()` / `.keys()`).
- **`st.user.is_logged_in`** is `bool` for both attribute and bracket access
  (overloads on `__getitem__`). **`st.user.tokens`** is `TokensProxy`;
  documented token names `id` and `access` are declared so they surface in
  IDE autocompletion. Other token names stay `str`. Provider-specific OIDC
  claims (`email`, `name`, `picture`, …) keep the mapping's general value type
  (`str | bool | TokensProxy | None`).
- Adds `lib/tests/streamlit/typing/user_types.py` and expands
  `context_types.py` to cover every public property, both notations, headers
  `get_all` / `to_dict`, and a dynamic-key union. Runtime coverage is in
  `lib/tests/streamlit/runtime/context_test.py` (allowlist-vs-properties
  guard, unknown keys, membership, non-iteration).
- Contributor conventions now say: for module-level objects (`st.context`,
  `st.user`, `st.bottom`, `st.App`), `import streamlit as st`; assert both
  attribute and bracket access on objects that support dual notation.

`StreamlitHeaders` / `StreamlitCookies` / `UserInfoProxy` stay out of
`streamlit.typing` (existing inclusion rule). Optional leftover: declare
common OIDC claims as explicit optional properties. Not a reason to reopen.

### [PR #17245](https://github.com/streamlit/streamlit/pull/17245) — `st.connection` overload inference

Types-only; runtime behavior is unchanged. Name-only first-party overloads now
take `type: Literal[...] | None = None`, matching the implementation signature:

- `st.connection("sql", type="snowflake")` infers `SnowflakeConnection`
  instead of swallowing `type=` via `**kwargs`.
- A second positional binds to `type`, so `st.connection("sql", 10)` is a
  type error (it already failed at runtime; `10` is not a connection type).
- First-party overloads declare `autocommit` as keyword-only. Runtime only
  accepts four positionals (`name`, `type`, `max_entries`, `ttl`).
- Adds `lib/tests/streamlit/typing/connection_types.py`.

### [PR #17419](https://github.com/streamlit/streamlit/pull/17419) — `st.query_params` write types

Types-only; runtime behavior is unchanged. Users upgrading may see new type
errors when a write is not a string or an iterable of strings.

- Item and attribute assignment are `str | Iterable[str]`, matching
  `QueryParamValue` and `st.switch_page`. `st.query_params["n"] = 1` is a
  type error. Runtime still stringifies non-dict values.
- `update()` keyword values are `str | Iterable[str]` on every overload, so
  a mapping plus `stream=["lit", "rocks"]` type-checks.
- Adds `lib/tests/streamlit/typing/query_params_types.py`.

### [PR #17460](https://github.com/streamlit/streamlit/pull/17460) — `st.secrets` write types

Types-only; runtime behavior is unchanged except the `TypeError` message for
item assignment and deletion, which now matches `AttrDict`. Users upgrading
may see new type errors when they assign to or delete from `st.secrets`.

- Attribute assignment, item assignment, and item deletion are type errors.
  Those operations already raised `TypeError`.
- Reads stay `Any`. Secret types come from `secrets.toml` and are not known
  statically. Narrowing them would reject passing a secret where a `str` is
  expected.
- mypy rejects `__setattr__` overloads that are not `(self, str, Any) -> None`,
  so secret names use `Never` instead of a literal allowlist. Loader
  attributes (`_secrets`, `_lock`, `_file_watchers_installed`,
  `_programmatic_secrets`, `file_change_listener`, `load_if_toml_exists`) stay
  settable at runtime. ty flags those writes; the call sites carry
  `# ty: ignore[invalid-assignment]`.
- Adds `lib/tests/streamlit/typing/secrets_types.py`.

### [PR #17466](https://github.com/streamlit/streamlit/pull/17466) — `st.session_state` iteration keys

Types-only; runtime behavior is unchanged. Users upgrading may see new type
errors when an iterated key is used as a non-string.

- `__iter__` was `Iterator[Any]`. Stored keys are strings, so
  `for key in st.session_state` now infers `str`.
- `keys()`, `items()`, and `popitem()` stay `str | int`. The mapping accepts
  integer widget keys on lookup, and those views follow that key type.
- Values stay `Any`. Per-value hints are still
  [#9455](https://github.com/streamlit/streamlit/issues/9455).
- Adds `lib/tests/streamlit/typing/session_state_types.py`.

### [PR #17475](https://github.com/streamlit/streamlit/pull/17475) — `st.sidebar` and unknown container methods

Types-only; runtime behavior is unchanged. Users upgrading may see new type
errors when they call a method that does not exist on a container.

- `DeltaGenerator.__getattr__` always raises `StreamlitAPIException`. It was
  visible to type checkers, so `st.sidebar.echo()` type-checked as `NoReturn`.
  The method is assigned only at runtime (`if not TYPE_CHECKING`). Deleting
  `__getattr__` under `TYPE_CHECKING` does not hide it from mypy. Unknown
  container methods are type errors, matching unknown top-level `st.*` names.
- `st.sidebar` is a `DeltaGenerator`. `with st.sidebar` binds `None` because
  `__enter__` returns `None`. Element and widget methods keep their return
  types. `dialog`, `echo`, `logo`, `login`, and `logout` are not sidebar
  methods.
- Adds `lib/tests/streamlit/typing/sidebar_types.py`.

### [PR #17498](https://github.com/streamlit/streamlit/pull/17498) — `st.columns` literal counts

Types-only; runtime behavior is unchanged. Users upgrading may see new type
errors when a literal count is used as a list, or when one variable is reused
for both a literal count and a width spec.

- Integer literals 1 through 6 return a fixed-length tuple.
  `left, right = st.columns(2)` types each name as a container. Unpacking
  the wrong length is a type error.
- An `int` the checker does not treat as one of those literals, an integer
  outside that range, and a sequence of widths stay `list[DeltaGenerator]`.
  ty still treats `count: int = 2` as `Literal[2]`; indexing a `list[int]`
  widens it. An unannotated `n = 2` is also a literal. A known-length width
  tuple such as `(1, 2)` is still a list. That follow-up is open.
- The implementation is annotated as `Sequence[DeltaGenerator]` so it is a
  supertype of the tuple overloads and the list fallback. Callers see the
  overloads. Runtime always returns a list. `st.help(st.columns)` shows the
  implementation annotation.
- mypy reports `overload-overlap` because each literal is also an `int`.
  The ignores mark that intentional overlap. ty does not report it.
- Expands `columns_types.py`. `st.sidebar.columns(2)` in `sidebar_types.py`
  is a 2-tuple.

### [PR #17501](https://github.com/streamlit/streamlit/pull/17501) — `st.components` types

Types-only; runtime behavior is unchanged. Users upgrading may see new type
errors for calls that already failed at runtime.

- **`st.components.v2` keys** are `str | int | None`. `to_key` already
  accepted integers. A `str`-only annotation rejected working keys. v1
  component keys stay `str | None`; an integer key crashes when the id is
  encoded.
- **`st.components.v1.declare_component`** requires a `path` or a `url`.
  Omitting both already raised. A `str | None` path still type-checks.
  Literal `path=None` with no url matches that same overload and still
  raises at runtime.
- **Positional v1 component calls** are type errors. They already raised
  `MarshallComponentException`. The implementation still accepts `*args` so
  that error is unchanged.
- Adds `lib/tests/streamlit/typing/components_types.py`, covering
  `st.components.v2.component`, `declare_component`, and the deprecated
  `html` / `iframe` wrappers. Those wrappers stay on the old pixel-size
  signatures, separate from `st.html` and `st.iframe`.

## Remaining goals

1. ~~**Enable `ty` on the typing tests**~~ — done in #16669.
2. **Close public-API coverage gaps.** Top-level commands, objects, and
   public namespaces are covered. `st.App` is
   covered (`app_types.py`). `st.context`
   and `st.user` are covered (`context_types.py`, `user_types.py`).
   `st.chat_message` is covered (`chat_message_types.py`). `st.empty` is
   covered (`empty_types.py`). `st.help` is covered (`help_types.py`).
   `st.echo` is covered (`echo_types.py`). `st.balloons` is covered
   (`balloons_types.py`). `st.snow` is covered (`snow_types.py`).
   `st.stop` and `st.switch_page` are covered (`execution_control_types.py`).
   `st.logo` is covered (`logo_types.py`). `st.connection` is covered
   (`connection_types.py`). `st.get_option` and `st.set_option` are covered
   (`config_option_types.py`).    `st.login` and `st.logout` are covered
   (`auth_types.py`).    `st.query_params` is covered
   (`query_params_types.py`). `st.secrets` is covered
   (`secrets_types.py`). `st.session_state` is covered
   (`session_state_types.py`). `st.sidebar` is covered
   (`sidebar_types.py`). `st.column_config` helpers and the
   `st.column_config` namespace are covered (`column_config_types.py`).
   `ButtonColumn`'s detailed cases stay in `button_column_types.py`.
   `st.components` is covered (`components_types.py`).
3. **Extend the embedded skills** so agents implementing Streamlit apps
   type-check with **`ty` (preferred)** or **`mypy`**. The workflow step
   landed in #17478 (`SKILL.md` step 3). Still open: a best-practices
   quick-reference bullet, install/run notes in
   `references/environment-setup.md`, and a short example in
   `references/best-practices.md`.
4. **Tighten a few high-leverage public signatures:** a public container
   Protocol (not `DeltaGenerator`). Literal overloads for `st.columns`
   shipped in #17498 (`columns_types.py`). Declared attributes on
   `st.user` / `st.context` shipped in #16710 (`is_logged_in`, `tokens`,
   every `st.context` property). Common OIDC claims (`email`, `name`,
   `picture`) are still the open `__getattr__` type.

## How typing tests work today

Files in `lib/tests/streamlit/typing/` are **not pytest tests**. They are never
executed at runtime. `make python-types` type-checks them with **ty and mypy**
so overloads, TypeVars, and return types stay correct.

Conventions (also in `lib/streamlit/AGENTS.md`):

- `from __future__ import annotations` at the top.
- All assertions and imports inside `if TYPE_CHECKING:`.
- No `def test_*()` functions. Import mixin methods directly, for example
  `LayoutsMixin().expander`. For module-level objects (`st.context`,
  `st.user`, `st.bottom`, `st.App`), `import streamlit as st`.
- Use `assert_type(...)` from `typing_extensions`.
- For dict-like return values backed by `AttributeDictionary` /
  `ReadOnlyAttributeDictionary`, and for module-level objects that support
  both notations (`st.context`, `st.user`, `st.user.tokens`), assert both
  attribute and bracket access.
- Overloads discriminated on `bool` need an explicit fallback overload for
  non-literal values; string-`Literal` discriminators do not. Cover both the
  literal cases and the non-literal case.
- Intentional invalid calls need a suppression for each checker that reports
  an error: `# type: ignore[...]` (mypy) and `# ty: ignore[...]` (ty). Place
  each suppression where its checker reports the diagnostic. ty's
  `unused-ignore-comment` rule is disabled, so a superfluous ty suppression is
  silently kept — only add a checker's comment when that checker actually errors.
- A valid call whose asserted type mypy accepts but ty rejects may use
  `# ty: ignore[type-assertion-failure]`. Add a short note saying what ty infers
  instead, so the suppression can be removed once ty catches up.

A command counts as covered only when a typing-test file exercises that API as
the subject (mixin method, decorator, or top-level function). A nested call such
as `placeholder.empty()` in `skeleton_types.py` does **not** cover `st.empty`.
A parameter named `help` does **not** cover `st.help`.

Existing tests live next to similar commands when they share a mixin:
`heading_types.py` covers `title` / `header` / `subheader`;
`alert_types.py` covers `error` / `warning` / `info` / `success`;
`button_types.py` covers `button` / `download_button` / `link_button` /
`page_link` / `form_submit_button`;
`markdown_types.py` covers `markdown` / `caption` / `latex` / `badge` / `divider`;
`vega_charts_types.py` covers the Vega chart family;
`checkbox_types.py` covers `checkbox` and `toggle`;
`chat_input_types.py` covers `chat_input`;
`chat_message_types.py` covers `chat_message`;
`empty_types.py` covers `empty`;
`help_types.py` covers `help`;
`echo_types.py` covers `echo`;
`balloons_types.py` covers `balloons`;
`snow_types.py` covers `snow`;
`execution_control_types.py` covers `stop` and `switch_page` (`NoReturn`;
invalid calls are in nested functions so they stay reachable). `st.rerun`
stays in `rerun_types.py`;
`logo_types.py` covers `logo`;
`connection_types.py` covers `connection`;
`config_option_types.py` covers `get_option` and `set_option`;
`auth_types.py` covers `login` and `logout`;
`query_params_types.py` covers `query_params`;
`secrets_types.py` covers `secrets`;
`session_state_types.py` covers `session_state`;
`sidebar_types.py` covers `sidebar`;
`column_config_types.py` covers the `st.column_config` helpers except
`ButtonColumn`, which stays in `button_column_types.py`;
`components_types.py` covers `st.components.v2.component`,
`st.components.v1.declare_component`, and the deprecated
`st.components.v1.html` / `iframe` wrappers.

Current `[tool.ty.src]` include list:

```toml
[tool.ty.src]
include = [
  "lib/streamlit",
  # Public-API typing tests; the type checkers run them, not pytest.
  "lib/tests/streamlit/typing",
  "e2e_playwright",
  "scripts",
]
```

## Recommend `ty` (preferred) or `mypy` in the embedded skills

The bundled `developing-with-streamlit` skill
(`lib/streamlit/.agents/skills/developing-with-streamlit/`) already tells agents
to look up local `st` docs and to import public types from `streamlit.typing`.
It does **not** tell them to run a type checker on the apps they write.

When implementing or editing Streamlit apps, agents should type-check the app
with **`ty` as the preferred checker**, and **`mypy` when `ty` is not available**
or the project already uses it. This is app-author guidance, not a change to
Streamlit's own `make python-types` workflow.

### Desired skill changes

- **`SKILL.md` best-practices quick reference:** add a bullet that agents should
  type-check Streamlit apps with `ty` (preferred) or `mypy`, and annotate
  Streamlit-owned values with `streamlit.typing`.
- **`references/environment-setup.md`:** document installing and running the
  checker (`uv add --dev ty` / `uv run ty check`, or `mypy` as the fallback).
  Keep this next to the existing `pyproject.toml` / uv setup guidance.
- **`references/best-practices.md`:** a short example is enough if a concrete
  pattern helps (for example annotating an `UploadedFile` helper and checking it
  with `ty`). Do not create a new reference page unless authoring later needs
  more than a few paragraphs.
- **Routing:** only add a `SKILL.md` routing-table row if the environment-setup
  section grows enough that agents would otherwise miss it. The quick-reference
  bullet plus environment-setup is the intended default.

Do not recommend pyright/Pylance as the primary checker in this skill. Streamlit
invests in `ty` and `mypy`; the skill should match that.

After the skill change, keep `lib/streamlit/.agents/skills/AGENTS.md` in mind:
no version stamps, keep routing in sync, and prefer concise guidance.

## Public API typing improvements

These are signature and export changes, not just more `assert_type` files. They
target patterns app authors hit constantly. Add typing tests for each change.

### Completed corrections

- **`st.query_params` writes** (#17419). Item and attribute assignment were
  `Any`. They are now `str | Iterable[str]`, matching `QueryParamValue` and
  `st.switch_page`. `update()` keyword values accept repeated-key iterables
  on every overload, including when a positional mapping is also passed.
  Runtime still stringifies non-dict values.
- **`st.secrets` writes** (#17460). Assignment and deletion type-check as
  errors. Runtime already raised `TypeError`. Reads stay `Any`. Loader
  attributes remain settable at runtime; ty suppressions mark those writes.
- **`st.session_state` iteration** (#17466). `__iter__` was `Iterator[Any]`.
  Stored keys are strings, so iteration now infers `str`. `keys()`,
  `items()`, and `popitem()` stay `str | int` because lookup accepts integer
  widget keys. Values stay `Any`.
- **Unknown container methods** (#17475). `DeltaGenerator.__getattr__` was
  visible to type checkers, so a missing method type-checked as `NoReturn`.
  It is assigned only at runtime. Unknown methods on `st.sidebar` and other
  containers are type errors. Runtime still raises `StreamlitAPIException`.
- **`st.columns` literal counts** (#17498). Integer literals 1 through 6
  return a fixed-length tuple. An `int` the checker does not treat as one of
  those literals, an integer outside that range, and a sequence of widths
  stay `list[DeltaGenerator]`. Runtime still
  returns a list. The implementation annotation is `Sequence[DeltaGenerator]`
  so it is a supertype of every overload. A known-length width spec such as
  `(1, 2)` is still a list.
- **`st.components`** (#17501). v2 mount keys are `str | int | None`,
  matching `to_key`. `declare_component` requires a path or a url.
  Positional v1 component calls are type errors. Runtime behavior is
  unchanged. A `str | None` path still type-checks; literal `path=None`
  with no url matches that overload and still raises at runtime.

### A public container Protocol (not `DeltaGenerator`)

Helpers that take a container today import the internal implementation type:

```python
from streamlit.delta_generator import DeltaGenerator


def render_filters(container: DeltaGenerator) -> None:
    container.selectbox("Region", ["US", "EU"])
```

The public-typing spec excluded `DeltaGenerator` from `streamlit.typing` because
it is an implementation object, not a stable semantic value
([`#7801`](https://github.com/streamlit/streamlit/issues/7801)). Do **not**
re-export `DeltaGenerator`. Export a structural Protocol instead, for example
`StreamlitContainer`, that describes the public element methods shared by `st`,
`st.sidebar`, `st.bottom`, columns, expanders, and other containers.

That Protocol should live in `streamlit.typing` and be usable as a parameter
annotation without coupling app code to `delta_generator.py`. Concrete container
handles (`ExpanderContainer`, `StatusContainer`, and similar) can remain
implementation types; the Protocol is the public name for "something I can call
`st.*` methods on."

Add typing tests that pass `st`, `st.sidebar`, a column, and an expander into a
function annotated with the Protocol.

### Known attributes on `st.user` and `st.context` — **mostly shipped** ([#16710](https://github.com/streamlit/streamlit/pull/16710))

**`st.user`:** `is_logged_in: bool` and `tokens: TokensProxy` are declared for
both attribute and bracket access. `TokensProxy` documents `id` and `access`
(`str`). Provider-specific OIDC claims (`email`, `name`, `picture`, …) still
use the open `__getattr__` / mapping value type
(`str | bool | TokensProxy | None`). Optional follow-up: declare the common
documented claims as explicit optional properties; keep `__getattr__` for
provider-specific claims Streamlit does not guarantee.

**`st.context`:** every public property is in `context_types.py` for both
notations. Key notation is a runtime feature, not types-only. Types:

| Attribute | Type (attribute and `st.context["…"]`) |
|---|---|
| `headers` | `StreamlitHeaders` (`Mapping[str, str]`, plus `get_all`) |
| `cookies` | `StreamlitCookies` (`Mapping[str, str]`) |
| `theme` | `StreamlitTheme` with `type: Literal["dark", "light"]` or `None` |
| `timezone` | `str` or `None` |
| `timezone_offset` | `int` or `None` |
| `locale` | `str` or `None` |
| `url` | `str` or `None` |
| `ip_address` | `str` or `None` |
| `is_embedded` | `bool` or `None` |

`st.context` is not a `Mapping`. Membership checks the public-property
allowlist without reading values. A dynamic (non-literal) key infers the
union of all property types.

Do not put `StreamlitHeaders` / `StreamlitCookies` / `UserInfoProxy` into
`streamlit.typing` unless they meet the existing inclusion rule.

## Public API coverage gaps

Inventory of the public `st` namespace versus `lib/tests/streamlit/typing/`.

### Top-level commands with no typing tests (0)

Every top-level `st` command has a typing test. `st.logout` is covered in
`auth_types.py` (#17343). `st.Page` is covered in `navigation_types.py`.
`st.App` is covered in `app_types.py`. `st.logo` is covered in `logo_types.py`.
`st.connection` is covered in `connection_types.py`. `st.get_option` and
`st.set_option` are covered in `config_option_types.py`. `st.set_option` tests
call `set_user_option` (the public command). The internal `config.set_option`
`where_defined` argument is not part of that signature. `st.login` is covered
in `auth_types.py`.

### Top-level objects

| Object | Status |
|---|---|
| `st.bottom` | Covered (`bottom_types.py`) |
| `st.context` | Covered (`context_types.py`) — every public property, both notations, after #16710 |
| `st.query_params` | Covered (`query_params_types.py`) — writes are strings or iterables of strings; runtime still stringifies non-dict values (#17419) |
| `st.secrets` | Covered (`secrets_types.py`) — reads stay `Any`; assignment and deletion are type errors (#17460) |
| `st.session_state` | Covered (`session_state_types.py`) — iteration yields `str`; `keys()` / `items()` / `popitem()` stay `str \| int` so integer widget keys type-check (#17466) |
| `st.sidebar` | Covered (`sidebar_types.py`) — `DeltaGenerator`; unknown methods such as `echo` are type errors (#17475) |
| `st.user` | Covered (`user_types.py`) — `is_logged_in`, `tokens` / `id` / `access`. OIDC claims still the general mapping type |

These objects are module-level attributes rather than mixin methods, so tests
may `import streamlit as st` the way `bottom_types.py` already does.

### `st.column_config` helpers

Every helper is covered in `column_config_types.py` (#17497), including a
call through `st.column_config` for each name. `ButtonColumn`'s detailed
cases stay in `button_column_types.py` until a follow-up moves them into
`column_config_types.py`.

### Public namespaces

| Namespace | Status |
|---|---|
| `st.typing` | Covered (`typing_namespace_types.py` plus pytest `typing_test.py`) |
| `st.column_config` | Helpers and the namespace are covered (`column_config_types.py`, #17497). `ButtonColumn` details stay in `button_column_types.py` |
| `st.components` | Covered (`components_types.py`, #17501). v2 keys are `str \| int \| None`. `declare_component` requires a path or a url. Deprecated `html` / `iframe` stay on the old pixel-size signatures |

## Optional follow-ups from the landed PRs

Not required to finish the coverage / skill / signature work above:

- **`st.App` exception-handler return type:** `Callable[[Any, Any], Any]` does
  not require an HTTP response. Tighten without reintroducing subclass-`exc`
  rejection.
- **`st.user` OIDC claims:** `email` / `name` / `picture` (and similar
  documented claims) still infer `str | bool | TokensProxy | None`. Explicit
  optional properties would match `is_logged_in` / `tokens`.
- **`st.feedback`:** same `Literal`-discriminated overload shape as pills /
  segmented control; #16633 did not add non-literal / invalid-combination
  coverage.
- **ty `type-assertion-failure` ignores:** several existing tests (selectbox
  empty options, pills/chat_input non-literal discriminators, and others) pin
  what ty infers today. Remove each suppression when ty catches up.
- **Root `AGENTS.md`:** the testing-strategy bullet still mentions only mypy.
  Update it only if we want the top-level testing note to mention ty as well.
- **`st.session_state.get`:** ty types the inherited `Mapping.get` key as
  `object`, so `get(None)` is not a ty error. mypy rejects it.
- **`st.columns` width specs:** a known-length tuple or list such as
  `(1, 2)` or `[0.7, 0.3]` is still `list[DeltaGenerator]`. Integer literals
  1 through 6 are tuples (#17498).

## Suggested order of work

1. ~~**Turn on `ty` for the existing typing tests** and clear any new diagnostics.~~
   Done in #16669.
2. ~~**Fill the remaining missing top-level commands.**~~ Done.
   `st.login` is covered in `auth_types.py` (#17327). `st.logout` is covered
   in `auth_types.py` (#17343). Top-level objects are covered; see item 3.
3. ~~**Finish `st.context`**~~ and `st.user` — done in #16710.
   `st.query_params` is covered (`query_params_types.py`, #17419).
   `st.secrets` is covered (`secrets_types.py`, #17460).
   `st.session_state` is covered (`session_state_types.py`, #17466).
   `st.sidebar` is covered (`sidebar_types.py`, #17475).
   Top-level objects are covered.
4. ~~**Add `st.column_config` helper tests.**~~ Done in #17497
   (`column_config_types.py`), except `ButtonColumn`, which stays in
   `button_column_types.py` until a follow-up moves it into
   `column_config_types.py`.
5. ~~**Add `st.components` typing tests.**~~ Done in #17501
   (`components_types.py`): `st.components.v2.component`,
   `st.components.v1.declare_component`, and the deprecated `html` /
   `iframe` wrappers.
6. **Finish the embedded `developing-with-streamlit` type-check guidance.**
   #17478 added the `SKILL.md` step that tells agents to type-check with
   `ty` (preferred) or `mypy`. Still open: a quick-reference bullet,
   `references/environment-setup.md`, and a short `references/best-practices.md`
   example.
7. ~~**Literal overloads for `st.columns`.**~~ Done in #17498
   (`columns_types.py`). A known-length width spec such as `(1, 2)` is still
   a list. A public container Protocol in `streamlit.typing` is still open.
   Declared attributes on `st.user` / `st.context` shipped in #16710.

New tests should follow the existing files (`radio_types.py`, `button_types.py`,
`dialog_types.py`, `app_types.py`) rather than inventing a second style.
