"""Maya Hair Card Auto-Smooth Tool — Curvature Optimization Edition.

Optimizes hair card mesh curvature uniformity while preserving:
  - Topology (no edge/face changes)
  - Cross-section width (rigid translation)
  - Face area (normal compensation)
  - UV coordinates (backup/restore)

For Maya 2020-2027. Uses Maya API 2.0 for mesh analysis, maya.cmds for UI.

Install: Drag install.py into Maya viewport.
"""

# ============================================================
# IMPORTS
# ============================================================
import math
import traceback

# Maya API 2.0 (available inside Maya)
try:
    import maya.api.OpenMaya as om
    import maya.cmds as cmds
    MAYA_AVAILABLE = True
except ImportError:
    MAYA_AVAILABLE = False

__version__ = "9.3-centerline-offset"

# Hot-reload: watch source file for changes, auto-reload when deployed
import os as _os
_SOURCE_FILE = _os.path.abspath(__file__) if '__file__' in dir() else None
_SOURCE_MTIME = _os.path.getmtime(_SOURCE_FILE) if _SOURCE_FILE else 0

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

    # Subdivision Smoothing (Catmull-Clark)
    "curvature_optimization": {"cn": "平滑优化", "en": "Smoothing"},
    "phase1_iterations": {"cn": "边缘流迭代次数", "en": "Edge Flow Iterations"},
    "phase2_strength": {"cn": "曲率均匀度", "en": "Curvature Uniformity"},
    "preserve_root_bend": {"cn": "保持根部弯曲", "en": "Preserve Root Bend"},
    "auto_preview": {"cn": "自动预览 (修改参数即时刷新)", "en": "Auto-Preview (refresh on change)"},
    "preview_btn": {"cn": "预览", "en": "Preview"},
    "apply_btn": {"cn": "应用", "en": "Apply"},
    "reset_btn": {"cn": "重置", "en": "Reset"},
    "start_edit": {"cn": "开始编辑", "en": "Start Edit"},
    "end_edit": {"cn": "结束编辑", "en": "End Edit"},
    # Flow Curves
    "flow_curve_gen": {"cn": "流向曲线生成", "en": "Flow Curve Generation"},
    "generate_curves": {"cn": "生成曲线", "en": "Generate Curves"},
    "num_cvs": {"cn": "CVs 数量", "en": "CV Count"},

    # Mesh Combine
    "mesh_combine": {"cn": "网格合并", "en": "Mesh Combine"},
    "merge_selected_groups": {"cn": "合并选中组", "en": "Merge Selected Groups"},
    "tooltip_merge_groups": {
        "cn": "将选中组内所有Polygon网格合并为一个对象，以组名命名。适用于合并分散的发片面片。",
        "en": "Merge all polygon meshes inside selected groups into one object, named after the group. Useful for combining scattered hair card pieces."
    },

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
    "volume_reset_btn": {"cn": "重置体量", "en": "Reset Volume"},
    "tooltip_volume_reset": {
        "cn": "仅撤销体量偏移，恢复到平滑后的状态。",
        "en": "Undo volume offset only, restore to post-smoothing state."
    },

    # Warnings & Errors
    "select_mesh_first": {"cn": "请先选择一个发片网格。", "en": "Please select a hair card mesh first."},
    "not_ribbon_mesh": {
        "cn": "所选网格不是1-2面宽的发片网格（检测到 {} 顶点/截面）。此工具仅适用于带状发片。",
        "en": "Selected mesh is not a 1-2 face wide hair card (detected {} vertices/cross-section). This tool only works with ribbon hair cards."
    },
    "too_short": {
        "cn": "发片长度段数不足（需要至少4段），无法进行曲率分析。",
        "en": "Hair card has too few length segments (need at least 4) for curvature analysis."
    },
    "already_uniform": {
        "cn": "该发片曲率已均匀，无需优化。",
        "en": "This hair card already has uniform curvature. No optimization needed."
    },
    "inconsistent_normals": {
        "cn": "检测到法线方向不一致（偏差 > 30°），结果可能不理想。是否继续？",
        "en": "Inconsistent face normals detected (deviation > 30 deg). Results may be suboptimal. Continue?"
    },
    "triangles_detected": {
        "cn": "检测到三角面，面积计算精度可能降低。",
        "en": "Triangle faces detected - area calculation accuracy may be reduced."
    },
    "volume_warning": {
        "cn": "警告：包围盒在 {axis} 轴缩小了 {pct:.1f}%。",
        "en": "Warning: bounding box shrank by {pct:.1f}% on {axis} axis."
    },
    "no_optimization_needed": {
        "cn": "曲率已均匀，无需优化。",
        "en": "Curvature already uniform, no optimization needed."
    },
    "skip_non_mesh": {
        "cn": "跳过非网格对象: {}",
        "en": "Skipping non-mesh object: {}"
    },

    # Tooltips
    "tooltip_phase1_iter": {
        "cn": "边缘流迭代次数 (1-10)。每次对横向截面边执行 polyEditEdgeFlow。",
        "en": "Edge flow iterations (1-10). Each pass runs polyEditEdgeFlow on cross-section edges."
    },
    "tooltip_phase2_strength": {
        "cn": "曲率均匀度 (0-1)。0 = 仅边缘流, 1 = 最大曲率均匀化。",
        "en": "Curvature uniformity (0-1). 0 = edge flow only, 1 = max equalization."
    },
    "tooltip_edit_toggle": {
        "cn": "总控开关：激活工具后可自由切换面片调参优化。点空白复位参数但不退出编辑。关闭后工具静默。",
        "en": "Master switch: activate to freely select and optimize meshes. Click empty to reset params (stays active). Turn off to silence the tool."
    },
    "tooltip_root_lock": {
        "cn": "锁定前2段横截面不参与优化，保持根部造型。",
        "en": "Lock first 2 cross-sections from optimization to preserve root shape."
    },
    "tooltip_auto_preview": {
        "cn": "拖滑条时自动刷新预览（大批量时建议关闭）。",
        "en": "Auto-refresh preview when dragging sliders (disable for batch processing)."
    },

    # Help
    "help_title": {"cn": "使用帮助", "en": "Help"},
    "help_text": {
        "cn": (
            "发片曲率优化工具 - 使用说明:\n\n"
            "--- 网格合并 ---\n"
            "1. 选中一个或多个 group 节点\n"
            "2. 点击 [合并选中组] 将组内所有多边形网格合并为单一对象\n"
            "   (合并后自动命名为组名，合并UV，居中轴心)\n\n"
            "--- 平滑优化 ---\n"
            "1. 选择一个发片网格 (1-2面宽的带状四边形网格)\n"
            "2. 点击 [开始编辑] 激活工具，自动分析选中模型\n"
            "3. 调整优化参数:\n"
            "   - 边缘流迭代次数 (1-10): 每次对横向截面边执行边缘流平滑\n"
            "   - 曲率均匀度 (0-1): 0=仅边缘流, 1=最大曲率均匀化\n"
            "   - 保持根部弯曲: 锁定前2段和后2段横截面不动\n"
            "4. 拖动滑块自动预览效果\n"
            "5. 点击 [重置] 可恢复到原始形状\n"
            "6. 完成后点击 [结束编辑] 关闭工具\n\n"
            "--- 体量微调 (仅双quad发片) ---\n"
            "7. 调整法线偏移 (-6~6): 正值=膨胀, 负值=收缩\n"
            "8. 调整衰减范围 (0~1): 0=仅中心截面, 1=全长余弦衰减\n\n"
            "约束保证: 宽度不变, 面积不减, 拓扑不变, UV保持。"
        ),
        "en": (
            "Hair Card Auto-Smooth - Instructions:\n\n"
            "--- Mesh Combine ---\n"
            "1. Select one or more group nodes\n"
            "2. Click [Merge Selected Groups] to combine all polygon meshes\n"
            "   inside each group into a single object named after the group\n"
            "   (UVs merged, pivot centered)\n\n"
            "--- Smoothing ---\n"
            "1. Select a hair card mesh (1-2 face wide quad-strip ribbon)\n"
            "2. Click [Start Edit] to activate the tool (auto-analyzes selection)\n"
            "3. Adjust parameters:\n"
            "   - Edge Flow Iterations (1-10): runs polyEditEdgeFlow on cross-section edges\n"
            "   - Curvature Uniformity (0-1): 0=edge flow only, 1=max equalization\n"
            "   - Preserve Root Bend: lock first & last 2 cross-sections\n"
            "4. Drag sliders to preview results in viewport\n"
            "5. Click [Reset] to restore original shape\n"
            "6. Click [End Edit] when done\n\n"
            "--- Volume Trim (DOUBLE_FACE only) ---\n"
            "7. Adjust Normal Offset (-6~6): positive=inflate, negative=deflate\n"
            "8. Adjust Falloff Range (0~1): 0=center only, 1=full-length cosine ease\n\n"
            "Guarantees: width preserved, area non-decreasing, topology unchanged, UVs maintained."
        )
    },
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
    """Get current language code."""
    return _LANG


def _set_lang(lang):
    """Set language and persist to Maya optionVar."""
    global _LANG
    _LANG = lang
    if MAYA_AVAILABLE:
        try:
            cmds.optionVar(sv=("hcas_lang", lang))
        except Exception:
            pass


def _load_lang():
    """Load language preference from Maya optionVar."""
    global _LANG
    if MAYA_AVAILABLE:
        try:
            if cmds.optionVar(exists="hcas_lang"):
                _LANG = cmds.optionVar(q="hcas_lang")
        except Exception:
            pass


# Load language on import
_load_lang()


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
            raise ValueError(_t_fmt("not_ribbon_mesh", width))


