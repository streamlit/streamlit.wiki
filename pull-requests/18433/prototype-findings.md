# Typed Session State: prototype findings

A throwaway prototype of `st.session_state.bind(cls)` was used to check the behavior the
[product spec](https://github.com/streamlit/streamlit/blob/docs/typed-session-state-spec/specs/2026-12-18-typed-session-state/product-spec.md)
describes. It was run against Streamlit `develop` (2026-12-18) with AppTest. It is a
standalone function, not a patch to `SessionStateProxy`, and it doesn't include the
proposed read-only-widget rule.

## Prototype

```python
import copy
import dataclasses
import weakref
from typing import Any, TypeVar

import streamlit as st

_T = TypeVar("_T")
_VIEW_CLASSES: weakref.WeakKeyDictionary[type, type] = weakref.WeakKeyDictionary()


def _default_of(cls: type, f: dataclasses.Field[Any]) -> Any:
    if f.default is not dataclasses.MISSING:
        return copy.deepcopy(f.default)
    if f.default_factory is not dataclasses.MISSING:
        return f.default_factory()
    raise TypeError(f"Field {f.name!r} of {cls.__name__} needs a default")


def _field_property(cls: type, f: dataclasses.Field[Any]) -> property:
    name = f.name

    def fget(self: Any) -> Any:
        try:
            return st.session_state[name]
        except KeyError:
            value = _default_of(cls, f)
            st.session_state[name] = value
            return value

    def fset(self: Any, value: Any) -> None:
        if type(self).__dataclass_params__.frozen:
            raise dataclasses.FrozenInstanceError(f"cannot assign to field {name!r}")
        st.session_state[name] = value

    def fdel(self: Any) -> None:
        st.session_state.pop(name, None)

    return property(fget, fset, fdel)


def _reject_undeclared(self: Any, name: str, value: Any) -> None:
    descriptor = getattr(type(self), name, None)
    if isinstance(descriptor, property) and descriptor.fset is not None:
        descriptor.fset(self, value)
        return
    raise AttributeError(
        f"{type(self).__qualname__} has no field {name!r}; declare it in the class"
    )


def _view_class(cls: type) -> type:
    view = _VIEW_CLASSES.get(cls)
    if view is None:
        namespace: dict[str, Any] = {
            f.name: _field_property(cls, f) for f in dataclasses.fields(cls)
        }
        namespace["__qualname__"] = cls.__qualname__
        namespace["__module__"] = cls.__module__
        namespace["__setattr__"] = _reject_undeclared
        view = type(cls.__name__, (cls,), namespace)
        _VIEW_CLASSES[cls] = view
    return view


def bind(cls: type[_T]) -> _T:
    if not (isinstance(cls, type) and dataclasses.is_dataclass(cls)):
        raise TypeError("bind() takes a dataclass type")
    for f in dataclasses.fields(cls):
        if f.name not in st.session_state:
            st.session_state[f.name] = _default_of(cls, f)
    return object.__new__(_view_class(cls))
```

Most scenarios used a shared module (imported once per process, like a helper module in
a real app):

```python
@dataclass
class AppState:
    count: int = 0
    volume: int = 50
    theme: Literal["light", "dark"] = "light"
    messages: list[str] = field(default_factory=list)
    basket: Basket = Basket()  # Hashable mutable default: allowed by dataclasses.

    def increment(self) -> None:
        self.count += 1

    @property
    def doubled(self) -> int:
        return self.count * 2
```

## Results

| # | Scenario | Result |
| --- | --- | --- |
| 1 | `bind`, `st.slider(key="volume")`, `st.button(on_click=state.increment)` | Slider starts at the field default (50). A click and a slider change give `count=1 doubled=2 volume=70`. `isinstance(state, AppState)` is `True`, and the dataclass `repr` shows the live values. `at.session_state["count"]` is `1`. |
| 2 | Two AppTest sessions; session 1 appends to `state.basket.items` and `state.messages` | Session 2 sees empty values. Without the deep copy, `basket` (a plain class instance that `dataclasses` accepts as a default) would be one object shared by every session. |
| 3 | Field `go` plus `st.button(key="go")` | Run 1 raises `StreamlitValueAssignmentNotAllowedError`; run 2 works. This is the same as `setdefault` before a button today, and is why the spec makes read-only widgets discard a seeded default. |
| 4 | `st.slider(key="volume", bind="query-params")` with `?volume=80` | The field reads `80`: the URL wins over the field default on initial load. |
| 5 | `state.count = 5; del state.count`, then `state.typo = 1` | `count` reads `0` again. Assigning `typo` raises `AttributeError`. |
| 6 | `st.slider(value=30, key="volume")` with field default 50 | The slider shows 50: the seeded value wins, as with `setdefault`, and the existing duplicate-default warning applies. |
| 7 | Text input bound to a field, hidden for two runs, then shown again | It reverts to the field default. `setdefault` gives the identical result. With `persist_state="session"` on the widget, the user's value is kept. |

Typing was checked with mypy and ty using `def bind(self, cls: type[T], /) -> T` on a
`MutableMapping` subclass. Both infer the handle as `AppState` and flag `state.theme = "blue"`
(invalid `Literal`), `state.count = "x"`, and `state.missing`, with no plugin.

`dataclasses` (Python 3.11+) already rejects a `pd.DataFrame` default as unhashable.
Instances of ordinary classes are hashable by identity and still pass, which is why the spec
deep-copies plain defaults per session.
