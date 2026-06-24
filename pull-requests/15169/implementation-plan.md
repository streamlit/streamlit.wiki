# st.skeleton() Implementation Plan

## Feature Requirements Summary

Implement a public `st.skeleton()` command that supports two distinct modes:

1. **Standalone Mode** (like `st.empty()`)
   - Returns a replaceable `DeltaGenerator` immediately
   - Shows a skeleton placeholder element
   - Can replace content via direct method calls or `with` notation
   - No delay before showing

2. **Context Manager Mode** (like `st.spinner()`)
   - Used with `with` statement
   - Includes 0.5 second delay before showing (prevents flicker for fast operations)
   - Uses transient elements that auto-clear on `__exit__`
   - Does not show if operation completes too quickly

3. **Dimension Parameters**
   - `width`: `int` or `"stretch"` - validated via `HeightConfig`/`WidthConfig`
   - `height`: `int` or `"stretch"` - validated via `HeightConfig`/`WidthConfig`
   - Optional parameters, when not provided use reasonable defaults

---

## Key Patterns Found in Codebase

### 1. Existing `_skeleton()` Internal Command
- **Location**: `/lib/streamlit/elements/empty.py` (lines 102-125)
- **Current Status**: Already partially implemented as internal method
- **Pattern Used**: 
  - Simple enqueue pattern like `st.empty()`
  - Returns replaceable `DeltaGenerator`
  - Parameters: `height` (optional `int`)
  - Creates `SkeletonProto()` and enqueues with `_enqueue("skeleton", skeleton_proto)`
- **Key Code**:
  ```python
  @gather_metrics("_skeleton")
  def _skeleton(self, *, height: int | None = None) -> DeltaGenerator:
      skeleton_proto = SkeletonProto()
      if height:
          skeleton_proto.height = height
      return self.dg._enqueue("skeleton", skeleton_proto)
  ```

### 2. `st.empty()` Implementation Pattern (Standalone Mode Model)
- **Location**: `/lib/streamlit/elements/empty.py` (lines 28-100)
- **Pattern**: 
  - Simple mixin method on `EmptyMixin`
  - Creates empty proto
  - Enqueues with `_enqueue("empty", empty_proto)`
  - Returns `DeltaGenerator` for replacement
  - No delay, shows immediately
- **Key Characteristics**:
  - Immediate display
  - Replaceable container
  - Part of `DeltaGenerator` via mixin

### 3. `st.spinner()` Implementation Pattern (Context Manager Mode Model)
- **Location**: `/lib/streamlit/elements/spinner.py` (full file)
- **Key Pattern Features**:
  - `@contextlib.contextmanager` decorator (lines 40-144)
  - Uses `_transient()` method for transient elements (line 112)
  - 0.5 second delay with threading timer (lines 34-36, 132-134)
  - Threading lock to prevent race conditions (line 122)
  - Returns `ForwardMsg` from create/clear functions
  - Uses `enqueue_message()` directly (lines 130, 143)
  - `layout_config` created with `create_layout_config()` (line 100)
  - Width parameter support with validation (lines 47, 100)
- **Key Code Structure**:
  ```python
  @contextlib.contextmanager
  def spinner(..., width: Width = "content") -> Iterator[None]:
      layout_config = create_layout_config(width=width, allow_content_width=True)
      # ... proto setup ...
      
      try:
          create_transient, clear_transient = self.dg._transient(
              element_proto, layout_config=layout_config
          )
      except NoSessionContext:
          yield
          return
      
      # Timer-based delayed display with 0.5s delay
      timer = threading.Timer(DELAY_SECS, set_message)
      add_script_run_ctx(timer)
      timer.start()
      
      try:
          yield
      finally:
          timer.cancel()
          enqueue_message(clear_transient())
  ```