class CurvatureOptimizer:
    """Curvature-gradient-driven hair card optimization.

    Replaces the old TopologySmoother. Operates on vertex positions only -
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
        self.original_kappa = {}     # chain_name -> list of curvature values
        self.current_kappa = {}

        # State for preview/undo
        self.original_positions = None  # Backup of all vertex positions
        self._vtx_pos = None            # Current working positions (MPoint list)
        self.optimized_positions = None # Result positions (not yet committed)
        self.original_areas = []        # Per-face original areas
        self.original_bbox = None       # AABB before optimization
        self._all_faces = []            # Stored face vertex lists

        # Parameters (hybrid edge-flow + curvature guard)
        self.strength = 0.0        # Phase 2 displacement strength (0 = no change)
        self.sensitivity = 0.02    # Phase 2 curvature gradient convergence threshold
        self.lock_root = True

        # Vertex adjacency (built once by _build_vertex_adjacency)
        self._vtx_neighbors = []   # list of list of neighbor vertex indices
        self._vtx_faces = []       # list of list of incident face indices
        self._vtx_is_boundary = [] # bool per vertex: on mesh boundary?
        self._vtx_pair_to_edge = None  # (v0,v1) → edge_id, built on first use

    # ----------------------------------------------------------
    # Phase 0: Topology Classification
    # ----------------------------------------------------------

    def classify_topology(self):
        """Topology-based strip classification via face adjacency (no PCA dependency).

        Walks the quad-strip face-by-face via shared-edge adjacency to extract
        ordered cross-sections.  Handles both:
          - SINGLE_FACE: 1 face wide, degree histogram [1:2, 2:N-2]
          - DOUBLE_FACE: 2 faces wide, degree histogram [2:4, 3:2N-4]
        """
        # — Build face adjacency via shared vertices —
        face_iter = om.MItMeshPolygon(self.mesh_fn.object())
        faces = []
        while not face_iter.isDone():
            faces.append(list(face_iter.getVertices()))
            face_iter.next()

        if len(faces) < 2:
            raise ValueError(_t("too_short"))

        face_adj = {i: [] for i in range(len(faces))}
        for i, fi in enumerate(faces):
            si = set(fi)
            for j in range(i + 1, len(faces)):
                sj = set(faces[j])
                if len(si & sj) == 2:
                    face_adj[i].append(j)
                    face_adj[j].append(i)

        # Classify strip type from degree distribution
        degrees = {i: len(nbrs) for i, nbrs in face_adj.items()}
        deg_counts = {}
        for d in degrees.values():
            deg_counts[d] = deg_counts.get(d, 0) + 1
        deg1 = deg_counts.get(1, 0)
        deg2 = deg_counts.get(2, 0)
        deg3 = deg_counts.get(3, 0)

        # — SINGLE_FACE: 2 ends (degree 1), interior faces degree 2 —
        if deg1 == 2 and deg2 == len(faces) - 2 and deg3 == 0:
            cross_sections = self._walk_single_face(faces, face_adj, degrees)

        # — DOUBLE_FACE: 4 corners (degree 2), edge faces degree 3 —
        elif deg2 == 4 and deg3 == len(faces) - 4 and deg1 == 0:
            cross_sections = self._walk_double_face(faces, face_adj, degrees)

        else:
            raise ValueError(
                _t_fmt("not_ribbon_mesh",
                       "face-degree histogram: {} ({} faces total)".format(
                           sorted(deg_counts.items()), len(faces)))
            )

        # — Validate and classify —
        widths = set(len(cs) for cs in cross_sections)
        if len(widths) != 1:
            raise ValueError(
                _t_fmt("not_ribbon_mesh",
                       "inconsistent cross-section widths: {}".format(widths))
            )
        width = widths.pop()
        if width not in (2, 3):
            raise ValueError(
                _t_fmt("not_ribbon_mesh",
                       "unexpected section width {} (expected 2 or 3)".format(width))
            )
        if len(cross_sections) < 4:
            raise ValueError(_t("too_short"))

        self.cross_sections = cross_sections

        # Sort vertices within each section by cross-axis projection
        for i in range(len(cross_sections)):
            sorted_cs = sorted(
                cross_sections[i], key=lambda v: self._project_onto_cross(v)
            )
            cross_sections[i] = tuple(sorted_cs)

        # Build left/right(/center) chains
        self.left_chain = [cs[0] for cs in cross_sections]
        self.right_chain = [cs[-1] for cs in cross_sections]
        if width == 3:
            self.center_chain = [cs[1] for cs in cross_sections]
        else:
            self.center_chain = []

        self.card_type = CardType.SINGLE_FACE if width == 2 else CardType.DOUBLE_FACE
        return self.card_type

    def _walk_single_face(self, faces, face_adj, degrees):
        """Extract cross-sections from a 1-face-wide ribbon (SINGLE_FACE).

        The face adjacency graph is a simple path: 2 end faces (degree 1)
        connected by interior faces (degree 2).  Walk end-to-end and
        extract 2-vertex cross-sections.
        """
        ends = [i for i, d in degrees.items() if d == 1]
        ordered_faces = []
        current = ends[0]
        prev = None
        while current is not None:
            ordered_faces.append(current)
            next_f = None
            for n in face_adj[current]:
                if n != prev:
                    next_f = n
                    break
            prev = current
            current = next_f

        if len(ordered_faces) < 2:
            raise ValueError(_t("too_short"))

        cross_sections = []
        for idx, fi in enumerate(ordered_faces):
            fi_set = set(faces[fi])
            if idx == 0:
                next_set = set(faces[ordered_faces[1]])
                shared = fi_set & next_set
                if len(shared) != 2:
                    raise ValueError(_t_fmt("not_ribbon_mesh", "non-quad shared edge"))
                cross_sections.append(tuple(sorted(fi_set - shared)))
                cross_sections.append(tuple(sorted(shared)))
            else:
                prev_set = set(faces[ordered_faces[idx - 1]])
                new_verts = fi_set - prev_set
                cross_sections.append(tuple(sorted(new_verts)))
        return cross_sections

    def _walk_double_face(self, faces, face_adj, degrees):
        """Extract cross-sections from a 2-face-wide ribbon (DOUBLE_FACE).

        The face adjacency graph is a 2×N grid: 4 corner faces (degree 2)
        connected by edge faces (degree 3).  Each "row" is a pair of
        adjacent faces sharing a centre edge; rows are connected vertically.

        Walk row by row, extracting 3-vertex cross-sections.
        """
        # Pick a start corner and its row-mate (the other corner at same end)
        corners = [i for i, d in degrees.items() if d == 2]
        start = corners[0]
        row_mate = None
        for n in face_adj[start]:
            if degrees[n] == 2:
                row_mate = n
                break
        if row_mate is None:
            raise ValueError(_t_fmt("not_ribbon_mesh", "cannot find DOUBLE_FACE row-mate"))

        # Walk row by row via breadth traversal
        ordered_rows = []  # list of (left_face, right_face)
        current_left = start
        current_right = row_mate
        visited = set()

        while current_left is not None and current_right is not None:
            ordered_rows.append((current_left, current_right))
            visited.add(current_left)
            visited.add(current_right)

            # Find next row: unvisited neighbour of current_left
            next_left = None
            for n in face_adj[current_left]:
                if n not in visited:
                    next_left = n
                    break
            next_right = None
            if next_left is not None:
                for n in face_adj[current_right]:
                    if n not in visited and n in face_adj[next_left]:
                        next_right = n
                        break
                if next_right is None:
                    # Fallback: any unvisited neighbor of current_right
                    # that isn't next_left but shares a face edge
                    for n in face_adj[current_right]:
                        if n not in visited:
                            next_right = n
                            break
            current_left = next_left
            current_right = next_right

        if len(ordered_rows) < 2:
            raise ValueError(_t("too_short"))

        # Extract cross-sections from ordered rows
        cross_sections = []
        for idx, (left_fi, right_fi) in enumerate(ordered_rows):
            row_verts = set(faces[left_fi]) | set(faces[right_fi])  # 6 vertices
            if idx == 0:
                # First row: split into section 0 and section 1
                next_row_verts = set()
                if len(ordered_rows) > 1:
                    nl, nr = ordered_rows[1]
                    next_row_verts = set(faces[nl]) | set(faces[nr])
                # Section 0 = vertices NOT shared with next row
                section0 = row_verts - next_row_verts
                cross_sections.append(tuple(sorted(section0)))
                # Section 1 = vertices shared with next row (if any)
                shared = row_verts & next_row_verts
                if shared:
                    cross_sections.append(tuple(sorted(shared)))
            else:
                prev_row_verts = (set(faces[ordered_rows[idx - 1][0]])
                                  | set(faces[ordered_rows[idx - 1][1]]))
                new_verts = row_verts - prev_row_verts
                cross_sections.append(tuple(sorted(new_verts)))
        return cross_sections

    def _walk_longitudinal_chains(self, graph):
        """Walk longitudinal edge graph to extract vertex chains.

        Each chain = ordered list of vertex indices from root to tip.
        """
        starts = [v for v, neighbors in graph.items() if len(neighbors) == 1]

        if len(starts) < 2:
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
                next_v = None
                for n in neighbors:
                    if n != prev and n not in visited_global:
                        next_v = n
                        break
                prev = current
                current = next_v
            if len(chain) >= 2:
                chains.append(chain)

        # Validate that all graph vertices were visited
        if len(visited_global) != len(graph):
            missing = len(graph) - len(visited_global)
            raise ValueError(
                "Incomplete chain walk: {} of {} vertices visited. "
                "{} unvisited vertices — possible non-manifold topology or "
                "unclassified edges at kinks.".format(
                    len(visited_global), len(graph), missing
                )
            )

        return chains

    def _project_onto_cross(self, vertex_idx):
        """Project a vertex onto the cross_axis for left-to-right ordering."""
        if not MAYA_AVAILABLE:
            return 0.0
        point = self.mesh_fn.getPoint(vertex_idx, om.MSpace.kObject)
        return (point.x * self.cross_axis.x +
                point.y * self.cross_axis.y +
                point.z * self.cross_axis.z)

    # ----------------------------------------------------------
    # Phase 1: Curvature Sampling
    # ----------------------------------------------------------

    def sample_curvature(self):
        """Sample discrete curvature along each longitudinal chain.

        Curvature at vertex i = angle between edge (i-1->i) and (i->i+1)
        divided by average segment length.

        Stores results in self.original_kappa and self.current_kappa.
        Always includes a synthetic "center" chain from cross-section midpoints.
        """
        # Vertex chain curvature
        for chain, name in [(self.left_chain, "left"), (self.right_chain, "right")]:
            self.original_kappa[name] = self._sample_chain_curvature(chain)

        # Synthetic center chain from cross-section midpoints
        if self.cross_sections and self._vtx_pos:
            midpoints = []
            for cs in self.cross_sections:
                sx = sy = sz = 0.0
                for v_idx in cs:
                    p = self._vtx_pos[v_idx]
                    if MAYA_AVAILABLE:
                        sx += p.x; sy += p.y; sz += p.z
                    else:
                        sx += p[0]; sy += p[1]; sz += p[2]
                n = len(cs)
                midpoints.append((sx / n, sy / n, sz / n))
            self.original_kappa["center"] = self._sample_point_chain_curvature(midpoints)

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

        # Get vertex positions from working copy (_vtx_pos), not stale mesh
        if self._vtx_pos is not None:
            points = []
            for v in chain:
                p = self._vtx_pos[v]
                if MAYA_AVAILABLE:
                    points.append(om.MPoint(p))
                else:
                    points.append(tuple(p))
        elif MAYA_AVAILABLE:
            points = [self.mesh_fn.getPoint(v, om.MSpace.kObject) for v in chain]
        else:
            points = chain  # Fallback: chain entries are (x,y,z) tuples

        # Edge vectors
        edges = []
        for i in range(len(points) - 1):
            p0, p1 = points[i], points[i + 1]
            if MAYA_AVAILABLE:
                e = om.MVector(p1 - p0)
            else:
                e = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
            edges.append(e)

        # Edge lengths
        if MAYA_AVAILABLE:
            lengths = [e.length() for e in edges]
        else:
            lengths = [math.sqrt(e[0]**2 + e[1]**2 + e[2]**2) for e in edges]

        # Curvature at each interior vertex, normalized by LOCAL segment average
        # (matches _center_curvature_at formula: kappa = angle / ((l0+l1)/2)).
        kappa = []
        for i in range(len(edges) - 1):
            e0, e1 = edges[i], edges[i + 1]
            if MAYA_AVAILABLE:
                len0, len1 = e0.length(), e1.length()
            else:
                len0 = math.sqrt(e0[0]**2 + e0[1]**2 + e0[2]**2)
                len1 = math.sqrt(e1[0]**2 + e1[1]**2 + e1[2]**2)

            local_avg = (len0 + len1) * 0.5
            if local_avg < 1e-12:
                kappa.append(0.0)
                continue

            if MAYA_AVAILABLE:
                cos_angle = max(-1.0, min(1.0, (e0 * e1) / (len0 * len1)))
            else:
                dot = e0[0]*e1[0] + e0[1]*e1[1] + e0[2]*e1[2]
                cos_angle = max(-1.0, min(1.0, dot / (len0 * len1)))

            angle = math.acos(cos_angle)
            kappa.append(angle / local_avg)

        return kappa

    def _sample_point_chain_curvature(self, points):
        """Compute discrete curvature from a list of point positions.

        Args:
            points: list of (x, y, z) tuples in root-to-tip order

        Returns:
            list of curvature values, length = len(points) - 2
        """
        if len(points) < 3:
            return []

        # Edge vectors
        edges = []
        for i in range(len(points) - 1):
            p0, p1 = points[i], points[i + 1]
            edges.append((p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]))

        # Edge lengths
        lengths = [math.sqrt(e[0]**2 + e[1]**2 + e[2]**2) for e in edges]

        # Curvature at each interior point, normalized by LOCAL segment average.
        kappa = []
        for i in range(len(edges) - 1):
            e0, e1 = edges[i], edges[i + 1]
            len0 = lengths[i]
            len1 = lengths[i + 1]
            local_avg = (len0 + len1) * 0.5
            if local_avg < 1e-12:
                kappa.append(0.0)
                continue
            dot = e0[0]*e1[0] + e0[1]*e1[1] + e0[2]*e1[2]
            cos_angle = max(-1.0, min(1.0, dot / (len0 * len1)))
            angle = math.acos(cos_angle)
            kappa.append(angle / local_avg)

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
                    # kappa[i] corresponds to chain vertex i+1 -> cross-section i+1
                    cs_idx = i + 1
                    if cs_idx >= lock_sections:
                        marked.add(cs_idx)

        # Expand: also mark adjacent sections for smooth transition.
        # Clamp to [lock_sections, len(cross_sections)-2] so kappa_idx stays valid
        # (kappa has len(cross_sections)-2 entries; kappa_idx = cs_idx - 1, max valid = len-2)
        max_cs = len(self.cross_sections) - 2
        expanded = set(marked)
        for idx in marked:
            if idx - 1 >= lock_sections:
                expanded.add(idx - 1)
            if idx + 1 <= max_cs:
                expanded.add(idx + 1)

        return expanded

    # ----------------------------------------------------------
    # Phase 3: Iterative Smoothing
    # ----------------------------------------------------------

    def _compute_target_curvature(self, kappa, i):
        """1:2:1 Gaussian-weighted target curvature at interior index i."""
        if i <= 0 or i >= len(kappa) - 1:
            return kappa[i]
        return (kappa[i - 1] + 2.0 * kappa[i] + kappa[i + 1]) / 4.0

    def _get_cross_section_center(self, cs_idx):
        """Get the center point of cross-section cs_idx from working positions.

        SINGLE_FACE: average of all vertices (left+right midpoint).
        DOUBLE_FACE: center vertex directly — Phase 1 edge flow has already
                     moved it to a reasonable position; averaging would dilute
                     the true center curvature signal.
        """
        cs = self.cross_sections[cs_idx]

        if self.card_type == CardType.DOUBLE_FACE and self.center_chain:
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

    def _center_curvature_at(self, cs_idx):
        """Get curvature at center-chain position cs_idx.

        Curvature is only defined for interior centers (1 ≤ cs_idx ≤ N-2).
        Returns 0.0 for endpoints.
        """
        kappa = self.current_kappa.get("center", [])
        ki = cs_idx - 1  # kappa[0] ↔ curvature at center[1]
        if ki < 0 or ki >= len(kappa):
            return 0.0
        return kappa[ki]

    def _update_all_chain_curvature(self):
        """Recompute curvature for ALL available chains from current _vtx_pos.

        Updates current_kappa["left"], ["center"], ["right"].
        Call after each Jacobi iteration for accurate multi-chain convergence.
        """
        # Left / right vertex chains
        for chain, name in [(self.left_chain, "left"), (self.right_chain, "right")]:
            if chain and len(chain) >= 3:
                self.current_kappa[name] = self._sample_chain_curvature(chain)

        # Center chain: midpoints for SINGLE_FACE, center vertices for DOUBLE_FACE
        if self.cross_sections and self._vtx_pos:
            midpoints = []
            for cs in self.cross_sections:
                sx = sy = sz = 0.0
                for v_idx in cs:
                    p = self._vtx_pos[v_idx]
                    if MAYA_AVAILABLE:
                        sx += p.x; sy += p.y; sz += p.z
                    else:
                        sx += p[0]; sy += p[1]; sz += p[2]
                n = len(cs)
                midpoints.append((sx / n, sy / n, sz / n))
            self.current_kappa["center"] = self._sample_point_chain_curvature(midpoints)

    def _get_chain_centers(self, chain_name, num_sections):
        """Return a list of MVector center positions for one chain over all sections.

        Args:
            chain_name: "left", "center", or "right"
            num_sections: total number of cross-sections

        Returns:
            list of MVector (Maya) or (x,y,z) tuples, length = num_sections,
            or empty list if the chain doesn't exist for this card type.
        """
        if chain_name == "left":
            chain = self.left_chain
        elif chain_name == "right":
            chain = self.right_chain
        elif chain_name == "center":
            if self.center_chain:
                chain = self.center_chain
            else:
                # SINGLE_FACE: center = midpoint of left+right
                centers = []
                for i in range(num_sections):
                    lv = self._vtx_pos[self.left_chain[i]]
                    rv = self._vtx_pos[self.right_chain[i]]
                    if MAYA_AVAILABLE:
                        centers.append(om.MVector(
                            (lv.x + rv.x) * 0.5,
                            (lv.y + rv.y) * 0.5,
                            (lv.z + rv.z) * 0.5,
                        ))
                    else:
                        centers.append((
                            (lv[0] + rv[0]) * 0.5,
                            (lv[1] + rv[1]) * 0.5,
                            (lv[2] + rv[2]) * 0.5,
                        ))
                return centers
        else:
            return []

        if not chain or len(chain) != num_sections:
            return []

        result = []
        for v_idx in chain:
            p = self._vtx_pos[v_idx]
            if MAYA_AVAILABLE:
                result.append(om.MVector(p.x, p.y, p.z))
            else:
                result.append((p.x, p.y, p.z) if hasattr(p, 'x') else p)
        return result

    def _compute_displacement(self, kappa, i, cs_idx):
        """Compute vertex displacement vector for cross-section cs_idx.

        Uses LOCAL tangent direction (not global flow_axis) for minimal area distortion.
        """
        if i < 0 or i >= len(kappa):
            return om.MVector(0, 0, 0) if MAYA_AVAILABLE else (0.0, 0.0, 0.0)

        target_kappa = self._compute_target_curvature(kappa, i)
        delta_theta = target_kappa - kappa[i]

        # Average segment length from center positions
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

        # Empirically calibrated: d ≈ 4 × strength × Δκ × L achieves ~0.1
        # gradient reduction per iteration on typical hair-card geometry.
        delta_d = self.strength * delta_theta * seg_len * 4.0

        # Clamp displacement to prevent extreme moves
        max_disp = seg_len * 0.8
        delta_d = max(-max_disp, min(max_disp, delta_d))

        # Curvature-normal direction (perpendicular to chain, in osculating plane).
        # Moving along the tangent does NOT change curvature; moving along the
        # bisector of the incident edges is the most efficient way to change it.
        if cs_idx > 0 and cs_idx < len(self.cross_sections) - 1:
            c_curr = self._get_cross_section_center(cs_idx)
            c_prev = self._get_cross_section_center(cs_idx - 1)
            c_next = self._get_cross_section_center(cs_idx + 1)
            if MAYA_AVAILABLE:
                v_prev = c_prev - c_curr
                v_next = c_next - c_curr
                plen, nlen = v_prev.length(), v_next.length()
                if plen > 1e-12 and nlen > 1e-12:
                    bisector = (v_prev / plen) + (v_next / nlen)
                    b_len = bisector.length()
                    if b_len > 1e-12:
                        bisector = bisector / b_len
                    else:
                        bisector = self.normal_axis
                else:
                    bisector = self.normal_axis
            else:
                dxp, dyp, dzp = c_prev[0] - c_curr[0], c_prev[1] - c_curr[1], c_prev[2] - c_curr[2]
                dxn, dyn, dzn = c_next[0] - c_curr[0], c_next[1] - c_curr[1], c_next[2] - c_curr[2]
                plen = math.sqrt(dxp**2 + dyp**2 + dzp**2)
                nlen = math.sqrt(dxn**2 + dyn**2 + dzn**2)
                if plen > 1e-12 and nlen > 1e-12:
                    bx = dxp / plen + dxn / nlen
                    by = dyp / plen + dyn / nlen
                    bz = dzp / plen + dzn / nlen
                    blen = math.sqrt(bx**2 + by**2 + bz**2)
                    if blen > 1e-12:
                        bisector = (bx / blen, by / blen, bz / blen)
                    else:
                        bisector = (0.0, 1.0, 0.0)
                else:
                    bisector = (0.0, 1.0, 0.0)

            # delta_theta > 0: need MORE curvature → move toward inside of curve
            # delta_theta < 0: need LESS curvature → move toward outside of curve
            # bisector points toward the INSIDE of the curve
            if delta_theta >= 0:
                direction = bisector
            else:
                if MAYA_AVAILABLE:
                    direction = -bisector
                else:
                    direction = (-bisector[0], -bisector[1], -bisector[2])
        elif MAYA_AVAILABLE:
            direction = self.normal_axis
        else:
            direction = (0.0, 1.0, 0.0)

        if MAYA_AVAILABLE:
            return direction * delta_d
        else:
            return (direction[0] * delta_d, direction[1] * delta_d, direction[2] * delta_d)

    def _get_adjacent_faces(self, cs_idx):
        """Get face indices adjacent to cross-section cs_idx."""
        cs = self.cross_sections[cs_idx]
        if self.card_type == CardType.SINGLE_FACE:
            left_idx, right_idx = cs
            vertices_in_cs = {left_idx, right_idx}
        else:
            left_idx, center_idx, right_idx = cs
            vertices_in_cs = {left_idx, center_idx, right_idx}

        adj_faces = []
        for adj_cs in [cs_idx - 1, cs_idx + 1]:
            if adj_cs < 0 or adj_cs >= len(self.cross_sections):
                continue
            adj_cs_verts = set(self.cross_sections[adj_cs])
            num_faces = self.mesh_fn.numPolygons if MAYA_AVAILABLE else len(self._all_faces)
            for face_idx in range(num_faces):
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
            face_verts = self.mesh_fn.getPolygonVertices(face_idx)
            points = [self._vtx_pos[v] for v in face_verts]
        else:
            face_verts = self._all_faces[face_idx]
            points = [self._vtx_pos[v] for v in face_verts]

        n = len(points)
        if n < 3:
            return 0.0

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

    def _compute_per_face_normal(self, face_verts):
        """Compute the face normal from the first 3 vertices of a face."""
        if MAYA_AVAILABLE:
            p0 = self._vtx_pos[face_verts[0]]
            p1 = self._vtx_pos[face_verts[1]]
            p2 = self._vtx_pos[face_verts[2]]
            u = om.MVector(p1 - p0)
            v = om.MVector(p2 - p0)
            n = (u ^ v)
            n_len = n.length()
            if n_len > 1e-12:
                return n / n_len
            return self.normal_axis
        else:
            a = self._vtx_pos[face_verts[0]]
            b = self._vtx_pos[face_verts[1]]
            c = self._vtx_pos[face_verts[2]]
            ux = b[0] - a[0]; uy = b[1] - a[1]; uz = b[2] - a[2]
            vx = c[0] - a[0]; vy = c[1] - a[1]; vz = c[2] - a[2]
            nx = uy * vz - uz * vy
            ny = uz * vx - ux * vz
            nz = ux * vy - uy * vx
            n_len = math.sqrt(nx**2 + ny**2 + nz**2)
            if n_len > 1e-12:
                return (nx / n_len, ny / n_len, nz / n_len)
            return (0.0, 0.0, 1.0)

    def _area_compensate(self, cs_idx):
        """Apply normal-direction compensation if faces adjacent to cs_idx lost area.

        Pushes the cross-section vertices along each face's local surface normal
        to recover face area without changing cross-section width.
        """
        adj_faces = self._get_adjacent_faces(cs_idx)
        cs = self.cross_sections[cs_idx]

        for face_idx in adj_faces:
            new_area = self._face_area(face_idx)
            orig_area = self.original_areas[face_idx]
            if new_area < orig_area - 1e-10:
                deficit = orig_area - new_area

                # Get face vertices from cached _all_faces to avoid extra API calls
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

                # Compute per-face normal (not global PCA axis)
                face_normal = self._compute_per_face_normal(face_verts)

                # Push only the cross-section vertices (in the face) along per-face normal
                cs_set = set(cs)
                for v_idx in (set(face_verts) & cs_set):
                    if MAYA_AVAILABLE:
                        self._vtx_pos[v_idx] += face_normal * offset
                    else:
                        p = self._vtx_pos[v_idx]
                        self._vtx_pos[v_idx] = (
                            p[0] + offset * face_normal[0],
                            p[1] + offset * face_normal[1],
                            p[2] + offset * face_normal[2],
                        )

    def _check_convergence(self):
        """Check if all curvature gradients are below sensitivity threshold."""
        max_grad = 0.0
        for name, kappa in self.current_kappa.items():
            for i in range(1, len(kappa)):
                grad = abs(kappa[i] - kappa[i - 1])
                max_grad = max(max_grad, grad)
        return max_grad < self.sensitivity

    # ----------------------------------------------------------
    # Vertex Adjacency (for Catmull-Clark subdivision smoothing)
    # ----------------------------------------------------------

    def _build_vertex_adjacency(self):
        """Precompute 1-ring vertex neighbourhood for Catmull-Clark smoothing.

        Populates:
            _vtx_neighbors[v]: list of vertex indices sharing an edge with v
            _vtx_faces[v]: list of face indices containing v
            _vtx_is_boundary[v]: True if vertex is on the mesh boundary
                                 (#faces < #edges — fewer incident faces than edges)

        Called once per optimize() invocation (idempotent — rebuilds each time).
        """
        num_verts = self.mesh_fn.numVertices
        self._vtx_neighbors = [[] for _ in range(num_verts)]
        self._vtx_faces = [[] for _ in range(num_verts)]
        self._vtx_is_boundary = [False] * num_verts

        # Edge-based neighbour collection
        edge_iter = om.MItMeshEdge(self.mesh_fn.object())
        while not edge_iter.isDone():
            v0 = edge_iter.vertexId(0)
            v1 = edge_iter.vertexId(1)
            self._vtx_neighbors[v0].append(v1)
            self._vtx_neighbors[v1].append(v0)
            edge_iter.next()

        # Face-based collection
        face_iter = om.MItMeshPolygon(self.mesh_fn.object())
        while not face_iter.isDone():
            f_idx = face_iter.index()
            verts = list(face_iter.getVertices())
            for v_idx in verts:
                self._vtx_faces[v_idx].append(f_idx)
            face_iter.next()

        # Boundary detection: a vertex is on a boundary if it has fewer
        # incident faces than incident edges (open mesh edge).
        for v in range(num_verts):
            n_edges = len(self._vtx_neighbors[v])
            n_faces = len(self._vtx_faces[v])
            self._vtx_is_boundary[v] = (n_faces < n_edges)

    def _catmull_clark_vertex_target(self, v_idx, positions):
        """Compute the Catmull-Clark subdivision target for a single vertex.

        Uses the standard vertex-point rule:
            v' = (n-3)/n·v  +  2/n²·Σ(edge_midpoints)  +  1/n²·Σ(face_centroids)

        For boundary vertices, uses cubic B-spline boundary rule:
            v' = ⅛·b₀  +  ¾·v  +  ⅛·b₁

        where b₀,b₁ are the adjacent boundary vertices.

        Args:
            v_idx: vertex index
            positions: list of MPoint (Maya) or (x,y,z) tuples (no-Maya)

        Returns:
            MVector (Maya) or (x,y,z) tuple — the Catmull-Clark target position
        """
        n = len(self._vtx_neighbors[v_idx])
        if n == 0:
            if MAYA_AVAILABLE:
                return om.MVector(positions[v_idx])
            return positions[v_idx]

        if self._vtx_is_boundary[v_idx]:
            # ── Boundary vertex: cubic B-spline along the boundary curve ──
            boundary_nbs = [
                nb for nb in self._vtx_neighbors[v_idx]
                if self._vtx_is_boundary[nb]
            ]
            if len(boundary_nbs) >= 2:
                if MAYA_AVAILABLE:
                    v = om.MVector(positions[v_idx])
                    b0 = om.MVector(positions[boundary_nbs[0]])
                    b1 = om.MVector(positions[boundary_nbs[1]])
                    return b0 * 0.125 + v * 0.75 + b1 * 0.125
                else:
                    v = positions[v_idx]
                    b0 = positions[boundary_nbs[0]]
                    b1 = positions[boundary_nbs[1]]
                    return (
                        b0[0] * 0.125 + v[0] * 0.75 + b1[0] * 0.125,
                        b0[1] * 0.125 + v[1] * 0.75 + b1[1] * 0.125,
                        b0[2] * 0.125 + v[2] * 0.75 + b1[2] * 0.125,
                    )
            # Corner or isolated — keep original
            if MAYA_AVAILABLE:
                return om.MVector(positions[v_idx])
            return positions[v_idx]

        # ── Internal vertex: full Catmull-Clark vertex-point rule ──
        if MAYA_AVAILABLE:
            v = om.MVector(positions[v_idx])
            # Sum of edge midpoints = ½·(n·v + Σ neighbours)
            nb_sum = om.MVector(0, 0, 0)
            for nb in self._vtx_neighbors[v_idx]:
                nb_sum += om.MVector(positions[nb])
            edge_mids_sum = (v * n + nb_sum) * 0.5

            # Sum of face centroids
            face_cent_sum = om.MVector(0, 0, 0)
            for f_idx in self._vtx_faces[v_idx]:
                fv_indices = self._all_faces[f_idx]
                fc = om.MVector(0, 0, 0)
                for fv in fv_indices:
                    fc += om.MVector(positions[fv])
                fc /= len(fv_indices)
                face_cent_sum += fc

            # Catmull-Clark vertex-point rule
            target = (
                v * ((n - 3.0) / n)
                + edge_mids_sum * (2.0 / (n * n))
                + face_cent_sum * (1.0 / (n * n))
            )
            return target
        else:
            v = positions[v_idx]
            # Sum of edge midpoints
            em_sx = em_sy = em_sz = 0.0
            for nb in self._vtx_neighbors[v_idx]:
                nb_p = positions[nb]
                em_sx += nb_p[0]; em_sy += nb_p[1]; em_sz += nb_p[2]
            edge_mids_sum = (
                (v[0] * n + em_sx) * 0.5,
                (v[1] * n + em_sy) * 0.5,
                (v[2] * n + em_sz) * 0.5,
            )

            # Sum of face centroids
            fc_sx = fc_sy = fc_sz = 0.0
            for f_idx in self._vtx_faces[v_idx]:
                fv_indices = self._all_faces[f_idx]
                fx = fy = fz = 0.0
                for fv in fv_indices:
                    p = positions[fv]
                    fx += p[0]; fy += p[1]; fz += p[2]
                nfv = len(fv_indices)
                fc_sx += fx / nfv; fc_sy += fy / nfv; fc_sz += fz / nfv
            face_cent_sum = (fc_sx, fc_sy, fc_sz)

            w_v = (n - 3.0) / n
            w_e = 2.0 / (n * n)
            w_f = 1.0 / (n * n)
            target = (
                v[0] * w_v + edge_mids_sum[0] * w_e + face_cent_sum[0] * w_f,
                v[1] * w_v + edge_mids_sum[1] * w_e + face_cent_sum[1] * w_f,
                v[2] * w_v + edge_mids_sum[2] * w_e + face_cent_sum[2] * w_f,
            )
            return target

    # ----------------------------------------------------------
    # Main Optimization Entry Point
    # ----------------------------------------------------------

    def optimize(self, strength=None, sensitivity=None, lock_root=None,
                 phase1_iterations=None):
        """Hybrid two-phase smoothing: edge flow (Phase 1) + curvature guard (Phase 2).

        Phase 1 applies polyEditEdgeFlow to each cross-section's transverse edges,
        repeating for N iterations to progressively smooth the edge distribution.

        Phase 2 runs curvature-gradient correction (≤3 Jacobi rounds) scaled by
        the strength parameter.

        Args:
            strength: Phase 2 curvature correction magnitude (0-1).
                      Default self.strength.
            sensitivity: curvature gradient convergence threshold.
                         Default self.sensitivity (0.02).
            lock_root: lock first & last cross-sections.
                       Default self.lock_root.
            phase1_iterations: number of full edge flow passes (1-10).
                               Default 3.

        Returns:
            dict: 'converged', 'phase1_sections', 'phase2_rounds',
                  'max_gradient', 'bbox_shrink', 'message'
        """
        if strength is not None:
            self.strength = float(strength)
        if sensitivity is not None:
            self.sensitivity = float(sensitivity)
        if lock_root is not None:
            self.lock_root = lock_root
        if phase1_iterations is not None:
            phase1_iterations = int(phase1_iterations)
        else:
            phase1_iterations = 3

        # Phase 0: Topology
        if self.card_type is None:
            self.classify_topology()

        num_sections = len(self.cross_sections)
        if num_sections < 3:
            return {
                "converged": True, "phase1_sections": 0, "phase2_rounds": 0,
                "max_gradient": 0.0, "bbox_shrink": None,
                "message": _t("already_uniform"),
            }

        self._backup_original_state()
        self.sample_curvature()

        # ── Phase 1: Cross-Section Edge Flow (N iterations) ──
        self.commit()  # write _vtx_pos to mesh for edge flow to operate on
        phase1_section_count = 0
        try:
            for p1_iter in range(phase1_iterations):
                count = self._run_edge_flow_pass()
                phase1_section_count += count
                if p1_iter < phase1_iterations - 1:
                    self._sync_from_mesh()
        except Exception as e:
            return {
                "converged": False, "phase1_sections": 0, "phase2_rounds": 0,
                "max_gradient": None, "bbox_shrink": None,
                "message": f"Phase 1 edge flow failed: {e}",
            }

        # Sync internal state from modified mesh
        self._sync_from_mesh()

        # ── Phase 2: Curvature Guard ──
        self.sample_curvature()
        phase2_rounds = 0
        if self.strength > 1e-10:
            converged = self._run_curvature_guard()
            phase2_rounds = 3 if not converged else 0
        else:
            converged = self._check_convergence()

        # Compute final max_gradient across ALL chains
        max_grad = 0.0
        for kappa in self.current_kappa.values():
            for j in range(1, len(kappa)):
                max_grad = max(max_grad, abs(kappa[j] - kappa[j - 1]))

        # Bounding-box shrinkage
        bbox_shrink = None
        if self.original_bbox and MAYA_AVAILABLE:
            min_pt = om.MPoint(self._vtx_pos[0])
            max_pt = om.MPoint(self._vtx_pos[0])
            for p in self._vtx_pos:
                if p.x < min_pt.x: min_pt.x = p.x
                if p.y < min_pt.y: min_pt.y = p.y
                if p.z < min_pt.z: min_pt.z = p.z
                if p.x > max_pt.x: max_pt.x = p.x
                if p.y > max_pt.y: max_pt.y = p.y
                if p.z > max_pt.z: max_pt.z = p.z
            orig_size = (self.original_bbox[1] - self.original_bbox[0]).length()
            new_size = (max_pt - min_pt).length()
            bbox_shrink = (orig_size - new_size) / orig_size if orig_size > 1e-12 else 0.0

        return {
            "converged": converged,
            "phase1_sections": phase1_section_count,
            "phase1_iterations": phase1_iterations,
            "phase2_rounds": phase2_rounds,
            "max_gradient": max_grad,
            "bbox_shrink": bbox_shrink,
            "message": _t("smoothing_complete"),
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
            num_verts = self.mesh_fn.numVertices
            vertex_array = om.MPointArray()
            for i in range(num_verts):
                p = self._vtx_pos[i]
                vertex_array.append(om.MPoint(p.x, p.y, p.z))
            self.mesh_fn.setPoints(vertex_array, om.MSpace.kObject)

            # Restore UVs (topology unchanged -> direct copy)
            if self.uv_manager:
                self.uv_manager.restore()

            return True
        except Exception:
            raise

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

        # Precompute weights per cross-section (cosine-ease falloff only,
        # NOT gated by lock_root — volume trim is independent of root lock)
        weights = [0.0] * N
        for i in range(N):
            d = abs(i - center_idx) / half_span
            if d >= 1.0:
                weights[i] = 0.0
            else:
                weights[i] = math.cos(d * math.pi / 2.0)

        # ---- Pass 1: compute raw per-vertex normals ----
        # Quad faces use diagonal cross product (p2-p0)^(p3-p1) — more stable
        # than picking 3 vertices when quads aren't perfectly planar.
        raw_normals = [None] * len(self.center_chain)
        for cs_idx, v_idx in enumerate(self.center_chain):
            if weights[cs_idx] < 1e-10:
                continue
            normal = om.MVector(0.0, 0.0, 0.0)
            face_indices = self._vtx_faces[v_idx] if v_idx < len(self._vtx_faces) else []
            if not face_indices:
                continue
            for f_idx in face_indices:
                fv = list(self.mesh_fn.getPolygonVertices(f_idx))
                if len(fv) < 3:
                    continue
                # Use first 3 vertices of each face for cross product
                # (same method for both quad and triangle — works for the
                #  near-planar faces in hair card topology)
                p0 = self._vtx_pos[fv[0]]
                p1 = self._vtx_pos[fv[1]]
                p2 = self._vtx_pos[fv[2]]
                v_a = om.MVector(p1.x - p0.x, p1.y - p0.y, p1.z - p0.z)
                v_b = om.MVector(p2.x - p0.x, p2.y - p0.y, p2.z - p0.z)
                fn = v_a ^ v_b
                fn_len = fn.length()
                if fn_len > 1e-12:
                    normal += fn / fn_len
            n_len = normal.length()
            if n_len > 1e-12:
                raw_normals[cs_idx] = normal / n_len

        # ---- Pass 2: smooth normals along center chain (3-tap) ----
        smoothed_normals = [None] * len(self.center_chain)
        for i in range(len(self.center_chain)):
            if raw_normals[i] is None:
                continue
            n_sum = om.MVector(raw_normals[i])
            count = 1
            if i > 0 and raw_normals[i - 1] is not None:
                n_sum += raw_normals[i - 1]
                count += 1
            if i < len(self.center_chain) - 1 and raw_normals[i + 1] is not None:
                n_sum += raw_normals[i + 1]
                count += 1
            l = n_sum.length()
            if l > 1e-12:
                smoothed_normals[i] = n_sum / l
            else:
                # Fallback to raw normal if smoothing cancelled
                smoothed_normals[i] = raw_normals[i]

        # ---- Pass 3: displace vertices ----
        num_displaced = 0
        max_disp = 0.0
        for cs_idx, v_idx in enumerate(self.center_chain):
            w = weights[cs_idx]
            normal = smoothed_normals[cs_idx]
            if w < 1e-10 or normal is None:
                continue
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

    def reset(self):
        """Restore original vertex positions."""
        if self.original_positions is None:
            return
        self._vtx_pos = [om.MPoint(p) if MAYA_AVAILABLE and hasattr(p, 'x') else p
                         for p in self.original_positions]
        # Reset curvature state if it exists (from older code paths)
        if hasattr(self, 'original_kappa') and self.original_kappa:
            self.current_kappa = {
                name: list(k) for name, k in self.original_kappa.items()
            }

    # ----------------------------------------------------------
    # Internal Helpers
    # ----------------------------------------------------------

    def _get_longitudinal_edge_strings(self, lock):
        """Get Maya edge selection strings for longitudinal edges from topology chains.

        Uses the vertex chains from classify_topology() (left_chain, right_chain,
        center_chain) — NOT PCA.  Each adjacent vertex pair along a chain is a
        longitudinal edge.  This is 100% reliable for ribbon-strip topology and
        independent of mesh curvature/orientation.

        Excludes edges that touch locked cross-section vertices (root/tip).

        Args:
            lock: number of cross-sections to lock at each end

        Returns:
            (list of "meshName.e[N]" strings, set of locked vertex indices)
        """
        if not MAYA_AVAILABLE:
            return [], set()

        # Collect longitudinal vertex pairs from topology chains
        chain_pairs = set()
        chains = [self.left_chain, self.right_chain]
        if self.center_chain:
            chains.append(self.center_chain)

        for chain in chains:
            for i in range(len(chain) - 1):
                a, b = chain[i], chain[i + 1]
                chain_pairs.add((min(a, b), max(a, b)))

        # Build set of locked vertices
        locked_verts = set()
        if lock > 0:
            for i in range(lock):
                locked_verts.update(self.cross_sections[i])
                locked_verts.update(self.cross_sections[-(i + 1)])

        # Get mesh name for edge selection strings
        dag = self.mesh_fn.getPath()
        mesh_name = dag.fullPathName()

        edge_strs = []
        edge_iter = om.MItMeshEdge(self.mesh_fn.object())
        while not edge_iter.isDone():
            ev0 = edge_iter.vertexId(0)
            ev1 = edge_iter.vertexId(1)
            key = (min(ev0, ev1), max(ev0, ev1))
            if key in chain_pairs:
                # Exclude edges that touch locked vertices
                if lock > 0:
                    if ev0 in locked_verts or ev1 in locked_verts:
                        edge_iter.next()
                        continue
                edge_strs.append(f"{mesh_name}.e[{edge_iter.index()}]")
            edge_iter.next()

        return edge_strs, locked_verts

    def _backup_original_state(self):
        """Save original vertex positions, face areas, and face topology.

        Only backs up on first call; subsequent calls are no-ops to prevent
        overwriting the true original state with already-modified mesh data.
        """
        if self.original_positions is not None:
            return  # Already backed up — preserve true original

        if MAYA_AVAILABLE:
            num_verts = self.mesh_fn.numVertices
            self.original_positions = [
                self.mesh_fn.getPoint(i, om.MSpace.kObject)
                for i in range(num_verts)
            ]
            self._vtx_pos = [om.MPoint(p) for p in self.original_positions]

            self.original_areas = []
            for fi in range(self.mesh_fn.numPolygons):
                self.original_areas.append(self._face_area(fi))

            self._all_faces = [
                list(self.mesh_fn.getPolygonVertices(fi))
                for fi in range(self.mesh_fn.numPolygons)
            ]
        else:
            self.original_positions = [tuple(p) if isinstance(p, (list, tuple)) else p
                                       for p in self._vtx_pos]
            self.original_areas = [self._face_area(fi) for fi in range(len(self._all_faces))]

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

    def _get_cross_section_edges(self, section_idx):
        """Get Maya edge name strings for the transverse edges of a cross-section.

        SINGLE_FACE: one edge between left and right vertices.
        DOUBLE_FACE: two edges — left→center and center→right.

        Builds a vertex-pair→edge-id lookup on first call (MFnMesh has no
        direct getEdgeId in Maya API 2.0).

        Args:
            section_idx: index into self.cross_sections

        Returns:
            list of Maya edge strings (e.g., ["pPlane1.e[5]"]), or empty list.
        """
        if not MAYA_AVAILABLE:
            return []
        cs = self.cross_sections[section_idx]
        dag = self.mesh_fn.getPath()
        mesh_name = dag.fullPathName()

        # Build vertex-pair → edge-id lookup on first call
        if self._vtx_pair_to_edge is None:
            self._vtx_pair_to_edge = {}
            edge_iter = om.MItMeshEdge(self.mesh_fn.object())
            while not edge_iter.isDone():
                v0 = edge_iter.vertexId(0)
                v1 = edge_iter.vertexId(1)
                eid = edge_iter.index()
                self._vtx_pair_to_edge[(v0, v1)] = eid
                self._vtx_pair_to_edge[(v1, v0)] = eid
                edge_iter.next()

        edge_names = []
        for i in range(len(cs) - 1):
            edge_id = self._vtx_pair_to_edge.get((cs[i], cs[i + 1]), -1)
            if edge_id >= 0:
                edge_names.append(f"{mesh_name}.e[{edge_id}]")
        return edge_names

    def _run_edge_flow_pass(self):
        """Phase 1: Apply polyEditEdgeFlow to each unlocked cross-section's
        transverse edges sequentially from root to tip.

        Cross-section edges across different sections are independent (they
        don't share vertices), so sequential processing is stable — each
        section provides a stable reference for the next.

        Returns:
            int: number of cross-sections processed.
        """
        if not MAYA_AVAILABLE:
            return 0
        lock = _ROOT_LOCK_COUNT if self.lock_root else 0
        num_sections = len(self.cross_sections)
        processed = 0
        total_edges = 0
        saved_sel = cmds.ls(selection=True)
        try:
            for cs_idx in range(lock, num_sections - lock):
                edges = self._get_cross_section_edges(cs_idx)
                if not edges:
                    continue
                cmds.select(edges, replace=True)
                cmds.polyEditEdgeFlow(adjustEdgeFlow=1)
                processed += 1
                total_edges += len(edges)
        finally:
            if saved_sel:
                cmds.select(saved_sel, replace=True)
            else:
                cmds.select(clear=True)
        return processed

    def _run_curvature_guard(self):
        """Phase 2: Curvature gradient safety net.

        If Phase 1 edge flow didn't fully converge the curvature profile,
        runs up to _GUARD_MAX_ROUNDS of Jacobi curvature-gradient correction.
        Uses the SAME displacement formula as the original v8 optimizer,
        but with a fixed small iteration cap.

        Returns:
            bool: True if curvature converged, False if still above sensitivity.
        """
        _GUARD_MAX_ROUNDS = 3
        lock = _ROOT_LOCK_COUNT if self.lock_root else 0
        num_sections = len(self.cross_sections)

        for _round_num in range(_GUARD_MAX_ROUNDS):
            # 1. Snapshot centers (Jacobi — pre-iteration positions)
            centers = [self._get_cross_section_center(i) for i in range(num_sections)]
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

            # 3. Compute per-section displacements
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

                # Displacement magnitude with clamp
                disp_mag = self.strength * abs(delta_kappa) * L_left * L_right * 0.5
                clamp_max = min(L_left, L_right) * 0.2
                disp_mag = min(disp_mag, clamp_max)

                # Bisector direction (toward chord = reduces curvature)
                if MAYA_AVAILABLE:
                    v_prev = centers[i - 1] - centers[i]
                    v_next = centers[i + 1] - centers[i]
                    plen = v_prev.length()
                    nlen = v_next.length()
                    if plen > 1e-12 and nlen > 1e-12:
                        bisector = (v_prev / plen) + (v_next / nlen)
                        b_len = bisector.length()
                        bisector = bisector / b_len if b_len > 1e-12 else self.normal_axis
                    else:
                        bisector = self.normal_axis
                    disp = bisector * disp_mag if delta_kappa >= 0 else bisector * (-disp_mag)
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
                    sign = 1.0 if delta_kappa >= 0 else -1.0
                    disp = (bx * disp_mag * sign, by * disp_mag * sign, bz * disp_mag * sign)

                section_disps[i] = disp
                max_disp = max(max_disp, disp_mag)

            # 4. Apply all displacements (Jacobi — simultaneous)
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
                        self._vtx_pos[v_idx] = (p[0] + d[0], p[1] + d[1], p[2] + d[2])

        return False

    def _recompute_curvature(self):
        """Recompute curvature from current _vtx_pos.

        Computes curvature for left/right vertex chains AND a synthetic
        center chain built from cross-section midpoints. The center chain
        curvature is the primary convergence metric since Catmull-Clark
        subdivision smoothing acts on cross-section centers.
        """
        # Edge chain curvature (diagnostic)
        for chain, name in [(self.left_chain, "left"), (self.right_chain, "right")]:
            self.current_kappa[name] = self._sample_chain_curvature(chain)

        # Synthetic center chain from cross-section midpoints
        if self.cross_sections and self._vtx_pos:
            midpoints = []
            for cs in self.cross_sections:
                sx = sy = sz = 0.0
                for v_idx in cs:
                    p = self._vtx_pos[v_idx]
                    if MAYA_AVAILABLE:
                        sx += p.x; sy += p.y; sz += p.z
                    else:
                        sx += p[0]; sy += p[1]; sz += p[2]
                n = len(cs)
                midpoints.append((sx / n, sy / n, sz / n))
            # _sample_chain_curvature needs vertex indices; sample midpoints directly
            self.current_kappa["center"] = self._sample_point_chain_curvature(midpoints)

    def _monitor_volume(self):
        """Check AABB shrinkage. Returns dict of axes with >5% shrink, or None."""
        if not MAYA_AVAILABLE or self.original_bbox is None:
            return None

        min_orig, max_orig = self.original_bbox
        shrink = {}
        axes = ["X", "Y", "Z"]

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


# ============================================================
# MESH FLOW ANALYZER (PCA-based)
# ============================================================

class MeshFlowAnalyzer:
    """PCA-based flow direction analysis for hair card meshes.

    Uses power iteration with deflation to compute the three principal axes
    from vertex positions. Hair cards are elongated, so eigenvalues are
    well-separated.

    Outputs:
        flow_axis (MVector)    -- longest axis (root -> tip)
        cross_axis (MVector)   -- second axis (width)
        normal_axis (MVector)  -- shortest axis (perpendicular)
        longitudinal_edges     -- edges aligned with flow_axis
        cross_edges            -- edges aligned with cross_axis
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
        """Compute principal axes via PCA on edge direction vectors.

        Edge-direction PCA directly finds the dominant edge orientation,
        which is far more reliable than vertex-position PCA for curved
        or arbitrarily rotated hair card strips.
        """
        edge_iter = om.MItMeshEdge(self.mesh_fn.object())
        edge_dirs = []
        while not edge_iter.isDone():
            p0 = self.mesh_fn.getPoint(edge_iter.vertexId(0), om.MSpace.kObject)
            p1 = self.mesh_fn.getPoint(edge_iter.vertexId(1), om.MSpace.kObject)
            d = om.MVector(p1 - p0)
            length = d.length()
            if length > 1e-12:
                edge_dirs.append(d / length)
            edge_iter.next()

        n = len(edge_dirs)
        if n < 3:
            raise ValueError("Mesh has fewer than 3 edges -- cannot compute PCA")

        # Build 3x3 covariance matrix from unit edge direction vectors
        # (centered at origin — directions are unit vectors through origin)
        cov = [[0.0] * 3 for _ in range(3)]
        for d in edge_dirs:
            cov[0][0] += d.x * d.x
            cov[0][1] += d.x * d.y
            cov[0][2] += d.x * d.z
            cov[1][0] += d.y * d.x
            cov[1][1] += d.y * d.y
            cov[1][2] += d.y * d.z
            cov[2][0] += d.z * d.x
            cov[2][1] += d.z * d.y
            cov[2][2] += d.z * d.z

        # Power iteration with deflation for 3 eigenvectors
        eigenvectors = []
        eigenvalues = []
        residual = [[cov[i][j] for j in range(3)] for i in range(3)]

        for _ in range(3):
            vec = self._power_iteration(residual)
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
            new_vec = [0.0, 0.0, 0.0]
            for i in range(3):
                for j in range(3):
                    new_vec[i] += matrix[i][j] * vec[j]
            norm = math.sqrt(sum(v * v for v in new_vec))
            if norm < tol:
                break
            new_vec = [v / norm for v in new_vec]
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
        """Classify mesh edges as longitudinal or cross based on alignment.

        Edges that fall below the threshold for both axes are logged as
        unclassified — they may indicate non-ribbon topology or extreme kinks.
        """
        self.longitudinal_edges = []
        self.cross_edges = []
        unclassified_count = 0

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

            flow_alignment = abs(edge_dir * self.flow_axis)
            cross_alignment = abs(edge_dir * self.cross_axis)

            if flow_alignment > cross_alignment and flow_alignment > cos_threshold:
                self.longitudinal_edges.append((v0, v1))
            elif cross_alignment > cos_threshold:
                self.cross_edges.append((v0, v1))
            else:
                unclassified_count += 1

            edge_iter.next()

        # --- Graph-based repair pass ---
        # Edges in curved sections may deviate from the global PCA axes yet
        # still be topologically longitudinal (or cross).  Re-classify any
        # remaining edge whose BOTH vertices already belong to one subgraph.
        if unclassified_count > 0:
            long_vtx = set()
            for v0, v1 in self.longitudinal_edges:
                long_vtx.add(v0)
                long_vtx.add(v1)
            cross_vtx = set()
            for v0, v1 in self.cross_edges:
                cross_vtx.add(v0)
                cross_vtx.add(v1)

            # Track already-classified edges to avoid double-add
            classified = set()
            for v0, v1 in self.longitudinal_edges + self.cross_edges:
                classified.add(frozenset((v0, v1)))

            edge_iter.reset()
            repaired = 0
            cos_fallback = math.cos(math.radians(60.0))

            while not edge_iter.isDone():
                v0 = edge_iter.vertexId(0)
                v1 = edge_iter.vertexId(1)
                ek = frozenset((v0, v1))

                if ek not in classified:
                    in_long = v0 in long_vtx and v1 in long_vtx
                    in_cross = v0 in cross_vtx and v1 in cross_vtx
                    if in_long:
                        self.longitudinal_edges.append((v0, v1))
                        classified.add(ek)
                        long_vtx.add(v0)
                        long_vtx.add(v1)
                        repaired += 1
                    elif in_cross and v0 not in long_vtx and v1 not in long_vtx:
                        # Both vertices in cross subgraph ONLY (not also in long)
                        self.cross_edges.append((v0, v1))
                        classified.add(ek)
                        cross_vtx.add(v0)
                        cross_vtx.add(v1)
                        repaired += 1
                    else:
                        # Fallback: assign to closer axis if within 60°
                        p0 = self.mesh_fn.getPoint(v0, om.MSpace.kObject)
                        p1 = self.mesh_fn.getPoint(v1, om.MSpace.kObject)
                        edge_vec = om.MVector(p1 - p0)
                        edge_len = edge_vec.length()
                        if edge_len > 1e-12:
                            edge_dir = edge_vec / edge_len
                            f = abs(edge_dir * self.flow_axis)
                            c = abs(edge_dir * self.cross_axis)
                            if f > c and f > cos_fallback:
                                self.longitudinal_edges.append((v0, v1))
                                classified.add(ek)
                                repaired += 1
                            elif c > cos_fallback:
                                self.cross_edges.append((v0, v1))
                                classified.add(ek)
                                repaired += 1
                edge_iter.next()

            still_unclassified = unclassified_count - repaired
            if still_unclassified > 0:
                total = (
                    len(self.longitudinal_edges)
                    + len(self.cross_edges)
                    + still_unclassified
                )
                import maya.cmds as _cmds

                _cmds.warning(
                    "{} / {} edges still unclassified after repair. "
                    "Chain walking may be incomplete.".format(
                        still_unclassified, total
                    )
                )
            elif repaired > 0:
                print(
                    "[MeshFlowAnalyzer] Repaired {} edge(s) via graph-connectivity "
                    "fallback (curved strip)".format(repaired)
                )

    def _get_result(self):
        return {
            "flow_axis": self.flow_axis,
            "cross_axis": self.cross_axis,
            "normal_axis": self.normal_axis,
            "eigenvalues": self.eigenvalues,
            "longitudinal_edges": self.longitudinal_edges,
            "cross_edges": self.cross_edges,
        }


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
        self.uv_backup = None
        self.fv_counts_backup = None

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
            for fi in range(self.mesh_fn.numPolygons)
        ]

    def restore(self):
        """Restore UVs if topology matches backup."""
        if not MAYA_AVAILABLE or self.uv_backup is None:
            return False
        if self.fv_counts_backup is None:
            return False

        if not self._topology_matches():
            return False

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
            for fi in range(self.mesh_fn.numPolygons)
        ]
        return current_fv == self.fv_counts_backup


