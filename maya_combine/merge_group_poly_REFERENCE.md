# merge_group_poly.py — 参考文档

Maya 脚本：合并组内所有 Poly Mesh 并沿用组名。选中一个或多个 group 节点运行，递归找出其下所有 polygon mesh，通过 `polyUnite` 合并，以组名重命名结果。

---

## 使用方法

1. 在 Maya 中选中一个或多个 group 节点
2. 运行脚本（粘贴到 Script Editor 执行，或 File > Run Script 加载）
3. 脚本自动处理每个 group，在 Script Editor 输出处理日志

---

## 处理流程

```
选中 group 节点
  └→ 验证节点类型（排除非 transform）
      └→ 对每个 group:
           ├→ collect_all_poly_meshes()  递归收集 poly mesh
           ├→ polyUnite()                合并（含 undo chunk）
           └→ rename()                   以组名重命名
```

### 注意事项

| 场景 | 行为 |
|------|------|
| group 内有嵌套子组 | 递归获取所有 poly mesh |
| group 内包含非 poly 节点（nurbs、locator 等） | 自动过滤 |
| group 内没有任何 poly | 跳过并输出提示 |
| 已存在与 group 同名的对象 | Maya 自动加数字后缀 |
| 合并生成的新对象 | 位于世界根下，原始 group 保留 |

---

## 实现细节

### `collect_all_poly_meshes` — 递归收集

- 使用 `listRelatives(allDescendents=True, type='mesh', fullPath=True)` **一次性**获取所有后代 mesh shape 的长路径，避免对每个 shape 重复调用 API
- 通过 `shape_path.rsplit('|', 1)[0]` 从长路径解析父级 transform，无需二次 `listRelatives(parent=True)` 调用
- 使用 `dict` 进行去重（O(n)），替代原来的 `list.append` + `if x not in list`（O(n²)）
- 通过 `getAttr('.intermediateObject')` 过滤构建历史中的中间对象

### `merge_group_poly` — 合并与重命名

- **统一使用 `polyUnite`** 处理所有数量的 mesh（含单 mesh），不再使用 `duplicate` 分支。`polyUnite` 对单元素列表和多样素列表行为一致，且始终保持 `mergeUVSets` 和 `centerPivot` 参数生效
- **`constructionHistory=0`**：不产生 polyUnite 历史节点，无需后续 `delete(constructionHistory=True)`，减少一次 DAG 节点创建/销毁
- **undo chunk 包裹**（`cmds.undoInfo(openChunk=True/closeChunk=True)` + `try/finally`）：整个合并+重命名作为单个原子操作可撤销，符合 `maya_haircard_autosmooth.py` 的项目约定
- 重命名使用 `cmds.rename()`，Maya 自动处理重名冲突（追加数字后缀）

### `main` — 入口与批量处理

- 使用 `cmds.ls(selection, type='transform')` **一次批量过滤**，替代逐个 `cmds.nodeType()` 查询
- `continue`-on-error 策略：单个 group 出错不中断其他 group 的处理
- 摘要输出区分三种结果：成功合并、跳过（无 poly）、出错

---

## 兼容性

- Maya 2016 及以上版本
- 使用 `maya.cmds`（非 PyMEL）
- `__name__ == '__builtin__'` 兼容 Maya Python 2 Script Editor 执行环境
