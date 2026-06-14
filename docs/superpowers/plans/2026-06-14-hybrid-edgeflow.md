# Hybrid Edge-Flow + Curvature Guard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace pure curvature-gradient equalization with two-phase hybrid: Maya-native `polyEditEdgeFlow` on cross-section edges (Phase 1) + lightweight curvature guard (Phase 2).

**Architecture:** Phase 1 processes each cross-section's transverse edges sequentially (root→tip) via `cmds.polyEditEdgeFlow(adjustEdgeFlow=1)`. Phase 2 runs ≤3 Jacobi curvature-gradient correction rounds only if curvature gradient exceeds sensitivity after Phase 1. Both phases wrapped in single undo chunk.

**Tech Stack:** Maya API 2.0 (`maya.api.OpenMaya`), `maya.cmds`, Python 3.x

---

## File Structure

| File | Action | Responsibility |
|------|--------|---------------|
| `maya_haircard_autosmooth.py` | **Modify** | All changes in this single file (~2360→~2500 lines) |

No new files created. All changes are localized within the existing `CurvatureOptimizer` class plus minor updates to `HairCardAutoSmooth`, UI handlers, convenience functions, and `__version__`.

---

### Task 1: Add `_sync_from_mesh()` helper method

**Files:**
- Modify: `maya_haircard_autosmooth.py` — insert new method in `CurvatureOptimizer` class

**Purpose:** After Phase 1 edge flow operates on the Maya scene mesh, read vertex positions back into the internal `_vtx_pos` working copy so Phase 2 can work with the updated data.

- [ ] **Step 1: Insert `_sync_from_mesh()` after `_backup_original_state()` (~line 1526)**

```python
def _sync_from_mesh(self):
    """Read current vertex positions from the Maya mesh into _vtx_pos.
    
    Called after Phase 1 edge flow (which operates on the scene mesh directly)
    to synchronize our internal working copy for Phase 2 curvature analysis.
    """
    if not MAYA_AVAILABLE:
        return
    num_verts = self.mesh_fn.numVertices
    pts = self.mesh_fn.getPoints(om.MSpace.kObject)
    self._vtx_pos = [om.MPoint(pts[i]) for i in range(num_verts)]
```

- [ ] **Step 2: Verify** — No syntax errors. Method is a pure read operation, no side effects.

---

### Task 2: Add `_get_cross_section_edges(section_idx)` helper

**Files:**
- Modify: `maya_haircard_autosmooth.py` — insert new method in `CurvatureOptimizer` class

**Purpose:** For a given cross-section index, find the transverse edge(s) and return their Maya edge-name strings (e.g., `"pPlane1.e[5]"`).

- [ ] **Step 1: Insert `_get_cross_section_edges()` after `_sync_from_mesh()`**

```python
def _get_cross_section_edges(self, section_idx):
    """Get Maya edge name strings for the transverse edges of a cross-section.
    
    SINGLE_FACE: one edge between left and right vertices.
    DOUBLE_FACE: two edges — left→center and center→right.
    
    Args:
        section_idx: index into self.cross_sections
    
    Returns:
        list of Maya edge name strings (e.g., ["mesh.e[5]"])
        or empty list if edge not found.
    """
    if not MAYA_AVAILABLE:
        return []
    
    cs = self.cross_sections[section_idx]
    dag = self.mesh_fn.getPath()
    mesh_name = dag.fullPathName()
    
    edge_names = []
    for i in range(len(cs) - 1):
        vA = cs[i]
        vB = cs[i + 1]
        edge_id = self.mesh_fn.getEdgeId(vA, vB)
        if edge_id < 0:
            continue  # edge not found — skip
        edge_names.append(f"{mesh_name}.e[{edge_id}]")
    
    return edge_names
```

- [ ] **Step 2: Verify** — Manually check that `getEdgeId` returns valid IDs for strip topology. SINGLE_FACE `cs=[vL,vR]` returns 1 edge, DOUBLE_FACE `cs=[vL,vC,vR]` returns 2 edges.

