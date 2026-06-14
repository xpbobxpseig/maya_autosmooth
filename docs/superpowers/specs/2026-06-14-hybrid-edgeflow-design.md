# Hybrid Edge-Flow + Curvature-Guard Design

**Date**: 2026-06-14
**Version**: 9.0-hybrid-edgeflow
**Status**: Approved

## Overview

Replace the pure curvature-gradient equalization algorithm with a two-phase hybrid approach. Phase 1 uses Maya's native `polyEditEdgeFlow` on cross-section (transverse) edges as the primary smoothing mechanism. Phase 2 runs a lightweight curvature-gradient check as a safety net, firing only when needed.

This design is derived from the user's proven manual workflow: modes A (single edge for targeted fixes) and C (local region for coherence), applied to **cross-section edges** (not longitudinal edges).

## Motivation

### Problems with current v8 (curvature-gradient only)

1. **DOUBLE_FACE no effect**: Averaging all 3 cross-section vertices (left/center/right) dilutes curvature signal — center vertex chain may be smooth while edges are kinked, so Δκ ≈ 0 → no displacement.
2. **SINGLE_FACE occasional extreme twisting**: Jacobi iteration adjusts all sections simultaneously — no stable reference frame beyond root/tip locks. Analogous to batch `polyEditEdgeFlow` on longitudinal edges (known failure mode, never used manually).
3. **No "anchor" mechanism**: The manual workflow succeeds because of stable boundary edges as reference. Global Jacobi lacks this.

### Why cross-section edge flow works

- Cross-section edges span the **width** of the hair card (left→right or left→center→right).
- **They do not share vertices across sections** → no compounding interference when processed together.
- `polyEditEdgeFlow` on a cross-section edge adjusts vertex distribution within that section → uniform edge length → indirectly smooths the center chain curvature.
- The user's manual mode C applies this to local regions with excellent results.

## Algorithm

### Phase 1: Cross-Section Edge Flow Pass (primary)

```
for section_idx in [lock .. num_sections - 1 - lock]:
    SINGLE_FACE: run polyEditEdgeFlow on edge(left, right)
    DOUBLE_FACE: run polyEditEdgeFlow on edges [left→center, center→right] together
```

- Each section's edges are independent of other sections → safe to process sequentially.
- Wrapped in a single undo chunk for atomicity.
- Selection save/restore around each `cmds.select()` + `cmds.polyEditEdgeFlow()` call.
- Locked sections (root/tip) are skipped entirely.

### Phase 2: Curvature Gradient Guard (safety net)

```
sync vertex positions from Maya mesh
compute center chain curvature:
    SINGLE_FACE: center = (left + right) / 2
    DOUBLE_FACE: center = center_vertex (NOT average of all 3)
if max curvature gradient >= sensitivity:
    run ≤ 3 rounds of Jacobi curvature-gradient correction
```

- Internal cap of 3 correction rounds (no user-facing iteration parameter).
- Uses existing `_check_convergence()`, `_center_curvature_at()`, displacement formula.
- For DOUBLE_FACE: center vertex is used directly because Phase 1 edge flow has already moved it to a reasonable position — no need to average with edges to "capture kinks."

### Execution flow

```
optimize(strength, sensitivity, lock_root):
    if strength < 1e-10 → return no_change (existing behavior)
    classify topology if needed
    if num_sections < 3 → return already_uniform
    
    backup original state
    
    # Phase 1
    commit current _vtx_pos to mesh
    undoInfo(openChunk=True)
    try:
        run_edge_flow_pass()
    finally:
        undoInfo(closeChunk=True)
    sync_from_mesh()  # read back vertex positions
    
    # Phase 2
    sample_curvature()
    if not check_convergence():
        run_curvature_guard()
    
    commit()  # final write to mesh
    return result
```

## Parameters

| Parameter | Range | Default | Affects |
|-----------|-------|---------|---------|
| `strength` | 0.0–1.0 | 0.0 | Phase 2 curvature correction magnitude only. Phase 1 edge flow always runs at full. |
| `sensitivity` | 0.005–0.50 | 0.02 | Phase 2 convergence threshold |
| `lock_root` | bool | True | Skip first & last 2 cross-sections in both phases |

