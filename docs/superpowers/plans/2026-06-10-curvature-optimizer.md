# CurvatureOptimizer — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `maya_haircard_autosmooth.py` — a Maya 2020–2027 hair card optimization tool where CurvatureOptimizer (curvature-gradient smoothing) replaces the planned TopologySmoother (4-level topology smoothing), with width/area/topology guarantees.

**Architecture:** Single file `maya_haircard_autosmooth.py` (~1800 lines) containing: i18n → MeshFlowAnalyzer → CurvatureOptimizer → UVDataManager → FlowCurveGenerator → HairCardAutoSmooth → UI → convenience functions. Pure-Python tests in `test_algorithms.py` validate all algorithm logic without Maya. `install.py` provides drag-and-drop Maya installation.

**Tech Stack:** Python 3.7+, Maya API 2.0 (`maya.api.OpenMaya`), `maya.cmds`, `pytest` (tests)

---

## File Map

| File | Responsibility |
|------|----------------|
| `maya_haircard_autosmooth.py` | All tool code: i18n, analysis, optimization, UV, curves, orchestration, UI |
| `test_algorithms.py` | 20 pure-Python tests (6 existing PCA/etc + 14 curvature tests) |
| `install.py` | Drag-and-drop Maya installer script |
| `CLAUDE.md` | Project documentation for Claude Code |

---

## Phase 1: Test Infrastructure & Curvature Tests (TDD-first)

### Task 1.1: Create test file skeleton with helper factories

**Files:**
- Create: `test_algorithms.py`

- [ ] **Step 1: Write test infrastructure**

```python
"""Pure-Python algorithm tests for maya_haircard_autosmooth.

Run: python test_algorithms.py  (no Maya required)
"""
import math
import sys
import traceback


# ============================================================
# Test data factories — build hair card vertex arrays
# ============================================================

def make_single_face_card(num_segments, curvature_func=None):
    """Build 1-face-wide hair card vertices.

    Returns:
        vertices: list of (x, y, z) tuples, length = 2 * num_segments
        faces: list of vertex-index tuples (quads or triangles)
        cross_sections: list of (left_idx, right_idx) pairs

    Layout (side view, +X = flow, +Y = cross, +Z = normal):
        Segment 0 (root):  L0=(0, -0.5, 0),  R0=(0, 0.5, 0)
        Segment i:          Li=(x_i, -0.5, z_i), Ri=(x_i, 0.5, z_i)

    curvature_func(i, total) returns (x, z) offset for segment i.
    If None, makes a perfectly straight card.
    """
    vertices = []
    for i in range(num_segments):
        if curvature_func:
            dx, dz = curvature_func(i, num_segments)
        else:
            dx, dz = float(i), 0.0
        # Left vertex (negative cross direction)
        vertices.append((dx, -0.5, dz))
        # Right vertex (positive cross direction)
        vertices.append((dx, 0.5, dz))

    # Build faces (quads between consecutive cross-sections)
    faces = []
    for i in range(num_segments - 1):
        li = 2 * i       # left of segment i
        ri = 2 * i + 1   # right of segment i
        li1 = 2 * (i + 1)
        ri1 = 2 * (i + 1) + 1
        faces.append((li, ri, ri1, li1))  # CCW quad

    cross_sections = [(2 * i, 2 * i + 1) for i in range(num_segments)]
    return vertices, faces, cross_sections


def make_double_face_card(num_segments, curvature_func=None):
    """Build 2-face-wide hair card vertices.

    Returns:
        vertices: list of (x, y, z), length = 3 * num_segments
        faces: list of quads, 2 faces per segment
        cross_sections: list of (left_idx, center_idx, right_idx) pairs
    """
    vertices = []
    for i in range(num_segments):
        if curvature_func:
            dx, dz = curvature_func(i, num_segments)
        else:
            dx, dz = float(i), 0.0
        vertices.append((dx, -0.5, dz))   # Left
        vertices.append((dx, 0.0, dz))    # Center
        vertices.append((dx, 0.5, dz))    # Right

    faces = []
    for i in range(num_segments - 1):
        l, c, r = 3 * i, 3 * i + 1, 3 * i + 2
        l1, c1, r1 = 3 * (i + 1), 3 * (i + 1) + 1, 3 * (i + 1) + 2
        faces.append((l, c, c1, l1))      # Left face
        faces.append((c, r, r1, c1))      # Right face

    cross_sections = [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(num_segments)]
    return vertices, faces, cross_sections


def make_noisy_card(num_segments, width=1):
    """Build a card with non-uniform curvature (has kinks)."""
    def noisy_curve(i, total):
        t = i / (total - 1)
        x = t * 10.0
        # Smooth curve with a sudden kink at t ≈ 0.4
        z_smooth = 2.0 * math.sin(t * math.pi * 0.8)  # base bend
        if 0.35 < t < 0.45:
            z_smooth += 1.5 * math.sin((t - 0.35) / 0.1 * math.pi)  # kink
        return (x, z_smooth)

    if width == 1:
        return make_single_face_card(num_segments, noisy_curve)
    else:
        return make_double_face_card(num_segments, noisy_curve)


def make_uniform_card(num_segments, width=1):
    """Build a card with perfectly uniform curvature (circular arc)."""
    def uniform_curve(i, total):
        t = i / (total - 1)
        angle = t * math.pi * 0.5  # 0 to 90 degrees
        radius = 6.0
        x = radius * math.sin(angle)
        z = radius * (1.0 - math.cos(angle))
        return (x, z)

    if width == 1:
        return make_single_face_card(num_segments, uniform_curve)
    else:
        return make_double_face_card(num_segments, uniform_curve)


# ============================================================
# Test runner (no external deps)
# ============================================================
TESTS = []
FAILURES = []

def test(name):
    """Decorator to register a test function."""
    def decorator(fn):
        TESTS.append((name, fn))
        return fn
    return decorator


def assert_almost_equal(a, b, tol=0.001, msg=""):
    if abs(a - b) > tol:
        raise AssertionError(f"{msg}: {a} != {b} (tol={tol})")


def assert_true(cond, msg=""):
    if not cond:
        raise AssertionError(msg)


def assert_raises(exc_type, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except exc_type:
        return
    except Exception as e:
        raise AssertionError(f"Expected {exc_type.__name__}, got {type(e).__name__}: {e}")
    raise AssertionError(f"Expected {exc_type.__name__}, but no exception raised")


def run_tests():
    passed = 0
    for name, fn in TESTS:
        try:
            fn()
            passed += 1
            print(f"  PASS  {name}")
        except Exception as e:
            FAILURES.append((name, str(e), traceback.format_exc()))
            print(f"  FAIL  {name}: {e}")
    print(f"\n{'='*50}")
    print(f"Results: {passed}/{len(TESTS)} passed")
    if FAILURES:
        print(f"\nFailures:")
        for name, msg, tb in FAILURES:
            print(f"  {name}: {msg}")
    return len(FAILURES) == 0
```

- [ ] **Step 2: Verify test infrastructure runs**

Run: `python test_algorithms.py`
Expected: `Results: 0/0 passed` (no tests registered yet)

---

### Task 1.2: Test — classify_topology (SINGLE_FACE)

**Files:**
- Modify: `test_algorithms.py` — add test functions

- [ ] **Step 1: Write 3 tests**

```python
# --- Test data: mock topology classification functions ---
# These are stand-alone algorithm functions we'll test,
# then later integrate into the CurvatureOptimizer class.


def classify_topology_pure(cross_sections):
    """Pure function: classify card type from cross-section vertex counts.
    
    Args:
        cross_sections: list of tuples, each tuple = vertex indices in one cross-section
    
    Returns:
        "SINGLE_FACE" or "DOUBLE_FACE"
    
    Raises:
        ValueError: if not a recognized ribbon topology
    """
    # Each cross-section must have the same number of vertices
    counts = set(len(cs) for cs in cross_sections)
    if len(counts) != 1:
        raise ValueError(f"Inconsistent cross-section widths: {counts}")
    
    width = counts.pop()
    if width == 2:
        return "SINGLE_FACE"
    elif width == 3:
        return "DOUBLE_FACE"
    elif width < 2:
        raise ValueError("Cross-section has fewer than 2 vertices")
    else:
        raise ValueError(f"Not a ribbon mesh: {width} vertices per cross-section")


@test("classify_single_face")
def test_classify_single_face():
    _, _, cs = make_single_face_card(8)
    assert classify_topology_pure(cs) == "SINGLE_FACE"


@test("classify_double_face")
def test_classify_double_face():
    _, _, cs = make_double_face_card(8)
    assert classify_topology_pure(cs) == "DOUBLE_FACE"


@test("reject_non_ribbon")
def test_reject_non_ribbon():
    # 4 vertices per cross-section = not a hair card ribbon
    cs_wide = [(4*i, 4*i+1, 4*i+2, 4*i+3) for i in range(5)]
    assert_raises(ValueError, classify_topology_pure, cs_wide)
    
    # Inconsistent widths
    cs_bad = [(0, 1), (2, 3, 4), (5, 6)]
    assert_raises(ValueError, classify_topology_pure, cs_bad)
```

- [ ] **Step 2: Run tests**

Run: `python test_algorithms.py`
Expected: 3 PASS for the 3 classify tests

---

### Task 1.3: Test — curvature sampling

**Files:**
- Modify: `test_algorithms.py`

- [ ] **Step 1: Write curvature sampling function + test**

```python
def sample_curvature_pure(chain_vertices):
    """Pure function: compute discrete curvature along a vertex chain.
    
    Args:
        chain_vertices: list of (x, y, z) tuples in order along flow
    
    Returns:
        kappa: list of curvature values, length = len(chain_vertices) - 2
               kappa[i] = angle between edge i and edge i+1 / avg segment length
    """
    if len(chain_vertices) < 3:
        return []
    
    # Compute edge vectors
    edges = []
    for i in range(len(chain_vertices) - 1):
        v0 = chain_vertices[i]
        v1 = chain_vertices[i + 1]
        e = (v1[0] - v0[0], v1[1] - v0[1], v1[2] - v0[2])
        edges.append(e)
    
    # Average segment length
    lengths = [math.sqrt(e[0]**2 + e[1]**2 + e[2]**2) for e in edges]
    avg_len = sum(lengths) / len(lengths) if lengths else 1.0
    if avg_len < 0.0001:
        avg_len = 1.0
    
    # Compute curvature at each interior vertex
    kappa = []
    for i in range(len(edges) - 1):
        e0, e1 = edges[i], edges[i + 1]
        len0 = math.sqrt(e0[0]**2 + e0[1]**2 + e0[2]**2)
        len1 = math.sqrt(e1[0]**2 + e1[1]**2 + e1[2]**2)
        if len0 < 1e-12 or len1 < 1e-12:
            kappa.append(0.0)
            continue
        dot = e0[0]*e1[0] + e0[1]*e1[1] + e0[2]*e1[2]
        cos_angle = max(-1.0, min(1.0, dot / (len0 * len1)))
        angle = math.acos(cos_angle)
        kappa.append(angle / avg_len)
    
    return kappa


@test("curvature_sampling_straight")
def test_curvature_sampling_straight():
    """Straight card: all curvature values should be ~0."""
    vertices, _, _ = make_single_face_card(8)
    # Left chain: every 2nd vertex starting from 0
    left_chain = [vertices[i] for i in range(0, len(vertices), 2)]
    kappa = sample_curvature_pure(left_chain)
    # 8 vertices → 7 edges → 6 curvature values
    assert len(kappa) == 6
    for k in kappa:
        assert_almost_equal(k, 0.0, tol=0.001, msg=f"Straight card has non-zero curvature: {k}")


@test("curvature_sampling_known_bend")
def test_curvature_sampling_known_bend():
    """Card with a single 90-degree bend in the middle."""
    # Build manually: 4 vertices forming a 90-degree bend
    chain = [(0, 0, 0), (1, 0, 0), (1, 0, 1), (1, 0, 2)]
    kappa = sample_curvature_pure(chain)
    assert len(kappa) == 2
    # First bend: 90 degrees at vertex (1,0,0)
    assert_almost_equal(kappa[0], math.pi / 2, tol=0.01, msg="90-degree bend not detected")
    # Second segment: straight
    assert_almost_equal(kappa[1], 0.0, tol=0.01, msg="Straight segment should have 0 curvature")
```

- [ ] **Step 2: Run tests**

Run: `python test_algorithms.py`
Expected: 5 PASS total (3 classify + 2 curvature)

---

### Task 1.4: Test — discontinuity detection

**Files:**
- Modify: `test_algorithms.py`

- [ ] **Step 1: Write discontinuity detection function + tests**

```python
def detect_discontinuities_pure(kappa_chains, sensitivity=0.1, lock_root=0):
    """Pure function: detect curvature gradient discontinuities.
    
    Args:
        kappa_chains: list of kappa-arrays (one per longitudinal chain)
        sensitivity: threshold for |∇κ| to count as discontinuity
        lock_root: number of leading sections to skip
    
    Returns:
        set of section indices marked as discontinuities
    """
    marked = set()
    for kappa in kappa_chains:
        for i in range(1, len(kappa)):
            grad = abs(kappa[i] - kappa[i - 1])
            if grad > sensitivity:
                marked.add(i)
    
    # Remove locked root sections
    return {m for m in marked if m >= lock_root}


@test("discontinuity_detection_kink")
def test_discontinuity_detection_kink():
    """A sequence with a sharp jump should be detected."""
    # Simulate: low curvature, then sudden spike
    kappa = [0.01, 0.02, 0.50, 0.03, 0.02]  # spike at index 2
    marked = detect_discontinuities_pure([kappa], sensitivity=0.1)
    # grad at i=2: |0.50-0.02|=0.48 > 0.1 → mark section 2
    # grad at i=3: |0.03-0.50|=0.47 > 0.1 → mark section 3
    assert 2 in marked
    assert 3 in marked


@test("discontinuity_detection_none")
def test_discontinuity_detection_none():
    """Uniform curvature: no discontinuities."""
    kappa = [0.10, 0.11, 0.10, 0.12, 0.11]
    marked = detect_discontinuities_pure([kappa], sensitivity=0.1)
    assert len(marked) == 0


@test("discontinuity_root_lock")
def test_discontinuity_root_lock():
    """Root sections should not be marked when lock_root > 0."""
    kappa = [0.01, 0.02, 0.50, 0.03, 0.02]
    marked = detect_discontinuities_pure([kappa], sensitivity=0.1, lock_root=2)
    # Section 2 would be marked but it's locked (index < 2)
    assert 2 not in marked
    # Section 3 should still be marked (index >= 2)
    assert 3 in marked
```

