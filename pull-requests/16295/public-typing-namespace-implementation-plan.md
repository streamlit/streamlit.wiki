# Implementation plan: public `streamlit.typing` namespace

Spec: `specs/2026-07-21-public-typing/product-spec.md`
Related issue: [#7801](https://github.com/streamlit/streamlit/issues/7801) · prior PR [#9048](https://github.com/streamlit/streamlit/pull/9048)

This is a research/planning document only. No code has been changed.

---

## 1. Summary of feature requirements

Add a curated, documented public namespace `streamlit.typing` (also reachable as
`st.typing`) that re-exports 7 Streamlit-owned types users need for annotations.

Hard requirements from the spec:

1. `lib/streamlit/typing.py` is a **regular runtime module** (not a `.pyi` stub), with
   explicit re-exports and an explicit `__all__`.
2. Re-exports must **preserve object identity** — no wrapper subclasses. The public
   name must be the *same object* as the current internal definition
   (`st.typing.UploadedFile is streamlit.runtime.uploaded_file_manager.UploadedFile`).
3. Bind the module to `typing` in `lib/streamlit/__init__.py` so `st.typing` works and
   `st.typing is streamlit.typing`, mirroring exactly how `st.column_config` is wired.
4. Initial `__all__` (7 names): `UploadedFile`, `ChatInputValue`, `DataframeState`,
   `PlotlyState`, `VegaLiteState`, `PydeckState`, `ButtonColumnClickState`.
5. Do **not** export inner selection schemas (`DataframeSelectionState`,
   `PlotlySelectionState`, `PydeckSelectionState`) or any deferred/excluded candidates.
6. Importing `streamlit.typing` must **not** import any third-party package beyond what
   a bare `import streamlit` already imports (no plotly/altair/pydeck/pandas/pyarrow
   triggered by the new module).
7. No existing import path or runtime API changes (purely additive).

---

## 2. The 7 exports — exact, verified locations

Every class below is defined in a module that is **already imported by a bare
`import streamlit`** (verified in §6), and every heavy third-party import in those
modules is guarded behind `TYPE_CHECKING`.

| Export | Defining module (import path) | Definition | Base class |
|---|---|---|---|
| `UploadedFile` | `streamlit.runtime.uploaded_file_manager` | `lib/streamlit/runtime/uploaded_file_manager.py:61` | `io.BytesIO` |
| `ChatInputValue` | `streamlit.elements.widgets.chat` | `lib/streamlit/elements/widgets/chat.py:97` | `@dataclass`, `MutableMapping[str, _ChatInputValueItem]` |
| `DataframeState` | `streamlit.elements.arrow` | `lib/streamlit/elements/arrow.py:245` | `ReadOnlyAttributeDictionary` |
| `PlotlyState` | `streamlit.elements.plotly_chart` | `lib/streamlit/elements/plotly_chart.py:195` | `AttributeDictionary` |
| `VegaLiteState` | `streamlit.elements.vega_charts` | `lib/streamlit/elements/vega_charts.py:87` | `AttributeDictionary` |
| `PydeckState` | `streamlit.elements.deck_gl_json_chart` | `lib/streamlit/elements/deck_gl_json_chart.py:235` | `AttributeDictionary` |
| `ButtonColumnClickState` | `streamlit.elements.lib.column_config_utils` | `lib/streamlit/elements/lib/column_config_utils.py:444` | `ReadOnlyAttributeDictionary` |

Excluded nested schemas (do NOT export):
- `DataframeSelectionState` — `lib/streamlit/elements/arrow.py:119`
- `PlotlySelectionState` — `lib/streamlit/elements/plotly_chart.py:89`
- `PydeckSelectionState` — `lib/streamlit/elements/deck_gl_json_chart.py:114`

`AttributeDictionary`/`ReadOnlyAttributeDictionary` are defined in
`lib/streamlit/util.py:89` and `:123` (both subclass `dict[Any, Any]`), so the state
classes are dict subclasses that can be constructed from a dict for tests.

---

## 3. Exact content sketch for `lib/streamlit/typing.py`

Follow the established curated-re-export style of `lib/streamlit/column_config.py` and
`lib/streamlit/connections/__init__.py`: plain `from … import …` statements plus an
explicit, alphabetically sorted `__all__`. Names listed in `__all__` are treated as
re-exports, so **ruff does not raise F401** and **mypy `no_implicit_reexport = true`
is satisfied** (both verified against the existing precedent modules). Direct imports
preserve object identity (importing a class binds the same object).

Notes verified during research:
- `A005` (stdlib-module-shadowing) does **not** fire in this repo even though the file
  is literally named `typing.py`. Confirmed: `lib/streamlit/runtime/secrets.py` shadows
  stdlib `secrets` with no `noqa`, and `ruff check --select A005` passes on it. So **no
  `# noqa: A005` is needed**.
- Imports must be isort-ordered (rule `I001` is on via `select = ["ALL"]`); ordering
  below is by full module path.
- `__all__` must be sorted (rule `RUF022`, preview on); the order below is correct.
- The module is user-facing, so it needs a top-level docstring (repo convention).

```python
# Copyright (c) Streamlit Inc. (2018-2022) Snowflake Inc. (2022-2026)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Public Streamlit-owned types for annotating app and library code.

This namespace collects a curated set of stable, documented types produced by
Streamlit commands (or stored in Session State) that users may need to name in
function parameters, return annotations, and shared helpers. Import them from
``streamlit.typing`` (or ``st.typing``) instead of Streamlit's internal modules::

    import streamlit as st
    from streamlit.typing import UploadedFile

    def parse_upload(file: UploadedFile) -> dict[str, str]: ...

The re-exported objects are the same runtime classes returned by the corresponding
``st.*`` commands, so ``isinstance`` checks and attribute/item access behave normally.
Values are normally obtained from Streamlit commands rather than constructed directly.
"""

from __future__ import annotations

from streamlit.elements.arrow import DataframeState
from streamlit.elements.deck_gl_json_chart import PydeckState
from streamlit.elements.lib.column_config_utils import ButtonColumnClickState
from streamlit.elements.plotly_chart import PlotlyState
from streamlit.elements.vega_charts import VegaLiteState
from streamlit.elements.widgets.chat import ChatInputValue
from streamlit.runtime.uploaded_file_manager import UploadedFile

__all__ = [
    "ButtonColumnClickState",
    "ChatInputValue",
    "DataframeState",
    "PlotlyState",
    "PydeckState",
    "UploadedFile",
    "VegaLiteState",
]
```

**Style choice:** direct-import + `__all__` (matches `column_config.py` /
`connections/__init__.py`). The spec's `X = _X` alias form is an equally
identity-preserving alternative but is noisier and not the house style; use it only if
review prefers it. Run `make python-format` / `make python-lint`; if ruff reorders
`__all__` or the imports, accept its ordering.

---

## 4. Exact edit to `lib/streamlit/__init__.py` (mirror `column_config`)

Two one-line additions, placed immediately adjacent to the existing `column_config`
wiring. The file already has `# ruff: noqa: E402, A001` at the top (line 16), so the
late/among-code import is fine; binding the name `typing` does not collide with
anything (the file only uses `from typing import cast as _cast`, never a bare
`typing`).

**Edit A — the namespace import (currently line 149):**

Before:
```python
import streamlit.column_config as _column_config
```
After:
```python
import streamlit.column_config as _column_config
import streamlit.typing as _typing
```

**Edit B — the public binding in the "Namespaces" block (currently lines 294–295):**

Before:
```python
# Namespaces
column_config = _column_config
```
After:
```python
# Namespaces
column_config = _column_config
typing = _typing
```

This yields `st.typing is streamlit.typing` (same module object from `sys.modules`) and
`st.typing.UploadedFile is streamlit.typing.UploadedFile`.

**Circular-import safety:** By line 149 the DeltaGenerator singleton (line 95) is
already built, which transitively imports every element module `typing.py` depends on
(arrow, plotly_chart, vega_charts, deck_gl_json_chart, column_config_utils, chat,
uploaded_file_manager). The adjacent `column_config` import at line 149 already relies
on the same fact, so adding `streamlit.typing` here is safe.

---

## 5. Files to create / modify

**Create:**
- `lib/streamlit/typing.py` — the new re-export module (§3).
- `lib/tests/streamlit/typing_test.py` — new unit tests (§9). (No name clash with the
  existing `lib/tests/streamlit/typing/` package.)

**Modify:**
- `lib/streamlit/__init__.py` — two lines (§4).
- Typing tests switching internal imports to `streamlit.typing` (§7): the 9 files
  `file_uploader_types.py`, `camera_input_types.py`, `audio_input_types.py`,
  `chat_input_types.py`, `dataframe_types.py`, `plotly_chart_types.py`,
  `vega_charts_types.py`, `pydeck_chart_types.py`, `button_column_types.py`.

**No change required:**
- `lib/tests/streamlit/streamlit_test.py` — see §8 (module attributes are filtered out
  of the public-API assertions, so `st.typing` does not affect them).
- Packaging config — see §6 (regular `.py` modules are auto-included).

**Docs (external, likely a separate docs.streamlit.io PR; not gated by repo tests):**
- New `streamlit.typing` API-reference page listing the 7 `__all__` names grouped into
  values (`UploadedFile`, `ChatInputValue`, `ButtonColumnClickState`) and event states
  (`DataframeState`, `PlotlyState`, `VegaLiteState`, `PydeckState`), plus links from the
  affected command return-value docs.
- Optional: add `st.typing.*` rows to the in-repo skill doc
  `lib/streamlit/.agents/skills/developing-with-streamlit/references/api-reference.md`.
  Not required — `test_api_reference_doc_covers_public_api` only checks top-level
  `st.<name>` and `st.column_config.<name>` and skips module attributes.

**E2E:** Not applicable. This is a pure import/annotation surface with no
frontend/runtime behavior, so no Playwright test is warranted (the spec's testing list
contains no e2e item).

---

## 6. Heavy third-party dependency findings (verified empirically)

**Result: `streamlit.typing` introduces zero new third-party imports.**

Method: fresh interpreter, `import streamlit`, snapshot `sys.modules`, then import all
7 defining modules and diff.

Findings:
- All 7 defining modules are **already imported by a bare `import streamlit`**
  (uploaded_file_manager, chat, arrow, plotly_chart, vega_charts, deck_gl_json_chart,
  column_config_utils all `True`).
- Importing the 7 modules after `import streamlit` added **0** new non-`streamlit`
  top-level modules.
- Heavy libs status after a bare `import streamlit`: `altair=False`, `pydeck=False`,
  `matplotlib=False`, `pyarrow=False`, `pandas=False`, `numpy=False`. `plotly=True`,
  but that is **pre-existing and unrelated to this feature**: `plotly_chart.py:66`
  calls `configure_streamlit_plotly_theme()`, which imports `plotly.graph_objects` /
  `plotly.io` (`streamlit_plotly_theme.py:80-81`) at module load (inside a
  `contextlib.suppress(ImportError)`, so it's skipped if plotly isn't installed).
  Re-exporting `PlotlyState` does not add plotly.

Why it's safe by construction: the third-party visualization imports in each module are
under `TYPE_CHECKING` guards:
- `plotly_chart.py:59-61` (`plotly.graph_objs`, `matplotlib`, `plotly.basedatatypes`)
- `vega_charts.py:67` (`altair`)
- `deck_gl_json_chart.py:58` (`pydeck`)
- `arrow.py:74` / `column_config_utils.py:45-46` (`pandas`, `pyarrow`, `Data`)

So the module only re-binds already-loaded classes; annotations in those files are
strings (`from __future__ import annotations`) and never evaluated at import.

Recommendation: keep a regression guard — a subprocess test that asserts
`import streamlit.typing` adds no new heavy third-party modules beyond a bare
`import streamlit` (see §9). This also protects the existing
`test_importtime_median_under_threshold` budget in `streamlit_test.py`.

---

## 7. Typing tests that import these 7 types internally (switch to `streamlit.typing`)

The spec says to prove the *public* path type-checks. Change only the **public** type's
import to `from streamlit.typing import …`; keep Mixins and excluded selection schemas
on their internal modules. All 9 files below currently import a public type internally.
(These live in `lib/tests/streamlit/typing/`; they are mypy-only — no runtime execution,
all inside `if TYPE_CHECKING:`.)

| File | Current import (line) | Change |
|---|---|---|
| `file_uploader_types.py` | `from streamlit.runtime.uploaded_file_manager import UploadedFile` (27) | → `from streamlit.typing import UploadedFile` |
| `camera_input_types.py` | `from streamlit.runtime.uploaded_file_manager import UploadedFile` (25) | → `from streamlit.typing import UploadedFile` |
| `audio_input_types.py` | `from streamlit.runtime.uploaded_file_manager import UploadedFile` (25) | → `from streamlit.typing import UploadedFile` |
| `chat_input_types.py` | `from streamlit.elements.widgets.chat import ChatInputValue, ChatMixin` (26); `from streamlit.runtime.uploaded_file_manager import UploadedFile` (27) | keep `ChatMixin` internal; move `ChatInputValue` and `UploadedFile` → `streamlit.typing` |
| `dataframe_types.py` | `from streamlit.elements.arrow import (ArrowMixin, DataframeSelectionState, DataframeState)` (30-34) | keep `ArrowMixin` + `DataframeSelectionState` internal; move `DataframeState` → `streamlit.typing` |
| `plotly_chart_types.py` | `from streamlit.elements.plotly_chart import (PlotlyMixin, PlotlySelectionState, PlotlyState)` (33-37) | keep `PlotlyMixin` + `PlotlySelectionState` internal; move `PlotlyState` → `streamlit.typing` |
| `vega_charts_types.py` | `from streamlit.elements.vega_charts import VegaChartsMixin, VegaLiteState` (34) | keep `VegaChartsMixin` internal; move `VegaLiteState` → `streamlit.typing` |
| `pydeck_chart_types.py` | `from streamlit.elements.deck_gl_json_chart import (PydeckMixin, PydeckSelectionState, PydeckState)` (32-36) | keep `PydeckMixin` + `PydeckSelectionState` internal; move `PydeckState` → `streamlit.typing` |
| `button_column_types.py` | `from streamlit.elements.lib.column_config_utils import ButtonColumnClickState` (26) | → `from streamlit.typing import ButtonColumnClickState` |

Why this is type-safe: with direct-import + `__all__`, a type checker resolves
`streamlit.typing.DataframeState` to the *same symbol* as
`streamlit.elements.arrow.DataframeState`, so every existing `assert_type(...)` keeps
passing unchanged. Only the import line changes. Run `make python-types` after.

Note: `data_editor_types.py` references `column_config` but does **not** import any of
the 7 public types, so it is left unchanged.

---

## 8. Tests enumerating the public `streamlit` namespace / `__all__`

The public-API surface tests live in `lib/tests/streamlit/streamlit_test.py`:
- `test_public_api` (line 155) and `test_ensure_completeness_element_mocks` (line 129)
  compute `api = {k for k,v in st.__dict__.items() if not k.startswith("_") and not
  isinstance(v, type(st))}`. The `not isinstance(v, type(st))` clause **excludes module
  objects**. `st.column_config` (a module) is already excluded today; `st.typing` (also
  a module) is excluded the same way. **No change required.**
- `test_api_reference_doc_covers_public_api` (line 166) uses the same module-excluding
  `top_level_api` set and only regex-matches `st.<name>` / `st.column_config.<name>`
  rows. It does not inspect `st.typing`. **No change required.**

`streamlit` has no top-level `__all__`, so there is no top-level `__all__` list to edit.

Conclusion: adding `st.typing` does **not** require touching `streamlit_test.py`. This
must be re-verified by running the file (`uv run pytest
lib/tests/streamlit/streamlit_test.py`) since it's the exact assertion that would catch
an unexpected regression.

---

## 9. Test strategy

### Unit tests — `lib/tests/streamlit/typing_test.py` (new)

Prefer plain pytest `def test_*` functions (repo convention). Cover:

1. **Import surfaces** — all three import styles resolve to one module object:
   - `import streamlit.typing`, `from streamlit import typing`, `import streamlit as st`
   - assert `st.typing is streamlit.typing` and
     `st.typing is <module from "from streamlit import typing">`.
2. **`__all__` exactness** — `set(streamlit.typing.__all__)` equals the exact 7 expected
   names (guards against accidental additions/removals). Also assert every name in
   `__all__` is a real module attribute, and that the excluded schemas
   (`DataframeSelectionState`, `PlotlySelectionState`, `PydeckSelectionState`) are
   **not** present in `__all__` (anti-regression negative).
3. **Identity** — each export `is` its underlying implementation object, e.g.
   `streamlit.typing.UploadedFile is
   streamlit.runtime.uploaded_file_manager.UploadedFile`, and likewise for the other 6
   against `arrow`, `plotly_chart`, `vega_charts`, `deck_gl_json_chart`,
   `column_config_utils`, `chat`.
4. **`isinstance` behaviour** — construct minimal instances and assert isinstance:
   - `ChatInputValue(text="hi")` → `isinstance(..., st.typing.ChatInputValue)`.
   - `PlotlyState({"selection": {}})`, `DataframeState({"selection": {}})`,
     `VegaLiteState({"selection": {}})`, `PydeckState({"selection": {}})`,
     `ButtonColumnClickState({"row": 0, "label": "x"})` (dict subclasses).
   - `UploadedFile(UploadedFileRec("id","n","type",b""), FileURLsProto())`.
5. **No-new-heavy-deps regression** (subprocess): run
   `python -c "import sys; import streamlit; b=set(sys.modules); import streamlit.typing;
   n={m.split('.')[0] for m in set(sys.modules)-b if not m.startswith('streamlit')};
   assert not n, n"`. Asserts `import streamlit.typing` after `import streamlit` pulls in
   no new top-level third-party module.

### Typing tests (mypy `assert_type`)

- Switch the 9 files in §7 to import the public type from `streamlit.typing` (no new
  assertions needed there — this proves the public path type-checks).
- The existing files already assert both attribute and item access on the state classes
  and their nested selection payloads (e.g. `dataframe_types.py` lines 72–80 assert
  `state.selection.rows` and `state["selection"]["rows"]`), satisfying the spec's
  "typed attribute and item access for every exported state class" requirement via the
  public import.
- Optional: a small new `lib/tests/streamlit/typing/typing_namespace_types.py` that
  imports all 7 from `streamlit.typing` and does representative `assert_type` /
  attribute+item-access checks in one place, per the repo typing-test conventions
  (`from __future__ import annotations`, everything under `if TYPE_CHECKING:`, no
  `import streamlit as st`).

### Packaging / wheel

- Regular `.py` modules inside the `streamlit` package are auto-discovered by
  `[tool.setuptools.packages.find]` (`lib/pyproject.toml:161`) into both the wheel and
  sdist; `[tool.setuptools.package-data]` only lists non-`.py` data (e.g. `py.typed`,
  which is already packaged via `package-data` and `MANIFEST.in`). **No packaging change
  is needed** for `typing.py`, and it inherits the existing `py.typed` marker.
- The spec asks for a wheel-level smoke test. There is **no existing wheel-build test to
  mirror** in the repo. Options, in order of preference:
  - (Primary) Rely on the unit test in item 1–2 above plus the automatic packaging;
    optionally assert `importlib.util.find_spec("streamlit.typing") is not None` and that
    `importlib.resources.files("streamlit").joinpath("py.typed").is_file()`.
  - (Heavier, optional) A `@pytest.mark.slow` test that builds a wheel with `python -m
    build` into a temp dir and asserts `streamlit/typing.py` and `streamlit/py.typed`
    are members of the `.whl` zip. Only add if reviewers want true packaging coverage.

### Commands to run
- `uv run pytest lib/tests/streamlit/typing_test.py`
- `uv run pytest lib/tests/streamlit/streamlit_test.py` (confirm §8 assumption)
- `make python-types` (mypy + ty — validates re-exports and the switched typing tests)
- `make python-lint` / `make python-format`
- `make check` at the end.

---

## 10. Key decisions & trade-offs

- **Re-export style:** direct `from … import …` + explicit `__all__` (house style,
  matches `column_config.py` and `connections/__init__.py`). Satisfies ruff F401 (names
  in `__all__` are re-exports) and mypy `no_implicit_reexport = true`. Chosen over the
  spec's `X = _X` alias form because it's cleaner and consistent with the codebase; both
  preserve identity.
- **Binding location in `__init__.py`:** placed next to `column_config` (import at 149,
  binding in the Namespaces block) to keep the pattern obvious and guarantee
  import-order safety.
- **`__all__` scope kept to 7:** inner selection schemas and deferred/excluded
  candidates (`Data`, `Width`/`Height`, `Key`, `MediaData`/`AtomicImage`,
  `ColumnConfigMappingInput`, `DeltaGenerator`, container handles, exceptions,
  connection classes) are intentionally omitted per the spec's output-first inclusion
  rule and candidate table.
- **Module docstring:** included because `streamlit.typing` is user-facing (repo rule:
  user-facing modules must have top-level docstrings). Should not claim to contain "all
  Streamlit types."
- **No changes to `streamlit_test.py`:** relies on the existing module-exclusion in the
  public-API assertions rather than adding `typing` to an allow-list; documented as a
  finding and must be re-verified by running the test.

---

## 11. Ambiguities & risks

- **`typing.py` filename shadowing stdlib `typing`.** Verified safe: `A005` does not
  fire in this repo (confirmed via `runtime/secrets.py`, which shadows stdlib `secrets`
  and passes `ruff check --select A005`). Binding `typing` in `__init__.py` is also safe
  because that file never references a bare `typing` (only `from typing import cast as
  _cast`). Risk: a future contributor doing `import typing` inside `streamlit/__init__.py`
  would now get shadowing confusion — low risk, but worth a mental note.
- **`plotly` already imported at `import streamlit` time.** This is pre-existing (theme
  configuration) and unrelated; the "no new deps" guarantee holds for `streamlit.typing`.
  If the theme import is ever made lazy, `PlotlyState` still won't trigger plotly because
  its plotly imports are `TYPE_CHECKING`-only.
- **`ty` (second type checker).** The repo runs both mypy and `ty` (`make python-types`).
  The direct-import + `__all__` re-export is standard, but `ty`'s reexport handling
  should be confirmed by running `make python-types`; if `ty` is stricter, fall back to
  redundant-alias imports (`from x import Y as Y`) which are unambiguous re-exports.
- **Import-time budget.** `test_importtime_median_under_threshold` (700ms) — since
  `typing.py` only re-binds already-loaded classes and adds no new imports (§6), impact
  is negligible, but re-run `streamlit_test.py` to confirm.
- **Docs page is external.** The docs.streamlit.io API-reference page and command
  cross-links are called out by the spec but are out of this repo's test gates; track as
  a follow-up docs task.
- **Optional consolidated typing test** (`typing_namespace_types.py`) is a nice-to-have;
  the 9 switched files already provide public-path coverage.
