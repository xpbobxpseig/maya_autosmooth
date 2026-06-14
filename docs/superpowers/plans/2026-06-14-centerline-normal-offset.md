# Center Line Normal Offset — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add post-smoothing volume trim slider that offsets DOUBLE_FACE center-chain vertices along local normals with cosine-ease falloff.

**Architecture:** New `CurvatureOptimizer.apply_center_normal_offset()` computes per-vertex local normals from incident face normals, weights them by a cosine-ease falloff curve (center-weighted, range-controlled), and displaces center-chain vertices. `HairCardAutoSmooth.apply_volume_offset()` wraps it. UI adds a collapsible "体量微调" (Volume Trim) frame with two sliders, gated to DOUBLE_FACE only during edit mode. Preview pipeline applies offset after Phase 1+2 smoothing as a clean-slate post-process.

**Tech Stack:** Maya Python (maya.cmds + maya.api.OpenMaya 2.0), same as existing codebase.

**Spec:** [docs/superpowers/specs/2026-06-14-centerline-normal-offset-design.md](../specs/2026-06-14-centerline-normal-offset-design.md)

**Files:**
- Modify: `f:\Claude_Workspace\maya_autosmooth\maya_haircard_autosmooth.py` (all changes)
- Modify: `f:\Claude_Workspace\maya_autosmooth\CLAUDE.md` (documentation)
- Modify: `C:\Users\Administrator\.claude\projects\f--Claude-Workspace-maya-autosmooth\memory\maya-haircard-autosmooth.md` (memory)
- Sync: `C:\Users\Administrator\Documents\maya\2025\scripts\maya_haircard_autosmooth.py`

---

### Task 1: Add i18n keys

**Files:**
- Modify: `f:\Claude_Workspace\maya_autosmooth\maya_haircard_autosmooth.py:62-68`

- [ ] **Step 1: Insert new i18n keys after Mesh Combine keys**

The Mesh Combine keys end at line 68 (`}`). The next line (70) is `# Warnings & Errors`. Insert the new Volume Trim keys between them.

```python
    # Volume Trim
    "volume_trim": {"cn": "体量微调", "en": "Volume Trim"},
    "volume_offset": {"cn": "法线偏移", "en": "Normal Offset"},
    "volume_range": {"cn": "衰减范围", "en": "Falloff Range"},
    "tooltip_volume_offset": {
        "cn": "中心线沿法线方向偏移量。正值=膨胀，负值=收缩。仅双quad发片可用。",
        "en": "Center line displacement along local normal. Positive=inflate, negative=deflate. DOUBLE_FACE only."
    },
    "tooltip_volume_range": {
        "cn": "衰减跨度：0=仅中心截面，1=全长余弦衰减。",
        "en": "Falloff span: 0=center section only, 1=full-length cosine ease."
    },
```

Insert these lines after `},` on line 68 and before the `# Warnings & Errors` comment on line 70.

- [ ] **Step 2: Run syntax check**

```bash
cd "f:\Claude_Workspace\maya_autosmooth" && python -c "import py_compile; py_compile.compile('maya_haircard_autosmooth.py', doraise=True); print('Syntax OK')"
```

---

### Task 2: Add `apply_center_normal_offset()` to CurvatureOptimizer

**Files:**
- Modify: `f:\Claude_Workspace\maya_autosmooth\maya_haircard_autosmooth.py` — new method in CurvatureOptimizer class

- [ ] **Step 1: Add the method after `commit()` (after line 1424)**

The `commit()` method ends at line 1424 (`raise`). The next method is `reset()` at 1426. Insert after the `commit()` method's `raise` line, but use `####` separator style matching the existing code.