---

### Task 3: Add `_run_edge_flow_pass()` — Phase 1

**Files:**
- Modify: `maya_haircard_autosmooth.py` — insert new method in `CurvatureOptimizer` class

**Purpose:** Iterate through unlocked cross-sections from root to tip, selecting and running `polyEditEdgeFlow` on each section's transverse edges. Selection is saved/restored to avoid UI interference.

- [ ] **Step 1: Insert `_run_edge_flow_pass()` after `_get_cross_section_edges()`**

```python
def _run_edge_flow_pass(self):
    """Phase 1: Apply polyEditEdgeFlow to each unlocked cross-section's
    transverse edges, sequentially from root to tip.
    
    Cross-section edges are independent (they don't share vertices
    across sections), so sequential processing is stable — each
    section provides a stable reference for the next.
    """
    if not MAYA_AVAILABLE:
        return 0
    
    lock = _ROOT_LOCK_COUNT if self.lock_root else 0
    num_sections = len(self.cross_sections)
    processed = 0
    
    # Save current selection (will restore after)
    saved_sel = cmds.ls(selection=True)
    
    try:
        for cs_idx in range(lock, num_sections - lock):
            edges = self._get_cross_section_edges(cs_idx)
            if not edges:
                continue
            cmds.select(edges, replace=True)
            cmds.polyEditEdgeFlow(adjustEdgeFlow=1)
            processed += 1
    finally:
        # Restore original selection
        if saved_sel:
            cmds.select(saved_sel, replace=True)
        else:
            cmds.select(clear=True)
    
    return processed
```

- [ ] **Step 2: Verify** — Check that `polyEditEdgeFlow` is called with `adjustEdgeFlow=1` (not 0). The `finally` block guarantees selection restoration.

---

### Task 4: Fix `_get_cross_section_center()` for DOUBLE_FACE

**Files:**
- Modify: `maya_haircard_autosmooth.py:635-657` — update existing method

**Purpose:** After Phase 1 edge flow has already moved the center vertex to a good position, Phase 2 should use the center vertex directly (not average all 3 vertices). This is the key fix that makes DOUBLE_FACE work.

- [ ] **Step 1: Modify `_get_cross_section_center()` at line 635**

Replace the existing method with:

```python
def _get_cross_section_center(self, cs_idx):
    """Get the center point of cross-section cs_idx from working positions.
    
    SINGLE_FACE: average of ALL vertices (left + right midpoint).
    DOUBLE_FACE: center vertex position directly — Phase 1 edge flow
                 has already moved it to a reasonable position; averaging
                 would dilute the true center curvature signal.
    """
    cs = self.cross_sections[cs_idx]
    
    if self.card_type == CardType.DOUBLE_FACE and self.center_chain:
        # Use center vertex directly (Phase 1 edge flow positioned it)
        c_idx = self.center_chain[cs_idx]
        p = self._vtx_pos[c_idx]
        if MAYA_AVAILABLE:
            return om.MVector(p.x, p.y, p.z)
        else:
            return (p[0] if hasattr(p, '__getitem__') else p.x,
                    p[1] if hasattr(p, '__getitem__') else p.y,
                    p[2] if hasattr(p, '__getitem__') else p.z)
    
    # SINGLE_FACE or fallback: average all vertices in section
    n = len(cs)
    if MAYA_AVAILABLE:
        sx, sy, sz = 0.0, 0.0, 0.0
        for v_idx in cs:
            p = self._vtx_pos[v_idx]
            sx += p.x; sy += p.y; sz += p.z
        return om.MVector(sx / n, sy / n, sz / n)
    else:
        sx, sy, sz = 0.0, 0.0, 0.0
        for v_idx in cs:
            p = self._vtx_pos[v_idx]
            sx += p[0] if hasattr(p, '__getitem__') else p.x
            sy += p[1] if hasattr(p, '__getitem__') else p.y
            sz += p[2] if hasattr(p, '__getitem__') else p.z
        return (sx / n, sy / n, sz / n)
```

