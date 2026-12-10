"""Headless tests. Run:

    blender -b --factory-startup --python tests/test_addon.py
"""
import math
import os
import sys

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import combined_bounding_box as cbb  # noqa: E402
from combined_bounding_box import core  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ((" -> " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


def near(a, b, tol=1e-4):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


_registered = False


def reset_scene():
    global _registered
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if not _registered:
        cbb.register()
        _registered = True
    core.state.reset()


def cube(location=(0, 0, 0), size=2.0):
    bpy.ops.mesh.primitive_cube_add(size=size, location=location)
    return bpy.context.active_object


def select(*objs):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    if objs:
        bpy.context.view_layer.objects.active = objs[-1]
    bpy.context.view_layer.update()
    core.update_cache(bpy.context)


def world_dims(objs):
    lo, hi, _ = core.world_bounds(objs, bpy.context.evaluated_depsgraph_get())
    return tuple(hi[i] - lo[i] for i in range(3))


def settings():
    return bpy.context.window_manager.cbb


def set_dims(values):
    bpy.context.scene.cbb_dimensions = values
    bpy.context.view_layer.update()


def dims():
    return tuple(bpy.context.scene.cbb_dimensions)


# A: single cube, independent
reset_scene()
check("DEF defaults independent + active pivot", settings().resize_mode == "INDEPENDENT" and settings().resize_pivot == "ACTIVE", (settings().resize_mode, settings().resize_pivot))
check("DEF v0.2.0 defaults", settings().follow_rotation and not settings().follow_active_rotation and not settings().show_advanced and settings().show_overlay)
check("DEF no marker rotation option", not hasattr(settings(), "marker_follow_rotation"))
check("DEF tight mesh bounds on by default", settings().tight_world_bounds)
check("DEF viewport decimals default 3 and renamed option", settings().label_decimals == 3 and hasattr(settings(), "follow_active_rotation") and not hasattr(settings(), "follow_last_rotation"))
c = cube()
select(c)
check("A1 dims read", near(dims(), (2, 2, 2)), dims())
settings().resize_mode = 'INDEPENDENT'
set_dims((4, 2, 2))
check("A2 independent X", near(dims(), (4, 2, 2)), dims())
check("A3 scale", near(c.scale, (2, 1, 1)), tuple(c.scale))

# A: proportional
settings().resize_mode = 'PROPORTIONAL'
set_dims((8, 2, 2))
check("A4 proportional factor 2 on all axes", near(dims(), (8, 4, 4)), dims())

# B: multi-object, preserve spacing, median pivot
reset_scene()
a = cube((0, 0, 0)); b = cube((4, 0, 0)); d = cube((0, 3, 2), size=1.0)
select(a, b, d)
expected = world_dims([a, b, d])
check("B1 combined dims", near(dims(), expected), dims())
check("B2 not a sum", not near(dims(), (5, 5, 5)))
before = core.world_bounds([a, b, d], bpy.context.evaluated_depsgraph_get())
settings().resize_mode = 'PROPORTIONAL'
settings().resize_pivot = 'MEDIAN'
mid_before = (before[0] + before[1]) * 0.5
set_dims((dims()[0] * 2, dims()[1], dims()[2]))
after = core.world_bounds([a, b, d], bpy.context.evaluated_depsgraph_get())
mid_after = (after[0] + after[1]) * 0.5
check("B3 doubled", near(dims(), tuple(e * 2 for e in expected)), dims())
check("B4 median stays", near(mid_before, mid_after), (mid_before, mid_after))
check("B5 spacing doubled", abs((b.location - a.location).x - 8.0) < 1e-4, (b.location - a.location))

# C: pivots
reset_scene()
o = cube((5, 0, 0)); select(o)
settings().resize_mode = 'INDEPENDENT'
settings().resize_pivot = 'ORIGIN'
set_dims((4, 2, 2))
check("C1 world origin pivot", abs(o.location.x - 10.0) < 1e-4, tuple(o.location))
reset_scene()
o = cube((5, 0, 0)); select(o)
bpy.context.scene.cursor.location = (0, 0, 0)
settings().resize_mode = 'INDEPENDENT'
settings().resize_pivot = 'CURSOR'
set_dims((4, 2, 2))
check("C2 cursor pivot", abs(o.location.x - 10.0) < 1e-4, tuple(o.location))
reset_scene()
o1 = cube((5, 0, 0)); o2 = cube((9, 0, 0)); select(o2, o1)
settings().resize_mode = 'INDEPENDENT'
settings().resize_pivot = 'ACTIVE'
w = dims()
set_dims((w[0] * 2, w[1], w[2]))
check("C3 active pivot keeps active origin", abs(o1.location.x - 5.0) < 1e-4 and abs(o2.location.x - 13.0) < 1e-4,
      (tuple(o1.location), tuple(o2.location)))

# D: hierarchy, no double scaling
reset_scene()
p = cube((0, 0, 0)); ch = cube((4, 0, 0)); ch.parent = p
ch.matrix_parent_inverse = p.matrix_world.inverted()
select(p, ch)
expected = world_dims([p, ch])
settings().resize_mode = 'PROPORTIONAL'; settings().resize_pivot = 'MEDIAN'
set_dims((dims()[0] * 2, dims()[1], dims()[2]))
check("D1 parent+child no double scale", near(dims(), tuple(e * 2 for e in expected)), dims())
reset_scene()
p = cube((0, 0, 0)); ch = cube((4, 0, 0)); ch.parent = p
ch.matrix_parent_inverse = p.matrix_world.inverted()
bpy.context.view_layer.update()
child_world = ch.matrix_world.copy()
select(p)
settings().resize_mode = 'INDEPENDENT'
set_dims((6, 2, 2))
bpy.context.view_layer.update()
check("D2 unselected child keeps world transform", all(abs(x - y) < 1e-4 for r1, r2 in zip(child_world, ch.matrix_world) for x, y in zip(r1, r2)))

# E: rotated 90 deg
reset_scene()
r = cube(); r.rotation_euler = (0, 0, math.radians(90)); r.scale = (2, 1, 1)
bpy.context.view_layer.update(); select(r)
settings().resize_mode = 'INDEPENDENT'
w = dims()
set_dims((w[0] * 2, w[1], w[2]))
check("E1 rotated 90 exact", near(dims(), (w[0] * 2, w[1], w[2])), dims())

# F: zero dimension + invalid
reset_scene()
bpy.ops.mesh.primitive_plane_add(size=2); pl = bpy.context.active_object
select(pl)
settings().resize_mode = 'INDEPENDENT'
set_dims((2, 2, 3))
check("F1 zero axis rejected", near(dims(), (2, 2, 0)) and core.state.message == core.MSG_ZERO_AXIS, (dims(), core.state.message))
check("F2 plane scale untouched", near(pl.scale, (1, 1, 1)))
ok, msg = core.resize_to(bpy.context, (float('nan'), 2, 0), 'INDEPENDENT', 'MEDIAN')
check("F3 NaN rejected", not ok and msg == core.MSG_NOT_POSITIVE, msg)

# G: no selection / non-mesh
reset_scene()
c = cube(); bpy.ops.object.empty_add(); e = bpy.context.active_object
select()
check("G1 empty selection invalid", not core.state.valid and core.state.count == 0)
select(e)
check("G2 empty object ignored", not core.state.valid)
select(c, e)
check("G3 mesh + empty counts 1", core.state.valid and core.state.count == 1)

# H: constraints
reset_scene()
c = cube(); c.constraints.new('COPY_LOCATION'); select(c)
settings().resize_mode = 'INDEPENDENT'
set_dims((4, 2, 2))
check("H1 constraint warning", core.state.message == core.MSG_UNSUPPORTED and near(c.scale, (1, 1, 1)), core.state.message)

# I: unselected untouched
reset_scene()
a = cube((0, 0, 0)); b = cube((10, 0, 0)); select(a)
settings().resize_mode = 'PROPORTIONAL'
set_dims((4, 4, 4))
check("I1 unselected untouched", near(b.scale, (1, 1, 1)) and near(b.location, (10, 0, 0)))

# Undo of getter after external transform change
reset_scene()
c = cube(); select(c)
c.scale = (3, 1, 1); bpy.context.view_layer.update()
core.update_cache(bpy.context)
check("J1 live sync after transform", near(dims(), (6, 2, 2)), dims())

# M: single object -> local box that follows the rotation
reset_scene()
c = cube(); c.rotation_euler = (0, 0, math.radians(45)); bpy.context.view_layer.update(); select(c)
check("M1 single mode, no marker boxes", core.state.mode == 'SINGLE' and len(core.state.obj_boxes) == 0, core.state.mode)
check("M2 local dims unaffected by rotation", near(dims(), (2, 2, 2)), dims())
xs = [p.x for p in core.state.corners]
check("M3 box rotated with object", abs((max(xs) - min(xs)) - 2 * math.sqrt(2)) < 1e-4, max(xs) - min(xs))
settings().resize_mode = 'INDEPENDENT'
set_dims((4, 2, 2))
check("M4 local resize exact on rotated object",
      near(dims(), (4, 2, 2)) and near(c.scale, (2, 1, 1))
      and abs(c.rotation_euler.z - math.radians(45)) < 1e-4 and core.state.message == "",
      (dims(), tuple(c.scale), c.rotation_euler.z, core.state.message))
settings().resize_mode = 'PROPORTIONAL'
c.rotation_euler = (math.radians(30), math.radians(20), math.radians(70))
bpy.context.view_layer.update(); core.update_cache(bpy.context)
d0 = dims()
set_dims((d0[0] * 2, d0[1], d0[2]))
check("M5 proportional on tilted object", near(dims(), tuple(v * 2 for v in d0)) and core.state.message == "", (dims(), core.state.message))
settings().resize_mode = 'INDEPENDENT'
d0 = dims()
set_dims((d0[0], d0[1] * 1.5, d0[2]))
check("M6 independent on tilted object exact", near(dims(), (d0[0], d0[1] * 1.5, d0[2])) and core.state.message == "", (dims(), core.state.message))

# N: multi selection -> global box (editable) + per-object local markers
reset_scene()
a = cube((0, 0, 0)); b = cube((5, 0, 0)); b.rotation_euler = (0, 0, math.radians(45))
bpy.context.view_layer.update(); select(a, b)
check("N1 multi mode with 2 marker boxes", core.state.mode == 'MULTI' and len(core.state.obj_boxes) == 2, (core.state.mode, len(core.state.obj_boxes)))
check("N2 global dims = world AABB", near(dims(), world_dims([a, b])), dims())
check("N3 global box axis aligned",
      len({round(p.x, 5) for p in core.state.corners}) == 2 and len({round(p.y, 5) for p in core.state.corners}) == 2
      and len({round(p.z, 5) for p in core.state.corners}) == 2)
check("N4 marker box of the rotated object follows its rotation",
      any(len({round(p.x, 5) for p in box}) > 2 for box in core.state.obj_boxes))
check("N5 marker box of the unrotated object stays aligned",
      any(len({round(p.x, 5) for p in box}) == 2 for box in core.state.obj_boxes))
check("N5b the global box stays world aligned", len({round(p.x, 5) for p in core.state.corners}) == 2)
check("N5c there is no marker rotation option any more",
      not hasattr(settings(), "marker_follow_rotation"))
settings().resize_mode = 'PROPORTIONAL'; settings().resize_pivot = 'MEDIAN'
d0 = dims(); set_dims((d0[0] * 2, d0[1], d0[2]))
check("N6 resizing global box", near(dims(), tuple(v * 2 for v in d0)), dims())
check("N7 markers follow after resize", len(core.state.obj_boxes) == 2)
select(a)
check("N8 back to single when one selected", core.state.mode == 'SINGLE' and len(core.state.obj_boxes) == 0)

# O: selecting a mesh plus a non-mesh stays single
reset_scene()
c = cube(); bpy.ops.object.empty_add(); e = bpy.context.active_object
select(c, e)
check("O1 mesh + empty -> single", core.state.mode == 'SINGLE' and core.state.count == 1)

# P: keyframe animation updates the box in real time (no manual refresh)
def keyed_cube():
    reset_scene()
    c = cube()
    bpy.context.scene.frame_start = 1; bpy.context.scene.frame_end = 20
    bpy.context.scene.frame_set(1)
    return c

c = keyed_cube()
c.location = (0, 0, 0); c.keyframe_insert("location", frame=1)
c.location = (5, 0, 0); c.keyframe_insert("location", frame=10)
bpy.context.scene.frame_set(1); select(c)
check("P1 start frame center", abs(core.state.center.x) < 1e-4, core.state.center)
bpy.context.scene.frame_set(10)
check("P2 location keyframe updates box", abs(core.state.center.x - 5.0) < 1e-4 and abs(core.state.corners[0].x - 4.0) < 1e-4, (core.state.center, core.state.corners[0]))
bpy.context.scene.frame_set(5)
check("P3 in-between frame updates box", 0.5 < core.state.center.x < 4.5, core.state.center)

c = keyed_cube()
c.rotation_euler = (0, 0, 0); c.keyframe_insert("rotation_euler", frame=1)
c.rotation_euler = (0, 0, math.radians(90)); c.keyframe_insert("rotation_euler", frame=10)
bpy.context.scene.frame_set(1); select(c)
bpy.context.scene.frame_set(10)
check("P4 rotation keyframe: local box follows, dims stay", near(dims(), (2, 2, 2)) and abs(core.state.frame.to_3x3().col[0].y - 1.0) < 1e-3, (dims(), core.state.frame))

c = keyed_cube()
c.scale = (1, 1, 1); c.keyframe_insert("scale", frame=1)
c.scale = (3, 1, 1); c.keyframe_insert("scale", frame=10)
bpy.context.scene.frame_set(1); select(c)
check("P5 start dims", near(dims(), (2, 2, 2)), dims())
bpy.context.scene.frame_set(10)
check("P6 scale keyframe updates dimensions", near(dims(), (6, 2, 2)), dims())

c = keyed_cube()
c.rotation_euler = (0, 0, 0); c.keyframe_insert("rotation_euler", frame=1)
c.rotation_euler = (0, 0, math.radians(45)); c.keyframe_insert("rotation_euler", frame=10)
settings().follow_rotation = False
bpy.context.scene.frame_set(1); select(c)
check("P7 world-aligned box at start", near(dims(), (2, 2, 2)), dims())
bpy.context.scene.frame_set(10)
s2 = 2 * math.sqrt(2)
check("P8 world-aligned box grows when animated rotation", near(dims(), (s2, s2, 2)), dims())

# Q: Follow Object Rotation toggle (single selection)
reset_scene()
c = cube(); c.rotation_euler = (0, 0, math.radians(45)); bpy.context.view_layer.update(); select(c)
check("Q1 default follows rotation", settings().follow_rotation and core.state.oriented and near(dims(), (2, 2, 2)), dims())
settings().follow_rotation = False
check("Q2 off -> world-aligned box, no marker (single selection)",
      (not core.state.oriented) and core.state.mode == 'SINGLE' and near(dims(), (s2, s2, 2)) and len(core.state.obj_boxes) == 0,
      (core.state.oriented, dims(), len(core.state.obj_boxes)))
check("Q3 box axis aligned", len({round(p.x, 5) for p in core.state.corners}) == 2)
settings().resize_mode = 'PROPORTIONAL'
d0 = dims(); set_dims((d0[0] * 2, d0[1], d0[2]))
check("Q4 resize the world-aligned box of one object", near(dims(), tuple(v * 2 for v in d0)) and near(c.scale, (2, 2, 2)), (dims(), tuple(c.scale)))
settings().follow_rotation = True
check("Q5 toggle on again -> local box", core.state.oriented and near(dims(), (4, 4, 4)), dims())

# R: v0.2.0 - selection info, follow last selection rotation, per-object editing
reset_scene()
c = cube(); select(c)
check("R1 single selection info", core.state.count == 1 and core.state.items[0][0] == c.name, core.state.items)
check("R2 no selection info", (select(), not core.state.valid and core.state.items == [])[1])

reset_scene()
a = cube((0, 0, 0)); b = cube((5, 0, 0)); b.rotation_euler = (0, 0, math.radians(45))
bpy.context.view_layer.update(); select(a, b)      # b is active / last selected
check("R3 multi list has both objects", {n for n, _ in core.state.items} == {a.name, b.name}, core.state.items)
check("R4 follow active rotation defaults off (world box)", not core.state.oriented and near(dims(), world_dims([a, b])))
settings().follow_active_rotation = True
r2 = math.sqrt(2); k = 5 * math.cos(math.radians(45))
exp = (k + 1 + r2, k + 1 + r2, 2)
check("R5 follow active rotation -> box aligned with active object", core.state.oriented and near(dims(), exp), (dims(), exp))
check("R6 aligned box is rotated in the world", len({round(p.x, 5) for p in core.state.corners}) > 2)
check("R7 markers still present", len(core.state.obj_boxes) == 2)
settings().resize_mode = 'PROPORTIONAL'; settings().resize_pivot = 'MEDIAN'
d0 = dims(); set_dims((d0[0] * 2, d0[1], d0[2]))
check("R8 resize along the aligned frame", near(dims(), tuple(v * 2 for v in d0)) and core.state.message == "", (dims(), core.state.message))
settings().follow_active_rotation = False
check("R9 toggle off -> back to world box", not core.state.oriented)

# reference object falls back to the last selected mesh when the active one is not selected
reset_scene()
a = cube((0, 0, 0)); b = cube((5, 0, 0)); other = cube((9, 9, 9))
select(a, b)
bpy.context.view_layer.objects.active = other
ref = core.reference_object(bpy.context, core.selected_meshes(bpy.context))
check("R10 reference falls back to a selected mesh", ref is not None and ref.name in (a.name, b.name), ref)

# per-object editing
reset_scene()
a = cube((0, 0, 0)); b = cube((5, 0, 0)); select(a, b)
settings().resize_mode = 'INDEPENDENT'
check("S1 object dims readable", near(tuple(b.cbb_dimensions), (2, 2, 2)), tuple(b.cbb_dimensions))
before_a = (tuple(a.location), tuple(a.scale)); loc_b = tuple(b.location)
b.cbb_dimensions = (4, 2, 2); bpy.context.view_layer.update()
check("S2 only that object scales, around its own origin",
      near(b.scale, (2, 1, 1)) and near(b.location, loc_b) and before_a == (tuple(a.location), tuple(a.scale)),
      (tuple(b.scale), tuple(b.location)))
check("S3 global box follows", near(dims(), (8, 2, 2)), dims())
settings().resize_mode = 'PROPORTIONAL'
b.cbb_dimensions = (8, 4, 4); bpy.context.view_layer.update()
check("S4 proportional per object (x 4 -> 8 doubles every axis)", near(b.scale, (4, 2, 2)) and near(tuple(b.cbb_dimensions), (8, 4, 4)), (tuple(b.scale), tuple(b.cbb_dimensions)))

reset_scene()
a = cube((0, 0, 0)); b = cube((5, 0, 0)); b.rotation_euler = (0, 0, math.radians(45)); bpy.context.view_layer.update()
select(a, b); settings().resize_mode = 'INDEPENDENT'
b.cbb_dimensions = (4, 2, 2); bpy.context.view_layer.update()
check("S5 rotated object edited along its own axes (exact)",
      near(b.scale, (2, 1, 1)) and abs(b.rotation_euler.z - math.radians(45)) < 1e-4 and core.state.message == "",
      (tuple(b.scale), b.rotation_euler.z, core.state.message))

reset_scene()
b = cube((5, 0, 0)); child = cube((8, 0, 0)); child.parent = b; child.matrix_parent_inverse = b.matrix_world.inverted()
a = cube((0, 0, 0)); bpy.context.view_layer.update()
child_world = child.matrix_world.copy(); select(a, b); settings().resize_mode = 'INDEPENDENT'
b.cbb_dimensions = (4, 2, 2); bpy.context.view_layer.update()
check("S6 children of the edited object keep their world transform",
      all(abs(x - y) < 1e-4 for r1, r2_ in zip(child_world, child.matrix_world) for x, y in zip(r1, r2_)))

reset_scene()
bpy.ops.mesh.primitive_plane_add(size=2); pl = bpy.context.active_object
a = cube((5, 0, 0)); select(pl, a); settings().resize_mode = 'INDEPENDENT'
pl.cbb_dimensions = (2, 2, 3); bpy.context.view_layer.update()
check("S7 flat axis rejected per object", core.state.message == core.MSG_ZERO_AXIS and near(pl.scale, (1, 1, 1)), core.state.message)
pl.cbb_dimensions = (float('nan'), 2, 0)
check("S8 NaN rejected per object", core.state.message == core.MSG_NOT_POSITIVE, core.state.message)

reset_scene()
a = cube((0, 0, 0)); b = cube((5, 0, 0)); select(a, b)
core.expanded_uids.clear()
check("S9 rows collapsed by default", len(core.expanded_uids) == 0)
bpy.ops.cbb.toggle_object_row(uid=core.state.items[0][1])
check("S10 toggle row expands", core.state.items[0][1] in core.expanded_uids)
bpy.ops.cbb.toggle_object_row(uid=core.state.items[0][1])
check("S11 toggle row collapses", core.state.items[0][1] not in core.expanded_uids)

# U: panel draw code against a recording layout (validates property names / indices)
import types
from combined_bounding_box import ui as cbb_ui


_box_counter = [0]


class _Rec:
    def __init__(self, log, path=(), align=False):
        self._log = log
        self._path = path
        self._align = align

    def __setattr__(self, key, value):
        object.__setattr__(self, key, value)

    def label(self, text="", icon='NONE', **kw):
        self._log.append(("label", text))

    def prop(self, data, prop, index=-1, text=None, **kw):
        value = getattr(data, prop)          # raises when the property does not exist
        if index >= 0:
            value[index]
        self._log.append(("prop", prop, text))
        self._log.append(("where", prop, self._path, bool(kw.get("expand")), self._align))

    def operator(self, idname, text="", **kw):
        assert idname == "cbb.toggle_object_row"
        self._log.append(("operator", text))
        return types.SimpleNamespace(uid=0)

    def separator(self, **kw):
        pass

    def box(self):
        _box_counter[0] += 1
        return _Rec(self._log, self._path + ("box%d" % _box_counter[0],))

    def column(self, **kw):
        return _Rec(self._log, self._path + ("column",), kw.get("align", False))

    def row(self, **kw):
        return _Rec(self._log, self._path + ("row",), kw.get("align", False))


def draw_panel():
    log = []
    fake = types.SimpleNamespace(layout=_Rec(log))
    cls = cbb_ui.VIEW3D_PT_combined_bounding_box
    for name in dir(cls):
        if name.startswith("_draw_"):
            setattr(fake, name, types.MethodType(getattr(cls, name), fake))
    cls.draw(fake, bpy.context)
    return log


def texts(log):
    return [e[1] for e in log if e[0] in ("label", "operator")]


reset_scene(); cube(); select()
log = draw_panel()
check("U1 draws with no selection", any("No Mesh Object Selected" in x for x in texts(log)), texts(log))

reset_scene(); c = cube(); select(c)
log = draw_panel()
check("U2 single selection header + follow toggle",
      any(x == "Selected: 1 Mesh (%s)" % c.name for x in texts(log)) and ("prop", "follow_rotation", None) in log
      and not any(e[0] == "operator" for e in log), texts(log))

reset_scene(); a = cube(); b = cube((5, 0, 0)); select(a, b)
settings().show_advanced = False
log = draw_panel()
check("U3 multi header, Advanced collapsed (no rows)",
      any(x == "Selected: 2 Meshes" for x in texts(log)) and ("prop", "show_advanced", "Advanced") in log
      and ("prop", "follow_active_rotation", None) not in log and not any(e[0] == "operator" for e in log), texts(log))
settings().show_advanced = True
core.expanded_uids.clear()
log = draw_panel()
check("U4 Advanced open: toggle + one row per object, rows collapsed",
      ("prop", "follow_active_rotation", None) in log and sum(1 for e in log if e[0] == "operator") == 2
      and sum(1 for e in log if e[:2] == ("prop", "cbb_dimensions")) == 3,  # only the 3 global fields
      [e for e in log if e[0] != "label"])
core.expanded_uids.add(core.state.items[0][1])
log = draw_panel()
check("U5 expanded row shows its X/Y/Z editors",
      sum(1 for e in log if e[:2] == ("prop", "cbb_dimensions")) == 6)
core.expanded_uids.clear()
core.state.message = "test message"
log = draw_panel()
check("U6 message shown", any("test message" in x for x in texts(log)))

# U7: marker toggle is drawn inside Advanced
reset_scene(); a = cube(); b = cube((5, 0, 0)); select(a, b)
settings().show_advanced = True
log = draw_panel()
check("U7 Advanced has no marker option", not any(e[:2] == ("prop", "marker_follow_rotation") for e in log)
      and ("prop", "follow_active_rotation", None) in log)
settings().show_advanced = False
log = draw_panel()
check("U8 Advanced content hidden while collapsed", ("prop", "follow_active_rotation", None) not in log)
settings().show_advanced = True
log = draw_panel()
i_follow = log.index(("prop", "follow_active_rotation", None)) if ("prop", "follow_active_rotation", None) in log else -1
i_tight = log.index(("prop", "tight_world_bounds", None)) if ("prop", "tight_world_bounds", None) in log else -1
check("U8b Tight Mesh Bounds switch sits directly below Follow Active Selection Rotation",
      0 <= i_follow < i_tight and not any(e[0] == "prop" for e in log[i_follow + 2:i_tight]), (i_follow, i_tight))
i_dec = log.index(("prop", "label_decimals", None)) if ("prop", "label_decimals", None) in log else -1
check("U8c Viewport Decimals sits directly below Tight Mesh Bounds",
      0 <= i_tight < i_dec and not any(e[0] == "prop" for e in log[i_tight + 2:i_dec]), (i_tight, i_dec))
settings().show_advanced = False
log = draw_panel()
where = {e[1]: e for e in log if e[0] == "where" and e[1] in ("resize_mode", "resize_pivot")}
mode_w, pivot_w = where["resize_mode"], where["resize_pivot"]
check("U9 Mode and Pivot are drawn in two separate boxes",
      mode_w[2] and pivot_w[2] and mode_w[2][0].startswith("box") and pivot_w[2][0].startswith("box")
      and mode_w[2][0] != pivot_w[2][0], (mode_w, pivot_w))
check("U10 Mode buttons are an expanded row (side by side), not a stacked split column",
      mode_w[2][-1] == "row" and mode_w[3] is True, mode_w)
check("U11 Pivot is a plain dropdown without a label", ("prop", "resize_pivot", "") in log)

# U12: single selection still gets the Advanced drawer with the decimals option
reset_scene(); c = cube(); select(c)
settings().show_advanced = False
log = draw_panel()
check("U12 Advanced header is shown for a single mesh", ("prop", "show_advanced", "Advanced") in log, [e for e in log if e[0] != "label"])
check("U13 ...collapsed: no options visible yet", ("prop", "label_decimals", None) not in log)
settings().show_advanced = True
core.expanded_uids.clear()
log = draw_panel()
check("U14 single mesh: Viewport Decimals is available in Advanced", ("prop", "label_decimals", None) in log)
check("U15 single mesh: multi-only options and the object list are hidden",
      ("prop", "follow_active_rotation", None) not in log and ("prop", "tight_world_bounds", None) not in log
      and not any(e[0] == "operator" for e in log) and not any("Selected Objects" in x for x in texts(log)), [e for e in log if e[0] != "label"])
select()
log = draw_panel()
check("U16 no selection: no Advanced drawer", ("prop", "show_advanced", "Advanced") not in log and ("prop", "label_decimals", None) not in log)
reset_scene(); a = cube(); b = cube((5, 0, 0)); select(a, b)
settings().show_advanced = True
log = draw_panel()
check("U17 multi selection still shows every Advanced option in order",
      [e[1] for e in log if e[0] == "prop" and e[1] in ("follow_active_rotation", "tight_world_bounds", "label_decimals")]
      == ["follow_active_rotation", "tight_world_bounds", "label_decimals"] and sum(1 for e in log if e[0] == "operator") == 2)
settings().show_advanced = False

# T: displayed units follow Scene > Units
from combined_bounding_box import overlay as cbb_overlay
reset_scene()
sc = bpy.context.scene
us = sc.unit_settings
us.system = 'METRIC'; us.scale_length = 1.0
fmt = lambda v: cbb_overlay._format_length(sc, v)
us.length_unit = 'CENTIMETERS'
check("T1 centimeters", fmt(1.65) == "165 cm", fmt(1.65))
us.length_unit = 'METERS'
check("T2 meters", fmt(1.65) == "1.65 m", fmt(1.65))
us.length_unit = 'MILLIMETERS'
check("T3 millimeters", fmt(1.65) == "1650 mm", fmt(1.65))
us.length_unit = 'CENTIMETERS'; us.scale_length = 0.01
check("T4 unit scale applied", fmt(2.0) == "2 cm", fmt(2.0))
us.scale_length = 1.0
us.length_unit = 'ADAPTIVE'
check("T5 adaptive lets Blender choose", fmt(1.65).endswith("m"), fmt(1.65))
us.system = 'IMPERIAL'; us.length_unit = 'FEET'
check("T6 feet", fmt(1.0) == "3.281 ft", fmt(1.0))
us.length_unit = 'INCHES'
check("T7 inches", fmt(0.0254) == "1 in", fmt(0.0254))
us.system = 'NONE'
check("T8 no unit system -> plain number", fmt(2.0) == "2", fmt(2.0))
us.system = 'METRIC'; us.length_unit = 'CENTIMETERS'
c = cube(); select(c)
labels = cbb_overlay._labels(sc)
check("T9 overlay labels use the scene unit", all(l.endswith(" cm") for l in labels) and labels[0] == "X: 200 cm", labels)
us.length_unit = 'METERS'
core.update_cache(bpy.context); core.state.version += 1   # new label cache key anyway includes length_unit
labels = cbb_overlay._labels(sc)
check("T10 labels switch with the unit", all(l.endswith(" m") for l in labels) and labels[0] == "X: 2 m", labels)

# V: tight mesh bounds (multi selection): outermost mesh points along the box axes
def uv_sphere(location=(0, 0, 0), rot_z=0.0):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0, segments=32, ring_count=16, location=location)
    s = bpy.context.active_object
    s.rotation_euler = (0, 0, math.radians(rot_z))
    bpy.context.view_layer.update()
    return s

reset_scene()
sph = uv_sphere(rot_z=45); cu = cube((5, 0, 0)); select(sph, cu)
check("V1 default on: global box = real mesh extent (not the rotated local box)",
      settings().tight_world_bounds and near(dims(), (7, 2, 2), 1e-3), dims())
settings().tight_world_bounds = False
check("V2 off: legacy box from rotated local box corners", near(dims(), (math.sqrt(2) + 6, 2 * math.sqrt(2), 2), 1e-3), dims())
settings().tight_world_bounds = True
check("V3 back on", near(dims(), (7, 2, 2), 1e-3), dims())
check("V4 markers still follow each object's rotation",
      any(len({round(p.x, 5) for p in box}) > 2 for box in core.state.obj_boxes))

# resizing the tight global box (uniform -> exact)
settings().resize_mode = 'PROPORTIONAL'; settings().resize_pivot = 'MEDIAN'
d0 = dims(); set_dims((d0[0] * 2, d0[1], d0[2]))
check("V5 resize along the tight box", near(dims(), tuple(v * 2 for v in d0), 1e-3) and core.state.message == "", (dims(), core.state.message))

# tight box also follows the reference rotation (Follow Active Selection Rotation)
reset_scene()
sph = uv_sphere(); cu = cube((5, 0, 0)); cu.rotation_euler = (0, 0, math.radians(45)); bpy.context.view_layer.update()
select(sph, cu)                                   # cube is active / reference
settings().follow_active_rotation = True
k = 5 * math.cos(math.radians(45))
check("V6 tight + follow active rotation", near(dims(), (k + 2, k + 2, 2), 1e-3), dims())
settings().tight_world_bounds = False
check("V7 follow active rotation without tight bounds (legacy)", near(dims(), (k + 1 + math.sqrt(2), k + 1 + math.sqrt(2), 2), 1e-3), dims())

# single selection and the per-object editor are not affected
reset_scene()
sph = uv_sphere(rot_z=45); select(sph)
check("V8 single object keeps its exact local box", near(dims(), (2, 2, 2), 1e-3) and core.state.mode == 'SINGLE', dims())

# fallback: when the mesh does not span the whole bound box the corners are used
reset_scene()
c = cube(); bpy.context.view_layer.update()
ents = core._entries([c], bpy.context.evaluated_depsgraph_get())
inv = bpy.context.evaluated_depsgraph_get() and core.Matrix.Identity(4)
ok_ext = core._tight_extents(ents[0], inv, [10])
ents[0].hi = ents[0].hi * 2          # pretend the bound box is larger than the mesh (e.g. GN instances)
bad_ext = core._tight_extents(ents[0], inv, [10])
over_budget = core._tight_extents(core._entries([c], bpy.context.evaluated_depsgraph_get())[0], inv, [3])
check("V9 mesh spanning the bound box is measured", ok_ext is not None and near(tuple(ok_ext[1] - ok_ext[0]), (2, 2, 2)), ok_ext)
check("V10 mismatching mesh falls back to the corners", bad_ext is None)
check("V11 vertex budget falls back to the corners", over_budget is None)

# W: vertex cache for Tight Mesh Bounds
reset_scene()
sph = uv_sphere(rot_z=45); cu = cube((5, 0, 0)); select(sph, cu)
settings().tight_world_bounds = True
core.invalidate_geometry(); core.state.signature = None; core.update_cache(bpy.context)
entry = core._co_cache.get(sph.session_uid)
check("W1 vertex data cached after the first measurement", entry is not None and entry[1] is not None and len(core._co_cache) == 2)
first = entry[1]
sph.location = (0, 0.5, 0); bpy.context.view_layer.update(); core.update_cache(bpy.context)
check("W2 moving objects reuses the cached vertices", core._co_cache[sph.session_uid][1] is first)
check("W3 and the box still follows the move", near(dims(), (7, 2.5, 2), 1e-3), dims())
select(cu)
check("W4 cache is pruned to the selected objects", sph.session_uid not in core._co_cache)

# geometry change inside the bound box: only a geometry update refreshes the cache
reset_scene()
sph = uv_sphere(rot_z=45); cu = cube((5, 0, 0)); select(sph, cu)
base = dims()
sph.data.vertices[0].co = (1.0, 1.0, 0.0)        # stays inside the local bound box, but sticks out when rotated
sph.data.update(); bpy.context.view_layer.update()
core.update_cache(bpy.context)
after_handler = dims()
core.invalidate_geometry(); core.update_cache(bpy.context)
check("W5 invalidating the vertex cache picks up the changed mesh", abs(dims()[1] - (1 + math.sqrt(2))) < 1e-3, (base, after_handler, dims()))

# the handlers invalidate the cache
from combined_bounding_box import handlers as cbb_handlers
core._co_cache[123456] = ("k", None, None, None)
cbb_handlers._on_frame_change()
check("W6 frame change drops the cached vertices", 123456 not in core._co_cache)
core._co_cache[123456] = ("k", None, None, None)
cbb_handlers._on_undo_redo()
check("W7 undo/redo drops the cached vertices", 123456 not in core._co_cache)

# X: decimals of the viewport labels
reset_scene()
sc = bpy.context.scene
us = sc.unit_settings
us.system = 'METRIC'; us.scale_length = 1.0; us.length_unit = 'METERS'
fmt = lambda v, d: cbb_overlay._format_length(sc, v, d)
check("X1 0 decimals", fmt(1.2345, 0) == "1 m", fmt(1.2345, 0))
check("X2 1 decimal", fmt(1.2345, 1) == "1.2 m", fmt(1.2345, 1))
check("X3 2 decimals", fmt(1.2345, 2) == "1.23 m", fmt(1.2345, 2))
check("X4 4 decimals", fmt(1.2345, 4) == "1.2345 m", fmt(1.2345, 4))
check("X5 up to 6 decimals, trailing zeros dropped", fmt(1.2345, 6) == "1.2345 m", fmt(1.2345, 6))
check("X6 whole numbers never get a trailing point", fmt(2.0, 0) == "2 m" and fmt(2.0, 3) == "2 m", (fmt(2.0, 0), fmt(2.0, 3)))
check("X7 zero stays zero", fmt(0.0004, 2) == "0 m" and fmt(-0.0004, 2) == "0 m", (fmt(0.0004, 2), fmt(-0.0004, 2)))
us.length_unit = 'CENTIMETERS'
check("X8 decimals apply to the fixed unit", fmt(1.2345, 2) == "123.45 cm" and fmt(1.2345, 0) == "123 cm", (fmt(1.2345, 2), fmt(1.2345, 0)))
us.length_unit = 'ADAPTIVE'
check("X9 adaptive unit still honours the setting", fmt(1.2345, 1) != fmt(1.2345, 4), (fmt(1.2345, 1), fmt(1.2345, 4)))
us.system = 'NONE'
check("X10 no unit system", fmt(1.2345, 2) == "1.23", fmt(1.2345, 2))
us.system = 'METRIC'; us.length_unit = 'METERS'
c = cube(); c.scale = (1.23456, 1, 1); bpy.context.view_layer.update(); select(c)
check("X11 labels follow the decimals value",
      cbb_overlay._labels(sc, 2)[0] == "X: 2.47 m" and cbb_overlay._labels(sc, 4)[0] == "X: 2.4691 m" and cbb_overlay._labels(sc, 0)[0] == "X: 2 m",
      [cbb_overlay._labels(sc, d)[0] for d in (2, 4, 0)])
settings().label_decimals = 1
check("X12 setting is clamped to 0..6", (setattr(settings(), "label_decimals", 99) or settings().label_decimals) == 6
      and (setattr(settings(), "label_decimals", -5) or settings().label_decimals) == 0)

# K: modifiers are included in the bounds
reset_scene()
c = cube(); select(c)
mod = c.modifiers.new("Array", 'ARRAY'); mod.count = 3; mod.relative_offset_displace = (1, 0, 0)
bpy.context.view_layer.update(); core.update_cache(bpy.context)
check("K1 array modifier included", near(dims(), (6, 2, 2)), dims())
settings().resize_mode = 'INDEPENDENT'
set_dims((12, 2, 2))
check("K2 resize with modifier", near(dims(), (12, 2, 2)) and near(c.scale, (2, 1, 1)), (dims(), tuple(c.scale)))
mod.count = 1
bpy.context.view_layer.update(); core.update_cache(bpy.context)
check("K3 modifier change syncs", near(dims(), (4, 2, 2)), dims())

# L: Geometry Nodes (also on an object whose base mesh is empty)
def gn_cube_object(size, location=(0, 0, 0), empty_base=False):
    if empty_base:
        me = bpy.data.meshes.new("EmptyBase")
    else:
        me = bpy.data.meshes.new("Base"); me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    ob = bpy.data.objects.new("GN", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = location
    ng = bpy.data.node_groups.new("GN_Cube", 'GeometryNodeTree')
    ng.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    out = ng.nodes.new('NodeGroupOutput')
    node = ng.nodes.new('GeometryNodeMeshCube')
    node.inputs["Size"].default_value = (size, size, size)
    ng.links.new(node.outputs["Mesh"], out.inputs[0])
    m = ob.modifiers.new("GN", 'NODES'); m.node_group = ng
    bpy.context.view_layer.update()
    return ob

reset_scene()
g = gn_cube_object(3.0); select(g)
check("L1 geometry nodes included", near(dims(), (3, 3, 3)), dims())
reset_scene()
g = gn_cube_object(3.0, empty_base=True); select(g)
check("L2 GN on empty base mesh counted", core.state.valid and near(dims(), (3, 3, 3)), (core.state.valid, dims()))
settings().resize_mode = 'PROPORTIONAL'
set_dims((6, 3, 3))
check("L3 resize GN object", near(dims(), (6, 6, 6)), dims())

cbb.unregister()
print("\nFAILURES:", failures if failures else "none")
sys.exit(1 if failures else 0)
