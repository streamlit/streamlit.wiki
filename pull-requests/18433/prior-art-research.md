# Typed Session State: prior-art research

This is background for the Typed Session State product spec, collected 2026-12-18. Each fact
was checked against docs, source, or a local mypy 2.4.1 / ty 1.4.0 run unless it is marked
unverified.

## Streamlit community packages and patterns

All three packages are small (1–2 GitHub stars, 27–85 downloads per month).

- **[st-page-state](https://github.com/ju-sants/st-page-state)**
  - Declare a class and read it at class level: `class FilterState(PageState): status: str = StateVar(default="pending", url_key="status")`, then `FilterState.status`.
  - A metaclass stores values under `st.session_state["_st_page_state"][cls.__name__][field]` and initializes them lazily.
  - Widgets bind through `**FilterState.bind("status")`, which supplies `key` and `on_change`.
  - Also offers URL sync, `.reset()`, `.dump()`, and an optional Redis backend.
- **[streamlit-state-model](https://github.com/trenton-ftw/streamlit-state-model)**
  - `class Session(ssm.StateModel): favorite_number: int = 0`.
  - Construct `Session(mode="build")` on the entry page and `Session()` (lazy) on other pages.
  - Values live under `st.session_state["_state_model"][class][attr]`.
  - Widgets use a separate `"_" + attr` key with sync helpers.
- **[streamlit-meta-state](https://github.com/igormicadei/streamlit-meta-state)**: a metaclass turns annotated attributes into `SessionVar` descriptors. Widgets bind with `key=obj.name.key`.
- **Hand-written patterns.**
  - A generic `SessionKey[T]` wrapper with `.value`, `.init()`, and `.key`.
  - A Pydantic model kept in session state and re-synced in callbacks ([#9325 comment](https://github.com/streamlit/streamlit/issues/9325)).
  - Editor-only annotations that don't work across files ([forum](https://discuss.streamlit.io/t/best-practices-on-session-state-variables-pydantic-type-highlight-and-auto-complete/44210)).
- **Before `st.session_state` (pre-0.84).**
  - The original [SessionState gist](https://gist.github.com/tvst/036da038ab3e999a64497f42de966a92): `SessionState.get(user_name="", favorite_color="black")` applies its kwargs only on the first call per session.
  - A [2019 forum variant](https://discuss.streamlit.io/t/alternative-implementation-of-session-state/799): `get_state(setup_func: Callable[..., T], **kw) -> T`, which returns a dataclass.

The common thread: values nested under one hidden key, so widgets need sync helpers.

## Other frameworks

- **[Mesop](https://mesop-dev.github.io/mesop/guides/state-management/)**
  - Unmaintained since 2026-09-30.
  - API: `@me.stateclass class State: clicks: int`, then `me.state(State).clicks += 1`.
  - Typing: `stateclass(cls: type[T]) -> type[T]` without `dataclass_transform`, plus `state(cls: type[T]) -> T`.
  - Missing defaults are filled from the type (`int`→0, `str`→"", `list`→empty list).
  - Unhashable defaults raise. The docs warn that a hashable custom-object default is shared across sessions.
  - Instances are created eagerly per session and keyed by class object.
  - State is serialized to JSON and sent to the client on every round trip ("State is visible to the client").
- **[Reflex](https://reflex.dev/docs/state/overview/)**
  - API: `class S(rx.State): index: int = 0` with `@rx.event` methods.
  - One instance per user, created by the framework.
  - Typing: the metaclass uses `dataclass_transform(kw_only_default=True, field_specifiers=(field,))`.
  - Mutable defaults are copied per instance. Vars must be JSON-serializable.
- **[Solara](https://solara.dev/documentation/api/utilities/reactive)**: `counter = solara.reactive(0)` gives a `Reactive[T]`, read through `.value` and `.set()`. It is declared at module level and holds one value per session.
- **[NiceGUI](https://nicegui.io/documentation/storage)**
  - `app.storage.user` is an untyped dict.
  - `user`, `general`, and `browser` storage must be JSON-serializable; `client` and `tab` storage can hold any object.
  - `@binding.bindable_dataclass` uses `@dataclass_transform()`.
- **[Panel / param](https://param.holoviz.org/user_guide/Typing.html)**
  - Per-session state lives in script variables, because the script runs once per session.
  - `param.Model`, added in param 2.4, uses `dataclass_transform`; mypy needs a plugin.
- **[Taipy](https://docs.taipy.io/en/latest/userman/gui/binding/)**: `state.x` in callbacks, typed `Any`. Mutating a list requires `state.refresh("x")`.
- **[Gradio](https://www.gradio.app/guides/state-in-blocks)**: `gr.State([])` is passed as an event input and output, and values must be deepcopy-able. `gr.BrowserState` stores values in localStorage.
- **[Marimo](https://docs.marimo.io/api/state/)**: `get, set = mo.state(0)` is typed. The docs say most apps shouldn't need it.
- **[Shiny for Python](https://shiny.posit.co/py/api/core/reactive.value.html)**: `reactive.value(0)` with `.get()` and `.set()`. In-place mutation goes unnoticed, so the docs recommend copying.
- **[Dash](https://dash.plotly.com/dash-core-components/store)**: `dcc.Store` holds JSON in the browser (memory, local, or session storage).

## Typing facts

- `def get(cls: type[T]) -> T` gives full instance typing in mypy and ty.
  - mypy rejects abstract classes and Protocols as the argument (`type-abstract`).
  - Annotation-only fields with no default type-check as present.
- [PEP 681](https://peps.python.org/pep-0681/) (`dataclass_transform`) is only needed to type a synthesized constructor. `bind` never calls one.
- `TypedDict` can't type a mapping that isn't a `dict`, and `cast` is the only route.
  - PEP 728 and PEP 764 don't change this.
  - [PEP 705](https://peps.python.org/pep-0705/) shelved a `TypedMapping` protocol.
- Since Python 3.11, `dataclasses` rejects any unhashable default, not only `list`, `dict`, and `set`. Instances of ordinary classes still pass.

## Related Streamlit discussions

- [#8180](https://github.com/streamlit/streamlit/issues/8180): user-defined class identity isn't preserved across reruns, so `isinstance` on stored instances of script-defined classes fails. See also the [custom classes docs](https://docs.streamlit.io/develop/concepts/design/custom-classes).
- [#4815](https://github.com/streamlit/streamlit/issues/4815): maintainers confirmed that `st.session_state.get(key, default)` works.
- [#9325](https://github.com/streamlit/streamlit/issues/9325): `st.bind()` for query params, which product said needed more API decisions. Widget `bind="query-params"` came out of that work.
