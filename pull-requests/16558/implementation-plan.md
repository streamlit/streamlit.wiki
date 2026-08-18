# Implementation plan: `type="step"` for `st.expander` and `st.status`

Spec: `specs/2026-04-21-expander-status-step-type/product-spec.md`
Branch: `lukasmasuch/lansing-v1` (based on `develop`, at `72385a270c`)
Reference (abandoned) PR: [#13918](https://github.com/streamlit/streamlit/pull/13918), files mirrored in `work-tmp/13918-reference/`

---

## 0. Headline findings (read this first)

1. **`type` already exists on both commands.** `st.expander` and `st.status` already accept
   `type: Literal["default", "compact"] = "default"`, backed by the `Block.Expandable.Type`
   proto enum (`DEFAULT = 0`, `COMPACT = 1`). This task is *adding a third value*, not adding a
   new parameter. That drastically reduces the backend surface: no new parameter, no new
   keyword-only slot, no change to `compute_and_register_element_id` call sites (they already
   pass `type=type`).

2. **`st.status` reuses the `Block.Expandable` proto message.** `StatusContainer._create()`
   builds a `BlockProto.Expandable` exactly like `expander()` does and encodes `state` by
   writing an icon string into `expandable.icon`. There is **no** separate status proto.

3. **A new proto field is required.** The spec's a11y requirement (`aria-label` = "Loading data
   — running") and the error-color requirement cannot be satisfied from the icon string alone,
   and the icon string cannot distinguish "user icon" (normal styling) from "state icon"
   (faded / destructive). Add `Block.Expandable.State state = 6`.

4. **The connector line is the only genuinely hard part.** Adjacent step blocks are separate
   flex children of a vertical `StyledFlexContainerBlock` that has a `gap` (default
   `theme.spacing.lg` = `1rem`). A connector drawn only inside a step's own box will visually
   break at every gap. Solution in §6.

5. **Reuse `Expander.tsx` / `<details>` rather than porting `Step.tsx`.** #13918's `Step.tsx`
   used a bare `<div role="button">` and its own expand state. Reusing the existing
   `<details>/<summary>` machinery gives us, for free: the height animation
   (`useDetailsAnimation`), backend `expanded` sync, `.update()` support, widget mode
   (`on_change="rerun"`), passive key persistence, `inert` find-in-page handling, and native
   disclosure a11y semantics. Only #13918's *styling* should be ported.

---

## 1. Summary of feature requirements (from the spec)

- `type: Literal["default", "step"]` — keyword-only on both commands. In this repo the actual
  signature becomes `Literal["default", "compact", "step"]`.
- Timeline layout: icon column (left) + vertical connector + content indented to the right.
  **No border/box** around the step.
- Default-state icon precedence (highest first): explicit `icon` → `state="running"` (spinner,
  faded) → `state="complete"` (`:material/check_circle:`, faded) → `state="error"`
  (`:material/error:`, error color) → nothing set (`:material/circle:`, faded).
- Hover **or keyboard focus** on a step *with content* replaces the icon with a chevron
  (`keyboard_arrow_down` when open, `keyboard_arrow_right` when closed) — **even when a user
  icon is set**.
- Connector runs from below the icon to the bottom of the step's content area. Steps with **no
  content render no connector** (natural terminator). A non-step element between steps also
  terminates the chain.
- Steps with content are collapsible; steps without content are not (no chevron, no button
  role).
- A11y: collapsible header behaves as a button (Enter/Space), exposes `aria-expanded`, standard
  focus ring, and an `aria-label` combining label + state ("Loading data — running").
- All existing features must keep working: `expanded`, `icon`, `width`, `key`, `on_change`,
  `state`, `.update()`, auto-transition on `__exit__`.

---

## 2. Existing patterns found in the codebase

### Proto

`proto/streamlit/proto/Block.proto:103-117`

```proto
  message Expandable {
    enum Type {
      DEFAULT = 0; // Default: with border and background
      COMPACT = 1; // Minimal inline toggle without border
    }

    string label = 1;
    optional bool expanded = 2;
    string icon = 3;
    // ID for dynamic expanders. Only set when on_change="rerun",
    // signaling the frontend to treat this as a stateful widget.
    optional string id = 4;
    // Visual style of the expandable container.
    Type type = 5;
  }
```

- `Block.Expandable` uses field numbers **1–5**, so **6 is the next free field number**.
- `Type` uses values **0–1**, so **2 is the next free enum value**.
- The `// Next ID: 18` comment at `Block.proto:194` applies to the outer `Block` message only;
  we are not adding a field there, so it does not change.
- `Block.Expandable` is referenced by the `Block.expandable` oneof member (field 4, line 28).

### Backend

`lib/streamlit/elements/layouts.py`

| What | Location |
|---|---|
| `expander()` signature (`type` param at `:1106`) | `:1098-1111` |
| `type` docstring | `:1190-1195` |
| `type` validation (`StreamlitValueError`) | `:1335-1336` |
| `type` folded into widget element id | `:1369`, `:1393` |
| `Expandable` proto construction + `type` mapping | `:1395-1404` |
| `validate_icon_or_emoji(icon)` | `:1404` |
| `validate_width(width)` + `width_config` | `:1412-1413` |
| `status()` signature (`type` at `:1837`) | `:1830-1839` |
| `status()` delegation to `StatusContainer._create` | `:1962-1964` |

`lib/streamlit/elements/lib/mutable_status_container.py`

| What | Location |
|---|---|
| `States` type alias | `:38` |
| `_create()` (incl. `type` validation `:51-52`, type mapping `:57-61`) | `:42-96` |
| `state` → icon if/elif/else chain | `:63-70` |
| `time.sleep(0.05)` race guard | `:94` (and `:193` in `__exit__`) |
| `update()` | `:112-171` |
| `ClearField("expanded")` when `expanded is None` | `:152` |
| `state` → icon chain in `update()` | `:157-167` |
| `__exit__` auto-transition running→complete/error | `:180-200` |

Note `st.status` uses `:material/check:` for `complete` (`:66`, `:161`), **not**
`:material/check_circle:` as the spec asks for in step mode. See decision D3.

### Frontend

`frontend/lib/src/components/elements/Expander/Expander.tsx`

| What | Location |
|---|---|
| `ExpanderIcon` + `statusIconTestIds` map (**recreated every render** — the exact anti-pattern flagged in #13918 review) | `:38-70` (map at `:55-59`) |
| `ExpanderProps` | `:72-79` |
| widget vs. passively-keyed state plumbing | `:92-155` |
| `isCompact` derivation | `:157` |
| leading chevron / user-icon hover swap | `:159-162` |
| `useDetailsAnimation({ backendExpanded, label, onToggle, isCompact })` | `:164-170` |
| `isHovered` mouse handlers | `:90`, `:172-178` |
| render tree (`StyledExpandableContainer` → `StyledDetails` → `StyledSummary` → `StyledDetailsPanel`) | `:180-238` |

`frontend/lib/src/components/elements/Expander/styled-components.ts`

| What | Location |
|---|---|
| `StyledExpandableContainer` (only `width: 100%`, **no `position: relative`**) | `:21-23` |
| `BORDER_SIZE = 1` | `:29` |
| `StyledDetails` (border only when `!isCompact`) | `:30-54` |
| `StyledSummaryHeading` | `:56-65` |
| `StyledSummaryLabelWrapper` | `:67-77` |
| `StyledSummary` (focus ring at `:97-99`, compact branch at `:133-151`) | `:85-154` |
| `StyledDetailsPanel` | `:166-180` |

`frontend/lib/src/components/elements/Expander/useDetailsAnimation.ts`

- `isCompact?: boolean` option (`:73`, `:103`) drives `borderOffset = isCompact ? 0 : 2 * BORDER_SIZE` (`:107`).
- Sets `details.style.overflow = "hidden"` during animation (`:184`, `:247`) — **anything that
  must visually escape the `<details>` box has to live outside it.**

`frontend/lib/src/components/core/Block/Block.tsx`

| What | Location |
|---|---|
| `minStretchBehavior` for expandable/column/flex uses `node.isEmpty` | `:262-270` |
| early return for empty, non-`allowEmpty` blocks | `:278-280` |
| `expandable` → `<Expander>` branch (`keyClassOnWrapper = true`) | `:345-358` |
| **`popover` branch passes `empty={node.isEmpty}`** — the pattern to copy | `:360-374` |
| `containerElement` wrapped in `StyledLayoutWrapper` | `:459-471` |

`frontend/lib/src/render-tree/BlockNode.ts:59-62`

```ts
  /** True if this Block has no children. */
  public get isEmpty(): boolean {
    return this.children.length === 0
  }
```

`frontend/lib/src/components/core/Block/styled-components.ts`

| What | Location |
|---|---|
| `translateGapWidth()` (`GapSize.SMALL` → `theme.spacing.lg`) | `:28-55` |
| `StyledFlexContainerBlock`: `gapWidth` computed at `:298-301`, applied as `gap` at `:305` | `:283-339` |
| `StyledLayoutWrapper` | `:347-359` |
| Precedent for `:has()` and cross-component descendant selectors | `:106`, `:114`, `:191`, `:201` |

`frontend/lib/src/theme/primitives/spacing.ts:17-28` — `twoXS: 0.25rem`, `sm: 0.5rem`,
`md: 0.75rem`, `lg: 1rem`.
`frontend/lib/src/theme/primitives/iconSizes.ts:17-26` — `base: 1rem`, `lg: 1.25rem`, `xl: 1.5rem`.

`DynamicIcon` already renders an animated spinner for `iconValue === "spinner"` with
`aria-hidden="true"` (`frontend/lib/src/components/shared/Icon/DynamicIcon.tsx:134-144`).

### Tests

| What | Location |
|---|---|
| Parameterized expander `type` → proto assertions | `lib/tests/streamlit/elements/layouts_test.py:567-582` |
| Parameterized status `type` → proto assertions | `lib/tests/streamlit/elements/layouts_test.py:1523-1538` |
| Typing tests (already assert `type="default" \| "compact"`) | `lib/tests/streamlit/typing/expander_container_types.py`, `status_container_types.py:48-50` |
| `CONTAINER_ELEMENTS` list | `lib/tests/streamlit/element_mocks.py:263-272` |
| E2E apps with compact examples | `e2e_playwright/st_expander.py:95-104`, `e2e_playwright/st_status.py:68-77` |
| **Index-based snapshot suites** | `e2e_playwright/st_expander_test.py:39-54`, `e2e_playwright/st_status_test.py:27-44` |

---

## 3. Proto design

`proto/streamlit/proto/Block.proto`, replace lines 103-117:

```proto
  message Expandable {
    enum Type {
      DEFAULT = 0; // Default: with border and background
      COMPACT = 1; // Minimal inline toggle without border
      STEP = 2;    // Timeline step with icon column and connector line
    }

    // Progress state of a status container. Left at STATE_UNDEFINED for
    // st.expander, which has no notion of progress.
    enum State {
      STATE_UNDEFINED = 0;
      RUNNING = 1;
      COMPLETE = 2;
      ERROR = 3;
    }

    string label = 1;
    optional bool expanded = 2;
    string icon = 3;
    // ID for dynamic expanders. Only set when on_change="rerun",
    // signaling the frontend to treat this as a stateful widget.
    optional string id = 4;
    // Visual style of the expandable container.
    Type type = 5;
    // Progress state, only set by st.status. The frontend uses it to pick the
    // step icon and to announce the state to screen readers.
    State state = 6;
  }
```

Verification of numbering:
- `Type`: `DEFAULT = 0`, `COMPACT = 1` are taken → **`STEP = 2`**.
- `Expandable` fields: 1, 2, 3, 4, 5 taken, no `reserved` → **`state = 6`**.
- `Block`'s own `// Next ID: 18` (`Block.proto:194`) is unaffected.

`state` is **additive and non-breaking**: `icon` keeps being set by the backend exactly as
today, so `type="default"` / `"compact"` rendering is untouched.

Run `make protobuf` after editing (regenerates `lib/streamlit/proto/Block_pb2.py[i]` and
`frontend/protobuf/src/proto.d.ts` / `proto.js`). Do not hand-edit generated files.

---

## 4. Backend changes

### 4.1 `lib/streamlit/elements/lib/mutable_status_container.py`

Add module-level lookup tables (avoids the repeated if/elif/else and keeps `_create` and
`update` in sync — directly addresses the #13918 review lesson about validating consistently in
both places):

```python
_STATE_ICONS: Final[dict[States, str]] = {
    "running": "spinner",
    "complete": ":material/check:",
    "error": ":material/error:",
}

_STATE_PROTO_VALUES: Final[
    dict[States, BlockProto.Expandable.State.ValueType]
] = {
    "running": BlockProto.Expandable.State.RUNNING,
    "complete": BlockProto.Expandable.State.COMPLETE,
    "error": BlockProto.Expandable.State.ERROR,
}

_TYPE_PROTO_VALUES: Final[
    dict[str, BlockProto.Expandable.Type.ValueType]
] = {
    "default": BlockProto.Expandable.Type.DEFAULT,
    "compact": BlockProto.Expandable.Type.COMPACT,
    "step": BlockProto.Expandable.Type.STEP,
}
```

`_create()` (`:42-96`):

```python
    @staticmethod
    def _create(
        parent: DeltaGenerator,
        label: str,
        expanded: bool = False,
        state: States = "running",
        type: Literal["default", "compact", "step"] = "default",
        width: WidthWithoutContent = "stretch",
    ) -> StatusContainer:
        if type not in _TYPE_PROTO_VALUES:
            raise StreamlitValueError("type", ["'default'", "'compact'", "'step'"])
        if state not in _STATE_ICONS:
            raise StreamlitValueError("state", ["'running'", "'complete'", "'error'"])

        expandable_proto = BlockProto.Expandable()
        expandable_proto.expanded = expanded
        expandable_proto.label = label or ""
        expandable_proto.type = _TYPE_PROTO_VALUES[type]
        expandable_proto.icon = _STATE_ICONS[state]
        expandable_proto.state = _STATE_PROTO_VALUES[state]
        ...
```

Note: validating `state` **up front** (instead of inside the old if/elif/else at `:63-70`) is a
small behavior improvement and keeps the two enum-ish params validated the same way. Everything
below (`block_proto`, `validate_width`, `_delta_path`, `_current_proto`, `_current_state`, the
`time.sleep(0.05)` at `:94`) stays exactly as-is.

`update()` (`:157-167`) — must now also write `state`:

```python
        if state is not None:
            if state not in _STATE_ICONS:
                raise StreamlitValueError(
                    "state", ["'running'", "'complete'", "'error'"]
                )
            msg.delta.add_block.expandable.icon = _STATE_ICONS[state]
            msg.delta.add_block.expandable.state = _STATE_PROTO_VALUES[state]
            self._current_state = state
```

`type` is deliberately **not** updatable — it is a creation-time visual choice, consistent with
`.update()`'s existing `label`/`expanded`/`state`-only surface. `msg.delta.add_block.CopyFrom(self._current_proto)`
(`:147`) carries `type` and the previous `state` forward automatically.

`__exit__` (`:180-200`) needs **no change** — the auto-transition goes through `update()`.

### 4.2 `lib/streamlit/elements/layouts.py`

`expander()`:

- Signature `:1106` → `type: Literal["default", "compact", "step"] = "default"`.
- Validation `:1335-1336` → `if type not in {"default", "compact", "step"}: raise StreamlitValueError("type", ["'default'", "'compact'", "'step'"])`.
- Proto mapping `:1398-1402` → replace the ternary with a shared module-level dict lookup
  (import the mapping from `mutable_status_container`, or better, define
  `_EXPANDABLE_TYPES: Final[dict[str, BlockProto.Expandable.Type.ValueType]]` at the top of
  `layouts.py` and import it into `mutable_status_container.py` — pick one home to avoid
  duplication; `layouts.py` importing from `mutable_status_container` would be a cycle risk, so
  prefer putting the map in `lib/streamlit/elements/lib/layout_utils.py`).
- `icon` validation at `:1404` (`validate_icon_or_emoji`) already runs for every `type` — no change,
  but add a unit test asserting it still raises for `type="step"` (explicit #13918 review lesson).
- `type` is already part of the element-id inputs (`:1369`, `:1393`) — no change.
- Docstring `:1190-1195` → document the third value:

```
        type : "default", "compact", or "step"
            The visual style of the expander. This can be one of the following:

            - ``"default"`` (default): The expander is displayed with a border
              and background.
            - ``"compact"``: The expander is rendered as a minimal inline
              toggle, ideal for displaying AI reasoning, thoughts, or
              collapsible metadata without visual clutter.
            - ``"step"``: The expander is rendered as a timeline step with an
              icon column and a vertical connector line. Consecutive
              ``"step"`` containers form a connected timeline, which is useful
              for chain-of-thought output, multi-stage pipelines, and activity
              feeds. A step without content ends the timeline.
```

`status()`:

- Signature `:1837` → `type: Literal["default", "compact", "step"] = "default"`.
- Docstring `:1894-1899` → same three-bullet treatment, plus a note that in `"step"` mode the
  state icon is faded except for `"error"`.
- No other change (validation lives in `StatusContainer._create`).

Add one new example to each docstring (`Examples` section) showing a small step timeline, per
the lib docstring conventions (`.. code-block:: python` + `.. output::` with a
`https://doc-expander-step.streamlit.app/` style URL and `height:` ≥ 200px).

---

## 5. Frontend changes

### 5.1 `Block.tsx`

`frontend/lib/src/components/core/Block/Block.tsx:345-358`:

```tsx
  if (node.deltaBlock.expandable) {
    keyClassOnWrapper = true
    isStepBlock =
      node.deltaBlock.expandable.type === BlockProto.Expandable.Type.STEP
    containerElement = (
      <Expander
        isStale={isStale}
        element={node.deltaBlock.expandable as BlockProto.Expandable}
        empty={node.isEmpty}
        widgetMgr={props.widgetMgr}
        blockId={node.deltaBlock.id || undefined}
        fragmentId={node.fragmentId}
      >
        {child}
      </Expander>
    )
  }
```

and at the `StyledLayoutWrapper` (`:459-471`) add the marker attribute used by the connector
rule (§6):

```tsx
      <StyledLayoutWrapper
        data-testid="stLayoutWrapper"
        data-step={isStepBlock ? "true" : undefined}
        className={convertKeyToClassName(keyClassOnWrapper ? userKey : undefined)}
        {...styles}
      >
```

`empty={node.isEmpty}` mirrors the `Popover` branch at `:364` and is the *only* correct way to
detect emptiness — `children` is always a `ReactElement` (`child` is constructed
unconditionally at `:320-326`), so `React.Children.count(children)` would always be 1.

### 5.2 `Expander.tsx`

Structural changes:

1. Hoist `statusIconTestIds` (`:55-59`) to module scope as `const STATUS_ICON_TEST_IDS` — it is
   static data recreated on every render today.
2. Add `empty: boolean` to `ExpanderProps`.
3. Derive:
   ```tsx
   const isStep = type === BlockProto.Expandable.Type.STEP
   const isCompact = type === BlockProto.Expandable.Type.COMPACT
   const isCollapsible = !isStep || !empty
   ```
   Non-step expanders keep today's behavior (always collapsible, even when empty).
4. Step icon + a11y state text from module-level maps keyed on `BlockProto.Expandable.State`:
   ```tsx
   const STEP_STATE_ICONS: Record<BlockProto.Expandable.State, string | undefined> = {
     [BlockProto.Expandable.State.STATE_UNDEFINED]: undefined,
     [BlockProto.Expandable.State.RUNNING]: "spinner",
     [BlockProto.Expandable.State.COMPLETE]: ":material/check_circle:",
     [BlockProto.Expandable.State.ERROR]: ":material/error:",
   }
   const STEP_STATE_LABELS: Record<BlockProto.Expandable.State, string | undefined> = {
     [BlockProto.Expandable.State.STATE_UNDEFINED]: undefined,
     [BlockProto.Expandable.State.RUNNING]: "running",
     [BlockProto.Expandable.State.COMPLETE]: "complete",
     [BlockProto.Expandable.State.ERROR]: "error",
   }
   ```
   Icon resolution (spec precedence — note that only `st.expander` has an `icon` param and only
   `st.status` has a `state`, so the two branches never actually collide):
   ```tsx
   const stepIcon = icon || STEP_STATE_ICONS[state] || ":material/circle:"
   const isErrorState = state === BlockProto.Expandable.State.ERROR
   ```
   `aria-label`: `` stateLabel ? `${label} — ${stateLabel}` : undefined `` (em dash, matching
   the spec's "Loading data — running"). Memoize with `useMemo`.
5. Render two shapes in step mode:
   - **`isCollapsible === false` (empty step)**: render a plain header (no `<details>`, no
     `<summary>`, no click handler, no chevron, no `aria-expanded`). Rendering a `<details>`
     without a `<summary>` would produce a browser default marker, so the branch must skip
     `<details>` entirely.
   - **`isCollapsible === true`**: keep `<StyledDetails><StyledSummary>…</StyledSummary>
     <StyledDetailsPanel>…</StyledDetailsPanel></StyledDetails>` and add
     `aria-expanded={isOpen}` explicitly on the summary (today it is implicit via `<details>`;
     the spec asks for it explicitly).
6. The connector element must be a **sibling of `<details>`, inside `StyledExpandableContainer`**,
   because `useDetailsAnimation` sets `details.style.overflow = "hidden"` during animation
   (`useDetailsAnimation.ts:184`, `:247`) and `StyledSummary` sets `overflow: "hidden"`
   (`styled-components.ts:93`); anything inside would be clipped exactly while the connector
   needs to be full height.

Resulting step JSX (sketch):

```tsx
<StyledExpandableContainer
  className={classNames("stExpander", isStep && "stExpanderStep")}
  data-testid="stExpander"
  isStep={isStep}
>
  {isStep && isCollapsible && (
    <StyledStepConnector data-testid="stExpanderStepConnector" />
  )}
  <StyledDetails isStale={isStale} hasBorder={!isCompact && !isStep} ref={detailsRef} …>
    <StyledSummary … isStep={isStep} aria-expanded={isOpen} aria-label={ariaLabel}>
      <StyledSummaryHeading>
        {isStep ? (
          <StyledStepIconColumn>
            <StyledStepStateIcon isErrorState={isErrorState}>
              <DynamicIcon iconValue={stepIcon} size="lg" />
            </StyledStepStateIcon>
            <StyledStepChevron>
              <DynamicIcon
                iconValue={isOpen ? ":material/keyboard_arrow_down:" : ":material/keyboard_arrow_right:"}
                size="lg"
              />
            </StyledStepChevron>
          </StyledStepIconColumn>
        ) : ( /* existing default/compact icon logic */ )}
        <StyledSummaryLabelWrapper …>…</StyledSummaryLabelWrapper>
      </StyledSummaryHeading>
    </StyledSummary>
    <StyledDetailsPanel isStep={isStep} …>{children}</StyledDetailsPanel>
  </StyledDetails>
</StyledExpandableContainer>
```

**Hover/focus chevron is CSS-only.** Both icons are always rendered; `StyledSummary` toggles
their visibility:

```ts
  ...(isStep && {
    [`&:hover ${StyledStepStateIcon}, &:focus-visible ${StyledStepStateIcon}`]: {
      display: "none",
    },
    [`&:hover ${StyledStepChevron}, &:focus-visible ${StyledStepChevron}`]: {
      display: "flex",
    },
  }),
```

This satisfies "keyboard focus also reveals the chevron affordance" without an extra
`onFocus`/`onBlur` render cycle, and it applies uniformly whether the icon is a user icon or a
state icon (spec: the chevron replaces the icon "even when a user-specified icon is set"). The
existing `isHovered` React state (`Expander.tsx:90`, `:172-178`) is still needed for the
default (non-step) mode, so keep it and just don't use it in the step branch.

### 5.3 `useDetailsAnimation.ts`

Rename the option `isCompact?: boolean` (`:73`, `:103`, `:107`) to `hasBorder?: boolean`
(default `true`) so both compact **and** step mode get `borderOffset = 0`. Callers:
`Expander.tsx:169` → `hasBorder: !isCompact && !isStep`. Update
`useDetailsAnimation.test.ts` accordingly (search for `isCompact` there).

### 5.4 Step styled-components

Add to `frontend/lib/src/components/elements/Expander/styled-components.ts` (port geometry from
`work-tmp/13918-reference/styled-components.ts`, replacing hard-coded px with theme tokens per
`frontend/AGENTS.md`):

```ts
/** Width of the icon column; also the horizontal centering basis for the connector. */
const STEP_ICON_COLUMN_WIDTH = "iconSizes.xl"  // 1.5rem == the 24px used in #13918
const STEP_CONTENT_INDENT = `calc(${theme.iconSizes.xl} + ${theme.spacing.md})`
```

- `StyledExpandableContainer` (`:21-23`) gains `isStep` → `position: "relative"` (required as
  the containing block for the absolutely positioned connector).
- `StyledStepIconColumn`: `width: theme.iconSizes.xl`, `flexShrink: 0`, centered content,
  `backgroundColor: theme.colors.bgColor` (so the icon punches a hole in the connector line),
  `zIndex: 1`.
- `StyledStepStateIcon`: `color: isErrorState ? theme.colors.redTextColor : theme.colors.fadedText60`.
  `redTextColor` is the codebase's error/destructive text token (e.g.
  `components/shared/AlertContainer/styled-components.ts:27`, `Metric/metricColors.ts:93`);
  there is no `theme.colors.error`. Note that today's default expander does **not** tint the
  error icon at all (`Expander.tsx:55-59` only assigns a test ID), so this tint is new and
  applies to step mode only. Faded is the default for spinner / check_circle / circle; the
  user-icon case is arguably "normal" — see decision D5.
- `StyledStepChevron`: `display: "none"` by default, `color: theme.colors.fadedText60`.
- `StyledStepConnector`:
  ```ts
  export const StyledStepConnector = styled.div(({ theme }) => ({
    position: "absolute",
    // Horizontally centered on the icon column.
    left: `calc((${theme.iconSizes.xl} - ${theme.sizes.borderWidth}) / 2)`,
    // Starts below the icon so the icon reads as a node on the line.
    top: `calc(${theme.iconSizes.xl} + ${theme.spacing.twoXS})`,
    // Extended past the step's own box into the parent flex gap when the next
    // element is also a step (see StyledFlexContainerBlock).
    bottom: "calc(-1 * var(--st-step-connector-extension, 0px))",
    width: theme.sizes.borderWidth,
    backgroundColor: theme.colors.borderColor,
  }))
  ```
- `StyledDetails` step branch: no border, no radius (same shape as the compact branch at `:48-52`).
- `StyledSummary` step branch: transparent background, no `bgMix`, no radius animation,
  `paddingInline: 0`, `paddingBlock: theme.spacing.twoXS`, keep `:focus-visible` box shadow
  (`:97-99`) so the standard focus ring applies, and `gap: theme.spacing.md` between icon
  column and label. `cursor: isCollapsible ? "pointer" : "default"`.
- `StyledDetailsPanel` step branch: `padding: 0`, `paddingLeft: STEP_CONTENT_INDENT`,
  `paddingBottom: theme.spacing.md`, `borderTop: "none"`.

### 5.5 Files touched (frontend)

| File | Change |
|---|---|
| `frontend/lib/src/components/core/Block/Block.tsx` | `empty` prop, `data-step` attribute |
| `frontend/lib/src/components/core/Block/styled-components.ts` | connector gap-bridge rule (§6) |
| `frontend/lib/src/components/elements/Expander/Expander.tsx` | step branch, icon/state maps, a11y |
| `frontend/lib/src/components/elements/Expander/styled-components.ts` | step styles |
| `frontend/lib/src/components/elements/Expander/useDetailsAnimation.ts` | `isCompact` → `hasBorder` |
| `frontend/protobuf/src/*` | regenerated by `make protobuf` |

No frontend "element type" enum or registry needs updating: expandable blocks are routed
structurally in `Block.tsx` (not via `ElementNodeRenderer.tsx`), and `Block/utils.ts` has no
per-type list that mentions `expandable` beyond the backwards-compat helpers.

---

## 6. The connector-line adjacency solution

### The problem, with evidence

Two consecutive `type="step"` containers produce this DOM (all links verified against the code):

```
<div class="stVerticalBlock" style="display:flex; flex-direction:column; gap:1rem">   ← StyledFlexContainerBlock (styled-components.ts:283-339, gap at :305)
  <div data-testid="stLayoutWrapper" data-step="true">                                ← Block.tsx:459-471
    <div class="stExpander stExpanderStep">                                           ← StyledExpandableContainer
      <div class="…StyledStepConnector"/>                                             ← absolutely positioned
      <details>…</details>
    </div>
  </div>
  <div data-testid="stLayoutWrapper" data-step="true"> … </div>
</div>
```

The gap comes from `translateGapWidth()` (`Block/styled-components.ts:28-55`); the default
`GapSize.SMALL` maps to `theme.spacing.lg` = **`1rem`** (`theme/primitives/spacing.ts:25`).
Both `ContainerContentsWrapper` (`Block.tsx:128`) and `FlexBoxContainer` (`Block.tsx:181-183`)
default to `GapSize.SMALL`. So a connector that stops at the step's own `bottom: 0` leaves a
**1rem break at every step boundary** — the timeline would look dashed.

Note also that the gap is user-configurable (`st.container(gap=...)`), so a hard-coded
`1rem` extension would be wrong inside a custom-gap container.

### The solution

Bridge the gap with a CSS custom property that is set by the **only** element that knows the
gap size — `StyledFlexContainerBlock` — and only when the next sibling is also a step. In
`frontend/lib/src/components/core/Block/styled-components.ts`, inside the object returned by
`StyledFlexContainerBlock` (after `gap: gapWidth` at `:305`):

```ts
        // Consecutive steps should read as one continuous timeline, so a step's
        // connector has to span the flex gap that separates it from the next
        // step. The gap size is only known here. Scoping the custom property to
        // steps that are directly followed by another step keeps the line from
        // dangling after the last step or after an interleaved non-step element.
        ...(direction === "column" &&
          gapWidth && {
            '& > [data-step="true"]:has(+ [data-step="true"]) > .stExpanderStep > .stExpanderStepConnector':
              {
                "--st-step-connector-extension": gapWidth,
              },
          }),
```

paired with `bottom: "calc(-1 * var(--st-step-connector-extension, 0px))"` on
`StyledStepConnector` (§5.4).

Why this works and why it matches the spec:

| Scenario | Result | Spec requirement |
|---|---|---|
| step(content) → step | extension applied; line is continuous | "adjacent steps form a visual timeline" |
| step(content) → `st.write()` / default expander | no `data-step` sibling → no extension → line stops at content boundary | "connector line from the previous step terminates at that step's content boundary" ✅ |
| step(content) → nothing (last element) | no next sibling → no extension → no dangling stub | implied |
| step(empty) | connector not rendered at all (`isCollapsible === false`) | "Steps with no content do not render a connector line" ✅ |
| step → step(empty) → step | the empty step has no connector, and the preceding step's extension only reaches the empty step's top → two segments | "the timeline visually breaks into two disconnected segments" ✅ |

Supporting evidence that the required CSS is safe here:
- `:has()` is already used in this exact file (`styled-components.ts:106`, `:114`), so it is an
  accepted pattern and within the supported browser matrix.
- Cross-component descendant selectors from `Block/styled-components.ts` are precedented
  (`StyledColumn` reaches into `StyledElementContainer` / `StyledCheckbox` at `:191` and `:201`).
- The selector is scoped to a **direct child** of the flex container and then to an explicit
  two-level path (`> .stExpanderStep > .stExpanderStepConnector`), so a step nested deeper
  inside another step's body does not accidentally pick up the outer container's gap.
- `direction === "column"` guard prevents a horizontal container (`st.container(horizontal=True)`)
  from feeding a horizontal gap into a vertical line.
- Nothing clips the overflow: `StyledLayoutWrapper` (`:347-359`) sets no `overflow`, and a
  content-height `StyledFlexContainerBlock` resolves to `overflow: visible`.

### Fallbacks

1. **Plumb the sibling relation through React.** `RenderNodeVisitor.collectReactElements`
   (`RenderNodeVisitor.tsx:164-174`) iterates `props.node.children`, so it can compute
   "next sibling block is an `expandable` with `type === STEP`" and pass it down as a
   `hasNextStepSibling` prop to `Expander`, which then applies an inline extension. More
   verbose and complicated by `TransientNode` flattening (`:97-120`) and by the duplicate-element
   skip (`:137-139`), but fully deterministic and unit-testable. Use this if the CSS
   `:has(+ …)` selector proves unreliable in any target browser.
2. **Unconditional extension.** Set `--st-step-connector-extension` on *every* vertical
   `StyledFlexContainerBlock` child and accept a 1rem dangling stub after a trailing
   content-bearing step. Simplest, but it violates the spec's "non-step element between steps"
   rule.

### Known edge case to flag in the PR

`st.empty()` renders with `display: none` (`Block/styled-components.ts:120-125`) specifically to
avoid contributing a flex gap. It is still a DOM sibling, so `step → st.empty() → step` will
*not* get the extension even though only one gap separates the two steps, leaving a 1rem break.
Low-impact; document rather than solve.

---

## 7. `width` and scrolling containers

- `width` needs no work: `expander()` already calls `validate_width(width)` and writes
  `block_proto.width_config` (`layouts.py:1412-1413`); `StatusContainer._create` does the same
  (`mutable_status_container.py:76-77`). Both land on `StyledLayoutWrapper` via `useLayoutStyles`
  (`Block.tsx:272-276`, `:459-471`), which is *outside* the step, so the connector geometry is
  unaffected. A fixed-width step simply produces a narrower timeline.
- `st.container(height=400)` (the spec's scrollable-timeline example) produces a
  `StyledFlexContainerBlock` with `overflow: auto` and the same `gap`. The connector is
  absolutely positioned inside the scrolled content, so it scrolls with the steps. The only
  visible effect is that a trailing extension (if any) would be clipped at the scroll boundary,
  which is desirable. Include a scrollable-container case in the E2E app to lock this in.

---

## 8. Implementation steps, in order

1. **Proto** — edit `proto/streamlit/proto/Block.proto` (`STEP = 2`, `State` enum, `state = 6`),
   run `make protobuf`.
2. **Backend** — add the shared type/state maps, extend the `Literal` in `layouts.py`
   (`expander` `:1106`, `status` `:1837`), extend validation (`:1335-1336`,
   `mutable_status_container.py:51-52`), set `expandable.state` in `_create` and `update`,
   update both docstrings with the third bullet and a step example.
3. **Python unit tests** — extend `layouts_test.py:567-582` and `:1523-1538`; add `state`-field
   and `update()` assertions; add `icon` validation and invalid-`type` negatives.
4. **Typing tests** — add `type="step"` assertions to
   `lib/tests/streamlit/typing/expander_container_types.py` and `status_container_types.py`.
5. **Frontend, part 1 (mechanics)** — `Block.tsx` (`empty` prop + `data-step`),
   `useDetailsAnimation` (`isCompact` → `hasBorder`), `Expander.tsx` step branch with the
   module-level lookup maps and the empty/non-collapsible shape.
6. **Frontend, part 2 (styling)** — step styled-components, then the connector gap-bridge rule
   in `Block/styled-components.ts`. Verify visually with
   `make debug work-tmp/step_demo.py` (see `.claude/skills/debugging-streamlit/SKILL.md`) —
   this is the step where the connector approach must be confirmed in a real browser.
7. **Vitest tests** — `Expander.test.tsx` additions and `Block.test.tsx` `empty`-plumbing test.
8. **E2E** — new `e2e_playwright/st_expander_step_type.py` + `_test.py`.
9. `make autofix`, then `make check`. Run `make frontend-fast` before the E2E run.

---

## 9. Key decisions and trade-offs

**D1 — Extend the existing `Type` enum rather than adding a separate `step` bool/message.**
`type` already exists with `DEFAULT`/`COMPACT`; the spec explicitly anticipates `"compact"` and
`"step"` coexisting under one parameter. Cost: `Literal["default", "compact", "step"]` is a
three-way union, and the docstring must explain all three.

**D2 — Add a `state` field to the proto (new).** *Flagged as the main design judgement call.*
The alternative is inferring state from the icon string (which the frontend already does for
test IDs at `Expander.tsx:55-59`). Inference fails three spec requirements: (a) the `aria-label`
"— running / — complete / — error" text, (b) applying the error color only to a real error
state, (c) distinguishing a user icon (normal styling) from a state icon (faded). One additive,
optional-by-default proto field is a cheap price. Fallback if reviewers object: a module-level
`icon string → state` map, accepting that `st.expander(icon=":material/error:", type="step")`
would be mis-announced.

**D3 — `:material/check_circle:` for step vs. `:material/check:` for default.** *Spec
ambiguity.* The spec asks for `check_circle`, but `st.status` has always sent `:material/check:`
(`mutable_status_container.py:66`, `:161`). Chosen resolution: the **backend keeps sending
`:material/check:`** (so `type="default"`/`"compact"` snapshots don't change) and the **frontend
step branch derives its icon from `state`**, using `check_circle`. This also honors the
lib guidance that "the backend should pass semantic data to the frontend; let the frontend
handle all visual presentation logic".

**D4 — Reuse `<details>/<summary>` instead of porting `Step.tsx`'s `<div role="button">`.**
Satisfies the #13918 review lesson (prefer a semantic element) *better* than a `<button>` would,
because `<summary>` is the native disclosure control, is keyboard-operable with Enter/Space out
of the box, and lets us keep `useDetailsAnimation`, `inert` find-in-page handling, widget mode,
and key-based persistence unchanged. We add `aria-expanded` and `aria-controls`/`aria-label`
explicitly on top. Trade-off: the empty-step case needs a separate, non-`<details>` render path,
because a `<details>` without a `<summary>` renders a browser default marker.

**D5 — Faded styling for a user-provided icon.** *Spec ambiguity.* The precedence table says a
user icon gets "Normal" styling while all state icons are "Faded", but visually a normal-weight
user icon next to faded neighbours in the same timeline looks inconsistent. Recommendation:
follow the spec literally (user icon = `theme.colors.bodyText`, state icons =
`theme.colors.fadedText60`, error = `theme.colors.redTextColor`) and call it out for design
review.

**D6 — ASCII diagram vs. prose in the spec.** *Spec inconsistency to raise.* The diagram at
`product-spec.md:118-131` draws a connector under "Step 2" which appears to have no content,
while the prose at `:159-161` says empty steps render no connector. Implementation follows the
**prose** (content-driven), and reads the diagram as "Step 2 has collapsed content".

**D7 — `.update()` does not accept `type`.** Consistent with `type` being a creation-time visual
choice; `update()` keeps its `label`/`expanded`/`state` surface, and `CopyFrom` carries `type`
forward. If a reviewer wants it, it is a trivial follow-up.

**D8 — CSS-only hover/focus chevron.** Renders both icons and toggles visibility, rather than
adding `onFocus`/`onBlur` React state. Avoids re-renders and gets `:focus-visible` semantics for
free. Trade-off: the chevron node is always in the DOM (hidden), so unit tests should assert
visibility (`toBeVisible`) rather than presence.

**D9 — Dedicated E2E file instead of extending `st_expander.py` / `st_status.py`.** See §10.

---

## 10. Test strategy

### Python unit tests — `lib/tests/streamlit/elements/layouts_test.py`

Extend the existing parameterized cases rather than adding new classes.

- `:567-577` (`ExpanderTest.test_type_parameter`) → add `("step", BlockProto.Expandable.Type.STEP)`.
- `:579-582` (`test_invalid_type`) → keep; assert the message lists all three valid values.
- `:1523-1533` (status `test_type_parameter`) → add the `"step"` row.
- New tests:
  - `st.status("l", state=...)` sets `expandable.state` to the matching proto enum for all three states.
  - `st.expander("l", type="step")` leaves `expandable.state == STATE_UNDEFINED` (negative check).
  - `status.update(state="error")` re-sends both `expandable.icon` **and** `expandable.state`.
  - `status.update(state="bogus")` raises `StreamlitValueError` **and does not enqueue a message**
    (anti-regression: assert the forward-message queue length is unchanged).
  - `st.expander("l", type="step", icon="not-an-icon")` raises (proves `validate_icon_or_emoji`
    still runs in step mode — explicit #13918 review lesson).
  - `st.status("l", type="step")` inside a `with` block still auto-transitions to
    `COMPLETE` on exit (guards `__exit__`/`update()` interaction with the new field).

### Typing tests

- `lib/tests/streamlit/typing/expander_container_types.py` → `assert_type(expander("Test", type="step"), ExpanderContainer)`.
- `lib/tests/streamlit/typing/status_container_types.py:48-50` → add
  `assert_type(status("Test", type="step"), StatusContainer)`.

Reminder from `lib/streamlit/AGENTS.md`: these are mypy-only, everything inside
`if TYPE_CHECKING:`, no `import streamlit as st`, import from `LayoutsMixin()`.

### Other Python

- `lib/tests/streamlit/element_mocks.py:263-272` — `CONTAINER_ELEMENTS` needs **no** change; it
  enumerates commands, not parameter variants, and `expander`/`status` are already listed. (Checked:
  no public-API consistency test enumerates per-parameter values.)

### Frontend unit tests

`frontend/lib/src/components/elements/Expander/Expander.test.tsx` (new cases; the existing file
renders `<Expander>` directly with inline props, so each new case constructs its own
`BlockProto.Expandable`):

- `type=STEP` renders `stExpanderStep` and no border.
- `empty={true}` step: no connector (`queryByTestId("stExpanderStepConnector")` →
  `not.toBeInTheDocument()`), no `role="button"`/`aria-expanded`, clicking the header does not
  expand.
- `empty={false}` step: connector present, header is a disclosure control, `aria-expanded`
  flips on click.
- Icon precedence, as an `it.each` over `[state, icon] → expected icon value`:
  `RUNNING → spinner`, `COMPLETE → :material/check_circle:`, `ERROR → :material/error:`,
  `STATE_UNDEFINED + no icon → :material/circle:`, `icon set → user icon` (and the negative:
  a user icon set together with `RUNNING` still wins).
- `aria-label` is `"Loading data — running"` for `label="Loading data"`, `state=RUNNING`; and is
  absent for a plain expander step (negative).
- Chevron is not visible initially and becomes visible on `userEvent.hover(...)` /
  `.focus()` — use `toBeVisible()` / `not.toBeVisible()` since both nodes are in the DOM (D8).
- Regression: `type=DEFAULT` and `type=COMPACT` behavior is unchanged (existing tests must pass
  untouched).

`frontend/lib/src/components/core/Block/Block.test.tsx`:

- An expandable block with no children passes `empty` through and renders no connector; with
  children it does. This is the `node.isEmpty` contract the #13918 review called out.
- A `type=STEP` expandable block renders `[data-step="true"]` on the layout wrapper; a
  `type=DEFAULT` one does not (negative).

`frontend/lib/src/components/elements/Expander/useDetailsAnimation.test.ts` — update the
`isCompact` → `hasBorder` rename and add a case asserting `borderOffset` is 0 for step mode.

### E2E tests

**Recommendation: a new file pair, `e2e_playwright/st_expander_step_type.py` +
`e2e_playwright/st_expander_step_type_test.py`, covering *both* commands.**

Rationale (D9): the existing suites are index-addressed and would all have to be renumbered —
`st_expander_test.py:39-54` asserts `to_have_count(NUMBER_OF_EXPANDERS)` and snapshots by
`nth(0..N)`, and `st_status_test.py:27-44` asserts `to_have_count(14)` with 14 indexed
snapshots. Inserting step examples into `st_expander.py` / `st_status.py` would shift every
index and churn ~25 snapshots for no benefit. More importantly, the headline behavior here is
*adjacency between steps*, which needs a clean, controlled page. Both commands go in one file
(one browser load) because they render through the same `Block.Expandable` proto and the same
`Expander` component. Precedent for a supplementary per-element file already exists
(`st_expander_state.py`).

App script scenarios (wrap each group in `st.container(key=...)` so the test can target them
without `nth()`):

1. `steps_basic` — three consecutive `st.expander(..., type="step")`, first two with content,
   last empty. Covers the continuous connector and the empty terminator.
2. `steps_status` — `st.status(type="step")` in each of `running` / `complete` / `error`,
   plus one `.update()`-driven transition.
3. `steps_broken_chain` — step(content) → `st.write("interruption")` → step(content).
4. `steps_gap` — steps inside `st.container(gap="medium")` to prove the connector tracks a
   non-default gap.
5. `steps_scroll` — steps inside `st.container(height=300)` (the spec's scrollable example).
6. `steps_params` — `type="step"` combined with `expanded=True`, `icon=":material/bolt:"`,
   `width=300`, and `key=...`.

Test scenarios (one aggregated visual test + a few interaction tests, per `e2e_playwright/AGENTS.md`):

- `test_step_expanders_render_correctly` — `assert_snapshot` per group: `st_expander-step_basic`,
  `st_expander-step_status_states`, `st_expander-step_broken_chain`, `st_expander-step_custom_gap`,
  `st_expander-step_scrollable`, `st_expander-step_with_params`. Use `themed_app` for at least the
  basic group so light and dark connector colors are both covered. Keep each screenshotted region
  under 640px tall.
- `test_step_with_content_is_collapsible` — click the header, assert content becomes visible and
  `aria-expanded` flips; **negative**: clicking the empty step's header changes nothing and it
  exposes no `aria-expanded`.
- `test_step_hover_shows_chevron` — hover the header, expect the chevron visible and the state
  icon hidden; **negative**: before hovering, the chevron is not visible.
- `test_step_keyboard_activation` — focus the header via `Tab`, `Enter` toggles it, and the
  chevron is revealed on focus.
- `test_step_status_auto_transitions` — the `with st.status(type="step")` block ends up in the
  complete state.
- `test_step_screen_reader_label` — assert the accessible name is `"Loading data — running"`.

### Existing tests that need updating

| File | Why |
|---|---|
| `lib/tests/streamlit/elements/layouts_test.py:567-582`, `:1523-1538` | add the `"step"` parameterization; assert the widened error message |
| `lib/tests/streamlit/typing/expander_container_types.py`, `status_container_types.py` | add `type="step"` |
| `frontend/lib/src/components/elements/Expander/useDetailsAnimation.test.ts` | `isCompact` → `hasBorder` rename |
| `frontend/lib/src/components/elements/Expander/Expander.test.tsx` | new `empty` prop is required in the props factory |
| `frontend/lib/src/components/core/Block/Block.test.tsx` | `Expander` gains a required prop |

No snapshot churn is expected in `st_expander_test.py` / `st_status_test.py` as long as the
default and compact branches are left byte-identical — verify this explicitly, since the
`StyledDetails`/`StyledSummary`/`StyledDetailsPanel` refactor from a two-way `isCompact` flag to
a three-way type discriminator is the most likely source of an accidental regression.
