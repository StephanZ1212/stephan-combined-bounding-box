"""Viewport overlay: editable box, per-object marker boxes, X/Y/Z labels.

The draw callbacks only read the cached boxes in ``core.state``.

* Main box (orange, thick): the editable box (object-aligned or world-aligned
  for a single mesh, the global box for a multi selection).
* Marker boxes (light blue, thin, lower opacity): multi selection only, one
  local box per selected object, without labels. Display only.
"""

import blf
import bpy
import gpu
from bpy_extras.view3d_utils import location_3d_to_region_2d
from gpu_extras.batch import batch_for_shader
from mathutils import Vector

from . import core

MAIN_COLOR = (1.0, 0.65, 0.12, 1.0)
MAIN_WIDTH = 1.8
MARKER_COLOR = (0.45, 0.85, 1.0, 0.65)
MARKER_WIDTH = 1.0
AXIS_COLORS = (
    (0.96, 0.36, 0.42, 1.0),
    (0.55, 0.86, 0.25, 1.0),
    (0.38, 0.60, 1.0, 1.0),
)
AXIS_NAMES = ("X", "Y", "Z")

# Corner i: bit0 -> x (0=min, 1=max), bit1 -> y, bit2 -> z.
_EDGES_BY_AXIS = tuple(
    tuple((c, c | (1 << a)) for c in range(8) if not c & (1 << a))
    for a in range(3)
)
_ALL_EDGES = tuple(e for edges in _EDGES_BY_AXIS for e in edges)

_handles = []
_cache = {
    "version": None, "shader": None, "main": None, "markers": None,
    "corners": None, "label_key": None, "labels": None,
}


def _geometry():
    st = core.state
    if _cache["version"] != st.version or _cache["main"] is None:
        corners = [Vector(c) for c in st.corners]
        shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
        main_verts = [tuple(corners[i]) for edge in _ALL_EDGES for i in edge]
        marker_verts = [
            tuple(box[i]) for box in st.obj_boxes for edge in _ALL_EDGES for i in edge
        ]
        _cache.update(
            version=st.version,
            corners=corners,
            shader=shader,
            main=batch_for_shader(shader, 'LINES', {"pos": main_verts}),
            markers=(
                batch_for_shader(shader, 'LINES', {"pos": marker_verts})
                if marker_verts else None
            ),
        )
    return _cache


# Fixed length units of Scene > Units: name -> (size in metres, symbol)
_FIXED_UNITS = {
    'KILOMETERS': (1000.0, "km"),
    'METERS': (1.0, "m"),
    'CENTIMETERS': (0.01, "cm"),
    'MILLIMETERS': (0.001, "mm"),
    'MICROMETERS': (1e-6, "\u00b5m"),
    'MILES': (1609.344, "mi"),
    'FEET': (0.3048, "ft"),
    'INCHES': (0.0254, "in"),
    'THOU': (0.0000254, "thou"),
}


def _trim(number, decimals=3):
    text = "%.*f" % (decimals, number)
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def _format_length(scene, value, decimals=3):
    """Format a length in Blender units like the scene's unit settings do.

    A fixed Length unit (cm, m, mm, ft...) is used as is, so labels match the
    panel fields; Adaptive lets Blender pick the unit.
    """
    units = scene.unit_settings
    if units.system == 'NONE':
        return _trim(value, decimals)
    metres = value * units.scale_length
    fixed = _FIXED_UNITS.get(units.length_unit)
    if fixed is not None:
        factor, symbol = fixed
        return "%s %s" % (_trim(metres / factor, decimals), symbol)
    try:
        return bpy.utils.units.to_string(
            units.system, 'LENGTH', metres, precision=decimals, split_unit=False
        )
    except (TypeError, ValueError, RuntimeError):
        return _trim(metres, decimals)


def _labels(scene, decimals=3):
    units = scene.unit_settings
    key = (core.state.version, units.system, units.scale_length, units.length_unit, decimals)
    if _cache["label_key"] != key:
        _cache["label_key"] = key
        _cache["labels"] = [
            "%s: %s" % (AXIS_NAMES[i], _format_length(scene, core.state.dims[i], decimals))
            for i in range(3)
        ]
    return _cache["labels"]