# ============================================================
# FLOW CURVE GENERATOR
# ============================================================

class FlowCurveGenerator:
    """Generate 6-CV NURBS curves along hair card flow for wire-deformer editing.

    Uses the mesh vertex positions along the center chain to trace flow curves
    that follow actual mesh curvature. Degree-3 curves with 6 CVs = 3 spans.
    """

    def __init__(self, mesh_fn, flow_axis, num_cvs=6):
        self.mesh_fn = mesh_fn
        self.flow_axis = flow_axis
        self.num_cvs = num_cvs

    def generate(self, center_chain=None):
        """Generate NURBS flow curves.

        Args:
            center_chain: List of vertex indices along the center flow.
                          If provided, walks this chain to sample mesh-surface
                          points. If None, falls back to ray-casting along the
                          flow axis through the mesh.

        Returns:
            list of curve transform node names (Maya)
        """
        if not MAYA_AVAILABLE:
            return []

        if center_chain and len(center_chain) >= 2:
            return self._generate_by_edge_walk(center_chain)
        else:
            return self._generate_by_ray_cast()

    def _generate_by_edge_walk(self, center_chain):
        """Walk the center vertex chain to extract flow-curve points."""
        curves = []
        # Sample points from mesh vertex positions along the center chain
        sample_points = [
            self.mesh_fn.getPoint(v, om.MSpace.kObject)
            for v in center_chain
        ]

        cv_positions = self._resample_chord_length(sample_points, self.num_cvs)
        curve_name = cmds.curve(
            p=[(p.x, p.y, p.z) for p in cv_positions],
            degree=3,
        )
        curves.append(curve_name)
        return curves

    def _generate_by_ray_cast(self):
        """Use MFnMesh.closestIntersection to trace a curve along the mesh."""
        curves = []
        dag_path = self.mesh_fn.getPath()
        bbox = cmds.exactWorldBoundingBox(dag_path.fullPathName())

        # Use MFnMesh for closestIntersection (NOT MMeshIntersector)
        mesh_fn_for_ray = om.MFnMesh(dag_path)

        num_rays = self.num_cvs * 3
        hit_points = []
        for i in range(num_rays):
            t = i / float(num_rays - 1) if num_rays > 1 else 0.0
            ray_origin = om.MFloatPoint(
                bbox[0] + t * (bbox[3] - bbox[0]),
                (bbox[1] + bbox[4]) / 2.0,
                bbox[5] + 1.0,
            )
            ray_dir = om.MFloatVector(0.0, 0.0, -1.0)

            hit = mesh_fn_for_ray.closestIntersection(
                om.MFloatPoint(ray_origin),
                om.MFloatVector(ray_dir),
                om.MSpace.kObject,
                9999.0,
                False,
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

        result = [points[0]]
        for idx in range(1, target_count - 1):
            target_dist = total_length * idx / (target_count - 1)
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


# ============================================================
# ORCHESTRATOR
# ============================================================

class HairCardAutoSmooth:
    """Top-level orchestrator for the hair card optimization pipeline.

    Pipeline:
        MeshFlowAnalyzer -> CurvatureOptimizer -> UVDataManager -> FlowCurveGenerator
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
        self._original_mesh_points = None  # Save at init for reliable reset
        self._smoothed_center_positions = None  # Saved before volume offset, for volume reset
        self.card_type = None  # Set by analyze_flow() via classify_topology()
        self._init_mesh()
        self._capture_original_mesh()

    def _init_mesh(self):
        """Initialize Maya API 2.0 mesh function set."""
        sel = om.MSelectionList()
        sel.add(self.mesh_name)
        self.dag_path = sel.getDagPath(0)
        self.dag_path.extendToShape()
        self.mesh_fn = om.MFnMesh(self.dag_path)

    def _capture_original_mesh(self):
        """Snap a copy of the current mesh vertex positions for undo/reset."""
        num_verts = self.mesh_fn.numVertices
        pts = self.mesh_fn.getPoints(om.MSpace.kObject)
        self._original_mesh_points = om.MPointArray()
        for i in range(num_verts):
            self._original_mesh_points.append(om.MPoint(pts[i]))

    def analyze_flow(self):
        """Run PCA flow analysis and topology classification."""
        self.flow_analyzer = MeshFlowAnalyzer(self.mesh_fn)
        self.flow_data = self.flow_analyzer.analyze()
        # Classify topology to determine SINGLE_FACE vs DOUBLE_FACE (needed by UI gating)
        try:
            temp_opt = CurvatureOptimizer(self.mesh_fn, self.flow_data)
            temp_opt.classify_topology()
            self.card_type = temp_opt.card_type
        except Exception:
            self.card_type = None
        return self.flow_data

    def optimize(self, strength=0.0, lock_root=True, phase1_iterations=3):
        """Run hybrid edge-flow + curvature-guard optimization.

        Resets mesh to original positions before each call so the slider
        always works from a clean slate (no accumulation between previews).

        Args:
            strength: Phase 2 curvature correction magnitude (0-1)
            lock_root: lock first & last 2 cross-sections
            phase1_iterations: number of edge flow passes (1-10, default 3)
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
            lock_root=lock_root,
            phase1_iterations=phase1_iterations,
        )
        return result

    def apply(self):
        """Commit optimized vertex positions to mesh."""
        if self.optimizer is None:
            return False
        return self.optimizer.commit()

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
        # Save center-chain positions before first volume offset (for reset)
        if self._smoothed_center_positions is None:
            self._save_smoothed_center()
        num, max_disp = self.optimizer.apply_center_normal_offset(offset, range_val)
        if num > 0:
            self.mesh_fn.setPoints(
                self.optimizer._vtx_pos, om.MSpace.kObject)
        return num, max_disp

    def _save_smoothed_center(self):
        """Snapshot center-chain vertex positions after smoothing, before volume offset."""
        if self.optimizer is None or not self.optimizer.center_chain:
            self._smoothed_center_positions = None
            return
        self._smoothed_center_positions = {
            v_idx: om.MPoint(self.optimizer._vtx_pos[v_idx])
            for v_idx in self.optimizer.center_chain
        }

    def reset_volume_offset(self):
        """Restore center-chain vertices to post-smoothing positions (undo volume only)."""
        if not self._smoothed_center_positions or self.optimizer is None:
            return False
        cmds.undoInfo(openChunk=True)
        try:
            for v_idx, pos in self._smoothed_center_positions.items():
                self.optimizer._vtx_pos[v_idx] = om.MPoint(pos)
            self.mesh_fn.setPoints(
                self.optimizer._vtx_pos, om.MSpace.kObject)
        finally:
            cmds.undoInfo(closeChunk=True)
        self._smoothed_center_positions = None
        return True

    def preview(self):
        """Get preview of optimized positions."""
        if self.optimizer is None:
            return None
        return self.optimizer.preview()

    def reset(self):
        """Reset mesh to original vertex positions captured at analyze time."""
        if self._original_mesh_points is None:
            return False
        self.mesh_fn.setPoints(self._original_mesh_points, om.MSpace.kObject)
        self.optimizer = None
        return True

    def generate_curves(self, num_cvs=6):
        """Generate NURBS flow curves along the center chain."""
        flow_axis = self.flow_data["flow_axis"] if self.flow_data else om.MVector(1, 0, 0)
        self.curve_generator = FlowCurveGenerator(
            self.mesh_fn, flow_axis, num_cvs
        )
        # Pass the center chain from the optimizer so the curve follows actual mesh flow
        center_chain = None
        if self.optimizer is not None and self.optimizer.center_chain:
            center_chain = self.optimizer.center_chain
        return self.curve_generator.generate(center_chain=center_chain)


