# Implementation Plan: Move Arrow-Derived Data Models from ElementNode to Components

## Summary of Feature Requirements

Move `Quiver` construction and Vega-Lite wrapper creation from `ElementNode` into `Table`, `DataFrame`, and `ArrowVegaLiteChart` components. The goal is to:

1. Decouple the render-tree from dataframe/table/chart data models
2. Keep `Quiver` immutable (no mutable chunk APIs)
3. Prepare the architecture for future lazy dataframe loading
4. Maintain referential stability using `elementHash` as a memoization key

### Key Changes

1. Stop passing `node.quiverElement` and `node.vegaLiteChartElement` from `ElementNodeRenderer`
2. Pass the proto plus `node.elementHash` to the components
3. Construct `Quiver` and Vega-Lite wrapper inside components with `useMemo`
4. Remove `ElementNode`'s derived-data caches and `withPreservedDerivations()`
5. Keep `Quiver` immutable

---

## Current Implementation Analysis

### ElementNode (frontend/lib/src/render-tree/ElementNode.ts)

The `ElementNode` class currently:

- Has lazy cached properties `lazyQuiverElement` and `lazyVegaLiteChartElement`
- Provides getters `quiverElement` and `vegaLiteChartElement` that lazily construct these objects
- Has a `withPreservedDerivations()` method that creates a new `ElementNode` while preserving the lazy caches
- The caches are used to avoid re-parsing Arrow data when element payloads are reused

**Key code paths:**

```typescript
// ElementNode.ts - lines 50-52
private lazyQuiverElement?: Quiver
private lazyVegaLiteChartElement?: VegaLiteChartElement

// ElementNode.ts - lines 103-122 (quiverElement getter)
public get quiverElement(): Quiver {
  if (this.lazyQuiverElement !== undefined) {
    return this.lazyQuiverElement
  }
  // ... construct new Quiver from proto
  this.lazyQuiverElement = toReturn
  return toReturn
}

// ElementNode.ts - lines 82-101 (withPreservedDerivations)
public withPreservedDerivations(...): ElementNode {
  const newNode = new ElementNode(...)
  newNode.lazyQuiverElement = this.lazyQuiverElement
  newNode.lazyVegaLiteChartElement = this.lazyVegaLiteChartElement
  return newNode
}
```

### AppRoot (frontend/lib/src/render-tree/AppRoot.ts)

The `AppRoot.applyDelta()` method:

- Uses `canReuseElementPayload()` to check if an existing node's payload can be reused based on `elementHash`
- Calls `existingNode.withPreservedDerivations()` when reusing payloads (lines 426-435)

### ElementNodeRenderer (frontend/lib/src/components/core/Block/ElementNodeRenderer.tsx)

Currently passes derived data to components:

```typescript
// Line 283-289 (table case)
case "table": {
  return (
    <Table
      element={tableProto}
      data={node.quiverElement}  // <-- Accesses lazy cache
      ...
    />
  )
}

// Line 693-700 (dataframe case)
case "dataframe": {
  return (
    <ArrowDataFrame
      element={dataframeProto}
      data={node.quiverElement}  // <-- Accesses lazy cache
      ...
    />
  )
}

// Line 703-736 (vegaLiteChart case)
case "vegaLiteChart": {
  const vegaLiteElement = node.vegaLiteChartElement  // <-- Accesses lazy cache
  return (
    <ArrowVegaLiteChart
      element={vegaLiteElement}
      ...
    />
  )
}
```

### Component Props

**Table (frontend/lib/src/components/elements/Table/Table.tsx):**
```typescript
export interface TableProps {
  element: TableProto
  data: Quiver
  widthConfig?: streamlit.IWidthConfig | null
  heightConfig?: streamlit.IHeightConfig | null
}
```

**DataFrame (frontend/lib/src/components/widgets/DataFrame/DataFrame.tsx):**
```typescript
export interface DataFrameProps {
  element: DataframeProto
  data: Quiver
  disabled: boolean
  widgetMgr: WidgetStateManager | undefined
  disableFullscreenMode?: boolean
  fragmentId?: string
  customToolbarActions?: React.ReactNode[]
  widthConfig?: streamlit.IWidthConfig | null
  heightConfig?: streamlit.IHeightConfig | null
}
```

