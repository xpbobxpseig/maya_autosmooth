# CurvatureOptimizer — Design Specification

**Date:** 2026-06-10
**Status:** Draft
**Target:** Maya 2020–2027
**Replaces:** TopologySmoother module in `maya_haircard_autosmooth.py`

## 1. Purpose

Replace the existing 4-level topology smoothing (Light/Medium/Heavy/Hybrid) with a curvature-gradient-driven optimization that uniformly distributes bending along each hair card's flow direction. The new module must:

- **NOT increase topology** (vertex/edge/face counts unchanged)
- **NOT shrink width** (cross-section distance strictly preserved)
- **NOT reduce face area** (each quad/triangle area ≥ original)
- **NOT shrink bounding volume** (AABB monitored, warned if >5% any axis)

## 2. Domain: Hair Card Geometry

Hair cards in this project are flat ribbon polygon strips:

| Property | Value |
|----------|-------|
| Width (faces) | 1 face (2 vertices/cross-section) or 2 faces (3 vertices/cross-section) |
| Thickness | Single layer (zero thickness geometrically) |
| Length segments | Typically 4–20 cross-sections |
| Face type | Predominantly quads; triangles tolerated |
| PCA eigenvalues | λ₁ ≫ λ₂ ≫ λ₃ (elongated, well-separated) |

### 2.1 Three Axes (from MeshFlowAnalyzer PCA)

- **flow_axis (X):** Longest principal axis, root→tip direction
- **cross_axis (Y):** Second principal axis, width direction
- **normal_axis (Z):** Shortest axis, perpendicular to card surface

### 2.2 The Problem

Curvature along the flow direction is non-uniform — some segments are too straight, others too sharply bent. The goal is to smooth the curvature gradient so bending transitions evenly from root to tip.

## 3. Architecture

### 3.1 Module Replacement

```
Before:  MeshFlowAnalyzer → TopologySmoother → UVDataManager → FlowCurveGenerator
After:   MeshFlowAnalyzer → CurvatureOptimizer → UVDataManager → FlowCurveGenerator
                                    ★ NEW
```

### 3.2 File Changes

| File | Section | Change | Lines |
|------|---------|--------|-------|
| `maya_haircard_autosmooth.py` | i18n (`_I18N`) | Modify — add ~15 curvature keys, remove old smoothing keys | ±20 |
| `maya_haircard_autosmooth.py` | `TopologySmoother` | **Delete** entire class | −160 |
| `maya_haircard_autosmooth.py` | `CurvatureOptimizer` | **New** class | +250 |
| `maya_haircard_autosmooth.py` | `create_ui()` | Modify — replace method dropdown with sliders | ±40 |
| `maya_haircard_autosmooth.py` | `HairCardAutoSmooth` | Modify — wire new optimizer calls | ±20 |
| `maya_haircard_autosmooth.py` | `MeshFlowAnalyzer` | Keep — no changes | 0 |
| `maya_haircard_autosmooth.py` | `UVDataManager` | Keep — no changes | 0 |
| `maya_haircard_autosmooth.py` | `FlowCurveGenerator` | Keep — no changes | 0 |
| `install.py` | — | Keep — no changes | 0 |
| `test_algorithms.py` | — | Modify — add 14 new curvature tests | +180 |

### 3.3 CurvatureOptimizer Class Structure

```
CurvatureOptimizer
├── __init__(mesh_fn, flow_data)
├── classify_topology()        → CardType {SINGLE_FACE, DOUBLE_FACE}
├── extract_chains()           → {left_chain, right_chain, center_chain?}
├── sample_curvature()         → kappa_per_chain
├── detect_discontinuities()   → marked_sections
├── optimize(params)           → main loop (Phases 2–4 below)
│   ├── compute_target_curvature()
│   ├── compute_displacement()
│   ├── apply_with_constraints()
│   │   ├── width_guard()
│   │   ├── area_guard()       → normal compensation if needed
│   │   └── volume_monitor()   → AABB check
│   └── check_convergence()
├── commit()                   → write to MFnMesh + Maya undo
└── preview()                  → return modified positions without committing
```

## 4. Algorithm: 4-Phase Pipeline

### Phase 0: Topology Classification

```
INPUT: MFnMesh + flow_axis/cross_axis from MeshFlowAnalyzer

1. Walk longitudinal edges along flow_axis to build vertex chains
2. Count vertices per cross-section
3. Classify:
   - 2 vertices/section → SINGLE_FACE (1 face wide)
   - 3 vertices/section → DOUBLE_FACE (2 faces wide)
   - >3 vertices/section → RAISE ValueError ("not a ribbon mesh")
   - <4 cross-sections  → RAISE ValueError ("too short for curvature analysis")
```