### 4. `StatusContainer` Pattern (Mutable Container with Context Manager)
- **Location**: `/lib/streamlit/elements/lib/mutable_status_container.py` (lines 41-196)
- **Pattern Features**:
  - Extends `DeltaGenerator` class
  - Custom `__enter__()` returns `Self` (line 169-174)
  - Custom `__exit__()` with state management (lines 176-196)
  - Manual proto management via `_current_proto`, `_delta_path`, `_current_state` (lines 104-106)
  - `ForwardMsg` construction with `metadata.delta_path` and `delta.add_block`
  - Direct message enqueueing via `enqueue_message(msg)` (line 167)
  - Not used for `st.skeleton()` but shows advanced pattern

### 5. Layout Utils Patterns
- **Location**: `/lib/streamlit/elements/lib/layout_utils.py` (lines 65-295)
- **Key Functions**:
  - `create_layout_config()` (lines 88-152): Validates and creates `LayoutConfig` with width/height
  - `validate_width()` (lines 155-181): Validates width as `int` or `"stretch"` or `"content"`
  - `validate_height()` (lines 184-199+): Validates height as `int` or `"stretch"` or `"content"`
  - `get_width_config()` (lines 260-270): Converts width to `WidthConfig` proto
  - `get_height_config()` (lines 273-283): Converts height to `HeightConfig` proto
- **Type Aliases**:
  ```python
  WidthWithoutContent: TypeAlias = int | Literal["stretch"]
  Width: TypeAlias = int | Literal["stretch", "content"]
  ```

### 6. Transient Elements Pattern
- **Location**: `/lib/streamlit/delta_generator.py` (lines 628-688)
- **Key Method**: `_transient()` (lines 628-688)
- **How It Works**:
  - Takes `element_proto` and optional `layout_config`
  - Returns tuple of `(create_transient, clear_transient)` functions
  - Manages transient cursor with delta path and transient index
  - Uses threading lock for thread safety
  - Creates transient element messages with `new_transient` field
  - Applies width/height configs to element proto before storing
  - Used by `st.spinner()` for delayed, auto-clearing displays
- **Usage Pattern** (from spinner):
  ```python
  create_transient, clear_transient = self.dg._transient(
      element_proto, layout_config=layout_config
  )
  # Later, to show:
  enqueue_message(create_transient())
  # To clear:
  enqueue_message(clear_transient())
  ```

### 7. Protobuf Definition
- **Location**: `/proto/streamlit/proto/Skeleton.proto` (lines 1-30)
- **Current Definition**:
  ```proto
  message Skeleton {
    enum SkeletonStyle {
      ELEMENT = 0;
      APP = 1;  // internal-only
    }
    SkeletonStyle style = 1;
    optional int32 height = 2;
  }
  ```
- **Required Updates**:
  - Add `width_config` field for width handling
  - Add `height_config` field for height handling (optional int32 is insufficient)
  - Keep `style` field but only ELEMENT will be public
  - Update to use `HeightConfig` and `WidthConfig` imports

### 8. Frontend Skeleton Implementation
- **Location**: `/frontend/lib/src/components/elements/Skeleton/`
- **Existing Components**:
  - `Skeleton.tsx` (lines 24-40): Main component, delegates to `AppSkeleton` or `SquareSkeleton`
  - `AppSkeleton.tsx` (lines 31-52): App-level skeleton with 500ms delay
  - `styled-components.ts`: Styled components for skeleton visuals
- **Existing Tests**:
  - `Skeleton.test.tsx`: Tests immediate rendering of ELEMENT style
  - `AppSkeleton.test.tsx`: Tests delayed rendering of APP style
- **No Changes Needed** for basic implementation - existing frontend already supports width/height via proto

### 9. Public API Exposure
- **Location**: `/lib/streamlit/__init__.py` (line 209)
- **Current Pattern**: Commands are exposed as `command_name = _main.command_name`
- **For `st.skeleton()`**: Will need to add similar line in `__init__.py`
- **DeltaGenerator Integration**: 
  - Commands come from mixins on `DeltaGenerator` class (line 181+)
  - `EmptyMixin` and `SpinnerMixin` are included in inheritance chain
  - Need to create `SkeletonMixin` with both modes

