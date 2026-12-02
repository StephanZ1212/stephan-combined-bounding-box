bl_info = {
    "name": "Combined Bounding Box",
    "author": "Stephan A",
    "version": (0, 0, 2),
    "blender": (5, 2, 0),
    "location": "3D Viewport > Sidebar (N) > Item > Combined Bounding Box",
    "description": "Read and resize the combined bounding box of the selected "
                   "mesh objects in real time, with a viewport overlay",
    "category": "Object",
}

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
    core.state.reset()
    core.update_cache(bpy.context)


def unregister():
    ui.unregister()
    handlers.unregister()
    overlay.unregister()
    properties.unregister()
    core.state.reset()
