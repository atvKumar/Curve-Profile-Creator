"""Transient viewport interaction overlay for Curve Profile Creator.

CPC uses one shared GPU/BLF substrate for placement feedback, semantic
viewport dimensions, hover/active-field state, numeric entry, and snap intent.
Nothing in this module creates persistent Blender scene geometry.
"""

from dataclasses import dataclass, field
import math

import bpy
import blf
import gpu
from gpu_extras.batch import batch_for_shader
from mathutils import Vector
from bpy_extras import view3d_utils

from . import interaction_units, library, viewport_semantics, architectural_components, semantic_paths, placement_parameters, dimension_tools, dimension_layout


_HANDLER_3D = None
_HANDLER_2D = None


@dataclass
class ViewportInteractionState:
    active: bool = False
    owner: str = ""
    title: str = ""
    mode: str = ""
    active_field: str = ""
    hover_field: str = ""
    input_text: str = ""
    scrub_active: bool = False
    message: str = ""
    mouse_region: tuple = (0.0, 0.0)
    area_ptr: int = 0
    region_ptr: int = 0
    object_ptr: int = 0
    axis_refs: tuple = ()
    snap_kind: str = ""
    snap_label: str = ""
    snap_world: tuple | None = None
    anchor_label: str = ""
    lines: list = field(default_factory=list)
    preview_chains: list = field(default_factory=list)
    preview_endpoints: list = field(default_factory=list)
    preview_handles: list = field(default_factory=list)
    anchor_index: int = 0


_STATE = ViewportInteractionState()
_UNSET = object()
_DIM_HIT_RECTS = {}
_HUD_RECTS = {}
_MEASURE_CALL_OUTS = {}
_MEASURE_GUIDES = {}


# Restrained functional colors distinguish hover/active state without
# turning the viewport into a dense general-CAD overlay.
_COLOR_PRIMARY = (0.95, 0.72, 0.20, 1.0)
_COLOR_SECONDARY = (0.72, 0.82, 0.95, 0.92)
_COLOR_SNAP = (0.30, 0.95, 0.52, 1.0)
_COLOR_PREVIEW = (0.38, 0.76, 1.0, 1.0)
_COLOR_PANEL = (0.055, 0.065, 0.08, 0.94)
_COLOR_TEXT = (0.96, 0.96, 0.96, 1.0)
_COLOR_MUTED = (0.72, 0.75, 0.80, 1.0)
_COLOR_HOVER = (0.45, 0.86, 1.0, 1.0)
_COLOR_ACTIVE = (1.0, 0.80, 0.24, 1.0)
_COLOR_ERROR = (1.0, 0.45, 0.38, 1.0)


def _settings(context):
    scene = getattr(context, "scene", None)
    return getattr(scene, "cpc_settings", None) if scene else None


def enabled(context):
    settings = _settings(context)
    return bool(settings and (getattr(settings, "viewport_guides", True) or
                             ((_STATE.owner in {"DRAW_PROFILE","INSERT_CURVE_POINT","BEZIER_HANDLES"} or _STATE.mode=="COMPONENT_EDIT") and _modal_active_here(context))))


def format_length(context, value):
    return interaction_units.format_length(context, float(value))


def _view_key(context):
    area = getattr(context, "area", None)
    region = getattr(context, "region", None)
    try:
        return (int(area.as_pointer()) if area else 0, int(region.as_pointer()) if region else 0)
    except Exception:
        return (0, 0)


def tag_redraw_all(context=None):
    wm = getattr(context, "window_manager", None) if context else getattr(bpy.context, "window_manager", None)
    if not wm:
        return
    for window in wm.windows:
        screen = getattr(window, "screen", None)
        if not screen:
            continue
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


def begin_modal(owner, *, title="", mode="PLACE", mouse_region=(0.0, 0.0), area_ptr=0, region_ptr=0):
    ensure_handlers()
    _STATE.axis_refs=()
    _STATE.active = True
    _STATE.owner = str(owner or "")
    _STATE.title = str(title or "")
    _STATE.mode = str(mode or "PLACE")
    _STATE.active_field = ""
    _STATE.hover_field = ""
    _STATE.input_text = ""
    _STATE.scrub_active = False
    _STATE.message = ""
    _STATE.mouse_region = tuple(mouse_region)
    _STATE.area_ptr = int(area_ptr or 0)
    _STATE.region_ptr = int(region_ptr or 0)
    _STATE.object_ptr = 0
    _STATE.snap_kind = ""
    _STATE.snap_label = ""
    _STATE.snap_world = None
    _STATE.anchor_label = ""
    _STATE.lines = []
    _STATE.preview_chains = []
    _STATE.preview_endpoints = []
    _STATE.preview_handles = []
    _STATE.anchor_index = 0
    tag_redraw_all()


def begin_dimension_edit(owner, obj, context, *, mouse_region=(0.0, 0.0), area_ptr=0, region_ptr=0):
    ensure_handlers()
    area = getattr(context, "area", None)
    region = getattr(context, "region", None)
    _STATE.active = True
    _STATE.owner = str(owner or "")
    _STATE.title = "Viewport Semantic Edit"
    _STATE.mode = "DIMENSION_EDIT"
    _STATE.active_field = ""
    _STATE.hover_field = ""
    _STATE.input_text = ""
    _STATE.scrub_active = False
    _STATE.message = ""
    _STATE.mouse_region = tuple(mouse_region)
    _STATE.area_ptr = int(area_ptr or (area.as_pointer() if area else 0))
    _STATE.region_ptr = int(region_ptr or (region.as_pointer() if region else 0))
    try:
        _STATE.object_ptr = int(obj.as_pointer())
    except Exception:
        _STATE.object_ptr = 0
    _STATE.snap_kind = ""
    _STATE.snap_label = ""
    _STATE.snap_world = None
    _STATE.anchor_label = ""
    _STATE.lines = []
    _STATE.preview_chains = []
    _STATE.preview_endpoints = []
    _STATE.preview_handles = []
    _STATE.anchor_index = 0
    tag_redraw_all(context)


