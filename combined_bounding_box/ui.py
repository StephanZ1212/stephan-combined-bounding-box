"""Sidebar panel: 3D Viewport > N > Item > Combined Bounding Box.

Blender has no stable API to inject controls into the built-in Transform
panel, so this is a separate panel registered after it (directly below).
"""

import textwrap

import bpy

from . import core


def _wrapped_label(layout, text, icon='NONE', width=34):
    col = layout.column(align=True)
    for i, line in enumerate(textwrap.wrap(text, width)):
        col.label(text=line, icon=icon if i == 0 else 'NONE')


class VIEW3D_PT_combined_bounding_box(bpy.types.Panel):
    bl_label = "Combined Bounding Box"
    bl_idname = "VIEW3D_PT_combined_bounding_box"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Item"
    bl_context = "objectmode"

    def draw(self, context):
        layout = self.layout
        settings = context.window_manager.cbb
        st = core.state
        valid = st.valid

        if valid:
            layout.label(text="Selected Objects:  %d" % st.count)
            if st.mode == 'SINGLE':
                layout.label(text="Box: Local (follows the object)")
            else:
                layout.label(text="Box: Global (world axes)")
        else:
            layout.label(text=core.MSG_NO_MESH, icon='INFO')

        layout.separator(factor=0.5)
        layout.label(text="Viewport Overlay")
        layout.prop(settings, "show_overlay")

        layout.separator(factor=0.5)
        layout.label(text="Dimensions (Local)" if st.mode == 'SINGLE' else "Dimensions (Global)")
        col = layout.column(align=True)
        col.use_property_split = True
        col.use_property_decorate = False
        col.enabled = valid
        for index, axis in enumerate("XYZ"):
            col.prop(context.scene, "cbb_dimensions", index=index, text=axis)

        if valid and st.mode == 'MULTI' and settings.show_overlay:
            _wrapped_label(layout, "Thin blue boxes show each object's local box. Only the global box is edited.",
                           icon='INFO')

        if st.message:
            _wrapped_label(layout, st.message, icon='ERROR')

        layout.separator(factor=0.5)
        layout.label(text="Resize Mode")
        layout.row().prop(settings, "resize_mode", expand=True)

        layout.label(text="Resize Pivot")
        layout.prop(settings, "resize_pivot", text="")


classes = (VIEW3D_PT_combined_bounding_box,)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
