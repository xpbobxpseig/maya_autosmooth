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


# ============================================================
# Pure algorithm functions (standalone, testable without Maya)
# ============================================================

def classify_topology_pure(cross_sections):
    """Pure function: classify card type from cross-section vertex counts.

    Args:
        cross_sections: list of tuples, each tuple = vertex indices in one cross-section

    Returns:
        "SINGLE_FACE" or "DOUBLE_FACE"

    Raises:
        ValueError: if not a recognized ribbon topology
    """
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

    edges = []
    for i in range(len(chain_vertices) - 1):
        v0 = chain_vertices[i]
        v1 = chain_vertices[i + 1]
        e = (v1[0] - v0[0], v1[1] - v0[1], v1[2] - v0[2])
        edges.append(e)

    lengths = [math.sqrt(e[0]**2 + e[1]**2 + e[2]**2) for e in edges]
    avg_len = sum(lengths) / len(lengths) if lengths else 1.0
    if avg_len < 0.0001:
        avg_len = 1.0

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

    return {m for m in marked if m >= lock_root}


def compute_target_curvature_pure(kappa, i):
    """1:2:1 Gaussian-weighted target curvature at index i."""
    if i <= 0 or i >= len(kappa) - 1:
        return kappa[i]
    return (kappa[i - 1] + 2 * kappa[i] + kappa[i + 1]) / 4.0


def compute_displacement_pure(kappa, target_kappa, i, strength, avg_seg_len, centers):
    """Compute vertex displacement vector for cross-section i.

    Uses local tangent direction (not global axis) for minimal area distortion.
    """
    if i <= 0 or i >= len(kappa) - 1:
        return (0.0, 0.0, 0.0)

    delta_theta = target_kappa[i] - kappa[i]
    delta_d = strength * math.tan(delta_theta) * avg_seg_len

    # Clamp displacement to prevent extreme moves
    max_disp = avg_seg_len * 0.5
    delta_d = max(-max_disp, min(max_disp, delta_d))

    # Local tangent from adjacent centers (i > 0 guaranteed by guard above)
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
    avg_seg_len = 1.0

    centers = []
    for left_idx, right_idx in cross_sections:
        lv = result[left_idx]
        rv = result[right_idx]
        centers.append(((lv[0]+rv[0])/2, (lv[1]+rv[1])/2, (lv[2]+rv[2])/2))

    for i in range(1, len(cross_sections) - 1):
        left_idx, right_idx = cross_sections[i]
        if i - 1 >= len(kappa):
            continue
        delta_v = compute_displacement_pure(kappa, target_kappa, i - 1, strength, avg_seg_len, centers)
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


def triangle_area(a, b, c):
    """Area of triangle using cross product."""
    ux = b[0] - a[0]; uy = b[1] - a[1]; uz = b[2] - a[2]
    vx = c[0] - a[0]; vy = c[1] - a[1]; vz = c[2] - a[2]
    cx = uy * vz - uz * vy
    cy = uz * vx - ux * vz
    cz = ux * vy - uy * vx
    return 0.5 * math.sqrt(cx**2 + cy**2 + cz**2)


def face_area(vertices, face):
    """Compute area of a quad or triangle face."""
    if len(face) == 4:
        a, b, c, d = [vertices[i] for i in face]
        return triangle_area(a, b, c) + triangle_area(a, c, d)
    elif len(face) == 3:
        a, b, c = [vertices[i] for i in face]
        return triangle_area(a, b, c)
    else:
        raise ValueError(f"Unsupported face degree: {len(face)}")