def update_modal(
    *,
    owner=None,
    title=None,
    mode=None,
    active_field=None,
    hover_field=None,
    input_text=None,
    scrub_active=None,
    message=None,
    mouse_region=None,
    snap_kind=None,
    snap_label=None,
    snap_world=_UNSET,
    anchor_label=None,
    lines=None,
    preview_chains=None,
    preview_endpoints=None,
    preview_handles=None,
    anchor_index=None,
):
    if owner is not None:
        _STATE.owner = str(owner)
    if title is not None:
        _STATE.title = str(title)
    if mode is not None:
        _STATE.mode = str(mode)
    if active_field is not None:
        _STATE.active_field = str(active_field)
    if hover_field is not None:
        _STATE.hover_field = str(hover_field)
    if input_text is not None:
        _STATE.input_text = str(input_text)
    if scrub_active is not None:
        _STATE.scrub_active = bool(scrub_active)
    if message is not None:
        _STATE.message = str(message)
    if mouse_region is not None:
        _STATE.mouse_region = tuple(mouse_region)
    if snap_kind is not None:
        _STATE.snap_kind = str(snap_kind)
    if snap_label is not None:
        _STATE.snap_label = str(snap_label)
    if snap_world is not _UNSET:
        _STATE.snap_world = tuple(snap_world) if snap_world is not None else None
    if anchor_label is not None:
        _STATE.anchor_label = str(anchor_label)
    if lines is not None:
        _STATE.lines = list(lines)
    if preview_chains is not None:
        _STATE.preview_chains = [tuple(tuple(p) for p in chain) for chain in preview_chains]
    if preview_endpoints is not None:
        _STATE.preview_endpoints = [tuple(p) for p in preview_endpoints]
    if preview_handles is not None:
        _STATE.preview_handles = [tuple(tuple(p) for p in group) for group in preview_handles]
    if anchor_index is not None:
        _STATE.anchor_index = int(anchor_index)
    _STATE.active = True
    tag_redraw_all()


def update_dimension_edit(*, mouse_region=None, hover_field=None, active_field=None, input_text=None, scrub_active=None, message=None):
    update_modal(
        mode="DIMENSION_EDIT",
        mouse_region=mouse_region,
        hover_field=hover_field,
        active_field=active_field,
        input_text=input_text,
        scrub_active=scrub_active,
        message=message,
    )


def clear_modal(owner=None):
    if owner and _STATE.owner and str(owner) != _STATE.owner:
        return
    _STATE.axis_refs=()
    _STATE.active = False
    _STATE.owner = ""
    _STATE.title = ""
    _STATE.mode = ""
    _STATE.active_field = ""
    _STATE.hover_field = ""
    _STATE.input_text = ""
    _STATE.scrub_active = False
    _STATE.message = ""
    _STATE.area_ptr = 0
    _STATE.region_ptr = 0
    _STATE.object_ptr = 0
    _STATE.snap_kind = ""
    _STATE.snap_label = ""
    _STATE.snap_world = None
    _STATE.anchor_label = ""
    _STATE.lines = []
    _STATE.preview_chains = []
    _STATE.preview_endpoints = []
    _STATE.preview_handles = []
    _STATE.anchor_index = 0
    _DIM_HIT_RECTS.clear()
    _HUD_RECTS.clear()
    _MEASURE_CALL_OUTS.clear()
    _MEASURE_GUIDES.clear()
    tag_redraw_all()


def _modal_active_here(context):
    if not _STATE.active:
        return False
    area = getattr(context, "area", None)
    region = getattr(context, "region", None)
    try:
        if _STATE.area_ptr and (not area or int(area.as_pointer()) != _STATE.area_ptr):
            return False
        if _STATE.region_ptr and (not region or int(region.as_pointer()) != _STATE.region_ptr):
            return False
    except Exception:
        return False
    return True


def dimension_edit_active_here(context):
    return _modal_active_here(context) and _STATE.mode == "DIMENSION_EDIT"


def dimension_edit_active():
    return bool(_STATE.active and _STATE.mode == "DIMENSION_EDIT")


def interaction_active():
    return bool(_STATE.active)


def hovered_dimension():
    return _STATE.hover_field


def hit_test_dimension(context, x, y, *, area_ptr=0, region_ptr=0):
    key = (int(area_ptr), int(region_ptr)) if area_ptr or region_ptr else _view_key(context)
    rects = _DIM_HIT_RECTS.get(key, {})
    px = float(x)
    py = float(y)
    for field_id, rect in rects.items():
        x0, y0, x1, y1 = rect
        if x0 <= px <= x1 and y0 <= py < y1:
            return field_id
    return ""


def hit_test_hud(x,y,*,area_ptr,region_ptr):
    rect = _HUD_RECTS.get((int(area_ptr),int(region_ptr)))
    return bool(rect and rect[0] <= x <= rect[2] and rect[1] <= y <= rect[3])