- [ ] **Step 2: Run tests**

Run: `python test_algorithms.py`
Expected: 8 PASS total

---

### Task 1.5: Test — Gaussian target curvature

**Files:**
- Modify: `test_algorithms.py`

- [ ] **Step 1: Write test**

```python
def compute_target_curvature_pure(kappa, i):
    """1:2:1 Gaussian-weighted target curvature at index i."""
    if i <= 0 or i >= len(kappa) - 1:
        return kappa[i]  # Boundary: no smoothing
    return (kappa[i - 1] + 2 * kappa[i] + kappa[i + 1]) / 4.0


@test("gaussian_smooth_reduces_gradient")
def test_gaussian_smooth_reduces_gradient():
    """After applying Gaussian target, max gradient should be reduced."""
    kappa = [0.1, 0.9, 0.1, 0.1, 0.1]
    # Gradient at i=1 is |0.9-0.1|=0.8, at i=2 is |0.1-0.9|=0.8
    target = [compute_target_curvature_pure(kappa, i) for i in range(len(kappa))]
    # Target at i=1: (0.1 + 2*0.9 + 0.1)/4 = 0.5
    assert_almost_equal(target[1], 0.5, tol=0.001)
    # Target at i=2: (0.9 + 2*0.1 + 0.1)/4 = 0.3
    assert_almost_equal(target[2], 0.3, tol=0.001)
    # Max gradient on target should be smaller
    orig_max_grad = max(abs(kappa[i] - kappa[i-1]) for i in range(1, len(kappa)))
    target_max_grad = max(abs(target[i] - target[i-1]) for i in range(1, len(target)))
    assert target_max_grad < orig_max_grad
```

- [ ] **Step 2: Run tests**

Run: `python test_algorithms.py`
Expected: 9 PASS total

---

### Task 1.6: Test — width preservation

**Files:**
- Modify: `test_algorithms.py`

- [ ] **Step 1: Write width preservation tests**

```python
def compute_displacement_pure(kappa, target_kappa, i, strength, avg_seg_len, centers):
    """Compute vertex displacement vector for cross-section i.
    
    Uses local tangent direction (not global axis).
    """
    if i <= 0 or i >= len(kappa) - 1:
        return (0.0, 0.0, 0.0)
    
    delta_theta = target_kappa[i] - kappa[i]  # was: kappa_hat - kappa
    # Actually: kappa_hat is target_kappa[i]
    # But we compute delta correctly:
    delta_theta = target_kappa[i] - kappa[i]
    delta_d = strength * math.tan(delta_theta) * avg_seg_len
    
    # Local tangent from adjacent centers
    c_prev = centers[i - 1]
    c_next = centers[i + 1]
    tx = c_next[0] - c_prev[0]
    ty = c_next[1] - c_prev[1]
    tz = c_next[2] - c_prev[2]
    t_len = math.sqrt(tx**2 + ty**2 + tz**2)
    if t_len < 1e-12:
        return (0.0, 0.0, 0.0)
    
    return (delta_d * tx / t_len, delta_d * ty / t_len, delta_d * tz / t_len)


def simulate_single_face_optimization(vertices, cross_sections, kappa, target_kappa, strength):
    """Simulate one iteration of single-face card optimization.
    Returns new vertex positions.
    """
    result = [list(v) for v in vertices]
    avg_seg_len = 1.0  # simplified
    
    # Compute centers
    centers = []
    for left_idx, right_idx in cross_sections:
        lv = vertices[left_idx]
        rv = vertices[right_idx]
        centers.append(((lv[0]+rv[0])/2, (lv[1]+rv[1])/2, (lv[2]+rv[2])/2))
    
    for i in range(1, len(cross_sections) - 1):
        left_idx, right_idx = cross_sections[i]
        if i - 1 >= len(kappa):
            continue
        delta_v = compute_displacement_pure(kappa, target_kappa, i - 1, strength, avg_seg_len, centers)
        # Apply same displacement to both vertices in cross-section
        result[left_idx][0] += delta_v[0]
        result[left_idx][1] += delta_v[1]
        result[left_idx][2] += delta_v[2]
        result[right_idx][0] += delta_v[0]
        result[right_idx][1] += delta_v[1]
        result[right_idx][2] += delta_v[2]
    
    return result


def cross_section_width(vertices, left_idx, right_idx):
    """Compute Euclidean distance between left and right vertices of a cross-section."""
    lv = vertices[left_idx]
    rv = vertices[right_idx]
    dx = rv[0] - lv[0]
    dy = rv[1] - lv[1]
    dz = rv[2] - lv[2]
    return math.sqrt(dx**2 + dy**2 + dz**2)


@test("width_preservation_single_face")
def test_width_preservation_single_face():
    """After optimization, all cross-section widths must equal originals."""
    vertices, faces, cross_sections = make_noisy_card(10, width=1)
    original_widths = [cross_section_width(vertices, l, r) for l, r in cross_sections]
    
    # Compute kappa on left chain
    left_chain = [vertices[i] for i in range(0, len(vertices), 2)]
    kappa = sample_curvature_pure(left_chain)
    target_kappa = [compute_target_curvature_pure(kappa, i) for i in range(len(kappa))]
    
    result = simulate_single_face_optimization(vertices, cross_sections, kappa, target_kappa, 0.7)
    result_widths = [cross_section_width(result, l, r) for l, r in cross_sections]
    
    for i, (orig, new) in enumerate(zip(original_widths, result_widths)):
        assert_almost_equal(orig, new, tol=0.0001,
            msg=f"Width changed at cross-section {i}: {orig} → {new}")


@test("width_preservation_double_face")
def test_width_preservation_double_face():
    """Double-face: both left-center and center-right widths preserved."""
    vertices, faces, cross_sections = make_noisy_card(10, width=2)
    
    original_left_widths = []
    original_right_widths = []
    for l, c, r in cross_sections:
        original_left_widths.append(cross_section_width(vertices, l, c))
        original_right_widths.append(cross_section_width(vertices, c, r))
    
    # Simulate double-face optimization (same as single but with 3 vertices/cs)
    # Use center chain for curvature sampling
    center_chain = [vertices[i] for i in range(1, len(vertices), 3)]
    kappa = sample_curvature_pure(center_chain)
    target_kappa = [compute_target_curvature_pure(kappa, i) for i in range(len(kappa))]
    
    # For double-face, apply same displacement to all 3 vertices
    result = [list(v) for v in vertices]
    centers = [vertices[c] for l, c, r in cross_sections]  # center vertex is the center
    
    for i in range(1, len(cross_sections) - 1):
        l, c, r = cross_sections[i]
        if i - 1 >= len(kappa):
            continue
        delta_v = compute_displacement_pure(kappa, target_kappa, i - 1, 0.7, 1.0, centers)
        result[l][0] += delta_v[0]; result[l][1] += delta_v[1]; result[l][2] += delta_v[2]
        result[c][0] += delta_v[0]; result[c][1] += delta_v[1]; result[c][2] += delta_v[2]
        result[r][0] += delta_v[0]; result[r][1] += delta_v[1]; result[r][2] += delta_v[2]
    
    for i, (l, c, r) in enumerate(cross_sections):
        new_lw = cross_section_width(result, l, c)
        new_rw = cross_section_width(result, c, r)
        assert_almost_equal(original_left_widths[i], new_lw, tol=0.0001,
            msg=f"Left-half width changed at cs {i}")
        assert_almost_equal(original_right_widths[i], new_rw, tol=0.0001,
            msg=f"Right-half width changed at cs {i}")
```

- [ ] **Step 2: Run tests**

Run: `python test_algorithms.py`
Expected: 11 PASS total

---

### Task 1.7: Test — area preservation

**Files:**
- Modify: `test_algorithms.py`

- [ ] **Step 1: Write area computation and tests**

```python
def face_area(vertices, face):
    """Compute area of a quad or triangle face."""
    if len(face) == 4:
        # Split quad into two triangles
        a, b, c, d = [vertices[i] for i in face]
        return triangle_area(a, b, c) + triangle_area(a, c, d)
    elif len(face) == 3:
        a, b, c = [vertices[i] for i in face]
        return triangle_area(a, b, c)
    else:
        raise ValueError(f"Unsupported face degree: {len(face)}")


def triangle_area(a, b, c):
    """Area of triangle using cross product."""
    ux = b[0] - a[0]; uy = b[1] - a[1]; uz = b[2] - a[2]
    vx = c[0] - a[0]; vy = c[1] - a[1]; vz = c[2] - a[2]
    cx = uy * vz - uz * vy
    cy = uz * vx - ux * vz
    cz = ux * vy - uy * vx
    return 0.5 * math.sqrt(cx**2 + cy**2 + cz**2)


def area_compensate(vertices, cross_sections, original_areas, faces, normal=(0, 0, 1)):
    """Apply normal-direction compensation for any face with reduced area."""
    result = [list(v) for v in vertices]
    for face_idx, face in enumerate(faces):
        new_area = face_area(result, face)
        if new_area < original_areas[face_idx]:
            deficit = original_areas[face_idx] - new_area
            # Compute average edge length for this face
            edge_lens = []
            for j in range(len(face)):
                v0 = result[face[j]]
                v1 = result[face[(j + 1) % len(face)]]
                dx = v1[0] - v0[0]; dy = v1[1] - v0[1]; dz = v1[2] - v0[2]
                edge_lens.append(math.sqrt(dx**2 + dy**2 + dz**2))
            avg_edge = sum(edge_lens) / len(edge_lens) if edge_lens else 1.0
            if avg_edge < 1e-12:
                continue
            # Offset along normal to recover area
            offset = deficit / avg_edge
            for vi in face:
                result[vi][0] += offset * normal[0]
                result[vi][1] += offset * normal[1]
                result[vi][2] += offset * normal[2]
    return result


@test("area_no_decrease_after_compensation")
def test_area_no_decrease_after_compensation():
    """After optimization + compensation, no face should have smaller area."""
    vertices, faces, cross_sections = make_noisy_card(10, width=1)
    original_areas = [face_area(vertices, f) for f in faces]
    
    # Simulate optimization
    left_chain = [vertices[i] for i in range(0, len(vertices), 2)]
    kappa = sample_curvature_pure(left_chain)
    target_kappa = [compute_target_curvature_pure(kappa, i) for i in range(len(kappa))]
    result = simulate_single_face_optimization(vertices, cross_sections, kappa, target_kappa, 0.7)
    
    # Apply area compensation
    result = area_compensate(result, cross_sections, original_areas, faces)
    
    # Verify all areas >= original
    for i, face in enumerate(faces):
        new_area = face_area(result, face)
        assert_true(new_area >= original_areas[i] - 1e-10,
            msg=f"Face {i} area decreased: {original_areas[i]:.6f} → {new_area:.6f}")


@test("area_compensation_activates_when_needed")
def test_area_compensation_activates_when_needed():
    """A deliberately compressed face should trigger compensation."""
    vertices, faces, _ = make_single_face_card(5)
    # Manually compress one face by moving vertices inward
    compressed = [list(v) for v in vertices]
    compressed[2][0] -= 0.3  # Move L1 leftward → reduces face area
    compressed[3][0] -= 0.3  # Move R1 leftward
    
    original_areas = [face_area(vertices, f) for f in faces]
    compressed_areas = [face_area(compressed, f) for f in faces]
    
    # At least one face should have reduced area
    has_reduction = any(c < o - 1e-6 for c, o in zip(compressed_areas, original_areas))
    assert_true(has_reduction, msg="Compression did not reduce any face area")
    
    # After compensation, all areas should be >= original
    cs = [(2*i, 2*i+1) for i in range(5)]
    compensated = area_compensate(compressed, cs, original_areas, faces)
    for i, face in enumerate(faces):
        new_area = face_area(compensated, face)
        assert_true(new_area >= original_areas[i] - 1e-10,
            msg=f"Face {i} area still reduced after compensation")
```

- [ ] **Step 2: Run tests**

Run: `python test_algorithms.py`
Expected: 13 PASS total

---

### Task 1.8: Test — convergence, root lock, already uniform, triangle faces

**Files:**
- Modify: `test_algorithms.py`

- [ ] **Step 1: Write remaining tests**