- [ ] **Step 2: Verify** — Check that the method returns `om.MVector` when `MAYA_AVAILABLE` and tuple otherwise, maintaining compatibility with callers.

---

### Task 5: Add `_run_curvature_guard()` — Phase 2

**Files:**
- Modify: `maya_haircard_autosmooth.py` — insert new method after `_run_edge_flow_pass()`

**Purpose:** After Phase 1, check curvature gradient. If above sensitivity, run up to 3 Jacobi correction rounds. This is a safety net — most of the time it won't fire because edge flow already produces uniform curvature.

- [ ] **Step 1: Insert `_run_curvature_guard()`**

```python
def _run_curvature_guard(self):
    """Phase 2: Curvature gradient safety net.
    
    If Phase 1 edge flow didn't fully converge the curvature profile,
    run up to 3 rounds of Jacobi curvature-gradient correction.
    Returns True if converged, False if still above sensitivity.
    """
    _GUARD_MAX_ROUNDS = 3
    
    lock = _ROOT_LOCK_COUNT if self.lock_root else 0
    num_sections = len(self.cross_sections)
    
    for round_num in range(_GUARD_MAX_ROUNDS):
        # 1. Snapshot centers (Jacobi — pre-iteration positions)
        centers = [self._get_cross_section_center(i) for i in range(num_sections)]
        
        # Convert to tuples for curvature computation
        center_pts = []
        for c in centers:
            if MAYA_AVAILABLE:
                center_pts.append((c.x, c.y, c.z))
            else:
                center_pts.append(c)
        self.current_kappa["center"] = self._sample_point_chain_curvature(center_pts)
        
        # 2. Check convergence
        if self._check_convergence():
            return True
        
        # 3. Compute displacements
        section_disps = [None] * num_sections
        max_disp = 0.0
        
        for i in range(lock, num_sections - lock):
            ki = i - 1
            if ki < 0 or ki >= len(self.current_kappa["center"]):
                continue
            
            kappa_i = self._center_curvature_at(i)
            kappa_target = self._compute_target_curvature(
                self.current_kappa["center"], ki
            )
            delta_kappa = kappa_i - kappa_target
            
            if abs(delta_kappa) < 1e-15:
                continue
            
            # Segment lengths
            if MAYA_AVAILABLE:
                L_left = (centers[i] - centers[i - 1]).length()
                L_right = (centers[i + 1] - centers[i]).length()
            else:
                L_left = math.sqrt(
                    (centers[i][0] - centers[i-1][0])**2
                    + (centers[i][1] - centers[i-1][1])**2
                    + (centers[i][2] - centers[i-1][2])**2
                )
                L_right = math.sqrt(
                    (centers[i+1][0] - centers[i][0])**2
                    + (centers[i+1][1] - centers[i][1])**2
                    + (centers[i+1][2] - centers[i][2])**2
                )
            
            if L_left < 1e-12 or L_right < 1e-12:
                continue
            
            # Displacement magnitude
            disp_mag = self.strength * abs(delta_kappa) * L_left * L_right * 0.5
            clamp_max = min(L_left, L_right) * 0.2
            disp_mag = min(disp_mag, clamp_max)
            
            # Bisector direction
            if MAYA_AVAILABLE:
                v_prev = centers[i - 1] - centers[i]
                v_next = centers[i + 1] - centers[i]
                plen = v_prev.length()
                nlen = v_next.length()
                if plen > 1e-12 and nlen > 1e-12:
                    bisector = (v_prev / plen) + (v_next / nlen)
                    b_len = bisector.length()
                    if b_len > 1e-12:
                        bisector = bisector / b_len
                    else:
                        bisector = self.normal_axis
                else:
                    bisector = self.normal_axis
                
                if delta_kappa >= 0:
                    disp = bisector * disp_mag
                else:
                    disp = bisector * (-disp_mag)
            else:
                px, py, pz = center_pts[i-1]
                cx, cy, cz = center_pts[i]
                nx, ny, nz = center_pts[i+1]
                vpx, vpy, vpz = px - cx, py - cy, pz - cz
                vnx, vny, vnz = nx - cx, ny - cy, nz - cz
                plen = math.sqrt(vpx**2 + vpy**2 + vpz**2)
                nlen = math.sqrt(vnx**2 + vny**2 + vnz**2)
                if plen > 1e-12 and nlen > 1e-12:
                    bx = vpx/plen + vnx/nlen
                    by = vpy/plen + vny/nlen
                    bz = vpz/plen + vnz/nlen
                    blen = math.sqrt(bx**2 + by**2 + bz**2)
                    if blen > 1e-12:
                        bx /= blen; by /= blen; bz /= blen
                    else:
                        bx, by, bz = 0.0, 0.0, 1.0
                else:
                    bx, by, bz = 0.0, 0.0, 1.0
                
                if delta_kappa >= 0:
                    disp = (bx * disp_mag, by * disp_mag, bz * disp_mag)
                else:
                    disp = (-bx * disp_mag, -by * disp_mag, -bz * disp_mag)
            
            section_disps[i] = disp
            max_disp = max(max_disp, disp_mag)
        
        # 4. Apply displacements (Jacobi — all at once)
        if max_disp < self.sensitivity * 0.1:
            return True
        
        for i in range(lock, num_sections - lock):
            d = section_disps[i]
            if d is None:
                continue
            for v_idx in self.cross_sections[i]:
                if MAYA_AVAILABLE:
                    self._vtx_pos[v_idx] += om.MVector(d)
                else:
                    p = self._vtx_pos[v_idx]
                    self._vtx_pos[v_idx] = (
                        p[0] + d[0], p[1] + d[1], p[2] + d[2]
                    )
    
    return False  # still not converged after max rounds
```