def _selected_semantic_target(context):
    obj = getattr(context, "object", None)
    return obj if viewport_semantics.target_kind(obj) else None


def _part_title(obj):
    primitive_id = str(obj.get("cpc_primitive_id", ""))
    primitive_name = str(obj.get("cpc_primitive_name", primitive_id or "CPC Part"))
    role = str(obj.get("cpc_role", "") or "").replace('_', ' ').title()
    arch_name = str(obj.get("cpc_arch_component_name", "") or "")
    if arch_name:
        if primitive_id == "SEMANTIC_PATH" or (role or primitive_name).casefold() == arch_name.casefold():
            return arch_name
        return f"{arch_name} • {role or primitive_name}"
    return primitive_name


def _part_meta_line(obj):
    anchor_index = int(obj.get("cpc_anchor_index", 0))
    return f"Anchor: {'End' if anchor_index else 'Start'}"


def _semantic_title(obj):
    if viewport_semantics.target_kind(obj) == "PROFILE":
        return str(getattr(obj, "name", "") or "Committed Profile")
    return _part_title(obj)


def _semantic_meta_line(obj):
    if viewport_semantics.target_kind(obj) == "PROFILE":
        return "Profile Transform"
    return _part_meta_line(obj)


def _draw_points(coords, color, size):
    if not coords:
        return
    shader = gpu.shader.from_builtin('POINT_UNIFORM_COLOR')
    batch = batch_for_shader(shader, 'POINTS', {"pos": coords})
    shader.bind()
    shader.uniform_float("color", color)
    gpu.state.point_size_set(float(size))
    batch.draw(shader)


def _draw_lines(coords, color, width=1.5):
    if not coords:
        return
    shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
    batch = batch_for_shader(shader, 'LINES', {"pos": coords})
    shader.bind()
    shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
    shader.uniform_float("lineWidth", float(width))
    shader.uniform_float("color", color)
    batch.draw(shader)


def _draw_basic_dimension_line(obj, start, end):
    """Draw one restrained true geometric dimension guide where semantics match.

    A straight Line's Length and an Arc-Depth primitive's Chord are exactly the
    endpoint-to-endpoint distance.  Other CPC Width/Height semantics are not
    necessarily the endpoint chord, so we deliberately do not draw a false
    generic dimension line for them.
    """
    if obj.get("cpc_arch_instance_id"):
        return
    primitive_id = str(obj.get("cpc_primitive_id", ""))
    valid = primitive_id == 'LINE'
    if primitive_id in {'OVOLO', 'CAVETTO', 'TORUS'}:
        valid = str(getattr(obj, "cpc_param_arc_construction_mode", "FULLNESS")) == 'ARC_DEPTH'
    if not valid:
        return

    chord = end - start
    span = chord.length
    if span <= 1.0e-8:
        return
    normal = Vector((-chord.y, chord.x, 0.0))
    if normal.length <= 1.0e-8:
        return
    normal.normalize()
    offset = max(span * 0.12, 0.006)
    a = start + normal * offset
    b = end + normal * offset
    _draw_lines([start, a, end, b, a, b], _COLOR_SECONDARY, 1.15)


def _draw_3d():
    context = bpy.context
    if not enabled(context):
        return
    old_blend = gpu.state.blend_get()
    old_depth = gpu.state.depth_test_get()
    try:
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_test_set('NONE')

        modal_here = _modal_active_here(context)
        selected = _selected_semantic_target(context)
        show_selected = (
            selected
            and viewport_semantics.target_kind(selected) == "COMPONENT"
            and (not modal_here or _STATE.mode == "DIMENSION_EDIT")
            and not (getattr(_settings(context),"measure_dimensions",False) and not modal_here)
        )
        if show_selected:
            start = library.object_endpoint_world(selected, 0)
            end = library.object_endpoint_world(selected, 1)
            anchor_index = int(selected.get("cpc_anchor_index", 0))
            fixed = start if anchor_index == 0 else end
            free = end if anchor_index == 0 else start

            outward = library.object_endpoint_outward_world(selected, anchor_index)
            span = max((end - start).length, 0.01)
            if outward.length > 1.0e-8:
                outward = outward.normalized()
                length = max(span * 0.28, 0.006)
                _draw_lines([fixed, fixed + outward * length], _COLOR_PRIMARY, 2.0)
            _draw_basic_dimension_line(selected, start, end)

        if modal_here and _STATE.mode != "DIMENSION_EDIT":
            coords = [point for chain in _STATE.preview_chains
                      for a, b in zip(chain, chain[1:]) for point in (a, b)]
            _draw_lines(coords, _COLOR_PREVIEW, 3.0)
            handle_lines = [p for left,co,right in _STATE.preview_handles for p in (left,co,co,right)]
            _draw_lines(handle_lines, _COLOR_SECONDARY, 1.5)
    except Exception as exc:
        print(f"[Curve Profile Creator] viewport 3D overlay warning: {exc}")
    finally:
        try:
            gpu.state.depth_test_set(old_depth)
            gpu.state.blend_set(old_blend)
        except Exception:
            pass


def _font_setup(font_id=0, size=13.0):
    try:
        blf.enable(font_id, blf.SHADOW)
        blf.shadow(font_id, 3, 0.0, 0.0, 0.0, 0.75)
        blf.shadow_offset(font_id, 1, -1)
    except Exception:
        pass
    blf.size(font_id, float(size))