def _visible(context):
    if not core.state.valid:
        return False
    if not context.window_manager.cbb.show_overlay:
        return False
    space = context.space_data
    return (
        space is not None
        and space.type == 'VIEW_3D'
        and space.overlay.show_overlays
    )


def _draw_lines(shader, batch, color, width):
    shader.uniform_float("lineWidth", width)
    # Faint pass shows the hidden part, bright pass is depth tested.
    gpu.state.depth_test_set('NONE')
    shader.uniform_float("color", (color[0], color[1], color[2], color[3] * 0.3))
    batch.draw(shader)
    gpu.state.depth_test_set('LESS_EQUAL')
    shader.uniform_float("color", color)
    batch.draw(shader)


def _draw_view():
    context = bpy.context
    if not _visible(context):
        return
    geo = _geometry()
    shader = geo["shader"]
    region = context.region
    shader.bind()
    shader.uniform_float("viewportSize", (region.width, region.height))
    gpu.state.blend_set('ALPHA')
    if geo["markers"] is not None:
        _draw_lines(shader, geo["markers"], MARKER_COLOR, MARKER_WIDTH)
    _draw_lines(shader, geo["main"], MAIN_COLOR, MAIN_WIDTH)
    gpu.state.depth_test_set('NONE')
    gpu.state.blend_set('NONE')


def _pick_edge(axis, corners, eye):
    """Midpoint of the ``axis`` edge nearest to the viewer (bottom edges for X/Y)."""
    best = None
    best_dist = None
    for a, b in _EDGES_BY_AXIS[axis]:
        if axis != 2 and (a & 4):
            continue
        mid = (corners[a] + corners[b]) * 0.5
        dist = (mid - eye).length_squared
        if best_dist is None or dist < best_dist:
            best, best_dist = mid, dist
    return best


def _draw_pill(x, y, w, h, pad):
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    verts = (
        (x - pad, y - pad), (x + w + pad, y - pad),
        (x + w + pad, y + h + pad), (x - pad, y + h + pad),
    )
    batch = batch_for_shader(shader, 'TRI_FAN', {"pos": verts})
    shader.bind()
    shader.uniform_float("color", (0.07, 0.07, 0.07, 0.78))
    batch.draw(shader)


def _draw_pixel():
    context = bpy.context
    if not _visible(context):
        return
    region = context.region
    rv3d = context.region_data
    if rv3d is None:
        return
    geo = _geometry()
    labels = _labels(context.scene, context.window_manager.cbb.label_decimals)
    eye = rv3d.view_matrix.inverted().translation
    scale = context.preferences.system.ui_scale
    font = 0
    blf.size(font, 13 * scale)
    line_h = blf.dimensions(font, "Ag")[1]
    gpu.state.blend_set('ALPHA')
    for axis in range(3):
        mid = _pick_edge(axis, geo["corners"], eye)
        if mid is None:
            continue
        p = location_3d_to_region_2d(region, rv3d, mid)
        if p is None:
            continue
        text = labels[axis]
        w = blf.dimensions(font, text)[0]
        x = p.x - w * 0.5
        y = p.y - line_h * 0.5
        _draw_pill(x, y, w, line_h, 5 * scale)
        blf.color(font, *AXIS_COLORS[axis])
        blf.position(font, x, y, 0)
        blf.draw(font, text)
    gpu.state.blend_set('NONE')


def register():
    if _handles:
        return
    _handles.append(bpy.types.SpaceView3D.draw_handler_add(_draw_view, (), 'WINDOW', 'POST_VIEW'))
    _handles.append(bpy.types.SpaceView3D.draw_handler_add(_draw_pixel, (), 'WINDOW', 'POST_PIXEL'))


def unregister():
    for handle in _handles:
        bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')
    _handles.clear()
    _cache.update(version=None, main=None, markers=None, shader=None, corners=None,
                  label_key=None, labels=None)
