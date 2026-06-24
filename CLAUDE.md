# CLAUDE.md — Maya Hair Card Auto-Smooth Tool

This file provides comprehensive guidance for any Claude agent working with this codebase.

## Project overview

Maya Python tool that optimizes hair card mesh curvature uniformity while preserving topology, cross-section width, and UVs. Uses a two-phase hybrid algorithm: cross-section edge flow (primary) + curvature guard (safety net).

- **Target**: Maya 2020+, Maya API 2.0 (`maya.api.OpenMaya`) + `maya.cmds`
- **UI language**: Chinese/English toggle, persisted via `cmds.optionVar("hcas_lang")`
- **Line count**: ~3400 lines (single-file architecture)

## Commands

```bash
# Syntax check (no Maya needed)
python -c "import py_compile; py_compile.compile('maya_haircard_autosmooth.py', doraise=True)"

# Run standalone unit tests (17 tests, no Maya needed)
python test_algorithms.py
```

## Installation & Update workflow

**After ANY code change to `maya_haircard_autosmooth.py`**, the Maya `.pyc` bytecode cache **MUST** be purged. Maya imports cached `.pyc` even when the `.py` is newer. Run this in Maya Script Editor (Python tab):

```python
import os, sys, shutil
cache_dir = os.path.join(os.path.expanduser("~"), "Documents", "maya", "2025", "scripts", "__pycache__")
if os.path.exists(cache_dir):
    shutil.rmtree(cache_dir)
    print("Cache deleted")
if "maya_haircard_autosmooth" in sys.modules:
    del sys.modules["maya_haircard_autosmooth"]
    print("Module unloaded")
```

Then: close tool window → menu → 托尼老师最爱 → 发片曲率优化 (reopens with fresh import).

Normal install: **drag `install.py` into Maya viewport** — copies tool to `~/Documents/maya/<version>/scripts/`, updates/injects `userSetup.py` menu, purges `__pycache__` for `maya_haircard_autosmooth`.

## Architecture

`maya_haircard_autosmooth.py` single file:

| Module / Class | Role |
|--------|------|
| i18n | `_I18N` dict (80+ keys), `_t()`, `_t_fmt()`, `_get_lang()`, `_set_lang()`. Language persisted via `cmds.optionVar`. |
| `CardType` | Enum: `SINGLE_FACE` (2 vtx/section), `DOUBLE_FACE` (3 vtx/section) |
| `CurvatureOptimizer` | Core engine: topology classification, two-phase hybrid smoothing (edge flow + curvature guard). |
| `MeshFlowAnalyzer` | Edge-direction PCA (power iteration + deflation). Provides flow/cross/normal axes. |
| `UVDataManager` | Backup/restore UV sets. Topology-match safety check before restore. |
| `FlowCurveGenerator` | NURBS curve generation (not exposed in UI currently). |
| `HairCardAutoSmooth` | Orchestrator. Owns `_original_mesh_points` for reliable reset. |
| Public API | `auto_smooth_selected(p1_iter=3, p2_strength=0.35)` — one-shot on current selection; `auto_smooth_mesh(mesh_name, p1_iter=3, p2_strength=0.35)` — one-shot on named mesh; `show_ui()` — open tool window |
| UI | `create_ui()`, edit mode toggle, selection watcher, slider auto-preview, merge groups |
| Mesh Combine | `_collect_all_poly_meshes()`, `_merge_group_poly()`, `_on_merge_selected_groups()` — merge all poly meshes in selected groups |
| Volume Trim | `apply_center_normal_offset()`, `apply_volume_offset()`, `_update_volume_sliders_enabled()` — center-line normal offset for DOUBLE_FACE volume micro-adjustment |

## User workflow

```
1. Open tool → controls are disabled (greyed out)
2. Select hair card mesh(es) in Maya viewport
3. Click [开始编辑] (Start Edit) → tool activates, auto-analyzes selection
4. Adjust sliders:
   - 边缘流迭代次数 (Edge Flow Iterations): 1-10, default 3
   - 曲率均匀度 (Curvature Uniformity): 0-1, default 0.35
   - ☑ 保持根部弯曲 (Preserve Root Bend): lock first/last 2 sections
5. Drag slider → auto-preview in viewport (throttled via idleEvent)
6. Click [重置] (Reset) → restore original mesh shape (undo all edits)
7. Click empty space → params reset, select another mesh, continue editing
8. Click [结束编辑] (End Edit) → tool goes silent, all controls disabled
```

