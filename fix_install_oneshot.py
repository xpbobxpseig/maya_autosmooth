"""One-shot fix: paste this ENTIRE SCRIPT into Maya Script Editor (Python tab).
This bypasses Maya's drag-and-drop bytecode cache entirely.
"""
import sys, os, shutil

# ── 1. Prevent future .pyc cache problems ──
sys.dont_write_bytecode = True

# ── 2. Paths ──
src = r"F:/Claude_Workspace/maya_autosmooth/maya_haircard_autosmooth.py"
scripts_dir = r"C:\Users\Administrator\Documents\maya\2025\scripts"
dst = os.path.join(scripts_dir, "maya_haircard_autosmooth.py")

# ── 3. Purge __pycache__ completely ──
pycache = os.path.join(scripts_dir, "__pycache__")
if os.path.isdir(pycache):
    shutil.rmtree(pycache)
    print("Purged __pycache__")

# ── 4. Copy latest tool file ──
shutil.copy2(src, dst)
print(f"Copied tool → {dst}")

# ── 5. Delete old broken userSetup.py ──
usp = os.path.join(scripts_dir, "userSetup.py")
if os.path.exists(usp):
    os.remove(usp)
    print("Deleted old userSetup.py")

# ── 6. Add scripts dir to sys.path immediately ──
if scripts_dir not in sys.path:
    sys.path.insert(0, scripts_dir)
    print(f"Added to sys.path: {scripts_dir}")

# ── 7. Unload stale module if present ──
for _m in list(sys.modules):
    if "maya_haircard_autosmooth" in _m or _m == "install":
        del sys.modules[_m]
        print(f"Unloaded: {_m}")

# ── 8. Test import ──
try:
    import maya_haircard_autosmooth as _hcas
    print("✓ Import successful!")
except Exception as e:
    print(f"✗ Import failed: {e}")
    raise SystemExit(1)

# ── 9. Write CORRECT userSetup.py ──
_fwd = scripts_dir.replace("\\", "/")
_menu_cmd = (
    "import sys, os;"
    "_sd = '" + _fwd + "';"
    "sys.path.insert(0, _sd) if _sd not in sys.path else None;"
    "m='maya_haircard_autosmooth';"
    "exec('del sys.modules[m]') if m in sys.modules else None;"
    "import maya_haircard_autosmooth as _hcas;"
    "_hcas.show_ui()"
)

_user_setup_code = f'''# === BEGIN maya_haircard_autosmooth (auto-generated) ===
import sys, os
sys.dont_write_bytecode = True
_scripts_dir = "{_fwd}"
if os.path.isdir(_scripts_dir) and _scripts_dir not in sys.path:
    sys.path.insert(0, _scripts_dir)
import maya.cmds as cmds
def _hcas_build_menu():
    for _old in ("tony_menu", "tonyTeacherMenu"):
        if cmds.menu(_old, exists=True):
            cmds.deleteUI(_old)
    cmds.menu("tony_menu", label="托尼老师最爱", parent="MayaWindow", tearOff=True)
    cmds.menuItem(label="发片曲率优化", command="{_menu_cmd}", parent="tony_menu")
    cmds.menuItem(divider=True, parent="tony_menu")
    cmds.menuItem(label="帮助", command="import maya.cmds as _c; _c.confirmDialog(title='Help', message='Drag install.py into Maya viewport to install/update.', button=['OK'])", parent="tony_menu")
cmds.evalDeferred("_hcas_build_menu()")
# === END maya_haircard_autosmooth ===
'''

with open(usp, "w", encoding="utf-8") as f:
    f.write(_user_setup_code)
print(f"Created: {usp}")

# ── 10. Build menu RIGHT NOW ──
import maya.cmds as cmds
for _old in ("tony_menu", "tonyTeacherMenu"):
    if cmds.menu(_old, exists=True):
        cmds.deleteUI(_old)

cmds.menu("tony_menu", label="托尼老师最爱", parent="MayaWindow", tearOff=True)
cmds.menuItem(
    label="发片曲率优化",
    command=_menu_cmd,
    parent="tony_menu",
)
cmds.menuItem(divider=True, parent="tony_menu")
cmds.menuItem(
    label="帮助",
    command="import maya.cmds as _c; _c.confirmDialog(title='Help', message='Drag install.py into Maya viewport to install/update.', button=['OK'])",
    parent="tony_menu",
)
print("✓ Menu '托尼老师最爱' built!")
print("=" * 50)
print("DONE — click 托尼老师最爱 → 发片曲率优化  to open the tool.")
