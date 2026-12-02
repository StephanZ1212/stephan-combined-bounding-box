"""Properties for Combined Bounding Box.

* ``Scene.cbb_dimensions`` - live combined dimensions. It is a getter/setter
  property: reading returns the cached bounds, writing resizes the selection.
  It lives on the Scene so edits create normal undo steps (one per drag).
* ``WindowManager.cbb`` - resize mode, pivot and overlay toggle. These live on
  the WindowManager so toggling them never pollutes the undo history.
"""

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatVectorProperty, PointerProperty

from . import core


def _get_dimensions(self):
    if not core.state.initialized:
        core.update_cache(bpy.context)
    return core.state.dims if core.state.valid else (0.0, 0.0, 0.0)


def _set_dimensions(self, value):
    context = bpy.context
    settings = context.window_manager.cbb
    ok, message = core.resize_to(
        context, tuple(value), settings.resize_mode, settings.resize_pivot
    )
    core.state.message = message
    core.tag_redraw()


def _tag_redraw(self, context):
    core.tag_redraw()


def _on_follow_changed(self, context):
    core.update_cache(context)
    core.tag_redraw()


class CBB_Settings(bpy.types.PropertyGroup):
    resize_mode: EnumProperty(
        name="Resize Mode",
        description="How editing one dimension affects the selection",
        items=(
            ('PROPORTIONAL', "Proportional",
             "Apply the edited axis' scale factor to all three axes"),
            ('INDEPENDENT', "Independent",
             "Scale only the edited axis"),
        ),
        default='INDEPENDENT',
    )
    resize_pivot: EnumProperty(
        name="Resize Pivot",
        description="Point the selection scales around",
        items=(
            ('MEDIAN', "Median Point", "Center of the combined bounding box"),
            ('CURSOR', "3D Cursor", "Location of the 3D Cursor"),
            ('ACTIVE', "Active Object Origin", "Origin of the active object"),
            ('ORIGIN', "World Origin", "World origin (0, 0, 0)"),
        ),
        default='ACTIVE',
    )
    follow_rotation: BoolProperty(
        name="Follow Object Rotation",
        description="Single selection: orient the box (and the dimensions) with the object's own axes. "
                    "Off: use a box aligned with the world axes",
        default=True,
        update=_on_follow_changed,
    )
    show_overlay: BoolProperty(
        name="Show Bounding Box & Dimensions",
        description="Draw the combined bounding box and its X/Y/Z dimensions in the 3D Viewport",
        default=True,
        update=_tag_redraw,
    )


classes = (CBB_Settings,)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.cbb = PointerProperty(type=CBB_Settings)
    bpy.types.Scene.cbb_dimensions = FloatVectorProperty(
        name="Dimensions",
        description="Live world-space size of the combined bounding box. Edit to resize the selection",
        size=3,
        subtype='XYZ_LENGTH',
        unit='LENGTH',
        min=0.0001,
        precision=3,
        get=_get_dimensions,
        set=_set_dimensions,
    )


def unregister():
    del bpy.types.Scene.cbb_dimensions
    del bpy.types.WindowManager.cbb
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