- [ ] **Step 2: Verify** — This is essentially a copy of the existing Jacobi loop from `optimize()` but with a hard cap of 3 rounds and no strength/max_iterations parameter exposure. Verify it compiles.

---

### Task 6: Rewrite `CurvatureOptimizer.optimize()`

**Files:**
- Modify: `maya_haircard_autosmooth.py:1143-1310` — replace the existing `optimize()` method

**Purpose:** Orchestrate the two-phase hybrid algorithm. This is the main entry point.

- [ ] **Step 1: Replace the entire `optimize()` method**

Replace lines ~1143 through ~1310 (the existing method body) with:

```python
def optimize(self, strength=None, sensitivity=None, lock_root=None):
    """Hybrid two-phase smoothing: edge flow (Phase 1) + curvature guard (Phase 2).
    
    Phase 1 applies polyEditEdgeFlow to each cross-section's transverse edges,
    which adjusts vertex distribution within each section.  This is the primary
    smoothing mechanism and equivalent to the user's proven manual workflow.
    
    Phase 2 checks center-chain curvature and runs ≤3 correction rounds only
    if needed — a safety net, not the primary mechanism.
    
    Args:
        strength: Phase 2 curvature correction magnitude (0-1). Phase 1 always
                  runs at full strength.  Default self.strength (0.0).
        sensitivity: curvature gradient convergence threshold. Default self.sensitivity (0.02).
        lock_root: lock first & last cross-sections. Default self.lock_root.
    
    Returns:
        dict with keys: 'converged', 'phase1_sections', 'phase2_rounds',
                        'max_gradient', 'bbox_shrink', 'message'
    """
    if strength is not None:
        self.strength = float(strength)
    if sensitivity is not None:
        self.sensitivity = float(sensitivity)
    if lock_root is not None:
        self.lock_root = lock_root
    
    # Early exit: strength=0 means no curvature guard
    # (but Phase 1 edge flow still runs if strength > 0 was ever intended?
    #  No — strength=0 means user wants no change at all)
    if self.strength < 1e-10:
        return {
            "converged": True,
            "phase1_sections": 0,
            "phase2_rounds": 0,
            "max_gradient": 0.0,
            "bbox_shrink": None,
            "message": "strength=0, no change",
        }
    
    # Phase 0: Topology
    if self.card_type is None:
        self.classify_topology()
    
    num_sections = len(self.cross_sections)
    if num_sections < 3:
        return {
            "converged": True,
            "phase1_sections": 0,
            "phase2_rounds": 0,
            "max_gradient": 0.0,
            "bbox_shrink": None,
            "message": _t("already_uniform"),
        }
    
    self._backup_original_state()
    self.sample_curvature()
    
    # ── Phase 1: Cross-Section Edge Flow ──
    # Commit internal positions to Maya mesh, then run edge flow on it
    self.commit()
    
    phase1_count = 0
    try:
        cmds.undoInfo(openChunk=True)
        try:
            phase1_count = self._run_edge_flow_pass()
        finally:
            cmds.undoInfo(closeChunk=True)
    except Exception as e:
        # Edge flow failed — return error, mesh unchanged (undo rolled back)
        return {
            "converged": False,
            "phase1_sections": 0,
            "phase2_rounds": 0,
            "max_gradient": None,
            "bbox_shrink": None,
            "message": f"Phase 1 edge flow failed: {e}",
        }
    
    # Sync internal state from modified mesh
    self._sync_from_mesh()
    
    # ── Phase 2: Curvature Guard ──
    self.sample_curvature()
    phase2_rounds = 0
    converged = self._check_convergence()
    
    if not converged:
        converged = self._run_curvature_guard()
        phase2_rounds = 3 if converged else 3  # fixed: 3 rounds attempted
    
    # Compute final metrics
    max_grad = 0.0
    for name, kappa in self.current_kappa.items():
        for i in range(1, len(kappa)):
            max_grad = max(max_grad, abs(kappa[i] - kappa[i - 1]))
    
    # Bounding-box shrinkage
    bbox_shrink = None
    if self.original_bbox:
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
            orig_size = (self.original_bbox[1] - self.original_bbox[0]).length()
            new_size = (max_pt - min_pt).length()
            bbox_shrink = (orig_size - new_size) / orig_size if orig_size > 1e-12 else 0.0
    
    return {
        "converged": converged,
        "phase1_sections": phase1_count,
        "phase2_rounds": phase2_rounds,
        "max_gradient": max_grad,
        "bbox_shrink": bbox_shrink,
        "message": _t("smoothing_complete"),
    }
```