---

## Files to Create/Modify

### Backend (Python)

#### 1. **Modify**: `/lib/streamlit/elements/empty.py`
- **Action**: Add context manager mode to existing `_skeleton()` method
- **Changes**:
  - Keep `_skeleton()` as standalone mode (already exists)
  - Add new public `skeleton()` method as context manager
  - Add width/height parameter validation
  - Use `create_layout_config()` and `_transient()` pattern

#### 2. **Create**: `/lib/streamlit/elements/skeleton.py` (Alternative: Keep in empty.py)
- **Recommendation**: Create new file for clarity
- **Content**:
  - Import necessary modules (contextlib, threading, layout_utils, proto, transient)
  - Create `SkeletonMixin` class with both methods:
    - `skeleton()`: Public context manager mode
    - `_skeleton()`: Internal standalone mode (move from empty.py)
  - Implement width/height parameter handling
  - Use 0.5 second delay and transient elements for context manager

#### 3. **Modify**: `/lib/streamlit/elements/__init__.py`
- **Action**: Add import for new `SkeletonMixin`
- **Changes**: Import and potentially re-export if following pattern

#### 4. **Modify**: `/lib/streamlit/delta_generator.py`
- **Action**: Add `SkeletonMixin` to `DeltaGenerator` inheritance
- **Changes**: Add to mixin list (line 181+)

#### 5. **Modify**: `/lib/streamlit/__init__.py`
- **Action**: Expose `skeleton` as public command
- **Changes**: Add line like `skeleton = _main.skeleton` in appropriate location

### Proto

#### 6. **Modify**: `/proto/streamlit/proto/Skeleton.proto`
- **Action**: Add width_config and height_config fields
- **Changes**:
  ```proto
  import "streamlit/proto/WidthConfig.proto";
  import "streamlit/proto/HeightConfig.proto";
  
  message Skeleton {
    enum SkeletonStyle {
      ELEMENT = 0;
      APP = 1;
    }
    SkeletonStyle style = 1;
    optional int32 height = 2;  // Keep for backward compatibility
    WidthConfig width_config = 3;
    HeightConfig height_config = 4;
  }
  ```
- **Post-Update**: Run `make protobuf` to regenerate Python bindings

### Tests

#### 7. **Create**: `/lib/tests/streamlit/skeleton_test.py`
- **Content**:
  - Unit tests for standalone mode (returns DeltaGenerator)
  - Unit tests for context manager mode
  - Tests for width/height parameter handling
  - Tests for 0.5s delay with mocked timers
  - Tests for transient element clearing on exit
  - Tests for exception handling in context manager
  - Tests for parameter validation

#### 8. **Modify**: `/lib/tests/streamlit/elements/empty_test.py`
- **Action**: Add tests for new public `skeleton()` method (optional, can go in new file)
- **Changes**: Add tests mirroring existing `_skeleton()` tests

#### 9. **Create**: `/e2e_playwright/st_skeleton.py`
- **Content**: Streamlit app demonstrating both modes
  - Standalone mode with replaceable content
  - Context manager mode with delay
  - Width/height parameters
  - Multiple skeleton elements

#### 10. **Create**: `/e2e_playwright/st_skeleton_test.py`
- **Content**: Playwright E2E tests
  - Test standalone mode immediate display
  - Test context manager mode 0.5s delay
  - Test replacement in standalone mode
  - Test auto-clear in context manager mode
  - Test width/height rendering
  - Snapshot tests for visual verification

### Frontend (Optional, minimal changes)

#### 11. **Modify**: `/frontend/lib/src/components/elements/Skeleton/Skeleton.tsx`
- **Action**: Ensure width_config and height_config are applied to element
- **Changes**: Apply width/height configs from proto to styled component (similar to spinner)

---

## Implementation Steps (In Order)

