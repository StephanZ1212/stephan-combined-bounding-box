"""Properties for Combined Bounding Box.

* ``Scene.cbb_dimensions`` - live dimensions of the editable box. Getter/setter
  property: reading returns the cached box, writing resizes the selection. It
  lives on the Scene so edits create normal undo steps (one per drag).
* ``Object.cbb_dimensions`` - live local dimensions of ONE object, used by the
  Advanced list. Writing resizes only that object. It lives on the Object so
  edits are undoable too.
* ``WindowManager.cbb`` - resize mode, pivot, toggles and the Advanced drawer
  state. These live on the WindowManager so they never pollute the undo history.

Because the dimension properties are computed on read, passive syncing never
triggers the resize callbacks (no recursion guard is needed).
"""

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatVectorProperty, IntProperty, PointerProperty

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


def _get_object_dimensions(self):
    try:
        return core.object_local_dims(self, bpy.context.evaluated_depsgraph_get())
    except (AttributeError, RuntimeError, ReferenceError):
        return core.object_local_dims(self)


def _set_object_dimensions(self, value):
    context = bpy.context
    settings = context.window_manager.cbb
    ok, message = core.resize_object(context, self, tuple(value), settings.resize_mode)
    core.state.message = message
    core.tag_redraw()


def _tag_redraw(self, context):
    core.tag_redraw()


def _on_orientation_changed(self, context):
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
            ('ACTIVE', "Active Object Origin", "Origin of the active (last selected) object"),
            ('MEDIAN', "Median Point", "Center of the combined bounding box"),
            ('CURSOR', "3D Cursor", "Location of the 3D Cursor"),
            ('ORIGIN', "World Origin", "World origin (0, 0, 0)"),
        ),
        default='ACTIVE',
    )
    show_overlay: BoolProperty(
        name="Show Bounding Box & Dimensions",
        description="Draw the bounding box and its X/Y/Z dimensions in the 3D Viewport",
        default=True,
        update=_tag_redraw,
    )
    follow_rotation: BoolProperty(
        name="Follow Object Rotation",
        description="Single selection: orient the box (and the dimensions) with the object's own axes. "
                    "Off: use a box aligned with the world axes",
        default=True,
        update=_on_orientation_changed,
    )
    show_advanced: BoolProperty(
        name="Advanced",
        description="Show the advanced options for multiple selected meshes",
        default=False,
    )
    follow_active_rotation: BoolProperty(
        name="Follow Active Selection Rotation",
        description="Multi selection: align the global box (and its dimensions) with the rotation "
                    "of the active / last selected object instead of the world axes",
        default=False,
        update=_on_orientation_changed,
    )
    tight_world_bounds: BoolProperty(
        name="Tight Mesh Bounds",
        description="Multi selection: measure the global box from the real outermost mesh points along "
                    "the box axes, so an object with a local rotation does not add its rotated local box. "
                    "Off: use each object's local bounding box corners",
        default=True,
        update=_on_orientation_changed,
    )
    label_decimals: IntProperty(
        name="Viewport Decimals",
        description="Maximum number of decimals shown in the X/Y/Z dimension labels of the 3D Viewport "
                    "(trailing zeros are dropped)",
        default=3,
        min=0,
        max=6,
        update=_tag_redraw,
    )


classes = (CBB_Settings,)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.cbb = PointerProperty(type=CBB_Settings)
    bpy.types.Scene.cbb_dimensions = FloatVectorProperty(
        name="Dimensions",
        description="Live size of the bounding box. Edit to resize the selection",
        size=3,
        subtype='XYZ_LENGTH',
        unit='LENGTH',
        min=0.0001,
        precision=3,
        get=_get_dimensions,
        set=_set_dimensions,
    )
    bpy.types.Object.cbb_dimensions = FloatVectorProperty(
        name="Dimensions",
        description="Live local size of this object. Edit to resize only this object",
        size=3,
        subtype='XYZ_LENGTH',
        unit='LENGTH',
        min=0.0001,
        precision=3,
        get=_get_object_dimensions,
        set=_set_object_dimensions,
    )


def unregister():
    del bpy.types.Object.cbb_dimensions
    del bpy.types.Scene.cbb_dimensions
    del bpy.types.WindowManager.cbb
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