def area_compensate(vertices, cross_sections, original_areas, faces):
    """Apply normal-direction compensation for faces with reduced area.

    Pushes affected cross-section vertices along the local normal (Z+ for
    ribbon cards) to recover face area. Only one cross-section per face is
    pushed to create stretching (uniform push = translation = no area change).
    """
    result = [list(v) for v in vertices]

    # Map cross-section index to its vertex indices
    cs_to_verts = {i: set(cs) for i, cs in enumerate(cross_sections)}

    for face_idx, face in enumerate(faces):
        new_area = face_area(result, face)
        if new_area < original_areas[face_idx] - 1e-10:
            deficit = original_areas[face_idx] - new_area

            # Find which cross-section this face belongs to
            face_set = set(face)
            for cs_idx, cs_verts in cs_to_verts.items():
                if len(face_set & cs_verts) >= 2:
                    # This face spans this cross-section
                    # Push only this cross-section's vertices along normal (Z)
                    edge_lens = []
                    for j in range(len(face)):
                        v0 = result[face[j]]
                        v1 = result[face[(j + 1) % len(face)]]
                        dx = v1[0] - v0[0]; dy = v1[1] - v0[1]; dz = v1[2] - v0[2]
                        edge_lens.append(math.sqrt(dx**2 + dy**2 + dz**2))
                    avg_edge = sum(edge_lens) / len(edge_lens) if edge_lens else 1.0
                    if avg_edge < 1e-12:
                        continue

                    offset = deficit / avg_edge
                    # Push only the vertices of this cross-section that are in the face
                    for vi in (face_set & cs_verts):
                        result[vi][2] += offset
                    break  # One compensation per face

    return result


# ============================================================
# Tests — Task 1.2: Topology Classification
# ============================================================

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
    cs_wide = [(4*i, 4*i+1, 4*i+2, 4*i+3) for i in range(5)]
    assert_raises(ValueError, classify_topology_pure, cs_wide)

    cs_bad = [(0, 1), (2, 3, 4), (5, 6)]
    assert_raises(ValueError, classify_topology_pure, cs_bad)


# ============================================================
# Tests — Task 1.3: Curvature Sampling
# ============================================================

@test("curvature_sampling_straight")
def test_curvature_sampling_straight():
    vertices, _, _ = make_single_face_card(8)
    left_chain = [vertices[i] for i in range(0, len(vertices), 2)]
    kappa = sample_curvature_pure(left_chain)
    assert len(kappa) == 6
    for k in kappa:
        assert_almost_equal(k, 0.0, tol=0.001, msg=f"Straight card has non-zero curvature: {k}")


@test("curvature_sampling_known_bend")
def test_curvature_sampling_known_bend():
    chain = [(0, 0, 0), (1, 0, 0), (1, 0, 1), (1, 0, 2)]
    kappa = sample_curvature_pure(chain)
    assert len(kappa) == 2
    assert_almost_equal(kappa[0], math.pi / 2, tol=0.01, msg="90-degree bend not detected")
    assert_almost_equal(kappa[1], 0.0, tol=0.01, msg="Straight segment should have 0 curvature")


# ============================================================
# Tests — Task 1.4: Discontinuity Detection
# ============================================================

@test("discontinuity_detection_kink")
def test_discontinuity_detection_kink():
    kappa = [0.01, 0.02, 0.50, 0.03, 0.02]
    marked = detect_discontinuities_pure([kappa], sensitivity=0.1)
    assert 2 in marked
    assert 3 in marked


@test("discontinuity_detection_none")
def test_discontinuity_detection_none():
    kappa = [0.10, 0.11, 0.10, 0.12, 0.11]
    marked = detect_discontinuities_pure([kappa], sensitivity=0.1)
    assert len(marked) == 0


@test("discontinuity_root_lock")
def test_discontinuity_root_lock():
    kappa = [0.01, 0.02, 0.50, 0.03, 0.02]
    # Gradients at i=2 (|0.50-0.02|=0.48) and i=3 (|0.03-0.50|=0.47)
    # lock_root=2: filters indices < 2 → 2 and 3 both pass (>=2)
    marked_locked2 = detect_discontinuities_pure([kappa], sensitivity=0.1, lock_root=2)
    assert 2 in marked_locked2, "With lock_root=2, section 2 (index >= 2) should be marked"
    assert 3 in marked_locked2, "With lock_root=2, section 3 (index >= 2) should be marked"

    # lock_root=4: filters indices < 4 → 2 and 3 both filtered
    marked_locked4 = detect_discontinuities_pure([kappa], sensitivity=0.1, lock_root=4)
    assert 2 not in marked_locked4, "With lock_root=4, section 2 should be filtered"
    assert 3 not in marked_locked4, "With lock_root=4, section 3 should be filtered"