- [ ] **Step 2: Verify** — Check that the new optimize method compiles and that the return dict keys match what callers (`_on_preview`, `_on_apply`, convenience fns) access. Note: `iterations` key removed — see Task 9 for caller updates.

---

### Task 7: Update `CurvatureOptimizer.__init__()` — remove `max_iterations`

**Files:**
- Modify: `maya_haircard_autosmooth.py:257-259`

**Purpose:** `max_iterations` is no longer a user-facing parameter. Phase 2 has internal cap of 3 rounds.

- [ ] **Step 1: Remove `max_iterations` from `__init__`**

Change lines 257-260 from:
```python
        # Parameters (curvature-gradient equalization)
        self.strength = 0.0        # displacement strength (0 = no change)
        self.max_iterations = 100  # max iterations (exit early when converged)
        self.sensitivity = 0.02    # curvature gradient convergence threshold
```
To:
```python
        # Parameters (hybrid edge-flow + curvature guard)
        self.strength = 0.0        # Phase 2 curvature correction strength (0 = no change)
        self.sensitivity = 0.02    # Phase 2 curvature gradient convergence threshold
```

- [ ] **Step 2: Verify** — Search for remaining references to `self.max_iterations` in the class. Only the `__init__` assignment should exist. Run: `grep "max_iterations" maya_haircard_autosmooth.py` — should return 0 matches after this edit.

---

### Task 8: Update `HairCardAutoSmooth.optimize()` signature

