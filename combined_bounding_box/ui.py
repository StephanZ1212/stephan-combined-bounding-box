"""Sidebar panel: 3D Viewport > N > Item > Combined Bounding Box.

Blender has no stable API to inject controls into the built-in Transform
panel, so this is a separate panel registered after it (directly below).
"""

import textwrap

import bpy

from . import core

MAX_LIST_ROWS = 100


def _wrapped_label(layout, text, icon='NONE', width=34):
    col = layout.column(align=True)
    for i, line in enumerate(textwrap.wrap(text, width)):
        col.label(text=line, icon=icon if i == 0 else 'NONE')


def _property_split_column(layout):
    col = layout.column(align=True)
    col.use_property_split = True
    col.use_property_decorate = False
    return col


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

        self._draw_selection(layout, st)
        self._draw_overlay(layout, settings, st)
        self._draw_dimensions(layout, context, settings, st)
        self._draw_transform_settings(layout, settings)
        if st.valid:
            self._draw_advanced(layout, settings, st)

    # -- sections ---------------------------------------------------------

    def _draw_selection(self, layout, st):
        box = layout.box()
        if not st.valid:
            box.label(text=core.MSG_NO_MESH, icon='INFO')
        elif st.count == 1:
            box.label(text="Selected: 1 Mesh (%s)" % st.items[0][0], icon='MESH_CUBE')
        else:
            box.label(text="Selected: %d Meshes" % st.count, icon='MESH_CUBE')

    def _draw_overlay(self, layout, settings, st):
        layout.separator(factor=0.5)
        col = layout.column(align=True)
        col.label(text="Viewport Overlay")
        col.prop(settings, "show_overlay")
        if st.valid and st.count == 1:
            col.prop(settings, "follow_rotation")

    def _draw_dimensions(self, layout, context, settings, st):
        layout.separator(factor=0.5)
        layout.label(text="Global Dimensions" if st.count >= 2 else "Dimensions")
        box = layout.box()
        col = _property_split_column(box)
        col.enabled = st.valid
        for index, axis in enumerate("XYZ"):
            col.prop(context.scene, "cbb_dimensions", index=index, text=axis)

        if st.valid:
            if not st.oriented:
                axes = "world"
            elif st.mode == 'SINGLE':
                axes = "object (local)"
            else:
                axes = "active object"
            row = box.row()
            row.active = False
            row.label(text="Axes: %s" % axes)
            if st.obj_boxes and settings.show_overlay:
                _wrapped_label(
                    box, "Thin blue boxes mark each object. Only the global box is edited.",
                    icon='INFO',
                )
        if st.message:
            _wrapped_label(box, st.message, icon='ERROR')

    def _draw_transform_settings(self, layout, settings):
        layout.separator(factor=0.5)
        layout.label(text="Resize Mode")
        box = layout.box()
        row = box.row(align=True)
        row.prop(settings, "resize_mode", expand=True)   # Proportional | Independent, side by side

        layout.separator(factor=0.5)
        layout.label(text="Resize Pivot")
        box = layout.box()
        box.prop(settings, "resize_pivot", text="")

    def _draw_advanced(self, layout, settings, st):
        layout.separator(factor=0.5)
        box = layout.box()
        box.prop(
            settings, "show_advanced", text="Advanced", emboss=False,
            icon='TRIA_DOWN' if settings.show_advanced else 'TRIA_RIGHT',
        )
        if not settings.show_advanced:
            return

        multi = st.count >= 2
        if multi:   # these only make sense for several meshes
            box.prop(settings, "follow_active_rotation")
            box.prop(settings, "tight_world_bounds")
        box.prop(settings, "label_decimals")   # always available, also for a single mesh
        if not multi:
            return

        box.separator(factor=0.5)
        box.label(text="Selected Objects (%d)" % len(st.items))

        shown = 0
        for name, uid in st.items:
            if shown >= MAX_LIST_ROWS:
                break
            ob = bpy.data.objects.get(name)
            if ob is None:
                continue
            shown += 1
            expanded = uid in core.expanded_uids
            row_box = box.box()
            label = ob.name if ob.data is None else "%s (%s)" % (ob.name, ob.data.name)
            op = row_box.operator(
                "cbb.toggle_object_row", text=label, emboss=False,
                icon='TRIA_DOWN' if expanded else 'TRIA_RIGHT',
            )
            op.uid = uid
            if expanded:
                col = _property_split_column(row_box)
                for index, axis in enumerate("XYZ"):
                    col.prop(ob, "cbb_dimensions", index=index, text=axis)
        if len(st.items) > shown:
            box.label(text="... and %d more" % (len(st.items) - shown))


classes = (VIEW3D_PT_combined_bounding_box,)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