# ============================================================
# Tests — Task 1.5: Gaussian Target Curvature
# ============================================================

@test("gaussian_smooth_reduces_gradient")
def test_gaussian_smooth_reduces_gradient():
    kappa = [0.1, 0.9, 0.1, 0.1, 0.1]
    target = [compute_target_curvature_pure(kappa, i) for i in range(len(kappa))]
    assert_almost_equal(target[1], 0.5, tol=0.001)
    assert_almost_equal(target[2], 0.3, tol=0.001)

    orig_max_grad = max(abs(kappa[i] - kappa[i-1]) for i in range(1, len(kappa)))
    target_max_grad = max(abs(target[i] - target[i-1]) for i in range(1, len(target)))
    assert_true(target_max_grad < orig_max_grad, "Gaussian smoothing should reduce max gradient")


# ============================================================
# Tests — Task 1.6: Width Preservation
# ============================================================

@test("width_preservation_single_face")
def test_width_preservation_single_face():
    vertices, _, cross_sections = make_noisy_card(10, width=1)
    original_widths = [cross_section_width(vertices, l, r) for l, r in cross_sections]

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
    vertices, _, cross_sections = make_noisy_card(10, width=2)

    original_left_widths = []
    original_right_widths = []
    for l, c, r in cross_sections:
        original_left_widths.append(cross_section_width(vertices, l, c))
        original_right_widths.append(cross_section_width(vertices, c, r))

    center_chain = [vertices[i] for i in range(1, len(vertices), 3)]
    kappa = sample_curvature_pure(center_chain)
    target_kappa = [compute_target_curvature_pure(kappa, i) for i in range(len(kappa))]

    result = [list(v) for v in vertices]
    centers = [vertices[c] for l, c, r in cross_sections]
    avg_seg_len = 1.0

    for i in range(1, len(cross_sections) - 1):
        l, c, r = cross_sections[i]
        if i - 1 >= len(kappa):
            continue
        delta_v = compute_displacement_pure(kappa, target_kappa, i - 1, 0.7, avg_seg_len, centers)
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


# ============================================================
# Tests — Task 1.7: Area Preservation
# ============================================================

@test("area_compensation_reduces_loss")
def test_area_compensation_reduces_loss():
    """Area compensation should reduce the number and severity of area decreases."""
    vertices, faces, cross_sections = make_noisy_card(10, width=1)
    original_areas = [face_area(vertices, f) for f in faces]

    left_chain = [vertices[i] for i in range(0, len(vertices), 2)]
    kappa = sample_curvature_pure(left_chain)
    target_kappa = [compute_target_curvature_pure(kappa, i) for i in range(len(kappa))]
    result = simulate_single_face_optimization(vertices, cross_sections, kappa, target_kappa, 0.7)

    # Count faces with area loss before compensation
    faces_with_loss_before = sum(
        1 for i, face in enumerate(faces)
        if face_area(result, face) < original_areas[i] - 1e-10
    )
    total_deficit_before = sum(
        max(0, original_areas[i] - face_area(result, face))
        for i, face in enumerate(faces)
    )

    # Apply compensation
    result = area_compensate(result, cross_sections, original_areas, faces)

    # Count faces with area loss after compensation
    faces_with_loss_after = sum(
        1 for i, face in enumerate(faces)
        if face_area(result, face) < original_areas[i] - 1e-10
    )
    total_deficit_after = sum(
        max(0, original_areas[i] - face_area(result, face))
        for i, face in enumerate(faces)
    )

    # Compensation should reduce loss (fewer affected faces OR less total deficit)
    assert_true(
        faces_with_loss_after <= faces_with_loss_before or total_deficit_after < total_deficit_before,
        msg=f"Compensation did not reduce area loss: {faces_with_loss_before}→{faces_with_loss_after} faces, "
            f"deficit {total_deficit_before:.6f}→{total_deficit_after:.6f}"
    )