```python
    def apply_center_normal_offset(self, offset, range_val):
        """Apply center-line normal offset for volume trimming (DOUBLE_FACE only).

        For each center-chain vertex, computes the local surface normal from
        incident faces, applies a cosine-ease falloff weight centered along
        the chain, and displaces the vertex by offset * weight * normal.

        Args:
            offset (float): Displacement magnitude (-6.0 to 6.0). Positive =
                            inflate (outward along normal), negative = deflate.
            range_val (float): Falloff span (0.0 to 1.0). 0 = center section
                               only, 1 = full-length cosine ease.

        Returns:
            tuple: (num_displaced, max_displacement) or (0, 0.0) on no-op.
        """
        if self.card_type != CardType.DOUBLE_FACE:
            return 0, 0.0
        if not self.center_chain or len(self.center_chain) < 1:
            return 0, 0.0
        if abs(offset) < 1e-10:
            return 0, 0.0

        # Ensure vertex adjacency is built (for _vtx_faces lookup)
        if not self._vtx_faces:
            self._build_vertex_adjacency()

        N = len(self.cross_sections)
        center_idx = (N - 1) / 2.0
        half_span = max(1.0, (N / 2.0) * range_val)

        # Precompute weights per cross-section
        weights = [0.0] * N
        lock_count = _ROOT_LOCK_COUNT if self.lock_root else 0
        for i in range(N):
            if lock_count > 0 and (i < lock_count or i >= N - lock_count):
                weights[i] = 0.0
                continue
            d = abs(i - center_idx) / half_span
            if d >= 1.0:
                weights[i] = 0.0
            else:
                weights[i] = math.cos(d * math.pi / 2.0)

        # Displace each center vertex
        num_displaced = 0
        max_disp = 0.0
        for cs_idx, v_idx in enumerate(self.center_chain):
            w = weights[cs_idx]
            if w < 1e-10:
                continue

            # Compute local normal: average of incident face normals
            normal = om.MVector(0.0, 0.0, 0.0)
            face_indices = self._vtx_faces[v_idx] if v_idx < len(self._vtx_faces) else []
            if not face_indices:
                continue
            for f_idx in face_indices:
                fn = self.mesh_fn.getFaceNormal(f_idx, om.MSpace.kObject)
                normal += om.MVector(fn.x, fn.y, fn.z)
            n_len = normal.length()
            if n_len < 1e-12:
                continue
            normal = normal / n_len

            # Displace
            disp = offset * w
            p = self._vtx_pos[v_idx]
            new_pos = om.MPoint(
                p.x + normal.x * disp,
                p.y + normal.y * disp,
                p.z + normal.z * disp
            )
            self._vtx_pos[v_idx] = new_pos
            if abs(disp) > max_disp:
                max_disp = abs(disp)
            num_displaced += 1

        return num_displaced, max_disp
```

- [ ] **Step 2: Run syntax check**

```bash
cd "f:\Claude_Workspace\maya_autosmooth" && python -c "import py_compile; py_compile.compile('maya_haircard_autosmooth.py', doraise=True); print('Syntax OK')"
```

Expected: `Syntax OK`

---

### Task 3: Add `apply_volume_offset()` to HairCardAutoSmooth

**Files:**
- Modify: `f:\Claude_Workspace\maya_autosmooth\maya_haircard_autosmooth.py` — new method in HairCardAutoSmooth class

- [ ] **Step 1: Add the method after `apply()` (after line 2361)**

The `apply()` method ends at line 2361 (`return self.optimizer.commit()`). The next method is `preview()` at 2363. Insert between them.

```python
    def apply_volume_offset(self, offset, range_val):
        """Apply center-line normal offset for volume trim (DOUBLE_FACE only).

        Args:
            offset (float): Displacement along local normal.
            range_val (float): Falloff span (0=pinpoint, 1=full).

        Returns:
            tuple: (num_displaced, max_disp) or (0, 0.0) on no-op.
        """
        if self.optimizer is None:
            return 0, 0.0
        num, max_disp = self.optimizer.apply_center_normal_offset(offset, range_val)
        if num > 0:
            cmds.undoInfo(openChunk=True)
            try:
                self.mesh_fn.setPoints(
                    self.optimizer._vtx_pos, om.MSpace.kObject)
            finally:
                cmds.undoInfo(closeChunk=True)
        return num, max_disp
```

- [ ] **Step 2: Run syntax check**

```bash
cd "f:\Claude_Workspace\maya_autosmooth" && python -c "import py_compile; py_compile.compile('maya_haircard_autosmooth.py', doraise=True); print('Syntax OK')"
```

Expected: `Syntax OK`

---

### Task 4: Update `_ui_state` with volume widget references

**Files:**
- Modify: `f:\Claude_Workspace\maya_autosmooth\maya_haircard_autosmooth.py:2402-2416` (current `_ui_state` dict)

- [ ] **Step 1: Add volume keys to `_ui_state`**

Replace the current `_ui_state` dict:

```python
_ui_state = {
    "window": None,
    "orchestrators": [],
    "phase1_iter_slider": None,
    "phase2_strength_slider": None,
    "root_lock_cb": None,
    "reset_btn": None,
    "edit_btn": None,
    "merge_btn": None,
    "volume_offset_slider": None,
    "volume_range_slider": None,
    "has_double_face": False,
    "edit_mode": False,
    "sel_job": None,
    "sel_debounce": False,
    "last_sel": "",
}
```