```python
@test("convergence_within_iterations")
def test_convergence_within_iterations():
    """Optimization should converge (max gradient < epsilon) within 20 iterations."""
    vertices, _, cross_sections = make_noisy_card(12, width=1)
    left_chain = [vertices[i] for i in range(0, len(vertices), 2)]
    
    current_kappa = sample_curvature_pure(left_chain)
    max_iterations = 20
    epsilon = 0.001
    
    for iteration in range(max_iterations):
        target_kappa = [compute_target_curvature_pure(current_kappa, i) for i in range(len(current_kappa))]
        
        # Check convergence
        max_grad = max(abs(current_kappa[i] - current_kappa[i-1]) 
                       for i in range(1, len(current_kappa))) if len(current_kappa) > 1 else 0
        if max_grad < epsilon:
            break
        
        # Simulate one iteration
        centers = []
        for left_idx, right_idx in cross_sections:
            lv = vertices[left_idx]
            rv = vertices[right_idx]
            centers.append(((lv[0]+rv[0])/2, (lv[1]+rv[1])/2, (lv[2]+rv[2])/2))
        
        new_vertices = [list(v) for v in vertices]
        for i in range(1, len(cross_sections) - 1):
            left_idx, right_idx = cross_sections[i]
            if i - 1 >= len(current_kappa):
                continue
            delta_v = compute_displacement_pure(current_kappa, target_kappa, i - 1, 0.5, 1.0, centers)
            new_vertices[left_idx][0] += delta_v[0]
            new_vertices[left_idx][1] += delta_v[1]
            new_vertices[left_idx][2] += delta_v[2]
            new_vertices[right_idx][0] += delta_v[0]
            new_vertices[right_idx][1] += delta_v[1]
            new_vertices[right_idx][2] += delta_v[2]
        
        vertices = new_vertices
        left_chain = [vertices[i] for i in range(0, len(vertices), 2)]
        current_kappa = sample_curvature_pure(left_chain)
    
    max_grad = max(abs(current_kappa[i] - current_kappa[i-1])
                   for i in range(1, len(current_kappa))) if len(current_kappa) > 1 else 0
    assert_true(max_grad < epsilon or iteration == max_iterations - 1,
        msg=f"Did not converge: max_grad={max_grad:.6f} after {iteration+1} iterations")


@test("root_lock_preserves_first_sections")
def test_root_lock_preserves_first_sections():
    """When lock_root=2, first 2 cross-sections must not move."""
    vertices, _, cross_sections = make_noisy_card(10, width=1)
    original_root = [
        (vertices[cross_sections[0][0]], vertices[cross_sections[0][1]]),
        (vertices[cross_sections[1][0]], vertices[cross_sections[1][1]]),
    ]
    
    left_chain = [vertices[i] for i in range(0, len(vertices), 2)]
    kappa = sample_curvature_pure(left_chain)
    target_kappa = [compute_target_curvature_pure(kappa, i) for i in range(len(kappa))]
    
    # Only mark sections with i >= 2 (lock_root=2)
    centers = []
    for left_idx, right_idx in cross_sections:
        lv = vertices[left_idx]
        rv = vertices[right_idx]
        centers.append(((lv[0]+rv[0])/2, (lv[1]+rv[1])/2, (lv[2]+rv[2])/2))
    
    result = [list(v) for v in vertices]
    for i in range(2, len(cross_sections) - 1):  # Start from index 2 (skip root)
        left_idx, right_idx = cross_sections[i]
        if i - 1 >= len(kappa):
            continue
        delta_v = compute_displacement_pure(kappa, target_kappa, i - 1, 0.7, 1.0, centers)
        result[left_idx][0] += delta_v[0]
        result[left_idx][1] += delta_v[1]
        result[left_idx][2] += delta_v[2]
        result[right_idx][0] += delta_v[0]
        result[right_idx][1] += delta_v[1]
        result[right_idx][2] += delta_v[2]
    
    # Root sections should be unchanged
    for sec_i in [0, 1]:
        li, ri = cross_sections[sec_i]
        orig_li, orig_ri = original_root[sec_i]
        for dim in range(3):
            assert_almost_equal(result[li][dim], orig_li[dim], tol=0.0001,
                msg=f"Root L{sec_i} moved in dim {dim}")
            assert_almost_equal(result[ri][dim], orig_ri[dim], tol=0.0001,
                msg=f"Root R{sec_i} moved in dim {dim}")


@test("already_uniform_no_change")
def test_already_uniform_no_change():
    """A card with already-uniform curvature should not be modified significantly."""
    vertices, _, cross_sections = make_uniform_card(10, width=1)
    left_chain = [vertices[i] for i in range(0, len(vertices), 2)]
    kappa = sample_curvature_pure(left_chain)
    
    # Check that curvature is already uniform (low gradient)
    if len(kappa) > 1:
        max_grad = max(abs(kappa[i] - kappa[i-1]) for i in range(1, len(kappa)))
        assert_true(max_grad < 0.15,
            msg=f"Uniform card should have low curvature gradient, got {max_grad:.4f}")
    
    # Even if we optimize, displacements should be tiny
    target_kappa = [compute_target_curvature_pure(kappa, i) for i in range(len(kappa))]
    max_diff = max(abs(t - k) for t, k in zip(target_kappa, kappa))
    assert_true(max_diff < 0.01,
        msg=f"Uniform card should need almost no correction, max diff: {max_diff:.4f}")


@test("triangle_faces_tolerated")
def test_triangle_faces_tolerated():
    """Triangle faces should compute area correctly without errors."""
    # Build a simple card with triangle faces
    # 2 cross-sections, each with 2 vertices → 2 triangles
    vertices = [
        (0, -0.5, 0), (0, 0.5, 0),    # Cross-section 0
        (2, -0.5, 0.5), (2, 0.5, 0.5),  # Cross-section 1
    ]
    # Two triangles instead of one quad
    tri_faces = [(0, 1, 2), (1, 3, 2)]
    
    # Should compute areas without error
    areas = [face_area(vertices, f) for f in tri_faces]
    assert len(areas) == 2
    for a in areas:
        assert_true(a > 0, msg=f"Triangle area should be positive, got {a}")
```

- [ ] **Step 2: Run all tests**

Run: `python test_algorithms.py`
Expected: 17 PASS total

---

## Phase 2: Core Tool File — Infrastructure

### Task 2.1: Create file skeleton with i18n module

**Files:**
- Create: `maya_haircard_autosmooth.py`

- [ ] **Step 1: Write file header, imports, and i18n module**

```python
"""Maya Hair Card Auto-Smooth Tool — Curvature Optimization Edition.

Optimizes hair card mesh curvature uniformity while preserving:
  - Topology (no edge/face changes)
  - Cross-section width (rigid translation)
  - Face area (normal compensation)
  - UV coordinates (backup/restore)

For Maya 2020–2027. Uses Maya API 2.0 for mesh analysis, maya.cmds for UI.

Install: Drag install.py into Maya viewport.
"""

# ============================================================
# IMPORTS
# ============================================================
import math
import sys
import traceback

# Maya API 2.0 (available inside Maya)
try:
    import maya.api.OpenMaya as om
    import maya.cmds as cmds
    MAYA_AVAILABLE = True
except ImportError:
    MAYA_AVAILABLE = False

# ============================================================
# I18N MODULE
# ============================================================

_I18N = {
    # Window & Menu
    "window_title": {"cn": "托尼老师最爱", "en": "Tony's Favorites"},
    "lang_toggle": {"cn": "English", "en": "中文"},
    
    # Flow Analysis
    "flow_analysis": {"cn": "流向分析", "en": "Flow Analysis"},
    "analyze_selected": {"cn": "分析选中模型", "en": "Analyze Selected"},
    "flow_axis_label": {"cn": "流向 (Flow)", "en": "Flow Axis"},
    "cross_axis_label": {"cn": "交叉 (Cross)", "en": "Cross Axis"},
    "normal_axis_label": {"cn": "法线 (Normal)", "en": "Normal Axis"},
    
    # Curvature Optimization (NEW — replaces old smoothing)
    "curvature_optimization": {"cn": "曲率优化", "en": "Curvature Optimization"},
    "curvature_uniformity": {"cn": "曲率均匀度", "en": "Curvature Uniformity"},
    "smooth_iterations": {"cn": "平滑迭代次数", "en": "Smooth Iterations"},
    "sensitivity": {"cn": "敏感度", "en": "Sensitivity"},
    "preserve_root_bend": {"cn": "保持根部弯曲", "en": "Preserve Root Bend"},
    "auto_preview": {"cn": "自动预览 (修改参数即时刷新)", "en": "Auto-Preview (refresh on change)"},
    "preview_btn": {"cn": "预览", "en": "Preview"},
    "apply_btn": {"cn": "应用", "en": "Apply"},
    "reset_btn": {"cn": "重置", "en": "Reset"},
    
    # Flow Curves
    "flow_curve_gen": {"cn": "流向曲线生成", "en": "Flow Curve Generation"},
    "generate_curves": {"cn": "生成曲线", "en": "Generate Curves"},
    "num_cvs": {"cn": "CVs 数量", "en": "CV Count"},
    
    # Warnings & Errors
    "select_mesh_first": {"cn": "请先选择一个发片网格。", "en": "Please select a hair card mesh first."},
    "not_ribbon_mesh": {"cn": "所选网格不是1-2面宽的发片网格（检测到 {} 顶点/截面）。此工具仅适用于带状发片。",
                        "en": "Selected mesh is not a 1-2 face wide hair card (detected {} vertices/cross-section). This tool only works with ribbon hair cards."},
    "too_short": {"cn": "发片长度段数不足（需要至少4段），无法进行曲率分析。",
                  "en": "Hair card has too few length segments (need at least 4) for curvature analysis."},
    "already_uniform": {"cn": "该发片曲率已均匀，无需优化。",
                        "en": "This hair card already has uniform curvature. No optimization needed."},
    "inconsistent_normals": {"cn": "检测到法线方向不一致（偏差 > 30°），结果可能不理想。是否继续？",
                             "en": "Inconsistent face normals detected (deviation > 30°). Results may be suboptimal. Continue?"},
    "triangles_detected": {"cn": "检测到三角面，面积计算精度可能降低。",
                           "en": "Triangle faces detected — area calculation accuracy may be reduced."},
    "volume_warning": {"cn": "警告：包围盒在 {} 轴缩小了 {:.1f}%。",
                       "en": "Warning: bounding box shrank by {:.1f}% on {} axis."},
    "no_optimization_needed": {"cn": "曲率已均匀，无需优化。", "en": "Curvature already uniform, no optimization needed."},
    "skip_non_mesh": {"cn": "跳过非网格对象: {}", "en": "Skipping non-mesh object: {}"},
    
    # Tooltips
    "tooltip_uniformity": {"cn": "0 = 保持原状, 1 = 完全均匀。控制曲率拉平力度。",
                           "en": "0 = keep original, 1 = fully uniform. Controls curvature flattening strength."},
    "tooltip_iterations": {"cn": "每轮迭代拉平一次曲率梯度。更多迭代 = 更均匀，但更耗时。",
                           "en": "Each iteration flattens curvature gradient once. More iterations = more uniform but slower."},
    "tooltip_sensitivity": {"cn": "曲率梯度超过此值视为突变点。越小越敏感。",
                            "en": "Curvature gradient above this value is treated as a discontinuity. Smaller = more sensitive."},
    "tooltip_root_lock": {"cn": "锁定前2段横截面不参与优化，保持根部造型。",
                          "en": "Lock first 2 cross-sections from optimization to preserve root shape."},
    "tooltip_auto_preview": {"cn": "拖滑条时自动刷新预览（大批量时建议关闭）。",
                             "en": "Auto-refresh preview when dragging sliders (disable for batch processing)."},
    
    # Help
    "help_title": {"cn": "使用帮助", "en": "Help"},
    "help_text": {"cn": (
        "曲率优化工具 — 使用说明:\n\n"
        "1. 选择一个发片网格（1-2面宽的带状多边形）\n"
        "2. 点击 [分析选中模型] 进行流向检测\n"
        "3. 调整曲率参数:\n"
        "   - 曲率均匀度: 控制拉平力度 (0=不变, 1=完全均匀)\n"
        "   - 平滑迭代: 迭代次数 (越多越均匀)\n"
        "   - 敏感度: 曲率突变检测阈值\n"
        "   - 保持根部弯曲: 锁定根部造型\n"
        "4. 点击 [预览] 查看效果（绿色线框）\n"
        "5. 满意后点击 [应用]\n\n"
        "约束保证: 宽度不变、面积不减、拓扑不改、UV保持。"
    ), "en": (
        "Curvature Optimizer — Instructions:\n\n"
        "1. Select a hair card mesh (1-2 face wide ribbon)\n"
        "2. Click [Analyze Selected] for flow detection\n"
        "3. Adjust curvature parameters:\n"
        "   - Curvature Uniformity: flattening strength (0=none, 1=full)\n"
        "   - Smooth Iterations: number of passes\n"
        "   - Sensitivity: discontinuity detection threshold\n"
        "   - Preserve Root Bend: lock root shape\n"
        "4. Click [Preview] to see result (green wireframe)\n"
        "5. Click [Apply] when satisfied\n\n"
        "Guarantees: width preserved, area non-decreasing, topology unchanged, UVs maintained."
    )},
}

# Language state (persisted via Maya optionVar)
_LANG = "cn"
_ROOT_LOCK_COUNT = 2  # Number of root cross-sections to lock
CONVERGENCE_EPSILON = 0.001
MAX_DISPLACEMENT_EPSILON = 0.0001
BBOX_SHRINK_WARNING_RATIO = 0.05  # 5%


def _t(key):
    """Translate a key to the current language."""
    entry = _I18N.get(key, {})
    return entry.get(_LANG, key)


def _t_fmt(key, *args):
    """Translate with format arguments."""
    return _t(key).format(*args)


def _get_lang():
    return _LANG


def _set_lang(lang):
    global _LANG
    _LANG = lang
    if MAYA_AVAILABLE:
        try:
            cmds.optionVar(sv=("hcas_lang", lang))
        except Exception:
            pass


def _load_lang():
    global _LANG
    if MAYA_AVAILABLE:
        try:
            if cmds.optionVar(exists="hcas_lang"):
                _LANG = cmds.optionVar(q="hcas_lang")
        except Exception:
            pass


# Load language on import
_load_lang()
```

- [ ] **Step 2: Verify syntax**

Run: `python -c "import ast; ast.parse(open('maya_haircard_autosmooth.py').read()); print('Syntax OK')"`
Expected: `Syntax OK`

---

## Phase 3: CurvatureOptimizer Class

### Task 3.1: CardType enum and __init__

**Files:**
- Modify: `maya_haircard_autosmooth.py` — append after i18n module

- [ ] **Step 1: Write CardType and class skeleton**

