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
check("N4 marker box of rotated object is rotated",
      any(len({round(p.x, 5) for p in box}) > 2 for box in core.state.obj_boxes))
check("N5 marker box of unrotated object is aligned",
      any(len({round(p.x, 5) for p in box}) == 2 for box in core.state.obj_boxes))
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
check("Q2 off -> world-aligned box + 1 marker",
      (not core.state.oriented) and core.state.mode == 'SINGLE' and near(dims(), (s2, s2, 2)) and len(core.state.obj_boxes) == 1,
      (core.state.oriented, dims(), len(core.state.obj_boxes)))
check("Q3 box axis aligned", len({round(p.x, 5) for p in core.state.corners}) == 2)
settings().resize_mode = 'PROPORTIONAL'
d0 = dims(); set_dims((d0[0] * 2, d0[1], d0[2]))
check("Q4 resize the world-aligned box of one object", near(dims(), tuple(v * 2 for v in d0)) and near(c.scale, (2, 2, 2)), (dims(), tuple(c.scale)))
settings().follow_rotation = True
check("Q5 toggle on again -> local box", core.state.oriented and near(dims(), (4, 4, 4)), dims())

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