def _font_teardown(font_id=0):
    try:
        blf.disable(font_id, blf.SHADOW)
    except Exception:
        pass


def _ui_scale(context):
    return max(0.75, min(2.5, float(getattr(context.preferences.system, "ui_scale", 1.0))))


def _hud_available(context):
    """Window-region coordinates, reserving overlapping Blender toolbars."""
    region = context.region
    scale = _ui_scale(context)
    margin = 14.0 * scale
    left, right = margin, region.width - margin
    for other in context.area.regions:
        if other.type not in {'TOOLS', 'UI'} or other.width <= 1:
            continue
        start = other.x - region.x
        end = start + other.width
        if start >= region.width or end <= 0:
            continue
        if other.type == 'TOOLS' and start < region.width * 0.5:
            left = max(left, end + margin)
        elif other.type == 'UI' and end > region.width * 0.5:
            right = min(right, start - margin)
    return left, right, margin


def _rectangle(x0, y0, x1, y1, color):
    if x1 <= x0 or y1 <= y0:
        return
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    coords = [(x0,y0,0), (x1,y0,0), (x1,y1,0), (x0,y1,0)]
    batch = batch_for_shader(shader, 'TRIS', {"pos": coords},
                             indices=[(0,1,2),(0,2,3)])
    shader.bind()
    shader.uniform_float("color", color)
    batch.draw(shader)


def _pixel_polyline(points, color, width):
    coords = [(x,y,0.0) for p,q in zip(points, points[1:]) for x,y in (p,q)]
    if coords:
        _draw_lines(coords, color, width)


def _marker(context, world, kind, color, size=8.0):
    screen = view3d_utils.location_3d_to_region_2d(
        context.region, context.space_data.region_3d, Vector(world), default=None)
    if screen is None:
        return
    x, y = screen
    r = size * _ui_scale(context)
    if not (0 <= x <= context.region.width and 0 <= y <= context.region.height):
        return
    if kind == "MIDPOINT":
        paths = [[(x,y+r), (x-r,y-r), (x+r,y-r), (x,y+r)]]
    elif kind == "GRID":
        paths = [[(x,y+r),(x+r,y),(x,y-r),(x-r,y),(x,y+r)]]
    elif kind == "TANGENT":
        paths = [[(x-r,y-r),(x+r,y+r)],[(x-r,y+r),(x+r,y-r)]]
    elif kind == "CURSOR":
        paths = [[(x-r,y),(x+r,y)],[(x,y-r),(x,y+r)]]
    elif kind in {"ANCHOR", "ORIGIN"}:
        paths = [[(x+r*math.cos(i*math.tau/24),y+r*math.sin(i*math.tau/24))
                  for i in range(25)]]
        if kind == "ORIGIN":
            paths += [[(x-r,y),(x+r,y)],[(x,y-r),(x,y+r)]]
    else:
        paths = [[(x-r,y-r),(x+r,y-r),(x+r,y+r),(x-r,y+r),(x-r,y-r)]]
    for path in paths:
        _pixel_polyline(path, (0.04,0.04,0.04,0.95), 4.5)
        _pixel_polyline(path, color, 2.25)


def _draw_screen_markers(context, selected, modal_here):
    if modal_here and _STATE.mode != "DIMENSION_EDIT":
        ends = _STATE.preview_endpoints
        if len(ends) == 2:
            anchor = max(0,min(1,_STATE.anchor_index))
            _marker(context, ends[1-anchor], "ENDPOINT", _COLOR_SECONDARY, 5.0)
            if _STATE.snap_world is None:
                _marker(context, ends[anchor], "CURSOR", _COLOR_PREVIEW, 9.0)
        elif len(ends) == 1 and _STATE.snap_world is None:
            _marker(context, ends[0], "CURSOR", _COLOR_PREVIEW, 7.0)
        two_handles = _STATE.owner == "BEZIER_HANDLES" or _STATE.mode == "Edit Handles"
        for i,(left,co,right) in enumerate(_STATE.preview_handles):
            _marker(context, co, "ENDPOINT", _COLOR_PREVIEW, 5.0)
            if not two_handles or i==1:
                _marker(context, left, "ANCHOR", _COLOR_SECONDARY, 5.0)
            if not two_handles or i==0:
                _marker(context, right, "ANCHOR", _COLOR_SECONDARY, 5.0)
        if _STATE.snap_world is not None:
            _marker(context, _STATE.snap_world, _STATE.snap_kind, _COLOR_SNAP, 8.0)
    elif selected and viewport_semantics.target_kind(selected) == "COMPONENT":
        anchor = int(selected.get("cpc_anchor_index", 0))
        _marker(context, library.object_endpoint_world(selected, anchor),
                "ANCHOR", _COLOR_PRIMARY, 7.0)
        _marker(context, library.object_endpoint_world(selected, 1-anchor),
                "ENDPOINT", _COLOR_SECONDARY, 5.0)


