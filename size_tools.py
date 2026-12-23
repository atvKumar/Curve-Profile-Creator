"""Hidden catalogue-size guides and recipe-preserving profile fitting."""

import math

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from mathutils import Matrix, Vector

from . import (component_assembly, connected_transforms, geometry,
               interaction_units, junctions, operators, profile_transforms, properties,
               viewport_overlay, viewport_semantics)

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


def _active_parts(context):
    return operators._active_builder_parts(context.scene, context.scene.cpc_settings)


def _subject(context, subject, profile_name=""):
    if subject != 'AUTO':
        return subject
    if any(junctions.reconnect_eligible(o) for o in context.selected_objects):
        return 'SELECTED'
    if profile_name or _selected_profile(context):
        return 'PROFILE'
    if _active_parts(context):
        return 'BUILD'
    return 'PROFILE'


def _component_parts(context, subject):
    allowed = _active_parts(context)
    selected = (allowed if subject == 'BUILD' else
                [o for o in context.selected_objects if junctions.reconnect_eligible(o)])
    if not selected:
        raise ValueError("Select CPC components or choose Current Build")
    active = context.object if context.object in selected else selected[0]
    return component_assembly.selection(selected, active, allowed)


def _group_bounds(parts):
    lo, hi = _bounds(point for part in parts for point in profile_bounds(part))
    if hi.z-lo.z > 1e-6*max(hi.x-lo.x, hi.y-lo.y, 1e-9):
        raise ValueError("Components must share the XY plane")
    return lo, hi


def _fit_target(context, op, low, high):
    center = (low+high)*.5
    if op.target == 'REFERENCE':
        target_lo, target_hi = reference_bounds(_selected_reference(context))
        extent = target_hi-target_lo
        if abs(target_lo.z-center.z) > 1e-6*max(extent.x, extent.y):
            raise ValueError("Source and rectangle must share the XY plane")
    else:
        w, h = _dimensions(context, op.size, op.swap_xy)
        target_lo, target_hi = Vector((0,0,center.z)), Vector((w,h,center.z))
        extent = target_hi-target_lo
    dimensions = high-low
    ratios = [extent[i]/dimensions[i] for i in (0,1) if dimensions[i] > 0]
    if not ratios:
        raise ValueError("Source has no extent")
    factor = min(ratios) if op.mode == 'FIT' else 1.0
    if not math.isfinite(factor) or not 1e-9 <= factor <= 1e9:
        raise ValueError("Resulting scale is outside the usable range")
    return center, (target_lo+target_hi)*.5, factor, dimensions, extent