### Phase 1: Setup and Proto Updates
1. **Step 1**: Update `Skeleton.proto` with width_config and height_config fields
2. **Step 2**: Run `make protobuf` to regenerate Python bindings
3. **Step 3**: Update proto imports in Python

### Phase 2: Backend Implementation
4. **Step 4**: Create `/lib/streamlit/elements/skeleton.py` with `SkeletonMixin` class
   - Implement `skeleton()` as context manager with 0.5s delay using `_transient()`
   - Keep `_skeleton()` as standalone method or move from empty.py
   - Add width/height parameter support using `create_layout_config()`

5. **Step 5**: Update `/lib/streamlit/delta_generator.py`
   - Add `SkeletonMixin` to inheritance chain

6. **Step 6**: Update `/lib/streamlit/__init__.py`
   - Add `skeleton = _main.skeleton` to expose public API

### Phase 3: Unit Tests
7. **Step 7**: Create `/lib/tests/streamlit/skeleton_test.py`
   - Standalone mode tests
   - Context manager mode tests
   - Parameter validation tests
   - Delay and transient behavior tests

### Phase 4: Frontend Updates (Minimal)
8. **Step 8**: Update `/frontend/lib/src/components/elements/Skeleton/Skeleton.tsx` if needed
   - Ensure width/height configs are applied to DOM

### Phase 5: E2E Tests
9. **Step 9**: Create `/e2e_playwright/st_skeleton.py` test app

10. **Step 10**: Create `/e2e_playwright/st_skeleton_test.py`
    - Playwright tests for both modes
    - Snapshot tests for visual verification

### Phase 6: Documentation (Out of scope for this plan)
11. Docstring updates for public API
12. Public docs updates

---

## Key Implementation Decisions

### 1. Two Distinct API Surfaces (Resolving Dual-Mode Design)

**Problem**: How to support both standalone and context manager modes with different behavior?

**Decision**: 
- Create **separate public methods**:
  - `st.skeleton()`: Public context manager (mimics `st.spinner()`)
  - `placeholder._skeleton()`: Keep existing internal method for standalone mode
  
- **Rationale**:
  - Cleaner API separation
  - Prevents confusion between modes
  - Allows different defaults and behavior per mode
  - Follows Streamlit precedent (internal `_method` for variant behavior)

- **Alternative Considered**: Single method with mode parameter - rejected because it would be confusing and violate principle of explicit over implicit

### 2. Width/Height Configuration

**Decision**: Use `HeightConfig`/`WidthConfig` proto pattern (same as spinner, columns, etc.)

**Implementation**:
- Use `create_layout_config()` to validate inputs
- Apply configs via `element_proto.width_config.CopyFrom()` before enqueueing
- Support: `int` (pixels) and `"stretch"` for standalone mode
- Support: `int`, `"stretch"`, `"content"` for context manager mode (like spinner)

### 3. Transient vs Regular Elements

**Decision**: Use `_transient()` for context manager mode only

**Rationale**:
- Transient elements automatically clear on context exit
- Support 0.5s delay to prevent flicker
- Consistent with `st.spinner()` behavior
- Regular `_enqueue()` for standalone mode (simple, replaceable)

**Implementation**:
- Context manager: `self.dg._transient(element_proto, layout_config)`
- Standalone: `self.dg._enqueue("skeleton", skeleton_proto)`

### 4. Delay Mechanism

**Decision**: Use `threading.Timer` with 0.5 second delay (same as spinner)

**Implementation**:
```python
DELAY_SECS = 0.5
timer = threading.Timer(DELAY_SECS, set_message)
add_script_run_ctx(timer)  # Ensure timer runs in correct script context
timer.start()
try:
    yield
finally:
    timer.cancel()  # Cancel if operation completes quickly
    enqueue_message(clear_transient())
```

### 5. Error Handling in Context Manager

