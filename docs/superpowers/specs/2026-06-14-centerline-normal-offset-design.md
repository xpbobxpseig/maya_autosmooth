# Center Line Normal Offset — Design Spec

> **Status:** Approved
> **Date:** 2026-06-14
> **Target:** maya_haircard_autosmooth.py v9.3

## Goal

Add a post-smoothing micro-adjustment slider that offsets the center-line
vertices of DOUBLE_FACE hair cards along their local surface normals,
enabling volume increase (inflate) or decrease (deflate) without affecting
the left/right boundary chains.

## Motivation

After Phase 1 (edge flow) and Phase 2 (curvature guard) smooth the hair card,
the artist may want to add or remove volume from the center ridge. Currently
there is no way to do this — the tool preserves cross-section width rigidly.

## Scope

- **ONLY** DOUBLE_FACE (2-quad-wide, left-center-right topology) cards
- SINGLE_FACE cards: the new controls are disabled (greyed out)
- Runs after Phase 1 & Phase 2 complete — a pure post-processing offset
- Gated by edit mode (ON → enabled if DOUBLE_FACE; OFF → disabled)

## Algorithm

### Per-vertex local normal

For each center-chain vertex `i`, compute the local normal as:

```
normal_i = normalize( sum_{face f incident to vertex i} face_normal(f) )
```

Use `MFnMesh.getFaceNormal(f, space=kObject)` and average. This gives a
spatially-varying normal direction that follows the local surface orientation,
unlike the global PCA `normal_axis` which is uniform.

### Cosine-ease falloff weight

```
center_idx = (N_sections - 1) / 2              # float
half_span  = max(1, N_sections / 2 * range)    # range ∈ [0, 1]

for i in 0 .. N_sections-1:
    d = |i - center_idx| / half_span
    if d >= 1:
        weight[i] = 0
    else:
        weight[i] = cos(d * π / 2)
```

- `range = 0` → only the single center-most section gets weight 1
- `range = 1` → all sections get some weight, but falloff is smooth cosine
- Root lock (first 2 sections) and tip lock (last 2 sections) always have weight = 0, overriding the cosine curve

### Displacement

```
displacement[i] = offset * weight[i] * normal_i

new_pos_i = current_pos_i + displacement[i]
```

- `offset` unit: Maya scene units (cm typically)
- Positive offset = outward along normal (inflate)
- Negative offset = inward along normal (deflate)
- Write directly to Maya mesh via `mesh_fn.setPoints()`

### Integration into preview pipeline

Current pipeline in `_on_preview()`:

```
for orch in orchestrators:
    orch.optimize(phase1, phase2)     # Phase 1 + 2
    orch.apply()                       # commit to mesh
    # <-- NEW: run center offset here
```

The offset is applied as a **post-processing step** on the already-smoothed mesh.
It does not feed back into Phase 1 or Phase 2 iterations.

Saving/restoring original vertex positions for the center chain is handled by
the existing `_original_mesh_points` reset mechanism. When parameters change,
the preview re-runs from original → smooth → offset, so offset changes are
clean-slate (no accumulation).

## Parameters

| Parameter | Default | Range | UI Widget | Description |
|-----------|---------|-------|-----------|-------------|
| `volume_offset` | 0.0 | -6.0 ~ 6.0 | floatSliderGrp | Center-line normal displacement |
| `volume_range` | 0.5 | 0.0 ~ 1.0 | floatSliderGrp | Cosine falloff span (0=pinpoint, 1=full length) |

## UI Layout

```
[语言切换]
[开始编辑 / 结束编辑]
--- 平滑优化 ---
  边缘流迭代次数 [3] 1-10
  曲率均匀度 [0.35] 0-1
  ☑ 保持根部弯曲
  [重置]
--- 体量微调 ---                          ← NEW
  法线偏移 [0.00] -6.0 ~ 6.0
  衰减范围 [0.50] 0 ~ 1
--- 网格合并 ---
  [合并选中组]
[?]
```

### Activation logic

| Condition | Offset slider | Range slider |
|-----------|--------------|--------------|
| DOUBLE_FACE mesh selected | enabled | enabled |
| SINGLE_FACE mesh selected | disabled (greyed) | disabled (greyed) |
| No mesh selected | disabled | disabled |
| Edit mode OFF | disabled | disabled |

The slider is only useful after smoothing runs; however, for simplicity the
slider itself is enabled whenever a DOUBLE_FACE mesh is in edit mode — the
user can adjust offset even without running smoothing (it offsets from the
current mesh state). Smoothing is re-triggered on any slider change via the
existing idleEvent throttle, and the offset is applied immediately after.

## i18n Keys (new)

| Key | CN | EN |
|-----|----|----|
| `volume_trim` | 体量微调 | Volume Trim |
| `volume_offset` | 法线偏移 | Normal Offset |
| `volume_range` | 衰减范围 | Falloff Range |
| `tooltip_volume_offset` | 中心线沿法线方向偏移量，正值=膨胀，负值=收缩。仅双quad发片可用。 | Center line displacement along local normal. Positive=inflate, negative=deflate. DOUBLE_FACE only. |
| `tooltip_volume_range` | 衰减跨度：0=仅中心截面，1=全长余弦衰减。 | Falloff span: 0=center only, 1=full-length cosine ease. |

## Error handling

- Non-DOUBLE_FACE mesh → sliders disabled, no effect
- No center_chain data (should not happen for DOUBLE_FACE) → sliders disabled, print warning
- `normal_i` computation fails (degenerate faces) → skip that vertex, leave it unchanged
- Offset = 0.0 → no-op, no mesh write

## Implementation notes

### New methods in CurvatureOptimizer

```
apply_center_normal_offset(offset, range_val):
    if self.card_type != DOUBLE_FACE: return
    compute weights per section
    for each center vertex:
        compute local normal
        displace by offset * weight * normal
    write to mesh
```

### New methods in HairCardAutoSmooth

```
apply_volume_offset(offset, range_val):
    if self.optimizer.card_type == DOUBLE_FACE:
        self.optimizer.apply_center_normal_offset(offset, range_val)
```

### Changes to preview pipeline

In `_on_preview()`: after `orch.apply()`, call `orch.apply_volume_offset(offset, range_val)`.

### Changes to _sel_analyze / enabling logic

In `_sel_analyze()`: after creating orchestrators, check if any is DOUBLE_FACE; enable/disable volume sliders accordingly.

### Changes to _ui_state

Add: `"volume_offset_slider"`, `"volume_range_slider"`, `"volume_frame"`

## Version

`__version__ = "9.3-centerline-offset"`
