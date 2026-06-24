# Maya Hair Card Auto-Smooth Tool (托尼老师最爱)

[![Maya](https://img.shields.io/badge/Maya-2020%2B-blue)](https://www.autodesk.com/products/maya/)
[![Python](https://img.shields.io/badge/Python-3.x-green)](https://www.python.org/)
[![Version](https://img.shields.io/badge/version-9.4-orange)]()

**一键优化发片 (hair card) 模型曲率均匀度 + 中心线体量微调**

Maya 插件工具，专为游戏/影视中发片 (hair card) 模型的布线优化而设计。使用混合算法（边缘流 + 曲率梯度校正），在保持拓扑结构、截面宽度和 UV 不变的前提下，均匀化带状发片的曲率分布。

> 🎯 **Target**: Maya 2020+ | Maya API 2.0 + `maya.cmds`

---

## 功能特性

| 功能 | 说明 |
|------|------|
| 🔄 **边缘流平滑** | Phase 1 — 对横向截面边执行 `polyEditEdgeFlow`，均匀化布线分布 |
| 📐 **曲率均匀化** | Phase 2 — Jacobi 曲率梯度校正，消除局部弯曲突变 |
| 📏 **体量微调** | Phase 3 — 双 quad 发片中心线法线偏移，增加/减少发片体积感 |
| 🔗 **网格合并** | 将选中 group 内所有 poly 一键合并为单一对象 |
| 🌐 **中英双语** | 界面语言一键切换，持久化记忆 |

### 支持的发片类型

| 类型 | 拓扑 | 截面顶点数 |
|------|------|-----------|
| `SINGLE_FACE` | 1 quad 宽带状 | 2 顶点/截面 |
| `DOUBLE_FACE` | 2 quad 宽带状 (左-中-右) | 3 顶点/截面 |

---

## 安装

### 方式 1：拖拽安装（推荐）

1. 将 [`install.py`](install.py) 拖入 Maya 视口
2. 菜单栏出现 `托尼老师最爱` → 点击 `发片曲率优化`

### 方式 2：手动安装

```python
# 复制到 Maya scripts 目录
import shutil
shutil.copy("maya_haircard_autosmooth.py", 
    "~/Documents/maya/2025/scripts/maya_haircard_autosmooth.py")

# 在 Maya Script Editor 中运行
import maya_haircard_autosmooth
maya_haircard_autosmooth.show_ui()
```

---

## 使用方法

```
1. 打开工具 → 控件灰色禁用（安全状态）
2. 选中发片 mesh → 点击 [开始编辑]
3. 调整参数（自动实时预览）：
   - 边缘流迭代次数 (1-50)
   - 曲率均匀度 (0-1)
   - ☑ 保持根部弯曲
4. （双quad发片）微调体量：
   - 法线偏移 (-6.0 ~ 6.0)
   - 衰减范围 (0 ~ 1)
5. 不满意 → 点击 [重置]
6. 完成 → 点击 [结束编辑]
```

### ⚠️ 重要：更新代码后清缓存

每次修改 `.py` 文件后，Maya 会继续使用旧的 `.pyc` 缓存，必须在 Script Editor 中执行：

```python
import os, sys, shutil
cache_dir = os.path.join(os.path.expanduser("~"), "Documents", "maya", "2025", "scripts", "__pycache__")
if os.path.exists(cache_dir):
    shutil.rmtree(cache_dir)
if "maya_haircard_autosmooth" in sys.modules:
    del sys.modules["maya_haircard_autosmooth"]
```

推荐在 `userSetup.py` 中添加 `sys.dont_write_bytecode = True`。

---

## 算法

### Phase 1 — 边缘流 (Edge Flow)

```
For each iteration (1-N):
  For each unlocked cross-section:
    SINGLE_FACE: polyEditEdgeFlow on edge(L→R)
    DOUBLE_FACE: polyEditEdgeFlow on edges [L→C, C→R]
  Sync vertex positions after each iteration
```

### Phase 2 — 曲率保护 (Curvature Guard)

```
δ = strength · Δκ · L_left · L_right / 2
Clamp = min(L_left, L_right) · 0.2
≤3 rounds Jacobi (all displacements from pre-iteration snapshot)
```

### Phase 3 — 体量微调 (Volume Trim)

```
Pass 1: Per-vertex local normal = avg(incident face normals)
         Face normal = (p1-p0) ^ (p2-p0)  // cross product
Pass 2: 3-tap smoothing along center chain (fallback to raw)
Pass 3: displace = offset · cos(d · π/2) · smoothed_normal
```

---

## 文件结构

```
maya_autosmooth/
├── maya_haircard_autosmooth.py  ← 主工具 (~3500行，单文件)
├── install.py                   ← 安装脚本（拖入 Maya）
├── fix_install_oneshot.py       ← 安装修复脚本
├── test_algorithms.py           ← 算法单元测试
├── maya_combine/
│   ├── merge_group_poly.py      ← 网格合并独立版本
│   └── merge_group_poly_REFERENCE.md
├── docs/
│   └── superpowers/
│       ├── specs/               ← 设计规格文档
│       └── plans/               ← 实现计划文档
├── CLAUDE.md                    ← AI 辅助开发指南
└── .gitignore
```

---

## API 陷阱（Maya API 2.0）

| 陷阱 | 解决方法 |
|------|---------|
| `MFnMesh.getEdgeId()` **不存在** | 用 `MItMeshEdge` 构建 `(v0,v1)→edge_id` 对照表 |
| `MFnMesh.getFaceNormal()` **不存在** | 用 `getPolygonVertices()` 取顶点做叉积 `(p1-p0)^(p2-p0)` |
| 对角线叉积 `(p2-p0)^(p3-p1)` | 对非平面 quad **不可靠**，用前 3 顶点 |
| `MPointArray` 无 `.length()` | 用 `mesh_fn.numVertices` |
| `dagPath.extendToShape()` | 构建 `MFnMesh` 前 **必须** 调用 |

---

## 开发

```bash
# 克隆仓库
git clone <repo-url>
cd maya_autosmooth

# 语法检查
python -c "import py_compile; py_compile.compile('maya_haircard_autosmooth.py', doraise=True)"
```

详细信息见 [CLAUDE.md](CLAUDE.md)。

---

## 版本历史

| 版本 | 日期 | 内容 |
|------|------|------|
| v9.4 | 2026-06-25 | 历史节点自动清理、边缘流上限扩至50、撤销系统修复、菜单加载修复 |
| v9.3 | 2026-06-14 | 中心线法线偏移 (体量微调) + 重置体量按钮 |
| v9.2 | 2026-06-14 | 网格合并功能集成到 UI |
| v9.1 | 2026-06-14 | 混合算法：边缘流 + 曲率保护，SINGLE/DOUBLE 双支持 |
| v1-8 | 2026-06 | Laplacian / CC / Jacobi — 多轮迭代，逐步收敛到当前方案 |

## 许可

MIT License
