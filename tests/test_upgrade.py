"""Upgrade-in-place: re-executing __init__.py in an already loaded package.

This is what Blender does when a newer zip is installed over an older version
that is still loaded in the session. Run:

    blender -b --factory-startup --python tests/test_upgrade.py
"""
import importlib
import os
import shutil
import sys
import tempfile

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG_SRC = os.path.join(ROOT, "combined_bounding_box")

# __init__ of an older release: it has no `ops` module.
OLD_INIT = """
bl_info = {"name": "Combined Bounding Box", "author": "x", "version": (0, 0, 2),
           "blender": (5, 2, 0), "category": "Object"}
import bpy
if "core" in locals():
    import importlib
    for _module in (core, properties, overlay, handlers, ui):
        importlib.reload(_module)
else:
    from . import core, handlers, overlay, properties, ui

def register():
    properties.register()
    overlay.register()
    handlers.register()
    ui.register()

def unregister():
    ui.unregister()
    handlers.unregister()
    overlay.unregister()
    properties.unregister()
"""

failures = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ((" -> " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


tmp = tempfile.mkdtemp()
dest = os.path.join(tmp, "combined_bounding_box")
shutil.copytree(PKG_SRC, dest, ignore=shutil.ignore_patterns("__pycache__"))
new_init = open(os.path.join(dest, "__init__.py"), encoding="utf-8").read()
open(os.path.join(dest, "__init__.py"), "w", encoding="utf-8").write(OLD_INIT)
sys.path.insert(0, tmp)

import combined_bounding_box as pkg  # the "old" release, loaded and enabled

pkg.register()
check("old release registered", hasattr(bpy.types.Scene, "cbb_dimensions"))

# install the new zip over it: files replaced, then the module is re-executed
open(os.path.join(dest, "__init__.py"), "w", encoding="utf-8").write(new_init)
try:
    importlib.reload(pkg)
    check("upgrade reload does not raise", True)
except Exception as exc:  # NameError before the fix
    check("upgrade reload does not raise", False, repr(exc))
    print("\nFAILURES:", failures)
    sys.exit(1)

try:
    pkg.register()
    check("register after upgrade", hasattr(bpy.types.Scene, "cbb_dimensions") and hasattr(pkg, "ops"))
except Exception as exc:
    check("register after upgrade", False, repr(exc))

# reinstalling the same version while it is enabled
try:
    importlib.reload(pkg)
    pkg.register()
    check("reinstall over an enabled copy", hasattr(bpy.types.Scene, "cbb_dimensions"))
except Exception as exc:
    check("reinstall over an enabled copy", False, repr(exc))

try:
    pkg.unregister()
    check("clean unregister", not hasattr(bpy.types.Scene, "cbb_dimensions"))
except Exception as exc:
    check("clean unregister", False, repr(exc))

# After a failed enable Blender drops the package module but leaves its submodules
# in sys.modules. A later install imports a fresh package: it must not reuse them.
del sys.modules["combined_bounding_box"]
sys.modules["combined_bounding_box.properties"].register = lambda: None   # stands for stale old code
try:
    import combined_bounding_box as pkg2
    check("stale submodules are reloaded on a fresh import", pkg2.properties.register.__name__ == "register",
          pkg2.properties.register)
    pkg2.register()
    check("all properties registered after the fresh import",
          hasattr(bpy.types.Scene, "cbb_dimensions") and hasattr(bpy.types.Object, "cbb_dimensions"))
    pkg2.unregister()
except Exception as exc:
    check("fresh import with stale submodules", False, repr(exc))

shutil.rmtree(tmp, ignore_errors=True)
print("\nFAILURES:", failures if failures else "none")
sys.exit(1 if failures else 0)