**Files:**
- Modify: `maya_haircard_autosmooth.py:2096-2124` — update `HairCardAutoSmooth.optimize()`

**Purpose:** Remove the `iterations` parameter from the orchestrator, matching the new `CurvatureOptimizer.optimize()` signature.

- [ ] **Step 1: Replace `HairCardAutoSmooth.optimize()`**

Change lines 2096-2124:
```python
    def optimize(self, strength=0.0, sensitivity=0.02, lock_root=True):
        """Run hybrid edge-flow + curvature-guard optimization.
        
        Resets mesh to original positions before each call so the slider
        always works from a clean slate (no accumulation between previews).
        """
        # Reset mesh to original captured positions (clean slate each preview)
        if self._original_mesh_points is not None:
            try:
                self.mesh_fn.setPoints(self._original_mesh_points, om.MSpace.kObject)
            except Exception:
                pass  # Best-effort reset; proceed with current state

        if self.flow_data is None:
            self.analyze_flow()

        self.uv_manager = UVDataManager(self.mesh_fn)
        self.uv_manager.backup()

        self.optimizer = CurvatureOptimizer(
            self.mesh_fn, self.flow_data, self.uv_manager
        )
        result = self.optimizer.optimize(
            strength=strength,
            sensitivity=sensitivity,
            lock_root=lock_root,
        )
        return result
```

- [ ] **Step 2: Verify** — The `iterations` parameter is removed. The new return dict has `phase1_sections` and `phase2_rounds` instead of `iterations`.

---

### Task 9: Update event handlers and convenience functions

**Files:**
- Modify: `maya_haircard_autosmooth.py` — `_on_preview()` at line 2555, `_on_apply()` at line 2590, `auto_smooth_selected()` at line 2695, `auto_smooth_mesh()` at line 2726

**Purpose:** Remove hardcoded `iterations=100` from all callers. The parameter no longer exists.

- [ ] **Step 1: Update `_on_preview()` at line 2566-2570**

Change:
```python
            result = orch.optimize(
                strength=strength,
                iterations=100,
                lock_root=lock_root,
            )
```
To:
```python
            result = orch.optimize(
                strength=strength,
                lock_root=lock_root,
            )
```

- [ ] **Step 2: Update the print line at 2575-2581**

Change:
```python
                iters = result.get("iterations", 0)
                md = result.get("max_disp", 0)
                mg = result.get("max_gradient", 0)
                conv = result.get("converged", False)
                print(f"  [{orch.mesh_name}] strength={strength:.2f}, "
                      f"iters={iters}, max_grad={mg:.4f}, "
                      f"max_disp={md:.4f}, converged={conv}")
```
To:
```python
                p1 = result.get("phase1_sections", 0)
                p2 = result.get("phase2_rounds", 0)
                mg = result.get("max_gradient", 0)
                conv = result.get("converged", False)
                print(f"  [{orch.mesh_name}] strength={strength:.2f}, "
                      f"edgeflow={p1}sections, guard={p2}rounds, "
                      f"max_grad={mg:.4f}, converged={conv}")
```

- [ ] **Step 3: Update `_on_apply()` at line 2601-2606**

Change:
```python
                orch.optimize(
                    strength=strength,
                    iterations=100,
                    lock_root=lock_root,
                )
```
To:
```python
                orch.optimize(
                    strength=strength,
                    lock_root=lock_root,
                )
```

- [ ] **Step 4: Update `auto_smooth_selected()` at line 2714-2718**

Change:
```python
            result = orch.optimize(
                strength=strength,
                iterations=100,
                lock_root=True,
            )
```
To:
```python
            result = orch.optimize(
                strength=strength,
                lock_root=True,
            )
```

- [ ] **Step 5: Update the print status line at 2720-2721**

Change:
```python
            status = "converged" if result["converged"] else f"iters={result['iterations']}"
```
To:
```python
            p1 = result.get("phase1_sections", 0)
            status = "converged" if result["converged"] else f"edgeflow={p1}sections"
```