def _draw_hud_rows(context, rows, *, stable_width=False):
    """Render one bottom-left HUD and regenerate hit rectangles at that location.

    Row tuple: (text, color, field_id, value_prefix); only editable rows
    generate hit regions. Coordinates are region-local, like events.
    Selected semantic HUDs reserve a fixed width, independent of value text.
    """
    key = _view_key(context)
    _DIM_HIT_RECTS[key] = {}
    _HUD_RECTS.pop(key,None)
    if not rows:
        return
    left, right, bottom = _hud_available(context)
    available_w = right - left
    if available_w < 72 or context.region.height < 65:
        return
    scale = _ui_scale(context)
    pad = 10.0 * scale
    font = 0
    base = min(13.0 * scale,
               max(8.0, (context.region.height - 2*bottom - 2*pad) / (1.48*len(rows))))
    line_h = base * 1.48
    height = len(rows) * line_h + 2*pad
    if height > context.region.height - 2*bottom:
        return
    _font_setup(font, base)
    try:
        prepared = []
        max_w = 0.0
        fixed_width = min(available_w, 400.0*scale) if stable_width else None
        text_limit = max(1.0, (fixed_width if fixed_width is not None else available_w)-2*pad)
        for index, (text, color, field_id, prefix) in enumerate(rows):
            size = base+1 if index == 0 else base
            blf.size(font, size)
            text = str(text)
            if blf.dimensions(font,text)[0] > text_limit:
                while text and blf.dimensions(font,text+"…")[0] > text_limit:
                    text = text[:-1]
                text += "…"
            w, h = blf.dimensions(font,text)
            max_w = max(max_w,w)
            prepared.append((text,color,field_id,prefix,size,w,h))
        width = fixed_width if fixed_width is not None else min(available_w, max(185.0*scale,max_w+2*pad))
        _HUD_RECTS[key] = (left,bottom,left+width,bottom+height)
        _rectangle(left,bottom,left+width,bottom+height,_COLOR_PANEL)
        _rectangle(left,bottom+height-2*scale,left+width,bottom+height,_COLOR_PREVIEW)
        x = left+pad
        y = bottom+height-pad-base
        for index,(text,color,field_id,prefix,size,w,h) in enumerate(prepared):
            blf.size(font,size)
            # Derive non-overlapping hit rows from the same fixed layout
            # as drawing. Text length and hover do not affect the bounds.
            row_top = bottom+height-pad-index*line_h
            row_bottom = row_top-line_h
            if field_id:
                _rectangle(x-3*scale,row_bottom+1,left+width-pad+3*scale,
                           row_top-1,(0.18,0.20,0.24,0.65))
                _DIM_HIT_RECTS[key][field_id] = (
                    x-3*scale,row_bottom,left+width-pad+3*scale,row_top)
            blf.color(font,*color)
            blf.position(font,x,y,0)
            blf.draw(font,text)
            y -= line_h
    finally:
        _font_teardown(font)


def _draw_selected_semantic_hud(context, obj):
    edit_active = dimension_edit_active_here(context)
    fields = viewport_semantics.fields_for(obj)
    title = _semantic_title(obj)
    if edit_active:
        title = f"Edit • {title}"
    rows = [(title,_COLOR_TEXT,"",""),
            (_semantic_meta_line(obj),_COLOR_MUTED,"","")]
    for field in fields:
        is_active = edit_active and field.field_id == _STATE.active_field
        is_hover = edit_active and field.field_id == _STATE.hover_field and field.editable
        if is_active:
            value_text = ((_STATE.input_text or viewport_semantics.format_field_value(context, field))
                          if _STATE.scrub_active else ((_STATE.input_text or "")+"▌"))
            color = _COLOR_ACTIVE
        else:
            value_text = viewport_semantics.format_field_value(context,field)
            color = _COLOR_HOVER if is_hover else (_COLOR_TEXT if field.editable else _COLOR_MUTED)
        optical_keys = {"scotia_p1_x":"D", "scotia_p1_y":"F", "scotia_p2_x":"J",
                        "scotia_p2_y":"K", "scotia_start_tension":"L", "scotia_end_tension":"T"}
        quirk_keys={"quirk_start_width":"F","quirk_start_depth":"J",
                    "quirk_end_width":"H","quirk_end_depth":"T"}
        key = optical_keys.get(field.field_id, quirk_keys.get(field.field_id,""))
        controller=architectural_components.controller_for(obj) if obj.get("cpc_arch_instance_id") else None
        if controller and controller.get("cpc_arch_component_id") in semantic_paths.EXTENSION_IDS:
            descriptors=placement_parameters.architectural_parameters(controller.get("cpc_arch_component_id"),
                architectural_components.controller_parameters(controller))
            key=next((desc.hotkey for desc in descriptors if desc.field==field.field_id),"")
        prefix = f"[{key}] {field.label}  " if key else f"{field.label}  "
        rows.append((prefix+value_text,color,
                     field.field_id if edit_active and field.editable else "",prefix))
    if edit_active:
        from .component_handles import KINDS, CYMA, ROUND, NOSE
        kind=obj.get("cpc_arch_component_id")
        if kind in KINDS:
            label="Curve Options" if kind in CYMA|ROUND|{NOSE,'SCOTIA_PROFILE'} else "Edit Handles"
            rows.append((label+"  ›",_COLOR_HOVER,"component_handles",""))
        rows.append(("Drag • Click to type • Esc",_COLOR_MUTED,"",""))
        rows.append(("Shift Fine • Ctrl Snap",_COLOR_MUTED,"",""))
        if viewport_semantics.target_kind(obj) == "COMPONENT":
            controller=architectural_components.controller_for(obj)
            if controller and controller.get("cpc_arch_component_id") in semantic_paths.EXTENSION_IDS:
                rows.append(("U/I Ends • Q Equal • Tab Anchor",_COLOR_MUTED,"",""))
                rows.append(("G/B Direction • F/J Cycle",_COLOR_MUTED,"",""))
                if controller.get("cpc_arch_component_id") in {"QUIRK_BEAD","STEP_PROFILE"}:
                    rows.append(("Shift+Q Equal Steps/Quirks",_COLOR_MUTED,"",""))
            elif controller and controller.get("cpc_arch_component_id")=="QUIRK_BEAD":
                equal=bool(getattr(controller,"cpc_arch_equal_quirks",False))
                rows.append(("W/D bead • F/J both quirks" if equal else "W/D bead • F/J start • H/T end",_COLOR_MUTED,"",""))
                rows.append((f"Q Equal {'On' if equal else 'Off'} • Tab anchor",_COLOR_MUTED,"",""))
            elif any(f.field_id == "scotia_p1_x" for f in fields):
                rows.append(("W/H size • D/F P1 • J/K P2 • L/T tension",_COLOR_MUTED,"",""))
            else:
                rows.append(("Tab Anchor • L/W/H/D/F/J",_COLOR_MUTED,"",""))
        # Reserve the status row even with an empty message. Removing it
        # on hover used to move every dimension under a stationary pointer.
        color = _COLOR_ERROR if _STATE.message.startswith("Error") else _COLOR_MUTED
        rows.append((_STATE.message or " ",color,"",""))
    _draw_hud_rows(context,rows,stable_width=True)


