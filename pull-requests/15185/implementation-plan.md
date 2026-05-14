# st.grid Implementation Plan

## Summary of Feature Requirements

`st.grid` is a responsive multi-element layout container using native CSS Grid:

**Backend API** (`lib/streamlit/elements/layouts.py`):
```python
@gather_metrics("grid")
def grid(
    self,
    columns: Literal["auto"] | int = "auto",
    *,
    min_column_width: int | None = 220,
    gap: Gap | tuple[Gap | None, Gap | None] = "small",
    vertical_alignment: Literal["top", "center", "bottom"] = "top",
    border: bool = False,
    cell_height: Literal["content", "equal"] | int = "content",
    width: WidthWithoutContent = "stretch",
) -> DeltaGenerator
```

Plus extension: `grid.span(columns=N, rows=M)` for cursor-based cell spanning.

**Proto** (`proto/streamlit/proto/Block.proto`):
- `GridContainer` message with: max_columns, min_column_width_px, row_gap_config, column_gap_config, vertical_alignment, show_cell_border, cell_height_mode, cell_height_config
- For span support: row_span and column_span fields

**Frontend** (`frontend/lib/src/components/core/Block/`):
- New grid rendering in Block.tsx
- StyledGridContainerBlock and StyledGridCell styled components
- CSS Grid template calculation based on columns and min_column_width
- Cell vertical alignment, border, and height handling

## Relevant Existing Patterns

### Backend Layout Pattern
**File**: `lib/streamlit/elements/layouts.py`
- Lines 398-628: `columns()` method shows standard layout container pattern
- Lines 104-396: `container()` method shows full parameter handling
- Pattern: `@gather_metrics` decorator → validate params → create `BlockProto` → call `self.dg._block(block_proto)`

### Gap and Height Configuration
**Files**: 
- `lib/streamlit/elements/lib/layout_utils.py` (lines 44-62)
- `proto/streamlit/proto/GapSize.proto`
- `proto/streamlit/proto/HeightConfig.proto`
- Pattern: `get_gap_size()` converts Gap strings to proto enum values

### Proto Block Structure
**File**: `proto/streamlit/proto/Block.proto`
- Lines 24-36: `oneof type` contains block variants
- Line 179: Next available field ID is 17
- Pattern: Each block type gets dedicated message

### Frontend Block Rendering
**File**: `frontend/lib/src/components/core/Block/Block.tsx`
- Lines 420-435: Column rendering example
- Pattern: Extract proto fields → compute styles → render StyledComponent

### Styled Components
**File**: `frontend/lib/src/components/core/Block/styled-components.ts`
- Lines 151-196: `StyledColumn` for theme styling, borders, alignment
- Lines 28-52: `translateGapWidth()` for gap translation
- Lines 255-294: `StyledFlexContainerBlock` for multi-prop component

## Files to Create or Modify

### Backend:
1. **`lib/streamlit/elements/layouts.py`** - Add `grid()` method to LayoutsMixin
2. **`lib/streamlit/elements/lib/layout_utils.py`** - Add CellHeight type alias if needed
3. **`lib/tests/streamlit/elements/layouts_test.py`** - Add GridTest class

### Proto:
1. **`proto/streamlit/proto/Block.proto`** - Add GridContainer message and field 17

### Frontend:
1. **`frontend/lib/src/components/core/Block/Block.tsx`** - Add grid branch
2. **`frontend/lib/src/components/core/Block/styled-components.ts`** - Add StyledGridContainer, StyledGridCell
3. **`frontend/lib/src/components/core/Block/Block.test.tsx`** - Add grid tests

### E2E:
1. **`e2e_playwright/st_grid_test.py`** - E2E tests
2. **`e2e_playwright/st_grid.py`** - Test app

## Implementation Steps

### Phase 1: Protocol Buffer
1. Add `GridContainer` message to `Block.proto` with all fields
2. Add field ID 17 for grid_container in oneof type
3. Run `make protobuf`

### Phase 2: Backend Implementation
1. Add `grid()` method to `LayoutsMixin`:
   - Validate columns (positive int or "auto")
   - Validate min_column_width 
   - Validate gap, vertical_alignment, cell_height
   - Create BlockProto with grid_container fields
   - Return DeltaGenerator
2. Implement `span()` extension method (returns container with span metadata)
3. Add unit tests

### Phase 3: Frontend - Styled Components
1. Add `StyledGridContainerBlock` with CSS Grid setup
2. Add `StyledGridCell` for individual cells
3. Add helper for computing grid-template-columns

### Phase 4: Frontend - Block Rendering
1. Add grid branch in `Block.tsx`
2. Extract gridContainer config from BlockProto
3. Calculate CSS grid template based on columns/min_column_width
4. Handle cell spanning via grid-column/grid-row CSS

### Phase 5: Testing
1. Backend unit tests for all parameters and validation
2. Frontend unit tests for rendering and CSS computation
3. E2E tests for responsive behavior and visual regression

## Key Decisions

1. **CSS Grid vs Flexbox**: CSS Grid provides native 2D layout, better responsive behavior with `auto-fit`/`minmax()`

2. **"auto" Columns**: Uses `repeat(auto-fit, minmax(min_column_width, 1fr))` for pure CSS responsive behavior

3. **Cell Height Options**:
   - `"content"`: Natural height via `grid-auto-rows: auto`
   - `"equal"`: Equal rows via `grid-auto-rows: 1fr`
   - `int`: Fixed pixel height via `grid-auto-rows: Npx`

4. **Span Implementation**: `grid.span()` returns a container that applies `grid-column: span N` / `grid-row: span N` CSS

5. **Gap Configuration**: Proto has separate row/column gap configs; backend accepts tuple syntax

## Test Strategy

### Backend Unit Tests:
- Valid default proto creation
- columns="auto" and columns=int validation
- Invalid parameters raise errors
- Tuple gaps marshal correctly
- border and cell_height marshal correctly

### Frontend Unit Tests:
- Grid renders with correct CSS
- Column template computed correctly for auto/fixed modes
- Cell borders, alignment, height applied
- Span values applied to grid-column/grid-row

### E2E Tests:
- Grid wraps from 4→2→1 columns at viewport widths
- Last incomplete row doesn't reserve empty cells
- cell_height gives visually equal cards
- Nested containers work correctly