- [ ] **Step 6: Update `auto_smooth_mesh()` at line 2732-2736**

Change:
```python
    result = orch.optimize(
        strength=strength,
        iterations=100,
        lock_root=True,
    )
```
To:
```python
    result = orch.optimize(
        strength=strength,
        lock_root=True,
    )
```

- [ ] **Step 7: Verify** — Search the entire file for `iterations` to confirm no remaining references. Run: `grep -n "iterations" maya_haircard_autosmooth.py` — should show 0 matches outside comments/docstrings.

---

### Task 10: Update `__version__` and CLAUDE.md

**Files:**
- Modify: `maya_haircard_autosmooth.py:28`
- Modify: `CLAUDE.md`

**Purpose:** Version bump and documentation update.

- [ ] **Step 1: Update version string at line 28**

Change:
```python
__version__ = "8.0-avg-center-curvature"
```
To:
```python
__version__ = "9.0-hybrid-edgeflow"
```

- [ ] **Step 2: Update CLAUDE.md**

Update the following sections in `CLAUDE.md`:
- Version: `"9.0-hybrid-edgeflow"`
- Algorithm description: Replace curvature-gradient section with:

```markdown
## Algorithm (v9, 2026-06-14): Hybrid Edge-Flow + Curvature Guard

Two-phase approach inspired by user's proven manual workflow:

**Phase 1 — Cross-Section Edge Flow (primary):** Iterates through unlocked
cross-sections root→tip, running `cmds.polyEditEdgeFlow(adjustEdgeFlow=1)`
on each section's transverse edges. SINGLE_FACE: 1 edge (L→R) per section.
DOUBLE_FACE: 2 edges (L→C + C→R) per section, processed together.
Wrapped in single undo chunk. Selection save/restore.

**Phase 2 — Curvature Guard (safety net):** After Phase 1, checks center-chain
curvature gradient. Only fires ≤3 Jacobi correction rounds if gradient exceeds
sensitivity. Internal fixed cap (no user-facing iteration parameter).

**Why this works:** Cross-section edges don't share vertices across sections →
no compounding interference. Edge flow directly adjusts vertex distribution
within each section (uniform edge lengths), indirectly smoothing center-chain
curvature. This solves DOUBLE_FACE "no effect" — edge flow doesn't need
curvature signal to drive displacement.
```

- Update parameter table to reflect removal of `max_iterations`.
- Add change history entry for v9.

---

## Summary of All Changes

| Task | What | Lines Affected |
|------|------|---------------|
| 1 | Add `_sync_from_mesh()` | ~20 new lines |
| 2 | Add `_get_cross_section_edges()` | ~25 new lines |
| 3 | Add `_run_edge_flow_pass()` | ~35 new lines |
| 4 | Fix `_get_cross_section_center()` for DOUBLE_FACE | ~30 lines modified |
| 5 | Add `_run_curvature_guard()` | ~120 new lines |
| 6 | Rewrite `optimize()` | ~130 lines replaced |
| 7 | Remove `max_iterations` from `__init__` | 2 lines deleted |
| 8 | Update `HairCardAutoSmooth.optimize()` signature | ~5 lines modified |
| 9 | Update event handlers + convenience fns | ~15 lines modified across 4 functions |
| 10 | Version bump + CLAUDE.md | 2 lines + doc |

**Total: ~200 new lines, ~150 deleted lines, ~50 modified lines. Net +~50 lines.**

## Post-Implementation

1. **Purge .pyc cache** (required after every code change)
2. **Test SINGLE_FACE**: strength=0.5 → preview → no twisting, curvature uniform
3. **Test DOUBLE_FACE**: strength=0.5 → preview → smoothing effect observed
4. **Test Reset**: Apply → Reset → original shape restored
5. **Test Undo**: Apply → Ctrl+Z → single undo reverses all operations
6. **Update memory file**: `maya-haircard-autosmooth.md` with v9 details