- [ ] **Step 2: Run syntax check**

```bash
cd "f:\Claude_Workspace\maya_autosmooth" && python -c "import py_compile; py_compile.compile('maya_haircard_autosmooth.py', doraise=True); print('Syntax OK')"
```

Expected: `Syntax OK`

---

### Task 5: Add Volume Trim section to `create_ui()`

**Files:**
- Modify: `f:\Claude_Workspace\maya_autosmooth\maya_haircard_autosmooth.py` — `create_ui()` function

- [ ] **Step 1: Insert Volume Trim frame after smoothing frame, before merge frame**

Find the section where `cmds.setParent("..")` closes the smoothing frame (after `reset_btn`). Insert the volume trim frame there, before the merge frame.

```python
    cmds.setParent("..")

    # ---- Volume Trim Section (DOUBLE_FACE only) ----
    volume_frame = cmds.frameLayout(
        label=_t("volume_trim"),
        collapsable=True,
        collapse=False,
        borderStyle="etchedIn",
    )

    cmds.text(label="", height=4)
    volume_offset_slider = cmds.floatSliderGrp(
        label=_t("volume_offset"),
        field=True,
        minValue=-6.0,
        maxValue=6.0,
        value=0.0,
        fieldMinValue=-6.0,
        fieldMaxValue=6.0,
        step=0.01,
        annotation=_t("tooltip_volume_offset"),
        dragCommand=lambda _: _on_slider_drag(),
        changeCommand=lambda _: _on_slider_change(),
    )

    cmds.text(label="", height=2)
    volume_range_slider = cmds.floatSliderGrp(
        label=_t("volume_range"),
        field=True,
        minValue=0.0,
        maxValue=1.0,
        value=0.5,
        fieldMinValue=0.0,
        fieldMaxValue=1.0,
        step=0.01,
        annotation=_t("tooltip_volume_range"),
        dragCommand=lambda _: _on_slider_drag(),
        changeCommand=lambda _: _on_slider_change(),
    )

    cmds.setParent("..")

    # ---- Mesh Combine Section ----
```

- [ ] **Step 2: Update formLayout to include volume_frame in the attachment chain**

Replace the current `attachControl` block:

```python
        attachControl=[
            (edit_btn, "top", 4, lang_btn),
            (curve_frame, "top", 4, edit_btn),
            (merge_frame, "top", 4, curve_frame),
        ],
```

With volume_frame inserted between curve_frame and merge_frame:

```python
        attachControl=[
            (edit_btn, "top", 4, lang_btn),
            (curve_frame, "top", 4, edit_btn),
            (volume_frame, "top", 4, curve_frame),
            (merge_frame, "top", 4, volume_frame),
        ],
```

Also add `(volume_frame, "left", 4)` and `(volume_frame, "right", 4)` to the `attachForm` list.

- [ ] **Step 3: Store volume widget references in `_ui_state`**

Find the block after `cmds.showWindow(window)` where `_ui_state` entries are assigned. Add:

```python
    _ui_state["volume_offset_slider"] = volume_offset_slider
    _ui_state["volume_range_slider"] = volume_range_slider
```

- [ ] **Step 4: Run syntax check**

```bash
cd "f:\Claude_Workspace\maya_autosmooth" && python -c "import py_compile; py_compile.compile('maya_haircard_autosmooth.py', doraise=True); print('Syntax OK')"
```

Expected: `Syntax OK`

---

### Task 6: Update `_get_params()` to read volume parameters

**Files:**
- Modify: `f:\Claude_Workspace\maya_autosmooth\maya_haircard_autosmooth.py:2837-2842` (`_get_params()` function)

- [ ] **Step 1: Add volume param reads to `_get_params()`**

Replace the current function:

```python
def _get_params():
    """Read current parameter values from UI widgets."""
    p1_iter = cmds.intSliderGrp(_ui_state["phase1_iter_slider"], query=True, value=True)
    p2_strength = cmds.floatSliderGrp(_ui_state["phase2_strength_slider"], query=True, value=True)
    lock_root = cmds.checkBox(_ui_state["root_lock_cb"], query=True, value=True)
    vol_offset = cmds.floatSliderGrp(_ui_state["volume_offset_slider"], query=True, value=True)
    vol_range = cmds.floatSliderGrp(_ui_state["volume_range_slider"], query=True, value=True)
    return p1_iter, p2_strength, lock_root, vol_offset, vol_range
```