def _draw_measurements(context):
    """Stable exterior label for one curve; docked summary for selection."""
    key=_view_key(context)
    ui=_ui_scale(context)
    left,right,margin=_hud_available(context)
    region=context.region
    headers=[(r.x,r.y,r.width,r.height) for r in context.area.regions
             if r.type in {'HEADER','TOOL_HEADER','ASSET_SHELF_HEADER'} and r.height>1]
    top=dimension_layout.header_safe_top((region.x,region.y,region.width,region.height),
                                        headers,margin,64*ui)
    view=(left,margin,right,top)
    available_width=right-left
    available_height=view[3]-view[1]
    if available_width<70*ui or available_height<50*ui:return
    _DIM_HIT_RECTS[key]={}
    _HUD_RECTS.pop(key,None)
    font=0
    pad=7*ui

    def prepare(labels,*,docked=False):
        """Keep the total and selected count visible on short viewports."""
        strings=list(labels)
        if docked:
            max_lines=max(2,int((available_height-2*pad-3*ui)/(18*ui)))
            if len(strings)>max_lines:
                omitted=len(strings)-max_lines+1
                strings=strings[:max_lines-1]+[f"… {omitted} more rows"]
        sizes=[(14 if i==0 else 12)*ui for i in range(len(strings))]
        line_heights=[size*1.5 for size in sizes]
        max_text=max(40*ui,min(available_width-2*pad,460*ui if docked else available_width))
        if docked:
            # Middle ellipsis preserves the numeric length at the right
            # even when Blender object/component names are long.
            for i,(text,size) in enumerate(zip(strings,sizes)):
                blf.size(font,size)
                if blf.dimensions(font,text)[0]<=max_text:continue
                lo=(len(text)+1)//2;hi=lo
                while lo>0 or hi<len(text):
                    if lo>0:lo-=1
                    if hi<len(text):hi+=1
                    short=text[:lo]+"…"+text[hi:]
                    if blf.dimensions(font,short)[0]<=max_text:
                        strings[i]=short;break
                else:strings[i]="…"
        widths=[]
        for text,size in zip(strings,sizes):
            blf.size(font,size);widths.append(blf.dimensions(font,text)[0])
        return strings,sizes,line_heights,max(widths)+2*pad,sum(line_heights)+2*pad

    def draw_card(prepared,box,plan=None):
        strings,sizes,line_heights,_,_=prepared
        x,y,X,Y=box
        color=_COLOR_PREVIEW
        if plan is not None:
            _pixel_polyline([plan.anchor,plan.leader_end],color,1.5)
            ax,ay=plan.anchor
            _rectangle(ax-2*ui,ay-2*ui,ax+2*ui,ay+2*ui,color)
        _rectangle(x,y,X,Y,_COLOR_PANEL)
        _rectangle(x,Y-1.5*ui,X,Y,color)
        yy=Y-pad
        for i,(text,size,line_h) in enumerate(zip(strings,sizes,line_heights)):
            blf.size(font,size)
            blf.color(font,*(_COLOR_TEXT if i==0 else _COLOR_MUTED))
            blf.position(font,x+pad,yy-size,0);blf.draw(font,text)
            yy-=line_h

    def dock(labels):
        prepared=prepare(labels,docked=True)
        width,height=prepared[-2:]
        if width>available_width or height>available_height:
            _draw_hud_rows(context,[(text,_COLOR_TEXT if i==0 else _COLOR_MUTED,"","")
                                     for i,text in enumerate(labels)])
            return
        draw_card(prepared,(right-width,view[3]-height,right,view[3]))

    _font_setup(font,14*ui)
    try:
        selected_objects=dimension_tools.selected_targets(context)
        if len(selected_objects)>1:
            _MEASURE_CALL_OUTS.pop(key,None)
            _MEASURE_GUIDES.pop(key,None)
            summary=dimension_tools.selection_summary(context,selected_objects)
            dock(dimension_tools.selection_rows(context,summary))
            return
        obj=dimension_tools.target(context)
        if not obj:
            _MEASURE_CALL_OUTS.pop(key,None)
            _MEASURE_GUIDES.pop(key,None)
            dock(["Dimensions","Select a Bézier or Poly curve"]);return
        try:d=dimension_tools.measure_curve(obj)
        except ValueError as exc:
            _MEASURE_CALL_OUTS.pop(key,None)
            _MEASURE_GUIDES.pop(key,None)
            dock(["Dimensions",str(exc)]);return
        identity=(context.scene.as_pointer(),obj.as_pointer())
        old=_MEASURE_CALL_OUTS.get(key)
        previous=old[1] if old and old[0]==identity else None
        was_docked=bool(old and old[0]==identity and old[2])
        parts=dimension_tools.connected_parts(context,obj)
        labels=dimension_tools.annotation_rows(context,obj,d,parts,include_optional=False)

        def fallback():
            _MEASURE_CALL_OUTS[key]=(identity,None,True)
            dock(labels)

        project=lambda p:view3d_utils.location_3d_to_region_2d(
            context.region,context.space_data.region_3d,p,default=None)
        def projected_paths(part):
            result=[]
            for path in dimension_tools.world_paths(part):
                chunk=[]
                for p in path:
                    pos=project(p)
                    if pos is None or not all(math.isfinite(x) for x in pos):
                        if chunk:result.append(chunk);chunk=[]
                    else:chunk.append(tuple(pos))
                if chunk:result.append(chunk)
            return result
        selected=projected_paths(obj)
        paths=list(selected)
        for part in parts:
            if part!=obj:paths.extend(projected_paths(part))
        # Place optional drafting guides before the length card. Reserve
        # their text bounds so the sticky callout cannot cover them.
        reserved=[]
        previous_guides=_MEASURE_GUIDES.get(key)
        previous_guides=previous_guides[1] if previous_guides and previous_guides[0]==identity else {}
        guides={}
        settings=context.scene.cpc_settings
        def text_size(text):
            blf.size(font,12*ui)
            return (blf.dimensions(font,text)[0]+4*ui,16*ui)
        def guide_text(box,text,color):
            blf.size(font,12*ui)
            blf.color(font,*color)
            blf.position(font,box[0]+2*ui,box[1]+3*ui,0)
            blf.draw(font,text)
            reserved.append(box)
        def stroke(path,color,width=1.2):
            # Clip witness strokes to the header-safe viewing rectangle.
            # Batch the entire polyline rather than creating a GPU batch
            # for each individual angular sample.
            coords=[]
            for a,b in zip(path,path[1:]):
                clipped=dimension_layout._clip_interval(a,b,view)
                if clipped is None:continue
                lo,hi=clipped
                u=(a[0]+(b[0]-a[0])*lo,a[1]+(b[1]-a[1])*lo)
                v=(a[0]+(b[0]-a[0])*hi,a[1]+(b[1]-a[1])*hi)
                coords.extend(((u[0],u[1],0.),(v[0],v[1],0.)))
            if coords:_draw_lines(coords,color,width)
        if settings.measure_show_junctions:
            for i,g in enumerate(dimension_tools.junction_display_geometry(context,obj,parts)):
                pp=project(g.point)
                # Projection of actual incoming/outgoing tangent directions.
                extent=max(d.width,d.height,d.thickness,1e-6)*.1
                pa=project(g.point+extent*g.incoming)
                pb=project(g.point+extent*g.outgoing)
                text=f"{g.degrees:.2f}°"
                angle=None
                if pp is not None and pa is not None and pb is not None:
                    old_angle=previous_guides.get(("angle",i,g.convention))
                    angle=dimension_layout.place_angle(tuple(pp),tuple(pa-pp),tuple(pb-pp),
                        text_size(text),view,paths,scale=ui,reserved=reserved,
                        preferred_radius=old_angle.radius if old_angle else None)
                if angle is None:
                    labels.append(dimension_tools.junction_display_label(context,g)+"  "+text);continue
                guides[("angle",i,g.convention)]=angle
                color=_COLOR_PRIMARY
                for ray in angle.rays:stroke(ray,color,1.)
                stroke(angle.arc,color,1.5)
                guide_text(angle.box,text,color)
        if settings.measure_show_size:
            lo,hi=d.low,d.high
            middle=project((lo+hi)*.5)
            def edge(a,b,hint):
                a,b=project(Vector(a)),project(Vector(b))
                if a is None or b is None:return None,None,hint
                if middle is not None:
                    delta=(a+b)*.5-middle
                    if delta.length>1e-6:hint=tuple(delta)
                return tuple(a),tuple(b),hint
            # World X/Y bounds regardless of the component's rotation.
            width_edges=[
                edge((lo.x,hi.y,lo.z),(hi.x,hi.y,lo.z),(0,1)),
                edge((lo.x,lo.y,lo.z),(hi.x,lo.y,lo.z),(0,-1))]
            height_edges=[
                edge((hi.x,lo.y,lo.z),(hi.x,hi.y,lo.z),(1,0)),
                edge((lo.x,lo.y,lo.z),(lo.x,hi.y,lo.z),(-1,0))]
            for name,value,edges in (("W",d.width,width_edges),("H",d.height,height_edges)):
                if value<1e-12:continue
                text=f"{name} {dimension_tools.format_context(context,value)}"
                ruler=dimension_layout.place_ruler(edges,text_size(text),view,paths,scale=ui,
                        reserved=reserved,previous=previous_guides.get(name))
                if ruler is None:labels.append(text);continue
                guides[name]=ruler
                for witness in ruler.witness:stroke(witness,_COLOR_SECONDARY,1.)
                stroke(ruler.line,_COLOR_SECONDARY,1.35)
                for tick in ruler.ticks:stroke(tick,_COLOR_SECONDARY,1.5)
                guide_text(ruler.box,text,_COLOR_SECONDARY)
            if d.thickness>max(1e-9,max(d.width,d.height)*1e-6):
                labels.append("Z "+dimension_tools.format_context(context,d.thickness))
        _MEASURE_GUIDES[key]=(identity,guides)
        if len(_MEASURE_GUIDES)>32:
            for stale in list(_MEASURE_GUIDES)[:-32]:_MEASURE_GUIDES.pop(stale,None)
        frame=dimension_layout.anchor_on_paths(selected,view)
        if frame is None:fallback();return
        anchor,tangent=frame
        preferred=None
        if d.arc:
            center=project(d.arc.center)
            if center is not None:preferred=(anchor[0]-center.x,anchor[1]-center.y)
        prepared=prepare(labels)
        width,height=prepared[-2:]
        # A docked label needs additional clearance before returning to
        # an inline placement. This prevents flashing at tight zoom limits.
        plan=dimension_layout.place_callout(anchor,tangent,paths,(width,height),view,
                    preferred=preferred,reserved=reserved,clearance=(11 if was_docked else 6)*ui,previous=previous)
        if plan is None or plan.crossings:
            fallback();return
        _MEASURE_CALL_OUTS[key]=(identity,plan,False)
        if len(_MEASURE_CALL_OUTS)>32:
            for stale in list(_MEASURE_CALL_OUTS)[:-32]:_MEASURE_CALL_OUTS.pop(stale,None)
        draw_card(prepared,plan.box,plan)
    finally:
        _font_teardown(font)


