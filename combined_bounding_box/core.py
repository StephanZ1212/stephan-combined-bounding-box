"""Core logic for Combined Bounding Box.

Boxes are computed from the *evaluated* geometry (modifiers, Geometry Nodes and
animation included):

* One mesh selected and "Follow Object Rotation" on (default): the box is that
  object's oriented (local) bounding box and rotates with the object. The
  dimensions are measured along the object's own axes.
* One mesh selected and "Follow Object Rotation" off: world-aligned box.
* Several meshes: the *global* box. World-aligned by default, or aligned to the
  rotation of the reference (active / last selected) object when
  "Follow Active Selection Rotation" is on. Only this box is edited; a local box
  per object is kept as a display-only marker.

Individual objects of a multi selection can be resized on their own
(``resize_object``). Marker boxes always follow each object's rotation.
With "Tight Mesh Bounds" (default) the global box of a multi selection is measured
from the real mesh vertices along the box axes, so a rotated object only
contributes its outermost points instead of its rotated local box.
Nothing in here draws anything: the panel and the
viewport overlay only read ``state``, refreshed by the depsgraph / frame change
/ msgbus handlers.
"""

import math
from types import SimpleNamespace

import bpy
import numpy as np
from mathutils import Matrix, Vector

MSG_NO_MESH = "No Mesh Object Selected"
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
MAX_OBJECT_BOXES = 256  # per-object marker boxes drawn in multi selection
MAX_TIGHT_VERTICES = 4_000_000  # above this the corner based box is used (speed)

# Advanced list rows the user expanded (session UI state, keyed by session_uid).
expanded_uids = set()

# Local vertex coordinates of the selected meshes for "Tight Mesh Bounds":
# session_uid -> (key, coordinates, local min, local max). Moving or rotating
# objects does not change them, so they are only re-read after
# ``invalidate_geometry()`` (geometry updates, frame changes, undo/redo, file load).
_co_cache = {}


def invalidate_geometry():
    """Forget the cached vertex coordinates (the geometry may have changed)."""
    _co_cache.clear()


class _State:
    """Cached boxes. Written by update_cache(), read by UI/overlay."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.initialized = False
        self.valid = False
        self.mode = 'NONE'           # 'NONE' | 'SINGLE' | 'MULTI' (selection kind)
        self.oriented = False        # True: box axes follow an object, False: world
        self.count = 0
        self.items = []              # [(object name, session_uid)] of counted meshes
        self.reference = ""          # name of the active / last selected mesh
        self.dims = (0.0, 0.0, 0.0)  # editable dimensions along ``frame``
        self.corners = []            # 8 world-space corners of the editable box
        self.obj_boxes = []          # multi: 8 world corners per selected object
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


def reference_object(context, objs):
    """Active object if it is a selected mesh, else the last selected mesh."""
    if not objs:
        return None
    active = context.view_layer.objects.active
    if active is not None and active in objs:
        return active
    return objs[-1]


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


def _entries(objs, depsgraph):
    """Per non-empty mesh: original, evaluated object, local min/max, world corners."""
    entries = []
    for orig in objs:
        ev = orig.evaluated_get(depsgraph) if depsgraph is not None else orig
        pts = [Vector(c) for c in ev.bound_box]
        mesh = orig.data
        base_empty = mesh is None or len(mesh.vertices) == 0
        if base_empty and all(p.length_squared == 0.0 for p in pts):
            continue
        lo, hi = _min_max(pts)
        mw = ev.matrix_world
        entries.append(SimpleNamespace(
            orig=orig, ev=ev, lo=lo, hi=hi,
            corners=[mw @ c for c in _box_corners(lo, hi)],
        ))
    return entries


def world_bounds(objs, depsgraph=None):
    """World-axis-aligned bounds of ``objs`` as (min, max, used_count) or None."""
    entries = _entries(objs, depsgraph)
    if not entries:
        return None
    lo, hi = _min_max([c for e in entries for c in e.corners])
    return lo, hi, len(entries)


def object_local_dims(ob, depsgraph=None):
    """Size of one object's local box along its own axes (times world scale)."""
    ev = ob.evaluated_get(depsgraph) if depsgraph is not None else ob
    lo, hi = _min_max([Vector(c) for c in ev.bound_box])
    scale = ev.matrix_world.to_scale()
    size = hi - lo
    return tuple(size[i] * abs(scale[i]) for i in range(3))