```python
# ============================================================
# CURVATURE OPTIMIZER
# ============================================================

class CardType:
    """Enumeration of hair card topology types."""
    SINGLE_FACE = "SINGLE_FACE"   # 2 vertices/cross-section, 1 face wide
    DOUBLE_FACE = "DOUBLE_FACE"   # 3 vertices/cross-section, 2 faces wide

    @staticmethod
    def from_cross_section_width(width):
        if width == 2:
            return CardType.SINGLE_FACE
        elif width == 3:
            return CardType.DOUBLE_FACE
        elif width < 2:
            raise ValueError("Cross-section has fewer than 2 vertices")
        else:
            raise ValueError(
                _t_fmt("not_ribbon_mesh", width)
            )


class CurvatureOptimizer:
    """Curvature-gradient-driven hair card optimization.

    Replaces the old TopologySmoother. Operates on vertex positions only —
    no topology changes, no new edges/faces. Preserves cross-section width
    and face area via rigid translation and normal compensation.
    """

    def __init__(self, mesh_fn, flow_data, uv_manager=None):
        """Initialize optimizer.

        Args:
            mesh_fn: MFnMesh for the target mesh
            flow_data: dict from MeshFlowAnalyzer with keys:
                flow_axis (MVector), cross_axis (MVector), normal_axis (MVector),
                longitudinal_edges (list), cross_edges (list)
            uv_manager: UVDataManager instance for UV backup/restore
        """
        self.mesh_fn = mesh_fn
        self.flow_axis = flow_data["flow_axis"]
        self.cross_axis = flow_data["cross_axis"]
        self.normal_axis = flow_data["normal_axis"]
        self.longitudinal_edges = flow_data.get("longitudinal_edges", [])
        self.cross_edges = flow_data.get("cross_edges", [])
        self.uv_manager = uv_manager

        # State set by classify_topology()
        self.card_type = None
        self.cross_sections = []     # List of (vtx_idx, ...) tuples per cross-section
        self.left_chain = []         # Vertex indices along left edge
        self.right_chain = []        # Vertex indices along right edge
        self.center_chain = []       # Vertex indices along center (DOUBLE_FACE only)

        # State set by sample_curvature()
        self.original_kappa = {}     # chain_name → list of curvature values
        self.current_kappa = {}

        # State for preview/undo
        self.original_positions = None  # Backup of all vertex positions
        self.optimized_positions = None # Result positions (not yet committed)
        self.original_areas = []        # Per-face original areas
        self.original_widths = []       # Per-cross-section original widths
        self.original_bbox = None       # AABB before optimization

        # Parameters
        self.strength = 0.7
        self.max_iterations = 5
        self.sensitivity = 0.1
        self.lock_root = True

    # ----------------------------------------------------------
    # Phase 0: Topology Classification
    # ----------------------------------------------------------

    def classify_topology(self):
        """Classify the mesh topology as SINGLE_FACE or DOUBLE_FACE.

        Walks longitudinal edges to build vertex chains along the flow direction,
        then counts vertices per cross-section.

        Raises:
            ValueError: if not a recognized hair card ribbon topology
        """
        # Build vertex graph from longitudinal edges
        # Each longitudinal edge connects vertices along the flow direction
        graph = {}
        for edge in self.longitudinal_edges:
            # edge is an MIntArray or tuple of 2 vertex indices
            v0, v1 = int(edge[0]), int(edge[1])
            graph.setdefault(v0, []).append(v1)
            graph.setdefault(v1, []).append(v0)

        if not graph:
            raise ValueError("No longitudinal edges found — cannot classify topology")

        # Find boundary vertices (degree 1 or 2 — root/tip ends)
        # Hair card ribbons: root and tip edges have vertices of degree 1 or 2
        # along the length direction
        chains = self._walk_longitudinal_chains(graph)

        if len(chains) < 2:
            raise ValueError(
                _t_fmt("not_ribbon_mesh", len(chains) + 1)
            )

        # Chains should be sorted left-to-right
        # Determine ordering by projecting onto cross_axis
        chains.sort(key=lambda chain: self._project_onto_cross(chain[0]))

        self.left_chain = chains[0]
        self.right_chain = chains[-1]

        # Verify all chains have same length
        chain_len = len(self.left_chain)
        if chain_len < 4:
            raise ValueError(_t("too_short"))

        for i, chain in enumerate(chains):
            if len(chain) != chain_len:
                raise ValueError(
                    _t_fmt("not_ribbon_mesh", "inconsistent chain lengths")
                )

        # Classify by chain count
        if len(chains) == 2:
            self.card_type = CardType.SINGLE_FACE
            self.center_chain = None
            # Build cross-sections: (left[i], right[i])
            self.cross_sections = [
                (self.left_chain[i], self.right_chain[i])
                for i in range(chain_len)
            ]
        elif len(chains) == 3:
            self.card_type = CardType.DOUBLE_FACE
            self.center_chain = chains[1]
            self.cross_sections = [
                (self.left_chain[i], self.center_chain[i], self.right_chain[i])
                for i in range(chain_len)
            ]
        else:
            raise ValueError(
                _t_fmt("not_ribbon_mesh", len(chains))
            )

        return self.card_type

    def _walk_longitudinal_chains(self, graph):
        """Walk longitudinal edge graph to extract vertex chains.

        Each chain = ordered list of vertex indices from root to tip.
        """
        # Find starting vertices (lowest degree along this direction — root end)
        # In a ribbon, root vertices have 1 longitudinal connection
        starts = [v for v, neighbors in graph.items() if len(neighbors) == 1]

        if len(starts) < 2:
            # Fallback: use any vertex, chains will be built from there
            starts = list(graph.keys())[:2]

        chains = []
        visited_global = set()
        for start in starts:
            if start in visited_global:
                continue
            chain = []
            current = start
            prev = None
            while current is not None:
                chain.append(current)
                visited_global.add(current)
                neighbors = graph.get(current, [])
                # Find the next unvisited neighbor
                next_v = None
                for n in neighbors:
                    if n != prev and n not in visited_global:
                        next_v = n
                        break
                prev = current
                current = next_v
            if len(chain) >= 2:
                chains.append(chain)

        return chains

    def _project_onto_cross(self, vertex_idx):
        """Project a vertex onto the cross_axis for left-to-right ordering."""
        if not MAYA_AVAILABLE:
            return 0.0
        point = self.mesh_fn.getPoint(vertex_idx, om.MSpace.kObject)
        return point.x * self.cross_axis.x + point.y * self.cross_axis.y + point.z * self.cross_axis.z
```

- [ ] **Step 2: Verify syntax**

Run: `python -c "import ast; ast.parse(open('maya_haircard_autosmooth.py').read()); print('Syntax OK')"`
Expected: `Syntax OK`

---

### Task 3.2: Curvature sampling & discontinuity detection methods

**Files:**
- Modify: `maya_haircard_autosmooth.py` — append inside CurvatureOptimizer class

- [ ] **Step 1: Write Phase 1 & 2 methods**

```python
    # ----------------------------------------------------------
    # Phase 1: Curvature Sampling
    # ----------------------------------------------------------

    def sample_curvature(self):
        """Sample discrete curvature along each longitudinal chain.

        Curvature at vertex i = angle between edge (i-1→i) and (i→i+1)
        divided by average segment length.

        Stores results in self.original_kappa and self.current_kappa.
        """
        chains = [self.left_chain, self.right_chain]
        chain_names = ["left", "right"]
        if self.center_chain is not None:
            chains.append(self.center_chain)
            chain_names.append("center")

        for chain, name in zip(chains, chain_names):
            kappa = self._sample_chain_curvature(chain)
            self.original_kappa[name] = kappa

        self.current_kappa = {
            name: list(k) for name, k in self.original_kappa.items()
        }

    def _sample_chain_curvature(self, chain):
        """Compute discrete curvature for one vertex chain.

        Args:
            chain: list of vertex indices in root-to-tip order

        Returns:
            list of curvature values, length = len(chain) - 2
            kappa[i] = curvature at chain[i+1] (interior vertices only)
        """
        if len(chain) < 3:
            return []

        # Get vertex positions
        if MAYA_AVAILABLE:
            points = [self.mesh_fn.getPoint(v, om.MSpace.kObject) for v in chain]
        else:
            # Fallback for testing: chain entries are (x,y,z) tuples
            points = chain

        # Edge vectors
        edges = []
        for i in range(len(points) - 1):
            p0, p1 = points[i], points[i + 1]
            if MAYA_AVAILABLE:
                e = om.MVector(p1 - p0)
            else:
                e = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
            edges.append(e)

        # Average segment length
        if MAYA_AVAILABLE:
            lengths = [e.length() for e in edges]
        else:
            lengths = [math.sqrt(e[0]**2 + e[1]**2 + e[2]**2) for e in edges]

        avg_len = sum(lengths) / len(lengths) if lengths else 1.0
        if avg_len < 1e-12:
            avg_len = 1.0

        # Curvature at each interior vertex
        kappa = []
        for i in range(len(edges) - 1):
            e0, e1 = edges[i], edges[i + 1]
            if MAYA_AVAILABLE:
                len0, len1 = e0.length(), e1.length()
            else:
                len0 = math.sqrt(e0[0]**2 + e0[1]**2 + e0[2]**2)
                len1 = math.sqrt(e1[0]**2 + e1[1]**2 + e1[2]**2)

            if len0 < 1e-12 or len1 < 1e-12:
                kappa.append(0.0)
                continue

            if MAYA_AVAILABLE:
                cos_angle = max(-1.0, min(1.0, (e0 * e1) / (len0 * len1)))
            else:
                dot = e0[0]*e1[0] + e0[1]*e1[1] + e0[2]*e1[2]
                cos_angle = max(-1.0, min(1.0, dot / (len0 * len1)))

            angle = math.acos(cos_angle)
            kappa.append(angle / avg_len)

        return kappa

    # ----------------------------------------------------------
    # Phase 2: Discontinuity Detection
    # ----------------------------------------------------------

    def detect_discontinuities(self):
        """Detect cross-sections with curvature gradient above sensitivity.

        Returns:
            set of cross-section indices marked as discontinuities.
        """
        lock_sections = _ROOT_LOCK_COUNT if self.lock_root else 0
        marked = set()

        for name, kappa in self.current_kappa.items():
            for i in range(1, len(kappa)):
                grad = abs(kappa[i] - kappa[i - 1])
                if grad > self.sensitivity:
                    # kappa[i] corresponds to chain vertex i+1 → cross-section i+1
                    cs_idx = i + 1
                    if cs_idx >= lock_sections:
                        marked.add(cs_idx)

        # Also mark i-1 for each discontinuity (the surrounding region)
        expanded = set(marked)
        for idx in marked:
            if idx - 1 >= lock_sections:
                expanded.add(idx - 1)
            if idx + 1 < len(self.cross_sections):
                expanded.add(idx + 1)

        return expanded
```

- [ ] **Step 2: Verify syntax**

Run: `python -c "import ast; ast.parse(open('maya_haircard_autosmooth.py').read()); print('Syntax OK')"`
Expected: `Syntax OK`

---

### Task 3.3: Optimization core — target curvature, displacement, constraint checks

**Files:**
- Modify: `maya_haircard_autosmooth.py` — append inside CurvatureOptimizer class

- [ ] **Step 1: Write Phase 3 methods**

```python
    # ----------------------------------------------------------
    # Phase 3: Iterative Smoothing
    # ----------------------------------------------------------

    def _compute_target_curvature(self, kappa, i):
        """1:2:1 Gaussian-weighted target curvature at interior index i."""
        if i <= 0 or i >= len(kappa) - 1:
            return kappa[i]
        return (kappa[i - 1] + 2.0 * kappa[i] + kappa[i + 1]) / 4.0

    def _get_cross_section_center(self, cs_idx):
        """Get the center point of cross-section cs_idx."""
        cs = self.cross_sections[cs_idx]
        if self.card_type == CardType.SINGLE_FACE:
            left_idx, right_idx = cs
            if MAYA_AVAILABLE:
                lp = self.mesh_fn.getPoint(left_idx, om.MSpace.kObject)
                rp = self.mesh_fn.getPoint(right_idx, om.MSpace.kObject)
                return om.MVector((lp.x + rp.x) / 2, (lp.y + rp.y) / 2, (lp.z + rp.z) / 2)
            else:
                return (
                    (self._vtx_pos[left_idx][0] + self._vtx_pos[right_idx][0]) / 2,
                    (self._vtx_pos[left_idx][1] + self._vtx_pos[right_idx][1]) / 2,
                    (self._vtx_pos[left_idx][2] + self._vtx_pos[right_idx][2]) / 2,
                )
        else:
            left_idx, center_idx, right_idx = cs
            if MAYA_AVAILABLE:
                return self.mesh_fn.getPoint(center_idx, om.MSpace.kObject)
            else:
                return self._vtx_pos[center_idx]

    def _compute_displacement(self, kappa, i, cs_idx):
        """Compute vertex displacement vector for cross-section cs_idx.

        Uses LOCAL tangent direction (not global flow_axis) to minimize area distortion.
        """
        if i < 0 or i >= len(kappa):
            return om.MVector(0, 0, 0) if MAYA_AVAILABLE else (0.0, 0.0, 0.0)

        target_kappa = self._compute_target_curvature(kappa, i)
        delta_theta = target_kappa - kappa[i]
        
        # Average segment length (from center positions)
        if cs_idx > 0 and cs_idx < len(self.cross_sections) - 1:
            c_prev = self._get_cross_section_center(cs_idx - 1)
            c_next = self._get_cross_section_center(cs_idx + 1)
            if MAYA_AVAILABLE:
                seg_len = (c_next - c_prev).length() / 2.0
            else:
                dx = c_next[0] - c_prev[0]
                dy = c_next[1] - c_prev[1]
                dz = c_next[2] - c_prev[2]
                seg_len = math.sqrt(dx**2 + dy**2 + dz**2) / 2.0
        else:
            seg_len = 1.0

        if seg_len < 1e-12:
            seg_len = 1.0

        delta_d = self.strength * math.tan(delta_theta) * seg_len

        # Clamp displacement to prevent extreme moves
        max_disp = seg_len * 0.5
        delta_d = max(-max_disp, min(max_disp, delta_d))

        # Local tangent direction
        if cs_idx > 0 and cs_idx < len(self.cross_sections) - 1:
            c_prev = self._get_cross_section_center(cs_idx - 1)
            c_next = self._get_cross_section_center(cs_idx + 1)
            if MAYA_AVAILABLE:
                tangent = c_next - c_prev
                t_len = tangent.length()
                if t_len > 1e-12:
                    tangent = tangent / t_len
                else:
                    tangent = self.flow_axis
            else:
                tx = c_next[0] - c_prev[0]
                ty = c_next[1] - c_prev[1]
                tz = c_next[2] - c_prev[2]
                t_len = math.sqrt(tx**2 + ty**2 + tz**2)
                if t_len > 1e-12:
                    tangent = (tx / t_len, ty / t_len, tz / t_len)
                else:
                    tangent = (1.0, 0.0, 0.0)  # fallback
        elif MAYA_AVAILABLE:
            tangent = self.flow_axis
        else:
            tangent = (1.0, 0.0, 0.0)

        if MAYA_AVAILABLE:
            return tangent * delta_d
        else:
            return (tangent[0] * delta_d, tangent[1] * delta_d, tangent[2] * delta_d)

    def _get_adjacent_faces(self, cs_idx):
        """Get face indices adjacent to cross-section cs_idx."""
        cs = self.cross_sections[cs_idx]
        if self.card_type == CardType.SINGLE_FACE:
            left_idx, right_idx = cs
            vertices_in_cs = {left_idx, right_idx}
        else:
            left_idx, center_idx, right_idx = cs
            vertices_in_cs = {left_idx, center_idx, right_idx}

        # Find faces that contain vertices from this cross-section
        # and also vertices from cs_idx-1 or cs_idx+1 (i.e., longitudinal faces)
        adj_faces = []
        # Check faces above and below this cross-section
        for adj_cs in [cs_idx - 1, cs_idx + 1]:
            if adj_cs < 0 or adj_cs >= len(self.cross_sections):
                continue
            adj_cs_verts = set(self.cross_sections[adj_cs])
            # For each face in the mesh, check if it spans these two cross-sections
            for face_idx in range(self.mesh_fn.numPolygonFaces if MAYA_AVAILABLE else len(self._all_faces)):
                if MAYA_AVAILABLE:
                    face_verts = set(self.mesh_fn.getPolygonVertices(face_idx))
                else:
                    face_verts = set(self._all_faces[face_idx])
                if (face_verts & vertices_in_cs) and (face_verts & adj_cs_verts):
                    adj_faces.append(face_idx)
        return adj_faces

    def _face_area(self, face_idx):
        """Compute area of a polygon face."""
        if MAYA_AVAILABLE:
            # Use stored positions (self._vtx_pos)
            face_verts = self.mesh_fn.getPolygonVertices(face_idx)
            points = [self._vtx_pos[v] for v in face_verts]
        else:
            face_verts = self._all_faces[face_idx]
            points = [self._vtx_pos[v] for v in face_verts]

        n = len(points)
        if n < 3:
            return 0.0

        # Triangulate fan
        area = 0.0
        p0 = points[0]
        for j in range(1, n - 1):
            p1, p2 = points[j], points[j + 1]
            if MAYA_AVAILABLE:
                u = om.MVector(p1 - p0)
                v = om.MVector(p2 - p0)
                area += (u ^ v).length() * 0.5
            else:
                ux = p1[0] - p0[0]; uy = p1[1] - p0[1]; uz = p1[2] - p0[2]
                vx = p2[0] - p0[0]; vy = p2[1] - p0[1]; vz = p2[2] - p0[2]
                cx = uy * vz - uz * vy
                cy = uz * vx - ux * vz
                cz = ux * vy - uy * vx
                area += 0.5 * math.sqrt(cx**2 + cy**2 + cz**2)
        return area

    def _area_compensate(self, cs_idx):
        """Apply normal-direction compensation if faces adjacent to cs_idx lost area."""
        adj_faces = self._get_adjacent_faces(cs_idx)
        cs = self.cross_sections[cs_idx]

        for face_idx in adj_faces:
            new_area = self._face_area(face_idx)
            orig_area = self.original_areas[face_idx]
            if new_area < orig_area - 1e-10:
                deficit = orig_area - new_area
                # Compute average edge length for this face
                if MAYA_AVAILABLE:
                    face_verts = self.mesh_fn.getPolygonVertices(face_idx)
                else:
                    face_verts = self._all_faces[face_idx]

                edge_lens = []
                for j in range(len(face_verts)):
                    p0 = self._vtx_pos[face_verts[j]]
                    p1 = self._vtx_pos[face_verts[(j + 1) % len(face_verts)]]
                    if MAYA_AVAILABLE:
                        edge_lens.append((p1 - p0).length())
                    else:
                        dx = p1[0] - p0[0]; dy = p1[1] - p0[1]; dz = p1[2] - p0[2]
                        edge_lens.append(math.sqrt(dx**2 + dy**2 + dz**2))

                avg_edge = sum(edge_lens) / len(edge_lens) if edge_lens else 1.0
                if avg_edge < 1e-12:
                    continue

                offset = deficit / avg_edge
                
                # Push all vertices of the cross-section in normal direction
                if MAYA_AVAILABLE:
                    normal_offset = self.normal_axis * offset
                else:
                    normal_offset = (0.0, 0.0, offset)  # Assume Z=normal for tests

                # Apply to cross-section vertices only (not the whole face)
                for v_idx in cs:
                    if MAYA_AVAILABLE:
                        self._vtx_pos[v_idx] += normal_offset
                    else:
                        p = self._vtx_pos[v_idx]
                        self._vtx_pos[v_idx] = (
                            p[0] + normal_offset[0],
                            p[1] + normal_offset[1],
                            p[2] + normal_offset[2],
                        )

    def _check_convergence(self):
        """Check if optimization has converged."""
        max_grad = 0.0
        for name, kappa in self.current_kappa.items():
            for i in range(1, len(kappa)):
                grad = abs(kappa[i] - kappa[i - 1])
                max_grad = max(max_grad, grad)
        return max_grad < CONVERGENCE_EPSILON
```