**Key UX principles:**
- Edit mode is a **master switch** — when OFF, tool is completely silent
- Slider drag = instant preview, no separate Preview/Apply buttons
- Each preview resets mesh to original first → clean slate, no accumulation
- Clicking empty space resets params but **stays in edit mode** — can immediately work on another mesh
- Ending edit does NOT undo mesh changes — only disables the tool

## Volume Trim (center-line normal offset)

Post-smoothing micro-adjustment for DOUBLE_FACE hair cards only.

```
1. Ensure a DOUBLE_FACE (2-quad, left-center-right) mesh is selected in edit mode
2. Adjust 法线偏移 (Normal Offset) slider (-6.0 ~ 6.0):
   - Positive = inflate (outward along local normal)
   - Negative = deflate (inward along local normal)
3. Adjust 衰减范围 (Falloff Range) slider (0 ~ 1):
   - 0 = pinpoint (only center-most cross-section)
   - 1 = full-length cosine ease from center outward
4. Falloff weight = `cos(d * π/2)` where `d = |i - center| / (N/2 * range)`; sections beyond the falloff radius get weight 0
5. Volume trim is independent of the `lock_root` checkbox — no forced root/tip locking
```

**Details:**
- Per-vertex local normals: average of incident face normals, computed via cross product `(p1-p0)^(p2-p0)` from `getPolygonVertices()` (MFnMesh has no `getFaceNormal()` in API 2.0)
- Cosine-ease falloff: `weight = cos(d * π/2)` where `d = |i - center| / (N/2 * range)`
- Only enabled when DOUBLE_FACE is detected (`has_double_face` flag in `_ui_state`)
- SINGLE_FACE cards: sliders are greyed out

## Mesh Combine (merge groups)

Integrated from `maya_combine/merge_group_poly.py`. Operates independently of edit mode.

```
1. Select one or more group nodes in Maya viewport
2. Click [合并选中组] (Merge Selected Groups) in the 网格合并 panel
3. Tool recursively collects all poly meshes under each group
4. polyUnite → merge into single object named after the group
5. Construction history deleted, original group removed
6. Merged object(s) auto-selected in viewport
```

**Details:**
- Uses `polyUnite(mergeUVSets=1, centerPivot=1)`
- Excludes intermediate objects via `.intermediateObject` attr
- Deduplicates mesh transforms (dict-based, insertion-order preserved)
- Wrapped in single undo chunk per group
- Progress printed to Script Editor (found count, per-mesh listing, result)

## Algorithm: Hybrid Edge-Flow + Curvature Guard

### Phase 1 — Cross-Section Edge Flow (primary mechanism)

```
For each iteration (1-N, user-controlled):
  For each unlocked cross-section, root→tip:
    SINGLE_FACE: polyEditEdgeFlow on edge(left→right)
    DOUBLE_FACE: polyEditEdgeFlow on edges [left→center, center→right]
  Sync vertex positions from Maya mesh after each iteration
```

- Cross-section edges are independent across sections → no compounding interference
- Multi-iteration progressively smooths edge distribution
- Wrapped in single undo chunk, selection save/restore around each call
- Default: 3 iterations

### Phase 2 — Curvature Guard (safety net)

```
1. Compute center-chain curvature:
   - SINGLE_FACE: center = (left + right) / 2 midpoint
   - DOUBLE_FACE: center = center_vertex directly
2. Run ≤3 rounds of Jacobi curvature-gradient correction
   - δ = strength · Δκ · L_left · L_right / 2
   - Bisector direction, clamp = min(L_left, L_right) * 0.2
   - Jacobi (all displacements from pre-iteration snapshot)
```

- Only runs when `strength > 0`
- Internal cap: 3 rounds
- Uses same displacement formula as v8

### Why Jacobi (not Gauss-Seidel)

Gauss-Seidel caused asymmetric wave propagation and visible waviness.

### Curvature normalization — LOCAL (CRITICAL)

```
κ_i = angle(edge[i], edge[i+1]) / ((len(edge[i]) + len(edge[i+1])) / 2)
```

ALL curvature computations use local segment-length normalization. DO NOT change to global `avg_len` — that was the root cause of metric mismatch in v8.

### Topology classification (`classify_topology`)

Face-adjacency graph walk — NOT angle-based:

