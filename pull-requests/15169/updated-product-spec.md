# st.skeleton() Product Specification (Updated)

*Updated based on implementation insights - May 2026*

## Overview

`st.skeleton()` is a loading placeholder command that displays an animated skeleton while content loads. This spec reflects the actual implemented behavior and design decisions made during development.

## API Signature

```python
st.skeleton(
    height: int | Literal["stretch"] = 100,
    *,
    width: int | Literal["stretch"] = "stretch",
) -> SkeletonPlaceholder
```

### Parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `height` | `int` \| `"stretch"` | `100` | Height in pixels or `"stretch"` to fill parent |
| `width` | `int` \| `"stretch"` | `"stretch"` | Width in pixels or `"stretch"` to fill parent |

### Returns

`SkeletonPlaceholder` - A placeholder object that can be used to replace the skeleton with content, or as a context manager.

## Usage Modes

### Standalone Mode (like `st.empty()`)

The skeleton displays **immediately** when `st.skeleton()` is called. The returned placeholder can be used to replace the skeleton with content.

```python
import streamlit as st
import time

# Skeleton shows immediately
placeholder = st.skeleton(height=200)

# Later, replace with actual content
time.sleep(2)
placeholder.dataframe({"col1": [1, 2, 3], "col2": [4, 5, 6]})
```

**Key behavior:**
- Skeleton is visible immediately upon creation
- Returns a `SkeletonPlaceholder` that wraps a `DeltaGenerator`
- Call any `st.*` method on the placeholder to replace the skeleton
- Multiple replacements are supported (each call replaces the previous content)

### Context Manager Mode (like `st.spinner()`)

When used as a context manager, the skeleton has a **0.5 second delay** before showing. If the block completes within 0.5s, no skeleton is ever displayed (preventing UI flicker for fast operations).

```python
import streamlit as st
import time

with st.skeleton(height=100):
    # Expensive computation
    time.sleep(2)  # Skeleton appears after 0.5s delay

# Skeleton auto-clears when block exits
st.success("Data loaded!")
```

**Key behavior:**
- 0.5 second delay before skeleton becomes visible (same as `st.spinner()`)
- Uses transient elements that auto-clear on block exit
- Clears on both normal exit and exceptions
- Content written inside the `with` block appears in the parent container, not inside the skeleton (same as `st.spinner()`)

## Design Decisions

### 1. Immediate Display in Standalone Mode

**Decision:** Show skeleton immediately when `st.skeleton()` is called.

**Rationale:**
- Consistent with `st.empty()` behavior - both create a visible placeholder immediately
- Users expect to see the skeleton right away when they call the function
- Makes the placeholder-replacement pattern intuitive

**Implementation:**
- `SkeletonPlaceholder.__init__()` calls `_enqueue("skeleton", ...)` immediately
- When used as context manager, `__enter__` clears this immediate skeleton and switches to transient mode with delay

### 2. Delayed Display in Context Manager Mode

**Decision:** Use 0.5 second delay (same as `st.spinner()`).

**Rationale:**
- Prevents UI flicker for operations that complete quickly
- Consistent with established `st.spinner()` pattern
- Users who wrap fast operations in `with st.skeleton()` don't see unnecessary visual noise

**Implementation:**
- Uses `threading.Timer` with `add_script_run_ctx()` to maintain script context
- Uses transient elements via `DeltaGenerator._transient()` for auto-clearing

### 3. Composition Pattern (Not Inheritance)

**Decision:** `SkeletonPlaceholder` wraps a `DeltaGenerator` via composition, delegating method calls via `__getattr__`.

**Rationale:**
- Avoids complex inheritance hierarchies
- Cleaner separation between placeholder behavior and DeltaGenerator API
- Easier to maintain and test
- Follows the principle "prefer composition over inheritance"

**Implementation:**
```python
class SkeletonPlaceholder:
    def __init__(self, parent, skeleton_proto, layout_config):
        self._dg = parent._enqueue("skeleton", skeleton_proto, layout_config=layout_config)
    
    def __getattr__(self, name):
        return getattr(self._dg, name)
```

### 4. Dual-Mode Transition

**Decision:** When entering context manager mode, clear the immediately-shown skeleton and switch to transient mode with delay.