# ============================================================
# UI
# ============================================================

# Global UI state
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
    "volume_reset_btn": None,
    "has_double_face": False,
    "edit_mode": False,
    "sel_job": None,
    "sel_debounce": False,
    "last_sel": "",
}


def create_ui():
    """Create the main tool window."""
    if not MAYA_AVAILABLE:
        print("This tool requires Maya.")
        return

    window_title_val = _t("window_title")
    if cmds.window(window_title_val, exists=True):
        cmds.deleteUI(window_title_val)

    window = cmds.window(
        window_title_val,
        titleBar=True,
        minimizeButton=True,
        maximizeButton=False,
        sizeable=True,
        widthHeight=(380, 700),
    )

    form = cmds.formLayout()

    # Language toggle button
    lang_btn = cmds.button(
        label=_t("lang_toggle"),
        command=lambda _: _toggle_language(),
        height=24,
        annotation="Toggle language / 切换语言",
    )

    # ---- Edit Mode Toggle ----
    edit_btn = cmds.button(
        label=_t("start_edit"),
        command=lambda _: _on_edit_toggle(),
        height=32,
        backgroundColor=(0.35, 0.5, 0.35),
        annotation=_t("tooltip_edit_toggle"),
    )

    # ---- Curvature Optimization Section ----
    curve_frame = cmds.frameLayout(
        label=_t("curvature_optimization"),
        collapsable=True,
        collapse=False,
        borderStyle="etchedIn",
    )

    cmds.text(label="", height=4)
    phase1_iter_slider = cmds.intSliderGrp(
        label=_t("phase1_iterations"),
        field=True,
        minValue=1,
        maxValue=10,
        value=3,
        fieldMinValue=1,
        fieldMaxValue=10,
        step=1,
        annotation=_t("tooltip_phase1_iter"),
        dragCommand=lambda _: _on_slider_drag(),
        changeCommand=lambda _: _on_slider_change(),
    )

    cmds.text(label="", height=2)
    phase2_strength_slider = cmds.floatSliderGrp(
        label=_t("phase2_strength"),
        field=True,
        minValue=0.0,
        maxValue=1.0,
        value=0.35,
        fieldMinValue=0.0,
        fieldMaxValue=1.0,
        step=0.01,
        annotation=_t("tooltip_phase2_strength"),
        dragCommand=lambda _: _on_slider_drag(),
        changeCommand=lambda _: _on_slider_change(),
    )

    root_lock_cb = cmds.checkBox(
        label=_t("preserve_root_bend"),
        value=True,
        annotation=_t("tooltip_root_lock"),
    )

    cmds.text(label="", height=6)

    reset_btn = cmds.button(
        label=_t("reset_btn"),
        command=lambda _: _on_reset(),
        height=30,
    )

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

    cmds.text(label="", height=4)
    volume_reset_btn = cmds.button(
        label=_t("volume_reset_btn"),
        command=lambda _: _on_reset_volume(),
        height=24,
        annotation=_t("tooltip_volume_reset"),
    )

    cmds.setParent("..")

    # ---- Mesh Combine Section ----
    merge_frame = cmds.frameLayout(
        label=_t("mesh_combine"),
        collapsable=True,
        collapse=False,
        borderStyle="etchedIn",
    )

    cmds.text(label="", height=4)
    merge_btn = cmds.button(
        label=_t("merge_selected_groups"),
        command=lambda _: _on_merge_selected_groups(),
        height=30,
        annotation=_t("tooltip_merge_groups"),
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
            (edit_btn, "left", 4),
            (edit_btn, "right", 4),
            (curve_frame, "left", 4),
            (curve_frame, "right", 4),
            (volume_frame, "left", 4),
            (volume_frame, "right", 4),
            (merge_frame, "left", 4),
            (merge_frame, "right", 4),
            (help_btn, "left", 4),
            (help_btn, "bottom", 4),
        ],
        attachControl=[
            (edit_btn, "top", 4, lang_btn),
            (curve_frame, "top", 4, edit_btn),
            (volume_frame, "top", 4, curve_frame),
            (merge_frame, "top", 4, volume_frame),
        ],
    )

    cmds.showWindow(window)

    # Store widget references
    _ui_state["window"] = window
    _ui_state["edit_btn"] = edit_btn
    _ui_state["merge_btn"] = merge_btn
    _ui_state["volume_offset_slider"] = volume_offset_slider
    _ui_state["volume_range_slider"] = volume_range_slider
    _ui_state["volume_reset_btn"] = volume_reset_btn
    _ui_state["phase1_iter_slider"] = phase1_iter_slider
    _ui_state["phase2_strength_slider"] = phase2_strength_slider
    _ui_state["root_lock_cb"] = root_lock_cb
    _ui_state["reset_btn"] = reset_btn
    _ui_state["edit_mode"] = False

    # Start selection-change watcher (deselection detection)
    _start_sel_watcher()
    _start_hot_reload_watcher()


