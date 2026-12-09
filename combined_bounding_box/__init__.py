bl_info = {
    "name": "Combined Bounding Box",
    "author": "Stephan A",
    "version": (0, 2, 2),
    "blender": (5, 2, 0),
    "location": "3D Viewport > Sidebar (N) > Item > Combined Bounding Box",
    "description": "Read and resize the combined bounding box of the selected "
                   "mesh objects in real time, with a viewport overlay",
    "category": "Object",
}

import importlib
import sys

import bpy

# Blender may execute this file while parts of an earlier copy are still loaded:
#  * installing a newer zip over an older copy re-executes this file inside the
#    already loaded package (the globals still belong to the OLD release);
#  * after a failed enable Blender drops the package module but leaves its
#    submodules in sys.modules, and the next import would silently reuse them.
# So: remove an old registration first, and reload every submodule that was
# already loaded instead of assuming which ones existed.
_stale = any(_name.startswith(__name__ + ".") for _name in sys.modules)
if "unregister" in globals():
    try:
        unregister()
    except Exception:
        pass

from . import core, handlers, ops, overlay, properties, ui  # noqa: E402

if _stale:
    for _module in (core, properties, ops, overlay, handlers, ui):
        importlib.reload(_module)


def register():
    properties.register()
    ops.register()
    overlay.register()
    handlers.register()
    ui.register()
    core.state.reset()
    core.update_cache(bpy.context)


def unregister():
    ui.unregister()
    handlers.unregister()
    overlay.unregister()
    ops.unregister()
    properties.unregister()
    core.state.reset()