def _draw_2d():
    context = bpy.context
    measure=bool(getattr(_settings(context),"measure_dimensions",False)) and not _modal_active_here(context)
    if not measure:
        _MEASURE_CALL_OUTS.pop(_view_key(context),None)
        _MEASURE_GUIDES.pop(_view_key(context),None)
    from . import component_handles
    stage=component_handles.active
    if stage is None and not enabled(context) and not measure:
        _DIM_HIT_RECTS.pop(_view_key(context),None)
        _HUD_RECTS.pop(_view_key(context),None)
        return
    old_blend = gpu.state.blend_get()
    old_depth = gpu.state.depth_test_get()
    try:
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_test_set('NONE')
        modal_here = _modal_active_here(context)
        selected = _selected_semantic_target(context)
        if not modal_here and enabled(context):
            from . import assembly_editor
            assembly_editor.object_axes(context)
        if measure:
            _draw_measurements(context)
            return
        if modal_here and stage is not None:
            stage.draw(context)
            return
        if modal_here and _STATE.snap_world and _STATE.axis_refs:
            component_handles.guides(context,_STATE.axis_refs,_STATE.snap_world)
        _draw_screen_markers(context, selected, modal_here)
        if modal_here and _STATE.mode != "DIMENSION_EDIT":
            mode = _STATE.mode.replace('_',' ').title() if _STATE.mode else "Place"
            active = _STATE.active_field.replace('_',' ').title() if _STATE.active_field else ""
            line = mode
            if active and active.lower() != mode.lower():
                line += f" • {active}"
            if _STATE.anchor_label:
                line += f" • {_STATE.anchor_label}"
            lines = [_STATE.title,line] + _STATE.lines
            if _STATE.snap_label:
                lines.append(f"Snap • {_STATE.snap_label}")
            rows = [(str(t),_COLOR_TEXT if i == 0 else _COLOR_MUTED,"","")
                    for i,t in enumerate(lines) if t]
            _draw_hud_rows(context,rows)
        elif selected:
            _draw_selected_semantic_hud(context,selected)
        else:
            _DIM_HIT_RECTS.pop(_view_key(context),None)
            _HUD_RECTS.pop(_view_key(context),None)
    except Exception as exc:
        print(f"[Curve Profile Creator] viewport 2D overlay warning: {exc}")
    finally:
        gpu.state.depth_test_set(old_depth)
        gpu.state.blend_set(old_blend)