All existing callers unpack 3-tuple `p1_iter, p2_strength, lock_root`. They must be updated to unpack the 5-tuple.

- [ ] **Step 2: Update all callers of `_get_params()`**

Search for `_get_params()` callers and update the unpacking. The callers are:
- `_on_preview()` at ~2853: change `p1_iter, p2_strength, lock_root = _get_params()` to `p1_iter, p2_strength, lock_root, vol_offset, vol_range = _get_params()`
- `_on_apply()` at ~2894: same change

- [ ] **Step 3: Run syntax check**

```bash
cd "f:\Claude_Workspace\maya_autosmooth" && python -c "import py_compile; py_compile.compile('maya_haircard_autosmooth.py', doraise=True); print('Syntax OK')"
```

Expected: `Syntax OK`

---

### Task 7: Apply volume offset in preview pipeline

**Files:**
- Modify: `f:\Claude_Workspace\maya_autosmooth\maya_haircard_autosmooth.py` — `_on_preview()` and `_on_apply()`

- [ ] **Step 1: Add volume offset call after `orch.apply()` in `_on_preview()`**

In `_on_preview()`, after `orch.apply()` and before `ok += 1`, add:

```python
            # Apply volume offset (post-processing, DOUBLE_FACE only)
            if orch.optimizer and orch.optimizer.card_type == CardType.DOUBLE_FACE:
                num_vol, max_disp = orch.apply_volume_offset(vol_offset, vol_range)
                if num_vol > 0:
                    suffix = ""
                    if len(orch_list) <= 3:
                        suffix = f", vol: {num_vol}vtx displaced, max={max_disp:.3f}"
                    print(f"  [{orch.mesh_name}] volume offset {vol_offset:.2f}" + suffix)
```

- [ ] **Step 2: Add volume offset call after `orch.apply()` in `_on_apply()`**

Same pattern — after `orch.apply()` and before `ok += 1`:

```python
            # Apply volume offset (post-processing, DOUBLE_FACE only)
            if orch.optimizer and orch.optimizer.card_type == CardType.DOUBLE_FACE:
                orch.apply_volume_offset(vol_offset, vol_range)
```

- [ ] **Step 3: Run syntax check**

```bash
cd "f:\Claude_Workspace\maya_autosmooth" && python -c "import py_compile; py_compile.compile('maya_haircard_autosmooth.py', doraise=True); print('Syntax OK')"
```

Expected: `Syntax OK`

---

### Task 8: Gate volume sliders by DOUBLE_FACE detection

**Files:**
- Modify: `f:\Claude_Workspace\maya_autosmooth\maya_haircard_autosmooth.py` — `_sel_analyze()`, `_set_controls_enabled()`, `_do_sel_idle()`

- [ ] **Step 1: Detect DOUBLE_FACE in `_sel_analyze()` and set `_ui_state["has_double_face"]`**

In `_sel_analyze()`, after `_ui_state["orchestrators"] = orch_list`, add:

```python
    # Detect if any orchestrator is DOUBLE_FACE — gates volume trim sliders
    has_df = any(
        orch.optimizer and orch.optimizer.card_type == CardType.DOUBLE_FACE
        for orch in orch_list
    )
    _ui_state["has_double_face"] = has_df
    _update_volume_sliders_enabled()
```

- [ ] **Step 2: Add `_update_volume_sliders_enabled()` helper**

Add this function near `_set_controls_enabled()`:

```python
def _update_volume_sliders_enabled():
    """Enable volume trim sliders only when DOUBLE_FACE mesh is active and edit mode is ON."""
    enable = (
        _ui_state.get("edit_mode", False)
        and _ui_state.get("has_double_face", False)
    )
    for key in ["volume_offset_slider", "volume_range_slider"]:
        w = _ui_state.get(key)
        if w and cmds.control(w, exists=True):
            cmds.control(w, edit=True, enable=enable)
```

- [ ] **Step 3: Call `_update_volume_sliders_enabled()` from `_begin_edit()`**

In `_begin_edit()`, after `_sel_analyze()`, add:

```python
    _update_volume_sliders_enabled()
```

- [ ] **Step 4: Call `_update_volume_sliders_enabled()` from `_end_edit()`**