**ArrowVegaLiteChart (frontend/lib/src/components/elements/ArrowVegaLiteChart/ArrowVegaLiteChart.tsx):**
```typescript
export interface Props {
  element: VegaLiteChartElement  // Already a wrapper type, not the proto
  widgetMgr: WidgetStateManager
  fragmentId?: string
  disableFullscreenMode?: boolean
  widthConfig: streamlit.IWidthConfig | null | undefined
  heightConfig: streamlit.IHeightConfig | null | undefined
}
```

---

## Relevant Existing Patterns

### useMemo for Data Transformation

The codebase already uses `useMemo` extensively for data transformation and parsing:

- `StreamlitMarkdown.tsx:1171`: `useMemo(() => { ... }, [source])` for processing markdown source
- `SanitizedHtml.tsx:35`: `useMemo(() => sanitizeHtmlString(body), [body])` for HTML sanitization
- Various components use `useMemo` for expensive computations

### elementHash for Memoization

The `elementHash` is already used in the render-tree for content-based deduplication:

- `AppRoot.ts:52-66`: `canReuseElementPayload()` checks `elementHash` match
- `ElementNode.ts:57`: `elementHash?: string` stored on the node

### Component-Owned Parsing Examples

While there aren't direct examples of `useMemo(() => new Quiver(...))`, the pattern of component-owned parsing is established:

- `BidiComponentContextProvider.tsx:99`: `useMemo(() => { ... JSON.parse ... })`
- Components own their data transformation via `useMemo`

---

## Files to Modify

### Primary Changes

1. **frontend/lib/src/render-tree/ElementNode.ts**
   - Remove `lazyQuiverElement` and `lazyVegaLiteChartElement` private fields
   - Remove `quiverElement` and `vegaLiteChartElement` getters
   - Remove `withPreservedDerivations()` method
   - Keep `elementHash` property

2. **frontend/lib/src/render-tree/AppRoot.ts**
   - Remove call to `existingNode.withPreservedDerivations()` in `addElement()`
   - Simplify to always create new `ElementNode` (payload reuse still works via `elementHash`)

3. **frontend/lib/src/components/core/Block/ElementNodeRenderer.tsx**
   - Modify `table` case: pass `tableProto` and `node.elementHash` instead of `node.quiverElement`
   - Modify `dataframe` case: pass `dataframeProto` and `node.elementHash` instead of `node.quiverElement`
   - Modify `vegaLiteChart` case: pass `vegaLiteProto` and `node.elementHash` instead of `node.vegaLiteChartElement`

4. **frontend/lib/src/components/elements/Table/Table.tsx**
   - Update `TableProps` to accept `arrowData` (from proto) and `elementHash` instead of `data: Quiver`
   - Add `useMemo` to construct `Quiver` from `arrowData`, keyed on `elementHash`

5. **frontend/lib/src/components/widgets/DataFrame/DataFrame.tsx**
   - Update `DataFrameProps` to accept raw proto data and `elementHash` instead of `data: Quiver`
   - Add `useMemo` to construct `Quiver` from proto data, keyed on `elementHash`

6. **frontend/lib/src/components/elements/ArrowVegaLiteChart/ArrowVegaLiteChart.tsx**
   - Update `Props` to accept `VegaLiteChartProto` and `elementHash` instead of `VegaLiteChartElement`
   - Add `useMemo` to construct `VegaLiteChartElement` wrapper, keyed on `elementHash`

7. **frontend/lib/src/components/elements/ArrowVegaLiteChart/arrowUtils.ts**
   - May need a new utility function to create `VegaLiteChartElement` from proto (currently done in `ElementNode.vegaLiteChartElement` getter)

### Test File Updates

1. **frontend/lib/src/render-tree/ElementNode.test.ts** (if exists)
   - Remove tests for `quiverElement`, `vegaLiteChartElement`, `withPreservedDerivations()`

2. **frontend/lib/src/render-tree/AppRoot.test.ts**
   - Update tests that rely on `withPreservedDerivations()` behavior

3. **frontend/lib/src/render-tree/test-utils.ts**
   - Update `table()`, `dataframe()`, `vegaLiteChart()` test utilities if needed

4. **frontend/lib/src/components/elements/Table/Table.test.tsx**
   - Update `getProps()` to provide `arrowData` and `elementHash` instead of `data: Quiver`

5. **frontend/lib/src/components/widgets/DataFrame/DataFrame.test.tsx**
   - Update `getProps()` to provide raw proto data and `elementHash` instead of `data: Quiver`