1. Build face adjacency: two faces share exactly 2 vertices
2. Compute degree histogram
3. Branch:
   - **SINGLE_FACE**: `deg1==2, deg2==N-2` → `_walk_single_face()` (linear walk, 2-vertex sections)
   - **DOUBLE_FACE**: `deg2==4, deg3==N-4` → `_walk_double_face()` (row-by-row, 3-vertex sections)
4. Validate uniform width, sort by cross-axis projection
5. Build left_chain, right_chain, center_chain (DOUBLE_FACE only)

**Error messages**: `too_short`, `not_ribbon_mesh` with face-degree histogram.

## Key parameters

| Parameter | Default | Range | Notes |
|-----------|---------|-------|-------|
| `phase1_iterations` | 3 | 1-50 | UI slider — edge flow passes |
| `strength` | 0.35 | 0-1 | UI slider — Phase 2 displacement magnitude |
| `sensitivity` | 0.02 | internal | Phase 2 convergence threshold |
| `lock_root` | True | checkbox | Lock first & last 2 cross-sections |
| `_ROOT_LOCK_COUNT` | 2 | const | Number of root/tip sections to lock |
| `clamp_factor` | 0.2 | const | Phase 2 displacement clamp = `min(L_left, L_right) * 0.2` |
| `_GUARD_MAX_ROUNDS` | 3 | const | Phase 2 internal iteration cap |

## New methods (v9)

| Method | Role |
|--------|------|
| `_walk_single_face()` | Extract 2-vertex cross-sections from 1-wide ribbon |
| `_walk_double_face()` | Extract 3-vertex cross-sections from 2-wide ribbon (row-by-row) |
| `_sync_from_mesh()` | Read vertex positions from Maya mesh into `_vtx_pos` after Phase 1 |
| `_get_cross_section_edges(section_idx)` | Build vertex-pair→edge lookup via `MItMeshEdge`, return Maya edge names |
| `_run_edge_flow_pass()` | Phase 1 main loop: iterate sections, select edges, call `polyEditEdgeFlow` |
| `_run_curvature_guard()` | Phase 2: ≤3 Jacobi curvature-gradient correction rounds |

## Reset mechanism

- `HairCardAutoSmooth.__init__` captures `_original_mesh_points` via `mesh_fn.getPoints()` — once, at analyze time
- `HairCardAutoSmooth.reset()` writes `_original_mesh_points` directly to Maya mesh via `mesh_fn.setPoints()`
- Each preview creates fresh `CurvatureOptimizer`, which re-initializes `_vtx_pos` from the reset mesh
- Reset also restores slider defaults

## API pitfalls (Maya API 2.0)

| Pitfall | Fix |
|---------|-----|
| `MFnMesh` has NO `getEdgeId()` method | Use `MItMeshEdge` to build `(v0,v1)→edge_id` lookup table |
| `MFnMesh` has NO `getFaceNormal()` method | Compute face normal via cross product: `(p1-p0) ^ (p2-p0)` from `getPolygonVertices()` |
| `MPointArray` has no `.length()` | Use `mesh_fn.numVertices` and index by `[i]` |
| `dagPath.extendToShape()` | REQUIRED before constructing `MFnMesh` |
| `MItMeshEdge`/`MItMeshPolygon` | Always call `.next()` at end of while loop |
| `getPoints()` returns `MPointArray` | Iterate with `range(numVerts)`, access `pts[i]` |
| `setPoints(MPointArray, space)` | Accepts MPointArray, kObject space |
| `om.MVector` dot product | Uses `*` operator: `v1 * v2` |
| `om.MVector` cross product | Uses `^` operator: `v1 ^ v2` |
| `om.MPoint` → `om.MVector` | `om.MVector(p.x, p.y, p.z)` or `om.MVector(p)` |
| `undoInfo(openChunk=True)` | Must pair with `closeChunk=True` in finally/except |
| `cmds.duplicate` steals selection | Save/restore `cmds.ls(selection=True)` |
| `cmds.polyEditEdgeFlow` operates on scene mesh | Must sync `_vtx_pos` from mesh after use |

## Known constraints

