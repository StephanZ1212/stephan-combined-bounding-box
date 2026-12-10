"""Automatic real-time sync (no refresh button).

depsgraph_update_post keeps the cached bounds current for selection and
transform changes, frame_change_post covers keyframe animation / playback /
scrubbing, bpy.msgbus covers active object / mode / unit changes and
undo/redo re-reads the bounds after the scene was restored.
"""

import bpy
from bpy.app.handlers import persistent

from . import core

_owner = object()


def _refresh():
    if core.update_cache(bpy.context):
        core.tag_redraw()


def _geometry_updated(depsgraph):
    for update in depsgraph.updates:
        if update.is_updated_geometry:
            return True
    return False


@persistent
def _on_depsgraph_update(scene, depsgraph):
    if not (
        depsgraph.id_type_updated('OBJECT')
        or depsgraph.id_type_updated('MESH')
        or depsgraph.id_type_updated('SCENE')
        or depsgraph.id_type_updated('COLLECTION')
    ):
        return
    if _geometry_updated(depsgraph):
        core.invalidate_geometry()
    _refresh()


@persistent
def _on_undo_redo(*args):
    core.invalidate_geometry()
    _refresh()


@persistent
def _on_frame_change(*args):
    core.invalidate_geometry()   # animated shape keys / modifiers may deform the mesh
    _refresh()


def _on_msgbus():
    _refresh()


def _on_units():
    core.tag_redraw()


def _subscribe():
    bpy.msgbus.clear_by_owner(_owner)
    keys = (
        (bpy.types.LayerObjects, "active"),
        (bpy.types.Object, "mode"),
    )
    for key in keys:
        try:
            bpy.msgbus.subscribe_rna(key=key, owner=_owner, args=(), notify=_on_msgbus)
        except (TypeError, ValueError, RuntimeError):
            pass
    for prop in ("system", "scale_length", "length_unit"):
        try:
            bpy.msgbus.subscribe_rna(
                key=(bpy.types.UnitSettings, prop), owner=_owner, args=(), notify=_on_units
            )
        except (TypeError, ValueError, RuntimeError):
            pass


@persistent
def _on_load_post(*args):
    core.state.reset()
    core.invalidate_geometry()
    _subscribe()
    _refresh()


def register():
    bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph_update)
    bpy.app.handlers.undo_post.append(_on_undo_redo)
    bpy.app.handlers.redo_post.append(_on_undo_redo)
    bpy.app.handlers.frame_change_post.append(_on_frame_change)
    bpy.app.handlers.load_post.append(_on_load_post)
    _subscribe()


def unregister():
    core.invalidate_geometry()
    bpy.msgbus.clear_by_owner(_owner)
    for handler_list, fn in (
        (bpy.app.handlers.depsgraph_update_post, _on_depsgraph_update),
        (bpy.app.handlers.undo_post, _on_undo_redo),
        (bpy.app.handlers.redo_post, _on_undo_redo),
        (bpy.app.handlers.frame_change_post, _on_frame_change),
        (bpy.app.handlers.load_post, _on_load_post),
    ):
        if fn in handler_list:
            handler_list.remove(fn)