**Decision**: On exception, still clear the transient element (don't show skeleton error state)

**Implementation**:
- Catch all exceptions in `finally` block
- Clear transient on any exit path
- Let exceptions propagate naturally

---

## Test Strategy

### Unit Tests (`/lib/tests/streamlit/skeleton_test.py`)

**Standalone Mode Tests**:
- Test returns `DeltaGenerator`
- Test proto is enqueued correctly
- Test height parameter is applied
- Test width parameter is applied
- Test without parameters (defaults)
- Test can be used multiple times

**Context Manager Mode Tests**:
- Test context manager protocol
- Test uses `_transient()` method
- Test delay mechanism (mock timer)
- Test clears transient on exit (success case)
- Test clears transient on exception (error case)
- Test exception propagates
- Test width parameter
- Test height parameter
- Test width/height validation

**Integration Tests**:
- Test both modes can be used in same app
- Test placement in columns/tabs
- Test state persistence

### E2E Tests (`/e2e_playwright/st_skeleton_test.py`)

**Standalone Mode**:
- Skeleton displays immediately
- Skeleton can be replaced with content
- Skeleton can be cleared
- Multiple placeholders work independently

**Context Manager Mode**:
- Skeleton doesn't show immediately
- Skeleton shows after 0.5s
- Skeleton auto-clears on exit
- Skeleton doesn't show if operation < 0.5s

**Visual Verification**:
- Snapshot test for standalone skeleton appearance
- Snapshot test for different height values
- Snapshot test for different width values

**Responsive Tests**:
- Width "stretch" fills container
- Width as pixels respects value

---

## Key Files and Line References

| File | Purpose | Key Lines |
|------|---------|-----------|
| `/lib/streamlit/elements/empty.py` | Current `_skeleton()` implementation | 102-125 |
| `/lib/streamlit/elements/spinner.py` | Context manager pattern reference | 40-144 |
| `/lib/streamlit/elements/lib/layout_utils.py` | Layout config utilities | 88-152, 260-283 |
| `/lib/streamlit/delta_generator.py` | DeltaGenerator, mixin inheritance | 181-230, 628-688 |
| `/proto/streamlit/proto/Skeleton.proto` | Skeleton proto definition | 1-30 |
| `/lib/streamlit/__init__.py` | Public API exposure | 209 |
| `/frontend/lib/src/components/elements/Skeleton/Skeleton.tsx` | Frontend rendering | 24-40 |

---

## Risk Mitigation

### Risk 1: Confusion Between Standalone and Context Manager Modes
- **Mitigation**: Clear naming (`st.skeleton()` vs internal `_skeleton()`), comprehensive docstrings with examples

### Risk 2: Timer-Based Race Conditions
- **Mitigation**: Use threading locks (already done in `_transient()`), mock timers in unit tests

### Risk 3: Proto Compilation Failures
- **Mitigation**: Follow existing patterns, run `make protobuf` after changes, run full test suite

### Risk 4: Frontend Not Applying Width/Height
- **Mitigation**: Verify proto changes compile correctly, test visual rendering in E2E tests

---

## Success Criteria

1. ✓ `st.skeleton()` available as public API
2. ✓ Standalone mode returns replaceable `DeltaGenerator`
3. ✓ Context manager mode shows with 0.5s delay
4. ✓ Context manager auto-clears on exit
5. ✓ Width/height parameters work correctly
6. ✓ All unit tests pass (>95% coverage)
7. ✓ All E2E tests pass
8. ✓ No performance regression
9. ✓ Frontend renders skeletons with correct dimensions
10. ✓ Documentation complete with examples

---

## Timeline Estimate

- **Phase 1 (Setup)**: 15 min (proto updates)
- **Phase 2 (Backend)**: 45 min (implementation)
- **Phase 3 (Tests)**: 60 min (unit tests)
- **Phase 4 (Frontend)**: 15 min (minimal changes)
- **Phase 5 (E2E)**: 30 min (e2e tests)
- **Phase 6 (Polish)**: 15 min (lint, format, docs)

**Total**: ~3 hours of focused implementation work