# ============================================================
# UI EVENT HANDLERS
# ============================================================

def _start_sel_watcher():
    """Start a selection-change scriptJob that detects deselection to auto-end edit."""
    _stop_sel_watcher()  # Prevent duplicates
    win = _ui_state.get("window")
    if win and cmds.window(win, exists=True):
        j = cmds.scriptJob(
            event=["SelectionChanged", _on_sel_changed],
            parent=win,
            killWithScene=False,
        )
        _ui_state["sel_job"] = j


def _stop_sel_watcher():
    """Kill the selection-change watcher if running."""
    j = _ui_state.get("sel_job")
    if j is not None:
        try:
            cmds.scriptJob(kill=j, force=True)
        except Exception:
            pass
        _ui_state["sel_job"] = None
        _ui_state["sel_debounce"] = False


_hot_reload_active = False  # Flag to stop the deferred loop


def _start_hot_reload_watcher():
    """Start a deferred-loop that checks for source file changes every idle cycle.
    When a change is detected, auto-closes the UI, reloads the module, and
    reopens — no manual restart needed.
    """
    global _hot_reload_active
    _hot_reload_active = True
    cmds.evalDeferred(_do_hot_reload_check, lowestPriority=True)


def _stop_hot_reload_watcher():
    """Stop the hot-reload watcher loop."""
    global _hot_reload_active
    _hot_reload_active = False