def _tight_extents(entry, inverse, budget):
    """Min / max of an object's real (evaluated) vertices along the box axes.

    ``inverse`` maps world space into the box axes. Returns (min, max) Vectors,
    or None when the mesh cannot be trusted to hold the whole geometry (e.g.
    Geometry Nodes instances) or the vertex budget is used up; the caller then
    falls back to the object's local box corners.
    """
    mesh = getattr(entry.ev, "data", None)
    vertices = getattr(mesh, "vertices", None)
    if vertices is None:
        return None
    count = len(vertices)
    if count == 0 or count > budget[0]:
        return None
    budget[0] -= count

    uid = entry.orig.session_uid
    key = (count, tuple(entry.lo), tuple(entry.hi))
    cached = _co_cache.get(uid)
    if cached is None or cached[0] != key:
        co = np.empty(count * 3, dtype=np.float32)
        vertices.foreach_get("co", co)
        co = co.reshape(count, 3)
        lmin, lmax = co.min(axis=0), co.max(axis=0)
        # The mesh must span exactly the object's bound box, otherwise part of
        # the geometry lives elsewhere and the box corners are the safer answer.
        tolerance = 1e-4 * max(1.0, max(entry.hi - entry.lo))
        trusted = all(
            abs(lmin[i] - entry.lo[i]) <= tolerance and abs(lmax[i] - entry.hi[i]) <= tolerance
            for i in range(3)
        )
        cached = (key, co if trusted else None, lmin, lmax)
        _co_cache[uid] = cached
    co = cached[1]
    if co is None:
        return None

    m = inverse @ entry.ev.matrix_world
    a = np.array([[m[r][c] for c in range(3)] for r in range(3)], dtype=np.float32)
    t = np.array([m[r][3] for r in range(3)], dtype=np.float32)
    values = co @ a.T + t
    return Vector(values.min(axis=0).tolist()), Vector(values.max(axis=0).tolist())


def compute_boxes(objs, depsgraph=None, follow_rotation=True,
                  follow_active_rotation=False, reference=None,
                  tight_bounds=True):
    """Boxes for ``objs`` as a namespace, or None when nothing counts."""
    entries = _entries(objs, depsgraph)
    if not entries:
        return None
    items = [(e.orig.name, e.orig.session_uid) for e in entries]

    if len(entries) == 1:
        e = entries[0]
        if follow_rotation:
            _loc, rot, scale = e.ev.matrix_world.decompose()
            size = e.hi - e.lo
            return SimpleNamespace(
                mode='SINGLE', oriented=True, count=1,
                dims=tuple(size[i] * abs(scale[i]) for i in range(3)),
                corners=e.corners, obj_boxes=[],
                center=(e.corners[0] + e.corners[7]) * 0.5,
                frame=rot.to_matrix().to_4x4(),
                items=items, reference=e.orig.name,
            )
        lo, hi = _min_max(e.corners)
        return SimpleNamespace(
            mode='SINGLE', oriented=False, count=1,
            dims=tuple(hi[i] - lo[i] for i in range(3)),
            corners=_box_corners(lo, hi), obj_boxes=[],
            center=(lo + hi) * 0.5, frame=Matrix.Identity(4),
            items=items, reference=e.orig.name,
        )

    ref_entry = entries[-1]
    if reference is not None:
        for e in entries:
            if e.orig == reference:
                ref_entry = e
                break
    frame = Matrix.Identity(4)
    oriented = False
    if follow_active_rotation:
        frame = ref_entry.ev.matrix_world.decompose()[1].to_matrix().to_4x4()
        oriented = True
    inverse = frame.inverted_safe()
    budget = [MAX_TIGHT_VERTICES]
    extents = []
    for e in entries:
        extent = _tight_extents(e, inverse, budget) if tight_bounds else None
        if extent is None:
            extent = _min_max([inverse @ c for c in e.corners])
        extents.append(extent)
    lo, hi = _min_max([p for extent in extents for p in extent])
    return SimpleNamespace(
        mode='MULTI', oriented=oriented, count=len(entries),
        dims=tuple(hi[i] - lo[i] for i in range(3)),
        corners=[frame @ c for c in _box_corners(lo, hi)],
        obj_boxes=[e.corners for e in entries[:MAX_OBJECT_BOXES]],
        center=frame @ ((lo + hi) * 0.5), frame=frame,
        items=items, reference=ref_entry.orig.name,
    )


def _settings(context):
    """(follow_rotation, follow_active_rotation, tight_world_bounds), safe defaults."""
    try:
        s = context.window_manager.cbb
        return s.follow_rotation, s.follow_active_rotation, s.tight_world_bounds
    except AttributeError:
        return True, False, True