def _fit_components(context, parts, center, desired, factor):
    """Resize semantic dimensions once per packed component, then rebase all
    part origins by the same affine map. No new Object Scale is introduced.
    """
    if any(component_assembly._external_links(parts, junctions.component_objects())):
        raise ValueError("Detach external connections or select the complete connected group")
    if any(p.data.users > 1 or p.library or p.data.library or p.modifiers or
           p.data.bevel_object or p.data.bevel_depth or p.data.extrude for p in parts):
        raise ValueError("Fit requires plain local single-user component curves")
    matrices = {p: p.matrix_world.copy() for p in parts}
    original_bounds = {p: profile_bounds(p) for p in parts}
    settings = context.scene.cpc_settings
    maintain = settings.maintain_connected_parts
    resizing = abs(factor-1.) > 1e-9
    # Regeneration may replace curve data or change stored lengths. Keep a
    # rollback copy until verified; Move Only needs only the original matrix.
    backups = {}
    try:
        if resizing:
            for p in parts:
                backups[p] = (p.data.copy(), p.data.name, p.id_properties_ensure().to_dict())
        settings.maintain_connected_parts = False
        if resizing:
            done = set()
            for part in parts:
                if part in done:
                    continue
                if part.get("cpc_custom_bezier") and not part.get("cpc_parametric"):
                    part.data.transform(Matrix.Diagonal((factor,factor,1.,1.)))
                    done.add(part)
                else:
                    state = viewport_semantics.capture_uniform_resize_state(part)
                    if not viewport_semantics.apply_uniform_resize_state(part, state, factor, context,
                            preserve_anchor=False, propagate_connected=False):
                        raise ValueError("Could not resize component " + part.name)
                    done.update(viewport_semantics.uniform_resize_scope(part))
        # Semantic updates may move or turn packed members temporarily.
        # Uniformly scaled intrinsic geometry uses the same original frame.
        for part, matrix in matrices.items():
            transform = matrix.copy()
            delta = matrix.translation-center
            transform.translation = desired+Vector((factor*delta.x,factor*delta.y,delta.z))
            part.matrix_world = transform
            part.update_tag()
        connected_transforms.sync_objects(parts)
        context.view_layer.update()
        connected_transforms.sync_objects(parts)
        # Guard semantic clamping: a fit that cannot retain the requested
        # proportions is cancelled rather than silently distorting the parts.
        for part in parts:
            if resizing:
                old_lo,old_hi = original_bounds[part]
                lo,hi = profile_bounds(part)
                expected_lo = desired+Vector((factor*(old_lo.x-center.x),factor*(old_lo.y-center.y),old_lo.z-center.z))
                expected_hi = desired+Vector((factor*(old_hi.x-center.x),factor*(old_hi.y-center.y),old_hi.z-center.z))
                tolerance = max(1e-7, (expected_hi-expected_lo).length*2e-5)
                if (lo-expected_lo).length > tolerance or (hi-expected_hi).length > tolerance:
                    raise ValueError("Requested size exceeds component dimension limits")
    except Exception:
        for part, matrix in matrices.items():
            if part in backups:
                backup, name, metadata = backups[part]
                replaced = part.data
                part.data = backup
                if replaced.users == 0:
                    bpy.data.curves.remove(replaced)
                backup.name = name
                for key in list(part.keys()):
                    if key not in metadata:
                        del part[key]
                for key, value in metadata.items():
                    part[key] = value
            part.matrix_world = matrix
            part.update_tag()
        connected_transforms.sync_objects(parts)
        context.view_layer.update()
        connected_transforms.sync_objects(parts)
        raise
    else:
        for backup, _, _ in backups.values():
            if backup.users == 0:
                bpy.data.curves.remove(backup)
    finally:
        settings.maintain_connected_parts = maintain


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
    bl_description = "Center or uniformly fit CPC construction parts or a committed profile to a size"
    bl_options = {'REGISTER', 'UNDO'}

    size: StringProperty(name="Size", default=_EXAMPLE, options={'SKIP_SAVE'})
    swap_xy: BoolProperty(name="Swap X/Y", default=False, options={'SKIP_SAVE'})
    subject: EnumProperty(name="Source", items=[
        ('AUTO', "Auto", "Use selected components, current build, or selected profile"),
        ('SELECTED', "Selected Parts", "Fit selected CPC components as one group"),
        ('BUILD', "Current Build", "Fit all components in the current Build/Edit session"),
        ('PROFILE', "Committed Profile", "Fit a committed CPC profile")],
        default='AUTO', options={'SKIP_SAVE'})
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
        self.subject = _subject(context, 'AUTO')
        self.profile_name = profile.name if profile and self.subject == 'PROFILE' else ""
        self.size = _clipboard_size(context)
        self.swap_xy = False
        self.target = 'REFERENCE' if _selected_reference(context) else 'PASTED'
        self.mode = 'FIT'
        return context.window_manager.invoke_props_dialog(self, width=340)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "subject")
        subject = _subject(context, self.subject, self.profile_name)
        profile = None
        if subject == 'PROFILE':
            layout.prop(self, "profile_name")
            profile = _profile_for_fit(context, self.profile_name)
            if not profile:
                layout.label(text="Choose a committed CPC profile", icon='INFO')
            elif _profile_editing(context, profile):
                layout.label(text="Commit component edits before fitting", icon='ERROR')
        else:
            try:
                parts = _component_parts(context, subject)
                layout.label(text=f"{len(parts)} component parts")
            except ValueError as exc:
                layout.label(text=str(exc), icon='ERROR')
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
        subject = _subject(context, self.subject, self.profile_name)
        if subject != 'PROFILE':
            try:
                context.view_layer.update()
                parts = _component_parts(context, subject)
                lo, hi = _group_bounds(parts)
                center, desired, factor, dimensions, extent = _fit_target(context, self, lo, hi)
                _fit_components(context, parts, center, desired, factor)
                if self.mode == 'MOVE' and (dimensions.x>extent.x or dimensions.y>extent.y):
                    self.report({'INFO'}, "Centered without resizing; parts exceed rectangle")
            except Exception as exc:
                self.report({'ERROR'}, str(exc))
                return {'CANCELLED'}
            viewport_overlay.tag_redraw_all(context)
            return {'FINISHED'}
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
            center, desired, factor, dimensions, extent = _fit_target(context, self, lo, hi)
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
