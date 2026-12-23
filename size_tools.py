"""Hidden catalogue-size guides and recipe-preserving profile fitting."""

import math

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from mathutils import Vector

from . import connected_transforms, geometry, interaction_units, profile_transforms, properties, viewport_overlay

_EXAMPLE = '5/8″ x 13/16″'
_KEYMAPS = []


def _available(context):
    return (getattr(context, "mode", "") == 'OBJECT'
            and getattr(getattr(context, "scene", None), "cpc_settings", None) is not None
            and not viewport_overlay.interaction_active())


def _is_profile(obj):
    return bool(obj and obj.type == 'CURVE' and obj.get("cpc_profile")
                and not obj.get("cpc_part") and not obj.get("cpc_preview"))


def _selected_profiles(context):
    return [obj for obj in getattr(context, "selected_objects", ()) if _is_profile(obj)]


def _selected_profile(context):
    profiles = _selected_profiles(context)
    return profiles[0] if len(profiles) == 1 else None


def _named_profile(context, name):
    obj = context.view_layer.objects.get(name)
    return obj if _is_profile(obj) else None


def _profile_search(self, context, edit_text):
    return [obj.name for obj in context.view_layer.objects
            if _is_profile(obj) and edit_text.casefold() in obj.name.casefold()]


def _profile_for_fit(context, name):
    # An explicit dialog choice must never fall back to another profile.
    return _named_profile(context, name) if name else _selected_profile(context)


def _profile_editing(context, profile):
    editing_id = context.scene.cpc_settings.editing_profile_id
    return bool(editing_id and profile.get("cpc_profile_id") == editing_id)


def _selected_reference(context):
    refs = [obj for obj in context.selected_objects if obj.type == 'MESH']
    return refs[0] if len(refs) == 1 else None


def _metres_per_unit(context):
    units = context.scene.unit_settings
    return float(units.scale_length) if units.system != 'NONE' else 1.0


def _dimensions(context, text, swap):
    values = interaction_units.parse_rectangle_size(text)
    result = tuple(value / _metres_per_unit(context) for value in values)
    if not all(1e-12 <= value <= 1e12 for value in result):
        raise ValueError("Dimensions are outside the usable scene range")
    return result[::-1] if swap else result


def _clipboard_size(context):
    text = context.window_manager.clipboard
    try:
        interaction_units.parse_rectangle_size(text)
        return text.strip()
    except ValueError:
        return _EXAMPLE


def _draw_size(layout, context, op):
    layout.prop(op, "size")
    layout.prop(op, "swap_xy")
    try:
        w, h = _dimensions(context, op.size, op.swap_xy)
        _draw_dimensions(layout, context, w, h)
    except ValueError as exc:
        layout.label(text=str(exc), icon='ERROR')


def _draw_dimensions(layout, context, w, h):
    scale = _metres_per_unit(context)
    layout.label(text=f"X {w * scale * 1000:.6g} mm  ×  Y {h * scale * 1000:.6g} mm")


def _bounds(points):
    points = list(points)
    if not points or any(not math.isfinite(v) for p in points for v in p):
        raise ValueError("No usable geometry")
    return (Vector(tuple(min(p[i] for p in points) for i in range(3))),
            Vector(tuple(max(p[i] for p in points) for i in range(3))))


def _cubic_extrema(a, b, c, d):
    """Exact cubic bounds candidates (world coordinates, not handle bounds)."""
    yield a
    yield d
    for i in range(3):
        # Derivative after dividing by three: A*t*t + B*t + C.
        A = -a[i] + 3*b[i] - 3*c[i] + d[i]
        B = 2*(a[i] - 2*b[i] + c[i])
        C = b[i] - a[i]
        scale = max(abs(A), abs(B), abs(C))
        if scale == 0:
            continue
        A, B, C = A/scale, B/scale, C/scale
        if abs(A) < 1e-14:
            roots = (-C/B,) if abs(B) > 1e-14 else ()
        else:
            disc = B*B - 4*A*C
            if disc < 0:
                continue
            q = -0.5*(B + math.copysign(math.sqrt(disc), B))
            roots = (q/A, C/q) if q else (-B/(2*A),)
        for t in roots:
            if 0 < t < 1:
                u = 1-t
                yield u**3*a + 3*u*u*t*b + 3*u*t*t*c + t**3*d


def profile_bounds(profile):
    """World-space authored curve bounds, including all Bézier extrema."""
    matrix = profile.matrix_world
    if any(abs(matrix[2][i]) > 1e-6 * max(1e-12, matrix.col[i].to_3d().length)
           for i in (0, 1)):
        raise ValueError("Profile must lie in the XY plane")
    points = []
    for spline in profile.data.splines:
        if spline.type == 'POLY':
            points.extend(matrix @ p.co.to_3d() for p in spline.points)
        elif spline.type == 'BEZIER':
            bp = spline.bezier_points
            count = len(bp)
            if count == 1:
                points.append(matrix @ bp[0].co)
            for i in range(count if spline.use_cyclic_u and count > 1 else max(0, count-1)):
                a, b = bp[i], bp[(i+1) % count]
                points.extend(_cubic_extrema(matrix @ a.co, matrix @ a.handle_right,
                                             matrix @ b.handle_left, matrix @ b.co))
        else:
            raise ValueError("Fit supports Bézier and Poly profiles")
    low, high = _bounds(points)
    if high.z - low.z > 1e-6 * max(high.x-low.x, high.y-low.y, 1e-9):
        raise ValueError("Profile must lie in the XY plane")
    return low, high