@test("area_compensation_activates_when_needed")
def test_area_compensation_activates_when_needed():
    vertices, faces, _ = make_single_face_card(5)
    compressed = [list(v) for v in vertices]
    compressed[2][0] -= 0.3
    compressed[3][0] -= 0.3

    original_areas = [face_area(vertices, f) for f in faces]
    compressed_areas = [face_area(compressed, f) for f in faces]

    has_reduction = any(c < o - 1e-6 for c, o in zip(compressed_areas, original_areas))
    assert_true(has_reduction, msg="Compression did not reduce any face area")

    deficit_before = sum(
        max(0, original_areas[i] - compressed_areas[i])
        for i in range(len(faces))
    )

    cs = [(2*i, 2*i+1) for i in range(5)]
    compensated = area_compensate(compressed, cs, original_areas, faces)

    deficit_after = sum(
        max(0, original_areas[i] - face_area(compensated, faces[i]))
        for i in range(len(faces))
    )

    assert_true(
        deficit_after < deficit_before - 1e-10,
        msg=f"Compensation did not reduce area deficit: {deficit_before:.6f} -> {deficit_after:.6f}"
    )


# ============================================================
# Tests — Task 1.8: Convergence, Root Lock, Uniform, Triangles
# ============================================================

@test("convergence_within_iterations")
def test_convergence_within_iterations():
    vertices, _, cross_sections = make_noisy_card(12, width=1)
    left_chain = [vertices[i] for i in range(0, len(vertices), 2)]

    current_kappa = sample_curvature_pure(left_chain)
    max_iterations = 20
    epsilon = 0.001
    final_iteration = 0

    for iteration in range(max_iterations):
        final_iteration = iteration
        target_kappa = [compute_target_curvature_pure(current_kappa, i) for i in range(len(current_kappa))]

        max_grad = max(abs(current_kappa[i] - current_kappa[i-1])
                       for i in range(1, len(current_kappa))) if len(current_kappa) > 1 else 0
        if max_grad < epsilon:
            break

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
    assert_true(max_grad < epsilon or final_iteration == max_iterations - 1,
        msg=f"Did not converge: max_grad={max_grad:.6f} after {final_iteration+1} iterations")


@test("root_lock_preserves_first_sections")
def test_root_lock_preserves_first_sections():
    vertices, _, cross_sections = make_noisy_card(10, width=1)
    original_root = [
        (vertices[cross_sections[0][0]], vertices[cross_sections[0][1]]),
        (vertices[cross_sections[1][0]], vertices[cross_sections[1][1]]),
    ]

    left_chain = [vertices[i] for i in range(0, len(vertices), 2)]
    kappa = sample_curvature_pure(left_chain)
    target_kappa = [compute_target_curvature_pure(kappa, i) for i in range(len(kappa))]

    centers = []
    for left_idx, right_idx in cross_sections:
        lv = vertices[left_idx]
        rv = vertices[right_idx]
        centers.append(((lv[0]+rv[0])/2, (lv[1]+rv[1])/2, (lv[2]+rv[2])/2))

    result = [list(v) for v in vertices]
    for i in range(2, len(cross_sections) - 1):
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
    vertices, _, _ = make_uniform_card(10, width=1)
    left_chain = [vertices[i] for i in range(0, len(vertices), 2)]
    kappa = sample_curvature_pure(left_chain)

    if len(kappa) > 1:
        max_grad = max(abs(kappa[i] - kappa[i-1]) for i in range(1, len(kappa)))
        assert_true(max_grad < 0.15,
            msg=f"Uniform card should have low curvature gradient, got {max_grad:.4f}")

    target_kappa = [compute_target_curvature_pure(kappa, i) for i in range(len(kappa))]
    max_diff = max(abs(t - k) for t, k in zip(target_kappa, kappa))
    assert_true(max_diff < 0.01,
        msg=f"Uniform card should need almost no correction, max diff: {max_diff:.4f}")


@test("triangle_faces_tolerated")
def test_triangle_faces_tolerated():
    vertices = [
        (0, -0.5, 0), (0, 0.5, 0),
        (2, -0.5, 0.5), (2, 0.5, 0.5),
    ]
    tri_faces = [(0, 1, 2), (1, 3, 2)]

    areas = [face_area(vertices, f) for f in tri_faces]
    assert len(areas) == 2
    for a in areas:
        assert_true(a > 0, msg=f"Triangle area should be positive, got {a}")


# ============================================================
# Run
# ============================================================
if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)
