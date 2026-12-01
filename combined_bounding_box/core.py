"""Core logic for Combined Bounding Box.

Selection filter, cached world-space AABB and the pivot based resize maths.
Nothing in here draws anything: the panel and the viewport overlay only read
``state``, which is refreshed by the depsgraph / msgbus handlers.
"""

import math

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


class _State:
    """Cached combined bounds. Written by update_cache(), read by UI/overlay."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.initialized = False
        self.valid = False
        self.count = 0
        self.bmin = Vector((0.0, 0.0, 0.0))
        self.bmax = Vector((0.0, 0.0, 0.0))
        self.dims = (0.0, 0.0, 0.0)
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


def world_bounds(objs, depsgraph=None):
    """World-axis-aligned bounds of ``objs`` as (min, max, used_count) or None.

    With a ``depsgraph`` the *evaluated* objects are used, so modifiers and
    Geometry Nodes are included. Without one the base mesh bounds are used.
    Uses the eight local ``bound_box`` corners of every object transformed with
    ``matrix_world``. Meshes that are empty (no base vertices and no evaluated
    bounds) are skipped.
    """
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    used = 0
    for orig in objs:
        ob = orig.evaluated_get(depsgraph) if depsgraph is not None else orig
        corners = [Vector(c) for c in ob.bound_box]
        mesh = orig.data
        base_empty = mesh is None or len(mesh.vertices) == 0
        if base_empty and all(c.length_squared == 0.0 for c in corners):
            continue
        used += 1
        mw = ob.matrix_world
        for corner in corners:
            w = mw @ corner
            for i in range(3):
                v = w[i]
                if v < lo[i]:
                    lo[i] = v
                if v > hi[i]:
                    hi[i] = v
    if used == 0:
        return None
    return Vector(lo), Vector(hi), used


def update_cache(context):
    """Recompute the cached bounds. Returns True when something changed."""
    st = state
    try:
        objs = selected_meshes(context)
        res = world_bounds(objs, context.evaluated_depsgraph_get()) if objs else None
    except (AttributeError, RuntimeError, ReferenceError):
        return False

    signature = None
    if res is not None:
        lo, hi, used = res
        signature = (used, tuple(lo), tuple(hi))

    first = not st.initialized
    st.initialized = True
    if signature == st.signature and not first:
        return False

    st.signature = signature
    st.version += 1
    st.message = ""
    if signature is None:
        st.valid = False
        st.count = 0
        st.bmin = Vector((0.0, 0.0, 0.0))
        st.bmax = Vector((0.0, 0.0, 0.0))
        st.dims = (0.0, 0.0, 0.0)
    else:
        st.valid = True
        st.count = used
        st.bmin = lo
        st.bmax = hi
        st.dims = tuple(hi[i] - lo[i] for i in range(3))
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
    return (state.bmin + state.bmax) * 0.5, notice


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
    """Scale the selected meshes by ``factors`` (world axes) around the pivot.

    M_new = T(p) . S(f) . T(-p) . M_old, converted back to local space with the
    (new) parent matrix. Selected children of selected parents are handled by
    their own world matrix, so nothing is scaled twice. Unselected children of
    selected objects keep their world transform.
    Returns (ok, message).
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
    m_resize = (
        Matrix.Translation(pivot)
        @ Matrix.Diagonal(Vector((factors[0], factors[1], factors[2], 1.0)))
        @ Matrix.Translation(-pivot)
    )
    new_world = {ob: m_resize @ old_world[ob] for ob in objs}
    expected = tuple(state.dims[i] * factors[i] for i in range(3))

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
    """Resize the selection so its combined dimensions become ``new_dims``.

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
        if not math.isfinite(value) or value <= 0.0:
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