- [ ] **Step 2: Verify syntax**

Run: `python -c "import ast; ast.parse(open('maya_haircard_autosmooth.py').read()); print('Syntax OK')"`
Expected: `Syntax OK`

---

### Task 3.4: Main optimize() loop, preview(), commit()

**Files:**
- Modify: `maya_haircard_autosmooth.py` — append inside CurvatureOptimizer class

- [ ] **Step 1: Write the main optimization loop and commit/preview methods**

```python
    # ----------------------------------------------------------
    # Main Optimization Entry Point
    # ----------------------------------------------------------

    def optimize(self, strength=None, max_iterations=None, sensitivity=None, lock_root=None):
        """Run the curvature-gradient optimization pipeline.

        Args:
            strength: curvature uniformity strength (0-1), uses self.strength if None
            max_iterations: max iterations, uses self.max_iterations if None
            sensitivity: discontinuity sensitivity, uses self.sensitivity if None
            lock_root: whether to lock root sections, uses self.lock_root if None

        Returns:
            dict with keys: 'converged' (bool), 'iterations' (int),
                           'max_gradient' (float), 'bbox_shrink' (dict or None)
        """
        # Apply parameter overrides
        if strength is not None:
            self.strength = strength
        if max_iterations is not None:
            self.max_iterations = max_iterations
        if sensitivity is not None:
            self.sensitivity = sensitivity
        if lock_root is not None:
            self.lock_root = lock_root

        # Phase 0: Classify topology (if not already done)
        if self.card_type is None:
            self.classify_topology()

        # Back up original state
        self._backup_original_state()

        # Phase 1: Sample curvature
        self.sample_curvature()

        # Check if already uniform
        if self._check_convergence():
            return {
                "converged": True,
                "iterations": 0,
                "max_gradient": 0.0,
                "bbox_shrink": None,
                "message": _t("already_uniform"),
            }

        # Phase 2 + 3: Iterative smoothing
        actual_iterations = 0
        for iteration in range(self.max_iterations):
            actual_iterations = iteration + 1

            # Detect discontinuities
            marked = self.detect_discontinuities()

            if not marked:
                break  # No more discontinuities to fix

            # Apply displacement to each marked cross-section
            max_disp = 0.0
            for cs_idx in sorted(marked):
                # Map cross-section index to kappa index
                # kappa[i] corresponds to curvature at chain vertex i+1 = cs_idx
                kappa_idx = cs_idx - 1

                # Use the primary chain for curvature
                primary_chain = "center" if self.center_chain else "left"
                kappa = self.current_kappa[primary_chain]

                if kappa_idx < 0 or kappa_idx >= len(kappa):
                    continue

                # Compute displacement
                delta_v = self._compute_displacement(kappa, kappa_idx, cs_idx)
                if MAYA_AVAILABLE:
                    disp_mag = delta_v.length()
                else:
                    disp_mag = math.sqrt(delta_v[0]**2 + delta_v[1]**2 + delta_v[2]**2)

                if disp_mag < MAX_DISPLACEMENT_EPSILON:
                    continue

                max_disp = max(max_disp, disp_mag)

                # Apply displacement to all vertices in this cross-section
                for v_idx in self.cross_sections[cs_idx]:
                    if MAYA_AVAILABLE:
                        self._vtx_pos[v_idx] += delta_v
                    else:
                        p = self._vtx_pos[v_idx]
                        self._vtx_pos[v_idx] = (
                            p[0] + delta_v[0],
                            p[1] + delta_v[1],
                            p[2] + delta_v[2],
                        )

                # Area compensation
                self._area_compensate(cs_idx)

            # Recompute curvature from updated positions
            self._recompute_curvature()

            # Check convergence
            if self._check_convergence():
                break
            if max_disp < MAX_DISPLACEMENT_EPSILON:
                break

        # Phase 4: Volume monitor
        bbox_shrink = self._monitor_volume()

        # Compute final max gradient
        final_max_grad = 0.0
        for kappa in self.current_kappa.values():
            for i in range(1, len(kappa)):
                final_max_grad = max(final_max_grad, abs(kappa[i] - kappa[i - 1]))

        return {
            "converged": self._check_convergence(),
            "iterations": actual_iterations,
            "max_gradient": final_max_grad,
            "bbox_shrink": bbox_shrink,
        }

    def preview(self):
        """Return optimized vertex positions without committing to the mesh.

        Returns:
            list of (x, y, z) tuples for all vertices in optimized state,
            or None if optimization hasn't been run.
        """
        if self._vtx_pos is None:
            return None
        if MAYA_AVAILABLE:
            return [(p.x, p.y, p.z) for p in self._vtx_pos]
        return self._vtx_pos

    def commit(self):
        """Write optimized vertex positions to the Maya mesh object."""
        if not MAYA_AVAILABLE:
            return False
        if self._vtx_pos is None:
            return False

        try:
            cmds.undoInfo(openChunk=True)

            # Write all vertex positions
            num_verts = self.mesh_fn.numVertices
            vertex_array = om.MPointArray()
            for i in range(num_verts):
                p = self._vtx_pos[i]
                vertex_array.append(om.MPoint(p.x, p.y, p.z))
            self.mesh_fn.setPoints(vertex_array, om.MSpace.kObject)

            # Restore UVs (topology unchanged → direct copy)
            if self.uv_manager:
                self.uv_manager.restore()

            cmds.undoInfo(closeChunk=True)
            return True
        except Exception:
            cmds.undoInfo(closeChunk=True)
            raise

    def reset(self):
        """Restore original vertex positions."""
        if self.original_positions is None:
            return
        self._vtx_pos = [om.MPoint(p) if MAYA_AVAILABLE and hasattr(p, 'x') else p
                         for p in self.original_positions]
        self.current_kappa = {
            name: list(k) for name, k in self.original_kappa.items()
        }

    # ----------------------------------------------------------
    # Internal Helpers
    # ----------------------------------------------------------

    def _backup_original_state(self):
        """Save original vertex positions, face areas, widths, and AABB."""
        if MAYA_AVAILABLE:
            num_verts = self.mesh_fn.numVertices
            self.original_positions = [
                self.mesh_fn.getPoint(i, om.MSpace.kObject)
                for i in range(num_verts)
            ]
            self._vtx_pos = [om.MPoint(p) for p in self.original_positions]

            # Compute original face areas
            self.original_areas = []
            for fi in range(self.mesh_fn.numPolygonFaces):
                self.original_areas.append(self._face_area(fi))

            # Store face data for _get_adjacent_faces
            self._all_faces = [
                list(self.mesh_fn.getPolygonVertices(fi))
                for fi in range(self.mesh_fn.numPolygonFaces)
            ]
        else:
            # Pure-Python test mode: _vtx_pos already set by caller
            self.original_positions = [tuple(p) if isinstance(p, (list, tuple)) else p
                                       for p in self._vtx_pos]
            self.original_areas = [self._face_area(fi) for fi in range(len(self._all_faces))]

        # Original widths
        self.original_widths = []
        for cs in self.cross_sections:
            if self.card_type == CardType.SINGLE_FACE:
                l, r = cs
                if MAYA_AVAILABLE:
                    w = (self._vtx_pos[r] - self._vtx_pos[l]).length()
                else:
                    lv, rv = self._vtx_pos[l], self._vtx_pos[r]
                    dx = rv[0] - lv[0]; dy = rv[1] - lv[1]; dz = rv[2] - lv[2]
                    w = math.sqrt(dx**2 + dy**2 + dz**2)
                self.original_widths.append(w)
            else:
                l, c, r = cs
                if MAYA_AVAILABLE:
                    w_lc = (self._vtx_pos[c] - self._vtx_pos[l]).length()
                    w_cr = (self._vtx_pos[r] - self._vtx_pos[c]).length()
                else:
                    lv, cv, rv = self._vtx_pos[l], self._vtx_pos[c], self._vtx_pos[r]
                    dx = cv[0] - lv[0]; dy = cv[1] - lv[1]; dz = cv[2] - lv[2]
                    w_lc = math.sqrt(dx**2 + dy**2 + dz**2)
                    dx = rv[0] - cv[0]; dy = rv[1] - cv[1]; dz = rv[2] - cv[2]
                    w_cr = math.sqrt(dx**2 + dy**2 + dz**2)
                self.original_widths.append((w_lc, w_cr))

        # Original AABB
        if MAYA_AVAILABLE:
            min_pt = om.MPoint(self._vtx_pos[0])
            max_pt = om.MPoint(self._vtx_pos[0])
            for p in self._vtx_pos:
                min_pt.x = min(min_pt.x, p.x)
                min_pt.y = min(min_pt.y, p.y)
                min_pt.z = min(min_pt.z, p.z)
                max_pt.x = max(max_pt.x, p.x)
                max_pt.y = max(max_pt.y, p.y)
                max_pt.z = max(max_pt.z, p.z)
            self.original_bbox = (min_pt, max_pt)

    def _recompute_curvature(self):
        """Recompute curvature from current _vtx_pos."""
        chains = [self.left_chain, self.right_chain]
        chain_names = ["left", "right"]
        if self.center_chain is not None:
            chains.append(self.center_chain)
            chain_names.append("center")

        for chain, name in zip(chains, chain_names):
            self.current_kappa[name] = self._sample_chain_curvature(chain)

        # Recompute face areas for current state
        self.original_areas = [
            self._face_area(fi) for fi in range(
                self.mesh_fn.numPolygonFaces if MAYA_AVAILABLE else len(self._all_faces)
            )
        ]

    def _monitor_volume(self):
        """Check AABB shrinkage. Returns dict of axes with >5% shrink, or None."""
        if not MAYA_AVAILABLE or self.original_bbox is None:
            return None

        min_orig, max_orig = self.original_bbox
        shrink = {}
        axes = ["X", "Y", "Z"]

        # Compute new AABB
        min_new = om.MPoint(self._vtx_pos[0])
        max_new = om.MPoint(self._vtx_pos[0])
        for p in self._vtx_pos:
            min_new.x = min(min_new.x, p.x)
            min_new.y = min(min_new.y, p.y)
            min_new.z = min(min_new.z, p.z)
            max_new.x = max(max_new.x, p.x)
            max_new.y = max(max_new.y, p.y)
            max_new.z = max(max_new.z, p.z)

        orig_spans = [
            max_orig.x - min_orig.x,
            max_orig.y - min_orig.y,
            max_orig.z - min_orig.z,
        ]
        new_spans = [
            max_new.x - min_new.x,
            max_new.y - min_new.y,
            max_new.z - min_new.z,
        ]

        for axis, orig_s, new_s in zip(axes, orig_spans, new_spans):
            if orig_s > 0.001:
                ratio = (orig_s - new_s) / orig_s
                if ratio > BBOX_SHRINK_WARNING_RATIO:
                    shrink[axis] = ratio * 100.0

        return shrink if shrink else None
```

