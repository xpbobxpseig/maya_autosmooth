"""Maya Hair Card Auto-Smooth - Installer v2.

Drag this file into the Maya viewport to install.
Copies the tool to Maya's scripts directory, creates a userSetup.py entry,
and builds a top-level "托尼老师最爱" menu.
"""

# Version marker — if install output does NOT show "installer v2",
# Maya is executing a cached/stale copy. Run this in Maya Script Editor first:
#   import sys; [sys.modules.pop(k, None) for k in list(sys.modules) if k in ('install', 'maya_haircard_autosmooth')]
INSTALLER_VERSION = 2

import os
import shutil
import sys

# Prevent Maya/Python from writing .pyc bytecode files that can shadow
# updated .py sources after reinstallation.
sys.dont_write_bytecode = True

print(f"[installer v{INSTALLER_VERSION}] Starting...")


def get_maya_scripts_dir():
    """Get Maya user scripts directory. Tries multiple possible paths."""
    home = os.path.expanduser("~")

    # Possible paths for Maya documents (handles localized "Documents" on Windows)
    candidates = []
    for docs_name in ("Documents", "My Documents", "文档"):
        p = os.path.join(home, docs_name, "maya")
        if os.path.isdir(p):
            candidates.append(p)

    # Also try MAYA_APP_DIR env var
    maya_app_dir = os.environ.get("MAYA_APP_DIR", "")
    if maya_app_dir and os.path.isdir(maya_app_dir):
        candidates.append(maya_app_dir)

    if not candidates:
        raise RuntimeError(
            f"Maya documents directory not found. Checked: ~/Documents/maya, "
            f"~/My Documents/maya, ~/文档/maya, $MAYA_APP_DIR"
        )

    # Use the first valid candidate
    maya_dir = candidates[0]

    versions = sorted(
        [d for d in os.listdir(maya_dir) if os.path.isdir(os.path.join(maya_dir, d))],
        reverse=True,
    )
    if not versions:
        raise RuntimeError(f"No Maya version directories found in: {maya_dir}")

    return os.path.join(maya_dir, versions[0], "scripts")


