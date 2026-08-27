# Typing improvements

A snapshot of remaining work to make Streamlit's public-API typing tests complete,
run them under both type checkers, tighten a few high-leverage public signatures,
and teach the shipped agent skill to type-check Streamlit apps. Taken on
2026-08-27 against the public `st` namespace (top-level commands, objects,
`st.column_config` helpers, and public namespaces) compared with the files in
`lib/tests/streamlit/typing/`.

This is a follow-up to first-party `ty` checking landing in
[PR #16352](https://github.com/streamlit/streamlit/pull/16352)
(tech-debt item [TD-001](https://github.com/streamlit/streamlit/wiki/2026-08-03-tech-debt-tasks)).
That change type-checks `lib/streamlit`, `e2e_playwright`, and `scripts`. It does
**not** type-check the public-API typing tests, and the embedded
`developing-with-streamlit` skill does not yet tell agents to run a type checker
on apps they implement.

## Goals

1. **Enable `ty` on the typing tests** so `make python-types` checks
   `lib/tests/streamlit/typing/` with both `ty` and `mypy`.
2. **Close public-API coverage gaps** by adding `assert_type` tests for every
   remaining top-level command, then for the remaining objects, column-config
   helpers, and namespaces.
3. **Extend the embedded skills** so agents implementing Streamlit apps
   type-check with **`ty` (preferred)** or **`mypy`**.
4. **Tighten a few high-leverage public signatures:** literal overloads for
   `st.columns`, a public container Protocol (not `DeltaGenerator`), and
   declared attributes on `st.user` and `st.context`.

## How typing tests work today

Files in `lib/tests/streamlit/typing/` are **not pytest tests**. They are never
executed at runtime. `mypy` (and, after the change below, `ty`) type-check them
so overloads, TypeVars, and return types stay correct.

Conventions (also in `lib/streamlit/AGENTS.md`):

- `from __future__ import annotations` at the top.
- All assertions and imports inside `if TYPE_CHECKING:`.
- No `def test_*()` functions and, except for a few module-level objects, no
  `import streamlit as st`.
- Import mixin methods directly, for example `LayoutsMixin().expander`.
- Use `assert_type(...)` from `typing_extensions`.
- For dict-like return values backed by `AttributeDictionary` /
  `ReadOnlyAttributeDictionary`, assert both attribute and bracket access.

A command counts as covered only when a typing-test file exercises that API as
the subject (mixin method, decorator, or top-level function). A nested call such
as `placeholder.empty()` in `skeleton_types.py` does **not** cover `st.empty`.
A parameter named `help` does **not** cover `st.help`.

Existing tests live next to similar commands when they share a mixin:
`heading_types.py` covers `title` / `header` / `subheader`;
`alert_types.py` covers `error` / `warning` / `info` / `success`;
`button_types.py` covers `button` / `download_button` / `link_button` /
`page_link` / `form_submit_button`;
`vega_charts_types.py` covers the Vega chart family;
`checkbox_types.py` covers `checkbox` and `toggle`.

## Enable `ty` on the typing tests

`mypy` already includes this directory. `ty` does not.

Current root `pyproject.toml`:

```toml
[tool.mypy]
files = [
  "lib/streamlit/",
  "lib/tests/streamlit/typing/",
  "scripts/",
  "e2e_playwright/",
]

[[tool.mypy.overrides]]
module = "tests.*"
ignore_errors = true

[[tool.mypy.overrides]]
module = "tests.streamlit.typing.*"
ignore_errors = false

[tool.ty.src]
include = ["lib/streamlit", "e2e_playwright", "scripts"]
```

`make python-types` runs `uv run ty check` then `uv run mypy`. Because
`[tool.ty.src] include` omits `lib/tests/streamlit/typing`, `ty` never sees
those files. `lib/tests/streamlit/typing/README.md` currently says the tests are
checked by mypy **and** ty; that is not true until this change lands.
`lib/streamlit/AGENTS.md` is accurate today ("checked by mypy only").

### Desired change

Add the typing-test directory to ty's include list:

```toml
[tool.ty.src]
include = [
  "lib/streamlit",
  "lib/tests/streamlit/typing",
  "e2e_playwright",
  "scripts",
]
```

Keep `[tool.ty.environment] root = ["./lib"]`. That root exists so
`lib/streamlit/typing.py` does not shadow the stdlib `typing` module
([astral-sh/ty#2443](https://github.com/astral-sh/ty/issues/2443)). The test
package then resolves as `tests.streamlit.typing.*`, which matches mypy.

After enabling ty:

- Fix any new ty diagnostics in the existing typing tests (prefer real
  annotation fixes; use `# ty: ignore[...]` only when checker-specific).
- Update `lib/streamlit/AGENTS.md`, `.github/instructions/python_lib.instructions.md`,
  and the root `AGENTS.md` typing-test bullets so they say both mypy and ty
  check these files.
- Keep the README claim in sync.

Do not include the rest of `lib/tests/` in ty. Unit tests stay mypy-ignored
(`module = "tests.*"` / `ignore_errors = true`) except for this directory.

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

### Literal overloads for `st.columns`

`LayoutsMixin.columns` is typed as returning `list[DeltaGenerator]` for every
`spec`. Unpacking the usual integer form is therefore untyped as a fixed-length
tuple:

```python
left, right = st.columns(2)  # list[DeltaGenerator], not a 2-tuple
```

Add `@overload`s for small integer literals (at least `Literal[1]` through
`Literal[6]`) so unpacking gets a tuple of that length. Keep the existing
`list[DeltaGenerator]` (or a sequence of unknown length) for a non-literal `int`
and for an iterable width spec such as `[0.7, 0.3]`.

Optional follow-up: overloads for a tuple/list `spec` of known length
(`tuple[int, int]` → two columns). The integer-literal overloads are the
high-value part.

Put the new cases in `columns_types.py`.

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

### Known attributes on `st.user` and `st.context`

**`st.user`:** `UserInfoProxy.__getattr__` is typed as
`str | bool | TokensProxy | None`, so `st.user.is_logged_in` is not `bool` and
`st.user.email` is not `str | None`. Declare the stable fields as properties
(or equivalent overloads) so the documented attributes type-check without
casts: at least `is_logged_in: bool` and `tokens: TokensProxy`. For OIDC claims
that are commonly used and documented (`email`, `name`, `picture`, and similar),
prefer explicit optional properties over an open `__getattr__`. Keep
`__getattr__` for provider-specific claims that Streamlit does not guarantee.

**`st.context`:** `context_types.py` only asserts `theme.type`. The other public
properties already have return annotations on `ContextProxy`; expose them in
typing tests and tighten anything that is still too wide:

| Attribute | Expected type |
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

Do not put `StreamlitHeaders` / `StreamlitCookies` / `UserInfoProxy` into
`streamlit.typing` unless they meet the existing inclusion rule. The goal here
is that `st.user.is_logged_in` and `st.context.timezone` infer useful types
when accessed from the public objects.

Add `user_types.py` and expand `context_types.py`. These objects are
module-level, so tests may `import streamlit as st` the way `bottom_types.py`
does.

## Public API coverage gaps

Inventory of the public `st` namespace versus `lib/tests/streamlit/typing/`.

### Top-level commands with no typing tests (22)

These are the highest-priority gaps. Each should get a dedicated `*_types.py`
file, or be added to an existing file when the command lives on the same mixin.

**Display / layout (same mixin as existing tests where noted)**

| Command | Suggested home | Notes |
|---|---|---|
| `st.badge` | `markdown_types.py` | `MarkdownMixin`; that file currently tests only `st.markdown` |
| `st.caption` | `markdown_types.py` | same mixin |
| `st.latex` | `markdown_types.py` | same mixin |
| `st.divider` | `markdown_types.py` | same mixin |
| `st.chat_message` | `chat_input_types.py` or `chat_message_types.py` | `ChatMixin`; that file currently tests only `st.chat_input` |
| `st.empty` | `empty_types.py` | `EmptyMixin`; `placeholder.empty()` in `skeleton_types.py` does not count |
| `st.help` | `help_types.py` | `HelpMixin` |
| `st.spinner` | `spinner_types.py` | `SpinnerMixin`; context-manager return type matters |
| `st.echo` | `echo_types.py` | `streamlit.commands.echo` |
| `st.balloons` | `balloons_types.py` | `BalloonsMixin` |
| `st.snow` | `snow_types.py` | `SnowMixin` |

**Execution, config, auth, app**

| Command | Suggested home | Notes |
|---|---|---|
| `st.fragment` | `fragment_types.py` | decorator; preserve wrapped signature like `dialog_types.py` |
| `st.rerun` | `execution_control_types.py` | `streamlit.commands.execution_control` |
| `st.stop` | `execution_control_types.py` | `NoReturn` |
| `st.switch_page` | `execution_control_types.py` | same module |
| `st.connection` | `connection_types.py` | overloads in `connection_factory` |
| `st.get_option` | `config_option_types.py` | |
| `st.set_option` | `config_option_types.py` | |
| `st.login` | `auth_types.py` | `streamlit.user_info` |
| `st.logout` | `auth_types.py` | |
| `st.logo` | `logo_types.py` | `streamlit.commands.logo` |
| `st.App` | `app_types.py` | ASGI entry point; not a DeltaGenerator mixin |

`st.Page` is already covered in `navigation_types.py`.

### Top-level objects

| Object | Status |
|---|---|
| `st.bottom` | Covered (`bottom_types.py`) |
| `st.context` | Partial: `context_types.py` only asserts `theme.type` |
| `st.query_params` | Not covered |
| `st.secrets` | Not covered |
| `st.session_state` | Not covered |
| `st.sidebar` | Not covered |
| `st.user` | Not covered |

For `st.context`, remaining attributes from the public API include `headers`,
`cookies`, `timezone`, `timezone_offset`, `locale`, `url`, `ip_address`, and
`is_embedded`.

These objects are module-level attributes rather than mixin methods, so tests
may `import streamlit as st` the way `bottom_types.py` already does.

### `st.column_config` helpers

Only `st.column_config.ButtonColumn` is covered (`button_column_types.py`).
The other 19 helpers have no typing tests:

- `AreaChartColumn`
- `AudioColumn`
- `BarChartColumn`
- `CheckboxColumn`
- `Column`
- `DateColumn`
- `DatetimeColumn`
- `ImageColumn`
- `JsonColumn`
- `LineChartColumn`
- `LinkColumn`
- `ListColumn`
- `MarkdownColumn`
- `MultiselectColumn`
- `NumberColumn`
- `ProgressColumn`
- `SelectboxColumn`
- `TextColumn`
- `TimeColumn`
- `VideoColumn`

### Public namespaces

| Namespace | Status |
|---|---|
| `st.typing` | Covered (`typing_namespace_types.py` plus pytest `typing_test.py`) |
| `st.column_config` | Namespace itself untested; helpers mostly untested (see above) |
| `st.components` | Not covered, including `st.components.v2.component()` |

## Suggested order of work

1. **Turn on `ty` for the existing typing tests** and clear any new diagnostics.
   This locks in a second checker before adding more files.
2. **Fill the 22 missing top-level commands**, grouping by mixin where that
   matches existing files (`MarkdownMixin`, `ChatMixin`, execution-control,
   auth).
3. **Finish `st.context`**, then add tests for the other top-level objects.
4. **Add `st.column_config` helper tests**, using `button_column_types.py` as
   the pattern (including key-dependent overloads where they exist).
5. **Add `st.components.v2.component` typing tests** if that API is still
   considered public and stable enough to pin.
6. **Update the embedded `developing-with-streamlit` skill** so app-building
   agents type-check with `ty` (preferred) or `mypy`. This can ship in parallel
   with the coverage work; it does not need to wait for every command to have
   typing tests.
7. **Literal overloads for `st.columns`**, a public container Protocol in
   `streamlit.typing`, and declared attributes on `st.user` / `st.context`.
   These can land as their own PRs; each should include typing tests.

New tests should follow the existing files (`radio_types.py`, `button_types.py`,
`dialog_types.py`) rather than inventing a second style.