**Removed**: `max_iterations` slider and parameter. Phase 2 has internal fixed cap of 3 rounds.

## Card Type Differentiation

### SINGLE_FACE (2 vertices/section)

- **Phase 1**: Each section has 1 transverse edge: `edge(v_left, v_right)`
- **Phase 2 center**: `(left + right) / 2` (midpoint, unchanged from current)

### DOUBLE_FACE (3 vertices/section)

- **Phase 1**: Each section has 2 transverse edges: `edge(v_left, v_center)` + `edge(v_center, v_right)`, processed together
- **Phase 2 center**: `center_vertex` directly (changed from average of all 3)
- **Why this works**: Phase 1 edge flow simultaneously adjusts both transverse edges, pulling the center vertex to a natural position. No curvature signal is needed to drive center displacement — edge flow handles it.

## Code Changes

### New methods

| Method | Role |
|--------|------|
| `_get_cross_section_edges(section_idx)` | Find transverse edge IDs via `mesh_fn.getEdgeId()`, return Maya edge name strings |
| `_run_edge_flow_pass()` | Phase 1 main loop: iterate sections, select edges, call `cmds.polyEditEdgeFlow(adjustEdgeFlow=1)` |
| `_run_curvature_guard()` | Phase 2 main loop: ≤3 Jacobi curvature-gradient correction rounds |
| `_sync_from_mesh()` | Read vertex positions from Maya mesh back into `_vtx_pos` via `mesh_fn.getPoints()` |

### Modified methods

| Method | Change |
|--------|--------|
| `optimize()` | Rewrite to two-phase flow (see execution flow above) |
| `__init__()` | Remove `max_iterations` parameter |
| `_check_convergence()` | DOUBLE_FACE: use center vertex chain curvature |
| `_get_cross_section_center()` | DOUBLE_FACE: return center vertex position directly (no averaging) |

### Deprecated (retained, not called)

- `_update_all_chain_curvature()` — Phase 2 only needs center chain

## Error Handling

| Scenario | Handling |
|----------|----------|
| `getEdgeId` returns -1 (topology anomaly) | Skip section + warning |
| `polyEditEdgeFlow` fails | Undo chunk auto-rolls back entire Phase 1, return error |
| < 3 cross-sections | Return `already_uniform` (unchanged) |
| Non-quad topology | `classify_topology` raises `ValueError` with degree histogram (unchanged) |
| Edge flow produces excessive deformation | Phase 2 detects via curvature check → correction fires |
| Phase 2 fails to converge after 3 rounds | Return warning in result dict |
| Reset | Write `_original_mesh_points` directly to mesh (unchanged) |

## Maya API Safety

- **Selection save/restore**: `cmds.ls(selection=True)` before/after each `cmds.select()` + `cmds.polyEditEdgeFlow()` call
- **Undo atomicity**: Entire Phase 1 wrapped in `cmds.undoInfo(openChunk=True/closeChunk=True)`
- **Edge name format**: `f"{mesh_name}.e[{edge_id}]"` — mesh name obtained from `dagPath.fullPathName()`
- **Sync pattern**: `_vtx_pos → commit() → edge flow on mesh → getPoints() → _vtx_pos`

## UI Changes

- **Remove**: "平滑迭代次数" (Smooth Iterations) slider and label
- **Keep**: 曲率均匀度 / 敏感度 / 保持根部弯曲 / 自动预览
- **Version**: `__version__ = "9.0-hybrid-edgeflow"`
- **Defaults**: strength=0.0, sensitivity=0.02, lock_root=True (unchanged)

## Testing

1. SINGLE_FACE basic: select, strength=0.5, preview → no twisting, curvature uniform
2. DOUBLE_FACE basic: select, strength=0.5, preview → smoothing effect observed (was "no change" in v8)
3. Reset: Apply → Reset → original shape restored
4. Multi-mesh batch: multiple cards selected → independent processing, error isolation
5. Undo: Apply → Ctrl+Z → single undo reverses all edge flow operations
6. Edge cases: strength=1.0, sensitivity=0.005 → no crash

## Change History

- 2026-06-14: Initial hybrid design — replaces pure curvature-gradient v8