def _do_hot_reload_check():
    """Check if source file was modified since module loaded; reload if so."""
    global _SOURCE_MTIME, _SOURCE_FILE, _hot_reload_active
    if not _hot_reload_active:
        return
    if _SOURCE_FILE:
        try:
            mtime = _os.path.getmtime(_SOURCE_FILE)
        except Exception:
            mtime = 0
        if mtime > _SOURCE_MTIME:
            # File changed — hot reload
            print("[HCAS] Source file updated, auto-reloading...")
            _hot_reload_active = False  # Stop this loop
            _stop_sel_watcher()
            # Re-enable undo if in edit mode before reloading
            if _ui_state.get("edit_mode", False):
                try:
                    cmds.undoInfo(state=True)
                except Exception:
                    pass
            # Close window
            win = _ui_state.get("window")
            if win and cmds.window(win, exists=True):
                cmds.deleteUI(win)
            # Purge module from sys.modules
            import sys
            for mod in list(sys.modules):
                if "maya_haircard_autosmooth" in mod:
                    del sys.modules[mod]
            # Re-import
            import maya_haircard_autosmooth as _hcas
            _hcas.show_ui()
            print("[HCAS] Hot reload complete!")
            return
    # Schedule next check
    if _hot_reload_active:
        cmds.evalDeferred(_do_hot_reload_check, lowestPriority=True)