def reference_bounds(obj):
    """Accept a real axis-aligned planar quad, including imported guides."""
    if obj is None or len(obj.data.vertices) != 4 or len(obj.data.polygons) != 1:
        raise ValueError("Select one rectangular mesh and one CPC profile")
    if len(obj.data.polygons[0].vertices) != 4:
        raise ValueError("Reference must be a single rectangle")
    points = [obj.matrix_world @ v.co for v in obj.data.vertices]
    low, high = _bounds(points)
    w, h = high.x-low.x, high.y-low.y
    if min(w, h) <= 0 or high.z-low.z > 1e-6*max(w,h):
        raise ValueError("Reference must lie in the XY plane")
    corners = set()
    for point in points:
        indices = []
        for axis, width in enumerate((w, h)):
            fraction = (point[axis]-low[axis])/width
            if min(abs(fraction), abs(fraction-1)) > 1e-5:
                raise ValueError("Reference must be aligned with X/Y")
            indices.append(int(fraction > .5))
        corners.add(tuple(indices))
    if len(corners) != 4:
        raise ValueError("Reference must have four distinct corners")
    return low, high


class CPC_OT_PastePolygonSize(bpy.types.Operator):
    bl_idname = "cpc.paste_polygon_size"
    bl_label = "CPC: Paste Polygon Size"
    bl_description = "Create a non-rendering XY reference quad from pasted catalogue dimensions"
    bl_options = {'REGISTER', 'UNDO'}

    size: StringProperty(name="Size", default=_EXAMPLE, options={'SKIP_SAVE'})
    swap_xy: BoolProperty(name="Swap X/Y", default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _available(context)

    def invoke(self, context, event):
        self.size = _clipboard_size(context)
        self.swap_xy = False
        return context.window_manager.invoke_props_dialog(self, width=320)

    def draw(self, context):
        _draw_size(self.layout, context, self)

    def execute(self, context):
        try:
            w, h = _dimensions(context, self.size, self.swap_xy)
        except ValueError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        mesh = bpy.data.meshes.new("CPC Size Reference")
        mesh.from_pydata([(0,0,0), (w,0,0), (w,h,0), (0,h,0)], [], [(0,1,2,3)])
        mesh.update()
        obj = bpy.data.objects.new("CPC Size Reference", mesh)
        context.collection.objects.link(obj)
        obj.display_type = 'WIRE'
        obj.hide_render = True
        obj["cpc_size_reference"] = True
        for selected in context.selected_objects:
            selected.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        return {'FINISHED'}


class CPC_OT_FitProfileSize(bpy.types.Operator):
    bl_idname = "cpc.fit_profile_size"
    bl_label = "CPC: Fit Profile to Size"
    bl_description = "Center or uniformly scale a committed CPC profile inside a pasted size or selected rectangle"
    bl_options = {'REGISTER', 'UNDO'}

    size: StringProperty(name="Size", default=_EXAMPLE, options={'SKIP_SAVE'})
    swap_xy: BoolProperty(name="Swap X/Y", default=False, options={'SKIP_SAVE'})
    profile_name: StringProperty(name="Profile", description="Committed CPC profile to resize or move",
                                 search=_profile_search, options={'SKIP_SAVE'})
    target: EnumProperty(name="Target", items=[
        ('PASTED', "Pasted Size", "Origin to positive X/Y on the profile plane"),
        ('REFERENCE', "Rectangle", "Selected axis-aligned mesh rectangle")],
        default='PASTED', options={'SKIP_SAVE'})
    mode: EnumProperty(name="Mode", items=[
        ('FIT', "Fit", "Scale uniformly to fit inside and center"),
        ('MOVE', "Move Only", "Center without resizing")],
        default='FIT', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        # Keep the command discoverable even before selecting a profile.
        # Selection is validated in the dialog and at execution instead.
        return _available(context)

    def invoke(self, context, event):
        selected = _selected_profiles(context)
        profile = selected[0] if len(selected) == 1 else None
        if not selected:
            active = context.scene.cpc_settings.active_profile
            if _is_profile(active) and _named_profile(context, active.name):
                profile = active
        self.profile_name = profile.name if profile else ""
        self.size = _clipboard_size(context)
        self.swap_xy = False
        self.target = 'REFERENCE' if _selected_reference(context) else 'PASTED'
        self.mode = 'FIT'
        return context.window_manager.invoke_props_dialog(self, width=340)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "profile_name")
        profile = _profile_for_fit(context, self.profile_name)
        if not profile:
            layout.label(text="Choose or commit a CPC profile", icon='INFO')
        elif _profile_editing(context, profile):
            layout.label(text="Commit component edits before fitting", icon='ERROR')
        layout.prop(self, "target", expand=True)
        layout.prop(self, "mode", expand=True)
        if self.target == 'PASTED':
            _draw_size(layout, context, self)
        else:
            try:
                low, high = reference_bounds(_selected_reference(context))
                _draw_dimensions(layout, context, high.x-low.x, high.y-low.y)
            except ValueError as exc:
                layout.label(text=str(exc), icon='ERROR')
        if profile and geometry.profile_users(profile):
            layout.label(text="Shared sweeps will update", icon='INFO')

    def execute(self, context):
        profile = _profile_for_fit(context, self.profile_name)
        try:
            if profile is None:
                raise ValueError("Choose or commit a CPC profile first")
            if _profile_editing(context, profile):
                raise ValueError("Commit component edits before fitting")
            if profile.data.users > 1 or profile.data.library or profile.library:
                raise ValueError("Make the profile curve single-user and local first")
            if profile.data.bevel_object or profile.data.extrude or profile.data.bevel_depth or profile.modifiers:
                raise ValueError("Fit the plain profile curve, not its swept or modified result")
            context.view_layer.update()
            lo, hi = profile_bounds(profile)
            center = (lo + hi)*.5
            if self.target == 'REFERENCE':
                target_lo, target_hi = reference_bounds(_selected_reference(context))
                extent = target_hi-target_lo
                if abs(target_lo.z-center.z) > 1e-6*max(extent.x, extent.y):
                    raise ValueError("Profile and rectangle must share the XY plane")
            else:
                w, h = _dimensions(context, self.size, self.swap_xy)
                target_lo, target_hi = Vector((0,0,center.z)), Vector((w,h,center.z))
                extent = target_hi-target_lo
            desired = (target_lo + target_hi)*.5
            dimensions = hi-lo
            ratios = [extent[i]/dimensions[i] for i in (0,1) if dimensions[i] > 0]
            if not ratios:
                raise ValueError("Profile has no extent")
            factor = min(ratios) if self.mode == 'FIT' else 1.0
            state = profile_transforms.profile_placement_state(profile)
            scale = state["uniform_scale"]*factor
            if not math.isfinite(scale) or not .001 <= scale <= 1e12:
                raise ValueError("Resulting profile scale is outside the usable range")
            try:
                inverse = profile.matrix_world.inverted()
            except ValueError as exc:
                raise ValueError("Profile object transform is singular") from exc
            local_center, local_target = inverse @ center, inverse @ desired
            offset = local_target + factor * (Vector((state["offset_x"], state["offset_y"], 0))-local_center)
            new_state = dict(state, uniform_scale=scale, offset_x=offset.x, offset_y=offset.y)
            if not all(math.isfinite(new_state[k]) for k in ("offset_x", "offset_y")):
                raise ValueError("Invalid profile offset")
        except ValueError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        connected_transforms.end_profile_transform(profile)
        properties.capture_profile_adjust_baseline(profile)
        properties.set_profile_placement_state(context.scene.cpc_settings, context, profile, state=new_state)
        if self.mode == 'MOVE' and (dimensions.x > extent.x or dimensions.y > extent.y):
            self.report({'INFO'}, "Centered without resizing; profile exceeds rectangle")
        return {'FINISHED'}


class VIEW3D_MT_CPCSizeTools(bpy.types.Menu):
    bl_idname = "VIEW3D_MT_cpc_size_tools"
    bl_label = "CPC Size Tools"

    def draw(self, context):
        layout = self.layout
        layout.operator_context = 'INVOKE_DEFAULT'
        layout.operator("cpc.paste_polygon_size")
        layout.operator("cpc.fit_profile_size")


def _draw_size_menu(self, context):
    self.layout.menu("VIEW3D_MT_cpc_size_tools")


_OPERATORS = (CPC_OT_PastePolygonSize, CPC_OT_FitProfileSize)
_CLASSES = (*_OPERATORS, VIEW3D_MT_CPCSizeTools)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    # F3 is Menu Search; registering the operator alone does not expose it.
    bpy.types.VIEW3D_MT_object.append(_draw_size_menu)
    config = bpy.context.window_manager.keyconfigs.addon
    if config:
        km = config.keymaps.new(name='Object Mode', space_type='EMPTY')
        for cls, key in zip(_OPERATORS, ('P', 'F')):
            kmi = km.keymap_items.new(cls.bl_idname, key, 'PRESS', alt=True, shift=True, head=True)
            _KEYMAPS.append((km, kmi))


def unregister():
    bpy.types.VIEW3D_MT_object.remove(_draw_size_menu)
    for km, kmi in _KEYMAPS:
        km.keymap_items.remove(kmi)
    _KEYMAPS.clear()
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
