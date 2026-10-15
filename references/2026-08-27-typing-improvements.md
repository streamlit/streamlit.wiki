# Typing improvements

Remaining public-typing work. The original coverage pass is done: every
top-level `st` command, object, and public namespace has a typing test, those
tests run under mypy and ty, and the app skill tells agents to type-check
with `ty` or `mypy`. This file is the queue of what is still worth doing.

Checked against `origin/develop` at
[`71e7310502`](https://github.com/streamlit/streamlit/commit/71e7310502526d48d3aac727a5867718ef21c6fb)
on October 15, 2026. Public export rules are in
[the `streamlit.typing` spec](https://github.com/streamlit/streamlit/blob/develop/specs/2026-07-21-public-typing/product-spec.md).
Typing-test conventions are in `lib/streamlit/AGENTS.md`.

> Re-check the cited source file before starting a PR. If a row's behavior
> already landed, mark it Implemented and take the next row.

## How an agent should use this file

1. Read [Rules](#rules) and [Playbook](#playbook).
2. Take the first [PR-queue](#pr-queue) row in the earliest open wave whose
   **Status** is `Not started`. Wave 0 before Wave 1. Do not start a
   **Blocked** row.
3. Stay under **1,000 changed lines**. If a slice would exceed ~800, split it
   and say so in the PR body.
4. Verify with [Verification](#verification).
5. Update this file's **Status** column: `In progress` with the streamlit PR
   link when you open it; `Implemented` with the PR link when it merges.
   Wiki updates are a separate commit on `streamlit/streamlit.wiki` `master`.

**Status** values (keep the row; do not delete it):

- **Not started** — identified, not yet worked on.
- **In progress** — actively being worked on; put the streamlit PR or branch
  link in the Status cell.
- **Implemented** — merged; put the PR link in the Status cell.
- **Blocked** — do not start until the note in the Status cell is resolved.
- **Won't do** — declined or obsolete; note why in the Status cell.

---

## Rules

- Types-only, unless a row says the runtime value and the annotation disagree
  and the annotation is the thing to change. Do not change widget behavior to
  make a type true.
- Users may see new type errors in code that still runs. Say that in the PR
  body when the row introduces them.
- Both mypy and ty must pass. Typing tests live in
  `lib/tests/streamlit/typing/` and are not pytest tests.
- Do not re-export `DeltaGenerator`. The public name for "something I can call
  element methods on" is a Protocol in `streamlit.typing` (P1.1).
- Do not export `WidthWithoutContent`, `ColumnConfigMappingInput`, or other
  internal aliases. The public-typing spec deferred those names.
- String-`Literal` discriminators do not get a `str` fallback. A `str`
  fallback also accepts invalid literals such as `"nope"`. Bool discriminators
  still need the non-literal fallback described in `lib/streamlit/AGENTS.md`.
- A `# ty: ignore[type-assertion-failure]` stays until that assertion passes
  on the current ty. Do not open a PR that only deletes ignores and then
  puts them back.

### Do not reopen

| Idea | Why it stays |
| --- | --- |
| Fixed-length tuples for `st.tabs(["A", "B"])` | A list literal is `list[str]`. It has no length for an overload to match. Unpacking already types each name as `TabContainer` (`tab_container_types.py`). Tuple specs are not how tabs are called. |
| Reject `declare_component(path=None)` while still accepting `path: str \| None` | `str \| None` includes `None`. [#17501](https://github.com/streamlit/streamlit/pull/17501) kept the `str \| None` overload on purpose. A missing path still raises at runtime unless `server.customComponentBaseUrlPath` is set. |
| `st.query_params` / `st.secrets` reads | Writes are already tightened. Reads stay `Any` because the values are not known statically. |
| `st.session_state` values | [#9455](https://github.com/streamlit/streamlit/issues/9455). See P2.1. Not an overload tweak. |
| `st.user.email` / `name` / `picture` | P0.1. Those claims come from the identity provider. Streamlit adds `is_logged_in` and `tokens`. The Google and Microsoft examples are sample tokens, not a guaranteed shape. |
| More typing-test files for uncovered commands | Top-level commands, objects, `st.column_config` (including `ButtonColumn`), and `st.components` are already covered. |
| App-skill type-check setup | Done. The skill already says to type-check with `ty` or `mypy`. |

---

## PR queue

Each row is one PR. Target **< 1,000 changed lines**.

### Wave 0 — signature corrections

Do these first. No new public export.

| ID | PR | Est. LOC | What to do | Status |
| --- | --- | ---: | --- | --- |
| **P0.1** | `st.user` email, name, and picture | — | Do not annotate provider claims. `st.user` copies whatever the OIDC token contains. Streamlit adds `is_logged_in` and `tokens`; `email`, `name`, and `picture` are claims, and which of them exist depends on the provider (the Google example has `picture`, the Microsoft example does not). A `str` annotation would describe a contract Streamlit does not control. Keep the open mapping type `str \| bool \| TokensProxy \| None`. | Won't do — provider-defined claims, not a Streamlit contract |
| **P0.2** | `st.columns` width tuples of length 1–6 | < 300 | A tuple spec whose length is 1 through 6, such as `(1, 2)` or `(0.7, 0.3)`, returns that fixed-length tuple of `DeltaGenerator`. Follow the literal-count overloads in `layouts.py`: implementation annotation stays `Sequence[DeltaGenerator]`, mypy `overload-overlap` ignores stay on the overlapping overloads, runtime still returns a list. A list such as `[0.7, 0.3]` stays `list[DeltaGenerator]` because a list literal has no length. A tuple longer than 6 stays a list, same cap as the integer literals from [#17498](https://github.com/streamlit/streamlit/pull/17498). An unannotated `n = 2` is a literal for ty and an `int` for mypy; do not try to make those agree. Expand `columns_types.py`. | In progress — [#17506](https://github.com/streamlit/streamlit/pull/17506) |
| **P0.3** | `st.data_editor` tuple inputs | < 400 | `convert_pandas_df_to_data_format` does not return a DataFrame for tuples. A tuple of scalars (`DataFormat.TUPLE_OF_VALUES`, for example `(1, 2, 3)`) comes back as a tuple. A tuple of row sequences (`DataFormat.LIST_OF_ROWS`, for example `((1, 2), (3, 4))`) comes back as a list of lists. `data_editor_types.py` currently asserts both are `pd.DataFrame`. Add overloads that match those two formats and update the tests. Named tuples stay on the key-value dict path; do not send every tuple through the row overload. Leave `list[tuple[...]]` on the existing `list[T]` overload unless a more specific overload can sit in front of it without also matching `list[int]` or `list[dict[...]]`. Runtime `tolist()` turns that list of tuples into a list of lists; if the overload cannot be ordered safely, keep the current `list[T]` type and say so in the PR. | Not started |
| **P0.4** | `st.session_state.get` key type | < 120 | ty types the inherited `Mapping.get` key as `object`, so `st.session_state.get(None)` is not a ty error. mypy already rejects it (`session_state_types.py`). Define `get` on `SessionStateProxy` with the same `Key` (`str \| int`) as `__getitem__`, delegating to `MutableMapping.get`. Do not change values from `Any`. `pop` and `setdefault` already fail on ty for a bad key; leave them unless the new `get` forces the same treatment to keep the class consistent. Bracket access `st.session_state["get"]` must still be `Any` (the stored value, not the method). | Not started |
| **P0.5** | `st.set_option` / `st.get_option` for scriptable keys | < 250 | Only these options are `scriptable=True` in `config.py`: `client.showErrorDetails`, `client.toolbarMode`, `client.disableDataExport`, `client.showSidebarNavigation`, and the hidden `logger.enableRich`. Overload the public `set_user_option` (what `st.set_option` calls) so the four `client.*` keys check their values. `showErrorDetails` accepts `"full"`, `"stacktrace"`, `"type"`, `"none"`, and a legacy `bool`. `toolbarMode` accepts `"auto"`, `"developer"`, `"viewer"`, `"minimal"`. The two flags are `bool`. A non-literal `str` key still accepts `Any`, so a future option type-checks before this file is updated. Do not try to reject unknown literal keys. Do not put `logger.enableRich` on the public overloads. Narrow `get_option` for those same four keys to the stored type (`str \| bool` for `showErrorDetails`, `str` for `toolbarMode`, `bool` for the flags). Confirm each return against the option's `type_` before locking it. Do not enumerate generated `theme.*` keys in this PR. Extend `config_option_types.py`. | Not started |
| **P0.6** | `st.App` exception-handler return | < 150 | `ExceptionHandler` in `starlette_app.py` is `Callable[[Any, Any], Any]` so a handler can type `exc` as a subclass. Keep the two `Any` parameters. Tighten the return so a handler must return a Starlette `Response`, an awaitable of one, or `None`. `app_types.py` accepts `handle_websocket(...) -> None`; that call must stay valid. A union of two callables (`Response \| Awaitable[Response]` and `None`) rejects a handler that returns `int`. One callable returning `Response \| None` is weaker: it still accepts forgetting a response on an HTTP handler, but it is an acceptable fallback if the union breaks the subclass-`exc` tests. Do not require a response from every handler. | Not started |
| **P0.7** | `st.feedback` non-literal and invalid options | < 80 | Tests only, unless a union literal fails to type-check. `feedback_types.py` covers `"thumbs"`, `"faces"`, and `"stars"`. Add a variable typed `Literal["thumbs", "faces", "stars"]` and assert the union of the two returns (`Literal[0, 1, 2, 3, 4] \| None`). Assert `feedback("nope")` is a type error. Do not add an `options: str` fallback; that would accept `"nope"`. A plain `str` variable staying a type error is the same rule as other string-literal discriminators. | Not started |

### Wave 1 — public container type

Start when Wave 0 is done. Helpers that take a container today import
`DeltaGenerator`, which the public-typing spec excluded from `streamlit.typing`.

| ID | PR | Est. LOC | What to do | Status |
| --- | --- | ---: | --- | --- |
| **P1.1** | `StreamlitContainer` in `streamlit.typing` | < 800 | Export a `Protocol` named `StreamlitContainer` from `streamlit.typing` and `st.typing`. It is the annotation for a helper parameter that calls element methods. Do not re-export `DeltaGenerator`. Do not add `__getattr__`; an unknown method must be a type error. Do not copy every overload by hand. First assign the mixin methods onto the Protocol (`columns = LayoutsMixin.columns`, and the same for the other public commands) and check whether mypy and ty keep the overloads. If they do, that is the implementation. If they erase overloads, stop and split by command family instead of landing a Protocol whose `columns(2)` is only a list. The Protocol must accept `st`, `st.sidebar`, `st.bottom`, a column, an expander, a tab, `st.container()`, `st.status()`, `st.popover()`, `st.form()`, and `st.chat_message()`. It must reject `str` and a plain object. It is not runtime-checkable and it is not a constructor. Skip the `isinstance` identity tests that the concrete `streamlit.typing` exports use. Add it to `__all__` and to `typing_namespace_types.py`. Callers who need `.open` wait for P1.2. | Not started |
| **P1.2** | Protocols for `.open` and `status.update` | < 250 | After P1.1. `TabContainer`, `ExpanderContainer`, and `PopoverContainer` add `.open: bool \| None`. `StatusContainer.update` changes label, state, and expanded. Sub-protocols of `StreamlitContainer` (`StreamlitTab`, `StreamlitExpander`, `StreamlitPopover`, `StreamlitStatus`, or one shared open-container protocol plus a status protocol) should expose those members. Return types of `st.tabs`, `st.expander`, `st.popover`, and `st.status` can stay the implementation classes; the protocols are what app code names. Do not export the mutable container classes themselves. A tab protocol has `.open`; a plain column does not. | Not started |

### Wave 2 — needs a design, do not start from this file

| ID | PR | Est. LOC | What to do | Status |
| --- | --- | ---: | --- | --- |
| **P2.1** | Typed `st.session_state` values | — | [#9455](https://github.com/streamlit/streamlit/issues/9455). Values are `Any` because the keys are whatever the app stored. A `TypedDict` cast in user code is not a Streamlit API. Do not add a generic parameter to `SessionStateProxy` in a drive-by PR. Write a spec first if this is still wanted. | Blocked — spec first |
| **P2.2** | Public column-config mapping | — | The spec deferred a public `ColumnConfig` type. `ColumnConfigMappingInput` omits `int` keys on purpose: adding `int` makes mypy reject an ordinary `dict[str, ...]` (`column_config_utils.py`). Do not export that alias. A later design has to accept both `dict[str, ColumnConfig]` and integer keys. | Blocked — mypy key union |
| **P2.3** | Public `Width` / `Height` aliases | — | The spec deferred input aliases, and it rejected the `WithoutContent` names. Revisit only with semantic names and a spec update. | Blocked — spec deferred |

---

## Playbook

1. One row, one PR.
2. Add or extend the typing test in the same PR as the signature change.
   P0.7 is the exception: tests first, signature only if the union literal fails.
3. Intentional invalid calls need `# type: ignore[...]` for mypy and
   `# ty: ignore[...]` for ty, each placed where that checker reports.
4. Copy the neighbor overload style (`st.columns` literal counts for P0.2,
   `query_params` writes for a "this is now a type error" note in the PR body).
5. Hard cap 1,000 changed lines.
6. Wave 0, then Wave 1. Wave 2 stays blocked.

### Suggested PR title pattern

```text
[other] Type st.columns width tuples of length 1-6
[fix] Align st.data_editor tuple return types with runtime
```

Body: what callers will newly see from a type checker, that runtime behavior
is unchanged (or, for P0.3, that the annotation was the part that was wrong),
and `make python-types` or the narrower mypy and ty commands below.

---

## Verification

From the repo root:

```bash
# Both checkers, one typing-test file plus the module it covers
uv run ty check lib/tests/streamlit/typing/<file>_types.py lib/streamlit/<module>.py
uv run mypy lib/tests/streamlit/typing/<file>_types.py lib/streamlit/<module>.py

# Full public-API typing run when the change touches shared aliases
make python-types
```

`make python-types` is the right command for P1.1, because `streamlit.typing`
is imported across the library.

P0.3: the typing test is not executed. Confirm the runtime return with the
existing data-editor unit tests, or a short `uv run pytest` on
`lib/tests/streamlit/elements/widgets/data_editor_test.py` if a test already
passes a tuple. Do not add a throwaway script to the tree.
