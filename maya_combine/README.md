# Maya Combine Group Poly

合并 Maya group 内所有 polygon mesh 为单一对象的独立工具。

已集成到 [发片曲率优化工具](../maya_haircard_autosmooth.py) 的 UI 面板中（`网格合并` 区域）。

## 独立使用

```python
# 在 Maya Script Editor 中运行
exec(open("merge_group_poly.py").read())
```

选中 group → 运行脚本 → 自动合并、删历史、以组名重命名。

## 集成版本

功能已整合到 `maya_haircard_autosmooth.py`:
- `_collect_all_poly_meshes(group_node)` — 递归收集
- `_merge_group_poly(group_node)` — polyUnite + 清历史
- `_on_merge_selected_groups()` — UI 处理