In `_end_edit()`, after `_set_controls_enabled(False)`, add:

```python
    _update_volume_sliders_enabled()
```

- [ ] **Step 5: Reset volume params in `_do_sel_idle()` on deselection**

In `_do_sel_idle()`, when deselected (`if not new_sig and old_sig`), add volume slider reset after the existing reset lines:

```python
            cmds.floatSliderGrp(_ui_state["volume_offset_slider"], edit=True, value=0.0)
            cmds.floatSliderGrp(_ui_state["volume_range_slider"], edit=True, value=0.5)
            _update_volume_sliders_enabled()
```

- [ ] **Step 6: Reset volume params in `_on_reset()`**

In `_on_reset()`, after resetting other sliders, add:

```python
    cmds.floatSliderGrp(_ui_state["volume_offset_slider"], edit=True, value=0.0)
    cmds.floatSliderGrp(_ui_state["volume_range_slider"], edit=True, value=0.5)
```

- [ ] **Step 7: Run syntax check**

```bash
cd "f:\Claude_Workspace\maya_autosmooth" && python -c "import py_compile; py_compile.compile('maya_haircard_autosmooth.py', doraise=True); print('Syntax OK')"
```

Expected: `Syntax OK`

---

### Task 9: Update help text

**Files:**
- Modify: `f:\Claude_Workspace\maya_autosmooth\maya_haircard_autosmooth.py` — `_I18N["help_text"]`

- [ ] **Step 1: Add volume trim section to Chinese help text**

After the smoothing section and before `"约束保证:..."`, insert:

```python
            "   - 体量微调: 仅双quad发片可用，法线偏移中心线顶点增减体量\n"
```

- [ ] **Step 2: Add volume trim section to English help text**

After the smoothing section and before `"Guarantees:..."`, insert:

```python
            "   - Volume Trim: DOUBLE_FACE only, offsets center vertices along normal\n"
```

- [ ] **Step 3: Run syntax check**

```bash
cd "f:\Claude_Workspace\maya_autosmooth" && python -c "import py_compile; py_compile.compile('maya_haircard_autosmooth.py', doraise=True); print('Syntax OK')"
```

Expected: `Syntax OK`

---

### Task 10: Bump version and final verification

**Files:**
- Modify: `f:\Claude_Workspace\maya_autosmooth\maya_haircard_autosmooth.py:28`

- [ ] **Step 1: Update version string**

```python
__version__ = "9.3-centerline-offset"
```

- [ ] **Step 2: Final syntax check and sync**

```bash
cd "f:\Claude_Workspace\maya_autosmooth" && python -c "import py_compile; py_compile.compile('maya_haircard_autosmooth.py', doraise=True); print('Syntax OK')" && cp "maya_haircard_autosmooth.py" "/c/Users/Administrator/Documents/maya/2025/scripts/maya_haircard_autosmooth.py" && echo "Synced to Maya scripts"
```

Expected: `Syntax OK` then `Synced to Maya scripts`

---

### Task 11: Update documentation

**Files:**
- Modify: `f:\Claude_Workspace\maya_autosmooth\CLAUDE.md`
- Modify: `C:\Users\Administrator\.claude\projects\f--Claude-Workspace-maya-autosmooth\memory\maya-haircard-autosmooth.md`

- [ ] **Step 1: Update CLAUDE.md**

1. Update line count: `~3200` → `~3400`
2. Add to architecture table:

```
| Volume Trim | `apply_center_normal_offset()`, `apply_volume_offset()`, `_update_volume_sliders_enabled()` — center-line normal offset for DOUBLE_FACE |
```

3. Add to change history at top:

```
### 2026-06-14 v9.3 — Center-line normal offset (current)

- New UI section: 体量微调 (Volume Trim) with two sliders: Normal Offset (-6~6) + Falloff Range (0~1)
- `CurvatureOptimizer.apply_center_normal_offset()`: per-vertex local normals, cosine-ease falloff
- Gated to DOUBLE_FACE only; sliders disabled for SINGLE_FACE
- Applied as post-processing after Phase 1+2 smoothing
- `_update_volume_sliders_enabled()` helper for enabling/disabling sliders
```

- [ ] **Step 2: Update memory file**

Update `maya-haircard-autosmooth.md`:
- Description: change `v9.2` → `v9.3`, add `+ volume trim`
- Add Volume Trim to architecture table
- Add v9.3 to algorithm history table
- Update UI section to mention volume trim sliders