**Rationale:**
- Standalone mode requires immediate display
- Context manager mode requires delayed, auto-clearing display
- The transition happens transparently in `__enter__`

**Implementation:**
```python
def __enter__(self):
    self._dg.empty()  # Clear immediate skeleton
    # Set up transient element with 0.5s delay timer
    self._create_transient, self._clear_transient = self._parent._transient(...)
    # Start timer...
```

### 5. Width/Height Defaults

**Decision:** `height=100` pixels, `width="stretch"` by default.

**Rationale:**
- `height=100` provides a reasonable visible placeholder without being intrusive
- `width="stretch"` makes the skeleton fill available space, which is the common use case
- "content" width is not supported (skeleton has no inherent content width)

### 6. Internal vs User-Facing Skeletons

**Decision:** Separate internal skeleton components from user-facing `st.skeleton()`.

**Rationale:**
- Internal skeletons (Suspense fallbacks, custom component loading states) have different requirements
- `AppSkeleton` (app loading) remains internal-only with its own styling
- `SquareSkeleton` styled-component is used internally for loading states
- User-facing `Skeleton.tsx` renders the public `st.skeleton()` element

**Implementation:**
- Frontend `Skeleton.tsx` handles user-facing skeletons (ELEMENT style)
- `AppSkeleton.tsx` handles app-level loading (APP style, internal only)
- `SquareSkeleton` styled-component used in `ElementContainer` Suspense fallbacks
- `ComponentInstance.tsx` uses `SquareSkeleton` for custom component loading

## Frontend Behavior

The skeleton element always fills its container (100% width and height). The actual dimensions are controlled by the layout config applied to the element container wrapper.

```tsx
// Skeleton.tsx
<StyledSkeleton
  data-testid="stSkeleton"
  style={{ width: "100%", height: "100%" }}
/>
```

Width and height are applied via `useLayoutStyles` hook on the container, not the skeleton element itself.

## Examples

### Basic placeholder replacement

```python
import streamlit as st
import pandas as pd
import time

st.title("Dashboard")

# Create placeholder with custom dimensions
chart_placeholder = st.skeleton(height=300, width=600)

# Simulate data loading
time.sleep(2)

# Replace with actual chart
chart_placeholder.line_chart(pd.DataFrame({
    "sales": [10, 25, 30, 45, 60]
}))
```

### Loading state for expensive computation

```python
import streamlit as st
import time

st.title("Analysis Results")

with st.skeleton(height=200):
    # This runs while skeleton may be shown (after 0.5s)
    result = expensive_analysis()

# Skeleton clears, show results
st.write(result)
```

### Multiple skeletons in columns

```python
import streamlit as st
import time

col1, col2 = st.columns(2)

with col1:
    p1 = st.skeleton(height=150)

with col2:
    p2 = st.skeleton(height=150)

# Load data
time.sleep(1)

p1.metric("Users", "1,234")
p2.metric("Revenue", "$5,678")
```

### Skeleton in fragment

```python
import streamlit as st
import time

@st.fragment
def data_section():
    placeholder = st.skeleton(height=100)
    time.sleep(1)
    placeholder.write("Fragment content loaded!")

data_section()
```

## Testing Considerations

### Unit Tests
- Verify skeleton proto is enqueued immediately in standalone mode
- Verify transient mode is used in context manager
- Verify 0.5s timer delay behavior (with mocked timers)
- Verify cleanup on normal exit and exception exit
- Verify width/height parameter validation

### E2E Tests
- Skeleton displays immediately in standalone mode
- Skeleton displays after delay in context manager mode
- Skeleton clears when replaced
- Skeleton clears on context exit
- Width/height parameters render correctly
- Works in columns, tabs, and other containers

## Compatibility Notes

- The internal `_skeleton()` method remains available for internal use but is not part of the public API
- `SkeletonProto.style` field exists for internal `APP` style skeletons but user-facing skeletons always use `ELEMENT` style (the default)
- The `height` field on `SkeletonProto` is preserved for backward compatibility but layout config is the preferred mechanism

## Future Considerations

- **Pulse animation customization**: Allow users to customize the animation style or disable animation
- **Theming**: Allow skeleton color customization via theme
- **Shape variants**: Rectangle, circle, or custom shapes for different content types
- **Label/text**: Optional text overlay on skeleton (e.g., "Loading chart...")