6. **frontend/lib/src/components/elements/ArrowVegaLiteChart/ArrowVegaLiteChart.test.tsx**
   - Update `getProps()` to provide proto and `elementHash` instead of `VegaLiteChartElement`

7. **frontend/lib/src/components/core/Block/ElementNodeRenderer.test.tsx**
   - Update any tests that mock or verify `quiverElement`/`vegaLiteChartElement` access

---

## Implementation Steps

### Phase 1: Create Utility Functions

1. **Create `createVegaLiteChartElement()` utility in `arrowUtils.ts`**
   - Extract the logic from `ElementNode.vegaLiteChartElement` getter
   - Function signature: `(proto: VegaLiteChartProto) => VegaLiteChartElement`

### Phase 2: Update Components (One at a Time)

For each component, follow this order to minimize breaking changes:

#### 2a. Update Table Component

1. Update `TableProps` interface:
   ```typescript
   export interface TableProps {
     element: TableProto
     elementHash?: string  // For memoization
     widthConfig?: streamlit.IWidthConfig | null
     heightConfig?: streamlit.IHeightConfig | null
   }
   ```

2. Add `useMemo` inside `Table`:
   ```typescript
   const data = useMemo(() => {
     const arrowData = element.arrowData as IArrowData
     return new Quiver(arrowData)
   }, [elementHash])  // Only re-parse when elementHash changes
   ```

3. Update `ElementNodeRenderer.tsx` table case to pass `elementHash`

4. Update `Table.test.tsx`

#### 2b. Update DataFrame Component

1. Update `DataFrameProps` interface similarly

2. Add `useMemo` for `Quiver` construction

3. Update `ElementNodeRenderer.tsx` dataframe case

4. Update `DataFrame.test.tsx`

#### 2c. Update ArrowVegaLiteChart Component

1. Update `Props` to accept `VegaLiteChartProto` instead of `VegaLiteChartElement`

2. Add `useMemo` to construct wrapper:
   ```typescript
   const vegaLiteElement = useMemo(
     () => createVegaLiteChartElement(proto),
     [elementHash]
   )
   ```

3. Update `ElementNodeRenderer.tsx` vegaLiteChart case

4. Update `ArrowVegaLiteChart.test.tsx`

### Phase 3: Remove ElementNode Caches

1. Remove from `ElementNode.ts`:
   - `lazyQuiverElement` private field
   - `lazyVegaLiteChartElement` private field
   - `quiverElement` getter
   - `vegaLiteChartElement` getter
   - `withPreservedDerivations()` method

2. Update `AppRoot.ts`:
   - Remove `existingNodeForDerivations` parameter from `addElement()`
   - Simplify `applyDelta()` to not call `withPreservedDerivations()`

3. Update render-tree tests

### Phase 4: Final Cleanup

1. Run full test suite: `make check`
2. Verify no TypeScript errors: `make frontend-types`
3. Manual testing with `make debug` for Table, DataFrame, and VegaLiteChart

---

## Key Decisions and Trade-offs

### 1. Use `elementHash` as memoization key (not proto reference)

**Decision:** Use `elementHash` as the `useMemo` dependency instead of the proto object reference.

**Rationale:**
- Proto objects always have new references on each rerun (even if content is identical)
- `elementHash` provides content-based deduplication
- Matches the existing pattern in `AppRoot.canReuseElementPayload()`

**Trade-off:** If `elementHash` is undefined (should not happen for table/dataframe/chart), the component will re-parse on every render. This is acceptable as a fallback.

### 2. Keep Quiver Immutable

**Decision:** Do not add mutable chunk APIs to `Quiver`.

**Rationale:**
- Immutability simplifies reasoning about state
- Future lazy loading will use a separate hook/state mechanism, not mutable `Quiver`
- Matches React's principles

### 3. Parse on Render vs. Effect

**Decision:** Use `useMemo` for parsing (during render), not `useEffect`.

**Rationale:**
- Parsing is a pure transformation of props
- No side effects required
- Follows "You Might Not Need an Effect" React guidelines
- Matches existing patterns in the codebase

### 4. Component Boundary for Mode Switching

**Decision:** If future lazy loading needs different hooks for eager vs lazy modes, use a keyed child component boundary rather than conditionally calling different hooks.

**Rationale:**
- Preserves React's Rules of Hooks (hooks called unconditionally)
- Already noted in CLAUDE.md learnings