def install(source_dir=None):
    """Install the tool to Maya's scripts directory.

    Args:
        source_dir: Directory containing maya_haircard_autosmooth.py.
                    Auto-detected if None.
    """
    if source_dir is None:
        # Strategy 1: __file__ (available when imported as module)
        try:
            source_dir = os.path.dirname(os.path.abspath(__file__))
        except NameError:
            pass

    if source_dir is None:
        # Strategy 2: search for the tool file, preferring dirs with install.py too
        import sys

        candidates = []
        for p in sys.path:
            if not os.path.isdir(p):
                continue
            has_tool = os.path.isfile(os.path.join(p, "maya_haircard_autosmooth.py"))
            has_installer = os.path.isfile(os.path.join(p, "install.py"))
            if has_tool:
                # Prefer the source directory (has both files) over installed-only
                candidates.append((0 if has_installer else 1, p))
        if candidates:
            candidates.sort()
            source_dir = candidates[0][1]

    if source_dir is None:
        # Strategy 3: extract actual file path from call stack
        import traceback

        for frame in traceback.extract_stack():
            if frame.filename.endswith("install.py") and os.path.isfile(frame.filename):
                source_dir = os.path.dirname(os.path.abspath(frame.filename))
                break

    if source_dir is None:
        # Strategy 4: Maya exec context — try __main__.__file__
        import __main__

        mf = getattr(__main__, "__file__", None)
        if mf and os.path.isfile(mf):
            d = os.path.dirname(os.path.abspath(mf))
            if os.path.isfile(os.path.join(d, "maya_haircard_autosmooth.py")):
                source_dir = d

    if source_dir is None:
        # Strategy 5: check cwd and common paths (for exec() / Script Editor)
        cwd = os.getcwd()
        if os.path.isfile(os.path.join(cwd, "maya_haircard_autosmooth.py")):
            source_dir = cwd

    if source_dir is None:
        raise RuntimeError(
            "Cannot locate source directory. "
            "Pass source_dir explicitly: install(source_dir='/path/to/tool')"
        )

    script_dir = get_maya_scripts_dir()
    os.makedirs(script_dir, exist_ok=True)

    # Purge Python bytecode cache so Maya loads the updated .py, not the stale .pyc
    pycache = os.path.join(script_dir, "__pycache__")
    if os.path.isdir(pycache):
        for f in os.listdir(pycache):
            if "maya_haircard_autosmooth" in f:
                os.remove(os.path.join(pycache, f))
                print(f"Purged cache: {f}")

    # Copy tool file
    src = os.path.join(source_dir, "maya_haircard_autosmooth.py")
    dst = os.path.join(script_dir, "maya_haircard_autosmooth.py")
    shutil.copy2(src, dst)
    print(f"Installed: {dst}")

    # Ensure scripts directory is in Python path RIGHT NOW (userSetup
    # only runs on Maya startup; this fixes the "No module" error when
    # the menu is used immediately after install).
    import sys
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
        print(f"Added to sys.path: {script_dir}")

    # Update or create userSetup.py
    user_setup = os.path.join(script_dir, "userSetup.py")
    # Inject the ACTUAL scripts directory (get_maya_scripts_dir already
    # handled Chinese "文档" vs "Documents" localization).
    # Use forward slashes — Python on Windows handles them fine, and they
    # avoid all issues with raw-string/escape interaction in generated code.
    _script_dir = script_dir.replace("\\", "/")
    # Build menu-item command with embedded scripts path
    menu_cmd = (
        "import sys, os;"
        "_sd = '" + _script_dir + "';"
        "sys.path.insert(0, _sd) if _sd not in sys.path else None;"
        "m='maya_haircard_autosmooth';"
        "exec('del sys.modules[m]') if m in sys.modules else None;"
        "import maya_haircard_autosmooth as _hcas;"
        "_hcas.show_ui()"
    )
    menu_code = (
        "# === BEGIN maya_haircard_autosmooth (auto-generated, do not edit manually) ===\n"
        "import sys, os\n"
        "\n"
        "sys.dont_write_bytecode = True\n"
        "\n"
        '_scripts_dir = "' + _script_dir + '"\n'
        "if os.path.isdir(_scripts_dir) and _scripts_dir not in sys.path:\n"
        "    sys.path.insert(0, _scripts_dir)\n"
        "\n"
        "import maya.cmds as cmds\n"
        "import maya.utils\n"
        "\n"
        "def _hcas_build_menu():\n"
        '    """Build menu. Called via executeDeferred when Maya UI is ready."""\n'
        '    for old in ("tony_menu", "tonyTeacherMenu"):\n'
        "        if cmds.menu(old, exists=True):\n"
        "            cmds.deleteUI(old)\n"
        '    cmds.menu("tony_menu", label="托尼老师最爱", parent="MayaWindow", tearOff=True)\n'
        "    cmds.menuItem(\n"
        '        label="发片曲率优化",\n'
        '        command="' + menu_cmd.replace('\\', '\\\\').replace('"', '\\"') + '",\n'
        '        parent="tony_menu",\n'
        "    )\n"
        '    cmds.menuItem(divider=True, parent="tony_menu")\n'
        "    cmds.menuItem(\n"
        '        label="帮助",\n'
        '        command="import maya.cmds as _c; _c.confirmDialog(title=\'帮助\', message=\'拖拽 install.py 到 Maya 视口即可安装/更新。\', button=[\'OK\'])",\n'
        '        parent="tony_menu",\n'
        "    )\n"
        "\n"
        "maya.utils.executeDeferred(_hcas_build_menu)\n"
        "# === END maya_haircard_autosmooth ===\n"
    )

    if os.path.exists(user_setup):
        with open(user_setup, "r", encoding="utf-8") as f:
            content = f.read()
        # Marker-based update: if our block already exists with the CORRECT
        # command, skip. If the block exists but is stale, or the block is
        # absent entirely, replace/insert it safely.
        BEGIN_MARKER = "# === BEGIN maya_haircard_autosmooth"
        END_MARKER = "# === END maya_haircard_autosmooth"
        if BEGIN_MARKER in content and "maya.utils.executeDeferred" in content:
            print(f"Already up-to-date: {user_setup}")
        elif BEGIN_MARKER in content and END_MARKER in content:
            # Replace stale block
            pre = content[:content.index(BEGIN_MARKER)]
            post = content[content.index(END_MARKER) + len(END_MARKER):]
            new_content = pre + menu_code + post
            with open(user_setup, "w", encoding="utf-8") as f:
                f.write(new_content)
            print(f"Updated (replaced stale block): {user_setup}")
        else:
            # No block found — append safely
            with open(user_setup, "a", encoding="utf-8") as f:
                f.write("\n" + menu_code)
            print(f"Updated (appended): {user_setup}")
    else:
        with open(user_setup, "w", encoding="utf-8") as f:
            f.write(menu_code)
        print(f"Created: {user_setup}")

    # Build menu immediately
    import maya.cmds as cmds
    try:
        # Remove any old menu artefacts from previous installer versions
        for _old_name in ("tony_menu", "tonyTeacherMenu"):
            if cmds.menu(_old_name, exists=True):
                cmds.deleteUI(_old_name)
        cmds.menu(
            "tony_menu",
            label="托尼老师最爱",
            parent="MayaWindow",
            tearOff=True,
        )
        cmds.menuItem(
            label="发片曲率优化",
            command=(
                f"import sys, os;"
                f"_sd = '{_script_dir}';"
                f"sys.path.insert(0, _sd) if _sd not in sys.path else None;"
                f"m='maya_haircard_autosmooth';"
                f"exec('del sys.modules[m]') if m in sys.modules else None;"
                f"import maya_haircard_autosmooth as _hcas;"
                f"_hcas.show_ui()"
            ),
            parent="tony_menu",
        )
        print("Menu '托尼老师最爱' built successfully!")
    except Exception as e:
        print(f"Menu build error (will retry on restart): {e}")

    print("\nInstallation complete! Use the '托尼老师最爱' menu to open the tool.")


def onMayaDroppedPythonFile(obj):
    """Maya drag-and-drop entry point. Called when the .py file is dropped into the viewport."""
    try:
        install()
    except Exception as e:
        import maya.cmds as cmds
        cmds.warning(f"Install failed: {e}")
        print(f"Install failed: {e}")
    return True


if __name__ == "__main__":
    # Auto-install when run directly (python install.py), where __file__ is available.
    # When exec'd in Maya Script Editor, __file__ is missing — tell user to call manually.
    try:
        _has_file = __file__ is not None
    except NameError:
        _has_file = False

    if _has_file:
        try:
            install()
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"Auto-install failed: {e}")
    else:
        print(
            "[installer v2] Running in Maya Script Editor — __file__ not available.\n"
            "  Call install() manually with explicit path:\n"
            '  install(source_dir=r"F:/Claude_Workspace/maya_autosmooth")\n'
            "Or use drag-and-drop (Maya will call onMayaDroppedPythonFile)."
        )