def _sel_signature():
    """Return a stable string signature for the current mesh selection."""
    meshes = _get_selected_meshes()
    if not meshes:
        return ""
    return ",".join(sorted(meshes))


def _sel_analyze():
    """Analyze currently selected meshes and set up orchestrators."""
    mesh_names = _get_selected_meshes()
    if not mesh_names:
        _ui_state["orchestrators"] = []
        return

    orch_list = []
    for name in mesh_names:
        try:
            orch = HairCardAutoSmooth(name)
            orch.analyze_flow()
            orch_list.append(orch)
            num_faces = orch.mesh_fn.numPolygons if orch.mesh_fn else 0
            print(f"  [{name}] analyzed, {num_faces} faces")
        except Exception as e:
            print(f"  [{name}] ANALYZE FAILED: {e}")
    _ui_state["orchestrators"] = orch_list

    # Detect if any orchestrator is DOUBLE_FACE — gates volume trim sliders
    has_df = any(
        orch.card_type == CardType.DOUBLE_FACE
        for orch in orch_list
    )
    _ui_state["has_double_face"] = has_df
    _update_volume_sliders_enabled()


def _on_sel_changed():
    """Called on every SelectionChanged event. Debounces via idleEvent."""
    if _ui_state.get("sel_debounce", False):
        return
    if not _ui_state.get("edit_mode", False):
        return
    _ui_state["sel_debounce"] = True
    cmds.scriptJob(idleEvent=lambda: _do_sel_idle(), runOnce=True)


def _do_sel_idle():
    """After selection settles in edit mode:
    - New mesh selected → auto-analyze
    - Selection cleared → reset params, stay in edit mode
    - Same selection → do nothing
    """
    _ui_state["sel_debounce"] = False
    if not _ui_state.get("edit_mode", False):
        return

    new_sig = _sel_signature()
    old_sig = _ui_state.get("last_sel", "")

    if not new_sig:
        # Deselected — reset params but stay in edit mode
        if old_sig:
            _ui_state["last_sel"] = ""
            _ui_state["orchestrators"] = []
            cmds.intSliderGrp(_ui_state["phase1_iter_slider"], edit=True, value=3)
            cmds.floatSliderGrp(_ui_state["phase2_strength_slider"], edit=True, value=0.35)
            cmds.checkBox(_ui_state["root_lock_cb"], edit=True, value=True)
            cmds.floatSliderGrp(_ui_state["volume_offset_slider"], edit=True, value=0.0)
            cmds.floatSliderGrp(_ui_state["volume_range_slider"], edit=True, value=0.5)
            _update_volume_sliders_enabled()
            print("Deselected — parameters reset, select another mesh")
        return

    if new_sig != old_sig:
        _ui_state["last_sel"] = new_sig
        _sel_analyze()


def _toggle_language():
    """Toggle between Chinese and English, rebuild UI."""
    _stop_sel_watcher()
    _stop_hot_reload_watcher()
    current = _get_lang()
    new_lang = "en" if current == "cn" else "cn"
    _set_lang(new_lang)
    if cmds.window(_t("window_title"), exists=True):
        cmds.deleteUI(_t("window_title"))
    create_ui()


def _get_selected_meshes():
    """Get ALL selected polygon mesh transform names.

    Handles transform selection, shape-node selection, and component selection.
    Deduplicates so each mesh appears only once.
    """
    sel = cmds.ls(selection=True)
    if not sel:
        cmds.warning(_t("select_mesh_first"))
        return []

    meshes = []
    seen = set()
    for obj in sel:
        # Handle component selection: strip component suffix
        if "." in obj:
            obj = obj.split(".")[0]

        # If it's already a mesh shape, get its transform parent
        if cmds.nodeType(obj) == "mesh":
            parent = cmds.listRelatives(obj, parent=True, type="transform")
            if parent:
                pname = parent[0]
                if pname not in seen:
                    meshes.append(pname)
                    seen.add(pname)
            continue

        # If it's a transform, check for mesh children
        shapes = cmds.listRelatives(obj, shapes=True, type="mesh")
        if shapes:
            if obj not in seen:
                meshes.append(obj)
                seen.add(obj)
            continue

        print(f"  Skipping non-mesh selection: {obj} (type: {cmds.nodeType(obj)})")

    if not meshes:
        cmds.warning(_t("select_mesh_first"))
    return meshes

def _get_selected_mesh():
    """Backward-compat — get the first selected polygon mesh name."""
    meshes = _get_selected_meshes()
    return meshes[0] if meshes else None


# ============================================================
# EDIT MODE MANAGEMENT
# ============================================================

def _on_edit_toggle():
    """Toggle between edit modes."""
    if _ui_state.get("edit_mode", False):
        _end_edit()
    else:
        _begin_edit()


def _begin_edit():
    """Activate the tool — enable controls and start watching selection."""
    _ui_state["edit_mode"] = True

    # Flush undo queue then disable it. No undo entries survive into the
    # edit session. Reset relies on _original_mesh_points captured at init.
    cmds.flushUndo()
    cmds.undoInfo(state=False)

    cmds.button(_ui_state["edit_btn"], edit=True,
                label=_t("end_edit"),
                backgroundColor=(0.55, 0.3, 0.3))
    _set_controls_enabled(True)
    print("Edit mode ON — undo flushed & disabled, select a hair card mesh to begin")

    # Auto-analyze current selection if any
    _sel_analyze()


def _end_edit():
    """Deactivate the tool — disable all controls, forget mesh state.

    Does NOT undo applied mesh changes — only the tool goes silent.
    """
    _ui_state["orchestrators"] = []
    _ui_state["edit_mode"] = False
    _ui_state["last_sel"] = ""

    # Re-enable Maya undo
    cmds.undoInfo(state=True)

    # Reset sliders to defaults
    cmds.intSliderGrp(_ui_state["phase1_iter_slider"], edit=True, value=3)
    cmds.floatSliderGrp(_ui_state["phase2_strength_slider"], edit=True, value=0.35)
    cmds.checkBox(_ui_state["root_lock_cb"], edit=True, value=True)
    cmds.floatSliderGrp(_ui_state["volume_offset_slider"], edit=True, value=0.0)
    cmds.floatSliderGrp(_ui_state["volume_range_slider"], edit=True, value=0.5)

    cmds.button(_ui_state["edit_btn"], edit=True,
                label=_t("start_edit"),
                backgroundColor=(0.35, 0.5, 0.35))
    _set_controls_enabled(False)
    print("Edit mode OFF — tool silent")


def _set_controls_enabled(enable):
    """Enable or disable optimization controls."""
    for key in ["phase1_iter_slider", "phase2_strength_slider",
                "root_lock_cb", "reset_btn"]:
        w = _ui_state.get(key)
        if w and cmds.control(w, exists=True):
            cmds.control(w, edit=True, enable=enable)
    # Volume sliders are separately gated (DOUBLE_FACE only)
    _update_volume_sliders_enabled()


def _update_volume_sliders_enabled():
    """Enable volume trim sliders only when DOUBLE_FACE mesh is active and edit mode is ON."""
    enable = (
        _ui_state.get("edit_mode", False)
        and _ui_state.get("has_double_face", False)
    )
    for key in ["volume_offset_slider", "volume_range_slider", "volume_reset_btn"]:
        w = _ui_state.get(key)
        if w and cmds.control(w, exists=True):
            cmds.control(w, edit=True, enable=enable)


def _validate_orchestrators():
    """Check each orchestrator's mesh still exists; prune stale ones."""
    orch_list = _ui_state.get("orchestrators", [])
    if not orch_list:
        cmds.warning(_t("select_mesh_first"))
        return []
    valid = []
    for orch in orch_list:
        if cmds.objExists(orch.mesh_name):
            valid.append(orch)
        else:
            print(f"  Mesh '{orch.mesh_name}' no longer exists — removed.")
    _ui_state["orchestrators"] = valid
    if not valid:
        cmds.warning(_t("select_mesh_first"))
    return valid