1. **`.pyc` cache MUST be purged** after EVERY code change. Set `sys.dont_write_bytecode = True` in userSetup.py.
2. **Closed-loop (cylinder) meshes** will fail `classify_topology` (no end faces).
3. **Tool only works on quad-strip ribbon meshes**: 1 or 2 faces wide, N faces long.
4. **Phase 2 is a safety net**: most curvature issues resolved by Phase 1 edge flow.
5. **Slider preview throttled** via `cmds.scriptJob(idleEvent=...)`. Each preview is a clean slate (resets to original first).

## Change history

### 2026-06-25 v9.4 — History cleanup, undo fixes, deployment hardening (current)

- **Construction history auto-cleanup**: Phase 1 `polyEditEdgeFlow` history nodes are now automatically purged after each optimize() call via `cmds.delete(shape, constructionHistory=True)`. `cmds.constructionHistory(toggle=False)` was tried first but does NOT suppress history for `polyEditEdgeFlow`.
- **Edge flow iterations** max increased from 10 → 50
- **Removed hot-reload watcher**: the deferred-loop source-change detector was unreliable across Maya restarts. Manual cache purge + restart is the supported workflow.
- **Removed undo-flush/disable**: `_begin_edit()` no longer calls `cmds.flushUndo()` / `cmds.undoInfo(state=False)`. Undo now works normally during edit sessions.
- **Added proper undoInfo wrapping** to `commit()`, `apply_volume_offset()`, `reset()`, and Phase 1 edge flow loop.
- **Reset now calls `orch.apply()`** to push restored positions to the mesh immediately.
- **`userSetup.py` menu fix**: replaced `cmds.evalDeferred("_hcas_build_menu()")` with `maya.utils.executeDeferred(_hcas_build_menu)` — passes a callable reference that survives scope destruction.
- **Install path**: `install.py` detected `C:\Users\...\Documents\maya` but Maya's actual user directory was `E:\library\Documents\maya` due to Windows Documents folder redirect. Deployed to correct path.
- Window height: 700 (unchanged)

### 2026-06-14 v9.3 — Center-line normal offset

- New UI section: 体量微调 (Volume Trim) with two sliders: 法线偏移 (-6~6) + 衰减范围 (0~1)
- `CurvatureOptimizer.apply_center_normal_offset()`: per-vertex local normals from incident face normals, cosine-ease falloff weighting
- `HairCardAutoSmooth.apply_volume_offset()`: orchestrator wrapper, writes displaced positions to mesh
- `_update_volume_sliders_enabled()`: gates sliders by DOUBLE_FACE detection + edit mode
- `_sel_analyze()` sets `has_double_face` flag; `_set_controls_enabled()` calls volume update
- Preview/apply pipeline applies offset after Phase 1+2 as clean-slate post-process
- Window height: 620 → 700

**Bugs found & fixed during v9.3 development:**
- `MFnMesh.getFaceNormal()` does NOT exist in API 2.0 → compute face normal via cross product `(p1-p0)^(p2-p0)` from `getPolygonVertices()` vertices
- `orch.optimizer == None` at analyze time (optimizer created in `optimize()`, not `analyze_flow()`) → added `HairCardAutoSmooth.card_type` field, set by `analyze_flow()` via temp `CurvatureOptimizer.classify_topology()`
- Diagonal cross product `(p2-p0)^(p3-p1)` caused wrong-side displacement on non-planar quads → reverted to simple 3-vertex cross product
- 3-tap normal smoothing along center chain with fallback to raw normal (prevents smoothing-cancellation dead spots)

**Volume-specific features:**
- Volume trim is independent of `lock_root` — root/tip sections are NOT locked to 0
- `[重置体量]` button: restores only center-chain vertices to post-smoothing positions
- `_save_smoothed_center()` snapshots center positions before first volume offset
- `reset_volume_offset()` restores saved positions without undoing Phase 1+2 smoothing
- `_smoothed_center_positions` dict persists across slider drags within same edit session

### 2026-06-14 v9.2 — Mesh Combine integration

- Integrated `merge_group_poly.py` functionality into UI panel
- New UI section: 网格合并 (Mesh Combine) collapsible frame with [合并选中组] button
- `_collect_all_poly_meshes()`: recursive poly mesh collector under group
- `_merge_group_poly()`: polyUnite + delete history + rename per group
- `_on_merge_selected_groups()`: UI handler, validates group selection, reports results
- Merge operates independently of edit mode — can combine before/after smoothing
- Window height increased: 540 → 620

### 2026-06-14 v9.1 — Hybrid Edge-Flow + Curvature Guard