def update_cache(context):
    """Recompute the cached boxes. Returns True when something changed."""
    st = state
    try:
        follow, follow_active, tight = _settings(context)
        objs = selected_meshes(context)
        res = None
        if objs:
            res = compute_boxes(
                objs, context.evaluated_depsgraph_get(), follow, follow_active,
                reference_object(context, objs), tight,
            )
    except (AttributeError, RuntimeError, ReferenceError):
        return False

    # Keep cached vertices only for the objects the global box is measured from.
    keep = {uid for _name, uid in res.items} if res is not None and res.mode == 'MULTI' else set()
    for uid in [u for u in _co_cache if u not in keep]:
        del _co_cache[uid]

    signature = None
    if res is not None:
        signature = (
            res.mode, res.oriented, res.count, res.dims, tuple(res.items), res.reference,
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
        st.items = []
        st.reference = ""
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
        st.items = res.items
        st.reference = res.reference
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
    if mode == 'CURSOR':
        return context.scene.cursor.location.copy(), ""
    if mode == 'ORIGIN':
        return Vector((0.0, 0.0, 0.0)), ""
    if mode == 'ACTIVE':
        ref = reference_object(context, objs)
        if ref is not None:
            return ref.matrix_world.translation.copy(), ""
    return state.center.copy(), ""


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


def _write_transforms(new_world, frozen_old):
    """Give every object in ``new_world`` its new world matrix.

    Objects in ``frozen_old`` (children that must not move) get their local
    transform recomputed so their old world matrix is kept. Parents are resolved
    with their *new* world matrix.
    """
    for ob in list(new_world) + list(frozen_old):
        target = new_world[ob] if ob in new_world else frozen_old[ob]
        parent = ob.parent
        if parent is None:
            basis = target
        else:
            parent_world = new_world.get(parent)
            if parent_world is None:
                parent_world = parent.matrix_world
            basis = (parent_world @ ob.matrix_parent_inverse).inverted_safe() @ target
        _assign_basis(ob, basis)


def _compute_factors(old, new_dims, mode):
    """Scale factors from old -> new dimensions: (factors, message).

    (None, "") means nothing changed, (None, text) means rejected.
    """
    if any(not math.isfinite(v) for v in new_dims):
        return None, MSG_NOT_POSITIVE
    changed = [
        i for i in range(3)
        if abs(new_dims[i] - old[i]) > max(1e-9, 1e-7 * abs(old[i]))
    ]
    if not changed:
        return None, ""
    for i in changed:
        if new_dims[i] <= 0.0:
            return None, MSG_NOT_POSITIVE
        if old[i] <= MIN_DIMENSION:
            return None, MSG_ZERO_AXIS
    if mode == 'PROPORTIONAL':
        axis = changed[0]
        return [new_dims[axis] / old[axis]] * 3, ""
    factors = [1.0, 1.0, 1.0]
    for i in changed:
        factors[i] = new_dims[i] / old[i]
    return factors, ""


def _check_approx(got_dims, expected):
    for got, want in zip(got_dims, expected):
        if abs(got - want) > 1e-4 * max(1.0, abs(want)):
            return MSG_APPROX
    return ""


def apply_resize(context, factors, pivot_mode):
    """Scale the selected meshes by ``factors`` around the pivot.

    The factors act along ``state.frame``: the object's own axes (single),
    the reference object's axes (multi, follow last selection) or the world axes.

        M_new = T(p) . F . S(f) . F^-1 . T(-p) . M_old

    Selected children of selected parents are handled by their own world matrix,
    so nothing is scaled twice. Unselected children of selected objects keep
    their world transform. Returns (ok, message).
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
    frozen_old = {child: child.matrix_world.copy() for child in frozen}
    _write_transforms(new_world, frozen_old)

    context.view_layer.update()
    update_cache(context)
    if not notice and state.valid:
        notice = _check_approx(state.dims, expected)
    return True, notice


def resize_to(context, new_dims, mode, pivot_mode):
    """Resize the selection so its box dimensions become ``new_dims``.

    Returns (ok, message).
    """
    if context.mode != 'OBJECT':
        return False, MSG_NOT_OBJECT_MODE
    update_cache(context)
    if not state.valid:
        return False, MSG_NO_MESH
    factors, message = _compute_factors(state.dims, new_dims, mode)
    if factors is None:
        return message == "", message
    return apply_resize(context, factors, pivot_mode)


def resize_object(context, ob, new_dims, mode):
    """Resize ONE object along its own axes around its own origin.

    Other selected objects do not move; children of ``ob`` keep their world
    transform. Returns (ok, message).
    """
    if context.mode != 'OBJECT':
        return False, MSG_NOT_OBJECT_MODE
    depsgraph = context.evaluated_depsgraph_get()
    old = object_local_dims(ob, depsgraph)
    factors, message = _compute_factors(old, new_dims, mode)
    if factors is None:
        return message == "", message

    frozen = list(ob.children)
    if _unsupported([ob], frozen):
        return False, MSG_UNSUPPORTED

    old_world = ob.matrix_world.copy()
    scale = Matrix.Diagonal(Vector((factors[0], factors[1], factors[2], 1.0)))
    frozen_old = {child: child.matrix_world.copy() for child in frozen}
    _write_transforms({ob: old_world @ scale}, frozen_old)

    context.view_layer.update()
    update_cache(context)
    expected = tuple(old[i] * factors[i] for i in range(3))
    return True, _check_approx(object_local_dims(ob, context.evaluated_depsgraph_get()), expected)
