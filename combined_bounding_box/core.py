"""Core logic for Combined Bounding Box.

Boxes are computed from the *evaluated* geometry (modifiers, Geometry Nodes
and animation included):

* One mesh selected and "Follow Object Rotation" on (default): the box is that
  object's oriented (local) bounding box, so it rotates with the object.
  Dimensions are the local size along the object's own axes and edits scale
  those axes.
* Otherwise (several meshes, or one mesh with "Follow Object Rotation" off):
  the box is the global bounding box, aligned with the world axes. Only this
  box is editable. A local, oriented box per object is kept as a display-only
  marker.

Nothing in here draws anything: the panel and the viewport overlay only read
``state``, which is refreshed by the depsgraph / msgbus handlers.
"""

import math
from types import SimpleNamespace

import bpy
from mathutils import Matrix, Vector

MSG_NO_MESH = "Select at least one mesh object"
MSG_NOT_POSITIVE = "Dimensions must be greater than zero."
MSG_ZERO_AXIS = "Cannot resize: current dimension on this axis is zero."
MSG_UNSUPPORTED = (
    "Resize could not be applied because of an unsupported parent or "
    "constraint setup."
)
MSG_NOT_OBJECT_MODE = "Resize is only available in Object Mode."
MSG_APPROX = (
    "The result is approximate: rotated objects were scaled non-uniformly "
    "along the world axes, or a modifier depends on the object's transform."
)

MIN_DIMENSION = 1e-6
MAX_OBJECT_BOXES = 256  # per-object marker boxes drawn in MULTI mode