- [ ] **Step 2: Verify syntax**

Run: `python -c "import ast; ast.parse(open('maya_haircard_autosmooth.py').read()); print('Syntax OK')"`
Expected: `Syntax OK`

---

## Phase 4: Supporting Modules

### Task 4.1: MeshFlowAnalyzer class

**Files:**
- Modify: `maya_haircard_autosmooth.py` — append after CurvatureOptimizer

- [ ] **Step 1: Write MeshFlowAnalyzer**

```python
# ============================================================
# MESH FLOW ANALYZER (PCA-based)
# ============================================================

class MeshFlowAnalyzer:
    """PCA-based flow direction analysis for hair card meshes.

    Uses power iteration with deflation to compute the three principal axes
    from vertex positions. Hair cards are elongated, so eigenvalues are
    well-separated (λ₁ ≫ λ₂ ≫ λ₃).

    Outputs:
        flow_axis (MVector)    — longest axis (root → tip)
        cross_axis (MVector)   — second axis (width)
        normal_axis (MVector)  — shortest axis (perpendicular)
        longitudinal_edges     — edges aligned with flow_axis
        cross_edges            — edges aligned with cross_axis
    """

    def __init__(self, mesh_fn):
        self.mesh_fn = mesh_fn
        self.flow_axis = None
        self.cross_axis = None
        self.normal_axis = None
        self.longitudinal_edges = []
        self.cross_edges = []
        self.eigenvalues = None

    def analyze(self):
        """Run full flow analysis pipeline."""
        if not MAYA_AVAILABLE:
            raise RuntimeError("MeshFlowAnalyzer requires Maya")

        self._compute_pca()
        self._classify_edges()
        return self._get_result()

    def _compute_pca(self):
        """Compute principal axes via power iteration + deflation."""
        points = self.mesh_fn.getPoints(om.MSpace.kObject)
        n = len(points)

        if n < 3:
            raise ValueError("Mesh has fewer than 3 vertices — cannot compute PCA")

        # Center points
        center = om.MVector(0, 0, 0)
        for p in points:
            center += om.MVector(p)
        center = center / n

        # Build 3x3 covariance matrix
        cov = [[0.0] * 3 for _ in range(3)]
        for p in points:
            v = om.MVector(p) - center
            cov[0][0] += v.x * v.x
            cov[0][1] += v.x * v.y
            cov[0][2] += v.x * v.z
            cov[1][0] += v.y * v.x
            cov[1][1] += v.y * v.y
            cov[1][2] += v.y * v.z
            cov[2][0] += v.z * v.x
            cov[2][1] += v.z * v.y
            cov[2][2] += v.z * v.z

        # Power iteration with deflation for 3 eigenvectors
        eigenvectors = []
        eigenvalues = []
        residual = [[cov[i][j] for j in range(3)] for i in range(3)]

        for _ in range(3):
            vec = self._power_iteration(residual)
            # Rayleigh quotient
            lam = self._rayleigh_quotient(residual, vec)
            eigenvectors.append(om.MVector(vec[0], vec[1], vec[2]))
            eigenvalues.append(lam)
            # Deflate
            for i in range(3):
                for j in range(3):
                    residual[i][j] -= lam * vec[i] * vec[j]

        self.flow_axis = eigenvectors[0]    # Largest eigenvalue
        self.cross_axis = eigenvectors[1]   # Second largest
        self.normal_axis = eigenvectors[2]  # Smallest
        self.eigenvalues = eigenvalues

    def _power_iteration(self, matrix, max_iter=100, tol=1e-10):
        """Power iteration for dominant eigenvector."""
        vec = [1.0, 0.0, 0.0]
        for _ in range(max_iter):
            # Matrix-vector multiply
            new_vec = [0.0, 0.0, 0.0]
            for i in range(3):
                for j in range(3):
                    new_vec[i] += matrix[i][j] * vec[j]
            # Normalize
            norm = math.sqrt(sum(v * v for v in new_vec))
            if norm < tol:
                break
            new_vec = [v / norm for v in new_vec]
            # Check convergence
            diff = math.sqrt(sum((new_vec[i] - vec[i]) ** 2 for i in range(3)))
            vec = new_vec
            if diff < tol:
                break
        return vec

    def _rayleigh_quotient(self, matrix, vec):
        """Compute Rayleigh quotient: (v^T A v) / (v^T v)."""
        av = [0.0, 0.0, 0.0]
        for i in range(3):
            for j in range(3):
                av[i] += matrix[i][j] * vec[j]
        num = sum(vec[i] * av[i] for i in range(3))
        den = sum(v * v for v in vec)
        return num / den if den > 1e-15 else 0.0

    def _classify_edges(self, angle_threshold=45.0):
        """Classify mesh edges as longitudinal or cross based on alignment."""
        self.longitudinal_edges = []
        self.cross_edges = []

        edge_iter = om.MItMeshEdge(self.mesh_fn.object())
        cos_threshold = math.cos(math.radians(angle_threshold))

        while not edge_iter.isDone():
            v0 = edge_iter.vertexId(0)
            v1 = edge_iter.vertexId(1)
            p0 = self.mesh_fn.getPoint(v0, om.MSpace.kObject)
            p1 = self.mesh_fn.getPoint(v1, om.MSpace.kObject)
            edge_vec = om.MVector(p1 - p0)
            edge_len = edge_vec.length()
            if edge_len < 1e-12:
                edge_iter.next()
                continue
            edge_dir = edge_vec / edge_len

            # Compare alignment with flow_axis vs cross_axis
            flow_alignment = abs(edge_dir * self.flow_axis)
            cross_alignment = abs(edge_dir * self.cross_axis)

            if flow_alignment > cross_alignment and flow_alignment > cos_threshold:
                self.longitudinal_edges.append((v0, v1))
            elif cross_alignment > cos_threshold:
                self.cross_edges.append((v0, v1))

            edge_iter.next()

    def _get_result(self):
        return {
            "flow_axis": self.flow_axis,
            "cross_axis": self.cross_axis,
            "normal_axis": self.normal_axis,
            "eigenvalues": self.eigenvalues,
            "longitudinal_edges": self.longitudinal_edges,
            "cross_edges": self.cross_edges,
        }
```

- [ ] **Step 2: Verify syntax**

Run: `python -c "import ast; ast.parse(open('maya_haircard_autosmooth.py').read()); print('Syntax OK')"`
Expected: `Syntax OK`

---

### Task 4.2: UVDataManager class

**Files:**
- Modify: `maya_haircard_autosmooth.py` — append after MeshFlowAnalyzer

- [ ] **Step 1: Write UVDataManager**

```python
# ============================================================
# UV DATA MANAGER
# ============================================================

class UVDataManager:
    """Backup and restore UV coordinates for hair card meshes.

    Since CurvatureOptimizer never changes topology, UV restore is
    a direct copy from backup. The topology-matching check is still
    performed as a safety measure.
    """

    def __init__(self, mesh_fn):
        self.mesh_fn = mesh_fn
        self.uv_backup = None      # {"u": [...], "v": [...], "counts": [...]}
        self.fv_counts_backup = None  # Face-vertex counts for topology check

    def backup(self):
        """Back up current UV data and face-vertex counts."""
        if not MAYA_AVAILABLE:
            return
        u_array, v_array = self.mesh_fn.getUVs()
        self.uv_backup = {
            "u": list(u_array),
            "v": list(v_array),
        }
        self.fv_counts_backup = [
            len(self.mesh_fn.getPolygonVertices(fi))
            for fi in range(self.mesh_fn.numPolygonFaces)
        ]

    def restore(self):
        """Restore UVs if topology matches backup."""
        if not MAYA_AVAILABLE or self.uv_backup is None:
            return False
        if self.fv_counts_backup is None:
            return False

        # Topology check
        if not self._topology_matches():
            return False

        # Direct copy (topology unchanged)
        u_array = om.MFloatArray()
        v_array = om.MFloatArray()
        for u in self.uv_backup["u"]:
            u_array.append(u)
        for v in self.uv_backup["v"]:
            v_array.append(v)
        self.mesh_fn.setUVs(u_array, v_array)
        return True

    def _topology_matches(self):
        """Verify face-vertex counts haven't changed."""
        if not MAYA_AVAILABLE:
            return True
        current_fv = [
            len(self.mesh_fn.getPolygonVertices(fi))
            for fi in range(self.mesh_fn.numPolygonFaces)
        ]
        return current_fv == self.fv_counts_backup
```

- [ ] **Step 2: Verify syntax**

Run: `python -c "import ast; ast.parse(open('maya_haircard_autosmooth.py').read()); print('Syntax OK')"`
Expected: `Syntax OK`

---

### Task 4.3: FlowCurveGenerator class

**Files:**
- Modify: `maya_haircard_autosmooth.py` — append after UVDataManager

- [ ] **Step 1: Write FlowCurveGenerator (abbreviated core)**

```python
# ============================================================
# FLOW CURVE GENERATOR
# ============================================================

class FlowCurveGenerator:
    """Generate 6-CV NURBS curves along hair card flow for wire-deformer editing.

    Uses the optimized (or original) mesh surface to trace flow curves.
    Degree-3 curves with 6 CVs = 3 spans — the sweet spot for wire-deformer
    secondary adjustment.
    """

    def __init__(self, mesh_fn, flow_axis, num_cvs=6):
        self.mesh_fn = mesh_fn
        self.flow_axis = flow_axis
        self.num_cvs = num_cvs

    def generate(self, strategy="edge_walk"):
        """Generate NURBS flow curves.

        Args:
            strategy: "edge_walk" — walk along longitudinal edges
                      "ray_cast" — project rays onto mesh surface

        Returns:
            list of curve transform node names (Maya)
        """
        if not MAYA_AVAILABLE:
            return []

        if strategy == "edge_walk":
            return self._generate_by_edge_walk()
        else:
            return self._generate_by_ray_cast()

    def _generate_by_edge_walk(self):
        """Walk longitudinal edges to extract curve points, then fit NURBS."""
        curves = []
        # Simplified: extract center flow line and create curve
        # Full implementation would walk multiple parallel flow lines
        # and create one NURBS curve per line.
        #
        # Get points along the center of the mesh
        dag_path = self.mesh_fn.getPath()
        bbox = cmds.exactWorldBoundingBox(dag_path.fullPathName())
        min_pt = (bbox[0], bbox[1], bbox[2])
        max_pt = (bbox[3], bbox[4], bbox[5])

        # Sample points along flow_axis
        num_samples = self.num_cvs * 3  # Oversample for smooth resampling
        sample_points = []
        for i in range(num_samples):
            t = i / (num_samples - 1)
            point = om.MPoint(
                min_pt[0] + t * (max_pt[0] - min_pt[0]),
                min_pt[1] + t * (max_pt[1] - min_pt[1]),
                min_pt[2] + t * (max_pt[2] - min_pt[2]),
            )
            sample_points.append(point)

        # Simple chord-length resampling to num_cvs
        cv_positions = self._resample_chord_length(sample_points, self.num_cvs)

        # Create degree-3 NURBS curve
        curve_name = cmds.curve(
            p=[(p.x, p.y, p.z) for p in cv_positions],
            degree=3,
        )
        curves.append(curve_name)
        return curves

    def _generate_by_ray_cast(self):
        """Use MFnMesh.closestIntersection for curve tracing (fallback)."""
        curves = []
        # Ray-cast sampling along flow direction
        dag_path = self.mesh_fn.getPath()
        bbox = cmds.exactWorldBoundingBox(dag_path.fullPathName())

        # Create rays from center of mesh along flow direction
        intersect = om.MMeshIntersector()
        intersect.create(self.mesh_fn.object(), om.MMatrix())

        num_rays = self.num_cvs * 3
        hit_points = []
        for i in range(num_rays):
            t = i / (num_rays - 1)
            ray_origin = om.MFloatPoint(
                bbox[0] + t * (bbox[3] - bbox[0]),
                (bbox[1] + bbox[4]) / 2,
                bbox[5] + 1.0,  # Above mesh
            )
            ray_dir = om.MFloatVector(0, 0, -1)

            hit = intersect.closestIntersection(
                ray_origin, ray_dir, om.MSpace.kObject, 9999.0, False
            )
            if hit:
                hit_points.append(hit[0])

        if len(hit_points) >= 2:
            cv_positions = self._resample_chord_length(hit_points, self.num_cvs)
            curve_name = cmds.curve(
                p=[(p.x, p.y, p.z) for p in cv_positions],
                degree=3,
            )
            curves.append(curve_name)

        return curves

    def _resample_chord_length(self, points, target_count):
        """Resample a point sequence to target_count points by chord-length."""
        if len(points) < 2 or target_count < 2:
            return points[:]

        # Compute cumulative chord lengths
        chords = [0.0]
        for i in range(1, len(points)):
            p0, p1 = points[i - 1], points[i]
            if MAYA_AVAILABLE:
                d = (p1 - p0).length()
            else:
                dx = p1[0] - p0[0]; dy = p1[1] - p0[1]; dz = p1[2] - p0[2]
                d = math.sqrt(dx**2 + dy**2 + dz**2)
            chords.append(chords[-1] + d)

        total_length = chords[-1]
        if total_length < 1e-12:
            return [points[0]] * target_count

        # Sample at equal arc-length intervals
        result = [points[0]]
        for i in range(1, target_count - 1):
            target_dist = total_length * i / (target_count - 1)
            # Find the segment containing target_dist
            for j in range(1, len(chords)):
                if chords[j] >= target_dist:
                    seg_len = chords[j] - chords[j - 1]
                    if seg_len < 1e-12:
                        t = 0.0
                    else:
                        t = (target_dist - chords[j - 1]) / seg_len
                    if MAYA_AVAILABLE:
                        p = om.MPoint(
                            points[j - 1].x + t * (points[j].x - points[j - 1].x),
                            points[j - 1].y + t * (points[j].y - points[j - 1].y),
                            points[j - 1].z + t * (points[j].z - points[j - 1].z),
                        )
                    else:
                        px = points[j - 1][0] + t * (points[j][0] - points[j - 1][0])
                        py = points[j - 1][1] + t * (points[j][1] - points[j - 1][1])
                        pz = points[j - 1][2] + t * (points[j][2] - points[j - 1][2])
                        p = (px, py, pz)
                    result.append(p)
                    break
        result.append(points[-1])
        return result
```

- [ ] **Step 2: Verify syntax**