def ensure_handlers():
    """Create CPC viewport draw handlers only after user interaction requests them."""
    global _HANDLER_3D, _HANDLER_2D
    if _HANDLER_3D is None:
        _HANDLER_3D = bpy.types.SpaceView3D.draw_handler_add(_draw_3d, (), 'WINDOW', 'POST_VIEW')
    if _HANDLER_2D is None:
        _HANDLER_2D = bpy.types.SpaceView3D.draw_handler_add(_draw_2d, (), 'WINDOW', 'POST_PIXEL')
    tag_redraw_all()


def remove_handlers():
    """Remove CPC viewport draw handlers if they were created."""
    global _HANDLER_3D, _HANDLER_2D
    if _HANDLER_3D is not None:
        try:
            bpy.types.SpaceView3D.draw_handler_remove(_HANDLER_3D, 'WINDOW')
        except Exception:
            pass
        _HANDLER_3D = None
    if _HANDLER_2D is not None:
        try:
            bpy.types.SpaceView3D.draw_handler_remove(_HANDLER_2D, 'WINDOW')
        except Exception:
            pass
        _HANDLER_2D = None
    _DIM_HIT_RECTS.clear()
    _HUD_RECTS.clear()
    _MEASURE_CALL_OUTS.clear()
    _MEASURE_GUIDES.clear()
    tag_redraw_all()


def shutdown():
    """Clean up runtime overlay state when the extension is disabled."""
    clear_modal()
    remove_handlers()
