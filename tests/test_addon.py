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
    lo, hi, _ = core.world_bounds(objs)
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
before = core.world_bounds([a, b, d])
settings().resize_mode = 'PROPORTIONAL'
settings().resize_pivot = 'MEDIAN'
mid_before = (before[0] + before[1]) * 0.5
set_dims((dims()[0] * 2, dims()[1], dims()[2]))
after = core.world_bounds([a, b, d])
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

cbb.unregister()
print("\nFAILURES:", failures if failures else "none")
sys.exit(1 if failures else 0)