### Phase 1: Curvature Sampling

For each longitudinal chain (left, right, and center if DOUBLE_FACE):

```
FOR i = 1 .. len(chain)-1:
    edge_vec[i] = chain[i] − chain[i−1]

FOR i = 1 .. len(chain)-2:
    κ[i] = angle(edge_vec[i], edge_vec[i+1]) / avg_segment_length
    // angle() via dot product: acos(clamp(dot/norms, -1, 1))

Store κ arrays per chain.
```

### Phase 2: Discontinuity Detection

```
FOR each chain:
    FOR i = 1 .. len(κ)-1:
        ∇κ[i] = |κ[i] − κ[i−1]|
        IF ∇κ[i] > sensitivity:
            mark section i as "discontinuity"

IF lock_root:
    unmark first root_lock_count sections  // root_lock_count = 2 (hardcoded)

Merge marks across chains (union — if any chain has a discontinuity, mark it).
```

### Phase 3: Iterative Smoothing (Main Loop)

```
FOR iter = 1 .. max_iterations:

    FOR each marked cross-section i:

        3a. TARGET CURVATURE (Gaussian 1:2:1 kernel)
            κ̂[i] = (κ[i−1] + 2·κ[i] + κ[i+1]) / 4

        3b. DISPLACEMENT
            Δθ = κ̂[i] − κ[i]                    // angle correction
            Δd = strength × tan(Δθ) × avg_seg_len // linear displacement
            tangent_i = normalize(C[i+1] − C[i−1]) // LOCAL tangent (not global flow_axis)
            Δv = Δd · tangent_i

        3c. APPLY (strategy by card type)
            SINGLE_FACE:  L[i] += Δv,  R[i] += Δv   // rigid cross-section
            DOUBLE_FACE:  M[i] += Δv,  L[i] += Δv,  R[i] += Δv  // center-guided rigid

        3d. CONSTRAINT CHECKS

            WIDTH: Automatically preserved (same Δv per cross-section)
                  |R' − L'| = |(R+Δv) − (L+Δv)| = |R − L|  ∎

            AREA: For each face adjacent to cross-section i:
                  IF A_face' < A_face⁰:
                      // Layer 2 compensation — do NOT revert displacement
                      Δd_normal = (A⁰ − A') / avg_edge_length
                      L[i] += Δd_normal · normal_i
                      R[i] += Δd_normal · normal_i
                      // (M[i] too for DOUBLE_FACE)
                      Recompute A_face'
                      ASSERT A_face' >= A_face⁰ (should hold for small normal adjustments)

        3e. UPDATE vertex positions in temporary buffer

    CONVERGENCE CHECK:
        IF max(|∇κ|) < ε (default 0.001) OR max(|Δv|) < 0.0001:
            BREAK  // early convergence

    Recompute κ from updated positions for next iteration
```

### Phase 4: Commit

```
IF user clicked [Apply]:
    cmds.undoInfo(openChunk=True)
    Write all vertex positions to MFnMesh
    cmds.undoInfo(closeChunk=True)

IF user clicked [Reset]:
    Restore original vertex positions from backup

Trigger UVDataManager.restore() — topology unchanged, direct UV copy.

AABB MONITOR:
    Compare bounding box before/after
    IF any axis shrinks >5%: show warning in UI
```

## 5. Parameters

| Parameter | Widget | Range | Default | Description |
|-----------|--------|-------|---------|-------------|
| 曲率均匀度 (Curvature Uniformity) | floatSlider | 0.0–1.0 | 0.70 | 0=no change, 1=fully uniform |
| 平滑迭代次数 (Smooth Iterations) | intSlider | 1–20 | 5 | More = more uniform but slower |
| 敏感度 (Sensitivity) | floatSlider | 0.01–0.50 | 0.10 | Curvature gradient above this = "discontinuity" |
| 保持根部弯曲 (Preserve Root Bend) | checkBox | on/off | ON | Locks first 1–2 cross-sections from optimization |

## 6. UI Layout

Replace the old TopologySmoother section in the tool window:

```
┌─ 曲率优化 ─────────────────────────────────┐
│                                              │
│  曲率均匀度  [══════●═══] 0.70               │
│  平滑迭代    [════●═════] 5                  │
│  敏感度      [══════●═══] 0.10               │
│  ☑ 保持根部弯曲                               │
│                                              │
│  [预览]  [应用]  [重置]                       │
│  ☐ 自动预览 (修改参数即时刷新)                 │
└──────────────────────────────────────────────┘
```

### 6.1 Preview Visualization

- Original mesh: gray wireframe
- Optimized result: green wireframe overlay
- Moved vertices: yellow sphere markers (only when displacement > 0.0001)
- Area-violating faces: red highlight (should not occur with Layer 2 compensation)
- Auto-preview: light computation on slider drag (displacement only); full computation on slider release (with area checks)

### 6.2 Language Support

All labels, tooltips, warnings, and confirm dialogs use the existing `_t()` i18n system. `_toggle_language()` rebuilds the UI as before.

## 7. Constraints & Guarantees

| Constraint | Mechanism | Guarantee Level |
|------------|-----------|-----------------|
| Topology unchanged | Only vertex positions modified; no add/delete operations | ✅ Absolute |
| Width preserved | Same Δv for all vertices in a cross-section; mathematically | ✅ Absolute |
| Area non-decreasing | Layer 1: local tangent reduces loss; Layer 2: normal compensation | ✅ Active guarantee |
| Volume bounding box | Layer 3: AABB before/after comparison; warn if >5% shrink | 🟡 Monitored |
| UVs preserved | UVDataManager.restore() with direct copy (topology unchanged) | ✅ Absolute |
| Undo support | Maya undoInfo chunk wrapping | ✅ Maya native Ctrl+Z |

## 8. Edge Cases

| Case | Detection | Response |
|------|-----------|----------|
| Non-ribbon mesh (>3 vertices/cross-section) | `classify_topology()` | Error dialog, abort |
| Too few cross-sections (<4) | `classify_topology()` | Error dialog, abort |
| Triangle faces | Face vertex count check | Process with warning |
| Already uniform curvature | `max(∇κ) < sensitivity` | Info "no optimization needed" |
| Inconsistent normals (>30° deviation) | Face normal variance check | Warning, user chooses continue/cancel |
| Empty selection | Selection check | Info "select a hair card mesh" |
| Multi-selection | Iterate over selection | Process each independently; disable auto-preview |
| Non-mesh selection | Node type check | Skip with warning |

## 9. Testing

### 9.1 Algorithm Tests (`test_algorithms.py` — pure Python, no Maya)

1. `test_classify_single_face` — 2 vertices/section → SINGLE_FACE
2. `test_classify_double_face` — 3 vertices/section → DOUBLE_FACE
3. `test_reject_non_ribbon` — 4+ vertices/section → ValueError
4. `test_curvature_sampling` — Known geometry → κ within 0.001
5. `test_discontinuity_detection` — Injected kink → correct index marked
6. `test_gaussian_smooth` — [0.1, 0.9, 0.1] sequence → max∇κ reduced
7. `test_width_preservation_single` — All |R−L| == original after optimize
8. `test_width_preservation_double` — All |M−L| and |R−M| == original
9. `test_area_no_decrease` — All face areas ≥ original
10. `test_area_compensation` — Normal compensation activates when needed
11. `test_convergence` — Converges within 20 iterations
12. `test_root_lock` — First 2 cross-sections unchanged when lock_root=ON
13. `test_already_uniform` — No-op on already-uniform input
14. `test_triangle_faces` — Triangle-only mesh processes without error

### 9.2 Maya Smoke Tests (manual)

1. Load tool → window opens, no errors
2. Single-face card: preview → apply → verify deformation + UVs + undo
3. Double-face card: strength=0.5 → apply → verify width + area
4. Multi-select batch: 5 cards → all processed
5. Language toggle: all labels translate correctly
6. Post-optimization curve generation: 6-CV NURBS created on optimized mesh

## 10. Key Design Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| Curvature definition | Discrete angle / segment length | No analytical curvature on poly mesh |
| Target curvature | 3-point Gaussian (1:2:1) | Smoother than simple average, less overshoot |
| Displacement direction | Local tangent (not global flow_axis) | Minimizes area distortion on curved cards |
| Width preservation | Rigid cross-section translation | Mathematically exact, zero computational cost |
| Area preservation | Normal compensation (not revert) | Doesn't sacrifice optimization quality |
| Iteration strategy | Fixed cap + early convergence | Predictable performance; early exit saves time |
| UV handling | Direct restore (reuse UVDataManager) | Topology unchanged = trivial copy |