### 5. Accept Minor Re-parsing on Rare Remounts

**Decision:** Accept that reparsing will occur on rare React remounts (when component unmounts and remounts).

**Rationale:**
- The render-tree cache's unique benefit was preserving parsed data across rare React remounts
- Profiling has not shown this to be a significant performance issue
- Component-owned parsing via `useMemo` handles the common case of reruns efficiently

---

## Test Strategy

### Unit Tests

1. **Table.test.tsx**
   - Test that `Quiver` is constructed from `element.arrowData`
   - Test that changing `elementHash` triggers re-parsing
   - Test that same `elementHash` does not re-parse (verify via mock/spy on `Quiver` constructor)

2. **DataFrame.test.tsx**
   - Similar tests to Table
   - Verify `Quiver` is passed correctly to `useDataLoader` and other hooks

3. **ArrowVegaLiteChart.test.tsx**
   - Test that `VegaLiteChartElement` is constructed correctly
   - Test memoization behavior with `elementHash`

4. **ElementNode.test.ts** (removal tests)
   - Remove tests for removed methods/getters
   - Verify `ElementNode` no longer has caching responsibility

5. **AppRoot.test.ts**
   - Update tests that verify `withPreservedDerivations()` behavior
   - Verify `elementHash` is still used for payload reuse (at the element level, not derivation level)

### Integration Tests

1. **ElementNodeRenderer.test.tsx**
   - Verify correct props are passed to Table, DataFrame, ArrowVegaLiteChart
   - Verify `elementHash` is forwarded

### E2E Tests

No new E2E tests required. Existing E2E tests for `st.table`, `st.dataframe`, and `st.line_chart`/`st.bar_chart`/etc. should continue to pass.

Run existing E2E tests to verify:
- `make run-e2e-test st_table_test.py`
- `make run-e2e-test st_dataframe_test.py`
- `make run-e2e-test st_vega_lite_chart_test.py`

### Manual Testing Checklist

1. Table (`st.table`)
   - [ ] Renders correctly on initial load
   - [ ] Updates correctly when data changes
   - [ ] Handles empty tables
   - [ ] Works with Pandas Styler

2. DataFrame (`st.dataframe`, `st.data_editor`)
   - [ ] Renders correctly on initial load
   - [ ] Sorting works
   - [ ] Selection works
   - [ ] Editing works (data_editor)
   - [ ] Large tables (>150k rows) work

3. VegaLite Charts (`st.line_chart`, `st.bar_chart`, `st.altair_chart`, etc.)
   - [ ] Renders correctly on initial load
   - [ ] Updates correctly when data changes
   - [ ] "Show data" toggle works
   - [ ] Selections work (when enabled)

---

## Risks and Mitigations

### Risk 1: Performance Regression

**Risk:** Re-parsing Arrow data on every rerun could be slower than the cached approach.

**Mitigation:**
- `useMemo` with `elementHash` key ensures re-parsing only happens when content actually changes
- The previous caching mechanism also re-parsed when content changed (via `withPreservedDerivations`)
- If profiling shows issues, we can optimize `Quiver` parsing itself

### Risk 2: Breaking Changes to Component APIs

**Risk:** Changing component props could break external consumers (unlikely, but possible).

**Mitigation:**
- Components are internal to Streamlit library
- Changes are additive (adding `elementHash`) and removing internal props (`data`, `element` type change)
- Full test coverage ensures no regressions

### Risk 3: elementHash Unavailable

**Risk:** `elementHash` might be undefined in some edge cases.

**Mitigation:**
- Fall back to using proto reference as dependency if `elementHash` is undefined
- Log warning in development mode if this happens unexpectedly
- Investigate and fix the source if it becomes common

---

## Definition of Done

- [ ] `ElementNode` no longer has `quiverElement`, `vegaLiteChartElement`, or `withPreservedDerivations()`
- [ ] `Table`, `DataFrame`, and `ArrowVegaLiteChart` construct their own `Quiver`/wrapper via `useMemo`
- [ ] `ElementNodeRenderer` passes `elementHash` to these components
- [ ] All unit tests pass (`make frontend-tests`)
- [ ] TypeScript compiles without errors (`make frontend-types`)
- [ ] Linting passes (`make frontend-lint`)
- [ ] E2E tests pass for affected components
- [ ] Manual testing completed for Table, DataFrame, and VegaLite charts