**Algorithm:**
- **Phase 1**: Cross-section edge flow via `cmds.polyEditEdgeFlow(adjustEdgeFlow=1)` — primary mechanism
  - SINGLE_FACE: 1 transverse edge (L→R) per section
  - DOUBLE_FACE: 2 transverse edges (L→C, C→R) per section, processed together
  - Multi-iteration support (1-10 passes, default 3)
- **Phase 2**: ≤3 rounds of Jacobi curvature-gradient correction — safety net only
  - Only runs when strength > 0
  - DOUBLE_FACE uses center vertex directly (not average)

**Major fixes:**
- `classify_topology()`: Added DOUBLE_FACE support via `_walk_single_face()` / `_walk_double_face()` branching
- `_get_cross_section_edges()`: Fixed `getEdgeId()` → `MItMeshEdge` lookup (MFnMesh has no getEdgeId in API 2.0)
- Removed `strength=0` early return that killed Phase 1

**UI redesign:**
- Master switch: [开始编辑] / [结束编辑] controls whether tool is active
- Removed Preview/Apply buttons (slider drag = instant preview)
- Removed Auto-Preview checkbox (always on)
- Removed Flow Analysis section and Flow Curve Generation section
- Selection watcher: auto-analyze on mesh change, params reset on deselection
- Edit mode stays active across mesh switching; only ends on explicit [结束编辑]

**Parameters:**
- `phase1_iterations`: 1-10, default 3 (new)
- `strength`: 0-1, default 0.35 (Phase 2 only)
- Removed: `max_iterations` slider

**New methods:**
- `_walk_single_face()`, `_walk_double_face()` — topology walk helpers
- `_sync_from_mesh()`, `_get_cross_section_edges()`, `_run_edge_flow_pass()`, `_run_curvature_guard()`
- `_begin_edit()`, `_end_edit()`, `_on_edit_toggle()`, `_sel_analyze()`, `_set_controls_enabled()`
- `_vtx_pair_to_edge` lookup cache

### Earlier versions (abbreviated)

| Version | Approach | Outcome |
|---------|----------|---------|
| v1-3 | Laplacian / CC projection / polySmooth | Straightens or doesn't work |
| v4-5 | polyEditEdgeFlow on longitudinal edges (batch) | Extreme twisting |
| v6-8 | Curvature-gradient equalization (Jacobi) | SINGLE OK but occasional twisting; DOUBLE no effect |
| **v9** | Cross-section edge flow + curvature guard | **Current** |

## Maya API 2.0 patterns (reference)

```python
import maya.api.OpenMaya as om

# Get mesh function set
sel = om.MSelectionList()
sel.add("meshName")
dag_path = sel.getDagPath(0)
dag_path.extendToShape()
mesh_fn = om.MFnMesh(dag_path)

# Vertices
num_verts = mesh_fn.numVertices
pts = mesh_fn.getPoints(om.MSpace.kObject)  # MPointArray
pt = pts[i]  # MPoint
v = om.MVector(pt.x, pt.y, pt.z)  # MPoint → MVector

# Set points
new_pts = om.MPointArray()
for p in positions:
    new_pts.append(om.MPoint(p.x, p.y, p.z))
mesh_fn.setPoints(new_pts, om.MSpace.kObject)

# Iterate edges (for building vertex-pair lookup)
edge_iter = om.MItMeshEdge(mesh_fn.object())
vtx_to_edge = {}
while not edge_iter.isDone():
    v0 = edge_iter.vertexId(0)
    v1 = edge_iter.vertexId(1)
    eid = edge_iter.index()
    vtx_to_edge[(v0, v1)] = eid
    vtx_to_edge[(v1, v0)] = eid
    edge_iter.next()

# Iterate faces
face_iter = om.MItMeshPolygon(mesh_fn.object())
while not face_iter.isDone():
    verts = list(face_iter.getVertices())
    face_iter.next()

# UVs
u_array, v_array = mesh_fn.getUVs()
mesh_fn.setUVs(u_array, v_array)

# Face vertices
face_verts = mesh_fn.getPolygonVertices(face_idx)  # MIntArray → list()
```

## Notes

(add project-specific quick-facts here as needed)
- Error: TypeError: file <maya console> line 13: Invalid flag 'list'
- Error: TypeError: file <maya console> line 13: Invalid flag 'list'
- Error: TypeError: file <maya console> line 9: Invalid flag 'queueLength'