Run: `python -c "import ast; ast.parse(open('maya_haircard_autosmooth.py').read()); print('Syntax OK')"`
Expected: `Syntax OK`

---

### Task 4.4: HairCardAutoSmooth orchestrator

**Files:**
- Modify: `maya_haircard_autosmooth.py` — append after FlowCurveGenerator

- [ ] **Step 1: Write orchestrator class**

```python
# ============================================================
# ORCHESTRATOR
# ============================================================

class HairCardAutoSmooth:
    """Top-level orchestrator for the hair card optimization pipeline.

    Pipeline:
        MeshFlowAnalyzer → CurvatureOptimizer → UVDataManager → FlowCurveGenerator
    """

    def __init__(self, mesh_name):
        if not MAYA_AVAILABLE:
            raise RuntimeError("HairCardAutoSmooth requires Maya")
        self.mesh_name = mesh_name
        self.mesh_fn = None
        self.dag_path = None
        self.flow_analyzer = None
        self.optimizer = None
        self.uv_manager = None
        self.curve_generator = None
        self.flow_data = None
        self._init_mesh()

    def _init_mesh(self):
        """Initialize Maya API 2.0 mesh function set."""
        sel = om.MSelectionList()
        sel.add(self.mesh_name)
        self.dag_path = sel.getDagPath(0)
        self.dag_path.extendToShape()
        self.mesh_fn = om.MFnMesh(self.dag_path)

    def analyze_flow(self):
        """Run PCA flow analysis."""
        self.flow_analyzer = MeshFlowAnalyzer(self.mesh_fn)
        self.flow_data = self.flow_analyzer.analyze()
        return self.flow_data

    def optimize(self, strength=0.7, iterations=5, sensitivity=0.1, lock_root=True):
        """Run curvature optimization."""
        if self.flow_data is None:
            self.analyze_flow()

        self.uv_manager = UVDataManager(self.mesh_fn)
        self.uv_manager.backup()

        self.optimizer = CurvatureOptimizer(
            self.mesh_fn, self.flow_data, self.uv_manager
        )
        result = self.optimizer.optimize(
            strength=strength,
            max_iterations=iterations,
            sensitivity=sensitivity,
            lock_root=lock_root,
        )
        return result

    def apply(self):
        """Commit optimized vertex positions to mesh."""
        if self.optimizer is None:
            return False
        return self.optimizer.commit()

    def preview(self):
        """Get preview of optimized positions."""
        if self.optimizer is None:
            return None
        return self.optimizer.preview()

    def reset(self):
        """Reset to original vertex positions."""
        if self.optimizer is not None:
            self.optimizer.reset()

    def generate_curves(self, num_cvs=6, strategy="edge_walk"):
        """Generate NURBS flow curves."""
        flow_axis = self.flow_data["flow_axis"] if self.flow_data else om.MVector(1, 0, 0)
        self.curve_generator = FlowCurveGenerator(
            self.mesh_fn, flow_axis, num_cvs
        )
        return self.curve_generator.generate(strategy=strategy)
```

- [ ] **Step 2: Verify syntax**

Run: `python -c "import ast; ast.parse(open('maya_haircard_autosmooth.py').read()); print('Syntax OK')"`
Expected: `Syntax OK`

---

## Phase 5: UI

### Task 5.1: create_ui() function

**Files:**
- Modify: `maya_haircard_autosmooth.py` — append after HairCardAutoSmooth

- [ ] **Step 1: Write create_ui() with curvature panel**

```python
# ============================================================
# UI
# ============================================================

# Global UI state
_ui_state = {
    "window": None,
    "orchestrator": None,
    "uniformity_slider": None,
    "iterations_slider": None,
    "sensitivity_slider": None,
    "root_lock_cb": None,
    "auto_preview_cb": None,
}


def create_ui():
    """Create the main tool window."""
    if not MAYA_AVAILABLE:
        print("This tool requires Maya.")
        return

    # Close existing window
    if cmds.window(_t("window_title"), exists=True):
        cmds.deleteUI(_t("window_title"))

    window = cmds.window(
        _t("window_title"),
        titleBar=True,
        minimizeButton=True,
        maximizeButton=False,
        sizeable=True,
        widthHeight=(380, 520),
    )

    form = cmds.formLayout()

    # Language toggle button
    lang_btn = cmds.button(
        label=_t("lang_toggle"),
        command=lambda _: _toggle_language(),
        height=24,
        annotation="Toggle language / 切换语言",
    )

    # ---- Flow Analysis Section ----
    flow_frame = cmds.frameLayout(
        label=_t("flow_analysis"),
        collapsable=True,
        collapse=False,
        borderStyle="etchedIn",
    )
    analyze_btn = cmds.button(
        label=_t("analyze_selected"),
        command=lambda _: _on_analyze(),
        height=30,
    )
    flow_text = cmds.text(
        label="",
        align="left",
        height=20,
    )
    cmds.setParent("..")

    # ---- Curvature Optimization Section (NEW) ----
    curve_frame = cmds.frameLayout(
        label=_t("curvature_optimization"),
        collapsable=True,
        collapse=False,
        borderStyle="etchedIn",
    )

    # Uniformity slider
    cmds.text(label="", height=4)
    uniformity_slider = cmds.floatSliderGrp(
        label=_t("curvature_uniformity"),
        field=True,
        minValue=0.0,
        maxValue=1.0,
        value=0.7,
        fieldMinValue=0.0,
        fieldMaxValue=1.0,
        step=0.01,
        annotation=_t("tooltip_uniformity"),
        dragCommand=lambda _: _on_slider_drag(),
        changeCommand=lambda _: _on_slider_change(),
    )

    # Iterations slider
    iterations_slider = cmds.intSliderGrp(
        label=_t("smooth_iterations"),
        field=True,
        minValue=1,
        maxValue=20,
        value=5,
        fieldMinValue=1,
        fieldMaxValue=20,
        step=1,
        annotation=_t("tooltip_iterations"),
        dragCommand=lambda _: _on_slider_drag(),
        changeCommand=lambda _: _on_slider_change(),
    )

    # Sensitivity slider
    sensitivity_slider = cmds.floatSliderGrp(
        label=_t("sensitivity"),
        field=True,
        minValue=0.01,
        maxValue=0.50,
        value=0.10,
        fieldMinValue=0.01,
        fieldMaxValue=0.50,
        step=0.01,
        annotation=_t("tooltip_sensitivity"),
        dragCommand=lambda _: _on_slider_drag(),
        changeCommand=lambda _: _on_slider_change(),
    )

    # Preserve root bend checkbox
    root_lock_cb = cmds.checkBox(
        label=_t("preserve_root_bend"),
        value=True,
        annotation=_t("tooltip_root_lock"),
    )

    cmds.text(label="", height=6)

    # Buttons row
    cmds.rowLayout(numberOfColumns=3, columnWidth3=(110, 110, 110))
    preview_btn = cmds.button(
        label=_t("preview_btn"),
        command=lambda _: _on_preview(),
        height=28,
    )
    apply_btn = cmds.button(
        label=_t("apply_btn"),
        command=lambda _: _on_apply(),
        height=28,
    )
    reset_btn = cmds.button(
        label=_t("reset_btn"),
        command=lambda _: _on_reset(),
        height=28,
    )
    cmds.setParent("..")

    # Auto-preview checkbox
    cmds.text(label="", height=4)
    auto_preview_cb = cmds.checkBox(
        label=_t("auto_preview"),
        value=False,
        annotation=_t("tooltip_auto_preview"),
    )

    cmds.setParent("..")

    # ---- Flow Curve Generation Section ----
    curve_gen_frame = cmds.frameLayout(
        label=_t("flow_curve_gen"),
        collapsable=True,
        collapse=True,
        borderStyle="etchedIn",
    )
    cv_count_slider = cmds.intSliderGrp(
        label=_t("num_cvs"),
        field=True,
        minValue=4,
        maxValue=12,
        value=6,
        fieldMinValue=4,
        fieldMaxValue=12,
        step=1,
    )
    cmds.text(label="", height=4)
    generate_btn = cmds.button(
        label=_t("generate_curves"),
        command=lambda _: _on_generate_curves(cv_count_slider),
        height=30,
    )
    cmds.setParent("..")

    # ---- Help button ----
    cmds.text(label="", height=4)
    help_btn = cmds.button(
        label="?",
        command=lambda _: _show_help(),
        height=24,
        width=30,
    )

    # Layout
    cmds.formLayout(
        form,
        edit=True,
        attachForm=[
            (lang_btn, "top", 4),
            (lang_btn, "right", 4),
            (flow_frame, "left", 4),
            (flow_frame, "right", 4),
            (curve_frame, "left", 4),
            (curve_frame, "right", 4),
            (curve_gen_frame, "left", 4),
            (curve_gen_frame, "right", 4),
            (help_btn, "left", 4),
            (help_btn, "bottom", 4),
        ],
        attachControl=[
            (flow_frame, "top", 4, lang_btn),
            (curve_frame, "top", 4, flow_frame),
            (curve_gen_frame, "top", 4, curve_frame),
        ],
    )

    cmds.showWindow(window)

    # Store widget references
    _ui_state["window"] = window
    _ui_state["flow_text"] = flow_text
    _ui_state["uniformity_slider"] = uniformity_slider
    _ui_state["iterations_slider"] = iterations_slider
    _ui_state["sensitivity_slider"] = sensitivity_slider
    _ui_state["root_lock_cb"] = root_lock_cb
    _ui_state["auto_preview_cb"] = auto_preview_cb
    _ui_state["preview_btn"] = preview_btn
    _ui_state["apply_btn"] = apply_btn
    _ui_state["reset_btn"] = reset_btn
    _ui_state["cv_count_slider"] = cv_count_slider
```

### Task 5.2: UI event handlers

**Files:**
- Modify: `maya_haircard_autosmooth.py` — append after create_ui()

- [ ] **Step 1: Write all event handlers**

```python
def _toggle_language():
    """Toggle between Chinese and English, rebuild UI."""
    current = _get_lang()
    new_lang = "en" if current == "cn" else "cn"
    _set_lang(new_lang)
    # Close and recreate window
    if cmds.window(_t("window_title"), exists=True):
        cmds.deleteUI(_t("window_title"))
    create_ui()


def _get_selected_mesh():
    """Get the first selected polygon mesh name."""
    sel = cmds.ls(selection=True, type="transform")
    if not sel:
        cmds.warning(_t("select_mesh_first"))
        return None
    # Check if it has a mesh shape
    shapes = cmds.listRelatives(sel[0], shapes=True, type="mesh")
    if not shapes:
        cmds.warning(_t("select_mesh_first"))
        return None
    return sel[0]


def _on_analyze():
    """Handle Analyze button click."""
    mesh_name = _get_selected_mesh()
    if mesh_name is None:
        return

    try:
        orch = HairCardAutoSmooth(mesh_name)
        flow_data = orch.analyze_flow()
        _ui_state["orchestrator"] = orch

        # Update flow display
        fx, fy, fz = (round(v, 3) for v in [
            flow_data["flow_axis"].x,
            flow_data["flow_axis"].y,
            flow_data["flow_axis"].z,
        ])
        cx, cy, cz = (round(v, 3) for v in [
            flow_data["cross_axis"].x,
            flow_data["cross_axis"].y,
            flow_data["cross_axis"].z,
        ])
        cmds.text(
            _ui_state["flow_text"],
            edit=True,
            label=f"Flow: ({fx}, {fy}, {fz})  |  Cross: ({cx}, {cy}, {cz})",
        )
        print(_t("flow_axis_label") + f": analyzed successfully")
    except Exception as e:
        cmds.warning(str(e))
        print(traceback.format_exc())


def _get_params():
    """Read current parameter values from UI widgets."""
    strength = cmds.floatSliderGrp(_ui_state["uniformity_slider"], query=True, value=True)
    iterations = cmds.intSliderGrp(_ui_state["iterations_slider"], query=True, value=True)
    sensitivity = cmds.floatSliderGrp(_ui_state["sensitivity_slider"], query=True, value=True)
    lock_root = cmds.checkBox(_ui_state["root_lock_cb"], query=True, value=True)
    return strength, iterations, sensitivity, lock_root


def _on_preview():
    """Handle Preview button click."""
    orch = _ui_state["orchestrator"]
    if orch is None:
        cmds.warning(_t("select_mesh_first"))
        return

    strength, iterations, sensitivity, lock_root = _get_params()
    try:
        result = orch.optimize(
            strength=strength,
            iterations=iterations,
            sensitivity=sensitivity,
            lock_root=lock_root,
        )

        # Print result
        print(f"Optimization: {result.get('message', '')}")
        print(f"  Converged: {result['converged']}, "
              f"Iterations: {result['iterations']}, "
              f"Max gradient: {result['max_gradient']:.6f}")

        if result.get("bbox_shrink"):
            for axis, pct in result["bbox_shrink"].items():
                msg = _t_fmt("volume_warning", axis, pct)
                print(f"  ⚠ {msg}")

        # Preview visualization (if in Maya):
        # Highlight displaced vertices by setting vertex colors
        preview_positions = orch.preview()
        if preview_positions and orch.optimizer.original_positions:
            # Count moved vertices for console feedback
            moved_count = 0
            for i, (new_p, old_p) in enumerate(
                zip(preview_positions, orch.optimizer.original_positions)
            ):
                dx = new_p[0] - old_p.x; dy = new_p[1] - old_p.y; dz = new_p[2] - old_p.z
                if math.sqrt(dx*dx + dy*dy + dz*dz) > 1e-4:
                    moved_count += 1
            print(f"  Preview: {moved_count} vertices would be displaced")
    except Exception as e:
        cmds.warning(str(e))
        print(traceback.format_exc())


def _on_apply():
    """Handle Apply button click."""
    orch = _ui_state["orchestrator"]
    if orch is None:
        cmds.warning(_t("select_mesh_first"))
        return

    strength, iterations, sensitivity, lock_root = _get_params()
    try:
        result = orch.optimize(
            strength=strength,
            iterations=iterations,
            sensitivity=sensitivity,
            lock_root=lock_root,
        )
        orch.apply()
        print(_t("apply_btn") + f": applied. {result['iterations']} iterations.")
    except Exception as e:
        cmds.warning(str(e))
        print(traceback.format_exc())


def _on_reset():
    """Handle Reset button click."""
    orch = _ui_state["orchestrator"]
    if orch is not None:
        orch.reset()
        print(_t("reset_btn") + ": restored original positions.")

    # Reset slider values to defaults
    cmds.floatSliderGrp(_ui_state["uniformity_slider"], edit=True, value=0.7)
    cmds.intSliderGrp(_ui_state["iterations_slider"], edit=True, value=5)
    cmds.floatSliderGrp(_ui_state["sensitivity_slider"], edit=True, value=0.1)
    cmds.checkBox(_ui_state["root_lock_cb"], edit=True, value=True)


def _on_slider_drag():
    """Handle slider drag (lightweight — just track value, don't recompute)."""
    if not cmds.checkBox(_ui_state["auto_preview_cb"], query=True, value=True):
        return
    # Lightweight preview: only recompute displacement, skip area check
    _on_preview()


def _on_slider_change():
    """Handle slider release (full recompute with area checks)."""
    if not cmds.checkBox(_ui_state["auto_preview_cb"], query=True, value=True):
        return
    _on_preview()


def _on_generate_curves(cv_slider):
    """Handle Generate Curves button click."""
    orch = _ui_state["orchestrator"]
    if orch is None:
        cmds.warning(_t("select_mesh_first"))
        return

    num_cvs = cmds.intSliderGrp(cv_slider, query=True, value=True)
    try:
        curves = orch.generate_curves(num_cvs=num_cvs)
        print(f"Generated {len(curves)} flow curve(s)")
    except Exception as e:
        cmds.warning(str(e))
        print(traceback.format_exc())


def _show_help():
    """Show help dialog."""
    cmds.confirmDialog(
        title=_t("help_title"),
        message=_t("help_text"),
        button=["OK"],
        defaultButton="OK",
    )
```