class _State:
    """Cached boxes. Written by update_cache(), read by UI/overlay."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.initialized = False
        self.valid = False
        self.mode = 'NONE'          # 'NONE' | 'SINGLE' | 'MULTI' (selection kind)
        self.oriented = False       # True: box follows the object (local), False: world aligned
        self.count = 0
        self.dims = (0.0, 0.0, 0.0)  # editable dimensions (local or global)
        self.corners = []            # 8 world-space corners of the editable box
        self.obj_boxes = []          # MULTI: 8 world corners per selected object
        self.center = Vector((0.0, 0.0, 0.0))
        self.frame = Matrix.Identity(4)  # axes the dimensions are measured along
        self.bmin = Vector((0.0, 0.0, 0.0))  # world AABB of the editable box
        self.bmax = Vector((0.0, 0.0, 0.0))
        self.signature = None
        self.version = 0
        self.message = ""


state = _State()


# ---------------------------------------------------------------------------
# Selection + bounds
# ---------------------------------------------------------------------------

def selected_meshes(context):
    """Selected, visible MESH objects of the active view layer (Object Mode)."""
    if context.mode != 'OBJECT':
        return []
    view_layer = context.view_layer
    return [
        ob for ob in view_layer.objects
        if ob.type == 'MESH'
        and ob.select_get(view_layer=view_layer)
        and ob.visible_get(view_layer=view_layer)
    ]


def _box_corners(lo, hi):
    """8 corners; bit0 -> x (0=min, 1=max), bit1 -> y, bit2 -> z."""
    return [
        Vector((
            hi.x if i & 1 else lo.x,
            hi.y if i & 2 else lo.y,
            hi.z if i & 4 else lo.z,
        ))
        for i in range(8)
    ]


def _min_max(points):
    lo = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    hi = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return lo, hi


def world_bounds(objs, depsgraph=None):
    """World-axis-aligned bounds of ``objs`` as (min, max, used_count) or None.

    With a ``depsgraph`` the *evaluated* objects are used, so modifiers and
    Geometry Nodes are included. Meshes that are empty (no base vertices and no
    evaluated bounds) are skipped.
    """
    entries = _object_entries(objs, depsgraph)
    if not entries:
        return None
    lo, hi = _min_max([c for entry in entries for c in entry[3]])
    return lo, hi, len(entries)


def _object_entries(objs, depsgraph):
    """[(evaluated_obj, local_min, local_max, world_corners)] for non-empty meshes."""
    entries = []
    for orig in objs:
        ob = orig.evaluated_get(depsgraph) if depsgraph is not None else orig
        pts = [Vector(c) for c in ob.bound_box]
        mesh = orig.data
        base_empty = mesh is None or len(mesh.vertices) == 0
        if base_empty and all(p.length_squared == 0.0 for p in pts):
            continue
        lo, hi = _min_max(pts)
        mw = ob.matrix_world
        entries.append((ob, lo, hi, [mw @ c for c in _box_corners(lo, hi)]))
    return entries


def compute_boxes(objs, depsgraph=None, follow_rotation=True):
    """Boxes for ``objs`` as a namespace, or None when nothing counts."""
    entries = _object_entries(objs, depsgraph)
    if not entries:
        return None

    if len(entries) == 1 and follow_rotation:
        ob, lo, hi, world = entries[0]
        _loc, rot, scale = ob.matrix_world.decompose()
        size = hi - lo
        return SimpleNamespace(
            mode='SINGLE',
            oriented=True,
            count=1,
            dims=tuple(size[i] * abs(scale[i]) for i in range(3)),
            corners=world,
            obj_boxes=[],
            center=(world[0] + world[7]) * 0.5,
            frame=rot.to_matrix().to_4x4(),
        )

    lo, hi = _min_max([c for entry in entries for c in entry[3]])
    return SimpleNamespace(
        mode='SINGLE' if len(entries) == 1 else 'MULTI',
        oriented=False,
        count=len(entries),
        dims=tuple(hi[i] - lo[i] for i in range(3)),
        corners=_box_corners(lo, hi),
        obj_boxes=[entry[3] for entry in entries[:MAX_OBJECT_BOXES]],
        center=(lo + hi) * 0.5,
        frame=Matrix.Identity(4),
    )


def _follow_rotation(context):
    try:
        return bool(context.window_manager.cbb.follow_rotation)
    except AttributeError:
        return True


def update_cache(context):
    """Recompute the cached boxes. Returns True when something changed."""
    st = state
    try:
        objs = selected_meshes(context)
        res = (
            compute_boxes(objs, context.evaluated_depsgraph_get(), _follow_rotation(context))
            if objs else None
        )
    except (AttributeError, RuntimeError, ReferenceError):
        return False

    signature = None
    if res is not None:
        signature = (
            res.mode,
            res.oriented,
            res.count,
            res.dims,
            tuple(tuple(c) for c in res.corners),
            tuple(tuple(tuple(c) for c in box) for box in res.obj_boxes),
        )

    first = not st.initialized
    st.initialized = True
    if signature == st.signature and not first:
        return False

    st.signature = signature
    st.version += 1
    st.message = ""
    if res is None:
        st.valid = False
        st.mode = 'NONE'
        st.oriented = False
        st.count = 0
        st.dims = (0.0, 0.0, 0.0)
        st.corners = []
        st.obj_boxes = []
        st.center = Vector((0.0, 0.0, 0.0))
        st.frame = Matrix.Identity(4)
        st.bmin = Vector((0.0, 0.0, 0.0))
        st.bmax = Vector((0.0, 0.0, 0.0))
    else:
        st.valid = True
        st.mode = res.mode
        st.oriented = res.oriented
        st.count = res.count
        st.dims = res.dims
        st.corners = res.corners
        st.obj_boxes = res.obj_boxes
        st.center = res.center
        st.frame = res.frame
        st.bmin, st.bmax = _min_max(res.corners)
    return True


def tag_redraw():
    """Redraw every 3D Viewport (viewport + sidebar)."""
    try:
        wm = bpy.context.window_manager
    except AttributeError:
        return
    if wm is None:
        return
    for win in wm.windows:
        for area in win.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


# ---------------------------------------------------------------------------
# Resize
# ---------------------------------------------------------------------------

def resolve_pivot(context, objs, mode):
    """World-space pivot for ``mode``. Returns (pivot, notice)."""
    notice = ""
    if mode == 'CURSOR':
        return context.scene.cursor.location.copy(), notice
    if mode == 'ORIGIN':
        return Vector((0.0, 0.0, 0.0)), notice
    if mode == 'ACTIVE':
        active = context.view_layer.objects.active
        if active is not None and active in objs:
            return active.matrix_world.translation.copy(), notice
        notice = "Active object is not a selected mesh; used Median Point."
    return state.center.copy(), notice


def _unsupported(objs, frozen):
    for ob in objs:
        if ob.parent is not None and ob.parent_type != 'OBJECT':
            return True
        for con in ob.constraints:
            if not getattr(con, "mute", False):
                return True
    for child in frozen:
        if child.parent_type != 'OBJECT':
            return True
    return False


def _assign_basis(ob, basis):
    """Write ``basis`` into loc/rot/scale, keeping Euler angles continuous."""
    old_euler = None
    if ob.rotation_mode not in {'QUATERNION', 'AXIS_ANGLE'}:
        old_euler = ob.rotation_euler.copy()
    ob.matrix_basis = basis
    if old_euler is not None:
        euler = ob.rotation_euler.copy()
        euler.make_compatible(old_euler)
        ob.rotation_euler = euler


def apply_resize(context, factors, pivot_mode):
    """Scale the selected meshes by ``factors`` around the pivot.

    The factors act along ``state.frame``: the object's own axes in SINGLE mode
    (exact for any rotation) or the world axes in MULTI mode.

        M_new = T(p) . F . S(f) . F^-1 . T(-p) . M_old

    converted back to local space with the (new) parent matrix. Selected
    children of selected parents are handled by their own world matrix, so
    nothing is scaled twice. Unselected children of selected objects keep their
    world transform. Returns (ok, message).
    """
    objs = selected_meshes(context)
    if not objs:
        return False, MSG_NO_MESH

    selected = set(objs)
    old_world = {ob: ob.matrix_world.copy() for ob in objs}
    frozen = []
    for ob in objs:
        for child in ob.children:
            if child not in selected:
                frozen.append(child)
                old_world[child] = child.matrix_world.copy()

    if _unsupported(objs, frozen):
        return False, MSG_UNSUPPORTED

    pivot, notice = resolve_pivot(context, objs, pivot_mode)
    frame = state.frame.copy()
    expected = tuple(state.dims[i] * factors[i] for i in range(3))
    m_resize = (
        Matrix.Translation(pivot)
        @ frame
        @ Matrix.Diagonal(Vector((factors[0], factors[1], factors[2], 1.0)))
        @ frame.inverted_safe()
        @ Matrix.Translation(-pivot)
    )
    new_world = {ob: m_resize @ old_world[ob] for ob in objs}

    for ob in objs + frozen:
        target = new_world.get(ob, old_world[ob])
        parent = ob.parent
        if parent is None:
            basis = target
        else:
            parent_world = new_world.get(parent)
            if parent_world is None:
                parent_world = parent.matrix_world
            basis = (parent_world @ ob.matrix_parent_inverse).inverted_safe() @ target
        _assign_basis(ob, basis)

    context.view_layer.update()
    update_cache(context)

    if not notice and state.valid:
        for got, want in zip(state.dims, expected):
            if abs(got - want) > 1e-4 * max(1.0, abs(want)):
                notice = MSG_APPROX
                break
    return True, notice


def resize_to(context, new_dims, mode, pivot_mode):
    """Resize the selection so its box dimensions become ``new_dims``.

    ``new_dims`` is the full XYZ triple coming from the property; the axis (or
    axes) that differ from the cached dimensions are the edited ones.
    Returns (ok, message).
    """
    if context.mode != 'OBJECT':
        return False, MSG_NOT_OBJECT_MODE
    update_cache(context)
    if not state.valid:
        return False, MSG_NO_MESH

    if any(not math.isfinite(v) for v in new_dims):
        return False, MSG_NOT_POSITIVE

    old = state.dims
    changed = [
        i for i in range(3)
        if abs(new_dims[i] - old[i]) > max(1e-9, 1e-7 * abs(old[i]))
    ]
    if not changed:
        return True, ""

    for i in changed:
        value = new_dims[i]
        if value <= 0.0:
            return False, MSG_NOT_POSITIVE
        if old[i] <= MIN_DIMENSION:
            return False, MSG_ZERO_AXIS

    factors = [1.0, 1.0, 1.0]
    if mode == 'PROPORTIONAL':
        axis = changed[0]
        factor = new_dims[axis] / old[axis]
        factors = [factor] * 3
    else:
        for i in changed:
            factors[i] = new_dims[i] / old[i]

    return apply_resize(context, factors, pivot_mode)
