"""
合并组内所有 Poly Mesh 并沿用组名。
选中 group 后运行：递归收集 poly mesh → polyUnite 合并 → 以组名重命名。
"""

import traceback
import maya.cmds as cmds


def _error(msg):
    """向 Maya 状态栏和 Script Editor 输出带前缀的错误信息。"""
    cmds.warning(f"[错误] {msg}")


def _warn(msg):
    """向 Maya 状态栏输出警告信息。"""
    cmds.warning(f"[警告] {msg}")


def collect_all_poly_meshes(group_node):
    """
    递归获取 group 下所有 polygon mesh transform 节点（去重，排除中间对象）。

    Args:
        group_node (str): 组节点名称

    Returns:
        list[str]: poly mesh transform 节点名称列表
    """
    all_shapes = cmds.listRelatives(
        group_node,
        allDescendents=True,
        type='mesh',
        fullPath=True
    ) or []

    # 使用 dict 去重并保持插入顺序（Python 3.7+）
    return list(dict.fromkeys(
        shape_path.rsplit('|', 1)[0]
        for shape_path in all_shapes
        if not cmds.getAttr(shape_path + '.intermediateObject')
    ))


def merge_group_poly(group_node):
    """
    对单个 group：收集 poly → polyUnite 合并 → 清编辑历史 → 删原组 → 重命名为组名。
    删历史必须在删组之前执行：polyUnite 的历史节点依赖输入 mesh。

    Args:
        group_node (str): 组节点全路径（由 main() 传入）

    Returns:
        str | None: 合并后新对象的名称，跳过时返回 None
    """
    group_short_name = group_node.split('|')[-1]

    print(f"\n--- 处理组: {group_short_name} ---")

    poly_list = collect_all_poly_meshes(group_node)

    if not poly_list:
        print(f"  [跳过] 组 '{group_short_name}' 下没有找到任何 poly mesh。")
        return None

    print(f"  找到 {len(poly_list)} 个 poly mesh:\n"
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
        print(f"  [注意] 场景中已存在名为 '{group_short_name}' 的对象，自动重命名为 '{final_name}'。")

    print(f"  合并完成，新对象: {final_name}")
    print(f"  [完成] 组 '{group_short_name}' 处理完毕，最终对象: {final_name}")
    return final_name


def main():
    """
    主入口：处理当前选中的所有 group 节点。
    """
    selection = cmds.ls(selection=True, long=False)

    if not selection:
        _error("请先选中一个或多个 group 节点，然后重新运行脚本。")
        return

    valid_groups = cmds.ls(selection, type='transform', long=True)
    invalid = sorted(set(selection) - set(
        g.split('|')[-1] for g in valid_groups))

    if invalid:
        for node in invalid:
            _warn(f"'{node}' 是 '{cmds.nodeType(node)}' 类型而非 transform，已跳过。")

    if not valid_groups:
        _error("选中的节点中没有任何 transform 类型节点。")
        return

    print("=" * 60)
    print(f"开始处理 {len(valid_groups)} 个组...")
    print("=" * 60)

    results = []
    errors = 0
    skipped = 0

    for group in valid_groups:
        try:
            result = merge_group_poly(group)
            if result:
                results.append(result)
            else:
                skipped += 1
        except Exception as e:
            errors += 1
            _error(f"处理组 '{group}' 时出错: {e}")
            traceback.print_exc()

    print("\n" + "=" * 60)
    print("处理完毕。")
    print(f"  成功合并: {len(results)} 个组")
    if skipped > 0:
        print(f"  跳过: {skipped} 个组（无 poly）")
    if errors > 0:
        print(f"  出错: {errors} 个组")
    if results:
        print(f"  最终生成对象: {', '.join(results)}")
        cmds.select(results, replace=True)
    print("=" * 60)


if __name__ == '__main__':
    main()
