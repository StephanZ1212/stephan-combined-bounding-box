"""Operators (UI helpers only)."""

import bpy

from . import core


class CBB_OT_toggle_object_row(bpy.types.Operator):
    """Expand or collapse the dimension editor of one selected object"""

    bl_idname = "cbb.toggle_object_row"
    bl_label = "Show / Hide Object Dimensions"
    bl_options = {'INTERNAL'}

    uid: bpy.props.IntProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        core.expanded_uids.symmetric_difference_update({self.uid})
        core.tag_redraw()
        return {'FINISHED'}


classes = (CBB_OT_toggle_object_row,)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