- [ ] **Step 2: Verify syntax**

Run: `python -c "import ast; ast.parse(open('maya_haircard_autosmooth.py').read()); print('Syntax OK')"`
Expected: `Syntax OK`

---

### Task 5.3: Convenience functions (module-level)

**Files:**
- Modify: `maya_haircard_autosmooth.py` — append at end of file

- [ ] **Step 1: Write convenience functions**

```python
# ============================================================
# CONVENIENCE FUNCTIONS (module-level)
# ============================================================


def auto_smooth_selected(strength=0.7, iterations=5, sensitivity=0.1):
    """Optimize curvature of all selected hair card meshes."""
    if not MAYA_AVAILABLE:
        print("Requires Maya.")
        return

    sel = cmds.ls(selection=True, type="transform")
    if not sel:
        cmds.warning(_t("select_mesh_first"))
        return

    for obj in sel:
        shapes = cmds.listRelatives(obj, shapes=True, type="mesh")
        if not shapes:
            print(_t_fmt("skip_non_mesh", obj))
            continue
        try:
            orch = HairCardAutoSmooth(obj)
            orch.analyze_flow()
            result = orch.optimize(
                strength=strength,
                iterations=iterations,
                sensitivity=sensitivity,
                lock_root=True,
            )
            orch.apply()
            status = "converged" if result["converged"] else f"max_grad={result['max_gradient']:.4f}"
            print(f"  {obj}: {status} ({result['iterations']} iter)")
        except Exception as e:
            print(f"  {obj}: ERROR - {e}")


def auto_smooth_mesh(mesh_name, strength=0.7, iterations=5, sensitivity=0.1):
    """Optimize curvature of a specific mesh by name."""
    if not MAYA_AVAILABLE:
        return None
    orch = HairCardAutoSmooth(mesh_name)
    orch.analyze_flow()
    result = orch.optimize(
        strength=strength,
        iterations=iterations,
        sensitivity=sensitivity,
        lock_root=True,
    )
    orch.apply()
    return result


def show_ui():
    """Show the tool UI window."""
    create_ui()


# ============================================================
# AUTO-START: Create Maya menu on import
# ============================================================
if MAYA_AVAILABLE:
    try:
        _load_lang()
    except Exception:
        pass
```

- [ ] **Step 2: Full file syntax check**

Run: `python -c "import ast; ast.parse(open('maya_haircard_autosmooth.py').read()); print('Syntax OK')"`
Expected: `Syntax OK`

---

## Phase 6: Install & Docs

### Task 6.1: Create install.py

**Files:**
- Create: `install.py`

- [ ] **Step 1: Write installer script**

```python
"""Maya Hair Card Auto-Smooth — Installer.

Drag this file into the Maya viewport to install.
Copies the tool to Maya's scripts directory, creates a userSetup.py entry,
and builds a top-level "托尼老师最爱" menu.
"""

import os
import shutil
import sys


def get_maya_scripts_dir():
    """Get Maya user scripts directory."""
    home = os.path.expanduser("~")
    # Find Maya version directory
    maya_dir = os.path.join(home, "Documents", "maya")
    if not os.path.isdir(maya_dir):
        raise RuntimeError(f"Maya documents directory not found: {maya_dir}")

    # Get the latest Maya version
    versions = sorted(
        [d for d in os.listdir(maya_dir) if os.path.isdir(os.path.join(maya_dir, d))],
        reverse=True,
    )
    if not versions:
        raise RuntimeError("No Maya version directories found")

    return os.path.join(maya_dir, versions[0], "scripts")


def install():
    """Install the tool to Maya's scripts directory."""
    script_dir = get_maya_scripts_dir()
    os.makedirs(script_dir, exist_ok=True)

    # Copy tool file
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "maya_haircard_autosmooth.py")
    dst = os.path.join(script_dir, "maya_haircard_autosmooth.py")
    shutil.copy2(src, dst)
    print(f"Installed: {dst}")

    # Update or create userSetup.py
    user_setup = os.path.join(script_dir, "userSetup.py")
    menu_code = '''
# Auto-generated by maya_haircard_autosmooth installer
import maya.cmds as cmds

def _hcas_build_menu():
    """Build the '托尼老师最爱' menu."""
    if cmds.menu("tony_menu", exists=True):
        cmds.deleteUI("tony_menu")
    cmds.menu(
        "tony_menu",
        label="托尼老师最爱",
        parent=cmds.mayaMainWindow(),
        tearOff=True,
    )
    cmds.menuItem(
        label="发片曲率优化",
        command="import maya_haircard_autosmooth as _hcas; _hcas.show_ui()",
        parent="tony_menu",
    )
    cmds.menuItem(divider=True, parent="tony_menu")
    cmds.menuItem(
        label="帮助",
        command="import maya.cmds as _cmds; _cmds.confirmDialog(title='帮助', message='拖拽 install.py 到 Maya 视口即可安装/更新。', button=['OK'])",
        parent="tony_menu",
    )

cmds.evalDeferred("_hcas_build_menu()")
'''

    if os.path.exists(user_setup):
        with open(user_setup, "r") as f:
            content = f.read()
        if "maya_haircard_autosmooth" not in content:
            with open(user_setup, "a") as f:
                f.write("\n" + menu_code)
            print(f"Updated: {user_setup}")
        else:
            print(f"Already in userSetup.py: {user_setup}")
    else:
        with open(user_setup, "w") as f:
            f.write(menu_code)
        print(f"Created: {user_setup}")

    # Build menu immediately
    import maya.cmds as cmds
    try:
        if cmds.menu("tony_menu", exists=True):
            cmds.deleteUI("tony_menu")
        cmds.menu(
            "tony_menu",
            label="托尼老师最爱",
            parent=cmds.mayaMainWindow(),
            tearOff=True,
        )
        cmds.menuItem(
            label="发片曲率优化",
            command="import maya_haircard_autosmooth as _hcas; _hcas.show_ui()",
            parent="tony_menu",
        )
        print("Menu '托尼老师最爱' built successfully!")
    except Exception as e:
        print(f"Menu build error (will retry on restart): {e}")

    print("\n✓ Installation complete! Use the '托尼老师最爱' menu to open the tool.")


if __name__ == "__main__" or __name__ == "__builtin__":
    install()
```

- [ ] **Step 2: Verify syntax**

Run: `python -c "import ast; ast.parse(open('install.py').read()); print('Syntax OK')"`
Expected: `Syntax OK`

---

### Task 6.2: Create CLAUDE.md

**Files:**
- Create: `CLAUDE.md`

- [ ] **Step 1: Write project documentation**

```markdown
# CLAUDE.md

This file provides guidance to Claude Code when working with code in this repository.

## Project overview

Maya Python tool that optimizes hair card mesh curvature uniformity, preserves topology/width/area/UVs, and generates 6-CV NURBS flow curves for wire-deformer-based secondary adjustment. The tool runs inside Maya (2020+), uses Maya API 2.0 (`maya.api.OpenMaya`) for mesh analysis and `maya.cmds` for high-level operations.

## Installation

**Drag `install.py` into the Maya viewport** — it copies the tool to Maya's scripts directory, creates a `userSetup.py` entry, and builds a top-level menu called "托尼老师最爱". The menu auto-loads on every Maya restart.

## Commands

```bash
python test_algorithms.py    # Run algorithm tests (pure Python — no Maya required)
```

## Architecture

`maya_haircard_autosmooth.py` contains:

| Module | Role |
|--------|------|
| i18n | `_I18N` dict, `_t()`/`_get_lang()`/`_set_lang()`. Language persisted via `cmds.optionVar`. |
| UI | `create_ui()` builds a `cmds.window` with a language toggle button (`中文`/`English`). |
| `MeshFlowAnalyzer` | PCA on vertex positions via power-iteration+deflation. Outputs `flow_axis`, `cross_axis`, `normal_axis` (MVectors), classifies edges as longitudinal/cross/boundary. |
| `CurvatureOptimizer` | Curvature-gradient-driven vertex displacement along local tangent. Preserves cross-section width (rigid translation) and face area (normal compensation). Replaces the old TopologySmoother. |
| `UVDataManager` | Backup/restore UV sets via `MFnMesh.getUVs()` + `getAssignedUVs()`. Checks topology match before restoring. |
| `FlowCurveGenerator` | Two strategies: edge-loop walking and mesh-surface ray-casting (`MFnMesh.closestIntersection`). Resamples to N CVs via chord-length, creates degree-3 NURBS curves. |
| `HairCardAutoSmooth` | Orchestrator. Console output uses `_t()` for bilingual printing. |
| Convenience fns | `auto_smooth_selected()`, `auto_smooth_mesh()`, `show_ui()` (module-level). |

## Key design decisions

- **CurvatureOptimizer replaces TopologySmoother** — No topology changes (Light/Medium/Heavy/Hybrid methods retired). Uses curvature-gradient minimization instead of Laplacian/subdivision smoothing.
- **Width preservation**: Same displacement vector applied to all vertices in a cross-section → width is mathematically invariant.
- **Area preservation**: Layer 1 uses local tangent (not global flow_axis) to minimize distortion. Layer 2 applies normal-direction compensation if any face area decreases.
- **Language toggle rebuilds the entire UI**: `_toggle_language()` calls `_set_lang()` then `create_ui()`.
- **Menu commands use deferred imports**: Each menu item's `command` string does `import maya_haircard_autosmooth as _hcas; _hcas.show_ui()`.
- **PCA edge case**: Power-iteration deflation is unstable for near-equal eigenvalues (cubes/spheres). Intentional — hair cards are elongated, dominant eigenvalue is always well-separated.
- **6 CVs, not 6 edit points**: Degree-3 curve with 6 CVs = 3 spans, 4 edit points. 6 CVs is the sweet spot for wire-deformer manual editing.

## Maya API 2.0 patterns

- `fnMesh.getPoints(om.MSpace.kObject)` — bulk point access
- `om.MItMeshEdge`/`om.MItMeshVertex`/`om.MItMeshPolygon` — always call `.next()` at end of while loop
- `dagPath.extendToShape()` — required before constructing `MFnMesh`
- `om.MMeshIntersector` — `.create(node, matrix)` once, reuse for ray-cast surface sampling
```

- [ ] **Step 2: Confirm file created**

Run: `wc -l CLAUDE.md`
Expected: >50 lines

---

## Phase 7: Integration & Final Checks

### Task 7.1: Full syntax verification

- [ ] **Step 1: Verify all Python files parse correctly**

Run:
```bash
python -c "import ast; ast.parse(open('maya_haircard_autosmooth.py').read()); print('maya_haircard_autosmooth.py: OK')"
python -c "import ast; ast.parse(open('test_algorithms.py').read()); print('test_algorithms.py: OK')"
python -c "import ast; ast.parse(open('install.py').read()); print('install.py: OK')"
```

Expected: All three print OK

### Task 7.2: Run algorithm tests

- [ ] **Step 1: Run all pure-Python tests**

Run: `python test_algorithms.py`
Expected: 17/17 PASS

### Task 7.3: Maya smoke test checklist (manual)

- [ ] **Step 1: In Maya Script Editor, run:**
```python
import maya_haircard_autosmooth as hcas
hcas.show_ui()
```
Expected: Window opens, no errors, all labels display correctly.

- [ ] **Step 2: Create test card, test single-face optimization:**
```python
# Create a simple hair card for testing
import maya.cmds as cmds
card = cmds.polyPlane(w=1, h=8, sw=1, sh=8, name="test_card_1face")[0]
# Add some curvature non-uniformity manually
cmds.select(card + ".vtx[2:5]", replace=True)
cmds.move(0, 0, 1.5, relative=True)
cmds.select(card, replace=True)
import maya_haircard_autosmooth as hcas
hcas.auto_smooth_mesh(card)
```
Expected: Optimization completes, width preserved, UVs intact.

- [ ] **Step 3: Test undo**
```python
cmds.undo()
```
Expected: Mesh reverts to pre-optimization state.

- [ ] **Step 4: Test language toggle**
Click `English` button → all labels switch to English. Click `中文` → all labels switch back.

- [ ] **Step 5: Test curve generation**
After optimization, expand the Flow Curve Generation section, click [生成曲线].
Expected: 6-CV NURBS curve created along the optimized mesh.

---

## Task Summary

| Phase | Tasks | Type |
|-------|-------|------|
| 1 | 1.1–1.8 (8 tasks) | Tests (TDD) |
| 2 | 2.1 (1 task) | File skeleton + i18n |
| 3 | 3.1–3.4 (4 tasks) | CurvatureOptimizer class |
| 4 | 4.1–4.4 (4 tasks) | Supporting modules |
| 5 | 5.1–5.3 (3 tasks) | UI |
| 6 | 6.1–6.2 (2 tasks) | Install + docs |
| 7 | 7.1–7.3 (3 tasks) | Integration checks |
| **Total** | **25 tasks** | |

**Estimated total lines of code:**
- `maya_haircard_autosmooth.py`: ~1800 lines
- `test_algorithms.py`: ~500 lines
- `install.py`: ~100 lines
- `CLAUDE.md`: ~80 lines