def _validate_orchestrator():
    """Backward-compat — return first valid orchestrator or None."""
    valid = _validate_orchestrators()
    return valid[0] if valid else None


def _on_analyze():
    """Analyze ALL selected hair card meshes. (Legacy — use _begin_edit() for UI.)"""
    mesh_names = _get_selected_meshes()
    if not mesh_names:
        return

    orch_list = []
    ok = 0
    fail = 0
    for name in mesh_names:
        try:
            orch = HairCardAutoSmooth(name)
            orch.analyze_flow()
            orch_list.append(orch)
            ok += 1
            print(f"  [{name}] analyzed successfully")
        except Exception as e:
            fail += 1
            print(f"  [{name}] FAILED: {e}")
            print(traceback.format_exc())

    _ui_state["orchestrators"] = orch_list
    print(f"Analysis complete: {ok} OK, {fail} failed ({len(mesh_names)} total)")


def _get_params():
    """Read current parameter values from UI widgets."""
    p1_iter = cmds.intSliderGrp(_ui_state["phase1_iter_slider"], query=True, value=True)
    p2_strength = cmds.floatSliderGrp(_ui_state["phase2_strength_slider"], query=True, value=True)
    lock_root = cmds.checkBox(_ui_state["root_lock_cb"], query=True, value=True)
    vol_offset = cmds.floatSliderGrp(_ui_state["volume_offset_slider"], query=True, value=True)
    vol_range = cmds.floatSliderGrp(_ui_state["volume_range_slider"], query=True, value=True)
    return p1_iter, p2_strength, lock_root, vol_offset, vol_range


def _on_preview():
    """Run hybrid smoothing on all meshes (called by slider drag)."""
    if not _ui_state.get("edit_mode", False):
        return
    orch_list = _validate_orchestrators()
    if not orch_list:
        return

    p1_iter, p2_strength, lock_root, vol_offset, vol_range = _get_params()
    undo_before = cmds.undoInfo(q=True)
    ok = 0
    fail = 0
    for orch in orch_list:
        try:
            result = orch.optimize(
                strength=p2_strength,
                lock_root=lock_root,
                phase1_iterations=p1_iter,
            )
            # Commit to viewport
            orch.apply()
            # Apply volume offset (post-processing, DOUBLE_FACE only)
            if orch.optimizer and orch.optimizer.card_type == CardType.DOUBLE_FACE:
                num_vol, max_disp = orch.apply_volume_offset(vol_offset, vol_range)
                if len(orch_list) <= 3 and num_vol > 0:
                    print(f"  [{orch.mesh_name}] volume: {num_vol}vtx displaced, max={max_disp:.3f}")
            ok += 1
            if len(orch_list) <= 3:
                p1_sec = result.get("phase1_sections", 0) or 0
                p1_itr = result.get("phase1_iterations", 0) or 0
                p2_rnd = result.get("phase2_rounds", 0) or 0
                mg = result.get("max_gradient", 0)
                if mg is None:
                    mg = 0.0
                conv = result.get("converged", False)
                msg = result.get("message", "")
                print(f"  [{orch.mesh_name}] P1: {p1_itr}iter x {p1_sec//max(p1_itr,1)}sec/iter, "
                      f"P2: strength={p2_strength:.2f}, {p2_rnd}rounds, "
                      f"max_grad={mg:.4f}, converged={conv}")
                if msg:
                    print(f"    message: {msg}")
        except Exception as e:
            fail += 1
            print(f"  [{orch.mesh_name}] PREVIEW FAILED: {e}")
            print(traceback.format_exc())

    undo_after = cmds.undoInfo(q=True)
    print(f"Preview: {ok} OK, {fail} failed | undo: {undo_before} -> {undo_after} (+{undo_after - undo_before})")


def _on_apply():
    """Handle Apply button click — finalize smoothing on all meshes."""
    orch_list = _validate_orchestrators()
    if not orch_list:
        return

    p1_iter, p2_strength, lock_root, vol_offset, vol_range = _get_params()
    ok = 0
    fail = 0
    for orch in orch_list:
        try:
            if orch.optimizer is None or orch.optimizer._vtx_pos is None:
                orch.optimize(
                    strength=p2_strength,
                    lock_root=lock_root,
                    phase1_iterations=p1_iter,
                )
            orch.apply()
            # Apply volume offset (post-processing, DOUBLE_FACE only)
            if orch.optimizer and orch.optimizer.card_type == CardType.DOUBLE_FACE:
                orch.apply_volume_offset(vol_offset, vol_range)
            ok += 1
        except Exception as e:
            fail += 1
            print(f"  [{orch.mesh_name}] APPLY FAILED: {e}")
            print(traceback.format_exc())

    print(f"{_t('apply_btn')}: {ok} OK, {fail} failed ({len(orch_list)} total)")


def _on_reset():
    """Handle Reset button click — restores original positions on all meshes."""
    orch_list = _validate_orchestrators()
    if not orch_list:
        return
    for orch in orch_list:
        try:
            orch.reset()
        except Exception as e:
            print(f"  [{orch.mesh_name}] RESET FAILED: {e}")
    print(_t("reset_btn") + f": restored {len(orch_list)} mesh(es)")

    cmds.intSliderGrp(_ui_state["phase1_iter_slider"], edit=True, value=3)
    cmds.floatSliderGrp(_ui_state["phase2_strength_slider"], edit=True, value=0.35)
    cmds.checkBox(_ui_state["root_lock_cb"], edit=True, value=True)
    cmds.floatSliderGrp(_ui_state["volume_offset_slider"], edit=True, value=0.0)
    cmds.floatSliderGrp(_ui_state["volume_range_slider"], edit=True, value=0.5)


def _on_reset_volume():
    """Reset volume offset only — restore center chain to post-smoothing positions."""
    orch_list = _validate_orchestrators()
    if not orch_list:
        return
    for orch in orch_list:
        try:
            if orch.reset_volume_offset():
                print(f"  [{orch.mesh_name}] volume reset — center restored")
        except Exception as e:
            print(f"  [{orch.mesh_name}] VOLUME RESET FAILED: {e}")
    # Reset volume sliders to defaults
    cmds.floatSliderGrp(_ui_state["volume_offset_slider"], edit=True, value=0.0)
    cmds.floatSliderGrp(_ui_state["volume_range_slider"], edit=True, value=0.5)


_preview_pending = False


def _on_slider_drag():
    """Handle slider drag — throttled live preview."""
    global _preview_pending
    if _preview_pending:
        return
    _preview_pending = True
    cmds.scriptJob(idleEvent=lambda: _do_delayed_preview(), runOnce=True)


def _do_delayed_preview():
    """Run preview after slider drag settles (throttled via idleEvent)."""
    global _preview_pending
    _preview_pending = False
    _on_preview()


def _on_slider_change():
    """Handle slider release (full recompute)."""
    _on_preview()


def _show_help():
    """Show help dialog."""
    cmds.confirmDialog(
        title=_t("help_title"),
        message=_t("help_text"),
        button=["OK"],
        defaultButton="OK",
    )


# ============================================================
# MESH COMBINE (merge groups)
# ============================================================

def _collect_all_poly_meshes(group_node):
    """Recursively collect all polygon mesh transforms under a group node.

    Deduplicates and excludes intermediate objects.

    Args:
        group_node (str): Group node name (long path)

    Returns:
        list[str]: Unique poly mesh transform node names
    """
    all_shapes = cmds.listRelatives(
        group_node,
        allDescendents=True,
        type='mesh',
        fullPath=True
    ) or []

    # Deduplicate keep order (Python 3.7+)
    return list(dict.fromkeys(
        shape_path.rsplit('|', 1)[0]
        for shape_path in all_shapes
        if not cmds.getAttr(shape_path + '.intermediateObject')
    ))


def _merge_group_poly(group_node):
    """Merge all poly meshes inside a single group into one object,
    named after the group.

    Args:
        group_node (str): Group node full path

    Returns:
        str | None: Final merged object name, or None if skipped
    """
    group_short_name = group_node.split('|')[-1]

    print(f"\n--- Processing group: {group_short_name} ---")

    poly_list = _collect_all_poly_meshes(group_node)

    if not poly_list:
        print(f"  [Skip] No poly mesh found under group '{group_short_name}'.")
        return None

    print(f"  Found {len(poly_list)} poly mesh(es):\n"
          + "\n".join(f"    - {p.split('|')[-1]}" for p in poly_list))

    cmds.undoInfo(openChunk=True)
    try:
        result = cmds.polyUnite(
            poly_list,
            mergeUVSets=1,
            centerPivot=1
        )
        merged = result[0]

        cmds.delete(merged, constructionHistory=True)

        if cmds.objExists(group_node):
            cmds.delete(group_node)
        else:
            for mesh in poly_list:
                if cmds.objExists(mesh):
                    cmds.delete(mesh)

        final_name = cmds.rename(merged, group_short_name)
    finally:
        cmds.undoInfo(closeChunk=True)

    if final_name != group_short_name:
        print(f"  [Note] '{group_short_name}' already exists, auto-renamed to '{final_name}'.")

    print(f"  Merge complete, new object: {final_name}")
    print(f"  [Done] Group '{group_short_name}' processed, final object: {final_name}")
    return final_name


def _on_merge_selected_groups():
    """UI handler: merge all selected groups."""
    selection = cmds.ls(selection=True, long=False)

    if not selection:
        cmds.warning("[合并] 请先选中一个或多个 group 节点。")
        return

    valid_groups = cmds.ls(selection, type='transform', long=True)
    invalid = sorted(set(selection) - set(
        g.split('|')[-1] for g in valid_groups))

    if invalid:
        for node in invalid:
            cmds.warning(f"[合并] '{node}' 是 '{cmds.nodeType(node)}' 类型而非 transform，已跳过。")

    if not valid_groups:
        cmds.warning("[合并] 选中的节点中没有任何 transform 类型节点。")
        return

    print("=" * 60)
    print(f"Start merging {len(valid_groups)} group(s)...")
    print("=" * 60)

    results = []
    errors = 0
    skipped = 0

    for group in valid_groups:
        try:
            result = _merge_group_poly(group)
            if result:
                results.append(result)
            else:
                skipped += 1
        except Exception as e:
            errors += 1
            cmds.warning(f"[合并] 处理组 '{group}' 时出错: {e}")
            traceback.print_exc()

    print("\n" + "=" * 60)
    print("Merge complete.")
    print(f"  Success: {len(results)} group(s)")
    if skipped > 0:
        print(f"  Skipped: {skipped} group(s) (no poly)")
    if errors > 0:
        print(f"  Errors: {errors} group(s)")
    if results:
        print(f"  Final object(s): {', '.join(results)}")
        cmds.select(results, replace=True)
    print("=" * 60)


# ============================================================
# CONVENIENCE FUNCTIONS (module-level)
# ============================================================


def auto_smooth_selected(p1_iter=3, p2_strength=0.35):
    """Smooth all selected hair card meshes with hybrid edge-flow + curvature guard."""
    if not MAYA_AVAILABLE:
        print("Requires Maya.")
        return

    sel = cmds.ls(selection=True, type="transform")
    if not sel:
        cmds.warning(_t("select_mesh_first"))
        return

    cmds.undoInfo(openChunk=True, chunkName="HCAS_auto_smooth")
    try:
        for obj in sel:
            shapes = cmds.listRelatives(obj, shapes=True, type="mesh")
            if not shapes:
                print(_t_fmt("skip_non_mesh", obj))
                continue
            try:
                orch = HairCardAutoSmooth(obj)
                orch.analyze_flow()
                result = orch.optimize(
                    strength=p2_strength,
                    lock_root=True,
                    phase1_iterations=p1_iter,
                )
                orch.apply()
                p1 = result.get("phase1_sections", 0)
                status = "converged" if result["converged"] else f"edgeflow={p1}sections"
                print(f"  {obj}: {status}")
            except Exception as e:
                print(f"  {obj}: ERROR - {e}")
    finally:
        cmds.undoInfo(closeChunk=True)


def auto_smooth_mesh(mesh_name, p1_iter=3, p2_strength=0.35):
    """Smooth a specific mesh by name with hybrid edge-flow + curvature guard."""
    if not MAYA_AVAILABLE:
        return None
    cmds.undoInfo(openChunk=True, chunkName="HCAS_auto_smooth")
    try:
        orch = HairCardAutoSmooth(mesh_name)
        orch.analyze_flow()
        result = orch.optimize(
            strength=p2_strength,
            lock_root=True,
            phase1_iterations=p1_iter,
        )
        orch.apply()
        return result
    finally:
        cmds.undoInfo(closeChunk=True)


def show_ui():
    """Show the tool UI window. User must click 'Start Edit' to begin."""
    create_ui()
    _set_controls_enabled(False)


